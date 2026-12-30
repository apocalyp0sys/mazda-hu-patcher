#!/bin/sh
# ---------------------------------------------------------------------------
# verify.sh -- Bluetooth A2DP codec manifest and payload sanity check (no HU).
# ---------------------------------------------------------------------------
set -eu

HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd) || exit 1

python3 - "$HERE" <<'PY'
import hashlib
import json
import sys
from pathlib import Path

here = Path(sys.argv[1])
with open(here / "patch.json", encoding="utf-8") as f:
    data = json.load(f)

assert data["schema"] == 1, data
assert data["id"] == "F" and data["key"] == "bt_codecs", data
assert data["target"] == "/svp/etc/bluetooth/bin/audioconfig", data
assert data["build"]["fs"] == "fs4", data
assert data["build"]["source"] == "/etc/bluetooth/bin/audioconfig", data

orig = (here / data["original"]).read_bytes()
patched = (here / data["patched"]).read_bytes()
assert hashlib.sha256(orig).hexdigest() == data["sha256"]["original"]
assert hashlib.sha256(patched).hexdigest() == data["sha256"]["patched"]

expected = (b"SupportMpeg24AAC=1\r\n"
            b"SupportLDAC=1\r\n")
assert patched == orig + expected, "unexpected audioconfig content"
assert b"MaxBitpool=64\r\nMinBitpool=2\r\n" in orig
print("[OK] audioconfig: AAC and LDAC flags appended with CRLF preserved")
PY
