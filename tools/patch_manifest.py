#!/usr/bin/env python3
"""Rewrite the package identity inside a binary AndroidManifest.xml (AXML).

What moves: the application's package attribute, the provider authorities, provider
readPermission/writePermission, permission declarations (<permission>,
<permission-group>, <permission-tree>), <uses-permission> and <uses-permission-sdk-23>
names, and the android:permission attribute on components.

What does not move, on purpose: component class names (android:name on
activity/service/receiver/provider/application). The dex classes keep the names they were
compiled with; only the application's package changes. In the patched manifest 60 of the 98
components still start with com.sec.android.app.myfiles, and that is correct - rewriting
them would point at classes that do not exist.

Every string attribute it rewrites is normalised in *both* places a binary XML stores a
string value:

  * the typed value (``data``), which is a string-pool index, and
  * the ``rawValue`` index, which Android's installer actually reads.

Patching only the typed value leaves the original package name in ``rawValue``, and
``pm install`` answers ``INSTALL_FAILED_UPDATE_INCOMPATIBLE: Existing package
com.sec.android.app.myfiles``.

It also removes whole elements (test-only activities by default) and can set the
manifest's versionCode.

Usage:
    patch_manifest.py --src base.apk --out build/AndroidManifest.xml
    patch_manifest.py --src base.apk --out out.xml --version-code 1560303001
    patch_manifest.py --src base.apk --out out.xml --keep-test-activities
"""

import argparse
import json
import struct
import sys
import zipfile

import axml

RES_STRING_POOL = 0x0001
RES_XML_START_ELEMENT = 0x0102
RES_XML_END_ELEMENT = 0x0103

# Authority / permission names that carry the old package prefix in a different shape
# and therefore cannot be derived by prefix substitution.
DEFAULT_AUTH_MAP = {
    "myfiles": "mYfiles",
    "myfilesClipData": "mYfilesClipData",
    "myfilesSupportMaintenanceMode": "mYfilesSupportMaintenanceMode",
    "MyFilesKeywordCraftTest": "MFilesKeywordCraftTest2",
    "MyFilesSearchCraftTest": "MFilesSearchCraftTest2",
}

# Authorities that belong to a third-party SDK, not to us. They are only *queried* here
# (a <queries><provider> entry), so renaming them would break the SDK's provider
# resolution: leave them exactly as they are.
KEEP_AUTHORITIES = {
    "com.samsung.android.sdk.ocr.resourcemanager",
}

# Elements whose android:name is a permission name we own.
PERMISSION_ELEMENTS = {
    "permission", "permission-group", "permission-tree",
    "uses-permission", "uses-permission-sdk-23",
}
# Components whose android:permission attribute names a permission.
COMPONENT_ELEMENTS = {"activity", "service", "receiver", "provider"}

# Test-only activities that ship in the release manifest, exported and each carrying a
# LAUNCHER category (which is where the extra launcher icon comes from).
DEFAULT_REMOVE = (
    "androidx.test.core.app.InstrumentationActivityInvoker$BootstrapActivity",
    "androidx.test.core.app.InstrumentationActivityInvoker$EmptyActivity",
    "androidx.test.core.app.InstrumentationActivityInvoker$EmptyFloatingActivity",
)

LAUNCHER_CATEGORY = "android.intent.category.LAUNCHER"

ATTR_RAW = 8    # offset of rawValue inside a ResXMLTree_attribute
ATTR_DATA = 16  # offset of the typed data value


def read_manifest(path):
    if path.lower().endswith(".apk"):
        with zipfile.ZipFile(path) as z:
            return z.read("AndroidManifest.xml")
    with open(path, "rb") as f:
        return f.read()


def cut_ranges(data, ranges):
    """Delete byte ranges (start, end) from ``data`` and fix the file size."""
    if not ranges:
        return data, []
    out = bytearray(data)
    for start, end in sorted(ranges, reverse=True):
        del out[start:end]
    struct.pack_into("<I", out, 4,
                     struct.unpack_from("<I", out, 4)[0] - sum(e - s for s, e in ranges))
    return bytes(out), ranges


