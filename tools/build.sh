#!/usr/bin/env bash
# End-to-end build of com.moodahmad.filez.manager from the original Samsung APK.
#
#   original APK
#     -> patch_manifest.py      (package/authorities/permissions, typed + raw)
#     -> patch_arsc.py          (package name inside resources.arsc)
#     -> apktool d              (decode to build/tree)
#     -> patch -p1              (the smali patches)
#     -> apktool b              (dex only; resource compilation is not used)
#     -> repack                 (original zip + patched manifest/arsc/dex)
#     -> zipalign, apksigner
#
# Nothing is taken from a hand-made file: every input is the original APK plus the
# scripts and patches in this repository.
#
# Prerequisites: JDK 17, python3, and Android build-tools 35 or newer (zipalign must be
# able to align native libraries to 16 KiB). BUILD_TOOLS unset means: use the newest
# installed set that satisfies that.
#
# Usage:
#   ./tools/build.sh
#   BASE=/path/to/base.apk BUILD_TOOLS=/opt/build-tools/35.0.0 ./tools/build.sh
#
# Every path can be overridden by an environment variable; the defaults are below.
set -euo pipefail

cd "$(dirname "$0")/.."
ROOT=$(pwd)

# Off by default. When 1, the repack takes the resources.arsc that apktool rebuilds from the tree
# instead of the patched copy of the original table. That is the only way a change under res/ can
# reach the APK, and it is also the only change in this build that can make the app unusable in a way
# no code fix can rescue, so it stays behind a switch until a device has opened it.
RESOURCE_REBUILD=${RESOURCE_REBUILD:-0}
BASE=${BASE:-$ROOT/base/myfiles-15.6.03.3.apk}
# The md5 of the base APK the project was built against. A different file fails here rather
# than producing a subtly different APK; override it only if you know you have a new base.
# A plain ${VAR-default}: an explicitly empty BASE_MD5 stays empty and stops the build,
# instead of quietly falling back to the default.
BASE_MD5=${BASE_MD5-e57e65050d91daa89f08887cfff8eed8}
APKTOOL=${APKTOOL:-$ROOT/tools/apktool.jar}
OLD_PKG=${OLD_PKG:-com.sec.android.app.myfiles}
NEW_PKG=${NEW_PKG:-com.moodahmad.filez.manager}
PATCHES=${PATCHES:-$ROOT/patches}
# The signing keystore is deliberately NOT in this repository: it holds the key the
# installed package is signed with, and publishing it would let anyone sign updates.
# Pass all four; there are no defaults.
KEYSTORE=${KEYSTORE:-}
KS_PASS=${KS_PASS:-}
KEY_ALIAS=${KEY_ALIAS:-}
KEY_PASS=${KEY_PASS:-}
WORK=${WORK:-$ROOT/build}
TREE=${TREE:-$WORK/tree}
OUT=${OUT:-$WORK/filemanager.apk}
# build-tools: prefer BUILD_TOOLS, otherwise the newest installed set whose zipalign can
# align to 16 KiB. Pinning a version here is what rots; the requirement is the capability.
BUILD_TOOLS=${BUILD_TOOLS:-}
JAVA=${JAVA:-java}
PYTHON=${PYTHON:-python3}
# versionCode: derived from the base APK's versionCode plus the number of commits, so it
# changes with every commit, is identical for a clean clone of the same commit, and never
# rewrites a tracked file. Set VERSION_CODE to pin an exact value (required if the derived
# one would not be higher than the build already installed on the device).
VERSION_CODE=${VERSION_CODE:-}
MAIN_ACTIVITY=${MAIN_ACTIVITY:-com.sec.android.app.myfiles.ui.MainActivity}

die() { echo "error: $*" >&2; exit 1; }

zipalign_can_align_16k() {
  case "$("$1/zipalign" 2>&1 || true)" in
    *"-P <pagesize_kb>"*) return 0 ;;
    *) return 1 ;;
  esac
}

