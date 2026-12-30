#!/usr/bin/env python3
# ---------------------------------------------------------------------------
# Config patch for Bluetooth A2DP codecs (/svp/etc/bluetooth/bin/audioconfig)
#
# The Marvell/ANW Bluetooth stack already contains A2DP negotiation for AAC
# and LDAC and the decoders libaac.so and libanwldac.so. The codecs are only
# disabled by configuration: GetExtraSettingConfig reads integer keys from
# audioconfig and defaults missing keys to 0.
#
# This tool appends the two enabling keys while preserving the original file
# content and line endings (the firmware file uses CRLF):
#   SupportMpeg24AAC=1   (AAC-LC)
#   SupportLDAC=1        (LDAC)
#
# Usage:
#   patch_bt_codecs.py <file>              # check only
#   patch_bt_codecs.py <file> --apply      # in-place, <file>.orig backup
#   patch_bt_codecs.py <file> --revert     # restore from <file>.orig
#   patch_bt_codecs.py <file> --out X      # write patched copy to X
# ---------------------------------------------------------------------------
import argparse
import hashlib
import os
import shutil
import sys

KEYS = (
    ("SupportMpeg24AAC", "1"),
    ("SupportLDAC", "1"),
)

KNOWN_SHA256 = "74f807ef5f8aa97d3408b33663060664ad5dbe8dd201e010bc7ef7482d88ed0b"


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    with open(path, "rb") as f:
        return f.read()


def write(path, data):
    with open(path, "wb") as f:
        f.write(data)


def parse_values(text):
    values = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip()
    return values


def decode(data):
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("latin-1")


def status(data):
    text = decode(data)
    values = parse_values(text)
    if all(values.get(key) == value for key, value in KEYS):
        return "PATCHED (AAC and LDAC enabled)"
    if not any(key in values for key, _value in KEYS):
        if sha256(data) == KNOWN_SHA256:
            return "ORIGINAL (only SBC enabled)"
        return "UNKNOWN (no codec keys; sha256 differs from known build)"
    return "UNKNOWN/MIXED (partial codec configuration)"


def apply_keys(data):
    text = decode(data)
    newline = "\r\n" if "\r\n" in text else "\n"
    values = parse_values(text)
    out = text.splitlines(keepends=True)

    for key, value in KEYS:
        if key in values:
            if values[key] == value:
                continue
            for index, line in enumerate(out):
                stripped = line.strip()
                if (stripped and "=" in stripped
                        and stripped.split("=", 1)[0].strip() == key):
                    if line.endswith("\r\n"):
                        ending = "\r\n"
                    elif line.endswith("\n"):
                        ending = "\n"
                    elif line.endswith("\r"):
                        ending = "\r"
                    else:
                        ending = ""
                    out[index] = "%s=%s%s" % (key, value, ending)
                    break
            continue
        if out and not out[-1].endswith(("\n", "\r")):
            out[-1] += newline
        out.append("%s=%s%s" % (key, value, newline))

    return "".join(out).encode("utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--revert", action="store_true")
    ap.add_argument("--out")
    ap.add_argument("--force", action="store_true",
                    help="skip known-sha256 check")
    args = ap.parse_args()

    path = args.file
    if not os.path.isfile(path):
        sys.exit("[-] not found: %s" % path)

    data = read(path)
    print("[i] file   : %s" % path)
    print("[i] size   : %d" % len(data))
    print("[i] sha256 : %s" % sha256(data))
    print("[i] state  : %s" % status(data))

    if args.revert:
        bak = path + ".orig"
        if not os.path.isfile(bak):
            sys.exit("[-] no backup: %s" % bak)
        shutil.copy2(bak, path)
        print("[+] reverted from %s" % bak)
        return

    if args.apply:
        if all(parse_values(decode(data)).get(k) == v for k, v in KEYS):
            print("[=] already patched, nothing to do")
            return
        if not args.force and sha256(data) != KNOWN_SHA256:
            print("[!] sha256 differs from known-good build; use --force to override")
            sys.exit(1)
        bak = path + ".orig"
        if not os.path.isfile(bak):
            shutil.copy2(path, bak)
            print("[i] backup : %s" % bak)
        patched = apply_keys(data)
        write(path, patched)
        print("[+] patched %s" % path)
        print("[i] sha256 : %s" % sha256(patched))
        return

    if args.out:
        if all(parse_values(decode(data)).get(k) == v for k, v in KEYS):
            patched = data
        else:
            patched = apply_keys(data)
        write(args.out, patched)
        print("[+] wrote patched copy: %s" % args.out)
        print("[i] sha256 : %s" % sha256(patched))
        return

    # check only
    text = decode(data)
    values = parse_values(text)
    if all(values.get(k) == v for k, v in KEYS):
        print("[=] already patched")
    elif not any(k in values for k, _v in KEYS):
        for key, value in KEYS:
            print("[i] patchable: append %s=%s" % (key, value))
    else:
        print("[!] unknown/mixed state, not patchable by this tool")


if __name__ == "__main__":
    main()
