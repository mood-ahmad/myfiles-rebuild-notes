# Cycle 1 defects: what was checked, and what the code says

## How to read a verdict

- **confirmed** - I read the code at HEAD and the defect is there. It obliges a fix, and the row names what changed.
- **refuted** - I read the code at HEAD and the claim does not hold. It obliges the reason, naming the code that makes it untrue, so the next person can check that one place instead of re-reading the whole path.
- **documented** - it is real but it is deliberate, or it is the user's decision to keep. It obliges a written reason in the repo, not a code change.
- **open** - not established yet, in either direction. It obliges nothing and promises nothing; the row says what the next step is.

Nothing is marked refuted because a repro failed. A refutation here always points at the code that
would have to be wrong for the claim to be right.

One row per item from the consolidated list. A verdict is only written here after reading the
code at HEAD; "refuted" means the claim does not hold at HEAD and says where it breaks. Line
numbers are for the commit named in the row, because they move.

| Item | Verdict | Evidence | Action |
| --- | --- | --- | --- |
| F1 failed move reports the source removed | **confirmed** | `si/b.C()` fell from the failure label into the success tail; no other branch calls `removedInfo` | fixed: one instruction, `return v0` at `:cond_4` (`patches/smali_classes3_si_b_removed_info.patch`) |
| F2 failed copy leaves a partial file, retry hits "already exists" | **refuted** | `si/b.f()` only opens the destination and delegates the write to `cg/a.o0` (writeFileWithStream, 3465-4242), which deletes the destination on cancellation, on a short write, and in every catchall handler (they all funnel to `:4171`, which deletes, logs, and rethrows). The retry cannot hit `ch/a->t`: that error is only thrown by the same-storage rename path `si/b.A()`. | none needed. Residual, not a defect: a failed delete is only logged |
| Handing video to Samsung's player is an old-package launch | **refuted** | `OpenStreamVideoActivity` names `com.samsung.android.video/...MoviePlayer`, a different package, and catches `ActivityNotFoundException` | documented in `hidden-api-inventory.md` as a deliberate handoff |
| C3 four missed old-package sites | **confirmed** | the sites the sweep skipped | fixed |
| C4 storage paths | **confirmed** | path literals outside the rewrite table | fixed, listed in `patch_package_refs.py` |
| F3 rename onto an existing name | **refuted** | the operation layer does replace silently, but the rename never reaches it: `sk/z.b(jh/i, bh/h, String)` (:61) checks the destination, and on a hit sets `jh/g.e` (EXIST_FOLDER_NAME) for a directory or `jh/g.k` (EXIST_FILE_NAME) for a file through the dialog and returns false - three separate branches do this (:291-:311, :395-:414, :434-:441). The dialog renders those as "Folder name already in use." / "This file name is already in use." (`EditTextDialogFragment.getErrorMsg`, :1440 and :1449). Caller: `sg/g1.smali:1748` | none needed. The audit read `si/b` and `RenameDialogFragment` and stopped before the validator |
| F4 delete dialog counts on InterruptedException/ExecutionException | **confirmed**, fixed as far as code can | both handlers call `printStackTrace()` and fall through to the shared return at `:673`; no interrupt-flag restore and no marker in the result | interrupt flag restored in the InterruptedException handler (`patches/smali_classes3_delete_dialog_interrupt.patch`). The count itself cannot be marked unknown: the message is built from two ints by `getMessageByItemState`, and saying "counts unavailable" needs a new string resource, which this build cannot add |
| F5 unzip with no space check | **confirmed** | nothing in the extraction path asks how much room is left before it starts: `vj/d` (unzip), `vj/f` (7z), `vj/g` (zip), `sk/i` (which picks the extractor at `:335-383`) and the two UI entry points that build it (`OperationDelegate:416`, `FileListHelper:675`) contain no `StatFs`, `getUsableSpace`, `getFreeSpace` or `getAvailableBytes`. A helper that does exactly this check exists (`sn/a.b()Z`, `:113`, logs "insufficient storage"), and it is called from elsewhere, just not here | **confirmed**, fix applied in `patches/smali_classes3_extract_space_check.patch` (built and check-release verified at 646aa0a0): `sk/i.c` checks `sn/a.b()` before it picks the extractor and throws `ch/f` with `ch/a.V` (ERROR_OUT_OF_STORAGE), the same type the write path throws on ENOSPC. Numbers are not shown, and the reason is in the fix notes below |