if [ -z "$BUILD_TOOLS" ]; then
  # Every expansion here is guarded and every path is read line by line: an SDK path may
  # contain a space, and under set -u an unset optional variable is fatal.
  roots=()
  [ -n "${ANDROID_SDK_ROOT:-}" ] && roots+=("$ANDROID_SDK_ROOT")
  [ -n "${ANDROID_HOME:-}" ] && roots+=("$ANDROID_HOME")
  [ -n "${HOME:-}" ] && roots+=("$HOME/Android/Sdk")
  roots+=("/opt/android-sdk" "/usr/local/lib/android/sdk")
  if [ -n "${BUILD_TOOLS_DIRS:-}" ]; then
    while IFS= read -r extra; do
      [ -n "$extra" ] && roots+=("$extra")
    done < <(printf '%s\n' "${BUILD_TOOLS_DIRS}" | tr ':' '\n')
  fi

  CANDIDATES=$(mktemp)
  for root in ${roots[@]+"${roots[@]}"}; do
    for d in "$root"/build-tools/*/ "$root"/bt*/ "$root"/build-tools-*/; do
      [ -x "$d/zipalign" ] && printf '%s\n' "$d" >> "$CANDIDATES"
    done
  done
  if command -v zipalign >/dev/null 2>&1; then
    dirname "$(command -v zipalign)" >> "$CANDIDATES"
  fi

  while IFS= read -r d; do
    [ -n "$d" ] || continue
    have=1
    for t in zipalign apksigner dexdump aapt2; do
      [ -x "$d/$t" ] || have=0
    done
    [ "$have" = 1 ] || continue
    if zipalign_can_align_16k "$d"; then BUILD_TOOLS=${d%/}; break; fi
  done < <(sort -rV "$CANDIDATES" 2>/dev/null || true)
  rm -f "$CANDIDATES"

  [ -n "$BUILD_TOOLS" ] || die "no build-tools with a 16 KiB-capable zipalign (35 or newer) found; set BUILD_TOOLS"
fi

# ---------------------------------------------------------------- preconditions
[ -f "$BASE" ] || die "base APK not found: $BASE (set BASE)"
# Not optional: an unset pin would protect only whoever remembered to set it. A different
# base is allowed, but only by naming its md5.
[ -n "$BASE_MD5" ] || die "BASE_MD5 must name the md5 of the base APK (it may not be empty)"
ACTUAL_MD5=$(md5sum "$BASE" | cut -d' ' -f1)
[ "$ACTUAL_MD5" = "$BASE_MD5" ] || die "base APK md5 is $ACTUAL_MD5, expected $BASE_MD5 \
(set BASE_MD5 to the md5 of the base you really mean to build from)"
[ -f "$APKTOOL" ] || die "apktool not found: $APKTOOL (set APKTOOL)"
[ -n "$KEYSTORE" ] || die "set KEYSTORE to your signing keystore (it is not in the repo; see README)"
[ -f "$KEYSTORE" ] || die "keystore not found: $KEYSTORE"
[ -n "$KS_PASS" ] || die "set KS_PASS to the keystore store password"
[ -n "$KEY_ALIAS" ] || die "set KEY_ALIAS to the key alias inside the keystore"
[ -n "$KEY_PASS" ] || die "set KEY_PASS to the key password"
[ -d "$PATCHES" ] || die "patch directory not found: $PATCHES"
# Provenance is written into the APK, so the source has to be a checkout with a commit.
# Checked here rather than at step 6, so a tarball fails immediately instead of after the
# decode and the repack.
[ -d "$ROOT/.git" ] || die "$ROOT is not a git checkout; the build records the commit it came from in the APK"
git -C "$ROOT" rev-parse HEAD >/dev/null 2>&1 || die "$ROOT has no commit (git rev-parse HEAD failed)"
for t in zipalign apksigner dexdump aapt2; do
  [ -x "$BUILD_TOOLS/$t" ] || die "$t not found in $BUILD_TOOLS (set BUILD_TOOLS)"
done
for t in "$PYTHON" patch git md5sum stat sed grep find sort; do
  command -v "$t" >/dev/null || die "$t not found in PATH"
done

JAVA_MAJOR=$("$JAVA" -version 2>&1 | sed -n 's/.*version "\([0-9]*\).*/\1/p' | head -1)
[ -n "$JAVA_MAJOR" ] || die "cannot determine the java version of $JAVA"
[ "$JAVA_MAJOR" -ge 17 ] || die "JDK 17 or newer required (found $JAVA_MAJOR)"

