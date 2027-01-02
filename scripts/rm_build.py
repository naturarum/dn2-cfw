#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""0.7.2's mods (scripts/fb_build.py, FB1) and remote 0.1, the screen and the keys over USB (vendor/elekloader/examples/remote-dn2/README.md).
Built, linted and linked by fb_build.py's own code, in the low window:

  out/RM1    these. The link record pins the mods for scripts/pack_build.py (RM01)
  out/RMMT   with multitone 0.2 too: for remote_unit.py's cases about a restart. Only with the argument multitone; needs its submodule:
             git -C vendor/elekloader submodule update --init examples/multitone-dn2/multitone

The core mod is the one pack_build.py pins. Without the older builds that hold it, it is built from vendor/elekloader/mods/core-dn2, and that is said.
Stock DSP: for the ColdFire emulator, never a firmware to flash.

    venv/bin/python scripts/rm_build.py [multitone]
"""
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import fb_build as FB  # noqa: E402

pinned = FB.PB.mod_files

REMOTE = [('remote', '0.1', 'remote-dn2')]
ALL = {'': ('RM1', REMOTE), 'multitone': ('RMMT', [('multitone', '0.2', 'multitone-dn2')] + REMOTE)}



def mod_files(checks, stab):
    try:
        return pinned(checks, stab)
    except FileNotFoundError as e:
        mods = os.path.join(FB.ROOT, 'out', 'RM-core')
        os.makedirs(mods, exist_ok=True)
        FB.F1.sdk_build(os.path.join(FB.T.EL, 'mods', 'core-dn2'), mods, dict(os.environ, ELEKLOADER_CROSS='m68k-elf-', ELEKLOADER_DN2_WINDOW='low'))
        f = os.path.join(mods, 'core.elemod')
        f = f if os.path.exists(f) else os.path.join(mods, 'core-%s.elemod' % json.load(open(os.path.join(FB.T.EL, 'mods', 'core-dn2', 'mod.json')))['version'])
        sha = hashlib.sha256(open(f, 'rb').read()).hexdigest()
        print('core: not the pinned file (%s is not here), built from its source: %s' % (os.path.relpath(e.filename, FB.ROOT), sha))
        return {'core': (None, f, sha)}


if __name__ == '__main__':
    what = ' '.join(sys.argv[1:])
    if what not in ALL:
        raise SystemExit(__doc__)
    build, mods = ALL[what]
    FB.MODS = FB.MODS + mods
    FB.PB.mod_files = mod_files
    FB.build(build, False)
