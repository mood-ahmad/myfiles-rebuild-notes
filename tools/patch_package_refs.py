#!/usr/bin/env python3
"""Point the code's references to this app at this app's real package name.

The manifest renames the package. Code that builds a ComponentName, calls
setClassName or setPackage, parses a "package:" or "android.resource://" Uri, or names
one of this app's own permissions still spells the old package, so the intent resolves
to Samsung's My Files or to nothing at all.

Only the sites listed here move, and each one moves only when the call that consumes it
is the one named in its entry. Anything that legitimately names Samsung's app - a query
about whether it is installed, a hand-off of a file to it, a package comparison list -
stays where it is and is listed in KEEP with its reason, so the guard fails if a later
sweep "fixes" it.

  --rewrite          rewrite the decoded tree in place, and fail if a site does not match
  --check            verify every MUST site moved and every KEEP site did not
  --manifest PATH    with --check, also confirm every component a MUST site names is
                     declared in this manifest
"""
import argparse
import os
import re
import sys

OLD = "com.sec.android.app.myfiles"
NEW = "com.moodahmad.filez.manager"

COMPONENT = "Landroid/content/ComponentName;-><init>"
SETCLASS = "Landroid/content/Intent;->setClassName"
SETPACKAGE = "Landroid/content/Intent;->setPackage"

# (file, literal that must move, the call that consumes it, how many such sites)
MUST = [
    ("smali_classes3/com/sec/android/app/myfiles/ui/BixbyActivity$showNetWorkSettingDialog$1.smali", OLD, COMPONENT, 1),
    ("smali_classes3/com/sec/android/app/myfiles/ui/settings/fragment/SettingHome.smali", OLD, COMPONENT, 1),
    ("smali_classes3/com/sec/android/app/myfiles/ui/menu/MenuAppUpdateChecker.smali", OLD, COMPONENT, 1),
    ("smali_classes3/com/sec/android/app/myfiles/ui/menu/operator/AbsMenuUpdateOperator.smali", OLD, COMPONENT, 1),
    ("smali_classes3/com/sec/android/app/myfiles/ui/menu/operator/DrawerContextMenuUpdateOperator.smali", OLD, COMPONENT, 1),
    ("smali_classes3/com/sec/android/app/myfiles/ui/utils/SettingsUtils.smali", OLD, COMPONENT, 1),
    ("smali_classes3/com/sec/android/app/myfiles/external/videostreaming/StreamingNotificationReceiver.smali", OLD, COMPONENT, 1),
    ("smali_classes3/fm/a.smali", OLD, COMPONENT, 1),
    ("smali_classes3/fm/b.smali", OLD, COMPONENT, 2),
    ("smali_classes3/oh/a.smali", OLD, COMPONENT, 1),
    ("smali_classes3/ol/g.smali", OLD, COMPONENT, 1),
    ("smali_classes3/tl/t.smali", OLD, COMPONENT, 1),
    ("smali_classes3/tl/h.smali", OLD, COMPONENT, 1),
    ("smali_classes3/fi/b.smali", OLD, COMPONENT, 1),
    ("smali_classes3/xm/f.smali", OLD, COMPONENT, 1, 40),
    ("smali_classes2/zb/f.smali", OLD, SETCLASS, 1),
    ("smali_classes3/aq/c.smali", OLD, SETCLASS, 1),
    ("smali_classes3/com/sec/android/app/myfiles/ui/MultiInstanceLaunchActivity.smali", OLD, SETCLASS, 1),
    ("smali_classes3/com/sec/android/app/myfiles/ui/pages/n.smali", OLD, SETCLASS, 1),
    ("smali_classes3/em/b.smali", OLD, SETCLASS, 1),
    ("smali_classes3/qm/p.smali", OLD, SETCLASS, 3),
    ("smali_classes2/appfunctions_aggregated_deps/_com_sec_android_app_myfiles_presenter_module_crossapp_AppSchemaFunctions_AppFunctionInvoker_Impl.smali", OLD, SETPACKAGE, 1),
    ("smali_classes3/com/sec/android/app/myfiles/presenter/receiver/CustomizationServiceReceiver.smali", OLD, SETPACKAGE, 1),
    ("smali_classes3/sg/z1.smali", OLD, SETPACKAGE, 1),
    ("smali_classes3/tl/o0.smali", OLD, SETPACKAGE, 1),
    ("smali_classes3/com/sec/android/app/myfiles/ui/settings/fragment/SettingAboutMyFiles.smali", "package:" + OLD, "Landroid/net/Uri;->parse", 1),
    ("smali_classes3/com/sec/android/app/myfiles/presenter/providers/DeviceSearchAdvancedProvider.smali", "android.resource://" + OLD + "/", "Landroid/net/Uri;->parse", 1),
    ("smali_classes3/sg/w1.smali", "android.resource://" + OLD + "/", "Landroid/net/Uri;->parse", 1),
    ("smali_classes3/com/sec/android/app/myfiles/ui/draganddrop/FileListDragAndDrop.smali", OLD + ".permission.MOVE_TO_KNOX_BY_DND", "Landroid/content/Context;->registerReceiver", 1),
    ("smali_classes3/ll/h.smali", OLD + ".permission.MOVE_TO_KNOX_BY_DND", "Landroid/content/Context;->sendBroadcastAsUser", 1),
    ("smali_classes3/com/sec/android/app/myfiles/external/maintenancemode/MaintenanceModeReceiver.smali", OLD, "Landroid/content/Intent;->putExtra", 2),
]

