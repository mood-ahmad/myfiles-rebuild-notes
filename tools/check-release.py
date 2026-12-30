#!/usr/bin/env python3
"""Refuse to release an APK that was not built from the commit it is tagged at.

versionCode is derived: base versionCode + the number of commits reachable from the
build commit. So the number in the APK is a fingerprint of the commit it was built
from, and a mismatch means the file and the tag disagree - a release that installs
but does not contain what the tag says it does.

  check-release.py --apk build/filemanager.apk --commit <sha>

Exit 0 when they agree, 1 when they do not.
"""
import argparse
import hashlib
import json
import os
import re
import struct
import subprocess
import sys
import zipfile


def version_code(apk):
    """Read versionCode straight out of the binary manifest, no build-tools needed."""
    data = zipfile.ZipFile(apk).read("AndroidManifest.xml")
    # string pool
    (pool_type, pool_hsize, pool_size, count, _styles, flags, strings_start,
     _styles_start) = struct.unpack_from("<HHIIIIII", data, 8)
    utf8 = bool(flags & 0x100)
    offsets = struct.unpack_from("<%dI" % count, data, 8 + pool_hsize)
    base = 8 + strings_start
    strings = []
    for off in offsets:
        p = base + off
        if utf8:
            n = data[p]
            p += 1
            if n & 0x80:
                p += 1
            n = data[p]
            p += 1
            if n & 0x80:
                n = ((n & 0x7F) << 8) | data[p]
                p += 1
            strings.append(data[p:p + n].decode("utf-8", "replace"))
        else:
            n = struct.unpack_from("<H", data, p)[0]
            p += 2
            if n & 0x8000:
                n = ((n & 0x7FFF) << 16) | struct.unpack_from("<H", data, p)[0]
                p += 2
            strings.append(data[p:p + 2 * n].decode("utf-16-le", "replace"))
    # walk elements: find manifest@versionCode (an int attribute)
    p = 8 + pool_size
    while p < len(data) - 8:
        ctype, hsize, csize = struct.unpack_from("<HHI", data, p)
        if ctype == 0x0102:  # START_ELEMENT
            name_idx = struct.unpack_from("<I", data, p + 20)[0]
            attr_start = struct.unpack_from("<H", data, p + 24)[0]
            attr_count = struct.unpack_from("<H", data, p + 28)[0]
            if strings[name_idx] == "manifest":
                for i in range(attr_count):
                    a = p + 16 + attr_start + i * 20
                    aname = strings[struct.unpack_from("<I", data, a + 4)[0]]
                    if aname == "versionCode":
                        return struct.unpack_from("<I", data, a + 16)[0]
        if csize == 0:
            break
        p += csize
    raise SystemExit("versionCode not found in %s" % apk)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apk", required=True)
    ap.add_argument("--commit", required=True)
    ap.add_argument("--base-code", type=int, default=1560303000)
    ap.add_argument("--repo", default=".")
    args = ap.parse_args()

    sha = subprocess.run(["git", "-C", args.repo, "rev-parse", args.commit],
                         capture_output=True, text=True, check=True).stdout.strip()
    shallow = subprocess.run(["git", "-C", args.repo, "rev-parse", "--is-shallow-repository"],
                             capture_output=True, text=True).stdout.strip()
    counted = subprocess.run(["git", "-C", args.repo, "rev-list", "--count", sha],
                             capture_output=True, text=True)
    if counted.returncode != 0:
        print("REFUSE: %s is not a commit in %s, so there is nothing to check the APK "
              "against" % (sha, args.repo), file=sys.stderr)
        return 1
    commits = int(counted.stdout)
    if shallow == "true":
        print("history     SHALLOW: this clone does not have the full history, so the commit "
              "count is not the real one. Run 'git fetch --unshallow' and try again.",
              file=sys.stderr)
        return 1
    code = version_code(args.apk)
    md5 = hashlib.md5(open(args.apk, "rb").read()).hexdigest()
    size = os.path.getsize(args.apk)

    print("commit      %s" % sha)
    print("commits     %d" % commits)
    print("versionCode %d (base %d + %d)" % (code, args.base_code, code - args.base_code))
    print("md5         %s" % md5)
    print("bytes       %d" % size)
    info = None
    try:
        info = json.loads(zipfile.ZipFile(args.apk).read("build-info.json"))
    except KeyError:
        print("provenance  MISSING: this APK carries no build-info.json, so there is no "
              "evidence of the commit it came from. Builds before 5e0a50b4 do not carry "
              "it: that is an unverifiable artifact, not a bad one. Rebuild at the commit "
              "you mean to release.", file=sys.stderr)
        return 1
    print("provenance  %s (%s commits, versionCode %s)"
          % (info.get("commit"), info.get("commits"), info.get("versionCode")))
    if info.get("commit") != sha:
        print("REFUSE: the APK was built from %s, not from the tagged commit %s"
              % (info.get("commit"), sha), file=sys.stderr)
        return 1
    if info.get("versionCode") != code:
        print("REFUSE: the manifest says versionCode %s and the provenance says %s"
              % (code, info.get("versionCode")), file=sys.stderr)
        return 1
    if code - args.base_code != commits:
        print("REFUSE: the APK was built from a commit with %d commits, not %d; "
              "rebuild at the tagged commit" % (code - args.base_code, commits),
              file=sys.stderr)
        return 1
    print("OK: the APK was built from the commit it is tagged at")
    return 0


if __name__ == "__main__":
    sys.exit(main())
