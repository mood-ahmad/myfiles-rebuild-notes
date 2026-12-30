# Hidden and Samsung-private API calls

Every call this app makes into a class that is **not** in the APK, filtered to the two kinds that
can fail on a device the app was not built for:

- **hidden framework**: a method on an `android.*` class whose name starts with `sem`/`Sem`.
  Non-SDK interface restrictions apply to this app exactly as to any third-party app: with
  targetSdk 37, a member on the platform's blocked list throws `NoSuchMethodError` at the call
  site, one on the warned list logs and still runs. Which list a member is on is a property of
  the device's platform, not of this repository, so the status column says what to check rather
  than guessing.
- **Samsung platform class**: a `com.samsung.*` or `com.sec.*` class that is not bundled in the
  APK. Present on Samsung devices, absent elsewhere; a missing class is `NoClassDefFoundError`.


How this list was produced, and why the distinction matters: the set of classes the APK
actually contains is every `.class` descriptor defined in the three smali roots; an external
call is any `invoke-*` in `com/sec/android/app/myfiles/**` whose target is outside that set.
That is what separates **bundled Samsung SDK code** - SpenPdfViewer, VexFwk, the hover-popup
classes and the rest, which ship inside the APK and cannot go missing - from a **hidden
platform API**, which is a member of a class the device provides. Only the second kind can
fail at a call site. Counting "Samsung calls" without that split overstates the exposure by
an order of magnitude, which is what happened in the room's "21 calls" figure: the 21 is right
as distinct hidden framework members, and it is not 21 call sites.

## Hidden framework APIs (21)

| Member | Signature | Sites | Files |
| --- | --- | --- | --- |
| `android.app.Activity.semOverridePendingTransition` | `(II)V` | 1 | `BixbyActivity$showNetWorkSettingDialog$1.smali` |
| `android.app.Dialog.semSetAnchor` | `(Landroid/view/View;)V` | 1 | `DialogUtils$setDialogAnchorView$1.smali` |
| `android.app.Dialog.semSetAnchor` | `(II)V` | 5 | `DialogUtils.smali` |
| `android.app.Dialog.semSetAnchor` | `(Landroid/view/View;I)V` | 1 | `DialogUtils.smali` |
| `android.content.pm.PackageManager.semGetApplicationIconForIconTray` | `(Landroid/content/pm/ApplicationInfo;I)Landroid/graphics/drawable/Drawable;` | 3 | `FreeUpSpaceListItemAdapter.smali`, `ManageStorageOtherAppListAdapter.smali`, `ManageStorageSubListInterface.smali` |
| `android.content.res.Configuration.semIsPopOver` | `()Z` | 6 | `NetworkStorageManageActivity.smali`, `SettingAboutMyFiles.smali`, `SettingHome.smali`, `LayoutUtils.smali`, `ScreenUtils.smali` |
| `android.os.UserHandle.semGetMyUserId` | `()I` | 2 | `MyFilesProvider.smali`, `SettingsIndexablesProvider.smali` |
| `android.text.TextUtils.semGetPrefixCharForSpan` | `(Landroid/text/TextPaint;Ljava/lang/CharSequence;[C)[C` | 1 | `SpannableTextView.smali` |
| `android.view.View.semGetHoverPopup` | `(Z)Lcom/samsung/android/widget/SemHoverPopupWindow;` | 1 | `AirViewImp.smali` |
| `android.view.View.semRequestAccessibilityFocus` | `()Z` | 2 | `SourceFilterLayout.smali`, `AccessibilityUtils.smali` |
| `android.view.View.semSetBlurInfo` | `(Landroid/view/SemBlurInfo;)V` | 1 | `AbsDialogStyleActivity.smali` |
| `android.view.View.semSetHoverPopupType` | `(I)V` | 2 | `AirViewImp.smali`, `AirViewListenerHelper.smali` |
| `android.view.View.semUpdateClipData` | `(Landroid/content/ClipData;)Z` | 1 | `DragHelper.smali` |
| `android.view.ViewGroup$MarginLayoutParams.semSetMarginsRelative` | `(IIII)V` | 2 | `HomeCategoryAdapter.smali`, `RecentAdapter.smali` |
| `android.view.accessibility.AccessibilityManager.semIsScreenReaderEnabled` | `()Z` | 1 | `AccessibilityUtils.smali` |
| `android.view.inputmethod.InputMethodManager.semForceHideSoftInput` | `()Z` | 2 | `SearchUtils.smali`, `AskInputDialog.smali` |
| `android.widget.Button.semClearAccessibilityFocus` | `()V` | 1 | `SettingAboutMyFiles.smali` |
| `android.widget.Button.semSetButtonShapeEnabled` | `(Z)V` | 3 | `PreviewCompressedActivity.smali`, `ManageStorageSubList.smali` |
| `android.widget.EditText.semRequestAccessibilityFocus` | `()Z` | 2 | `MyFilesSearchView.smali`, `SearchCurrentFolderChipDelegator.smali` |
| `android.widget.ImageView.semSetHoverPopupType` | `(I)V` | 3 | `FileListAdapterItemHelper.smali`, `AirViewListenerHelper.smali` |
| `android.widget.TextView.semSetButtonShapeEnabled` | `(Z)V` | 5 | `CopyMoveBottomViewManager.smali`, `HomeGroupAdapter.smali`, `FileListItemSearchRecent.smali`, `SortByItemLayout.smali` |