F5 fix notes, so the next run does not re-derive them:

- The failure path already has a good message. `vj/b` maps a `No space left on device` message to `ch/a.u0` (ERROR_OUT_OF_STORAGE) at `:956-966` and throws `ch/f`, and `ExceptionPopupProvider.getErrorCompressorDialog` (`:231`) renders it with the sizes it reads from the `fileSize` bundle key, choosing `compress_not_enough_space` (0x7f130142) when the error type is `u0` and `extract_not_enough_space` (0x7f13028e) otherwise.
- Which means the error type for a *pre-flight refusal* cannot be guessed: throwing `u0` from the extraction path would show the compress wording, because the popup treats `u0` as compress. The extract path's own type has to be established first, from the caller that passes `p4` into `getErrorCompressorDialog` (`ExceptionPopupProvider:959`).
- `sn/a.b()Z` is the check to call. Both existing callers use a true return to mean "insufficient": `e7/i.run` jumps to its exit and `qn/a:835` follows the same shape, so neither retries nor swallows. Reusing it in `sk/i` will not inherit a retry.

| F8-F13, T1, T2, C5 | open | not started | |

| SemBlurInfo is a hidden Samsung class the inventory misses | **confirmed** | the class is not in the tree at all, so it is platform-provided; it lives in `android.view`, which the sweep's two rules both skipped. Used in `AbsDialogStyleActivity` with no try/catch, gated by the Samsung 3D-transition floating feature and "no theme applied" | added to `hidden-api-inventory.md` with call sites, the gate, and the unused reflective helper `pl/g.K` that would fix it |
| The six named sem* calls have no try/catch | **confirmed** | measured: 43 call sites across `semSetAnchor`, `SemTipPopup`, `SemHoverPopupWindow`, `semIsPopOver`, `semSetButtonShapeEnabled`, `semSetMarginsRelative`, `semSetBlurInfo`, and not one sits inside a try region in its own method | already in the inventory; the count and the call sites are now written down |
| Activity transitions cannot be applied: the API is missing | **refuted** | the API is `Activity.overrideActivityTransition(int,int,int)`, public since API 34 (AOSP `android-14.0.0_r1` `Activity.java:6528`). The earlier patch called `setOverrideActivityTransition`, which does not exist in any version | transitions patch restored on the correct method; build and dex verified |
| Activity transitions are unused resource files | **confirmed** | `res/anim/activity_open_enter.xml` and `activity_open_exit.xml` are referenced only by `res/values/public.xml` | they are now referenced by the restored patch |
| "No transitions at all" | **refuted** | `ViManager` and `UiViManager` are live: 11 references from `FileListPage`, 7 from `ColumnPreferenceDelegate`, 6 from `SearchFilterView` | documented in the README as a separate working system |
| A resource edit can ship | **refuted** | the repack copies every `res/` entry from the base APK; only dex, the manifest and `resources.arsc` (package name only) are replaced | written into the README as a hard constraint on the project |

## The UI batch

The six UI reports are triaged in `docs/device-check-list.md`: what is code (fixed or already in the inventory), what is a documented limit, and what needs the phone. Nothing in that batch is marked confirmed on the strength of a report alone.

## Queue, in the order it should run

Written down so the work is not held in one conversation. Each item says what it needs, because
"open" alone has cost me time twice today.

1. **C5, the five unguarded manage-storage query calls** - crash class, confirmed. Done, one build
   each: `kotlin/jvm/internal/x.A()` (returns the three -1s it already built, commit 0ad2f8f1) and
   `xm/l.s()` (returns -1L, its own missing-answer value, commit b645fb0d). Remaining:
   `xm/l.t()` 2334-2446, `di/i0.x()` 1221-3396, `q4/g.k()` 468-981. Each needs the query and its
   move-result inside a catch that returns the method's existing "no answer" value; where the method
   returns a cursor, the record must say what the caller gets (empty versus null) and the choice must
   match what the callers already check.
2. **SemBlurInfo** - confirmed hidden platform class, inventoried, not yet wrapped. Needs: route
   `AbsDialogStyleActivity.setBlurEffect` through a real wrapper (real method name, try/catch), not
   through `pl/g.K`, whose `hidden_`-prefixed lookup cannot be assumed to resolve.
