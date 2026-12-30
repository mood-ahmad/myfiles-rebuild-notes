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
_DEFAULT_OLD = OLD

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
    ("smali_classes3/fm/a.smali", OLD, COMPONENT, 2),
    ("smali_classes3/fm/b.smali", OLD, COMPONENT, 2),
    ("smali_classes3/oh/a.smali", OLD, COMPONENT, 1),
    ("smali_classes3/ol/g.smali", OLD, COMPONENT, 1),
    ("smali_classes3/tl/t.smali", OLD, COMPONENT, 1),
    ("smali_classes3/tl/h.smali", OLD, COMPONENT, 1),
    ("smali_classes3/tl/a0.smali", OLD, SETCLASS, 1),
    ("smali_classes3/pg/j.smali", OLD, "Landroidx/activity/b;->i", 1),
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
    ("smali_classes3/com/sec/android/app/myfiles/presenter/providers/DeviceSearchAdvancedProvider.smali", "android.resource://" + OLD + "/", None, 2),
    ("smali_classes3/sg/w1.smali", "android.resource://" + OLD + "/", None, 2),
    ("smali_classes3/com/sec/android/app/myfiles/ui/draganddrop/FileListDragAndDrop.smali", OLD + ".permission.MOVE_TO_KNOX_BY_DND", "Landroid/content/Context;->registerReceiver", 1),
    ("smali_classes3/ll/h.smali", OLD + ".permission.MOVE_TO_KNOX_BY_DND", "Landroid/content/Context;->sendBroadcastAsUser", 1),
    ("smali_classes3/com/sec/android/app/myfiles/external/maintenancemode/MaintenanceModeReceiver.smali", OLD, "Landroid/content/Intent;->putExtra", 2),
]

