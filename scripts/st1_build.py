#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""ST1 (notes/CS02-community-sweep.md, the stability pack): build stability-dn2 0.1 (song guard, the faster frame
send) and lfo-dejavu-dn2 0.3 (0.2 + the MIDI LFO freeze fix) into out/ST1/mods/, lint them with core, and link
core (base 0.3's, sha256-pinned through pack_build's pins) + both on stock 1.12 with --version ST1K into
out/ST1/build/ST1-main.syx, copied to out/ST1/ST1.syx for scripts/pack-emu.sh. The link has the stock DSP: it is
for the ColdFire emulator and the pins, never a firmware to flash.

    venv/bin/python scripts/st1_build.py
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

OUT = os.path.join(ROOT, 'out', 'ST1')
EX = os.path.join(T.EL, 'examples')
MODS = [('lfo-dejavu', '0.3', 'lfo-dejavu-dn2'), ('stability', '0.1', 'stability-dn2')]


def main():
    env = dict(os.environ, ELEKLOADER_CROSS='m68k-elf-')
    mods, build_dir = os.path.join(OUT, 'mods'), os.path.join(OUT, 'build')
    os.makedirs(mods, exist_ok=True)
    os.makedirs(build_dir, exist_ok=True)
    T.run([sys.executable, os.path.join(ROOT, 'scripts', 'ba02_make_dv.py')])
    files = []
    for mid, ver, d in MODS:
        F1.sdk_build(os.path.join(EX, d), mods, env)
        files.append(os.path.join(mods, '%s-%s.elemod' % (mid, ver)))
    core = PB.mod_files({})['core'][1]          # base 0.3's core, found by the sha256 its build pins
    T.run([T.ELPY, '-m', 'elekloader.lint', core] + files + ['--stock', T.STOCK], cwd=T.EL, env=env)
    out = os.path.join(build_dir, 'ST1-main.syx')
    cmd = [T.ELPY, '-m', 'elekloader.patch', '--stock', T.STOCK, '--mod', core]
    for f in files:
        cmd += ['--mod', f]
    T.run(cmd + ['--version', 'ST1K', '--out', out], cwd=T.EL, env=env)
    shutil.copyfile(out, os.path.join(OUT, 'ST1.syx'))
    man = json.load(open(out + '.json'))
    got = [(m['id'], m['version'], m['sha256']) for m in man['mods']]
    want = [('core',)] + [(mid, ver, hashlib.sha256(open(f, 'rb').read()).hexdigest())
                          for (mid, ver, _), f in zip(MODS, files)]
    ok = [g[0] for g in got] == ['core'] + [m[0] for m in MODS] and all(w in got for w in want[1:])
    print('%s  %s' % ('ok' if ok else 'FAIL', ', '.join('%s %s %s' % (i, v, s[:12]) for i, v, s in got)))
    print('\n'.join(T.log[-6:]))
    if not ok:
        raise SystemExit('ST1: the manifest does not list core, lfo-dejavu 0.3 and stability 0.1 with their sha256')


if __name__ == '__main__':
    main()
