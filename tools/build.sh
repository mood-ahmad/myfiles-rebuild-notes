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
# Prerequisites: JDK 17, python3, Android build-tools with zipalign, apksigner and
# dexdump.
#
# Usage:
#   ./tools/build.sh
#   BASE=/path/to/base.apk BUILD_TOOLS=/opt/build-tools/34.0.0 ./tools/build.sh
#
# Every path can be overridden by an environment variable; the defaults are below.
set -euo pipefail

cd "$(dirname "$0")/.."
ROOT=$(pwd)

BASE=${BASE:-$ROOT/base/myfiles-15.6.03.3.apk}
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
BUILD_TOOLS=${BUILD_TOOLS:-${ANDROID_HOME:-$HOME/Android/Sdk}/build-tools/34.0.0}
JAVA=${JAVA:-java}
PYTHON=${PYTHON:-python3}
# versionCode for this build. Unset means "one more than the value in version-code.txt",
# which is written back, so every build installs over the previous one. Set VERSION_CODE
# to pin an exact value.
VERSION_CODE=${VERSION_CODE:-}
VERSION_FILE=${VERSION_FILE:-$ROOT/version-code.txt}

die() { echo "error: $*" >&2; exit 1; }

# ---------------------------------------------------------------- preconditions
[ -f "$BASE" ] || die "base APK not found: $BASE (set BASE)"
[ -f "$APKTOOL" ] || die "apktool not found: $APKTOOL (set APKTOOL)"
[ -n "$KEYSTORE" ] || die "set KEYSTORE to your signing keystore (it is not in the repo; see README)"
[ -f "$KEYSTORE" ] || die "keystore not found: $KEYSTORE"
[ -n "$KS_PASS" ] || die "set KS_PASS to the keystore store password"
[ -n "$KEY_ALIAS" ] || die "set KEY_ALIAS to the key alias inside the keystore"
[ -n "$KEY_PASS" ] || die "set KEY_PASS to the key password"
[ -d "$PATCHES" ] || die "patch directory not found: $PATCHES"
command -v "$PYTHON" >/dev/null || die "python3 not found"
command -v patch >/dev/null || die "patch not found"
for t in zipalign apksigner dexdump; do
  [ -x "$BUILD_TOOLS/$t" ] || die "$t not found in $BUILD_TOOLS (set BUILD_TOOLS)"
done

JAVA_MAJOR=$("$JAVA" -version 2>&1 | sed -n 's/.*version "\([0-9]*\).*/\1/p' | head -1)
[ -n "$JAVA_MAJOR" ] || die "cannot determine the java version of $JAVA"
[ "$JAVA_MAJOR" -ge 17 ] || die "JDK 17 or newer required (found $JAVA_MAJOR)"

if [ -z "$VERSION_CODE" ]; then
  if [ -f "$VERSION_FILE" ]; then
    CURRENT_CODE=$(tr -dc '0-9' < "$VERSION_FILE")
  else
    CURRENT_CODE=$("$BUILD_TOOLS/aapt2" dump badging "$BASE" 2>/dev/null \
      | sed -n "s/.*versionCode='\([0-9]*\)'.*/\1/p" | head -1)
  fi
  [ -n "$CURRENT_CODE" ] || die "no versionCode in $VERSION_FILE and none in $BASE; set VERSION_CODE"
  VERSION_CODE=$((CURRENT_CODE + 1))
  printf '%s\n' "$VERSION_CODE" > "$VERSION_FILE"
  echo "   versionCode: $VERSION_CODE (bumped from $CURRENT_CODE; commit $VERSION_FILE)"
else
  printf '%s\n' "$VERSION_CODE" > "$VERSION_FILE"
  echo "   versionCode: $VERSION_CODE (from VERSION_CODE)"
fi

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
  --version-code "$VERSION_CODE"
"$PYTHON" "$ROOT/tools/verify_manifest.py" --src "$WORK/AndroidManifest.xml" --old "$OLD_PKG"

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
echo "== 4/7 apply the smali patches =="
"$ROOT/patches/apply.sh" "$TREE" "$PATCHES"

# ------------------------------------------------------------- 5. dex
echo "== 5/7 rebuild the dex =="
rm -rf "$TREE/build"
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
for d in classes.dex classes2.dex classes3.dex; do
  f=$TREE/build/apk/$d
  [ -f "$f" ] || die "dex rebuild produced no $d"
  [ -s "$f" ] || die "dex rebuild produced an empty $d"
  "$BUILD_TOOLS/dexdump" -f "$f" >/dev/null 2>&1 || die "dexdump cannot parse $d"
  echo "   $d $(stat -c%s "$f") bytes, dexdump ok"
done

# ------------------------------------------------------------- 6. repack
echo "== 6/7 repack from the original APK =="
"$PYTHON" - "$BASE" "$WORK/AndroidManifest.xml" "$WORK/resources.arsc" \
  "$TREE/build/apk" "$WORK/unsigned.apk" <<'PY'
import sys, zipfile, os
orig, man, arsc, dexdir, out = sys.argv[1:6]
# Nothing but Samsung's own metadata and signatures is dropped. libSPenONNXRuntime.so
# stays: a native library can be dlopen'd by another .so (libSPenPDFDocumentAnalyzer.so
# ships next to it), which a smali grep cannot see, so removing it was a
# UnsatisfiedLinkError waiting to happen. 13 MB is the cheaper price.
drop = set()
dex = {n: open(os.path.join(dexdir, n), 'rb').read()
       for n in ('classes.dex', 'classes2.dex', 'classes3.dex')}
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

# ------------------------------------------------------------- 7. align + sign
echo "== 7/7 align and sign =="
"$BUILD_TOOLS/zipalign" -p -f 4 "$WORK/unsigned.apk" "$WORK/aligned.apk"
"$BUILD_TOOLS/apksigner" sign --ks "$KEYSTORE" --ks-pass "pass:$KS_PASS" \
  --ks-key-alias "$KEY_ALIAS" --key-pass "pass:$KEY_PASS" \
  --out "$OUT" "$WORK/aligned.apk"
"$BUILD_TOOLS/apksigner" verify --print-certs "$OUT" | head -3

echo
echo "built $OUT ($(stat -c%s "$OUT") bytes)"
echo "md5 $(md5sum "$OUT" | cut -d' ' -f1)"
