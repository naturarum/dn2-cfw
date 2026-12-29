#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# A walk (scripts/*.script) on a machine that was booted once, with the build as it is now: scripts/sme_boot.py NAME CARD boots NAME and keeps the files it booted in
# out/NAME/emu/base; the emulator takes its snapshot only with exactly that .syx, so that one identifies it, and scripts/sme_hot.py (HOT) puts the present out/NAME on it.
# So a repack needs no new cold start. Pictures and run.log in out/NAME/emu/SCRIPT/.
#
#   scripts/hot_walk.sh NAME SCRIPT [LINES]        SCRIPT without its folder and .script; WATCH, WATCHW: scripts/sm61_watch.py
#   CLOCK= scripts/hot_walk.sh ...                without the audio clock: a project cannot be loaded then, but no key press and no knob turn is lost
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
out=$root/out/$1/emu; sub=$out/$2; mkdir -p "$sub"
sems=$(python3 -c "import json, sys; m = json.load(open(sys.argv[1])); print(\",\".join(m[k] for k in (\"ld_sem\", \"dq_sem\") if k in m))" "$out/base/$1-main.syx.map.json")
cd "$root/vendor/digikit"
DIGIKIT_UNBLOCK_EXCEPT=$sems HOT=$1 DT2_SECTIONS=$out/sections timeout 580 uv run python "$root/scripts/${WALKER:-sm61_watch}.py" "$out/warm800M.snap" --syx "$out/base/$1.syx" \
  --identify-as "$root/elektron-firmware/Digitone_II_OS1_12.syx" --speed 1 --script "$root/scripts/$2.script" --out "$sub" --report "$sub/report.json" --save "$sub/end.snap" \
  --map "$root/out/$1/build/$1-main.syx.map.json" ${CLOCK---ssi0-hz --ips 150e6} > "$sub/run.log" 2>&1 || true
grep -v "^\[w\] ----\|^\[script\]" "$sub/run.log" | tail -"${3:-3}" | cut -c1-200