if [ -z "$VERSION_CODE" ]; then
  BASE_CODE=$("$BUILD_TOOLS/aapt2" dump badging "$BASE" 2>/dev/null \
    | sed -n "s/.*versionCode='\([0-9]*\)'.*/\1/p" | head -1)
  [ -n "$BASE_CODE" ] || die "cannot read the versionCode of $BASE; set VERSION_CODE"
  # A shallow clone reports one commit, which would produce a versionCode that installs
  # but does not match the commit it came from. Deepen it, or stop and say so.
  if [ "$(git -C "$ROOT" rev-parse --is-shallow-repository 2>/dev/null || echo false)" = "true" ]; then
    echo "   shallow clone: fetching the full history to count commits"
    git -C "$ROOT" fetch --unshallow --quiet 2>/dev/null \
      || git -C "$ROOT" fetch --depth=2147483647 --quiet 2>/dev/null \
      || true
    [ "$(git -C "$ROOT" rev-parse --is-shallow-repository 2>/dev/null || echo false)" = "false" ] \
      || die "this clone is shallow and the history could not be fetched; the commit count would be wrong. Run 'git fetch --unshallow' or set VERSION_CODE explicitly"
  fi
  COMMITS=$(git -C "$ROOT" rev-list --count HEAD 2>/dev/null) || COMMITS=""
  [ -n "$COMMITS" ] || die "no git history in $ROOT: set VERSION_CODE explicitly"
  VERSION_CODE=$((BASE_CODE + COMMITS))
  echo "   versionCode: $VERSION_CODE (base $BASE_CODE + $COMMITS commits)"
else
  echo "   versionCode: $VERSION_CODE (from VERSION_CODE)"
fi

# A 16 KiB page device loads an uncompressed .so straight out of the APK, so the file
# has to sit on a 16 KiB boundary. zipalign gained -P for that in build-tools 35.
ZIPALIGN_USAGE=$("$BUILD_TOOLS/zipalign" 2>&1 || true)
case "$ZIPALIGN_USAGE" in
  *"-P <pagesize_kb>"*) ;;
  *) die "$BUILD_TOOLS/zipalign cannot align to 16 KiB (no -P); use build-tools 35 or newer" ;;
esac

echo "== 0/7 preconditions =="
echo "   base:        $BASE"
echo "   java:        $("$JAVA" -version 2>&1 | head -1)"
echo "   build-tools: $BUILD_TOOLS"

mkdir -p "$WORK"
LOG=$WORK/apktool-build.log

# ------------------------------------------------------------- 1. manifest
echo "== 1/7 patch AndroidManifest.xml =="
"$PYTHON" "$ROOT/tools/patch_manifest.py" --src "$BASE" \
  --out "$WORK/AndroidManifest.xml" --old "$OLD_PKG" --new "$NEW_PKG" \
  --version-code "$VERSION_CODE" --authority-map "$WORK/authority-map.json" \
  --unexport com.sec.android.app.myfiles.external.maintenancemode.MaintenanceModeReceiver \
  --unexport com.sec.android.app.myfiles.presenter.receiver.CustomizationServiceReceiver \
  | tee "$WORK/patch-manifest.log"
"$PYTHON" "$ROOT/tools/verify_manifest.py" --src "$WORK/AndroidManifest.xml" --old "$OLD_PKG" \
  --new "$NEW_PKG" --authority-map "$WORK/authority-map.json" \
  --exported-allowlist "$ROOT/tools/exported-allowlist.txt"

# ------------------------------------------------------------- 2. resources.arsc
echo "== 2/7 patch resources.arsc =="
"$PYTHON" "$ROOT/tools/patch_arsc.py" --src "$BASE" \
  --out "$WORK/resources.arsc" --old "$OLD_PKG" --new "$NEW_PKG"

# ------------------------------------------------------------- 3. decode
echo "== 3/7 decode the base APK =="
rm -rf "$TREE"
"$JAVA" -jar "$APKTOOL" d -f "$BASE" -o "$TREE" >"$WORK/apktool-decode.log" 2>&1 \
  || { cat "$WORK/apktool-decode.log" >&2; die "apktool decode failed"; }
[ -f "$TREE/apktool.yml" ] || die "decode produced no apktool.yml"
echo "   decoded $(find "$TREE" -type f | wc -l) files"

