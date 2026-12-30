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
| F5 unzip with no space check | **confirmed** | nothing in the extraction path asks how much room is left before it starts: `vj/d` (unzip), `vj/f` (7z), `vj/g` (zip), `sk/i` (which picks the extractor at `:335-383`) and the two UI entry points that build it (`OperationDelegate:416`, `FileListHelper:675`) contain no `StatFs`, `getUsableSpace`, `getFreeSpace` or `getAvailableBytes`. A helper that does exactly this check exists (`sn/a.b()Z`, `:113`, logs "insufficient storage"), and it is called from elsewhere, just not here | open. Fix belongs before dispatch, in `sk/i` or the operator, and the refusal can reuse a shipped string (the APK carries `clear_some_space_for_restore_*` family and the generic error strings) |
| F8-F13, T1, T2, C5 | open | not started | |

| SemBlurInfo is a hidden Samsung class the inventory misses | **confirmed** | the class is not in the tree at all, so it is platform-provided; it lives in `android.view`, which the sweep's two rules both skipped. Used in `AbsDialogStyleActivity` with no try/catch, gated by the Samsung 3D-transition floating feature and "no theme applied" | added to `hidden-api-inventory.md` with call sites, the gate, and the unused reflective helper `pl/g.K` that would fix it |
| The six named sem* calls have no try/catch | **confirmed** | measured: 43 call sites across `semSetAnchor`, `SemTipPopup`, `SemHoverPopupWindow`, `semIsPopOver`, `semSetButtonShapeEnabled`, `semSetMarginsRelative`, `semSetBlurInfo`, and not one sits inside a try region in its own method | already in the inventory; the count and the call sites are now written down |
| Activity transitions cannot be applied: the API is missing | **refuted** | the API is `Activity.overrideActivityTransition(int,int,int)`, public since API 34 (AOSP `android-14.0.0_r1` `Activity.java:6528`). The earlier patch called `setOverrideActivityTransition`, which does not exist in any version | transitions patch restored on the correct method; build and dex verified |
| Activity transitions are unused resource files | **confirmed** | `res/anim/activity_open_enter.xml` and `activity_open_exit.xml` are referenced only by `res/values/public.xml` | they are now referenced by the restored patch |
| "No transitions at all" | **refuted** | `ViManager` and `UiViManager` are live: 11 references from `FileListPage`, 7 from `ColumnPreferenceDelegate`, 6 from `SearchFilterView` | documented in the README as a separate working system |
| A resource edit can ship | **refuted** | the repack copies every `res/` entry from the base APK; only dex, the manifest and `resources.arsc` (package name only) are replaced | written into the README as a hard constraint on the project |

## The UI batch

The six UI reports are triaged in `docs/device-check-list.md`: what is code (fixed or already in the inventory), what is a documented limit, and what needs the phone. Nothing in that batch is marked confirmed on the strength of a report alone.

## Reading the copy path, for the next person

`si/b` is the local-storage operation class. `f()` is the cross-storage write: it builds the
destination `File`, opens a `FileOutputStream` on it, and calls `cg/a.o0`, which owns the copy
loop and all destination cleanup. `C()` wraps `f()` and deletes the source when the copy
succeeds. `A()` is the same-storage path and is the only place a rename failure turns into
`ch/a->t` ("already exists").