## Samsung platform classes not bundled in the APK (12)

| Class | Member | Signature | Sites | Files |
| --- | --- | --- | --- | --- |
| `com.samsung.android.widget.SemHoverPopupWindow` | `dismiss` | `()V` | 1 | `AirViewImp.smali` |
| `com.samsung.android.widget.SemHoverPopupWindow` | `setContent` | `(Landroid/view/View;)V` | 1 | `AirViewImp.smali` |
| `com.samsung.android.widget.SemHoverPopupWindow` | `setGravity` | `(I)V` | 1 | `AirViewImp.smali` |
| `com.samsung.android.widget.SemHoverPopupWindow` | `setHoverDetectTime` | `(I)V` | 1 | `AirViewImp.smali` |
| `com.samsung.android.widget.SemHoverPopupWindow` | `setOnSetContentViewListener` | `(Lcom/samsung/android/widget/SemHoverPopupWindow$OnSetContentViewListener;)V` | 1 | `AirViewImp.smali` |
| `com.samsung.android.widget.SemHoverPopupWindow` | `setTouchable` | `(Z)V` | 1 | `AirViewImp.smali` |
| `com.samsung.android.widget.SemTipPopup` | `setExpanded` | `(Z)V` | 1 | `BubbleTipHelper.smali` |
| `com.samsung.android.widget.SemTipPopup` | `setMessage` | `(Ljava/lang/CharSequence;)V` | 1 | `BubbleTipHelper.smali` |
| `com.samsung.android.widget.SemTipPopup` | `setTargetPosition` | `(II)V` | 1 | `BubbleTipHelper.smali` |
| `com.samsung.android.widget.SemTipPopup` | `show` | `(I)V` | 1 | `BubbleTipHelper.smali` |
| `android.view.SemBlurInfo` | `(type)` | - | 8 | `AbsDialogStyleActivity.smali` |
| `android.view.SemBlurInfo$Builder` | `<init>`/`setBackgroundColor`/`setColorCurvePreset`/`setBackgroundCornerRadius`/`build` | `(I)V`, `(I)L...Builder;`, `(F)L...Builder;`, `()Landroid/view/SemBlurInfo;` | 11 | `AbsDialogStyleActivity.smali` |


### `android.view.SemBlurInfo` and why the class-level sweep missed it

A review found this one missing from the inventory, and it was: the member `View.semSetBlurInfo`
was listed, but the two types it needs were not. The reason is a filter bug worth remembering -
the sweep looked for `sem`/`Sem` members under `android.*` and for private classes only under
`com.samsung.*` and `com.sec.*`, so a Samsung-private class sitting in the `android.view`
namespace fell between the two rules. Any future sweep has to look for `Landroid/...Sem*;` too.

It is a platform class, not bundled: there is no `SemBlurInfo.smali` anywhere in the tree, so the
class comes from the device. The app builds it in `AbsDialogStyleActivity.setWindowBlur` (both
branches, night and day, `:466-515`) and passes it to `setBlurEffect`, which calls
`View.semSetBlurInfo` at `:426`. There is no try/catch in that file at all.

What keeps that from being an unconditional crash is a gate in `onCreate` at `:753`:
`sget-boolean Lpl/h;->k:Z`, which is the Samsung floating feature
`SEC_FLOATING_FEATURE_GRAPHICS_SUPPORT_3D_SURFACE_TRANSITION_FLAG` (`pl/h.smali:113-118`), plus
`hv/k.K(context)`, which is "no Samsung theme is applied". Off a Samsung device the floating
feature reads false, so the blur path is never entered and the class is never loaded. On a
Samsung device with the flag on and no theme, the class has to be there or the first dialog-style
screen throws `NoClassDefFoundError` while building the builder.

