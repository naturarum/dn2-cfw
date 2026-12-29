#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""HF1, the two small mods of 0.7.1 (notes/SMP17-the-shared-part-of-the-drive.md): lfo-dejavu 0.4 (KEY takes the root by its own per-track switch) and
boot-mark 0.7 ("0.7.1" in the start-up animation's version line), built from vendor/elekloader/examples into out/HF1/mods/ (their mod.json written by
scripts/ba02_make_dv.py and scripts/bm1_make_boot.py), linted and linked with core on stock 1.12 (--version HF1K) into out/HF1/build/HF1-main.syx. Stock DSP: for the ColdFire emulator and the pins, never a firmware to flash.

    venv/bin/python scripts/hf1_build.py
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

OUT = os.path.join(ROOT, 'out', 'HF1')
EX = os.path.join(T.EL, 'examples')
MODS = [('lfo-dejavu', '0.4', 'lfo-dejavu-dn2'), ('boot-mark', '0.7', 'boot-mark-dn2')]


def main():
    env = dict(os.environ, ELEKLOADER_CROSS='m68k-elf-')
    mods, build_dir = os.path.join(OUT, 'mods'), os.path.join(OUT, 'build')
    os.makedirs(mods, exist_ok=True)
    os.makedirs(build_dir, exist_ok=True)
    for s in ('ba02_make_dv.py', 'bm1_make_boot.py'):
        T.run([sys.executable, os.path.join(ROOT, 'scripts', s)])
    files = []
    for mid, ver, d in MODS:
        F1.sdk_build(os.path.join(EX, d), mods, env)
        files.append(os.path.join(mods, '%s-%s.elemod' % (mid, ver)))
    core = PB.mod_files({}, True)['core'][1]
    T.run([T.ELPY, '-m', 'elekloader.lint', core] + files + ['--stock', T.STOCK], cwd=T.EL, env=env)
    out = os.path.join(build_dir, 'HF1-main.syx')
    cmd = [T.ELPY, '-m', 'elekloader.patch', '--stock', T.STOCK, '--mod', core]
    for f in files:
        cmd += ['--mod', f]
    T.run(cmd + ['--version', 'HF1K', '--out', out], cwd=T.EL, env=env)
    shutil.copyfile(out, os.path.join(OUT, 'HF1.syx'))
    man = json.load(open(out + '.json'))
    got = [(m['id'], m['version'], m['sha256']) for m in man['mods']]
    want = [(mid, ver, hashlib.sha256(open(f, 'rb').read()).hexdigest()) for (mid, ver, _), f in zip(MODS, files)]
    ok = all(w in got for w in want) and len(got) == 1 + len(MODS)
    print('%s  %s' % ('ok' if ok else 'FAIL', ', '.join('%s %s %s' % (i, v, s[:12]) for i, v, s in got)))
    if not ok:
        raise SystemExit('HF1: the manifest does not list core and the mods with their sha256')


if __name__ == '__main__':
    main()
