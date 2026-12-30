# My Files rebuild (`com.moodahmad.filez.manager`) - change set

**No Samsung software is included in this repository.** The base Samsung My Files APK,
its decoded tree (smali, resources, assets), the patched binary manifest and resource
table, the signing keystore, and every built APK are deliberately absent. They are
Samsung's files, and publishing them would be redistribution. What is here is our own
work: the scripts, the smali patches and the notes needed to reproduce the changes on a
copy of the base application you own.

## Status (Dec 30, 2026)

Samsung My Files 15.6.03.3 (Android 16 / One UI 8) rebuilt as its own package
`com.moodahmad.filez.manager`, so it installs next to the system app instead of updating
it, without needing Samsung's signature.

- Installs and launches as a separate package.
- Files list loads; several parts of the UI are still missing or unstable.
- Manage storage no longer crashes; the entry takes the app's own unsupported path
  (see below).
- Activity transitions are applied by the app itself (see below).
- Open question: an extra launcher icon appears after install (unresolved).

## What is in here

| Path | What it is |
| --- | --- |
| `tools/axml.py` | parser/builder for the binary Android XML (AXML) manifest, including its string pool |
| `tools/patch_manifest.py` | rewrites the package name, provider authorities and declared permission names in the binary manifest |
| `tools/build.sh` | the build: rebuild the dex from a decoded tree, repack the original APK with the patched manifest/resources, align and sign |
| `patches/` | five smali patches, applied to the decoded tree with `patch -p1` |

`tools/build.sh` expects files this repository does not ship: `base/<original>.apk`,
`tree/` (the decoded project), `resources/AndroidManifest.xml`,
`resources/resources.arsc`, `tools/apktool.jar` and `keystore/<debug>.keystore`. Point it
at your own copies.

## Pipeline

1. `apktool d` the original APK once (pristine copy).
2. Apply the patches in `patches/` to the decoded tree with `patch -p1` from the tree
   root. They apply cleanly to a fresh decode of 15.6.03.3.
3. `apktool b` the tree. Resource compilation is not used: the APK is repacked from the
   original, so only the `classes*.dex` output of this step matters.
4. Repack the **original** zip, substituting `AndroidManifest.xml` (patched binary),
   `resources.arsc` (patched table) and the three dex files, and dropping `SEC-INF/*`,
   the original signatures and two large unused assets. Native libraries come from the
   original APK this way.
5. `zipalign -p -f 4`, then `apksigner sign` with the same debug key for every build.

Toolchain: JDK 17, apktool 2.11.1, Android build-tools 34+ (`zipalign`, `apksigner`),
python3. No Gradle, no Android SDK build.

## Identity patching: two bugs that cost hours

`tools/patch_manifest.py` rewrites the package name, provider authorities and declared
permission names in the binary manifest. Two things must both be rewritten:

1. **The typed value and the raw value.** Every string attribute in a binary AXML stores
   its value twice: the typed `data` index and a `rawValue` string index. Android's
   installer reads the raw one. Patching only `data` leaves the original package name in
   the file and `pm install` answers
   `INSTALL_FAILED_UPDATE_INCOMPATIBLE: Existing package com.sec.android.app.myfiles`.
   The script normalises every string attribute so raw == typed.
2. **`SEC-INF/buildinfo.xml`.** Samsung ships signed build metadata inside the APK that
   names the original package. It must be deleted, otherwise the device still resolves
   the APK to the system package and install fails the same way.

`resources.arsc` carries the package name too and is patched separately.

Component class names are left untouched, so layouts and resource references still
resolve.

## Samsung-only APIs that kill the process

Each of these throws `SecurityException` or `NullPointerException` for an app without
Samsung's signature:

| Call | Fix |
| --- | --- |
| `MenuAppUpdateChecker.checkAppUpdate` / `checkAppUpdateStates` | stubbed to `return-void` (`patches/smali_classes3_..._MenuAppUpdateChecker.patch`) |
| `tl.x1.l(Context)` = `isMainUser()` -> `UserManager.semGetSemUserInfo` (needs `QUERY_USERS`) | stubbed to return `true` (`patches/smali_classes3_tl_x1.patch`) |
| `xm.q.a(Context)` -> `SemEventDelegationManager` via `SemUnionManager` | stubbed to `return-void` (`patches/smali_classes3_xm_q.patch`) |
| Manage storage -> Samsung Settings `MyFilesProvider` | support check forced to the unsupported branch (`patches/smali_classes3_rl_d_manage_storage.patch`) |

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

inside the controller's coroutine, and kills the process. The crash path is
`ManageStorageHomePage.onCreateController` -> `li.d.create` -> `rk.b.<init>` -> the
coroutine body in `am/c.smali` (`loadHomeSummary`), which queries the provider.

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
16, `SDK_INT` 36) the framework does not ship
`setOverrideActivityTransition(III)V` at all; calling it throws

```
java.lang.NoSuchMethodError: No virtual method setOverrideActivityTransition(III)V in
class Landroid/app/Activity; or its super classes
```

and killed the app. An `SDK_INT` guard does not help, because the method is absent from
`framework.jar`, not merely new.

Note what `overridePendingTransition` can and cannot do: set inside an activity it
affects the transitions that activity starts (opening another activity, or its own
finish). The launcher-to-app open animation is decided by the system.

## Applying the patches

```sh
apktool d base.apk -o tree
cd tree
for p in ../patches/*.patch; do patch -p1 < "$p"; done
```

The patches use the `myfiles_dec/` and `mod/` prefixes of the original working copies,
so `-p1` strips the right component.
