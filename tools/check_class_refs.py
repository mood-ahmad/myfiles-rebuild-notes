#!/usr/bin/env python3
"""Fail when a patched smali file calls a class that does not exist in the tree.

The build re-decodes the tree from the base APK before applying patches, so a class that a patch
adds and a call site that a *later* patch adds can drift apart: the build stays green because dex
assembly does not resolve cross-references, and the APK dies at runtime with
NoClassDefFoundError on the first screen that reaches the call.

This walks every reference to a class in this app's own namespace and checks that the class has a
smali file somewhere in the tree. It covers invoke-*, new-instance, field access and anything else
that names a type, because they all fail the same way at different moments.

  check_class_refs.py --tree build/tree

Exit 0 when every referenced class exists, 1 when one does not.
"""
import argparse
import os
import re
import sys

NAMESPACES = ("com/sec/android/app/myfiles/", "com/moodahmad/")
REF = re.compile(r"L(com/(?:sec/android/app/myfiles|moodahmad)/[A-Za-z0-9_$/]+);")


def classes_in_tree(tree):
    found = set()
    for root, _dirs, files in os.walk(tree):
        for name in files:
            if name.endswith(".smali"):
                rel = os.path.relpath(os.path.join(root, name), tree)
                parts = rel.split(os.sep)
                if parts and parts[0].startswith("smali"):
                    found.add("/".join(parts[1:])[: -len(".smali")])
    return found


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tree", required=True)
    ap.add_argument("--record", help="write the classes that are missing in this tree, as a baseline")
    ap.add_argument("--baseline", help="fail only for classes missing here that are not in this baseline")
    args = ap.parse_args()
    tree = args.tree
    if not os.path.isdir(tree):
        print("REFUSE: no tree at %s" % tree, file=sys.stderr)
        return 1
    existing = classes_in_tree(tree)
    missing = {}
    scanned = 0
    for root, _dirs, files in os.walk(tree):
        for name in files:
            if not name.endswith(".smali"):
                continue
            path = os.path.join(root, name)
            rel = os.path.relpath(path, tree)
            if not rel.split(os.sep)[0].startswith("smali"):
                continue
            scanned += 1
            with open(path, errors="replace") as fh:
                for lineno, line in enumerate(fh, 1):
                    for ref in REF.findall(line):
                        if ref not in existing:
                            missing.setdefault(ref, []).append((rel, lineno))
    if args.record:
        with open(args.record, "w") as fh:
            fh.write("\n".join(sorted(missing)) + ("\n" if missing else ""))
        print("recorded %d class(es) already missing in this tree -> %s" % (len(missing), args.record))
        return 0
    if args.baseline:
        known = set()
        if os.path.exists(args.baseline):
            with open(args.baseline) as fh:
                known = {line.strip() for line in fh if line.strip()}
        new = {k: v for k, v in missing.items() if k not in known}
        if new:
            print("REFUSE: %d class reference(s) introduced by a patch point at a class with no "
                  "smali file in the tree." % len(new))
            for ref, sites in sorted(new.items())[:20]:
                where = ", ".join("%s:%d" % (f, n) for f, n in sites[:3])
                print("  L%s;  <- %s%s" % (ref, where, " (+%d more)" % (len(sites) - 3) if len(sites) > 3 else ""))
            return 1
        print("OK: no patch introduced a reference to a missing class (%d already missing in the "
              "base APK, unchanged)" % len(known))
        return 0
    if missing:
        print("REFUSE: %d class reference(s) point at a class with no smali file in the tree."
              % len(missing))
        for ref, sites in sorted(missing.items())[:20]:
            where = ", ".join("%s:%d" % (f, n) for f, n in sites[:3])
            print("  L%s;  <- %s%s" % (ref, where, " (+%d more)" % (len(sites) - 3) if len(sites) > 3 else ""))
        if len(missing) > 20:
            print("  ... and %d more" % (len(missing) - 20))
        return 1
    print("OK: every class referenced from %d smali files exists in the tree" % scanned)
    return 0


if __name__ == "__main__":
    sys.exit(main())
