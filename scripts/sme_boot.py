#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Cold boot of a build in digikit's emulator with a +Drive of the real size that already holds something (scripts/emu_card.py), to the warm
snapshot the walks start from:

    cd vendor/digikit && uv run python ../../scripts/sme_boot.py NAME CARD.pickle|-      -> out/NAME/emu/warm800M.snap and .card

NAME: out/NAME/NAME.syx. The loader's semaphores are kept from digikit's forced wakes (the build's map: ld_sem, dq_sem).
"""
import json
import os
import runpy
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
sys.path.insert(0, os.getcwd())
name, card = sys.argv[1], sys.argv[2]
out = os.path.join(ROOT, 'out', name, 'emu')
syx = os.path.join(out, 'base', name + '.syx')            # copies: a boot takes long, and the build may be made anew meanwhile
if len(sys.argv) == 3:                               # the two stages, each in a process of its own
    os.makedirs(os.path.join(out, 'snapshots'), exist_ok=True)
    os.makedirs(os.path.join(out, 'base'), exist_ok=True)
    for f in (name + '.syx', name + '.main.bin', 'build/' + name + '-main.syx.json', 'build/' + name + '-main.syx.map.json'):
        shutil.copyfile(os.path.join(ROOT, 'out', name, f), os.path.join(out, 'base', os.path.basename(f)))
    mp = json.load(open(os.path.join(out, 'base', name + '-main.syx.map.json')))
    env = dict(os.environ, DIGIKIT_UNBLOCK_EXCEPT=','.join(mp[k] for k in ('ld_sem', 'dq_sem') if k in mp),
               DT2_SECTIONS=os.path.join(out, 'sections'), DT2_SNAPSHOTS=os.path.join(out, 'snapshots'), DT2_SYX=syx)
    with open(os.path.join(out, 'extract.log'), 'w') as f:
        subprocess.run([sys.executable, '-m', 'emu.extract', syx, '-o', os.path.join(out, 'sections')], stdout=f, stderr=f, check=True)
    for stage in ('cold', 'warm'):
        with open(os.path.join(out, stage + '.log'), 'w') as f:
            subprocess.run([sys.executable, os.path.abspath(__file__), name, card, stage], stdout=f, stderr=f, check=True, env=env)
    print(os.path.join(out, 'warm800M.snap'), len(open(os.path.join(out, 'warm800M.snap.card'), 'rb').read()), 'bytes of card')
    sys.exit(0)
import emu_card  # noqa: E402

emu_card.patch()
cold, warm = os.path.join(out, 'snapshots', 'boot400M.snap'), os.path.join(out, 'warm800M.snap')
if sys.argv[3] == 'cold':
    if card != '-':
        emu_card.load(card)
    sys.argv = ['emu.checkpoint', 'make', '400000000', os.path.join(out, 'snapshots', 'boot'), syx]
    try:
        runpy.run_module('emu.checkpoint', run_name='__main__')
    finally:
        emu_card.save(cold + '.card')
else:
    emu_card.load(cold + '.card')
    sys.argv = ['guirun.py', cold, '--syx', syx, '--limit', '800000000', '--save-at', '800M:' + warm]
    try:
        runpy.run_path('tools/guirun.py', run_name='__main__')
    finally:
        emu_card.save(warm + '.card')
        w = [x for x in emu_card.log if x[0] != 'read']
        print('card: %d reads, writes %s' % (len(emu_card.log) - len(w), w[:12]))
