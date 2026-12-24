#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""SM1 (notes/SMP1-sample-machine-plan.md, step 3): sample-machine 0.1, SAMPLE (machine type 5) in MACHINE SEL, built
from vendor/elekloader/examples/sample-machine-dn2 into out/SM1/mods/, linted and linked with core and vitel2's POOL
(lfo-preset-shuffle, which hooks the same parameter-slot routine) on stock 1.12 (--version SM1K) into
out/SM1/build/SM1-main.syx, copied to out/SM1/SM1.syx for scripts/pack-emu.sh. Stock DSP: for the ColdFire
emulator, never a firmware to flash.

    venv/bin/python scripts/sm1_build.py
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

OUT = os.path.join(ROOT, 'out', 'SM1')
EX = os.path.join(T.EL, 'examples')
MODS = [('lfo-preset-shuffle', '1.0', 'lfo-preset-shuffle-dn2'), ('sample-machine', '0.1', 'sample-machine-dn2')]


def main():
    env = dict(os.environ, ELEKLOADER_CROSS='m68k-elf-')
    mods, build_dir = os.path.join(OUT, 'mods'), os.path.join(OUT, 'build')
    os.makedirs(mods, exist_ok=True)
    os.makedirs(build_dir, exist_ok=True)
    files = []
    for mid, ver, d in MODS:
        F1.sdk_build(os.path.join(EX, d), mods, env)
        files.append(os.path.join(mods, '%s-%s.elemod' % (mid, ver)))
    core = PB.mod_files({}, True)['core'][1]
    T.run([T.ELPY, '-m', 'elekloader.lint', core] + files + ['--stock', T.STOCK], cwd=T.EL, env=env)
    out = os.path.join(build_dir, 'SM1-main.syx')
    cmd = [T.ELPY, '-m', 'elekloader.patch', '--stock', T.STOCK, '--mod', core]
    for f in files:
        cmd += ['--mod', f]
    T.run(cmd + ['--version', 'SM1K', '--out', out], cwd=T.EL, env=env)
    shutil.copyfile(out, os.path.join(OUT, 'SM1.syx'))
    man = json.load(open(out + '.json'))
    got = [(m['id'], m['version'], m['sha256']) for m in man['mods']]
    want = [(mid, ver, hashlib.sha256(open(f, 'rb').read()).hexdigest()) for (mid, ver, _), f in zip(MODS, files)]
    ok = all(w in got for w in want) and len(got) == 1 + len(MODS)
    print('%s  %s' % ('ok' if ok else 'FAIL', ', '.join('%s %s %s' % (i, v, s[:12]) for i, v, s in got)))
    if not ok:
        raise SystemExit('SM1: the manifest does not list core and the mods with their sha256')


if __name__ == '__main__':
    main()
