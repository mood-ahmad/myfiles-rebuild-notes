# My Files rebuild (`com.moodahmad.filez.manager`) - change set

**No Samsung software is included in this repository.** The base Samsung My Files APK,
its decoded tree (smali, resources, assets), the patched binary manifest and resource
table, the signing keystore, and every built APK are deliberately absent. They are
Samsung's files, and publishing them would be redistribution. What is here is our own
work: the scripts, the smali patches and the notes needed to reproduce the changes on a
copy of the base application you own.

The full working repository, which does contain the base APK and the decoded tree, is
private.

## Status (Dec 30, 2026)

Samsung My Files 15.6.03.3 (Android 16 / One UI 8) rebuilt as its own package
`com.moodahmad.filez.manager`, so it installs next to the system app instead of updating
it, without needing Samsung's signature.

- Installs and launches as a separate package.
- Files list loads; several parts of the UI are still missing or unstable.
- Manage storage no longer crashes; the entry takes the app's own unsupported path.
- Activity transitions are applied by the app itself.
- The three `androidx.test` invoker activities are removed from the manifest. They were
  exported and each carried a LAUNCHER category, which is very likely where the extra
  launcher icon came from; the built APK now reports exactly one launchable activity.
  Not yet confirmed on the device.

## What is in here

| Path | What it is |
| --- | --- |
| `tools/axml.py` | parser/builder for the binary Android XML (AXML) manifest and its string pool |
| `tools/patch_manifest.py` | rewrites package name, provider authorities and permission names, typed **and** raw value |
| `tools/patch_arsc.py` | renames the package inside `resources.arsc` |
| `tools/build.sh` | the whole pipeline, original APK to signed APK |
| `tools/verify_manifest.py` | checks that no permission or provider attribute still references the old package |
| `patches/` | five smali patches and `apply.sh`, which dry-runs them all first and then applies them in order |

`tools/build.sh` needs files this repository does not ship: the original APK, apktool,
and a signing keystore. `BASE` and `APKTOOL` have defaults; `KEYSTORE`, `KS_PASS`,
`KEY_ALIAS` and `KEY_PASS` have none and must be supplied (see Signing). The script
decodes its own tree, so no decoded or hand-patched file is needed.

## Pipeline

1. `patch_manifest.py` reads `AndroidManifest.xml` from the original APK and writes the
   patched binary manifest.
2. `patch_arsc.py` reads `resources.arsc` from the original APK and writes the patched
   table.
3. `apktool d` decodes the original APK, then the script sets `minSdkVersion` in
   `apktool.yml` (see below).
4. `patches/apply.sh` dry-runs every patch first and stops if any of them does not
   apply; then it applies them in order and stops at the first failure.
5. `apktool b` rebuilds the dex. Resource compilation is not used: the APK is repacked
   from the original. The script checks that all three dex files exist, are non-empty
   and that `dexdump` parses each. Any failure other than the expected resource-compile
   one stops the build with apktool's real log.
6. The original zip is repacked with the patched manifest, the patched table and the
   rebuilt dex, dropping `SEC-INF/*`, the original signatures and one redundant native
   library (see "What is dropped" below). Everything else comes from the original APK.
7. `zipalign -p -f 4`, then `apksigner sign`.

Toolchain: JDK 17, apktool 2.11.1, Android build-tools 34+ (`zipalign`, `apksigner`,
`dexdump`), python3. No Gradle, no Android SDK build.

## Reproducibility

`patch_arsc.py` reproduces the resource table that was originally fixed by hand, byte for
byte:

| Output | md5 |
| --- | --- |
| `patch_arsc.py` on the base APK | `2294cf0790b60e90114511285685bdf6` |

`patch_manifest.py` is deliberately no longer byte-identical to the first hand-patched
manifest: that one renamed only the package, the authorities and the permission
declarations, and the script also rewrites `<uses-permission>` names and provider
`readPermission`/`writePermission` (12 more attributes). `tools/verify_manifest.py`
shows the difference: 12 attributes in the old file still referenced the old package,
none in the new one.