A guarded path exists and is unused: `pl/g.K(View, Object)` (`SeslViewReflector`) does
`Class.forName("android.view.SemBlurInfo")`, looks up a method, and catches
`ClassNotFoundException`. Nothing calls it - `rg` finds no caller for
`Lpl/g;->K(Landroid/view/View;Ljava/lang/Object;)V`.

But do not count it as a working guard yet. The name it looks up is `hidden_semSetBlurInfo`, and
the lookup is a plain `Class.getDeclaredMethod(name, params)` (`s9/a.A`, `smali_classes2/s9/a.smali:37`,
which catches `NoSuchMethodException` and logs "Reflector did not find method = "). The real method
is `semSetBlurInfo`; nothing in AOSP or the Samsung APIs is declared with a `hidden_` prefix. So
unless this device's framework really does declare `hidden_`-prefixed aliases - which cannot be
checked from here - the lookup returns null and the call becomes a silent no-op: no blur, no crash.

That matters twice over. The same pattern is used by every other helper in `pl/g` (for example
`L(TextView, Z)` looks up `hidden_semSetButtonShapeEnabled`), so none of them can be assumed to
resolve. And it changes the wrapper plan: a wrapper must look up the real name inside a try/catch,
not route through these helpers, or it will turn a crash into a silent loss of the feature.

The device check that settles it: if the dialog blur and the one-UI button shape are visible on the
phone today, the helpers resolve and the `hidden_` names are real; if those features are simply
absent, they never did.


## Planned wrapper: the four that crash a first screen

A reflective wrapper is only worth having if the fallback is real. Catching and doing nothing
turns a crash into a wrong screen, which is worse because it is silent.

| Member | Fallback when the member is blocked | What the user sees |
| --- | --- | --- |
| `Dialog.semSetAnchor` | set the dialog window's gravity and, where the caller passed a view, offset it from that view's screen position with `getLocationOnScreen` | the dialog appears in the same place, without Samsung's anchoring refinement |
| `ViewGroup$MarginLayoutParams.semSetMarginsRelative` | `setMargins(left, top, right, bottom)` on the same layout params | identical margins; the only difference is RTL mirroring, which is lost on a right-to-left layout |
| `TextView/Button.semSetButtonShapeEnabled` | nothing at the call site, and the button keeps its XML shape | a button without Samsung's one-UI shape; purely visual |
| `UserHandle.semGetMyUserId` | `android.os.Process.myUserHandle()` and, if that is unavailable, user 0 | the provider answers for the current user instead of throwing |

The wrapper is reflective, so a typo in a lookup name or a signature string is a permanent
silent fallback. The build therefore checks every wrapped member's class name, method name and
signature string against this inventory before it compiles: see `tools/check-hidden-api.py`.


### The wrapper pattern, once

`com/sec/android/app/myfiles/ui/compat/HiddenApiCompat` holds one static method per member and
signature. Each looks the method up with `Class.getDeclaredMethod` using the **real** name, invokes
it, and catches `Throwable`. The catch is the whole point: `NoSuchMethodError` and
`NoSuchMethodException` are both `Throwable`, and so is anything the call itself throws.

The fallback is not a swallowed call. Each wrapper says in its log line what the screen loses and
why the screen still works, and the member's row above says the same thing in user terms. A wrapper
whose fallback leaves an unusable screen does not belong here - that would be a silent loss dressed
up as a fix.

Reflection is used even where a direct call would work, because the call has to survive a device
that does not have the member. The price is that a wrong name fails quietly at runtime rather than
loudly at build time, which is why every wrapper name is copied from this inventory and the
inventory is generated from the tree rather than from memory.

## Priority by reachability and failure mode

Restriction status needs the device (see below); reachability does not. These are ordered by
how few taps away the call is and whether the failure is a crash or a degraded screen.