3. **F8, the 126 missing Arabic strings** - blocked by the resource constraint: strings live in
   `resources.arsc`, and this build copies that file from the base APK. Needs: either a resource
   pipeline (out of scope so far) or a decision to accept, and the honest answer is that it cannot be
   fixed as a resource edit.
4. **F9 and F10, the RTL-missing and hardcoded-text layouts** - same blocker, layouts are `res/`
   files. Needs the same decision as F8 before any work.
5. **F11-F13, T1, T2** - not read yet, so no verdict. Needs: read the items, verify each at HEAD,
   then the same confirmed/refuted/documented treatment.
6. **Report 4 of the six UI reports** - the only one not classified line by line. Needs: the same
   pass the other five got, and its device-only items folded into `docs/device-check-list.md`.

### F4, the design the retry needs

The obvious fix - "re-run the check once on failure" - cannot be dropped into the catch handlers,
and it is worth writing down why before someone spends an hour discovering it. `executeFileCheck`
overwrites both things a retry needs at the top: `p0` becomes the result object (`new-instance p0,
FileCheckResult`), so the fragment is unreachable, and `p1` becomes the iterator over the futures, so
the input list is gone. The future that failed is gone too, because `move-exception v0` overwrites the
register that held it.

So the retry has to be set up from the caller. `setFileListInfo` keeps `p1` (the list) and calls
`executeFileCheck(p1)`; it can write that list into a new field first, and `executeFileCheck` can then
read the field, re-enter once when a future fails, and return the second result instead of the partial
one. Two fields: the input list, and a flag that stops a second retry. The flag has to be cleared when
the dialog closes, or the next dialog inherits it.

That is the whole change: one field write and a guarded recursive call. It is not large, but it is not
a two-line patch either, and the version that looks like a two-line patch is the one that would
silently recurse.

### Manage storage ends the app (reported on the phone, v0.2.8) - open

What is known, and it is not a guess:

- The entry never reaches Samsung's analyzer in any build we ship: `patches/smali_classes3_rl_d_manage_storage.patch`
  jumps unconditionally to the fallback, which logs "AnalyzeStorage is not supported in this mode, So
  MyFiles home screen will be opened." and builds an action to open our own home.
- The action executes in its own constructor: `rl/a.<init>` ends with `invoke-virtual {p0}, Lrl/a;->d()V`
  (`rl/a.smali:61`), and `d()` is abstract. `rl/f` implements it, so the work happens synchronously
  before `rl/d`'s `new-instance` returns.
- `d()` itself contains no `startActivity`, `startActivityForResult` or `startActivityIfNeeded`, and
  neither `rl/d` nor `rl/a` does. It parses the incoming intent and dispatches.
- There is no `FLAG_ACTIVITY_CLEAR_TASK`, `FLAG_ACTIVITY_NEW_TASK` or `FLAG_ACTIVITY_CLEAR_TOP`
  anywhere under `rl/`, so the fallback does not clear our task by flag.

Where to look next, in order: the dispatch inside `rl/f.d()` past the intent parsing; the sibling
actions that also extend `rl/a` (`rl/b`, `rl/c`, `rl/g`, `rl/j`); and the page framework call that
actually opens a screen. The question to answer at each step is whether the start is inside a `try`,
which component it targets, and whether that component is exported in our manifest under the rebuilt
package name - an unresolvable component thrown outside a try kills the process, which is what landing
on the launcher looks like.

Samsung's own storage screen cannot be reached from this package at all: it is served by
`com.samsung.android.settings.analyzestorage`, gated on `com.sec.android.app.myfiles.permission.READ`
and `WRITE`, which are signature-level and only Samsung-signed callers can hold. If the entry should
open a storage screen rather than bounce to home, the reachable one is the platform's
`Settings.ACTION_INTERNAL_STORAGE_SETTINGS`, a public intent with no permission requirement, and the
fallback would need a `try` around that start plus the home fallback for a device without it.

## Reading the copy path, for the next person

`si/b` is the local-storage operation class. `f()` is the cross-storage write: it builds the
destination `File`, opens a `FileOutputStream` on it, and calls `cg/a.o0`, which owns the copy
loop and all destination cleanup. `C()` wraps `f()` and deletes the source when the copy
succeeds. `A()` is the same-storage path and is the only place a rename failure turns into
`ch/a->t` ("already exists").

