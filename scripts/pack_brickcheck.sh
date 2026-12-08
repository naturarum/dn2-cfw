#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# The packs of Digiwerk 0.3.0 (scripts/pack_build.py; since 0.3.0 CFES has its own DSP section): the brick checker on
# each, with its intended main OS and DSP section (EEEE: Elektron's DSP, no --intended-dsp), J at a time (default 2),
# out/brickcheck/NAME-DATE/ and out/NAME/brickcheck.log. Never talks to hardware.
#
#   scripts/pack_brickcheck.sh [-q] [-j J] NAME [NAME ...]
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
j=2
quick=""
# -q (2026-12-08, the owner: the full run takes about 30 minutes and catches none of the problems seen on the unit):
# the static checks only, about 30 s: sections 2, 4, 5, 8 stock (Elektron's bootloader, so the STARTUP menu's recovery),
# the checksum and HMAC seal (independent code), the depack, the protected ranges and the flash tripwire, the DSP image.
# It skips running the unit's own code (checks 4, 5 and 9 as the unit) and the emulated boot and upgrade watch (8, 12):
# the verdict reads INCOMPLETE with 0 FAIL. Test builds (T...) get -q; a public release gets the full run.
while [ "${1:-}" = -j ] || [ "${1:-}" = -q ]; do
  if [ "$1" = -q ]; then quick="--no-device --no-emu-boot"; shift; else j=$2; shift 2; fi
done
day=$(date +%Y-%m-%d)
one() {
  n=$1
  case $n in
    EEEE) dsp=() ;;
    CFEE) dsp=(--intended-dsp "$root/out/DC02/DC02-dsp/section7.bin") ;;
    CFTE) dsp=(--intended-dsp "$root/out/TE01/TE01-dsp/section7.bin") ;;
    *) dsp=(--intended-dsp "$root/out/$n/$n-dsp/section7.bin") ;;
  esac
  # a stability build (STEM ... DW.., T...): its DSP section is its pack's, named in its build record
  if [ ! -e "$root/out/$n/$n-dsp/section7.bin" ] && [ -e "$root/out/$n/build-$n.json" ]; then
    s7=$(python3 -c "import json,sys; d=json.load(open(sys.argv[1])); print((d.get('section7') or {}).get('path') or '')" "$root/out/$n/build-$n.json")
    if [ -n "$s7" ]; then dsp=(--intended-dsp "$root/$s7"); else dsp=(); fi
  fi
  cd "$root"
  tools/brickcheck/brickcheck "out/$n/$n.syx" --intended-main "out/$n/$n.main.bin" ${dsp[@]+"${dsp[@]}"} $quick \
    --out "out/brickcheck/$n-$day${quick:+-quick}" > "out/$n/brickcheck.log" 2>&1 || true
  echo "$n: $(grep -E 'ACCEPT|REJECT|INCOMPLETE' "out/$n/brickcheck.log" | tail -1)"
}
export -f one
export root day quick
printf '%s\n' "$@" | xargs -P "$j" -I{} bash -c 'one {}'
