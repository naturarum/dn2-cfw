#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""WT1: 0.7.2's mods (scripts/fb_build.py, FB1) and wide-types 0.1, the machine numbers firmwares agreed on (vendor/elekloader/examples/wide-types-dn2).
Built, linted and linked by fb_build.py's own code, in the low window:

  out/WT1   the public set: no message reads the unit's memory
  out/WT1T  sample-store compiled with SMP_TEST: for scripts/wide_unit.py, scripts/sme_unit.py and scripts/mu_unit.py. Never to be published

The link records pin the mods for scripts/pack_build.py (WT01). Stock DSP: for the ColdFire emulator, never a firmware to flash.

    venv/bin/python scripts/wt_build.py
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import fb_build as FB  # noqa: E402

WIDE = [('wide-types', '0.1', 'wide-types-dn2')]
ALL = {'WT1': (False,), 'WT1T': (True,)}


def main():
    if len(sys.argv) > 1:
        FB.MODS = FB.MODS + WIDE
        return FB.build(sys.argv[1], *ALL[sys.argv[1]])
    p = [subprocess.Popen([sys.executable, os.path.abspath(__file__), n]) for n in ALL]
    if any([q.wait() for q in p]):
        raise SystemExit('FAIL')


if __name__ == '__main__':
    main()
