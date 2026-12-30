#!/usr/bin/env python3
"""Verify that a patched binary AndroidManifest.xml no longer references the old package.

Checks every permission and provider attribute that must be rewritten:

  manifest@package
  provider@authorities, provider@readPermission, provider@writePermission
  permission|permission-group|permission-tree|uses-permission|uses-permission-sdk-23 @name
  activity|service|receiver|provider @permission

and reports any remaining string anywhere in the manifest that starts with the old
package name, so component class names (which are meant to stay) can be seen separately.

Exit code 0 when no permission or provider attribute still references the old package.

Usage:
    verify_manifest.py --src build/AndroidManifest.xml --old com.sec.android.app.myfiles
"""

import argparse
import struct
import sys
import zipfile

import axml

PERMISSION_ELEMENTS = {
    "permission", "permission-group", "permission-tree",
    "uses-permission", "uses-permission-sdk-23",
}
COMPONENT_ELEMENTS = {"activity", "service", "receiver", "provider"}


def read_manifest(path):
    if path.lower().endswith(".apk"):
        with zipfile.ZipFile(path) as z:
            return z.read("AndroidManifest.xml")
    with open(path, "rb") as f:
        return f.read()


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--src", required=True, help="patched binary manifest (or an APK)")
    p.add_argument("--old", default="com.sec.android.app.myfiles")
    args = p.parse_args(argv)

    data = read_manifest(args.src)
    pool = axml.parse_pool(data, 8)
    strings = pool["strings"]

    def is_old(v):
        return v == args.old or v.startswith(args.old + ".")

    checked = 0
    bad = []
    leftovers = []

    for off, name_idx, _attrs in axml.walk(data, pool):
        elem = strings[name_idx]
        acount = struct.unpack_from("<H", data, off + 28)[0]
        astart = struct.unpack_from("<H", data, off + 24)[0]
        for i in range(acount):
            a = off + 16 + astart + i * 20
            _ns, name, _raw, _vsize, _res0, dtype, dval = struct.unpack_from(
                "<IIIHBBI", data, a)
            if dtype != 0x03:
                continue
            attr = strings[name]
            value = strings[dval]
            target = (
                (elem == "manifest" and attr == "package")
                or (elem == "provider" and attr in
                    ("authorities", "readPermission", "writePermission"))
                or (elem in PERMISSION_ELEMENTS and attr == "name")
                or (elem in COMPONENT_ELEMENTS and attr == "permission")
            )
            if target:
                checked += 1
                parts = [x.strip() for x in value.split(";")]
                for part in parts:
                    if is_old(part):
                        bad.append("%s@%s = %r" % (elem, attr, value))
            if is_old(value):
                leftovers.append("%s@%s = %r" % (elem, attr, value))

    print("checked %d permission/provider attributes against %r" % (checked, args.old))
    if bad:
        print("FAIL: %d still reference the old package:" % len(bad))
        for b in bad:
            print("  " + b)
    else:
        print("OK: no permission or provider attribute references the old package")

    if leftovers:
        print("note: %d attribute(s) still contain the old package (component class "
              "names are expected here and are not rewritten):" % len(leftovers))
        for l in leftovers:
            print("  " + l)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