# Storage paths that name the old package. Under scoped storage our package cannot read
# /Android/data/<someone else's package>/ at all, so a temp-download, compress or cache
# path built from the old name is dead on arrival. These are exact literals, not
# authorities, so they get their own list.
PATHS = [
    ("smali_classes3/xm/k0.smali", "/Android/data/" + OLD + "/cache/tempDownload", 1),
    ("smali_classes3/xm/k0.smali", "/Android/data/" + OLD + "/cache/tempDownload/compress", 1),
    ("smali_classes3/xm/l0.smali", "/Android/data/" + OLD, 1),
    ("smali_classes3/oh/a.smali", "/Android/data/" + OLD + "/cache", 1),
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
INVOKE = re.compile(r'^\s*invoke-\w+(?:/range)?\s+\{([^}]*)\},\s+(\S+?)->([\w<>]+)\(')
MOVE = re.compile(r'^\s*move-object(?:/from16|/16)?\s+([vp]\d+),\s+([vp]\d+)\s*$')
REDEF = re.compile(r'^\s*(?:const(?:-string(?:/jumbo)?|/4|/16|/high16|/wide(?:/16|/32)?)?|new-instance|move-result(?:-object|-wide)?|sget(?:-object)?|iget(?:-object)?)\s+([vp]\d+)')
CLASSARG = re.compile(r'const-string(?:/jumbo)?\s+[vp]\d+,\s+"(com\.sec\.android\.app\.myfiles\.[^"]*)"')


def regs(argstr):
    argstr = argstr.strip()
    if ".." in argstr:
        a, b = [x.strip() for x in argstr.split("..")]
        if a[0] != b[0]:
            return {a, b}
        return {a[0] + str(i) for i in range(int(a[1:]), int(b[1:]) + 1)}
    return {x.strip() for x in argstr.split(",") if x.strip()}


def sites_in(path, old, anchor, window=None):
    """Every const-string site whose value is `old` and which feeds `anchor`.

    The register is followed forward through the method instead of counting lines: a
    fixed window is a guess, and a site that sits one line outside it is silently not
    covered while the expected count still matches. Aliases made with move-object are
    followed; the search stops when the register is written again, because at that point
    the old value is dead.
    """
    lines = open(path, encoding="utf-8", errors="surrogateescape").readlines()
    out = []
    for i, line in enumerate(lines):
        m = CONST.match(line.rstrip("\n"))
        if not m:
            continue
        value = m.group(2)
        if not (value == old or (old.endswith("/") and value.startswith(old))):
            continue
        if anchor is None:
            out.append((i, i, None))
            continue
        rm = re.search(r'const-string(?:/jumbo)?\s+([vp]\d+)', line)
        reg = rm.group(1)
        aliases = {reg}
        for j in range(i + 1, len(lines)):
            s = lines[j].strip()
            mv = MOVE.match(s)
            if mv and mv.group(2) in aliases:
                aliases.add(mv.group(1))
                continue
            rd = REDEF.match(s)
            if rd and rd.group(1) in aliases:
                break
            iv = INVOKE.match(s)
            if iv and (regs(iv.group(1)) & aliases):
                if anchor in (iv.group(2) + "->" + iv.group(3)):
                    cls = None
                    for k in range(i + 1, j + 3):
                        if k < len(lines):
                            c = CLASSARG.search(lines[k])
                            if c and c.group(1) != old:
                                cls = c.group(1)
                    out.append((i, j, cls))
                    break
                continue  # a different call uses the register; the value is still live
    return out


def main():
    # The tables are written against this app's names; a customised OLD_PKG/NEW_PKG has to
    # be honoured, or the tool moves nothing and still reports OK.
    global OLD, NEW
    ap = argparse.ArgumentParser()
    ap.add_argument("--tree", required=True)
    ap.add_argument("--rewrite", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--manifest", default=None)
    ap.add_argument("--old", default=OLD, help="the package name being replaced")
    ap.add_argument("--new", default=NEW, help="the package name to write")
    args = ap.parse_args()
    if not (args.rewrite or args.check):
        ap.error("give --rewrite or --check")
    if args.old != OLD or args.new != NEW:
        OLD, NEW = args.old, args.new

    problems = []
    moved = []

    def fix(literal):
        return literal.replace(_DEFAULT_OLD, OLD) if literal else literal

    for entry in MUST:
        rel, old, anchor, expected = entry[:4]
        old = fix(old)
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

    # Nothing may carry the old package in an authority-shaped literal unless it is
    # listed as deliberate. Class names, intent actions and Kotlin type names legitimately
    # keep the old package and are not this shape, so they do not trip this.
    import os as _os
    shapes = (lambda v: v == OLD
              or v.startswith("content://" + OLD)
              or v.startswith("package:" + OLD)
              or v.startswith("android.resource://" + OLD)
              or v.startswith(OLD + ".permission.")
              or v.startswith("/Android/data/" + OLD)
              or v.startswith("/Android/.Trash/" + OLD))
    keep_files = {rel for rel, _o, _e, _w in KEEP}
    stray = []
    for top in (("smali", "smali_classes2", "smali_classes3") if args.check else ()):
        base = _os.path.join(args.tree, top)
        for root, _d, files in _os.walk(base):
            for f in files:
                if not f.endswith(".smali"):
                    continue
                path = _os.path.join(root, f)
                rel = _os.path.relpath(path, args.tree)
                if rel in keep_files:
                    continue
                for i, line in enumerate(open(path, encoding="utf-8", errors="surrogateescape")):
                    m = CONST.match(line.rstrip("\n"))
                    if m and shapes(m.group(2)):
                        stray.append("%s:%d %s" % (rel, i + 1, m.group(2)))
    for x in stray:
        problems.append("old package in an authority-shaped literal, not listed: %s" % x)

    for rel, literal, expected in PATHS:
        literal = literal.replace(_DEFAULT_OLD, OLD)
        want = literal.replace(OLD, NEW)
        path = os.path.join(args.tree, rel)
        if not os.path.exists(path):
            problems.append("%s is missing" % rel)
            continue
        lines = open(path, encoding="utf-8", errors="surrogateescape").readlines()
        if args.rewrite:
            n = 0
            for i, line in enumerate(lines):
                m = CONST.match(line.rstrip("\n"))
                if m and m.group(2) == literal:
                    lines[i] = m.group(1) + want + m.group(3) + "\n"
                    n += 1
            if n != expected:
                problems.append("%s: expected %d path literal(s) %r, found %d"
                                % (rel, expected, literal, n))
            else:
                with open(path, "w", encoding="utf-8", errors="surrogateescape") as f:
                    f.writelines(lines)
                print("  %s  %s -> %s" % (rel.split("/")[-1], literal, want))
        else:
            left = sum(1 for line in lines
                       if (CONST.match(line.rstrip("\n")) or [None, None, None])[2] == literal)
            done = sum(1 for line in lines
                       if (CONST.match(line.rstrip("\n")) or [None, None, None])[2] == want)
            if left:
                problems.append("%s: %d path literal(s) still name the old package: %s"
                                % (rel, left, literal))
            if done != expected:
                problems.append("%s: expected %d moved path literal(s), found %d"
                                % (rel, expected, done))

    for rel, old, expected, why in KEEP:
        old = fix(old)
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
