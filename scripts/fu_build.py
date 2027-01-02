#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""FU1: 0.7.2's mods (scripts/fb_build.py, FB1) and fast-usb 0.1, samples as raw USB blocks (vendor/elekloader/examples/fast-usb-dn2/README.md).
Built, linted and linked by fb_build.py's own code, in the low window:

  out/FU1   the public set: no message reads the unit's memory
  out/FU1T  sample-store compiled with SMP_TEST, for measurements on the owner's unit. Never to be published
  out/FU1U  FU1T with 1 MB of sample memory: for scripts/sme_unit.py and scripts/mu_unit.py only
  out/FU1N  FU1T without fast-usb: that one mod left out, nothing else changed. For the tests: the store has to do what it did before

The link records pin the mods for scripts/pack_build.py (FU01). Stock DSP: for the ColdFire emulator, never a firmware to flash.

    venv/bin/python scripts/fu_build.py
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import fb_build as FB  # noqa: E402

FAST = [('fast-usb', '0.1', 'fast-usb-dn2')]
ALL = {'FU1': (False, (), FAST), 'FU1T': (True, (), FAST), 'FU1U': (True, ['-DPOOL_BYTES=0x110000u'], FAST), 'FU1N': (True, (), [])}


def main():
    if len(sys.argv) > 1:
        test, flags, more = ALL[sys.argv[1]]
        FB.MODS = FB.MODS + more
        return FB.build(sys.argv[1], test, flags)
    p = [subprocess.Popen([sys.executable, os.path.abspath(__file__), n]) for n in ALL]
    if any([q.wait() for q in p]):
        raise SystemExit('FAIL')


if __name__ == '__main__':
    main()
