#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""VT1 (notes/CS02-community-sweep.md, item 2): vitel2's BLOCKS 1.0, LFO preset shuffle (POOL) 1.0 and MIDI LFO3
(1.0-dc1, ported to core-dn2 0.2's page table) built from vendor/elekloader/examples/*-dn2 into out/VT1/mods/, linted
with core, and linked with core + ST1's lfo-dejavu 0.3 and stability 0.1 on stock 1.12 (--version VT1K) into
out/VT1/build/VT1-main.syx, copied to out/VT1/VT1.syx for scripts/pack-emu.sh. Stock DSP: for the ColdFire emulator
and the pins, never a firmware to flash.

    venv/bin/python scripts/vt1_build.py
"""
import hashlib
import json
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
sys.dont_write_bytecode = True
import t65_build as T  # noqa: E402
import fl01_build as F1  # noqa: E402
import pack_build as PB  # noqa: E402

OUT = os.path.join(ROOT, 'out', 'VT1')
EX = os.path.join(T.EL, 'examples')
MODS = [('blocks', '1.0', 'blocks-dn2'), ('lfo-preset-shuffle', '1.0', 'lfo-preset-shuffle-dn2'),
        ('midi-lfo3', '1.0-dc1', 'midi-lfo3-dn2')]


def main():
    env = dict(os.environ, ELEKLOADER_CROSS='m68k-elf-')
    mods, build_dir = os.path.join(OUT, 'mods'), os.path.join(OUT, 'build')
    os.makedirs(mods, exist_ok=True)
    os.makedirs(build_dir, exist_ok=True)
    files = []
    for mid, ver, d in MODS:
        F1.sdk_build(os.path.join(EX, d), mods, env)
        files.append(os.path.join(mods, '%s-%s.elemod' % (mid, ver)))
    have = PB.mod_files({}, True)
    base = [have[i][1] for i in ('core', 'lfo-dejavu', 'stability')]
    T.run([T.ELPY, '-m', 'elekloader.lint'] + base + files + ['--stock', T.STOCK], cwd=T.EL, env=env)
    out = os.path.join(build_dir, 'VT1-main.syx')
    cmd = [T.ELPY, '-m', 'elekloader.patch', '--stock', T.STOCK]
    for f in base + files:
        cmd += ['--mod', f]
    T.run(cmd + ['--version', 'VT1K', '--out', out], cwd=T.EL, env=env)
    shutil.copyfile(out, os.path.join(OUT, 'VT1.syx'))
    man = json.load(open(out + '.json'))
    got = [(m['id'], m['version'], m['sha256']) for m in man['mods']]
    want = [(mid, ver, hashlib.sha256(open(f, 'rb').read()).hexdigest()) for (mid, ver, _), f in zip(MODS, files)]
    ok = all(w in got for w in want) and len(got) == 6
    print('%s  %s' % ('ok' if ok else 'FAIL', ', '.join('%s %s %s' % (i, v, s[:12]) for i, v, s in got)))
    print('\n'.join(T.log[-4:]))
    if not ok:
        raise SystemExit('VT1: the manifest does not list the six mods with their sha256')


if __name__ == '__main__':
    main()
