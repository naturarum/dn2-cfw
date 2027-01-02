#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""MT1: 0.7.2's mods (scripts/fb_build.py, FB1) and multitone 0.2, Digiwerk in a Multitone slot (vendor/elekloader/examples/multitone-dn2/README.md).
Built, linted and linked by fb_build.py's own code, in the low window:

  out/MT1   the public set: no message reads the unit's memory
  out/MT1T  sample-store compiled with SMP_TEST, for scripts/multitone_unit.py and scripts/foreign_project_unit.py. Never to be published

The link records pin the mods for scripts/pack_build.py (MT01). Stock DSP: for the ColdFire emulator, never a firmware to flash.
Needs the submodule: git -C vendor/elekloader submodule update --init examples/multitone-dn2/multitone

    venv/bin/python scripts/mt_build.py
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import fb_build as FB  # noqa: E402

SLOT = [('multitone', '0.2', 'multitone-dn2')]
ALL = {'MT1': (False,), 'MT1T': (True,)}


def main():
    if len(sys.argv) > 1:
        FB.MODS = FB.MODS + SLOT
        return FB.build(sys.argv[1], *ALL[sys.argv[1]])
    p = [subprocess.Popen([sys.executable, os.path.abspath(__file__), n]) for n in ALL]
    if any([q.wait() for q in p]):
        raise SystemExit('FAIL')


if __name__ == '__main__':
    main()