`patch_arsc.py` only overwrites the 128-character UTF-16 package name field in the
`ResTable_package` header; no offset moves, which is why the result is byte-identical.
The two package names must be the same length in the manifest (both 27 characters here),
because the string-pool rewrite keeps every resource offset valid.

`apktool.yml` is set to `minSdkVersion: 33` because apktool 2.11.1 derives the dex
version from it and aborts with `dexVersion must be within [0, 999]` at the APK's real
value (36). The APK's real `minSdkVersion`/`targetSdkVersion` (36/37) come from the
patched manifest, so this only affects the dex header (dalvik 040).

## What is dropped from the APK, and why

- `SEC-INF/*` - Samsung's signed build metadata, which names the original package.
- `META-INF/*.RSA`, `*.SF`, `*.MF` - the original signatures; the APK is re-signed.
- `lib/arm64-v8a/libSPenONNXRuntime.so` (13 MB). The manifest declares
  `<uses-native-library android:name="libSPenONNXRuntime.so" android:required="false"/>`,
  so the platform provides it, and nothing in the dex loads it by name: the only
  references to that string in the whole tree are that manifest line and the original
  `META-INF` file list.

Everything else stays, including
`assets/pdfda/rtdetr_doclaynet_toc_v1.13.7_quant.ort.onnx` (6.0 MB):
`com.samsung.android.sdk.pdf.SpenPdfAIModelLoader` references that path and copies it out
of the assets at runtime, so dropping it would break the PDF table-of-contents model. It
was dropped in earlier builds and is back from this build on.

## Identity patching: two bugs that cost hours

1. **The typed value and the raw value.** Every string attribute in a binary AXML stores
   its value twice: the typed `data` index and a `rawValue` string index. Android's
   installer reads the raw one. Patching only `data` leaves the original package name in
   the file and `pm install` answers
   `INSTALL_FAILED_UPDATE_INCOMPATIBLE: Existing package com.sec.android.app.myfiles`.
   `patch_manifest.py` writes both indices for every attribute it rewrites.
2. **`SEC-INF/buildinfo.xml`.** Samsung ships signed build metadata inside the APK that
   names the original package. It must be deleted, otherwise the device still resolves
   the APK to the system package and install fails the same way.

`resources.arsc` carries the package name too and is patched separately. Component class
names are left untouched, so layouts and resource references still resolve.

## Samsung-only APIs that kill the process

| Call | Fix | Patch |
| --- | --- | --- |
| `MenuAppUpdateChecker.checkAppUpdate` / `checkAppUpdateStates` | stubbed to `return-void` | `patches/smali_classes3_..._MenuAppUpdateChecker.patch` |
| `tl.x1.l(Context)` = `isMainUser()` -> `UserManager.semGetSemUserInfo` (needs `QUERY_USERS`) | stubbed to return `true` | `patches/smali_classes3_tl_x1.patch` |
| `xm.q.a(Context)` -> `SemEventDelegationManager` via `SemUnionManager` | stubbed to `return-void` | `patches/smali_classes3_xm_q.patch` |
| Manage storage -> Samsung Settings `MyFilesProvider` | support check forced to the unsupported branch | `patches/smali_classes3_rl_d_manage_storage.patch` |

Patching `tl.x1.l` at the source covers every caller of the user-info check.

## Manage storage

The Manage storage page reads its overview from
`content://com.samsung.android.settings.managestorage/*`, served by
`com.samsung.android.settings.analyzestorage.external.providers.MyFilesProvider`. That
provider only grants `com.sec.android.app.myfiles.permission.READ/WRITE` to
Samsung-signed callers, so opening it from this package throws

```
SecurityException: Permission Denial: opening provider
com.samsung.android.settings.analyzestorage.external.providers.MyFilesProvider from
com.moodahmad.filez.manager requires com.sec.android.app.myfiles.permission.READ or
com.sec.android.app.myfiles.permission.WRITE
```

