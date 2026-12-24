#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""SMC (notes/SMP12-digitakt-parity.md): sample-machine 0.5 (SAMPLE's page with fine steps, playheads and the sample list) and
sample-store 0.9 (the voices' positions for the page; the sample library: the 'DWS4' catalog, one sample at a time, version 8),
built from vendor/elekloader/examples/ into out/SMC/mods/, linted and linked with core, param-grow and vitel2's POOL
on stock 1.12 into out/SMC/build/SMC-main.syx, copied to out/SMC/SMC.syx for scripts/sma_unit.py, and as the link
record that pins the two mods for the unit build SM10 (scripts/pack_build.py). Stock DSP: for the ColdFire
emulator, never a firmware to flash.

    venv/bin/python scripts/smc_build.py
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

EX = os.path.join(T.EL, 'examples')
NAME = 'SMC'
MODS = [('lfo-preset-shuffle', '1.0', 'lfo-preset-shuffle-dn2'), ('param-grow', '0.1', 'param-grow-dn2'),
        ('sample-machine', '0.5', 'sample-machine-dn2'), ('sample-store', '0.9', 'sample-store-dn2')]


def main():
    out_dir = os.path.join(ROOT, 'out', NAME)
    env = dict(os.environ, ELEKLOADER_CROSS='m68k-elf-')
    mods, build_dir = os.path.join(out_dir, 'mods'), os.path.join(out_dir, 'build')
    os.makedirs(mods, exist_ok=True)
    os.makedirs(build_dir, exist_ok=True)
    files = []
    for mid, ver, d in MODS:
        F1.sdk_build(os.path.join(EX, d), mods, env)
        files.append(os.path.join(mods, '%s-%s.elemod' % (mid, ver)))
    core = PB.mod_files({}, True)['core'][1]
    T.run([T.ELPY, '-m', 'elekloader.lint', core] + files + ['--stock', T.STOCK], cwd=T.EL, env=env)
    out = os.path.join(build_dir, NAME + '-main.syx')
    cmd = [T.ELPY, '-m', 'elekloader.patch', '--stock', T.STOCK, '--mod', core]
    for f in files:
        cmd += ['--mod', f]
    T.run(cmd + ['--version', NAME + 'K', '--out', out], cwd=T.EL, env=env)
    shutil.copyfile(out, os.path.join(out_dir, NAME + '.syx'))
    open(os.path.join(out_dir, NAME + '.main.bin'), 'wb').write(T.main_image(out))
    man = json.load(open(out + '.json'))
    got = [(m['id'], m['version'], m['sha256']) for m in man['mods']]
    want = [(mid, ver, hashlib.sha256(open(f, 'rb').read()).hexdigest()) for (mid, ver, _), f in zip(MODS, files)]
    ok = all(w in got for w in want) and len(got) == 1 + len(MODS)
    print('%s  %s' % ('ok' if ok else 'FAIL', ', '.join('%s %s %s' % (i, v, s[:12]) for i, v, s in got)))
    if not ok:
        raise SystemExit(NAME + ': the manifest does not list core and the mods with their sha256')


if __name__ == '__main__':
    main()
