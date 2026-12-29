#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""sample-machine 1.3's page for SAMPLER (MULTI's: scripts/mu_page.py) (notes/SMP16-library-format-and-design.md) on scripts/sme_rig.py: its own code for drawing, keys and the SAMP knob, with
sample-store's real code and library behind it; stock's drawing primitives run from the image, stock's handlers of a turn and a
key are stand-ins (a turn adds what the page asks for to SAMP, inside the row's range, as 0x40066c76 does). Pictures into
out/SMHT/page/ (PNG, 4x).

    cd vendor/digikit && uv run python ../../scripts/sme_page.py
"""
import json
import math
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import sme_rig as R  # noqa: E402
from smb_page import FONT_DATA, FONT_H, FONT_VT, ROWS, png  # noqa: E402
from unicorn import UC_HOOK_CODE  # noqa: E402
from unicorn import m68k_const as K  # noqa: E402

BASE = 0x47200000                                    # the store's region, unused there
BMP, PIX, MASK, VIEW, VT, CODE, EV = BASE, BASE + 0x100, BASE + 0x800, BASE + 0x1000, BASE + 0x2000, BASE + 0x3000, BASE + 0x4000
SHOWN, TRACK, TRIG, TYPE, SNDLOCK, TRACKOBJ, INVAL, KEYDOWN, STOCK_TURN, STOCK_KEY, UNITS, STEPS, DISP = (
    0x4006538e, 0x40046bfe, 0x40055bba, 0x4004b7f2, 0x400167a4, 0x40030e66, 0x4011ca9a, 0x4011fac4, 0x4001704e, 0x40016480, 0x4011341e,
    0x4011364e, 0x400c257c)
YES, UP, NO, LEFT, DOWN, RIGHT, FUNC = 10, 11, 12, 13, 14, 15, 17
fails = []


def check(name, cond, row=''):
    if not cond:
        fails.append(name)
    print(('ok   ' if cond else 'FAIL ') + name, (json.dumps(row, default=str) if row != '' else '')[:400], flush=True)


class Page:
    def __init__(self, r):
        self.r, uc = r, r.uc
        self.uc = uc
        self.vals = {0: 64 << 8, 1: 3 << 8, 3: 0x0100, 4: 0, 5: 120 << 8, 6: 0, 7: 100 << 8}
        self.track, self.held, self.func, self.type, self.locked, self.redraws, self.passed, self.lvl = 0, 0, False, 5, set(), 0, [], 0
        if not any(a <= 0x44508000 <= b for a, b, _ in uc.mem_regions()):
            uc.mem_map(0x44508000, 0x1000)
        uc.mem_write(FONT_H, struct.pack('>II', FONT_VT, FONT_DATA))
        uc.mem_write(0x44508eb8, struct.pack('>II', FONT_VT, 0x402906b4))
        uc.mem_write(VIEW, struct.pack('>I', VT))
        uc.mem_write(VT + 4 * 45, struct.pack('>II', CODE, CODE + 0x10))
        ret = lambda v: self.uc.reg_write(K.UC_M68K_REG_D0, v & 0xffffffff)
        arg = lambda n: r.cf._args(n)
        stand = {CODE: lambda: None, CODE + 0x10: lambda: None, SHOWN: self._shown, TRACK: lambda: ret(self.track), TRIG: lambda: ret(self.held),
                 TYPE: lambda: ret(self.type), SNDLOCK: lambda: ret(-1), TRACKOBJ: lambda: ret(BASE), INVAL: self._inval,
                 KEYDOWN: lambda: ret(int(self.func and arg(1)[0] == FUNC)), STOCK_TURN: self._turn, STOCK_KEY: self._key, UNITS: lambda: ret(self.clicks),
                 STEPS: lambda: ret(self.clicks * 256), DISP: lambda: ret(BASE + 0x5000)}
        for a, f in stand.items():
            uc.mem_write(a, b'\x4e\x75')
            uc.hook_add(UC_HOOK_CODE, lambda u, ad, sz, d, f=f: f(), begin=a, end=a)

    def _shown(self):
        _, row, lk = self.r.cf._args(3)
        k = ROWS.get(row, -1)
        self.uc.mem_write(lk, bytes([k in self.locked]))
        self.uc.reg_write(K.UC_M68K_REG_D0, self.vals.get(k, 0))

    def _inval(self):
        self.redraws += 1

    def _turn(self):
        d = struct.unpack('>i', bytes(self.uc.mem_read(self.r.cf.mp['smp_force'], 4)))[0]
        if d and self.held and not self.made:       # Elektron's: the first turn on a step without the lock only makes it, with the track's value
            self.made = True
        elif d:
            self.vals[3] = max(0, min(0x7f07 if self.type == 5 else 0x7f08, self.vals[3] + d))
        else:
            self.passed.append('turn')
        self.uc.reg_write(K.UC_M68K_REG_D0, 1)

    def _key(self):
        self.passed.append('key')
        self.uc.reg_write(K.UC_M68K_REG_D0, 0)

    made = False                    # the held trig's step has the lock

    def turn(self, clicks, knob=4):
        self.made = self.made and bool(self.held)
        self.clicks = clicks
        self.uc.mem_write(EV, struct.pack('>5i', 0, 0, 0, knob, clicks) + bytes(4))
        self.r.cf.call('smp_enc', VIEW, EV)

    def key(self, code, func=False, n=1):
        self.func = func
        for _ in range(n):
            for fl in (1, 0):
                self.uc.mem_write(EV, struct.pack('>5i', 0, 0, 0, code, fl))
                self.r.cf.call('smp_key', VIEW, EV)
        self.func = False

    def tick(self, n=1):
        for _ in range(n):
            self.r.cf.call('smp_pre_tick', VIEW)

    def draw(self, name, held=0):
        uc = self.uc
        for _ in range(2):                           # an outline comes from the +Drive between the first and the second
            uc.mem_write(VIEW + 400, bytes([held]))
            uc.mem_write(BMP, struct.pack('>6I', 0x402069c4, 128, 64, 2, PIX, MASK) + bytes(8))
            uc.mem_write(PIX, bytes(1024))
            uc.mem_write(MASK, bytes(1024))
            self.r.cf.call('smp_draw' if self.type == 5 else 'msm_draw', VIEW, BMP)
            self.r.run(3)
        pix = bytes(uc.mem_read(PIX, 1024))
        rows = [[(struct.unpack_from('>I', pix, 4 * (x * 2 + y // 32))[0] >> (31 - (y & 31))) & 1 for x in range(128)] for y in range(63, -1, -1)]
        out = os.path.join(R.ROOT, 'out', R.U.BUILD, 'page')
        os.makedirs(out, exist_ok=True)
        open(os.path.join(out, name + '.png'), 'wb').write(png(rows))
        return rows

    def open(self):
        return self.uc.mem_read(self.r.cf.mp['smp_list_s'], 1)[0]

    def hearing(self):
        return struct.unpack('>4I', bytes(self.uc.mem_read(self.r.cf.mp['hear'], 16)))


def sound(n, f, d, k):
    return [int(20000 * math.exp(-i / (n * d)) * (math.sin(2 * math.pi * f * i / 48000) if k != 2 else math.sin(i * i * .37))) for i in range(n)]


def library(r):
    """folders and samples with shapes one can tell apart; {name: number}"""
    N = lambda s: s.encode().ljust(24, b'\0')
    F = {'': 0}
    for path in ('DRUMS', 'DRUMS/KICKS', 'DRUMS/HATS', 'PADS', 'FIELD RECORDINGS 2026', 'VOX'):
        a, _, b = path.rpartition('/')
        F[path] = r.state(R.MKDIR, struct.pack('>H', F[a]) + N(b))['num']
    S = [('KICK 808ISH', 'DRUMS/KICKS', 55, 9000, .2, 0), ('KICK TIGHT', 'DRUMS/KICKS', 70, 6000, .1, 0), ('KICK MAMMOTH', 'DRUMS/KICKS', 40, 15000, .4, 0),
         ('HAT CLOSED', 'DRUMS/HATS', 8000, 2500, .1, 2), ('HAT OPEN', 'DRUMS/HATS', 8000, 12000, .4, 2), ('SNARE', 'DRUMS', 180, 7000, .15, 2),
         ('RIM', 'DRUMS', 900, 2500, .08, 0), ('PAD AMAJ WARM AND LONG', 'PADS', 220, 40000, 2, 0), ('PAD EMIN', 'PADS', 165, 36000, 2, 0),
         ('OOH', 'VOX', 330, 20000, .8, 0), ('AAH', 'VOX', 392, 20000, .8, 0), ('LOOSE ONE', '', 440, 8000, .3, 0), ('ANOTHER LOOSE ONE', '', 523, 8000, .3, 0)]
    return {n: r.put(sound(ln, f, d, k), n, F[p]) for n, p, f, ln, d, k in S}


def main():
    r = R.Rig(dsp=R.FastDsp())
    p = Page(r)
    r.boot()
    p.draw('00-reading')
    r.up()
    p.draw('01-empty-slot')
    p.turn(1)
    p.key(YES, func=True)
    p.draw('02-empty-drive')
    p.key(NO)
    p.key(NO)
    num = library(r)
    B1, B2 = R.n_of('B', 1), R.n_of('B', 2)
    r.assign((1, num['KICK 808ISH']), (2, num['SNARE']), (3, num['HAT CLOSED']), (4, num['HAT OPEN']), (B1, num['PAD AMAJ WARM AND LONG']), (B2, num['OOH']))
    r.settle()
    p.draw('03-loaded')
    # 1.2: the shortest part: the waveform stays, the marks stand where the engine's 32 frames lie (two inverse lines a mark's column)
    def shape(name, **kv):
        old = dict(p.vals)
        p.vals.update({int(k[1:]): v for k, v in kv.items()})
        x = p.draw(name)
        p.vals = old
        return [[x[63 - y][25 + c] for c in range(96)] for y in range(8, 40)]        # the waveform's box, its columns from 25
    full = shape('24-whole')
    differ = lambda a: [c for c in range(1, 95) if any(a[y][c] != full[y][c] for y in range(3, 29))]
    z, e, m = differ(shape('25-len-0', k5=0)), differ(shape('26-strt-at-the-end', k4=120 << 8)), differ(shape('27-strt-60-len-0', k4=60 << 8, k5=0))
    check('LEN 0, STRT at the end: the waveform stays, no message', set(z) == {94} and set(e) <= {1, 93, 94} and {47, 48} & set(m) and all(c in (1, 94) or 45 <= c <= 50 for c in m), (z, e, m))
    cyc = r.put([int(26000 * math.sin(2 * math.pi * i / 168)) for i in range(168)], 'SINE 168')
    r.assign((9, cyc))
    r.settle()
    p.vals[3] = 0x0900
    p.draw('28-single-cycle')
    full = shape('28-single-cycle', k1=2 << 8)
    m = differ(shape('29-single-cycle-strt-60-len-0', k1=2 << 8, k4=60 << 8, k5=0))
    check('a single cycle: LEN 0 is 32 of its 168 frames', any(44 <= c <= 50 for c in m) and any(62 <= c <= 68 for c in m), m)
    p.vals[3] = 0x0100
    r.assign((9, 0))
    r.state(R.REMOVE, struct.pack('>H', cyc))
    r.settle()
    p.draw('04-key-held', held=1)
    p.locked = {3}
    p.draw('05-locked')
    p.locked = set()
    # the list
    p.turn(1)
    a = p.open(), p.hearing()
    p.draw('06-list')
    p.key(DOWN, n=2)
    h = p.hearing()
    p.key(NO)
    check('the list opens on the slot, NO leaves it as it was', a == (1, (1, 0, 0x0100, 0x0100)) and h == (1, 0, 0x0100, 0x0300) and p.open() == 0 and p.vals[3] == 0x0100 and p.hearing()[0] == 0, (a, h))
    p.turn(1)
    p.turn(3)
    p.key(YES)
    check('turned and taken', p.vals[3] == 0x0400, hex(p.vals[3]))
    p.turn(1)
    p.key(RIGHT, func=True)
    p.draw('07-bank-b')
    p.key(UP, n=3)
    h = p.hearing()[3]
    p.key(YES)
    check('a bank on with FUNC', p.vals[3] == R.word(R.n_of('B', 1)) == h, (hex(p.vals[3]), hex(h)))
    p.draw('08-bank-b-taken')
    p.turn(1)
    p.key(RIGHT, func=True, n=9)
    p.draw('09-the-end')
    p.key(YES)
    q = p.vals[3]
    p.turn(1)
    p.key(LEFT, func=True, n=9)
    p.key(YES)
    check('to the end and to OFF', q == 0x7f07 and p.vals[3] == 0, (hex(q), hex(p.vals[3])))
    p.draw('10-off')
    # the +Drive
    p.turn(1)
    p.turn(2)
    p.key(YES, func=True)
    p.draw('11-drive-at-snare')
    a = p.open(), p.hearing()[3]
    check('FUNC + YES: the +Drive, at the bar\'s sample', a == (2, R.direct(num['SNARE'])), (a[0], hex(a[1])))
    r.settle()
    p.key(LEFT)
    p.draw('12-drive-top')
    p.key(DOWN, n=2)
    p.key(RIGHT)
    p.draw('13-pads')
    p.key(DOWN)
    r.settle()
    g = [i for i in range(1, 8) if r.dir(128 * i)[1] == 36000]
    check('the bar\'s sample is a guest in the sound memory', p.hearing()[3] == R.direct(num['PAD EMIN']) and len(g) == 1, g)
    p.key(RIGHT)
    p.tick()
    p.draw('14-added')
    s = r.slots()
    check('RIGHT: a slot of its own, and the +Drive stays', p.open() == 2 and s.get(5, (0,))[0] == num['PAD EMIN'] and p.vals[3] == 0, s)
    p.key(YES)
    r.settle()
    check('YES: taken for the track', p.open() == 0 and p.vals[3] == 0x0500 and p.hearing()[0] == 0 and r.slots()[5] == (num['PAD EMIN'], 'loaded'), hex(p.vals[3]))
    p.draw('15-taken')
    # opened from an empty slot: that slot
    p.turn(1)
    p.turn(20)
    p.key(YES, func=True)
    p.draw('16-from-an-empty-slot')
    p.turn(9)
    p.key(YES)
    r.settle()
    check('from an empty slot: into that one', p.vals[3] == 0x1900 and r.slots()[25][0] == num['LOOSE ONE'], (hex(p.vals[3]), r.slots().get(25)))
    # a slot emptied, an unknown one
    p.turn(1)
    p.key(NO, func=True)
    p.tick()
    p.draw('17-emptied')
    p.key(NO)
    r.settle()
    check('FUNC + NO empties the slot', 25 not in r.slots() and p.open() == 0)
    p.draw('18-slot-empty')
    p.vals[3] = 0x0200
    r.state(R.REMOVE, struct.pack('>H', num['SNARE']))
    r.settle()
    p.draw('19-not-on-the-drive')
    p.turn(1)
    p.draw('20-list-with-a-missing-one')
    p.key(YES, func=True)
    p.key(DOWN, n=9)
    p.key(YES)
    r.settle()
    check('a sample for the slot that lost its own', p.vals[3] == 0x0200 and r.slots()[2][0] == num['LOOSE ONE'], (hex(p.vals[3]), r.slots().get(2)))
    # a held trig: every move locks, no +Drive, no listening
    p.held, p.vals[3] = 1, 0x0100
    p.turn(1)
    p.turn(2)
    a = p.vals[3], p.hearing()[0], p.open()
    p.draw('21-locking')
    p.key(YES, func=True)
    b = p.open()
    p.held = 0
    p.tick()
    check('a held trig: locks as it moves', a == (0x0300, 0, 1) and b == 1 and p.open() == 0, (hex(a[0]), a[1:], b))
    # another track, another knob, another page: closed
    p.turn(1)
    p.track = 3
    p.tick()
    x = p.open(), p.hearing()[0]
    p.turn(1)
    p.turn(1, knob=1)
    y = p.open()
    p.turn(1)
    p.key(3)
    z = p.open(), p.hearing()[0]
    check('another track, knob or page closes it', x == (0, 0) and y == 0 and z == (0, 0) and p.passed[-3:] == ['turn', 'key', 'key'], (x, y, z, p.passed[-4:]))
    # other machines: everything is stock's
    p.type, p.passed = 1, []
    p.turn(1)
    p.key(YES)
    check('another machine: stock\'s own handlers', p.passed == ['turn', 'key', 'key'] and p.open() == 0, p.passed)
    p.type = 5
    # loading, a library value
    p.vals[3] = 0x0100
    big = r.put(R.pattern(400000, 3), 'A LONG ONE')
    r.assign((1, big))
    for _ in range(12):
        r.run()
    p.draw('22-loading')
    r.settle()
    p.vals[3] = R.direct(num['AAH'])
    r.cf.call('sms_hear', 9, 0, R.direct(num['AAH']))
    r.settle()
    p.draw('23-library-value')
    r.cf.call('sms_hear', -1, 0, 0)
    # before the store knows the project: nothing is changed, and it says so
    p.vals[3], n0 = 0x0100, r.slots()
    was = r.v('id_seen')
    r.uc.mem_write(r.cf.mp['id_seen'], bytes(4))
    p.turn(1)
    p.key(NO, func=True)
    p.tick()
    p.draw('24-not-ready')
    p.key(YES, func=True)
    p.key(DOWN, n=9)
    p.key(RIGHT)
    same = r.slots() == n0
    r.uc.mem_write(r.cf.mp['id_seen'], struct.pack('>I', was))
    p.key(NO)
    p.key(NO)
    check('not ready: nothing changes', same and p.open() == 0, (len(n0), len(r.slots())))
    # texts
    out = R.REGION + 0xf06000

    def text(w):
        r.cf.call('smp_fmt_samp', w, out)
        return bytes(r.uc.mem_read(out, 24)).split(b'\0')[0].decode()
    t = [text(w) for w in (0, 0x0300, 0x2d02, R.word(B1), R.direct(num['AAH']), 0x0080, 0x0007)]
    check('its value in words', t == ['OFF', 'HAT CLOSED', 'C45', 'PAD AMAJ WAR', 'AAH', 'NOT THERE', 'OFF'], t)
    # many samples in one folder: the sorting
    print('PASS' if not fails else 'FAIL: ' + ', '.join(fails))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
