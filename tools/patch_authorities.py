#!/usr/bin/env python3
"""Carry the provider-authority renames from the manifest into the code.

patch_manifest.py renames the authorities of this app's content providers. Any code
that parses a Uri from one of those authorities, or registers a UriMatcher under it,
has to move with the manifest. When it does not, the provider is declared under one
name and queried under another: addURI never matches, query() falls through to
NO_MATCH, and there is no exception and no log line to show for it.

The rename map is produced by patch_manifest.py --authority-map, so the manifest stays
the single source of truth.

Only two shapes are rewritten, both of them unambiguous:

    "<old authority>"                  ->  "<new authority>"
    "content://<old authority>/..."    ->  "content://<new authority>/..."

A package name (com.sec.android.app.myfiles), an intent action
(com.sec.android.app.myfiles.action.X), a class name in a type descriptor, a resource
Uri (android.resource://com.sec.android.app.myfiles/...), and any authority that is not
in the map are all left exactly as they are.

  --rewrite  rewrite the decoded tree in place
  --check    fail (exit 1) if any renamed authority still appears as a string literal
"""
import argparse
import json
import os
import re
import sys

CONST = re.compile(r'^(\s*const-string(?:/jumbo)?\s+[vp]\d+,\s+")(.*)("\s*)$')


def load_map(path):
    with open(path) as f:
        pairs = json.load(f)
    return [(o, n) for o, n in pairs if o != n]


def rename_value(value, pairs):
    for old, new in pairs:
        if value == old:
            return new
        head = "content://" + old
        if value == head:
            return "content://" + new
        if value.startswith(head + "/"):
            return "content://" + new + value[len(head):]
    return None


def smali_files(tree):
    """Every .smali file under the tree's smali/, smali_classes2/, ... roots."""
    for top in sorted(os.listdir(tree)):
        if not (top == "smali" or top.startswith("smali_")):
            continue
        for root, _dirs, files in os.walk(os.path.join(tree, top)):
            for f in sorted(files):
                if f.endswith(".smali"):
                    yield os.path.join(root, f)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tree", required=True, help="decoded apktool tree")
    ap.add_argument("--map", required=True, help="JSON from patch_manifest --authority-map")
    ap.add_argument("--rewrite", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if not (args.rewrite or args.check):
        ap.error("give --rewrite or --check")

    pairs = load_map(args.map)
    if not pairs:
        print("no authority renames in %s" % args.map)
        return 0

    changed = []
    survivors = []
    for path in smali_files(args.tree):
        rel = os.path.relpath(path, args.tree)
        with open(path, encoding="utf-8", errors="surrogateescape") as f:
            lines = f.readlines()
        dirty = False
        for i, line in enumerate(lines):
            m = CONST.match(line.rstrip("\n"))
            if not m:
                continue
            new = rename_value(m.group(2), pairs)
            if new is None:
                continue
            if args.check:
                survivors.append((rel, i + 1, m.group(2)))
            else:
                lines[i] = m.group(1) + new + m.group(3) + "\n"
                changed.append((rel, i + 1, m.group(2), new))
                dirty = True
        if dirty:
            with open(path, "w", encoding="utf-8", errors="surrogateescape") as f:
                f.writelines(lines)

    if args.check:
        if survivors:
            print("FAIL: %d string literal(s) still use an authority the manifest renamed:"
                  % len(survivors), file=sys.stderr)
            for rel, line, value in survivors:
                print("  %s:%d  %s" % (rel, line, value), file=sys.stderr)
            return 1
        print("OK: no code string uses an authority the manifest renamed")
        return 0

    for rel, line, old, new in changed:
        print("  %s:%d  %s -> %s" % (rel, line, old, new))
    print("rewrote %d authority literal(s) in the decoded tree" % len(changed))
    return 0


if __name__ == "__main__":
    sys.exit(main())
