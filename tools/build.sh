#!/usr/bin/env bash
# Build com.moodahmad.filez.manager from this repo.
#
# Prerequisites:
#   - JDK 17 (apktool 2.11)
#   - python3
#   - Android build-tools with zipalign + apksigner
#
# Usage:
#   ./tools/build.sh
#   BUILD_TOOLS=/opt/android/build-tools/34.0.0 ./tools/build.sh
#
# Output: build/filemanager.apk
set -euo pipefail

cd "$(dirname "$0")/.."
ROOT=$(pwd)

APKTOOL="$ROOT/tools/apktool.jar"
BASE="$ROOT/base/myfiles-15.6.03.3.apk"
TREE="$ROOT/tree"
MAN="$ROOT/resources/AndroidManifest.xml"
ARSC="$ROOT/resources/resources.arsc"
KS="$ROOT/keystore/filemanager-debug.keystore"
OUT="$ROOT/build/filemanager.apk"
BUILD_TOOLS="${BUILD_TOOLS:-${ANDROID_HOME:-$HOME/Android/Sdk}/build-tools/34.0.0}"

for f in "$APKTOOL" "$BASE" "$MAN" "$ARSC" "$KS"; do
  [ -f "$f" ] || { echo "missing: $f" >&2; exit 1; }
done
command -v python3 >/dev/null || { echo "python3 not found" >&2; exit 1; }
[ -x "$BUILD_TOOLS/zipalign" ] || { echo "zipalign not found in $BUILD_TOOLS (set BUILD_TOOLS)" >&2; exit 1; }
[ -x "$BUILD_TOOLS/apksigner" ] || { echo "apksigner not found in $BUILD_TOOLS (set BUILD_TOOLS)" >&2; exit 1; }

JAVA=${JAVA:-java}
echo "java: $("$JAVA" -version 2>&1 | head -1)"

mkdir -p "$ROOT/build"
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

echo "== 1/3 rebuild dex from tree/ =="
rm -rf "$TREE/build"
# apktool also recompiles resources here; that APK is thrown away, because step 2
# repacks the base APK with the patched resources.arsc. If resource compilation
# fails (aapt2 rejecting '$' in decoded file names), the smali step has already
# written the dex files, so the build continues.
"$JAVA" -jar "$APKTOOL" b "$TREE" -o "$WORK/rebuild.apk" || true
for d in classes.dex classes2.dex classes3.dex; do
  [ -f "$TREE/build/apk/$d" ] || { echo "dex rebuild did not produce $d" >&2; exit 1; }
done

echo "== 2/3 repack from the base APK =="
# Everything comes from the original APK except the manifest, the resource
# table and the three dex files. Native libs are restored from the base APK
# this way, which is why tree/lib is not in the repo.
python3 - "$BASE" "$MAN" "$ARSC" "$TREE/build/apk" "$WORK/unsigned.apk" <<'PY'
import sys, zipfile, os
orig, man, arsc, dexdir, out = sys.argv[1:6]
drop = {'lib/arm64-v8a/libSPenONNXRuntime.so',
        'assets/pdfda/rtdetr_doclaynet_toc_v1.13.7_quant.ort.onnx'}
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

echo "== 3/3 align + sign =="
"$BUILD_TOOLS/zipalign" -p -f 4 "$WORK/unsigned.apk" "$WORK/aligned.apk"
"$BUILD_TOOLS/apksigner" sign --ks "$KS" --ks-pass pass:android --key-pass pass:android \
  --out "$OUT" "$WORK/aligned.apk"
"$BUILD_TOOLS/apksigner" verify --print-certs "$OUT" | head -3

echo "built $OUT ($(stat -c%s "$OUT") bytes)"
