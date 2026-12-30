#!/usr/bin/env python3
"""Rename the package inside a compiled resources.arsc (ResTable).

The resource table repeats the package name in the ``ResTable_package`` header, which
is what Android uses to match resources to the application package. It has to be
rewritten separately from the manifest.

The rename is an in-place overwrite of the header's 128-character UTF-16 name field.
Both names must fit in 127 characters; no offset in the file changes, so the output is
the original table with those bytes replaced and nothing else. On the reference APK
this reproduces the hand-patched table byte for byte (md5
2294cf0790b60e90114511285685bdf6).

Usage:
    patch_arsc.py --src base.apk --out build/resources.arsc
    patch_arsc.py --src resources.arsc --out out.arsc --old old.pkg --new new.pkg
"""

import argparse
import struct
import sys
import zipfile

RES_TABLE_TYPE = 0x0002
RES_TABLE_PACKAGE_TYPE = 0x0200
PACKAGE_NAME_OFFSET = 12  # ResTable_package: header(8) + id(4), then char16 name[128]
PACKAGE_NAME_SIZE = 256


def read_table(path):
    if path.lower().endswith(".apk"):
        with zipfile.ZipFile(path) as z:
            return z.read("resources.arsc")
    with open(path, "rb") as f:
        return f.read()


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--src", required=True, help="original APK, or a raw resources.arsc")
    p.add_argument("--out", required=True, help="where to write the patched table")
    p.add_argument("--old", default="com.sec.android.app.myfiles")
    p.add_argument("--new", default="com.moodahmad.filez.manager")
    args = p.parse_args(argv)

    data = read_table(args.src)
    typ, header_size, size = struct.unpack_from("<HHI", data, 0)
    if typ != RES_TABLE_TYPE:
        print("error: not a resource table (chunk type 0x%04x)" % typ, file=sys.stderr)
        return 2
    if size != len(data):
        print("error: table size %d does not match file size %d" % (size, len(data)),
              file=sys.stderr)
        return 2

    out = bytearray(data)
    found = 0
    pos = header_size
    while pos < size:
        ctype, _chsz, csize = struct.unpack_from("<HHI", data, pos)
        if csize <= 0:
            print("error: bad chunk size at %d" % pos, file=sys.stderr)
            return 2
        if ctype == RES_TABLE_PACKAGE_TYPE:
            name_off = pos + PACKAGE_NAME_OFFSET
            raw = data[name_off:name_off + PACKAGE_NAME_SIZE]
            current = raw.decode("utf-16-le", "replace").split("\x00")[0]
            if current == args.old:
                encoded = args.new.encode("utf-16-le")
                if len(encoded) > PACKAGE_NAME_SIZE - 2:
                    print("error: %r is too long for the package name field" % args.new,
                          file=sys.stderr)
                    return 2
                out[name_off:name_off + PACKAGE_NAME_SIZE] = \
                    encoded + b"\x00" * (PACKAGE_NAME_SIZE - len(encoded))
                found += 1
            else:
                print("note: package chunk at %d already reads %r" % (pos, current))
        pos += csize

    if found != 1:
        print("error: expected exactly one package chunk named %r, found %d"
              % (args.old, found), file=sys.stderr)
        return 2

    with open(args.out, "wb") as f:
        f.write(out)
    print("renamed %r -> %r, wrote %s (%d bytes)"
          % (args.old, args.new, args.out, len(out)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