# apktool 2.11.1 derives the dex version from apktool.yml's minSdkVersion and aborts
# with "dexVersion must be within [0, 999]" when it is 36 (the APK's real value).
# The APK's real minSdk/targetSdk come from the patched AndroidManifest.xml, so this
# only steers the dex header.
DEX_API=${DEX_API:-33}
if grep -qE '^  minSdkVersion: ' "$TREE/apktool.yml"; then
  sed -i -E "s/^  minSdkVersion: .*/  minSdkVersion: $DEX_API/" "$TREE/apktool.yml"
else
  die "no sdkInfo.minSdkVersion in apktool.yml"
fi
echo "   apktool.yml minSdkVersion set to $DEX_API (dex header only)"

# ------------------------------------------------------------- 4. patches
# What the base APK itself already references but does not contain: R8 leaves metadata pointing at
# removed types, and the app ships that way. Recording it here means the check after the patches
# only fires for a class a patch introduced.
"$PYTHON" "$ROOT/tools/check_class_refs.py" --tree "$TREE" --record "$WORK/known-missing.txt"

echo "== 4/7 apply the smali patches =="
"$ROOT/patches/apply.sh" "$TREE" "$PATCHES"

# A patch can add a call site for a class another patch was supposed to add. The tree is decoded
# fresh every build, so the two drift apart silently: dex assembly does not resolve cross
# references, the build stays green, and the APK dies with NoClassDefFoundError on the first screen
# that reaches the call. This refuses that build instead.
"$PYTHON" "$ROOT/tools/check_class_refs.py" --tree "$TREE" --baseline "$WORK/known-missing.txt" \
  || die "a patch references a class that is not in the tree (see above)"

# The manifest renamed this app's provider authorities; any code that builds a Uri
# from one of them, or registers a UriMatcher under one, has to move with it.
echo "   carrying the authority renames into the code"
"$PYTHON" "$ROOT/tools/patch_authorities.py" --tree "$TREE" \
  --map "$WORK/authority-map.json" --rewrite

# And the package name itself: a ComponentName, setClassName, setPackage or a
# "package:" Uri that still spells the old package resolves to Samsung's app or to
# nothing. Only the sites listed in the tool move; the deliberate references stay.
echo "   pointing the app's package references at the new package"
"$PYTHON" "$ROOT/tools/patch_package_refs.py" --tree "$TREE" --rewrite \
  --old "$OLD_PKG" --new "$NEW_PKG"

# ------------------------------------------------------------- 5. dex
echo "== 5/7 rebuild the dex =="
rm -rf "$TREE/build"
# aapt2 stamps the resource table with the manifest's package, and the tree manifest is the original
# one. Rename it for the rebuild and put it back, so every later step still sees the original.
if [ "$RESOURCE_REBUILD" = "1" ]; then
  cp "$TREE/AndroidManifest.xml" "$WORK/tree-manifest.orig"
  sed -i "s/package=\"$OLD_PKG\"/package=\"$NEW_PKG\"/" "$TREE/AndroidManifest.xml"
  grep -q "package=\"$NEW_PKG\"" "$TREE/AndroidManifest.xml" \
    || die "could not rename the package in the tree manifest for the resource rebuild"
fi
set +e
"$JAVA" -jar "$APKTOOL" b "$TREE" -o "$WORK/rebuild.apk" >"$LOG" 2>&1
rc=$?
set -e
if [ "$rc" -ne 0 ]; then
  # Resource compilation is expected to fail here: the APK is repacked from the
  # original, so only the dex output of this step is used. Anything else is a real
  # failure and stops the build with the actual log.
  if grep -qiE "failed linking|adaptive-icon|aapt2: error" "$LOG"; then
    echo "   resource compilation failed (expected, the APK is repacked from the original):"
    grep -iE "aapt2|error|exception" "$LOG" | head -5 | sed 's/^/     /'
  else
    cat "$LOG" >&2
    die "apktool build failed and this is not a resource-compile failure"
  fi
