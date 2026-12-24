#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""SMD and SMDT (notes/SMP13-sampler-release.md): sample-machine 1.0 (the machine's name SAMPLER, and the page says it when
nothing can play) and sample-store 1.0 (answers that never land in a SysEx dump; no test commands), built from
vendor/elekloader/examples/, linted and linked with core, param-grow and vitel2's POOL on stock 1.12:

  out/SMD   the public pair: no message reads the unit's memory
  out/SMDT  the same sources compiled with SMP_TEST (CFPEEK, CARD, PROF, X's peek), for measurements on the owner's
            unit. Never to be published

The link records that pin the mods for a unit build (scripts/pack_build.py: ('SMD', SM_MODS), ('SMDT', SM_MODS)). Stock
DSP: for the ColdFire emulator, never a firmware to flash.

    venv/bin/python scripts/smd_build.py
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
MODS = [('lfo-preset-shuffle', '1.0', 'lfo-preset-shuffle-dn2'), ('param-grow', '0.1', 'param-grow-dn2'),
        ('sample-machine', '1.0', 'sample-machine-dn2'), ('sample-store', '1.0', 'sample-store-dn2')]


def build(NAME, test):
    out_dir = os.path.join(ROOT, 'out', NAME)
    env = dict(os.environ, ELEKLOADER_CROSS='m68k-elf-')
    mods, build_dir = os.path.join(out_dir, 'mods'), os.path.join(out_dir, 'build')
    os.makedirs(mods, exist_ok=True)
    os.makedirs(build_dir, exist_ok=True)
    files = []
    for mid, ver, d in MODS:
        src = os.path.join(EX, d)
        if test and mid == 'sample-store':
            src = os.path.join(out_dir, 'src', d)       # the same files, with SMP_TEST on the compiler's command line
            shutil.rmtree(src, ignore_errors=True)
            shutil.copytree(os.path.join(EX, d), src)
            m = json.load(open(os.path.join(src, 'mod.json')))
            m['cflags'] = m.get('cflags', []) + ['-DSMP_TEST']
            m['title'] += ' (TEST BUILD: answers memory reads)'
            json.dump(m, open(os.path.join(src, 'mod.json'), 'w'), indent=1)
        F1.sdk_build(src, mods, env)
        files.append(os.path.join(mods, '%s-%s.elemod' % (mid, ver)))
    core = PB.mod_files({}, True)['core'][1]
    T.run([T.ELPY, '-m', 'elekloader.lint', core] + files + ['--stock', T.STOCK], cwd=T.EL, env=env)
    out = os.path.join(build_dir, NAME + '-main.syx')
    cmd = [T.ELPY, '-m', 'elekloader.patch', '--stock', T.STOCK, '--mod', core]
    for f in files:
        cmd += ['--mod', f]
    T.run(cmd + ['--version', (NAME + 'K')[:4], '--out', out], cwd=T.EL, env=env)
    shutil.copyfile(out, os.path.join(out_dir, NAME + '.syx'))
    open(os.path.join(out_dir, NAME + '.main.bin'), 'wb').write(T.main_image(out))
    man = json.load(open(out + '.json'))
    got = [(m['id'], m['version'], m['sha256']) for m in man['mods']]
    want = [(mid, ver, hashlib.sha256(open(f, 'rb').read()).hexdigest()) for (mid, ver, _), f in zip(MODS, files)]
    ok = all(w in got for w in want) and len(got) == 1 + len(MODS)
    print('%s  %s' % ('ok' if ok else 'FAIL', ', '.join('%s %s %s' % (i, v, s[:12]) for i, v, s in got)))
    if not ok:
        raise SystemExit(NAME + ': the manifest does not list core and the mods with their sha256')


def main():
    build('SMD', False)
    build('SMDT', True)
    a, t = (open(os.path.join(ROOT, 'out', n, 'mods', 'sample-store-1.0.elemod'), 'rb').read() for n in ('SMD', 'SMDT'))
    if a == t:
        raise SystemExit('the public and the test sample-store are the same file: SMP_TEST did not reach the compiler')


if __name__ == '__main__':
    main()
