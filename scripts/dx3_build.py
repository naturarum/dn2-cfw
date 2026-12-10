#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""DX3 (T007, 2026-12-09): dsp-fault 0.3 (DX2's with readable rows and tick-driven pages; DX1's, plus the core's state that dn2-cfw's ft_capture.s reports, read from the reply half-words
that dn2-cfw's faulttone_rep.s fills) built from vendor/elekloader/examples/dsp-fault-dn2 into out/DX3/mods/, linted and
linked with core on stock 1.12 (--version DX3K) into out/DX3/build/DX3-main.syx. A diagnostic for test builds only.

    venv/bin/python scripts/dx2_build.py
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

OUT = os.path.join(ROOT, 'out', 'DX3')
EX = os.path.join(T.EL, 'examples')
MODS = [('dsp-fault', '0.3', 'dsp-fault-dn2')]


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
    out = os.path.join(build_dir, 'DX3-main.syx')
    cmd = [T.ELPY, '-m', 'elekloader.patch', '--stock', T.STOCK, '--mod', core]
    for f in files:
        cmd += ['--mod', f]
    T.run(cmd + ['--version', 'DX3K', '--out', out], cwd=T.EL, env=env)
    shutil.copyfile(out, os.path.join(OUT, 'DX3.syx'))
    man = json.load(open(out + '.json'))
    got = [(m['id'], m['version'], m['sha256']) for m in man['mods']]
    want = [(mid, ver, hashlib.sha256(open(f, 'rb').read()).hexdigest()) for (mid, ver, _), f in zip(MODS, files)]
    ok = all(w in got for w in want) and len(got) == 1 + len(MODS)
    print('%s  %s' % ('ok' if ok else 'FAIL', ', '.join('%s %s %s' % (i, v, s[:12]) for i, v, s in got)))
    if not ok:
        raise SystemExit('DX3: the manifest does not list core and the mods with their sha256')


if __name__ == '__main__':
    main()