fi
mapfile -t DEXES < <(find "$TREE/build/apk" -maxdepth 1 -name 'classes*.dex' | sort -V)
[ ${#DEXES[@]} -gt 0 ] || die "dex rebuild produced no classes*.dex"
for f in "${DEXES[@]}"; do
  [ -s "$f" ] || die "dex rebuild produced an empty $(basename "$f")"
  "$BUILD_TOOLS/dexdump" -f "$f" >/dev/null 2>&1 || die "dexdump cannot parse $(basename "$f")"
  echo "   $(basename "$f") $(stat -c%s "$f") bytes, dexdump ok"
done
echo "   ${#DEXES[@]} dex files"

if [ "$RESOURCE_REBUILD" = "1" ]; then
  mv "$WORK/tree-manifest.orig" "$TREE/AndroidManifest.xml"
  "$PYTHON" - "$WORK/rebuild.apk" "$WORK/resources.rebuilt.arsc" <<'PY'
import sys, zipfile
src, out = sys.argv[1:3]
data = zipfile.ZipFile(src).read("resources.arsc")
open(out, "wb").write(data)
print("   rebuilt resources.arsc: %d bytes" % len(data))
PY
  ARSC="$WORK/resources.rebuilt.arsc"
  TABLE="rebuilt from the tree"
else
  ARSC="$WORK/resources.arsc"
  TABLE="patched copy of the original"
fi

# ------------------------------------------------------------- 6. repack
echo "== 6/7 repack from the original APK =="
"$PYTHON" - "$BASE" "$WORK/AndroidManifest.xml" "$ARSC" \
  "$TREE/build/apk" "$WORK/unsigned.apk" <<'PY'
import sys, zipfile, os
orig, man, arsc, dexdir, out = sys.argv[1:6]
# Nothing but Samsung's own metadata and signatures is dropped. libSPenONNXRuntime.so
# stays: a native library can be dlopen'd by another .so (libSPenPDFDocumentAnalyzer.so
# ships next to it), which a smali grep cannot see, so removing it was a
# UnsatisfiedLinkError waiting to happen. 13 MB is the cheaper price.
drop = set()
import re
dex = {n: open(os.path.join(dexdir, n), 'rb').read()
       for n in os.listdir(dexdir) if re.fullmatch(r'classes\d*\.dex', n)}
man = open(man, 'rb').read()
arsc = open(arsc, 'rb').read()
zin = zipfile.ZipFile(orig)
if os.path.exists(out):
    os.remove(out)
with zipfile.ZipFile(out, 'w') as zout:
    for it in zin.infolist():
        n = it.filename
        if n in drop or n.startswith('SEC-INF/'):
            continue
        if n.startswith('META-INF/') and n.upper().endswith(('.RSA', '.SF', '.MF')):
            continue
        data = man if n == 'AndroidManifest.xml' else \
               arsc if n == 'resources.arsc' else \
               dex.get(n, zin.read(n))
        zi = zipfile.ZipInfo(n, date_time=it.date_time)
        zi.compress_type = it.compress_type
        zi.external_attr = it.external_attr
        zout.writestr(zi, data)
PY

# Provenance: the APK carries the commit it was built from, so a release can be checked
# against the tag instead of against a number that two histories can share.
BUILD_COMMIT=$(git -C "$ROOT" rev-parse HEAD)
BUILD_COMMITS=$(git -C "$ROOT" rev-list --count HEAD)
# A build with uncommitted changes is not the commit it names. Record it here and let
# check-release refuse the file, so a dirty build stays useful locally and can never ship.
if [ -z "$(git -C "$ROOT" status --porcelain)" ]; then BUILD_DIRTY=false; else BUILD_DIRTY=true; fi
"$PYTHON" - "$WORK/unsigned.apk" "$NEW_PKG" "$VERSION_CODE" "$BUILD_COMMIT" "$BUILD_COMMITS" "$BASE_MD5" "$BUILD_DIRTY" <<'PY'
import json, sys, zipfile
apk, pkg, code, commit, commits, base_md5, dirty = sys.argv[1:8]
info = {"package": pkg, "versionCode": int(code), "commit": commit,
        "commits": int(commits), "base_md5": base_md5, "dirty": dirty == "true"}
with zipfile.ZipFile(apk, "a") as z:
    z.writestr("build-info.json", json.dumps(info, sort_keys=True, indent=1) + "\n")
print("   build-info: %s (%s commits, versionCode %s)" % (commit[:12], commits, code))
PY

# ------------------------------------------------------------- 7. align + sign
echo "== 7/7 align and sign =="
# -P 16 is the 16 KiB page size: with extractNativeLibs=false the loader maps the .so
# directly, and a 4 KiB-aligned library cannot be loaded on a 16 KiB page device.
"$BUILD_TOOLS/zipalign" -P 16 -f 4 "$WORK/unsigned.apk" "$WORK/aligned.apk"
# The passwords go through files, not argv: argv is readable from /proc by every
# process of the same user while apksigner runs.
# The passwords live in files, never on argv. The directory is 0700 and a trap removes
# the files on any exit, including a failure or a Ctrl-C, so a failed build cannot leave
# them behind.
SECRETS=$(mktemp -d "$WORK/.secrets.XXXXXX")
chmod 700 "$SECRETS"
cleanup_secrets() { rm -rf "$SECRETS"; }
trap cleanup_secrets EXIT INT TERM
umask 077
printf '%s' "$KS_PASS" > "$SECRETS/kspass"
printf '%s' "$KEY_PASS" > "$SECRETS/keypass"
"$BUILD_TOOLS/apksigner" sign --ks "$KEYSTORE" \
  --ks-pass "file:$SECRETS/kspass" --ks-key-alias "$KEY_ALIAS" \
  --key-pass "file:$SECRETS/keypass" --v1-signing-enabled false \
  --out "$OUT" "$WORK/aligned.apk"
if ! VERIFY_OUT=$("$BUILD_TOOLS/apksigner" verify --print-certs "$OUT" 2>&1); then
  printf '%s\n' "$VERIFY_OUT" >&2
  die "apksigner verify failed"
fi
printf '%s\n' "$VERIFY_OUT" | sed -n '1,3p'

echo "== verify the built APK =="
# Every check below appends to one problem file and prints what it found. Nothing
# after the gate may add a problem, so the gate is the last thing that can fail.
PROBLEMS=$WORK/verify-problems.txt
: > "$PROBLEMS"

# 1. the manifest: every permission and provider attribute, both string forms,
#    and the launcher entry.
MANIFEST_REPORT=$WORK/verify-manifest.txt
if ! "$PYTHON" "$ROOT/tools/verify_manifest.py" --src "$OUT" --old "$OLD_PKG" \
       --new "$NEW_PKG" --exported-allowlist "$ROOT/tools/exported-allowlist.txt" \
       --expect-launcher "$MAIN_ACTIVITY" > "$MANIFEST_REPORT" 2>&1; then
  echo "the manifest did not pass verify_manifest.py (see above)" >> "$PROBLEMS"
fi
grep -vE "^  (activity|receiver|service|provider|meta-data|action|application|uses-permission)@" \
  "$MANIFEST_REPORT" || true

# 2. the archive: no SEC-INF, no v1 signature files, every base native library
#    present, exactly the rebuilt dex files, and no renamed authority left in a dex.
"$PYTHON" - "$BASE" "$OUT" "$TREE/build/apk" "$WORK/authority-map.json" "$PROBLEMS" <<'PYEOF'
import json, os, re, sys, zipfile
base, out, dexdir, map_path, problem_path = sys.argv[1:6]
nb = set(zipfile.ZipFile(base).namelist())
zo = zipfile.ZipFile(out)
no = set(zo.namelist())
problems = []
if any(n.startswith('SEC-INF/') for n in no):
    problems.append('SEC-INF is present')
sigs = sorted(n for n in no
              if n.startswith('META-INF/') and n.upper().endswith(('.RSA', '.SF', '.MF')))
if sigs:
    problems.append('signature files are present although v1 signing is off: %s' % sigs)
missing = [n for n in nb if n.startswith('lib/') and n not in no]
if missing:
    problems.append('missing native libraries: %s' % missing)
dexes = sorted(n for n in os.listdir(dexdir) if re.fullmatch(r'classes\d*\.dex', n))
for d in dexes:
    if d not in no:
        problems.append('missing %s' % d)
    elif zo.read(d) != open(os.path.join(dexdir, d), 'rb').read():
        problems.append('%s in the APK differs from the rebuilt one' % d)
extra_dex = [n for n in no if re.fullmatch(r'classes\d*\.dex', n) and n not in dexes]
if extra_dex:
    problems.append('unexpected dex files: %s' % extra_dex)
libs = len([n for n in no if n.startswith('lib/')])
print("   contents: %d entries, %d dex, %d native libraries, SEC-INF absent, old signatures absent"
      % (len(no), len(dexes), libs))
# Every native library must sit on a 16 KiB boundary. A 4 KiB-aligned .so installs
# fine and then fails to load on a 16 KiB page device, with no clue in the log.
import struct
raw = open(out, 'rb').read()
so_bad = []
for it in zo.infolist():
    if not it.filename.endswith('.so'):
        continue
    if it.compress_type != zipfile.ZIP_STORED:
        # With extractNativeLibs=false the loader maps the library in place, so a
        # compressed one cannot be loaded at all. Skipping it would be skipping the case
        # this check exists for.
        so_bad.append('%s is compressed (STORED required)' % it.filename)
        continue
    nlen, mlen = struct.unpack_from('<HH', raw, it.header_offset + 26)
    data_off = it.header_offset + 30 + nlen + mlen
    if data_off % 16384:
        so_bad.append('%s at %d (%%16384 = %d)' % (it.filename, data_off, data_off % 16384))
if so_bad:
    problems.append('%d native libraries are not loadable in place: %s'
                    % (len(so_bad), '; '.join(so_bad[:4])))
else:
    print("   native libraries: every uncompressed .so is 16 KiB aligned")

for old_auth, _new in [tuple(x) for x in json.load(open(map_path))]:
    # A dex stores each string as its length, the MUTF-8 bytes, then a NUL, so this
    # matches the whole string entry and not the same letters inside a package name.
    needle = bytes([len(old_auth)]) + old_auth.encode() + b"\x00"
    uri = b"content://" + old_auth.encode()
    for d in dexes:
        blob = zo.read(d)
        if needle in blob:
            problems.append('%s still contains the renamed authority %s' % (d, old_auth))
        # "content://myfiles" also hides inside "content://myfilesCloud/...", so match
        # the Uri only where the authority really ends: a slash or the string terminator.
        if (uri + b"/") in blob or (uri + b"\x00") in blob:
            problems.append('%s still carries a content:// Uri under %s' % (d, old_auth))
with open(problem_path, 'a') as f:
    for p in problems:
        f.write(p + "\n")
PYEOF

# 3. the decoded tree that produced the dex: no renamed authority may survive as a
#    string there either, which catches the case before it reaches a dex.
TREE_REPORT=$WORK/verify-authorities.txt
if ! "$PYTHON" "$ROOT/tools/patch_authorities.py" --tree "$TREE" \
       --map "$WORK/authority-map.json" --check > "$TREE_REPORT" 2>&1; then
  grep -vE "^OK:" "$TREE_REPORT" | sed 's/^/   /' || true
  echo "the decoded tree still uses an authority the manifest renamed" >> "$PROBLEMS"
fi
grep -E "^OK:" "$TREE_REPORT" || true

# 4. the package references: every site that must move has moved, every site that
#    deliberately names Samsung's app has not, and every component a moved site
#    names is declared in this manifest.
REFS_REPORT=$WORK/verify-package-refs.txt
if ! "$PYTHON" "$ROOT/tools/patch_package_refs.py" --tree "$TREE" \
       --check --manifest "$WORK/AndroidManifest.xml" --old "$OLD_PKG" --new "$NEW_PKG" > "$REFS_REPORT" 2>&1; then
  grep -E "^FAIL|^error" "$REFS_REPORT" | sed 's/^/   /' || true
  echo "a package reference is in the wrong state" >> "$PROBLEMS"
fi
grep -E "^OK:" "$REFS_REPORT" || true

# ---------------------------------------------------------------- the one gate
# Nothing that can add a problem may run below this line.
if [ -s "$PROBLEMS" ]; then
  echo "verification failed:" >&2
  sed 's/^/   FAIL: /' "$PROBLEMS" >&2
  exit 1
fi
echo "   OK: the APK carries exactly the rebuilt dex files and every native library,"
echo "       the manifest passed every check, and no authority the manifest renamed"
echo "       survives in the tree or in a dex"

echo
if grep -q "^unexported " "$WORK/patch-manifest.log" 2>/dev/null; then
  echo "components unexported in this build (see README, Feature matrix, for why):"
  grep "^unexported " "$WORK/patch-manifest.log" | sed 's/^unexported /  /'
fi
echo "   resources.arsc: $TABLE"
echo "built $OUT ($(stat -c%s "$OUT") bytes)"
echo "versionCode $VERSION_CODE"
echo "md5 $(md5sum "$OUT" | cut -d' ' -f1)"