def strip_launcher(data, keep):
    """Remove every LAUNCHER entry that does not belong to ``keep``.

    For each intent-filter carrying android.intent.category.LAUNCHER whose owning
    activity is not ``keep``: remove the whole intent-filter when it holds nothing but
    that category, otherwise remove just the category element. The component itself is
    never removed - the app may start it internally.
    """
    pool = axml.parse_pool(data, 8)
    strings = pool["strings"]
    total = struct.unpack_from("<I", data, 4)[0]
    pos = pool["end"]
    stack = []          # (element name, attrs dict)
    filters = []        # dicts for open intent-filters
    cuts = []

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
            raise SystemExit("error: bad chunk size at %d" % pos)
        if ctype == RES_XML_START_ELEMENT:
            name = strings[struct.unpack_from("<I", data, pos + 20)[0]]
            attrs = attrs_of(pos)
            if name == "intent-filter":
                owner = None
                for n, a in reversed(stack):
                    if n in ("activity", "activity-alias"):
                        owner = a.get("name")
                        break
                filters.append({"start": pos, "end": None, "owner": owner,
                                "actions": 0, "children": 0, "cat": None})
            elif filters:
                f = filters[-1]
                f["children"] += 1
                if name == "action":
                    f["actions"] += 1
                elif name == "category" and attrs.get("name") == LAUNCHER_CATEGORY:
                    f["cat"] = (pos, pos + csize)
            stack.append((name, attrs))
        elif ctype == RES_XML_END_ELEMENT:
            name = strings[struct.unpack_from("<I", data, pos + 20)[0]]
            if name == "intent-filter" and filters:
                f = filters.pop()
                f["end"] = pos + csize
                if f["cat"] and f["owner"] != keep:
                    if f["actions"] == 0 and f["children"] == 1:
                        cuts.append((f["start"], f["end"]))
                    else:
                        cuts.append(f["cat"])
            if stack:
                stack.pop()
        pos += csize

    return cut_ranges(data, cuts)