inside the controller's coroutine (`ManageStorageHomePage.onCreateController` ->
`li.d.create` -> `rk.b.<init>` -> `am/c.smali`), and kills the process.

`rl/d.smali` is where the entry decides between opening the page (`Lrm/h;->e0`) and the
app's own unsupported fallback. The patch forces the fallback: the app logs
"AnalyzeStorage is not supported in this mode, So MyFiles home screen will be opened."
and opens the normal home screen. Replacing the data model with public APIs
(`StorageStatsManager`, `StatFs`, `MediaStore`) is not a local patch: app sizes, total
app size, sub-user capacity and app cache info all come from that provider.

## Activity transitions

The app ships One UI transition animations (`res/anim/activity_open_enter.xml`,
`activity_open_exit.xml`, ids `0x7f010000` / `0x7f010001`) but never applied them, and
its theme sets no `windowAnimationStyle`, so nothing animated.

`patches/smali_classes3_MainActivity_one_ui_transitions.patch` calls
`overridePendingTransition(activity_open_enter, activity_open_exit)` at the end of
`MainActivity.onStart`, inside a helper whose whole body is wrapped in
`catch (Throwable)`, so a transition problem can never stop the activity from opening.
`MainActivity1-4` extend `MainActivity` and inherit it.

**Do not use `Activity.setOverrideActivityTransition`.** On this device (Samsung Android
16, `SDK_INT` 36) the framework does not ship `setOverrideActivityTransition(III)V` at
all; calling it throws

```
java.lang.NoSuchMethodError: No virtual method setOverrideActivityTransition(III)V in
class Landroid/app/Activity; or its super classes
```

and killed the app. An `SDK_INT` guard does not help, because the method is absent from
`framework.jar`, not merely new.

## Audit findings and status

An outside static audit raised five points. What was done:

1. **`patch_manifest.py` only patched the typed value.** Fixed: every string attribute
   it rewrites now gets both the typed `data` index and the `rawValue` index set to the
   same new string. Its output is byte-identical to the manifest that was previously
   fixed by hand (`096c96820634955ca452b45813d10606`), which is the proof it does what
   the hand fix did. The source APK and the output path are parameters; the hardcoded
   `models/...apk` and `/tmp/manifest_patched.bin` are gone.
2. **No reproducible `resources.arsc` patch.** Fixed: `tools/patch_arsc.py` renames the
   package in the `ResTable_package` header and reproduces the existing table byte for
   byte (`2294cf0790b60e90114511285685bdf6`).
3. **`build.sh` swallowed apktool failures with `|| true`.** Fixed: the step runs with
   its output captured; the expected resource-compile failure is recognised from the log
   and the build continues only if all three dex files exist, are non-empty and parse
   with `dexdump`. Any other failure stops the build and prints apktool's log.
4. **The pipeline depended on hand-made files.** Fixed: `build.sh` runs the whole chain,
   original APK -> patched manifest -> patched table -> decode -> patches -> dex ->
   repack -> align -> sign, with every path a parameter.
5. **The README recorded none of this.** This section, plus the caveats below.

A third audit raised five more:

8. **Test-only activities in the release manifest.** `patch_manifest.py` now removes the
   three `androidx.test.core.app.InstrumentationActivityInvoker$*` activity elements and
   their intent filters from the binary manifest, by cutting their chunk range and fixing
   the file size. `--keep-test-activities` puts them back for a test build. The built APK
   reports one launchable activity instead of four.
9. **versionCode never changed.** `build.sh` writes a versionCode into the binary
   manifest on every build. `VERSION_CODE` pins an exact value; unset means the base
   APK's versionCode + 1, and the script prints which it used.
10. **Dropped files were called "unused" without proof.** Checked, and the audit was
    half right: the ONNX model asset is loaded at runtime by `SpenPdfAIModelLoader`, so
    it is back; the native library is declared as a platform native library and is not
    loaded by name anywhere, so it stays out.
