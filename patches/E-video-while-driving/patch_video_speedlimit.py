#!/usr/bin/env python3
# ---------------------------------------------------------------------------
# Byte-patch for sv.video (storage/app/sv.video/bin/video)
#
# Removes the "video playback while driving" restriction inside the video app:
#   * SVPVbusProxy::GetSpeedLimitedStatus() always returns false, so the app
#     never sees "speed limited" during activation / on-demand queries;
#   * SVPVideoEvent::SetSpeedLimitedStatus(bool) becomes a no-op, so the
#     OnSpeedLimitedEvent(true) from svp.svc.vbus can no longer set the
#     mSpeedLimite flag or switch UI to SubModule_SpeedLimit / op-hide.
#
# Patch sites (file offset == .text VA for this ELF):
#   1) 0x81580  SVPVbusProxy::GetSpeedLimitedStatus()
#      before: fd 7b bc a9 a2 00 00 b0   stp x29,x30,[sp,#-64]! ; adrp x2,...
#      after:  00 00 80 52 c0 03 5f d6   mov w0,#0 ; ret
#   2) 0x658C0  SVPVideoEvent::SetSpeedLimitedStatus(bool)
#      before: fd 7b b8 a9               stp x29,x30,[sp,#-128]!
#      after:  c0 03 5f d6               ret
#
# The app lives on the storage partition (/storage/app/sv.video/bin/video),
# so this patch does NOT require patching svp.svc.vbus (patch 1) and leaves
# speed_limited semantics for all other apps untouched.
#
# Usage:
#   patch_video_speedlimit.py <file>              # check only
#   patch_video_speedlimit.py <file> --apply      # in-place, <file>.orig backup
#   patch_video_speedlimit.py <file> --revert     # restore from <file>.orig
#   patch_video_speedlimit.py <file> --out X      # write patched copy to X
# ---------------------------------------------------------------------------
import argparse
import hashlib
import os
import shutil
import sys

SITES = [
    {
        "name": "SVPVbusProxy::GetSpeedLimitedStatus",
        "off": 0x81580,
        "orig": bytes.fromhex("fd7bbca9a20000b0"),   # stp x29,x30,[sp,#-64]! ; adrp x2,...
        "patch": bytes.fromhex("00008052c0035fd6"),  # mov w0,#0 ; ret
    },
    {
        "name": "SVPVideoEvent::SetSpeedLimitedStatus",
        "off": 0x658C0,
        "orig": bytes.fromhex("fd7bb8a9"),           # stp x29,x30,[sp,#-128]!
        "patch": bytes.fromhex("c0035fd6"),          # ret
    },
]

KNOWN_SHA256 = "98907ecffd4007e67a2137b8c893f2827da8b910a0273304a6607eddcaf44519"


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    with open(path, "rb") as f:
        return f.read()


def write(path, data):
    with open(path, "wb") as f:
        f.write(data)


def site_state(data, site):
    off = site["off"]
    cur = data[off:off + len(site["orig"])]
    if cur == site["patch"]:
        return "PATCHED"
    if cur == site["orig"]:
        return "ORIGINAL"
    return "UNKNOWN (%s)" % cur.hex()


def status(data):
    states = [site_state(data, s) for s in SITES]
    if all(s == "PATCHED" for s in states):
        return "PATCHED (speed limit bypassed in sv.video)"
    if all(s == "ORIGINAL" for s in states):
        return "ORIGINAL (video blocked by speed_limited)"
    return "MIXED/UNKNOWN"


def apply_patches(data):
    out = bytearray(data)
    for s in SITES:
        off = s["off"]
        out[off:off + len(s["patch"])] = s["patch"]
    return bytes(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--revert", action="store_true")
    ap.add_argument("--out")
    ap.add_argument("--force", action="store_true", help="skip known-sha256 check")
    args = ap.parse_args()

    path = args.file
    if not os.path.isfile(path):
        sys.exit("[-] not found: %s" % path)

    data = read(path)
    print("[i] file   : %s" % path)
    print("[i] size   : %d" % len(data))
    print("[i] sha256 : %s" % sha256(data))
    print("[i] state  : %s" % status(data))
    for s in SITES:
        off = s["off"]
        print("    - %-45s @0x%X: %s" %
              (s["name"], off, site_state(data, s)))

    if args.revert:
        bak = path + ".orig"
        if not os.path.isfile(bak):
            sys.exit("[-] no backup: %s" % bak)
        shutil.copy2(bak, path)
        print("[+] reverted from %s" % bak)
        return

    if args.apply:
        if all(site_state(data, s) == "PATCHED" for s in SITES):
            print("[=] already patched, nothing to do")
            return
        for s in SITES:
            if site_state(data, s) != "ORIGINAL":
                sys.exit("[-] unexpected bytes at 0x%X (%s); abort"
                         % (s["off"], site_state(data, s)))
        if not args.force and sha256(data) != KNOWN_SHA256:
            print("[!] sha256 differs from known-good build; use --force to override")
            sys.exit(1)
        bak = path + ".orig"
        if not os.path.isfile(bak):
            shutil.copy2(path, bak)
            print("[i] backup : %s" % bak)
        patched = apply_patches(data)
        write(path, patched)
        print("[+] patched %s" % path)
        print("[i] sha256 : %s" % sha256(patched))
        return

    if args.out:
        patched = data if all(site_state(data, s) == "PATCHED" for s in SITES) \
            else apply_patches(data)
        write(args.out, patched)
        print("[+] wrote patched copy: %s" % args.out)
        print("[i] sha256 : %s" % sha256(patched))
        return

    # check only
    states = [site_state(data, s) for s in SITES]
    if all(s == "PATCHED" for s in states):
        print("[=] already patched")
    elif all(s == "ORIGINAL" for s in states):
        for s in SITES:
            print("[i] patchable: 0x%X %s -> %s"
                  % (s["off"], s["orig"].hex(), s["patch"].hex()))
    else:
        print("[!] unknown/mixed state, not patchable by this tool")


if __name__ == "__main__":
    main()