| Priority | Member | Where it runs | If it is blocked |
| --- | --- | --- | --- |
| 1 | `Dialog.semSetAnchor` - **wrapped** | every dialog the app opens (`DialogUtils`, 7 sites) | was `NoSuchMethodError` when a dialog opened. Now `HiddenApiCompat.semSetAnchor` looks the method up by its real name inside a `catch (Throwable)` and, when it is missing, logs and leaves the dialog at its window position - the same thing a device without the method would show |
| 2 | `ViewGroup$MarginLayoutParams.semSetMarginsRelative` - **wrapped** | home and recent list adapters (2 sites) | was a crash while a list was laid out; now the fallback sets the same margins through setMarginStart/setMarginEnd, which keeps RTL |
| 3 | `TextView/Button.semSetButtonShapeEnabled` - **wrapped** | sort bar, copy/move bar, home group, search results, preview, manage storage (8 sites) | was a crash while a list row was bound; now the button keeps its XML shape |
| 4 | `UserHandle.semGetMyUserId` - **wrapped** | `MyFilesProvider`, `SettingsIndexablesProvider`, `tl/x1` (2), `tl/h`, `xm/p` - 6 sites, more than the two this table first counted | was a throw for every provider caller, including our own picker; now the fallback computes the same number from `Process.myUid() / 100000`, never a hardcoded 0, which would answer "owner" inside a work profile |
| 5 | `Configuration.semIsPopOver` | settings screens, layout helpers, network storage | screen fails to lay out |
| 6 | `InputMethodManager.semForceHideSoftInput` | search, ask-input dialog | the keyboard stays up; degraded, not fatal |
| 7 | `PackageManager.semGetApplicationIconForIconTray` | manage-storage lists | those lists lose their icons |
| 8 | `View.semSetHoverPopupType`, `View.semGetHoverPopup` | AirView, hover popups | hover does nothing |
| 9 | `View.semSetBlurInfo` and the `android.view.SemBlurInfo` types | `AbsDialogStyleActivity.onCreate`, so every dialog-style screen, but only when the Samsung 3D-transition floating feature is on and no theme is applied | `NoClassDefFoundError` opening that screen |
| 10 | the accessibility calls | accessibility helpers | accessibility focus is lost |
| 11 | the remaining single-site calls | one screen each | one screen degrades |


## Deliberate handoffs to other apps (leave these alone)

These are intents aimed at a **different** application on purpose: a container our own viewer
cannot play, a Samsung editor, a system agent. They are not old-package references, so the
package-reference guard does not and should not touch them - but they look exactly like one to
a sweep that greps for `setClassName`, which is why they are written down here.

| Target package | Where | What it is | Guarded? |
| --- | --- | --- | --- |
| `com.samsung.android.video` (`...player.activity.MoviePlayer`) | `OpenStreamVideoActivity` :176-215, `VideoViewerActivity`, `ol/g`, `tl/a0` | hand the streamed video to Samsung's player, with `finishOnCompletion` so this activity closes when playback ends | yes: `startActivity` is inside a try that catches `ActivityNotFoundException`, logs, and finishes |
| `com.sec.android.app.vepreload` (`...SimpleVideoEditActivity`) | `VideoViewerActivity` | hand the video to Samsung's video editor | not checked here |
| `com.sec.android.gallery3d` (`...app.GalleryActivity`) | `tl/a0` | open an image in Gallery | not checked here |
| `com.samsung.android.app.notes` | `PdfEditorManager` | open a PDF in Samsung Notes | not checked here |
| `com.samsung.android.app.networkstoragemanager` | `Helper` | the Samsung network-storage add-on, when installed | checked through `Helper.installed()` before use |
| `com.samsung.android.hwresourceshare.storage` | `qm/h`, `qm/g` | Samsung's storage-sharing settings | not checked here |
| `com.sec.android.diagmonagent`, `com.sec.android.easyMover` | `ll/b`, `xm/u` | Samsung diagnostics and Smart Switch | not checked here |
| `com.google.android.apps.docs`, `com.google.android.gms`, `com.microsoft.windowsintune.companyportal` | the Google Drive and MSAL sign-in code | third-party sign-in and document opening | MSAL handles its own absence |

The one the review asked about, `OpenStreamVideoActivity`, is the first row: a deliberate
handoff, and already guarded against the player being absent. It stays as it is.

## What to check on the device

The restriction status is per device and per platform build. The authoritative answer comes
from the device, not from here:

    adb logcat -c && adb shell am start -n com.moodahmad.filez.manager/.ui.MainActivity
    adb logcat | grep -i "Accessing hidden"

Every blocked call appears there as `Accessing hidden method ... (blocked,core-platform-api)`
or `(greylist, reflection)`. A line that never appears is a call that did not happen on that
screen. That log, not this table, decides which of these need a fallback.

## Policy

None of these is changed in this batch. The ones on a user-reachable path with a crash as the
failure mode are the priority; the rest are recorded so the next person sees the exposure
instead of rediscovering it.

