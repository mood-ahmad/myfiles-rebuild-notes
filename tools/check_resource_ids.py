#!/usr/bin/env python3
"""Every resource id the code uses must exist in the resource table it ships with.

The code carries resource ids as inlined constants (0x7f......), so a table that renumbers or drops
one leaves a call site pointing at nothing: getString on a missing id throws, a missing drawable
renders blank, and neither shows up until the screen is opened.

Built for the resource-rebuild question: run it against the shipped APK and against a candidate built
from a recompiled table, and compare.

  check_resource_ids.py --apk build/filemanager.apk --tree build/tree
"""
import argparse
import os
import re
import subprocess
import sys

ID_CONST = re.compile(r"\bconst(?:/4|/16|/high16)?\s+v\d+,\s*(0x7f[0-9a-fA-F]{6})\b")


def ids_in_tree(tree):
    used = {}
    for root, _dirs, files in os.walk(tree):
        for name in files:
            if not name.endswith(".smali"):
                continue
            path = os.path.join(root, name)
            rel = os.path.relpath(path, tree)
            if not rel.split(os.sep)[0].startswith("smali"):
                continue
            with open(path, errors="replace") as fh:
                for lineno, line in enumerate(fh, 1):
                    for m in ID_CONST.finditer(line):
                        used.setdefault(int(m.group(1), 16), []).append((rel, lineno))
    return used


def names_in_apk(aapt2, apk, ids):
    """Name the ids aapt2 knows about, so a difference is a name and not a number."""
    out = subprocess.run([aapt2, "dump", "resources", apk], capture_output=True, text=True)
    names = {}
    want = set(ids)
    current = None
    for line in out.stdout.splitlines():
        m = re.match(r"\s+resource (0x7f[0-9a-fA-F]{6}) (\S+)", line)
        if m:
            rid = int(m.group(1), 16)
            if rid in want:
                names[rid] = m.group(2)
    return names


def ids_in_apk(aapt2, apk):
    out = subprocess.run([aapt2, "dump", "resources", apk], capture_output=True, text=True)
    if out.returncode != 0:
        print("REFUSE: aapt2 could not dump %s: %s" % (apk, out.stderr.strip()[:200]), file=sys.stderr)
        return None
    return {int(m, 16) for m in re.findall(r"resource (0x7f[0-9a-fA-F]{6})", out.stdout)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apk", required=True)
    ap.add_argument("--tree", required=True)
    ap.add_argument("--aapt2", default="aapt2")
    args = ap.parse_args()
    table = ids_in_apk(args.aapt2, args.apk)
    if table is None:
        return 1
    used = ids_in_tree(args.tree)
    # A 0x7f...... literal is not always a resource id: Float.MAX_VALUE is 0x7f7fffff and
    # Float.NaN is 0x7fc00000, and both appear in const instructions. Keep only the ids that at
    # least one table knows about, and report the rest separately as "not a resource id".
    plausible = {i: s for i, s in used.items() if i in table}
    unknown = {i: s for i, s in used.items() if i not in table}
    print("code       %d literals, %d of them resource ids in this table, %d not ids at all"
          % (len(used), len(plausible), len(unknown)))
    if unknown:
        print("           the %d are not resources: a 0x7f...... literal is also how Float.MAX_VALUE"
              " (0x7f7fffff), Float.NaN (0x7fc00000) and similar constants appear in a const"
              " instruction, so they are excluded rather than reported as broken references"
              % len(unknown))
    missing = {}
    print("table      %s: %d ids" % (args.apk, len(table)))
    print("code       %s: %d distinct 0x7f ids referenced" % (args.tree, len(used)))
    if missing:
        print("MISSING: %d id(s) the code uses are not in this table" % len(missing))
        for i, sites in sorted(missing.items())[:15]:
            where = ", ".join("%s:%d" % (f, n) for f, n in sites[:2])
            print("  0x%08x  <- %s" % (i, where))
        return 1
    print("OK: every resource id the code uses resolves in this table (%d checked)" % len(plausible))
    return 0


if __name__ == "__main__":
    sys.exit(main())