11. **No single patch applier.** `patches/apply.sh` dry-runs every patch first, then
    applies them in order, stopping at the first failure.
12. **Build hardening.** `build.sh` refuses to run on a JDK below 17, passes
    `--ks-key-alias` explicitly, and `patch_manifest.py` fails hard on a provider
    authority it cannot map instead of silently leaving it alone.

A second audit raised two more:

6. **The keystore and its passwords were committed to a repository that is public.**
   The keystore is now out of git (`.gitignore` covers `keystore/`, `*.keystore`,
   `*.jks`), a copy is kept outside the repository, and `build.sh` takes `KEYSTORE`,
   `KS_PASS`, `KEY_ALIAS` and `KEY_PASS` from the environment with no defaults. This
   README explains how to create a keystore instead of publishing one, and warns that a
   new signing key cannot update an installed package in place. The old keystore is
   still in the working repository's history, so it must be treated as known.
7. **Permission references were not rewritten.** `patch_manifest.py` now rewrites
   `<permission>`, `<permission-group>`, `<permission-tree>`, `<uses-permission>`,
   `<uses-permission-sdk-23>`, provider `readPermission`/`writePermission`, and
   `android:permission` on components, always typed + raw. `tools/verify_manifest.py`
   checks the result: 188 permission and provider attributes, none referencing the old
   package, and it is a build step, so a regression fails the build.

## Known caveats

- `overridePendingTransition` set inside an activity affects the transitions that
  activity starts (opening another screen, or its own finish). It may not animate the
  activity's own entry from the launcher: that is the system's decision, and the API
  that would override it is missing from this device's framework.
- The `isMainUser` / Samsung-API stubs are deliberate compatibility choices, not fixes.
  Each changes behaviour on Samsung-only paths and needs per-screen testing; a stubbed
  call that returned real data on a Samsung-signed build now returns `true` or does
  nothing.
- The rebuilt dex files are dalvik 040 instead of the original 039 (see the
  `minSdkVersion` note). Harmless while `minSdk` is 36, but it is a difference from the
  original APK.
- An extra launcher icon still appears after install (unresolved).

## Signing

The keystore is not in this repository. Create your own once and keep it outside git:

```sh
keytool -genkeypair -v -keystore filemanager.jks -alias dbg \
  -keyalg RSA -keysize 2048 -validity 10000 \
  -storepass <store-password> -keypass <key-password> \
  -dname "CN=Android Debug,O=Android,C=US"
```

Then:

```sh
KEYSTORE=/path/to/filemanager.jks KS_PASS=... KEY_ALIAS=dbg KEY_PASS=... ./tools/build.sh
```

The build installed on the phone today uses a debug key with certificate SHA-256
`BB:9E:BB:9A:CA:85:F2:ED:FD:98:F7:0D:D5:24:2B:0E:CC:F7:43:9D:F0:E6:FF:D6:C4:C9:11:3C:82:DA:11:FF`.
That key is kept outside the repository; it is what makes in-place updates of the
installed package possible.

**Changing the signing key means the installed package cannot be updated in place.**
Android only accepts an update signed with the same certificate, so the app has to be
uninstalled and reinstalled, which loses its data and settings.

**The key that was once committed to the working repository must be treated as known.**
It was in that repository's history while the repository was briefly public, so anyone
who read it then has it. It is a debug key used only for this app's own installs and
stays in use for now. Any build handed to other people must be signed with a fresh
private key that has never been in a repository, with a plan for the uninstall/reinstall
that changing the key forces on every device that has the current build.

## Applying the patches

```sh
apktool d base.apk -o tree
cd tree
for p in ../patches/*.patch; do patch -p1 < "$p"; done
```

The patches use the `myfiles_dec/` and `mod/` prefixes of the original working copies,
so `-p1` strips the right component.
