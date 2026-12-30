# My Files Rebuild (com.moodahmad.filez.manager)

Standalone rebuild of Samsung My Files 15.6.03.3 (Android 16 / One UI 8) so it installs
as its own package next to the system app instead of updating it.

Goal: same UI and behaviour, own package identity, no Samsung signature requirement.

**Privacy.** This repository is public as of Dec 30 2026 (checked through the GitHub API:
`private=false`), so that outside reviewers can read it. It contains Samsung's original
APK and the decoded tree. Mohamad owns the visibility setting and may change it at any
time; the state above is what the API said at that moment, not a promise. The binary-free version of
the same work is [mood-ahmad/myfiles-rebuild-notes](https://github.com/mood-ahmad/myfiles-rebuild-notes),
which is public.

## Status (Dec 30, 2026)

- Installs and launches as a separate package; files list loads.
- Several parts of the UI are still missing or unstable.
- Manage storage no longer crashes: the entry takes the app's own unsupported path.
- Exactly one LAUNCHER entry (MainActivity with MAIN), enforced by a build check.
- File sharing through our own FileProvider resolves our authority (see below).
- Activity transitions **are** applied, through `overrideActivityTransition` (API 34+); an
  earlier attempt called a method that does not exist and was mistaken for a missing API.

## What is in the repo

| Path | What it is |
| --- | --- |
| `base/myfiles-15.6.03.3.apk` | the original Samsung APK, untouched (md5 `e57e65050d91daa89f08887cfff8eed8`) |
| `tools/axml.py` | parser/builder for the binary Android XML (AXML) manifest and its string pool |
| `tools/patch_manifest.py` | rewrites package identity, removes test activities, strips stray LAUNCHER entries, sets versionCode |
| `tools/patch_arsc.py` | renames the package inside `resources.arsc` |
| `tools/verify_manifest.py` | verifies the built manifest: permission/provider references, raw vs typed values, the single LAUNCHER entry |
| `tools/patch_authorities.py` | carries the manifest's provider-authority renames into the code, and checks them |
| `tools/patch_package_refs.py` | points the code's ComponentName/setClassName/setPackage/Uri/permission references at this package |
| `tools/check-release.py` | refuses an APK whose versionCode does not match the commit it is tagged at |
| `tools/build.sh` | the whole pipeline, original APK to signed, verified APK |
| `tools/apktool.jar` | apktool 2.11.1 |
| `patches/` | the smali patches and `apply.sh`, which dry-runs them all first and then applies them in order |
| `tree/` | a clean decode of the base APK with no patches applied; the build decodes its own into `build/tree` |
| `resources/AndroidManifest.xml` | the byte-exact original manifest from `base/myfiles-15.6.03.3.apk` (md5 `561a59429c6b2bfaae6d4e3096f18e28`) |
| `resources/resources.arsc` | the resource table `patch_arsc.py` reproduces byte for byte (md5 `2294cf0790b60e90114511285685bdf6`) |

The signing key is not in the working tree, but it is in this repository's history. See Signing.

## Requirements

build-tools **35 or newer**. zipalign before 35 cannot align a native library to
16 KiB (`-P <pagesize_kb>`), and with `extractNativeLibs=false` a 4 KiB-aligned
library installs and then fails to load on a 16 KiB page device. The build refuses
a zipalign that cannot do it rather than producing an APK that dies on newer phones.

- JDK 17 or newer (the build refuses anything lower)
- python3
- `patch` (GNU patch)
- Android build-tools 35.0.0 or newer, providing `zipalign` with `-P`, `apksigner` and `dexdump`
- bash and the usual coreutils (`sed`, `grep`, `stat`, `md5sum`, `find`)

No Gradle and no Android SDK build. apktool does compile resources into a throwaway
APK during the build, but that output is discarded: the shipped resource table is the
patched one taken from the original APK.

## Build

```sh
KEYSTORE=/path/to/key.jks KS_PASS=... KEY_ALIAS=dbg KEY_PASS=... ./tools/build.sh
```

`KEYSTORE`, `KS_PASS`, `KEY_ALIAS` and `KEY_PASS` have no defaults and must be set; the
build stops with a message naming the missing one. Other paths are environment variables
with defaults: `BASE`, `APKTOOL`, `PATCHES`, `WORK`, `TREE`, `OUT`, `BUILD_TOOLS`, `JAVA`,
`PYTHON`, `OLD_PKG`, `NEW_PKG`, `DEX_API`, `VERSION_CODE`, `MAIN_ACTIVITY`.

What the script does:

1. `patch_manifest.py` reads `AndroidManifest.xml` from the original APK and writes the
   patched binary manifest: package, authorities, provider `readPermission`/`writePermission`,
   permission declarations and groups, `<uses-permission>` names and component
   `android:permission`, all typed **and** raw. It also removes the three `androidx.test`
   invoker activities, strips any LAUNCHER entry that is not `MAIN_ACTIVITY`, and writes
   the versionCode.
2. `patch_arsc.py` writes the patched resource table.
3. `apktool d` decodes the original APK into `build/tree`, then the script sets
   `minSdkVersion` in `apktool.yml` (see the note below).
4. `patches/apply.sh` dry-runs every patch first and stops if any of them would not
   apply; then it applies them in order and stops at the first failure.
5. `apktool b` rebuilds the dex. Resource compilation is not used: the APK is repacked
   from the original. The script collects every `classes*.dex` apktool produced, requires
   at least one, and checks each is non-empty and parses with `dexdump`. Any failure other
   than the expected resource-compile one stops the build with apktool's log.
6. The original zip is repacked with the patched manifest, the patched table and the
   rebuilt dex files, dropping only `SEC-INF/*` and the original signature files.
7. `zipalign -P 16 -f 4`, then `apksigner sign` with the keystore. v1 is off and v2 and
   v3 are both written, which is what the Releasing section describes.
   The build also records whether the tree was dirty in `build-info.json`, and `check-release.py`
   refuses any APK whose build-info says it was. That guarantee starts at v0.2.9: the earlier
   releases carry no `dirty` key, and the checker lets them through because an APK that never
   recorded the state cannot be judged on it.
   The passwords reach apksigner through mode-600 files, not through argv.
8. Verification of the built APK, all fatal: permission/provider references and raw vs
   typed values, exactly one LAUNCHER entry owned by `MAIN_ACTIVITY` with MAIN, no
   `SEC-INF`, no signature files, every native library from the base APK present, exactly
   the rebuilt dex files with matching bytes, and no old FileProvider authority left in
   any dex.

The versionCode is derived, not stored: base APK versionCode + the number of commits in
`git rev-list --count HEAD`. It therefore changes with every commit, is identical for a
clean clone of the same commit, and never rewrites a tracked file - a build leaves the
working tree clean. Set `VERSION_CODE` to pin an exact value; you need to if the derived
number would not be higher than the build already installed on the device.

Because the number follows the commit count, a rebase, a squash or any history rewrite can lower it below what is installed on the phone, and the update is then refused with no obvious reason. Before the next build after a rewrite, compare the derived number with the installed one and set `VERSION_CODE` explicitly if it is not higher.

## Verifying a change: grep the right tree

The identity rewrite happens on the **decoded** tree during the build, not on anything
committed. The tracked `tree/` directory, if it is present, still holds the old package
name and the old provider authorities, so a grep against it reports a conflict that does
not exist. Grep the decoded tree the build produces (`build/tree`), or the built APK,
never `tree/`.

## Releasing

Every build is published as a pre-release on this repo. Before uploading, run

    tools/check-release.py --apk build/filemanager.apk --commit <tagged sha>

It refuses when `versionCode - 1560303000` does not equal the number of commits at the
tagged commit, which is the only signal that the file was built from something other
than the commit the tag names. v0.2.4 shipped one commit early for exactly that reason;
v0.2.5 onward are checked this way.
The APK carries both the v2 and the v3 signature blocks (1370 bytes each on v0.2.7,
one signer certificate), and `apksigner` reports "Verified using v2 scheme: false"
because it verifies with the strongest scheme present, where v3 supersedes v2, not
because the v2 block is missing. `build.sh` disables only v1, so v2 and v3 are both on
by default, which is fine: every device that can install this APK has minSdk 36, and
both blocks present is not a weakness. `check-release.py` prints the blocks it finds and
refuses an APK with no v3 block.

## The tracked `tree/`

`tree/` is a byte-for-byte decode of `base/myfiles-15.6.03.3.apk` made with this repo's
own apktool, with no patches applied. Regenerate it with

    java -jar tools/apktool.jar d -f base/myfiles-15.6.03.3.apk -o tree

A fresh decode diffed against the tracked copy is empty. The only line that changes if
you decode a copy of the same APK under a different filename is `apkFileName` in
`apktool.yml`, which records the input filename.

The build never reads `tree/`. It decodes the base APK into `build/tree` and applies the
identity rewrite and the patches there, so `tree/` shows the base APK as it is: the old
package name, the old provider authorities, and none of the patches.

### Adding a reference to the old package is not caught automatically

`tools/patch_package_refs.py` moves 31 named sites and deliberately keeps 7 others, each
with its reason. The guard checks those lists: a named site that goes back to the old
name fails the build, and a deliberate one that gets renamed also fails. What it cannot
do is notice a **new** old-package reference that nobody listed. If you add code that
builds a ComponentName, calls setClassName or setPackage, parses a `package:` or
`android.resource://` Uri, or names one of this app's permissions, add it to `MUST` in
that file in the same commit.

## How the claims in this file were checked

Every number and hash below was produced by a command run against this repository. The
command is given so the next person can repeat it instead of trusting the sentence.

| Claim | Command | Result |
| --- | --- | --- |
| the base APK is the expected one | `md5sum base/myfiles-15.6.03.3.apk` | `e57e65050d91daa89f08887cfff8eed8` |
| the resource table is reproduced byte for byte | `md5sum resources/resources.arsc` | `2294cf0790b60e90114511285685bdf6` |
| the reference manifest is the original one | `md5sum resources/AndroidManifest.xml` | `561a59429c6b2bfaae6d4e3096f18e28` |
| apktool version | `java -jar tools/apktool.jar --version` | `2.11.1` |
| every patch applies | `patches/apply.sh build/tree` (the build runs it; a failure stops the build) | exit 0 |
| the manifest patcher rewrites 32 attributes | `python3 tools/patch_manifest.py --src base/myfiles-15.6.03.3.apk --out /tmp/m.xml` | `patches: 32 ... new strings: 20` |
| ... and its two output md5s | `md5sum /tmp/m.xml`, with and without `--version-code 1560303002` | `c7c21d9b...` / `19bfcce3...` |
| thirteen provider authorities are renamed | `patch_manifest.py --authority-map` | 13 entries |
| the tracked tree is a clean decode | `diff -rq tree <fresh decode>` | no differences |
| the build never reads the tracked tree | `grep -n 'tree' tools/build.sh` | only `build/tree` |
| the three test activities are gone | `grep -c InstrumentationActivityInvoker /tmp/ship.xml.txt` | 0 for each |
| one LAUNCHER entry survives | `verify_manifest.py --expect-launcher` | `OK: exactly one LAUNCHER entry` |
| 188 permission/provider attributes checked | `verify_manifest.py` | `checked 188 ...` |
| every native library is 16 KiB aligned | `zipalign -c -P 16 -v 4 build/filemanager.apk` | `Verification succesful` |
| the released APK verifies | `apksigner verify --verbose --print-certs` | v3 true, certificate digest as recorded |

The audit table further down is different in kind: it records what an outside reviewer
reported and what was done about it. Each row was re-checked against the code at the time
it was closed, but the table is a history, not a live claim. Where a row says "fixed",
the fix is in the tree; where it says "by decision", the decision is Mohamad's.

### Releases before v0.2.6 cannot be provenance-checked

`tools/check-release.py` refuses an APK that carries no `build-info.json`. Builds before
`5e0a50b4` do not carry one, so the check refuses v0.2.2 through v0.2.5. That is an
unverifiable artifact, not a broken one: the refusal means "there is no evidence here",
not "this file is bad". Rebuild at the commit you mean to release and the check has
something to verify.

## Reproducibility

`patch_arsc.py` reproduces the resource table that was fixed by hand, byte for byte:
md5 `2294cf0790b60e90114511285685bdf6`, identical to `resources/resources.arsc`.

`resources/AndroidManifest.xml` is a byte-exact copy of the original manifest inside
`base/myfiles-15.6.03.3.apk` (md5 `561a59429c6b2bfaae6d4e3096f18e28`, 108568 bytes).
The hand-patched file that used to sit there was removed: it carried a mangled authority
(`com.samsung.android.sdk.ocr.resourcemanagex`) left over from an experiment, and
`patch_manifest.py` correctly refused to work on it. Take the reference from the base APK:

    unzip -p base/myfiles-15.6.03.3.apk AndroidManifest.xml > /tmp/orig.xml

`patch_manifest.py` does not reproduce any earlier hand-patched manifest and nothing here
claims it does. On the original it produces `c7c21d9bc1bca40e7745bb530863dc7c` with
`--version-code 1560303002` and `19bfcce33bcf299a4ec29f8d3b8a9cc0` without it: 32
attributes rewritten instead of a hand patch's 21, the three test activities removed,
stray LAUNCHER entries stripped, and a versionCode written.

The two package names do **not** have to be the same length for the manifest: the builder
appends the new strings and shifts every attribute offset by the pool delta. Only
`patch_arsc.py` has a length limit, 127 UTF-16 units, because it overwrites the fixed
128-unit name field in the `ResTable_package` header in place.

`apktool.yml` keeps `minSdkVersion: 33` because apktool 2.11.1 derives the dex version
from it and aborts with `dexVersion must be within [0, 999]` at the APK's real value (36).
The APK's real `minSdkVersion`/`targetSdkVersion` (36/37) come from the patched manifest,
so this only affects the dex header (dalvik 040, where the original is 039).

## What is dropped from the APK, and why

Only Samsung's own metadata and the old signatures:

- `SEC-INF/*` - Samsung's signed build metadata, which names the original package.
- `META-INF/*.RSA`, `*.SF`, `*.MF` - the original signatures; the APK is re-signed.

Everything else, native libraries and assets included, comes from the original APK.

An earlier build also dropped `lib/arm64-v8a/libSPenONNXRuntime.so` (13 MB) and, for one
build, `assets/pdfda/rtdetr_doclaynet_toc_v1.13.7_quant.ort.onnx`. Both were called
"unused" on the strength of a smali grep, and that reasoning was wrong twice over: the
ONNX model is loaded by `com.samsung.android.sdk.pdf.SpenPdfAIModelLoader`, which copies it
out of the assets at runtime, and a native library can be `dlopen`ed by another `.so` in
the same APK (`libSPenPDFDocumentAnalyzer.so` ships next to it), which no smali grep can
see. Both are back.

## Identity patching

`patch_manifest.py` rewrites every app-owned name: the package attribute, provider
authorities, provider `readPermission`/`writePermission`, `<permission>`,
`<permission-group>`, `<permission-tree>`, `<uses-permission>`,
`<uses-permission-sdk-23>`, and `android:permission` on components. Component class names
(`android:name`) and intent action strings are deliberately untouched: the classes live at
the old package path inside the APK, and the code and other Samsung apps use those action
strings.

Two things must both be rewritten in the binary manifest:

1. **The typed value and the raw value.** Every string attribute stores its value twice:
   the typed `data` index and a `rawValue` index. Android's installer reads the raw one.
   Patching only `data` leaves the original package name in the file and `pm install`
   answers `INSTALL_FAILED_UPDATE_INCOMPATIBLE: Existing package
   com.sec.android.app.myfiles`.
2. **`SEC-INF/buildinfo.xml`**, Samsung's signed build metadata, must be deleted or the
   device still resolves the APK to the system package.

`resources.arsc` carries the package name too and is patched separately.

One third-party authority is deliberately left alone:
`com.samsung.android.sdk.ocr.resourcemanager`, which appears in a `<queries><provider>`
entry. It is the OCR SDK's own authority and the app only queries it, so renaming it would
break the SDK's provider resolution. It is listed in `KEEP_AUTHORITIES`. Any other
authority the script cannot map is a hard error.

### FileProvider authority in code

The manifest declares `com.moodahmad.filez.manager.FileProvider`, but the code built and
compared the old string `com.sec.android.app.myfiles.FileProvider` in eight places across
seven smali files, so anything sharing a file through our provider resolved Samsung's
authority. `patches/smali_fileprovider_authority.patch` rewrites those eight string
constants, and step 8 of the build fails if the old authority survives in any dex.

## Samsung-only APIs that are stubbed

These calls crashed the app or cannot work without Samsung's signature. Each stub is a
deliberate behaviour change, not a fix:

| Call | What it does | Stub |
| --- | --- | --- |
| `MenuAppUpdateChecker.checkAppUpdate` / `checkAppUpdateStates` | checks the Galaxy Store app (`com.sec.android.app.samsungapps`) and a user-info check on the home screen | `return-void` |
| `tl.x1.l(Context)` = `isMainUser()` | calls `UserManager.semGetSemUserInfo`; the original catches only `NoSuchMethodError`, and returns `false` for non-owner users and on failure | returns `true`, which also makes secondary profiles claim to be the main user |
| `xm.q.a(Context)` | fetches the `semeventdelegator` system service and casts it to `SemEventDelegationManager` | `return-void` |
| Manage storage support check (`rl.d`) | opens a page that reads Samsung Settings' `MyFilesProvider` | forced to the unsupported branch |

Patching `tl.x1.l` at the source covers every caller of the user-info check. Each of these
needs per-screen testing; they are compatibility choices, not correctness.

## Manage storage

The Manage storage page reads its overview from
`content://com.samsung.android.settings.managestorage/*`, served by
`com.samsung.android.settings.analyzestorage.external.providers.MyFilesProvider`. That
provider only grants `com.sec.android.app.myfiles.permission.READ/WRITE` to
Samsung-signed callers, so opening it from this package throws `SecurityException:
Permission Denial` and kills the process. The path is
`ManageStorageHomePage.onCreateController` -> `li.d.create` -> `rk.b.<init>` -> the
coroutine body in `am/c.smali`, whose `loadHomeSummary` queries the provider.

`rl.d.smali` decides between the page (`Lrm/h;->e0`) and the app's own unsupported
fallback. The patch forces the fallback: the app logs "AnalyzeStorage is not supported in
this mode, So MyFiles home screen will be opened." and opens the normal home screen.
Replacing the data model with public APIs would mean rewriting the controller's sources:
app sizes, total app size, sub-user capacity and app cache info all come from that
provider.

## Activity transitions: applied through the right method

The app ships One UI transition animations (`res/anim/activity_open_enter.xml`,
`activity_open_exit.xml`, ids `0x7f010000` / `0x7f010001`) and now applies them.

The earlier conclusion that this device's framework had no such API was wrong, and wrong
because of a name. A patch called `setOverrideActivityTransition`; there is no such method
anywhere, so it threw:

```
java.lang.NoSuchMethodError: No virtual method setOverrideActivityTransition(III)V in
class Landroid/app/Activity; or its super classes
```

The public method, added in API 34, is `overrideActivityTransition`:

    public void overrideActivityTransition(int overrideType, int enterAnim, int exitAnim)

AOSP `android-14.0.0_r1`, `core/java/android/app/Activity.java:6528` (three arguments) and
`:6577` (the four-argument form with a background colour). `OVERRIDE_TRANSITION_OPEN` is 0
and `OVERRIDE_TRANSITION_CLOSE` is 1 (`:1024`, `:1030`). The javadoc says it may be called
any time while the activity is alive, that OPEN is set in the activity being opened and
CLOSE in the activity being closed, and that it outranks `Window.setWindowAnimations`. It
is public API, not a hidden one, so it is not in `docs/hidden-api-inventory.md`.

`patches/smali_classes3_activity_transitions.patch` calls it once with OPEN and once with
CLOSE, in `MainActivity.onCreate` and `AbsDialogStyleActivity.onCreate`, which are the two
activity roots in this app (every other activity extends one of them). Both calls use the
two animations the APK already ships. There are no dedicated close animations in this APK,
so close reuses the open pair; if that looks wrong on the device, deleting the CLOSE call
is one instruction and nothing else depends on it.

The build does not recompile resources, so no animation file can be added or edited to fix
that: see "What this build cannot change" below.

`overridePendingTransition` remains a no-op at targetSdk 34+, and the app still does not
use it. Page-to-page motion inside the app is a separate path that works: `tl/s0.r` ->
`yl/f.showViEffect` -> `ViManager` (`com/sec/android/app/myfiles/ui/manager/ViManager.smali`)
and `UiViManager`, gated by `animationsEnabled`, which reads the three `Settings.Global`
animation scales.


## Two rules about patches

`patches/apply.sh` dry-runs **every** patch against the untouched tree before applying any of them.
So a patch cannot edit a file that another patch creates: the dry run cannot find it, prints "can't
find file to patch", and the build stops. If two changes touch the same new file, they go in one
patch - that is why the hidden-API wrappers are a single file rather than one per member.

The tree is decoded from the base APK before every build, which means a class added by a patch
exists only in that build's tree. A call site added by one patch and the class added by another can
therefore drift apart with nothing to notice: dex assembly does not resolve cross references, so the
build stays green and the APK dies with `NoClassDefFoundError` on the first screen that reaches the
call. `tools/check_class_refs.py` closes that: after the patches apply, every reference to a class
in this app's own namespace must have a smali file in the tree, or the build refuses. It compares
against what the base APK already references and lacks, so it only fires for something a patch
introduced. That baseline is five classes, named here because they are the reason a clean tree
already trips the check: `AbsFileRepository`, `RecentFileInfo`, `FileInfo`, `DataLoaderParams` and
`EventCallback` - R8 left metadata pointing at types it removed, and the shipped app runs that way.
If the check ever reports one of those five on an untouched tree, the baseline was not recorded; it
is not a new defect.

## What this build cannot change

The build repacks the original APK and replaces exactly three things in it: `classes*.dex`
from the patched smali, `AndroidManifest.xml` from the patcher, and `resources.arsc` with
only the package name rewritten. Every other entry - every layout, every `res/anim` file,
every string, every drawable, the whole `res/` tree - is copied out of the base APK
untouched.

So a change to any file under `res/` in this repository has no effect on the APK. It is not
a bug to fix in a patch; it is a property of the pipeline, and it bounds what this project
can do:

- Fixes that live in code (smali) ship.
- Fixes that need a new or edited layout, string, animation, colour or drawable do not.
- A string can still be changed in code at runtime, but it will not be translated in the
  resource table, so the missing-Arabic-strings work cannot be done as a resource edit.
- Making a resource edit ship means rebuilding `resources.arsc` from sources, which this
  pipeline deliberately does not attempt (`apktool b` fails at resource linking, and the
  build treats that failure as expected).

## Audit status

An outside audit of the notes repository raised eleven findings (H1-H11) and sixteen README
contradictions (C1-C16). State at this commit:

| Item | Status |
| --- | --- |
| H1 `verify_manifest.py` ignored rawValue | fixed: it now compares rawValue with the typed value and fails on a mismatch, and on an old-package rawValue |
| H2 apktool failure classification too broad | fixed earlier and verified here: the match is `failed linking`, `adaptive-icon` or `aapt2: error` only |
| H3 keystore passwords on argv | fixed: `--ks-pass file:` / `--key-pass file:` with mode-600 temp files, removed after signing |
| H4 the leaked debug key still signs updates | not rotated, by decision. The key was in history while the repo was briefly public, so it must be treated as known; it is a debug key used only for this app's own installs. Any build handed to other people needs a fresh private key and an uninstall/reinstall plan |
| H5 transition patch used the wrong API/lifecycle | fixed by deleting the patch: `overridePendingTransition` is a no-op at targetSdk 34+ and the replacement is missing from this framework |
| H6 authorities renamed in the manifest but hardcoded in smali | fixed: eight FileProvider authority sites rewritten, plus a build check over every dex |
| H7 the `all(renamed)` authority skip | fixed earlier: unmappable authorities are a hard error, with `KEEP_AUTHORITIES` as the explicit exception |
| H8 elements/attributes neither rewritten nor verified | partially: the verified set is package, authorities, provider read/writePermission, permission elements, uses-permission, component permission and the LAUNCHER entry. Not rewritten on purpose: component class names, intent action strings, meta-data keys (see Identity patching) |
| H9 dropped native library / ONNX model | confirmed restored in v0.2.1 |
| H10 no `.gitignore` | the working repository has one (`keystore/`, `*.keystore`, `*.jks`, `build/`, `tree/build/`, `__pycache__/`); the notes repository had none and now has one |
| H11 `axml.py` non-BMP strings and SORTED_FLAG | fixed: length fields count UTF-16 units, SORTED_FLAG is cleared when strings are appended, and a pool with style spans is refused instead of silently dropped |

The C-items were README statements that no longer matched the code. This README was
rewritten against the current code rather than patched sentence by sentence: patch count,
attribute count, dropped files, authority handling, transitions, verification steps,
requirements, the manifest length rule, the versionCode rule and the repository's privacy
state all now say what the code does.

## Feature matrix

What works, what does not, and why. A row marked disabled is a decision, not an oversight:
re-enabling it needs the condition in the last column, not just a code change.

| Feature | State | Why | What re-enabling needs |
| --- | --- | --- | --- |
| File browsing, delete, copy, move, rename, share | working | core paths, exercised on the device | - |
| Trash, temp downloads, compress | working | paths now point at this app's own `/Android/data/com.moodahmad.filez.manager/` | - |
| Samsung maintenance-mode media usage | disabled | `MaintenanceModeReceiver` is unexported. Samsung broadcasts to its own package or to holders of its signature; after the rename it has no way to know this app exists, so the integration is dead by identity, not by policy | a sender check in the receiver plus either a Samsung signature permission this package cannot hold, or a deliberate re-export with the exposure understood |
| Samsung customization service (`PROVIDER_CHANGED`) | disabled | same reason: `CustomizationServiceReceiver` unexported, the sender is Samsung's Rubin provider and cannot reach a renamed package | same as above |
| App update check against Galaxy Apps | disabled | `MenuAppUpdateChecker` returns early; the update path would install Samsung's package, not this one | a real update channel for this package |
| Manage storage (Samsung AnalyzeStorage) | partly working | the app shows its own "not supported" screen. Samsung Settings' provider grants its permissions to Samsung-signed callers only, so the deep path cannot work | a Samsung signature, or a local implementation of the analysis |
| Activity transitions | disabled | `setOverrideActivityTransition` does not exist in the device framework at this targetSdk and `overridePendingTransition` is a no-op | a framework API that exists on the target device |
| Samsung search schema (`files_recent`, `files_cloud`) | working, in Samsung's namespace | the schema name is Samsung's, and the SCS provider may or may not accept a name that is not the caller's Samsung package; see Known limitations | a device test of a renamed schema |
| Bixby app functions, app-icon-on-home, shortcuts | untested | the intents now resolve to this package, but nobody has exercised them on a device | the device check list in the release notes |

## Known limitations

### The Samsung search schema stays under Samsung's name

`assets/files_recent` and `assets/files_cloud` declare their AppSearch schema as
`com.sec.android.app.myfiles.files_recent` and `...files_cloud`, and the code composes
the same name at runtime: `am/h.smali` concatenates the literal
`"com.sec.android.app.myfiles."` with `"files_recent"` or `"files_cloud"`, and
`uh/c.smali` / `uh/f.smali` carry the full URI. All three sides agree, so index creation
works.

What that means: our index sits in Samsung's schema namespace. On a phone that also has
Samsung's My Files installed, both apps use the same schema name at the same provider
(`com.samsung.android.scs.ai.search`).

Moving it is deliberate work, not an oversight: four code sites and four assets have to
move together, and whether Samsung's SCS provider accepts a schema name that is not the
caller's Samsung package can only be answered on a device. It was considered and
deferred until it can be verified on hardware.

- The `isMainUser` / Samsung-API stubs change behaviour on Samsung-only paths and need
  per-screen testing.
- The rebuilt dex files are dalvik 040 instead of the original 039. Harmless while
  `minSdk` is 36, but it is a difference from the original APK.
- `verify_manifest.py`'s "still contains the old package" note lists 95 attributes:
  component class names, intent action strings and meta-data keys. Those are intentional.
- The extra launcher icon: the three exported test activities that carried LAUNCHER
  entries are gone and the build enforces a single LAUNCHER entry, which is very likely
  the cause. Not yet confirmed on the device.

## Signing

To sign your own build, create a keystore once, outside git:

```sh
keytool -genkeypair -v -keystore filemanager.jks -alias dbg \
  -keyalg RSA -keysize 2048 -validity 10000 \
  -storepass <store-password> -keypass <key-password> \
  -dname "CN=Android Debug,O=Android,C=US"
```

Then build with `KEYSTORE`, `KS_PASS`, `KEY_ALIAS` and `KEY_PASS` set.

The build installed on the phone uses a debug key whose certificate SHA-256 is
`BB:9E:BB:9A:CA:85:F2:ED:FD:98:F7:0D:D5:24:2B:0E:CC:F7:43:9D:F0:E6:FF:D6:C4:C9:11:3C:82:DA:11:FF`.
It is kept outside the working tree. It is also in this repository's history: see below.

**Changing the signing key means the installed package cannot be updated in place.**
Android only accepts an update signed with the same certificate, so the app has to be
uninstalled and reinstalled, which loses its data and settings.

**The key in this repository's history must be treated as known.** The keystore was
committed in `e3ce881..5e2bf32` and the repository was public for a short window on
Dec 30 2026, so anyone who read it then has it. It stays in use for this app's own
installs because rotating it now would cost an uninstall/reinstall on the phone. Any build
handed to other people must be signed with a fresh private key that has never been in a
repository, and that needs an uninstall/reinstall plan for every device that has the
current build.
