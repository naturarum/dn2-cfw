#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""FB1, 0.7.2's mods (notes/FB01-foundation-build.md): 0.7.1's, with our memory out of the part that Multitone keeps for itself (0x47800000 to
0x47F10000), the build's name in a mod of its own and the report of a good start:

  param-grow 0.2      its table at 0x476F0000 instead of 0x47D00000 (a copy of the fork's 0.1 with that address: out/FB1/src)
  sample-store 1.5    1.4 with its claim ending at 0x476F0000 instead of 0x47800000; not one byte of code differs (the same way)
  sample-machine 1.4, lfo-preset-shuffle 1.0   as they are
  boot-mark 0.8, build-name 0.1, guest-ok 0.1   from vendor/elekloader/examples

  out/FB1   the public set: no message reads the unit's memory
  out/FB1T  sample-store compiled with SMP_TEST (CFPEEK, CARD, PROF, X's peek), for the owner's unit. Never to be published
  out/FB1U  FB1T with 1 MB of sample memory: for scripts/sme_unit.py and scripts/mu_unit.py only

All linked in the low window (ELEKLOADER_DN2_WINDOW=low, elekloader/devices/digitone_mk2.py). The link records pin the mods for
scripts/pack_build.py. Stock DSP: for the ColdFire emulator, never a firmware to flash.

    venv/bin/python scripts/fb_build.py
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
sys.dont_write_bytecode = True
import t65_build as T  # noqa: E402
import fl01_build as F1  # noqa: E402
import pack_build as PB  # noqa: E402

EX = os.path.join(T.EL, 'examples')
TABLE = 0x476F0000                                  # param-grow's 64 KB, right under the linker's window at 0x47700000
MODS = [('lfo-preset-shuffle', '1.0', 'lfo-preset-shuffle-dn2'), ('param-grow', '0.2', 'param-grow-dn2'),
        ('sample-machine', '1.4', 'sample-machine-dn2'), ('sample-store', '1.5', 'sample-store-dn2'),
        ('boot-mark', '0.8', 'boot-mark-dn2'), ('build-name', '0.1', 'build-name-dn2'),
        ('guest-ok', '0.1', 'guest-ok-dn2')]
ALL = {'FB1': (False,), 'FB1T': (True,), 'FB1U': (True, ['-DPOOL_BYTES=0x110000u'])}


def swap(path, pairs):
    s = open(path, encoding='utf-8').read()
    for a, b in pairs:
        if s.count(a) != 1:
            raise SystemExit('%s: %r is there %d times, not once' % (path, a, s.count(a)))
        s = s.replace(a, b)
    open(path, 'w', encoding='utf-8').write(s)


def staged(NAME, mid, d, test, flags):
    """a copy of a mod's folder with the new places in it"""
    src = os.path.join(ROOT, 'out', NAME, 'src', d)
    shutil.rmtree(src, ignore_errors=True)
    shutil.copytree(os.path.join(EX, d), src)
    if mid == 'param-grow':
        swap(os.path.join(src, 'mod.json'), [('"version": "0.1"', '"version": "0.2"'), ('"lo": "0x47D00000"', '"lo": "0x%08X"' % TABLE),
                                             ('"hi": "0x47D10000"', '"hi": "0x%08X"' % (TABLE + 0x10000))])
        swap(os.path.join(src, 'grow.s'), [('PG_BASE,  0x47D00000    | ..0x47D10000', 'PG_BASE,  0x%08X    | ..0x%08X' % (TABLE, TABLE + 0x10000))])
    else:
        swap(os.path.join(src, 'mod.json'), [('"version": "1.4"', '"version": "1.5"'), ('"hi": "0x47800000"', '"hi": "0x%08X"' % TABLE)])
        swap(os.path.join(src, 'store.c'), [('/* FBITS; the region goes to 0x47800000 */', '/* FBITS; the region goes to 0x%08X */' % TABLE)])
        if test:
            m = json.load(open(os.path.join(src, 'mod.json')))
            m['cflags'] = m.get('cflags', []) + ['-DSMP_TEST', *flags]
            m['title'] += ' (TEST BUILD: answers memory reads)'
            json.dump(m, open(os.path.join(src, 'mod.json'), 'w'), indent=1)
    return src


def build(NAME, test, flags=()):
    out_dir = os.path.join(ROOT, 'out', NAME)
    env = dict(os.environ, ELEKLOADER_CROSS='m68k-elf-', ELEKLOADER_DN2_WINDOW='low')
    mods, build_dir = os.path.join(out_dir, 'mods'), os.path.join(out_dir, 'build')
    os.makedirs(mods, exist_ok=True)
    os.makedirs(build_dir, exist_ok=True)
    files = []
    for mid, ver, d in MODS:
        F1.sdk_build(staged(NAME, mid, d, test, flags) if mid in ('param-grow', 'sample-store') else os.path.join(EX, d), mods, env)
        files.append(os.path.join(mods, '%s-%s.elemod' % (mid, ver)))
    core = PB.mod_files({}, True)['core'][1]
    T.run([T.ELPY, '-m', 'elekloader.lint', core] + files + ['--stock', T.STOCK], cwd=T.EL, env=env)
    out = os.path.join(build_dir, NAME + '-main.syx')
    cmd = [T.ELPY, '-m', 'elekloader.patch', '--stock', T.STOCK, '--mod', core]
    for f in files:
        cmd += ['--mod', f]
    T.run(cmd + ['--version', '1.12', '--out', out], cwd=T.EL, env=env)
    shutil.copyfile(out, os.path.join(out_dir, NAME + '.syx'))
    open(os.path.join(out_dir, NAME + '.main.bin'), 'wb').write(T.main_image(out))
    man = json.load(open(out + '.json'))
    mp = {k: int(v, 16) for k, v in json.load(open(out + '.map.json')).items() if isinstance(v, str) and v.startswith('0x')}
    got = [(m['id'], m['version'], m['sha256']) for m in man['mods']]
    want = [(mid, ver, hashlib.sha256(open(f, 'rb').read()).hexdigest()) for (mid, ver, _), f in zip(MODS, files)]
    ram = sorted(v for v in mp.values() if 0x46800000 <= v < 0x48000000)
    ok = all(w in got for w in want) and len(got) == 1 + len(MODS) and ram and ram[-1] < 0x47800000
    print('%s  %s %s; our memory ends at %#x' % ('ok' if ok else 'FAIL', NAME, ', '.join('%s %s %s' % (i, v, s[:12]) for i, v, s in got), ram[-1]))
    if not ok:
        raise SystemExit(NAME + ': the manifest does not list core and the mods with their sha256, or something lies above 0x47800000')


def code(path):
    """a mod's own bytes without its stock pieces, and what it claims"""
    d = json.load(open(path))
    return {k: [p for p in v.get('parts', [])] for k, v in d['sections'].items()}, d['relocs'], d['symbols'], d['resources']


def main():
    if len(sys.argv) > 1:
        return build(sys.argv[1], *ALL[sys.argv[1]])
    T.run([sys.executable, os.path.join(ROOT, 'scripts', 'bm1_make_boot.py')])
    p = [subprocess.Popen([sys.executable, os.path.abspath(__file__), n]) for n in ALL]
    if any([q.wait() for q in p]):
        raise SystemExit('FAIL')
    f = lambda n, m: os.path.join(ROOT, 'out', n, 'mods', m + '.elemod')        # noqa: E731
    for new, old in (('FB1', 'SMJ'), ('FB1T', 'SMJT')):
        a, b = code(f(new, 'sample-store-1.5')), code(f(old, 'sample-store-1.4'))
        same = a[:3] == b[:3] and a[3] != b[3]
        print('%s  sample-store 1.5 (%s): the code, its places and names are 1.4\'s (%s), only its claim is shorter' % ('ok' if same else 'FAIL', new, old))
        if not same:
            raise SystemExit('FAIL')
    if open(f('FB1', 'sample-store-1.5'), 'rb').read() == open(f('FB1T', 'sample-store-1.5'), 'rb').read():
        raise SystemExit('the public and the test sample-store are the same file: SMP_TEST did not reach the compiler')


if __name__ == '__main__':
    main()
