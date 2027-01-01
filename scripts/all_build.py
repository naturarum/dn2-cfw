#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""AL1: 0.7.2's mods (scripts/fb_build.py, FB1) and all that came after it in this line: fast-usb, multitone, remote and wide-types, with the versions their
mod.json has. Built, linted and linked by fb_build.py's own code, in the low window:

  out/AL1   the public set: no message reads the unit's memory
  out/AL1T  sample-store compiled with SMP_TEST: for the tests of each of these mods, in the build with the others. Never to be published
  out/AL1U  AL1T with 1 MB of sample memory: for scripts/sme_unit.py and scripts/mu_unit.py only
  out/AL1N  AL1T without fast-usb: for scripts/fast_unit.py

The link records pin the mods for scripts/pack_build.py. Stock DSP: for the ColdFire emulator, never a firmware to flash.
Needs the submodule: git -C vendor/elekloader submodule update --init examples/multitone-dn2/multitone

    venv/bin/python scripts/all_build.py
"""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import fb_build as FB  # noqa: E402


def mod(mid):
    d = mid + '-dn2'
    with open(os.path.join(FB.EX, d, 'mod.json'), encoding='utf-8') as f:
        return mid, json.load(f)['version'], d


FAST, MORE = [mod('fast-usb')], [mod('multitone'), mod('remote'), mod('wide-types')]
ALL = {'AL1': (False, (), FAST), 'AL1T': (True, (), FAST), 'AL1U': (True, ['-DPOOL_BYTES=0x110000u'], FAST), 'AL1N': (True, (), [])}


def main():
    if len(sys.argv) > 1:
        test, flags, fast = ALL[sys.argv[1]]
        FB.MODS = FB.MODS + fast + MORE
        return FB.build(sys.argv[1], test, flags)
    p = [subprocess.Popen([sys.executable, os.path.abspath(__file__), n]) for n in ALL]
    if any([q.wait() for q in p]):
        raise SystemExit('FAIL')


if __name__ == '__main__':
    main()