# (file, literal that must stay, how many, why)
KEEP = [
    ("smali_classes3/am/e.smali", OLD, 1,
     "the calling-package argument to Samsung's search provider; it names us to a "
     "component we do not own, and no resolution depends on it"),
    ("smali_classes3/qk/e.smali", OLD, 1,
     "part of a package-comparison list next to com.samsung.android.app.notes"),
    ("smali_classes3/gi/f.smali", OLD, 1,
     "the calling_package value in a Bundle sent to a Samsung component"),
    ("smali_classes3/qh/p.smali", OLD, 1,
     "a package name handed to a Samsung media-usage helper"),
    ("smali_classes3/tl/q1.smali", OLD, 3,
     "a list of Samsung package names and the call that reads it"),
    ("smali_classes3/com/sec/android/app/myfiles/ui/settings/fragment/SettingHome.smali", OLD, 2,
     "a packageName extra and a Runestone SDK call, both Samsung-side identification"),
    ("smali_classes3/xm/l.smali", OLD, 1,
     "a packageName extra with the old name as its default, sent to a Samsung SDK"),
]

CONST = re.compile(r'^(\s*const-string(?:/jumbo)?\s+[vp]\d+,\s+")(.*)("\s*)$')
CLASSARG = re.compile(r'const-string(?:/jumbo)?\s+[vp]\d+,\s+"(com\.sec\.android\.app\.myfiles\.[^"]*)"')


def sites_in(path, old, anchor, window=8):
    """(line index, literal line, class argument or None) for each matching site."""
    lines = open(path, encoding="utf-8", errors="surrogateescape").readlines()
    out = []
    for i, line in enumerate(lines):
        m = CONST.match(line.rstrip("\n"))
        if not m:
            continue
        value = m.group(2)
        if not (value == old or (old.endswith("/") and value.startswith(old))):
            continue
        end = min(len(lines), i + window)
        hit = None
        for j in range(i + 1, end):
            if anchor in lines[j]:
                hit = j
                break
        if hit is None:
            continue
        cls = None
        for j in range(i + 1, min(len(lines), hit + 3)):
            c = CLASSARG.search(lines[j])
            if c and c.group(1) != old:
                cls = c.group(1)
        out.append((i, hit, cls))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tree", required=True)
    ap.add_argument("--rewrite", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--manifest", default=None)
    args = ap.parse_args()
    if not (args.rewrite or args.check):
        ap.error("give --rewrite or --check")

    problems = []
    moved = []

    for entry in MUST:
        rel, old, anchor, expected = entry[:4]
        window = entry[4] if len(entry) > 4 else 8
        path = os.path.join(args.tree, rel)
        if not os.path.exists(path):
            problems.append("%s is missing" % rel)
            continue
        if args.rewrite:
            lines = open(path, encoding="utf-8", errors="surrogateescape").readlines()
            found = sites_in(path, old, anchor, window)
            if not found and len(sites_in(path, old.replace(OLD, NEW), anchor, window)) == expected:
                moved.append((rel, sites_in(path, old.replace(OLD, NEW), anchor, window)))
                continue  # already moved
            if len(found) != expected:
                problems.append("%s: expected %d %s site(s), found %d"
                                % (rel, expected, anchor.split(";->")[-1], len(found)))
                continue
            for i, _hit, _cls in found:
                m = CONST.match(lines[i].rstrip("\n"))
                new = m.group(2).replace(OLD, NEW, 1)
                lines[i] = m.group(1) + new + m.group(3) + "\n"
            with open(path, "w", encoding="utf-8", errors="surrogateescape") as f:
                f.writelines(lines)
            moved.append((rel, found))
        else:
            left = sites_in(path, old, anchor, window)
            if left:
                problems.append("%s: %d site(s) still name %s (was renamed by the manifest)"
                                % (rel, len(left), old))
            done = sites_in(path, old.replace(OLD, NEW), anchor, window)
            if len(done) != expected:
                problems.append("%s: expected %d moved site(s), found %d"
                                % (rel, expected, len(done)))
            else:
                moved.append((rel, done))

    for rel, old, expected, why in KEEP:
        path = os.path.join(args.tree, rel)
        if not os.path.exists(path):
            problems.append("%s is missing" % rel)
            continue
        n = sum(1 for line in open(path, encoding="utf-8", errors="surrogateescape")
                if (CONST.match(line.rstrip("\n")) or [None, None, None])[2] == old)
        if n != expected:
            problems.append("%s: expected %d deliberate old-package reference(s), found %d (%s)"
                            % (rel, expected, n, why))

    if args.rewrite:
        for rel, found in moved:
            for _i, _hit, cls in found:
                print("  %s  %s" % (rel, cls or "(no component class)"))
        print("moved %d site(s)" % sum(len(f) for _r, f in moved))
        for p in problems:
            print("error: %s" % p, file=sys.stderr)
        return 1 if problems else 0

    # --check: the resolved target, before and after, for every component site
    declared = None
    if args.manifest:
        declared = open(args.manifest, "rb").read()
    for rel, found in moved:
        for _i, _hit, cls in found:
            if not cls:
                print("  %s  (package reference, no component)" % rel)
                continue
            # A binary manifest stores its strings as UTF-8 or UTF-16, depending on
            # how it was built, so look for both.
            after = None
            if declared:
                after = (cls.encode("utf-8") in declared
                         or cls.encode("utf-16-le") in declared)
            if declared and not after:
                problems.append("%s: %s is not declared in the manifest" % (rel, cls))
            print("  %-64s %s -> %s  declared in our manifest: %s"
                  % (rel.split("/")[-1], cls.split(".")[-1], NEW, after))

    if problems:
        for p in problems:
            print("FAIL: %s" % p, file=sys.stderr)
        return 1
    print("OK: every listed package reference moved, and every deliberate one did not")
    return 0


def _as_text(b):
    return b.decode("utf-8", "replace") if b else ""


if __name__ == "__main__":
    sys.exit(main())
