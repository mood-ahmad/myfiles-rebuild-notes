# Cycle 1 defects: what was checked, and what the code says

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
| F3 rename onto an existing name | open | operation layer has no `exists()` check; the UI check is not established | needs a decision before behaviour changes |
| F4 delete dialog counts on InterruptedException/ExecutionException | open | handlers print and fall through to the shared return | not started |
| F5 unzip with no space check | open | not started | |
| F8-F13, T1, T2, C5 | open | not started | |

## Reading the copy path, for the next person

`si/b` is the local-storage operation class. `f()` is the cross-storage write: it builds the
destination `File`, opens a `FileOutputStream` on it, and calls `cg/a.o0`, which owns the copy
loop and all destination cleanup. `C()` wraps `f()` and deletes the source when the copy
succeeds. `A()` is the same-storage path and is the only place a rename failure turns into
`ch/a->t` ("already exists").
