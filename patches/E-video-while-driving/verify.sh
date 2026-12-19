#!/bin/sh
# ---------------------------------------------------------------------------
# verify.sh -- video-while-driving manifest and payload sanity check (no HU).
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
assert data["id"] == "E" and data["key"] == "video", data
assert data["target"] == "/storage/app/sv.video/bin/video", data
assert data["build"]["fs"] == "fs3", data
assert data["build"]["source"] == "/app/sv.video/bin/video", data

orig = (here / data["original"]).read_bytes()
patched = (here / data["patched"]).read_bytes()
assert len(orig) == len(patched), "size differs"
assert hashlib.sha256(orig).hexdigest() == data["sha256"]["original"]
assert hashlib.sha256(patched).hexdigest() == data["sha256"]["patched"]

# only the two expected windows differ
sites = {
    0x81580: (bytes.fromhex("fd7bbca9a20000b0"), bytes.fromhex("00008052c0035fd6")),
    0x658C0: (bytes.fromhex("fd7bb8a9"), bytes.fromhex("c0035fd6")),
}
allowed = set()
for off, (before, after) in sites.items():
    assert orig[off:off + len(before)] == before, hex(off)
    assert patched[off:off + len(after)] == after, hex(off)
    allowed.update(range(off, off + len(after)))
diffs = {i for i, (a, b) in enumerate(zip(orig, patched)) if a != b}
assert diffs == allowed, "unexpected diffs: %s" % sorted(diffs - allowed)[:16]

print("[OK] sv.video: speed-limit query/bypass sites verified")
PY

if command -v aarch64-linux-gnu-objdump >/dev/null 2>&1; then
    DIS=$(mktemp) || exit 1
    trap 'rm -f "$DIS"' EXIT INT TERM HUP
    aarch64-linux-gnu-objdump -d --start-address=0x81580 --stop-address=0x81588 \
        "$HERE/video.patched" >"$DIS" || exit 1
    grep -q 'mov[[:space:]]*w0, #0x0' "$DIS" || {
        echo "ERROR: GetSpeedLimitedStatus does not return false"
        exit 1
    }
    grep -q 'ret' "$DIS" || {
        echo "ERROR: GetSpeedLimitedStatus does not return"
        exit 1
    }
    aarch64-linux-gnu-objdump -d --start-address=0x658C0 --stop-address=0x658C4 \
        "$HERE/video.patched" >"$DIS" || exit 1
    grep -q 'ret' "$DIS" || {
        echo "ERROR: SetSpeedLimitedStatus is not a no-op ret"
        exit 1
    }
    echo "[OK] sv.video: mov w0,#0; ret / ret disassembly verified"
fi
