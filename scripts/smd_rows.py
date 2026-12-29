#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Do the stock machines still have their own knobs beside SAMPLER (notes/SMP13-sampler-release.md 6)? The OS's own routines, asked
exhaustively in a booted machine (digikit's emulator) with the sampler's mods and compared with a booted build without them:

  slots     0x400dc18e(slot, type, filter): the row of every sound slot, for every machine and filter
  has       SoundParameterSet::vslot21: which rows a sound of each type has
  reload    the type the loop behind Reload Page (0x400394be) gives every row

  cd vendor/digikit
  uv run python ../../scripts/smd_rows.py NEW BOOTED [REF]

NEW: the build whose code is asked (out/NEW). BOOTED: the build whose warm snapshot it is put on (its start-up tables; NEW
itself when it has booted). REF: a booted build without the sampler (DW04).
"""
import json
import os
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'vendor', 'digikit'))
sys.dont_write_bytecode = True
import pickle  # noqa: E402
import subprocess  # noqa: E402
import unicorn.m68k_const as K  # noqa: E402

A7, D0 = K.UC_M68K_REG_A7, K.UC_M68K_REG_D0
SENT, OBJ = 0x47ef0000, 0x47ed0000
OURS = range(0x156, 0x15d)


class M:
    def __init__(self, booted, code=None):
        from emu.longrun import build                       # reads the environment (ask below sets it)
        j = lambda n: os.path.join(ROOT, 'out', n, 'build', n + '-main.syx')
        ue = tuple(int(x, 0) for x in os.environ.get('DIGIKIT_UNBLOCK_EXCEPT', '').split(',') if x)
        self.uc = build(os.path.join(ROOT, 'out', booted, 'emu', 'warm800M.snap'), softfloat=True, bitmap=True, dsp=True,
                        unblock=True, deferred_components=('timers',),
                        **({'unblock_except': ue} if ue else {}))[0].uc
        if code and (code != booted or os.path.exists(os.path.join(ROOT, 'out', booted, 'emu', 'base'))):       # base: the files that were booted, and the
                                                                                                                # build may have been made anew since
            lay = json.load(open(j(code) + '.json'))['link']['layout']
            img = open(os.path.join(ROOT, 'out', code, code + '.main.bin'), 'rb').read()
            self.uc.mem_write(0x40000400, img)
            n = lay['ddr'][1] - lay['ddr'][0]
            o = lay['run_load'] - 0x40000400
            self.uc.mem_write(lay['ddr'][0], img[o:o + n])
        self.sp = (self.uc.reg_read(A7) & ~3) - 0x400
        # an object for vslot21: this + 0x10 -> an object whose slot 10 answers the sound
        w = lambda a, *v: self.uc.mem_write(a, struct.pack('>%dI' % len(v), *v))
        w(OBJ + 0x10, OBJ + 0x100)
        w(OBJ + 0x100, OBJ + 0x200)
        w(OBJ + 0x200 + 0x28, OBJ + 0x300)
        self.uc.mem_write(OBJ + 0x300, b'\x20\x3c' + struct.pack('>I', OBJ + 0x400) + b'\x4e\x75')

    def call(self, a, *args):
        sp = self.sp - 4 * (len(args) + 1)
        self.uc.mem_write(sp, struct.pack('>%dI' % (len(args) + 1), SENT, *args))
        self.uc.reg_write(A7, sp)
        self.uc.emu_start(a, SENT, count=20000)
        if self.uc.reg_read(A7) != sp + 4:
            raise RuntimeError('%#x: the stack is not as it was' % a)
        return self.uc.reg_read(D0) & 0xffffffff

    def slots(self, types):
        return {(s, t, f): self.call(0x400dc18e, s, t, f) for t in types for f in range(6) for s in range(101)}

    def has(self, types):
        r = {}
        for t in types:
            self.uc.mem_write(OBJ + 0x400 + 0xde, bytes([t]))
            r[t] = {row for row in range(1, 0x180) if self.call(0x40036bfa, OBJ, row) & 0xff}
        return r

    def reload(self):
        tgt = struct.unpack('>I', bytes(self.uc.mem_read(0x400394cc, 4)))[0]        # what the loop calls
        return {row: self.call(tgt, row) for row in range(1, 0x180)}


def answers(booted, code, types):
    m = M(booted, code)
    return dict(slots=m.slots(types), has=m.has(types), reload=m.reload())


def ask(booted, code, types):
    """answers() in a process of its own: a snapshot opens only beside its own build's files"""
    b = os.path.join(ROOT, 'out', booted)
    base = os.path.join(b, 'emu', 'base')
    has_base = os.path.exists(base)
    mp = json.load(open(os.path.join(base if has_base else os.path.join(b, 'build'), booted + '-main.syx.map.json')))
    env = dict(os.environ, DT2_SYX=os.path.join(base if has_base else b, booted + '.syx'), DT2_SECTIONS=os.path.join(b, 'emu', 'sections'))
    if 'ld_sem' in mp:
        env['DIGIKIT_UNBLOCK_EXCEPT'] = ','.join(mp[k] for k in ('ld_sem', 'dq_sem') if k in mp)
    return subprocess.Popen([sys.executable, os.path.abspath(__file__), '--answers', booted, code, ','.join(map(str, types))],
                            stdout=subprocess.PIPE, env=env)


def main():
    if sys.argv[1] == '--answers':
        r = answers(sys.argv[2], sys.argv[3], [int(x) for x in sys.argv[4].split(',')])
        sys.stdout.buffer.write(b'ANSWERS' + pickle.dumps(r))
        return True
    new, booted = sys.argv[1], sys.argv[2]
    ref = sys.argv[3] if len(sys.argv) > 3 else 'DW04'
    kids = [ask(booted, new, range(6)), ask(ref, ref, range(5))]
    n, r = (pickle.loads(k.communicate()[0].split(b'ANSWERS', 1)[1]) for k in kids)
    ok = True

    def check(name, cond, row=''):
        nonlocal ok
        ok = ok and bool(cond)
        print(('ok   ' if cond else 'FAIL ') + name, row, flush=True)

    a, b = n['slots'], r['slots']
    diff = {k: (hex(b[k]), hex(a[k])) for k in b if a[k] != b[k]}
    seen = sorted({(t, s) for s, t, f in diff})
    check('slots: %d answers for the five stock machines, as without the sampler' % len(b), not diff,
          'differ (type, slot): %s' % seen if diff else '')
    syn = {s: a[(s, 5, 0)] for s in range(25, 65) if a[(s, 5, 0)]}
    check('slots: SAMPLER has its seven rows and no other SYN row', syn == dict(zip((25, 26, 28, 29, 30, 31, 32), OURS)), syn if len(syn) != 7 else '')
    check('slots: SAMPLER\'s other slots are WaveTone\'s', all(a[(s, 5, f)] == b[(s, 1, f)] for s in range(101) if not 25 <= s <= 64
                                                            for f in range(6)))
    a, b = n['has'], r['has']
    extra = {t: sorted(map(hex, a[t] ^ b[t])) for t in b if a[t] ^ b[t]}
    # rows other mods added since REF are not the sampler's
    bad = {t: [x for x in v if int(x, 16) in OURS] for t, v in extra.items()}
    check('has: no stock machine has a row of SAMPLER\'s', not any(bad.values()), bad if any(bad.values()) else 'other differences: %s' % extra)
    check('has: SAMPLER has them all', set(OURS) <= a[5])
    a, b = n['reload'], r['reload']
    d = {hex(k): (b[k], a[k]) for k in b if a[k] != b[k] and k not in OURS}
    check('reload: every other row as without the sampler, SAMPLER\'s rows its own', not d and all(a[k] == 5 for k in OURS),
          (d, {hex(k): a[k] for k in OURS}))
    print('PASS' if ok else 'FAIL', new)
    return ok


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
