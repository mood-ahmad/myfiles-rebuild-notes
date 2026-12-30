#!/usr/bin/env python3
"""Rewrite the package identity inside a binary AndroidManifest.xml (AXML).

Renames every app-owned name in the manifest: the package attribute, the provider
authorities, provider readPermission/writePermission, permission declarations
(<permission>, <permission-group>, <permission-tree>), <uses-permission> and
<uses-permission-sdk-23> names, and the android:permission attribute on components.
Component class names (android:name on activity/service/receiver/provider/application)
are deliberately left alone: they are real class names inside the APK. Every string attribute it rewrites is normalised in *both* places a binary XML
stores a string value:

  * the typed value (``data``), which is a string-pool index, and
  * the ``rawValue`` index, which Android's installer actually reads.

Patching only the typed value leaves the original package name in ``rawValue``, and
``pm install`` answers ``INSTALL_FAILED_UPDATE_INCOMPATIBLE: Existing package
com.sec.android.app.myfiles``.

Usage:
    patch_manifest.py --src base.apk --out build/AndroidManifest.xml
    patch_manifest.py --src base.apk --out out.xml --old old.pkg --new new.pkg

``--src`` may be an APK (AndroidManifest.xml is read from the zip) or a raw AXML file.
"""

import argparse
import struct
import sys
import zipfile

import axml

RES_STRING_POOL = 0x0001
RES_XML = 0x0003
START = 0x0102

# Authority / permission names that carry the old package prefix in a different shape
# and therefore cannot be derived by prefix substitution.
DEFAULT_AUTH_MAP = {
    "myfiles": "mYfiles",
    "myfilesClipData": "mYfilesClipData",
    "myfilesSupportMaintenanceMode": "mYfilesSupportMaintenanceMode",
    "MyFilesKeywordCraftTest": "MFilesKeywordCraftTest2",
    "MyFilesSearchCraftTest": "MFilesSearchCraftTest2",
    "com.samsung.android.sdk.ocr.resourcemanager":
        "com.samsung.android.sdk.ocr.resourcemanagex",
}

# Elements whose android:name is a permission name we own.
PERMISSION_ELEMENTS = {
    "permission", "permission-group", "permission-tree",
    "uses-permission", "uses-permission-sdk-23",
}
# Components whose android:permission attribute names a permission.
COMPONENT_ELEMENTS = {"activity", "service", "receiver", "provider"}

ATTR_RAW = 8    # offset of rawValue inside a ResXMLTree_attribute
ATTR_DATA = 16  # offset of the typed data value


def read_manifest(path):
    if path.lower().endswith(".apk"):
        with zipfile.ZipFile(path) as z:
            return z.read("AndroidManifest.xml")
    with open(path, "rb") as f:
        return f.read()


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
    args = p.parse_args(argv)

    old, new = args.old, args.new
    if len(old) != len(new):
        print("error: package names must be the same length "
              "(%d vs %d) so resource offsets stay valid" % (len(old), len(new)),
              file=sys.stderr)
        return 2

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
            if dtype != 0x03:  # only string attributes
                continue
            attr = strings[name]
            value = strings[dval]
            target = None
            if elem == "manifest" and attr == "package":
                target = new
            elif elem == "provider" and attr == "authorities":
                parts = [x.strip() for x in value.split(";")]
                renamed = [rename(x) for x in parts]
                if all(renamed):
                    target = ";".join(renamed)
            elif elem == "provider" and attr in ("readPermission", "writePermission"):
                # The provider's own permission gates, which name our permissions.
                target = rename(value)
            elif elem in PERMISSION_ELEMENTS and attr == "name":
                # <permission>, <permission-group>, <permission-tree>,
                # <uses-permission>, <uses-permission-sdk-23>
                target = rename(value)
            elif elem in COMPONENT_ELEMENTS and attr == "permission":
                # android:permission on an activity/service/receiver/provider
                target = rename(value)
            if target:
                idx = add(target)
                patches.append((a + ATTR_DATA, idx))  # typed value
                patches.append((a + ATTR_RAW, idx))   # raw value, read by the installer

    new_pool = axml.build_pool(pool, strings + new_strings)
    delta = len(new_pool) - pool["size"]

    out = bytearray()
    out += man[0:8]
    out[4:8] = struct.pack("<I", struct.unpack_from("<I", man, 4)[0] + delta)
    out += new_pool
    out += man[pool["end"]:]
    for off_new, idx in patches:
        struct.pack_into("<I", out, off_new + delta, idx)

    with open(args.out, "wb") as f:
        f.write(out)

    print("patches: %d (%d attributes, typed + raw), new strings: %d, delta: %d"
          % (len(patches) // 2, len(patches) // 2, len(new_strings), delta))
    print("wrote %s" % args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
