# What needs the phone

Six outside reports came in about the UI, motion and visual state. Most of what they describe
cannot be settled by reading code: a screen that looks wrong, a button that does not respond, an
animation that stutters. This is that list, as a checklist to run on the device.

Nothing here was acted on in code. The rule for this project is that a claim is only fixed after
it is established at HEAD, and none of these can be established at HEAD.

Two things to keep in mind while running it:

- Compare against the original Samsung My Files 15.6.03.3 on the same phone with the same files.
  "Different from the original" is the defect; "different from what I would design" is not.
- Several reports say themselves that they could not open the app or the repo. Where a report
  admits that, its item is a hypothesis and is listed as such.

## First, because it just shipped

- [ ] v0.2.8 transitions: open a folder, open Settings, open the copy/move picker, press Back
      out of each. Do they animate, and does the close animation look right? Close reuses the
      open animation because this APK ships no close pair; if it looks wrong, that is the one
      call to remove.
- [ ] With animations off in system settings (all three scales 0), the app should not animate
      and should not look broken.

## Motion inside the app (ViManager / UiViManager)

Reported as: inconsistent fades, `ChangeBounds` transitions, search-view width animation,
path-indicator scroll, rail item fades, `setLayoutParams` in every frame causing jank.

- [ ] Enter a folder and come back 10 times quickly. Any stuck, doubled or missing animation?
- [ ] Search: type fast, switch type filters, go back. Does the list jump or re-animate on each
      keystroke?
- [ ] Long folder names: does the path indicator (breadcrumb) scroll to show the current folder,
      in Arabic and in English?
- [ ] Rotate the screen while an animation is running.
- [ ] Jank measurement, if it feels off:
      `adb shell dumpsys gfxinfo com.moodahmad.filez.manager reset`, use the app for a minute,
      then `adb shell dumpsys gfxinfo com.moodahmad.filez.manager` and read the janky-frame
      percentage.

## Screens, buttons, layout

Reported as: missing or unstable parts of the UI, buttons that do nothing, overlapping elements,
touch targets too small (20/32/36dp), icons missing after the package rename.

- [ ] Home: every card, icon and counter.
- [ ] List and grid, and switching between them (scroll position kept?).
- [ ] Selection mode: bottom bar, select-all, counter matches the checkboxes.
- [ ] Copy, move, delete, rename, share - including the "already exists" and "not enough space"
      cases if they can be provoked.
- [ ] Search: open, type, "no results", back.
- [ ] Navigation drawer, overflow menu, sort and filter popups near screen edges.
- [ ] Settings, About, network storage.
- [ ] Light and dark mode; Arabic (RTL) with arrows, alignment and motion direction.
- [ ] Largest font size; display size 320/360/600/840dp if the phone allows.
- [ ] Double-tap buttons quickly: no screen opening twice.
- [ ] Rename a file to a name that already exists in the same folder. Expected: the field shows
      "This file name is already in use." and nothing is renamed. The code path says so; this
      confirms it on the device rather than assuming it.
- [ ] Predictive back gesture: cancels cleanly without an extra animation.
- [ ] Preview of a compressed file, an image, a PDF, and a corrupt file.

## Samsung-private calls (deferred until after F3/F5 and the Arabic strings)

All 43 call sites are in `docs/hidden-api-inventory.md` with their priority. None is wrapped yet,
so what the device can tell us now is whether any of them is actually blocked on this phone:

- [ ] Open a dialog anchored to a view (sort, overflow) - that is `Dialog.semSetAnchor`.
- [ ] Open the copy/move bottom bar and the sort bar - `semSetButtonShapeEnabled`.
- [ ] Open Settings, About, network storage - `semIsPopOver`.
- [ ] Open a dialog-style screen (picker, compressed preview) - `SemBlurInfo`.
- [ ] Hover with an S Pen over a file row - the hover popup path.
- [ ] Run with TalkBack on.

If any of these crashes or renders wrong, that is a real, reportable result; if they all work, the
wrappers are still worth having but nothing is on fire.

## Functional limits already known (no device needed, listed so they are not re-reported)

- Manage storage opens the app's own unsupported path. Decision stands: leave the fallback as is.
- The update checker returns early, so there is no in-app update path.
- The SCS search namespace is shared with the original app; both installed is the test.
- No resource change can ship: see "What this build cannot change" in the README.

## Where each report stands

| Report | What it is | Verdict |
| --- | --- | --- |
| 1 (782 lines) | the P0/P1 list this batch started from | mixed: P0-1 SemBlurInfo confirmed and inventoried, the six sem* items confirmed as unwrapped; the rest is device work |
| 2 (78 lines) | generic analysis of the README, no repo and no device | needs a device for every item; it states no code evidence at all |
| 3 (157 lines) | transitions correction plus a manual checklist | its correction was right and is fixed; its checklist is folded in above |
| 4 (467 lines) | second pass over the same ground | not yet classified line by line |
| 5 (713 lines) | motion system, screens, buttons, theme, performance, accessibility | its test matrix is folded in above; its motion items need the device |
| 6 (27 KB, 36 items) | code-level pass over ViManager and the inventory | the resource-pipeline item (36) is confirmed and now in the README; items 16-29 duplicate the inventory; the rest is device work |