### Resource pipeline: what it costs, and the one recommendation

Measured, not estimated: `apktool b` over the full tree succeeds (`/tmp/apktool-pkg2.log`), the
rebuilt `resources.arsc` is 13,143,324 bytes against 13,079,804 shipped (+63,520), all 3,326
resource ids our dex references resolve in the rebuilt table, and the 22 ids that differ are all
`drawable/$name__N` duplicates that apktool re-created. The tree manifest's package attribute has to
be renamed back before `apktool b`; feeding it the binary patched manifest fails with "Content is not
allowed in prolog".

What that means: the one real hazard of a resource rebuild is that ids move and a dex constant that
points at the old id now points at a different resource or at nothing. That hazard is measurable
rather than speculative, and `tools/check_resource_ids.py` measures it on every build. The cost is
one extra build step per release (a few seconds) and a tree that is no longer byte-identical to the
base APK in `resources.arsc`, which has to be said in the README rather than papered over.

Recommendation, one line: keep the resource pipeline, gate it on a no-edit rebuild passing on the
device first (v0.3.0-resources-test is exactly that build), and only then spend a build on the 126
Arabic strings - never the two in the same APK, because a bad string table and a bad id table look
identical from the phone.

### F4 counters retry: what is left

The retry needs the fragment and the input list to survive `executeFileCheck`, which overwrites `p0`
with the result object and `p1` with the future iterator at its first two instructions. The design in
this document stores the list in a field and re-enters once. The part not yet written is where the
re-entry lives: the catch handlers are inside a method that has already spent every register it
declares (`.locals 11`, all in use), so the retry has to be a call out of the handler to a new
synthetic method that takes the field and returns a result, not an inline branch. Clearing the flag
belongs at the top of `setFileListInfo`, which is called once per dialog with the data, and not in a
lifecycle method this class does not override.

The honest limit on proof: nothing in this environment can make a delete-check future fail on demand,
so what a build proves is that the retry path exists, applies and is reachable in the dex. What
settles that it fires is one logcat line from the phone on a genuine failure, which is why the patch
should carry a `Log.w(TAG, ...)` marker at the re-entry rather than staying silent.

### Counters do not update after a delete or an extract - never fired (open, no patch yet)

The symptom is Mohamad's, not a guess at a cause: the numbers on the home screen stay as they were
after a delete or an extract finishes.

What the code says. There is exactly one in-place refresh channel for the home screen: `HomePage`
registers a `tl/j1` listener in `onCreate` (`HomePage.smali:1313`, into the static `tl/l1.b` set), and
`tl/k1.invokeSuspend` walks that set calling `updateState(II)` on each listener. Searching the whole
tree for callers of the notifier finds three: `FormatProgressDialogFragment` (and its progress
callback), `StorageDetailsPage`, and `DefaultEmptyView`. The delete path and the extract path are not
among them, so the notification that would repaint the counters is never sent for either operation.

Two other refresh paths were checked so they are not mistaken for the missing one later.
`StorageMonitorReceiver` observes a storage `Uri` and posts to a worker (`ui/pages/home/b`); that is
the mount/unmount path, not a file-change path. And `HomePage.onResume` does ask for a refresh when
`isLoadingCompleted` is set - it dispatches command `0x12f` into the controller's `SparseArray`, and
otherwise calls `ok/r.s()` for the initial load. That is why leaving the page and coming back shows
the right numbers while staying on it does not: the refresh exists, and delete and extract never
reach it.

Still unresolved, and the one read that would close it: what command `0x12f` dispatches to. It decides
whether the fix is to call the same thing the resume path calls, or to send the `tl/l1` notification
from the operation completion. The first is smaller and reuses a path the app already exercises.

No patch, no build. The fix waits on that read.

Correction to the entry above, made before the next read rather than after a patch: `HomePage.onResume`
does not ask for a refresh. It fetches `SparseArray.get(0x12f)` and discards the result
(`HomePage.smali:1875-1881`), and a `get` on a plain `android.util.SparseArray` has no side effect. So
the resume path is a lookup, not a repaint, and the earlier sentence in this file that treated it as
the refresh is wrong. What the home counters actually read from is `ok/o` (`b(II)`, `c()`, `d(I)`),
reached through `ok/m` callback objects that `ok/o`'s own constructor creates; the next read is who
invokes those callbacks after an operation completes. Nothing has been patched on this item.