def remove_elements(data, names):
    """Remove every element whose name is in ``names``, with its whole subtree."""
    pool = axml.parse_pool(data, 8)
    strings = pool["strings"]
    total = struct.unpack_from("<I", data, 4)[0]
    cuts = []
    pos = pool["end"]
    while pos < total:
        ctype, _hsz, csize = struct.unpack_from("<HHI", data, pos)
        if csize <= 0:
            raise SystemExit("error: bad chunk size at %d" % pos)
        if ctype == RES_XML_START_ELEMENT:
            name = strings[struct.unpack_from("<I", data, pos + 20)[0]]
            # The class we match on is the element's android:name attribute.
            acount = struct.unpack_from("<H", data, pos + 28)[0]
            astart = struct.unpack_from("<H", data, pos + 24)[0]
            value = None
            for i in range(acount):
                a = pos + 16 + astart + i * 20
                _ns, aname, _raw, _vs, _r0, dtype, dval = struct.unpack_from(
                    "<IIIHBBI", data, a)
                if dtype == 0x03 and strings[aname] == "name":
                    value = strings[dval]
                    break
            if name == "activity" and value in names:
                depth = 1
                p = pos + csize
                while p < total and depth:
                    t2, _h2, s2 = struct.unpack_from("<HHI", data, p)
                    if t2 == RES_XML_START_ELEMENT:
                        depth += 1
                    elif t2 == RES_XML_END_ELEMENT:
                        depth -= 1
                    p += s2
                if depth:
                    raise SystemExit("error: unbalanced element %r" % name)
                cuts.append((pos, p))
                pos = p
                continue
        pos += csize

    if not cuts:
        return data, []

    removed = []
    out = bytearray(data)
    for start, end in reversed(cuts):
        removed.append((start, end))
        del out[start:end]
    struct.pack_into("<I", out, 4, struct.unpack_from("<I", out, 4)[0] - sum(
        e - s for s, e in cuts))
    return bytes(out), removed


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--src", required=True,
                   help="original APK, or a raw AndroidManifest.xml")
    p.add_argument("--out", required=True,
                   help="where to write the patched binary manifest")
    p.add_argument("--old", default="com.sec.android.app.myfiles",
                   help="package name to replace (default: %(default)s)")
    p.add_argument("--new", default="com.moodahmad.filez.manager",
                   help="replacement package name (default: %(default)s)")
    p.add_argument("--version-code", type=int, default=None,
                   help="write this versionCode into the manifest")
    p.add_argument("--remove-activity", action="append", default=None,
                   metavar="CLASS",
                   help="remove this activity element entirely (repeatable)")
    p.add_argument("--keep-test-activities", action="store_true",
                   help="do not remove the androidx.test invoker activities")
    p.add_argument("--unexport", action="append", default=None, metavar="CLASS",
                   help="set android:exported=false on this component")
    p.add_argument("--authority-map", default=None,
                   help="write the provider authority renames as JSON, for "
                        "patch_authorities.py")
    p.add_argument("--keep-launcher", default="com.sec.android.app.myfiles.ui.MainActivity",
                   help="the only activity allowed a LAUNCHER entry "
                        "(default: %(default)s)")
    args = p.parse_args(argv)

    old, new = args.old, args.new
    if not old or not new:
        print("error: --old and --new must not be empty", file=sys.stderr)
        return 2
    # No length constraint: the new strings are appended to the pool and every attribute
    # offset is shifted by the pool delta. (patch_arsc.py is the one with a length limit,
    # because it overwrites a fixed 128-unit field in place.)

    remove = list(args.remove_activity or [])
    if not args.keep_test_activities:
        remove += [n for n in DEFAULT_REMOVE if n not in remove]

    man = bytearray(read_manifest(args.src))
    pool = axml.parse_pool(bytes(man), 8)
    strings = pool["strings"]

    def rename(s):
        if s == old:
            return new
        if s.startswith(old + "."):
            return new + s[len(old):]
        if s in DEFAULT_AUTH_MAP:
            return DEFAULT_AUTH_MAP[s]
        return None

    patches = []  # (offset, new_string_index)
    int_patches = []  # (offset, value)
    kept = []  # (element, attribute, value) that belongs to someone else
    authority_pairs = []  # (old, new) for every provider authority renamed
    new_strings = []
    index_of = {}

    def add(s):
        if s not in index_of:
            index_of[s] = pool["cnt"] + len(new_strings)
            new_strings.append(s)
        return index_of[s]

    for off, name_idx, _attrs in axml.walk(bytes(man), pool):
        elem = strings[name_idx]
        acount = struct.unpack_from("<H", man, off + 28)[0]
        astart = struct.unpack_from("<H", man, off + 24)[0]
        for i in range(acount):
            a = off + 16 + astart + i * 20
            _ns, name, _raw, _vsize, _res0, dtype, dval = struct.unpack_from(
                "<IIIHBBI", man, a)
            attr = strings[name]

            if (args.unexport and elem in ("receiver", "service", "activity", "provider")
                    and attr == "exported"):
                continue  # handled below, once the component's name is known
            if elem == "manifest" and attr == "versionCode" and args.version_code:
                if dtype != 0x10:
                    print("error: versionCode is not a decimal int (dtype 0x%02x)" % dtype,
                          file=sys.stderr)
                    return 2
                int_patches.append((a + ATTR_DATA, args.version_code))
                continue

            if dtype != 0x03:  # only string attributes below here
                continue
            value = strings[dval]
            target = None
            if elem == "manifest" and attr == "package":
                target = new
            elif elem == "provider" and attr == "authorities":
                parts = [x.strip() for x in value.split(";")]
                if all(x in KEEP_AUTHORITIES for x in parts):
                    continue  # a third-party SDK's own authority, left untouched
                renamed = [rename(x) for x in parts]
                if not all(renamed):
                    print("error: provider authority %r has no mapping; add it to "
                          "AUTH_MAP, KEEP_AUTHORITIES, or the rename rules" % value,
                          file=sys.stderr)
                    return 2
                target = ";".join(renamed)
                authority_pairs.extend(zip(parts, renamed))
            elif elem == "provider" and attr in ("readPermission", "writePermission"):
                # The provider's own permission gates, which name our permissions.
                target = rename(value)
                if target is None:
                    kept.append((elem, attr, value))
            elif elem in PERMISSION_ELEMENTS and attr == "name":
                # <permission>, <permission-group>, <permission-tree>,
                # <uses-permission>, <uses-permission-sdk-23>
                target = rename(value)
                if target is None:
                    kept.append((elem, attr, value))
            elif elem in COMPONENT_ELEMENTS and attr == "permission":
                # android:permission on an activity/service/receiver/provider
                target = rename(value)
                if target is None:
                    kept.append((elem, attr, value))
            if target:
                idx = add(target)
                patches.append((a + ATTR_DATA, idx))  # typed value
                patches.append((a + ATTR_RAW, idx))   # raw value, read by the installer

    if args.unexport:
        wanted = set(args.unexport)
        for off, name_idx, _attrs in axml.walk(bytes(man), pool):
            elem = strings[name_idx]
            if elem not in ("receiver", "service", "activity", "provider"):
                continue
            cnt = struct.unpack_from("<H", man, off + 28)[0]
            start = struct.unpack_from("<H", man, off + 24)[0]
            comp_name = None
            exported_at = None
            for i in range(cnt):
                a = off + 16 + start + i * 20
                attr = strings[struct.unpack_from("<I", man, a + 4)[0]]
                dval = struct.unpack_from("<I", man, a + 16)[0]
                if attr == "name":
                    comp_name = strings[dval]
                elif attr == "exported":
                    exported_at = a
            if comp_name in wanted:
                if exported_at is None:
                    print("warning: %s has no android:exported to turn off" % comp_name,
                          file=sys.stderr)
                else:
                    int_patches.append((exported_at + ATTR_DATA, 0))
                    print("unexported %s" % comp_name)

    new_pool = axml.build_pool(pool, strings + new_strings)
    delta = len(new_pool) - pool["size"]

    out = bytearray()
    out += man[0:8]
    out[4:8] = struct.pack("<I", struct.unpack_from("<I", man, 4)[0] + delta)
    out += new_pool
    out += man[pool["end"]:]
    for off_new, idx in patches:
        struct.pack_into("<I", out, off_new + delta, idx)
    for off_new, value in int_patches:
        struct.pack_into("<I", out, off_new + delta, value)

    out, removed = remove_elements(bytes(out), set(remove))
    for start, end in removed:
        print("removed element at %d (%d bytes)" % (start, end - start))

    out, stripped = strip_launcher(bytes(out), args.keep_launcher)
    for start, end in stripped:
        print("removed launcher entry at %d (%d bytes)" % (start, end - start))

    with open(args.out, "wb") as f:
        f.write(out)

    if args.authority_map:
        with open(args.authority_map, "w") as f:
            json.dump([list(x) for x in authority_pairs if x[0] != x[1]], f, indent=2)
        print("authority map: %d renames -> %s"
              % (len([x for x in authority_pairs if x[0] != x[1]]), args.authority_map))

    print("patches: %d (%d attributes, typed + raw), new strings: %d, delta: %d"
          % (len(patches) // 2, len(patches) // 2, len(new_strings), delta))
    if kept:
        print("left unchanged (%d), they name a permission this app does not own:"
              % len(kept))
        for elem, attr, value in kept:
            print("  %s@%s = %s" % (elem, attr, value))
    if args.version_code:
        print("versionCode set to %d" % args.version_code)
    print("wrote %s (%d bytes)" % (args.out, len(out)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
