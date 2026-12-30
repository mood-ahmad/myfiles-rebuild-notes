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
import json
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


def launcher_filters(data, pool):
    """Every intent-filter carrying android.intent.category.LAUNCHER, with its owner."""
    strings = pool["strings"]
    total = struct.unpack_from("<I", data, 4)[0]
    pos = pool["end"]
    stack = []
    filters = []
    found = []

    def attrs_of(off):
        out = {}
        acount = struct.unpack_from("<H", data, off + 28)[0]
        astart = struct.unpack_from("<H", data, off + 24)[0]
        for i in range(acount):
            a = off + 16 + astart + i * 20
            _ns, nm, _raw, _vs, _r0, dt, dv = struct.unpack_from("<IIIHBBI", data, a)
            if dt == 0x03:
                out[strings[nm]] = strings[dv]
        return out

    while pos < total:
        ctype, _hsz, csize = struct.unpack_from("<HHI", data, pos)
        if csize <= 0:
            break
        if ctype == 0x0102:
            name = strings[struct.unpack_from("<I", data, pos + 20)[0]]
            attrs = attrs_of(pos)
            if name == "intent-filter":
                owner = None
                for n, a in reversed(stack):
                    if n in ("activity", "activity-alias"):
                        owner = a.get("name")
                        break
                filters.append({"owner": owner, "actions": [], "cats": []})
            elif filters:
                if name == "action":
                    filters[-1]["actions"].append(attrs.get("name"))
                elif name == "category":
                    filters[-1]["cats"].append(attrs.get("name"))
            stack.append((name, attrs))
        elif ctype == 0x0103:
            name = strings[struct.unpack_from("<I", data, pos + 20)[0]]
            if name == "intent-filter" and filters:
                f = filters.pop()
                if "android.intent.category.LAUNCHER" in f["cats"]:
                    found.append(f)
            if stack:
                stack.pop()
        pos += csize
    return found


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--src", required=True, help="patched binary manifest (or an APK)")
    p.add_argument("--new", default="com.moodahmad.filez.manager",
                   help="the package name the manifest must carry")
    p.add_argument("--old", default="com.sec.android.app.myfiles")
    p.add_argument("--exported-allowlist", default=None,
                   help="components allowed to be exported without a permission, one per line")
    p.add_argument("--authority-map", default=None,
                   help="JSON from patch_manifest --authority-map: every old authority must be gone")
    p.add_argument("--expect-launcher", default=None, metavar="CLASS",
                   help="assert exactly one LAUNCHER intent-filter, owned by CLASS, "
                        "carrying android.intent.action.MAIN")
    args = p.parse_args(argv)

    data = read_manifest(args.src)
    pool = axml.parse_pool(data, 8)
    strings = pool["strings"]

    allowed_exported = set()
    if args.exported_allowlist:
        for line in open(args.exported_allowlist):
            line = line.strip()
            if line and not line.startswith("#"):
                allowed_exported.add(line.split("|")[0].strip())

    old_authorities = set()
    if args.authority_map:
        with open(args.authority_map) as f:
            old_authorities = {o for o, _n in json.load(f)}

    def is_old(v):
        return v == args.old or v.startswith(args.old + ".")

    def is_old_authority(v):
        # A short authority such as "myfiles" does not start with the package name, so
        # the package check above cannot see it. Compare against the rename map.
        return v in old_authorities

    checked = 0
    bad = []
    components = []
    leftovers = []

    for off, name_idx, _attrs in axml.walk(data, pool):
        elem = strings[name_idx]
        # Components are collected in document order; an intent-filter is a sibling that
        # follows its component, so the last component seen owns it. The element's own
        # chunk size does not include its children, which is why this is not a subtree walk.
        if elem in ("receiver", "service", "activity", "provider", "activity-alias"):
            _cnt = struct.unpack_from("<H", data, off + 28)[0]
            _start = struct.unpack_from("<H", data, off + 24)[0]
            _name = _exported = _perm = None
            for _i in range(_cnt):
                _a = off + 16 + _start + _i * 20
                _an = strings[struct.unpack_from("<I", data, _a + 4)[0]]
                _dv = struct.unpack_from("<I", data, _a + 16)[0]
                if _an == "name":
                    _name = strings[_dv]
                elif _an == "exported":
                    _exported = bool(_dv)
                elif _an == "permission":
                    _perm = strings[_dv]
            components.append([elem, _name, _exported, _perm, False])
        elif elem == "intent-filter" and components:
            components[-1][4] = True
        acount = struct.unpack_from("<H", data, off + 28)[0]
        astart = struct.unpack_from("<H", data, off + 24)[0]
        for i in range(acount):
            a = off + 16 + astart + i * 20
            _ns, name, raw_idx, _vsize, _res0, dtype, dval = struct.unpack_from(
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
            if elem == "manifest" and attr == "package" and value != args.new:
                # A misspelled package installs as a different app. Check the value,
                # not only that it is no longer the old one.
                bad.append("manifest@package = %r, expected %r" % (value, args.new))
            if target:
                checked += 1
                parts = [x.strip() for x in value.split(";")]
                for part in parts:
                    if is_old(part) or is_old_authority(part):
                        bad.append("%s@%s = %r" % (elem, attr, value))
                # The installer reads rawValue, not the typed value: both must agree.
                if raw_idx != 0xFFFFFFFF and raw_idx >= len(strings):
                    # Not the sentinel and not a string this file has: the attribute is
                    # malformed, and skipping it would hide exactly the case this checks.
                    bad.append("%s@%s: rawValue index %d is outside the string pool (%d strings)"
                               % (elem, attr, raw_idx, len(strings)))
                if raw_idx != 0xFFFFFFFF and raw_idx < len(strings):
                    raw_value = strings[raw_idx]
                    if raw_value != value:
                        bad.append("%s@%s: rawValue %r != typed value %r"
                                   % (elem, attr, raw_value, value))
                    elif is_old(raw_value):
                        bad.append("%s@%s: rawValue %r still references the old package"
                                   % (elem, attr, raw_value))
            if is_old(value):
                leftovers.append("%s@%s = %r" % (elem, attr, value))

    # A component with an intent-filter and no explicit android:exported is exported by
    # the pre-Android-12 default. This manifest targets 37, where aapt2 rejects that, so
    # its presence here means the manifest came from somewhere else: treat it as exported
    # and unauthorised rather than assume.
    for _elem, _name, _exported, _perm, _filter in components:
        if (_exported or (_exported is None and _filter)) and not _perm \
                and _name not in allowed_exported:
            bad.append("%s %s is exported without a permission and is not in the allowlist"
                       % (_elem, _name))

    launcher_fail = False
    if args.expect_launcher:
        filters = launcher_filters(data, pool)
        print("LAUNCHER intent-filters: %d" % len(filters))
        for f in filters:
            print("  owner=%s actions=%s" % (f["owner"], f["actions"]))
        if len(filters) != 1:
            print("FAIL: expected exactly one LAUNCHER intent-filter, found %d"
                  % len(filters))
            launcher_fail = True
        elif filters[0]["owner"] != args.expect_launcher:
            print("FAIL: LAUNCHER owner is %r, expected %r"
                  % (filters[0]["owner"], args.expect_launcher))
            launcher_fail = True
        elif "android.intent.action.MAIN" not in filters[0]["actions"]:
            print("FAIL: the LAUNCHER filter carries no android.intent.action.MAIN")
            launcher_fail = True
        else:
            print("OK: exactly one LAUNCHER entry, %s with MAIN" % args.expect_launcher)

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
    return 1 if (bad or launcher_fail) else 0


if __name__ == "__main__":
    sys.exit(main())
