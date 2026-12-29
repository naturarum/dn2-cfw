#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""MULTI's page (sample-machine 1.3, notes/MSM1-multi-sample-study.md section 11) on scripts/sme_rig.py: its own code for drawing, keys and the
MULT knob, with sample-store 1.3's real code and library behind it, as scripts/sme_page.py does for SAMPLER's. Pictures into
out/SMHT/page/ (m*.png, 4x) and all of them on one sheet, m-all.png.

    cd vendor/digikit && uv run python ../../scripts/mu_page.py
"""
import os
import struct
import sys

sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools/dspsplice')]
sys.dont_write_bytecode = True
import sme_page as SP  # noqa: E402
import sme_rig as R  # noqa: E402
import mu_unit as MU  # noqa: E402
import verify_msm1 as VS  # noqa: E402
from smb_page import png  # noqa: E402

MU.R, MU.VS = R, VS
SP.ROWS.update({0x15d: 0, 0x15e: 1, 0x15f: 3, 0x160: 4, 0x161: 7})
YES, UP, NO, LEFT, DOWN, RIGHT = SP.YES, SP.UP, SP.NO, SP.LEFT, SP.DOWN, SP.RIGHT
check, sheet = SP.check, []
S = R.pattern(600, 3)


class Page(SP.Page):
    def __init__(self, r):
        super().__init__(r)
        self.type = 6
        self.vals = {0: 64 << 8, 1: 4 << 8, 3: 0x0108, 4: 0, 7: 100 << 8}

    def draw(self, name, held=0):
        rows = super().draw(name, held)
        sheet.append((name, rows))
        return rows

    def plays(self, voices):
        """{voice: (track, multi-sample, zone, key)} as the sound engine's report and the store's record have them"""
        uc = self.uc
        for v in range(16):
            t, num, zone, key = voices.get(v, (9, 0, 0, 0))
            uc.mem_write(0x40288305 + 0x14 * v, bytes([t]))
            uc.mem_write(R.REGION + 0x1100 + 8 * v, struct.pack('>II', num | key << 16, zone))
        self.r.dsp.heads = False
        self.heads = {v: struct.pack('>I', v << 28 | 0x8000000 | 100) for v in voices}
        uc.mem_write(R.REGION + 0x1080, bytes(128))
        for v, w in self.heads.items():
            uc.mem_write(R.REGION + 0x1080 + 8 * v, w)


def pack(zones, name):
    return VS.extent([dict(lo=lo, hi=hi, vlo=vlo, vhi=vhi, loop=loop, frames=S[:n]) for lo, hi, vlo, vhi, loop, n in zones], name)


def box(rows):
    return [[rows[63 - y][25 + c] for c in range(96)] for y in range(8, 40)]


def main():
    r = R.Rig(dsp=R.FastDsp())
    p = Page(r)
    r.boot()
    p.draw('m00-reading')
    r.up()
    p.draw('m01-slot-empty')
    p.turn(1)
    p.draw('m02-list-empty')
    p.key(YES, func=True)
    p.draw('m03-empty-drive')
    p.key(NO)
    p.key(NO)
    N = lambda s: s.encode().ljust(24, b'\0')
    F = {}
    for name, parent in (('KEYS', 0), ('DRUMS', 0), ('KICKS', 2), ('PADS', 0), ('NOTHING YET', 0)):
        F[name] = r.state(R.MKDIR, struct.pack('>H', parent) + N(name))['num']
    piano = [(lo, min(lo + 2, 108), vlo, vhi, lo > 60, 300) for lo in range(21, 109, 3) for vlo, vhi in ((0, 49), (50, 99), (100, 127))]
    drums = [(36 + i, 36 + i, 0, 127, False, 400 + i) for i in range(16)]
    wide = [(0, 47, 0, 127, False, 500), (48, 59, 0, 63, False, 410), (48, 59, 64, 127, False, 420), (60, 71, 0, 127, True, 430), (72, 127, 0, 127, False, 440)]
    every = [(k, k, 0, 127, False, 300) for k in range(128)]
    num = {n: MU.put(r, pack(z, n), n, F[f]) for n, z, f in (('GRAND PIANO', piano, 'KEYS'), ('KIT 808', drums, 'DRUMS'), ('FIVE ZONES', wide, 'KEYS'), ('EVERY KEY', every, 'KEYS'))}
    num['BIG STRINGS LONG NAME'] = MU.put(r, VS.extent([dict(lo=0, hi=127, frames=R.pattern(1500000, 4))], 'BIG'), 'BIG STRINGS LONG NAME', F['KEYS'])
    k1, pad = r.put(R.pattern(3000, 1), 'KICK', F['KICKS']), r.put(R.pattern(3000, 2), 'PAD', F['PADS'])
    r.assign((1025, num['GRAND PIANO']), (1026, num['KIT 808']), (1027, num['FIVE ZONES']), (1033, num['EVERY KEY']), (1, k1))
    r.settle()
    a = box(p.draw('m04-piano'))
    p.tick(3)
    n0 = p.redraws
    p.plays({0: (0, num['GRAND PIANO'], 31, 51), 1: (0, num['GRAND PIANO'], 45, 66), 2: (0, num['GRAND PIANO'], 62, 82), 3: (3, num['GRAND PIANO'], 10, 30), 4: (0, num['KIT 808'], 5, 41)})
    p.tick()
    n1 = p.redraws
    b = box(p.draw('m05-piano-playing'))
    lit = sum(x and not y for q, w in zip(b, a) for x, y in zip(q, w))
    p.tick()
    n2 = p.redraws
    p.plays({})
    p.tick()
    check('the zones this track\'s voices play are filled, and it is drawn again when they change', lit > 20 and (n1 - n0, n2 - n1, p.redraws - n2) == (1, 0, 1), (lit, n0, n1, n2, p.redraws))
    p.draw('m06-key-held', held=1)
    p.locked = {3}
    p.draw('m07-locked')
    p.locked = set()
    p.vals[3] = 0x0208
    p.plays({0: (0, num['KIT 808'], 0, 36), 1: (0, num['KIT 808'], 6, 42)})
    p.vals[1] = 3 << 8
    p.draw('m08-drums')
    p.vals.update({0: 71 << 8, 1: 2 << 8, 3: 0x0308, 4: 30 << 8, 7: 60 << 8})
    p.plays({})
    p.draw('m09-five-zones')
    p.vals.update({0: 64 << 8, 1: 0, 3: 0x0908, 4: 0, 7: 100 << 8})
    p.draw('m10-every-key')
    # the list
    p.vals.update({1: 4 << 8, 3: 0x0108})
    p.turn(1)
    a = p.open(), p.hearing()
    p.draw('m11-list')
    p.key(DOWN, n=2)
    h = p.hearing()
    p.key(NO)
    check('the list opens on the slot, NO leaves it as it was', a == (1, (1, 0, 0x0108, 0x0108)) and h == (1, 0, 0x0108, 0x0308) and p.open() == 0 and p.vals[3] == 0x0108 and p.hearing()[0] == 0, (a, h))
    p.turn(1)
    p.turn(1)
    p.key(YES)
    x = p.vals[3]
    p.turn(1)
    p.key(RIGHT, func=True)
    p.draw('m12-the-end')
    p.key(YES)
    y = p.vals[3]
    p.turn(1)
    p.key(LEFT, func=True)
    p.key(YES)
    p.draw('m13-off')
    check('selected; to the end, to OFF', x == 0x0208 and y == 0x7f08 and p.vals[3] == 0, [hex(q) for q in (x, y, p.vals[3])])
    p.type = 5
    p.vals[3] = 0x0100
    p.turn(1)
    s5 = p.hearing()
    p.type = 6
    p.vals[3] = 0x0108
    p.tick()
    p.turn(1)
    s6 = p.hearing()
    p.key(NO)
    check('another machine on the track: its own list', s5[3] == 0x0100 and s6 == (1, 0, 0x0108, 0x0108), (s5, s6))
    # the +Drive
    p.turn(1)
    p.turn(2)
    p.key(YES, func=True)
    p.draw('m14-drive-at-five-zones')
    a = p.open(), p.hearing()[3]
    p.key(LEFT)
    p.draw('m15-drive-top')
    items = lambda: [struct.unpack('>H', bytes(r.uc.mem_read(0x468d0000 + 2 * i, 2)))[0] for i in range(struct.unpack('>I', bytes(r.uc.mem_read(r.cf.mp['smp_drv'] + 4, 4)))[0])]
    top = items()
    check('FUNC + YES: the +Drive with multi-samples only; folders that have only samples are left out', a == (2, R.direct(num['FIVE ZONES'])) and top == [F[n] | 0x8000 for n in ('DRUMS', 'KEYS', 'NOTHING YET')], (hex(a[1]), [hex(q) for q in top]))
    p.type = 5
    p.vals[3] = 0x0100
    p.tick()
    p.turn(1)
    p.key(YES, func=True)
    p.key(LEFT)
    p.key(LEFT)
    top5 = items()
    p.key(NO)
    p.key(NO)
    p.type = 6
    p.vals[3] = 0x0108
    check('SAMPLER\'s browser: without the folders that have only multi-samples', top5 == [F[n] | 0x8000 for n in ('DRUMS', 'NOTHING YET', 'PADS')], [hex(q) for q in top5])
    p.tick()
    p.turn(1)
    p.key(YES, func=True)
    p.key(UP, n=9)
    r.slice = 300
    p.key(DOWN, n=0)
    big = R.direct(num['BIG STRINGS LONG NAME'])
    for _ in range(9):
        if p.hearing()[3] == big:
            break
        p.key(DOWN)
    for _ in range(3000):
        r.run()
        if r.state()['total'] > 2000000 and 0.2 < r.state()['done'] / r.state()['total'] < 0.9:
            break
    p.draw('m16-drive-loading')
    r.slice = 0
    r.settle()
    p.draw('m17-drive-loaded')
    g = r.dir(1024)
    p.key(RIGHT)
    p.tick()
    p.draw('m18-added')
    n = 1025 + 3
    check('the one under the bar loads whole; RIGHT: a slot of its own', g[1] == r.lib()[num['BIG STRINGS LONG NAME']]['frames'] and r.slots().get(n, (0,))[0] == num['BIG STRINGS LONG NAME'] and p.open() == 2, r.slots())
    p.key(YES)
    r.settle()
    check('YES: selected for the track', p.open() == 0 and p.vals[3] == R.word(n) and p.hearing()[0] == 0 and r.slots()[n][1] == 'loaded', hex(p.vals[3]))
    p.draw('m19-selected')
    p.turn(1)
    p.key(NO, func=True)
    p.tick()
    p.draw('m20-emptied')
    p.key(NO)
    r.settle()
    check('FUNC + NO empties the slot', n not in r.slots() and p.open() == 0)
    # a held trig: locked at once
    p.vals[3] = 0x0108
    p.held = 1
    p.turn(1)
    p.turn(1)
    x = p.vals[3]
    p.locked = {3}
    p.draw('m21-locking')
    p.held = 0
    p.tick()
    p.locked = set()
    check('a held trig: each step is locked at once', x == 0x0208 and p.open() == 0, hex(x))
    # what it says when it cannot sound
    p.vals[3] = 0x0308
    r.state(R.REMOVE, struct.pack('>H', num['FIVE ZONES']))
    r.settle()
    p.draw('m22-not-on-the-drive')
    p.vals[3] = 0x0100                                  # a word without its bank reads as the same slot
    c = box(p.draw('m23-word-without-bank'))
    check('a word without its bank: the same slot', c == box(sheet[4][1]))
    p.vals[3] = big
    p.draw('m24-library-value')
    # the +Drive's bar on one that cannot be heard: the store's word for it, as it stands
    more = MU.put(r, VS.extent([dict(lo=0, hi=127, frames=R.pattern(900, 8))], 'X'), 'ZITHER', F['KEYS'])
    r.settle()
    p.vals[3] = 0x0108
    p.tick()
    p.turn(1)
    p.key(YES, func=True)
    for _ in range(9):
        if p.hearing()[3] == R.direct(more):
            break
        p.key(DOWN)
    says, run, r.run = [], r.run, lambda *a: None           # the loader stands still: it would look again whether there is room
    for name, what in (('m25-no-room', 'noroom'), ('m26-damaged', 'badsum')):
        at = r.cf.mp[what] + 4 * (more >> 5)
        r.uc.mem_write(at, struct.pack('>I', 1 << (more & 31)))
        says.append((r.cf.call('sms_num_state', more), p.draw(name)[0:14]))
        r.uc.mem_write(at, bytes(4))
    says.append((r.cf.call('sms_num_state', more), p.draw('m27-waits')[0:14]))
    r.run = run
    check('why the one under the bar cannot be heard', p.hearing()[3] == R.direct(more) and [x[0] for x in says] == [6, 4, 1] and len({str(x[1]) for x in says}) == 3, [x[0] for x in says])
    p.key(NO)
    p.key(NO)
    p.key(NO)
    r.settle()
    # SAMP with the word MULT left: A1, on its page, in its list and to the DSP
    p.type = 5
    p.vals.update({1: 3 << 8, 3: 0x0100, 5: 120 << 8, 6: 0})
    p.tick()
    a = p.draw('m28-sampler')
    p.vals[3] = 0x0108
    b = p.draw('m29-sampler-mults-word')
    p.turn(1)
    h, row = p.hearing(), struct.unpack('>i', bytes(r.uc.mem_read(r.cf.mp['smp_list_s'] + 4 + 0, 4)))[0]
    p.draw('m30-its-list')
    p.key(NO)
    p.type = 6
    check('SAMP with the word MULT left there', a == b and h == (1, 0, 0x0108, 0x0100), (h, row))
    out = os.path.join(R.ROOT, 'out', R.U.BUILD, 'page')
    w = 5
    rows = []
    for i in range(0, len(sheet), w):
        line = sheet[i:i + w]
        for y in range(64):
            rows.append(sum(([*(q[1][y]), 0, 0, 0, 0] for q in line), []) + [0] * 132 * (w - len(line)))
        rows += [[0] * 132 * w] * 4
    open(os.path.join(out, 'm-all.png'), 'wb').write(png(rows))
    print('PASS' if not SP.fails else 'FAIL: ' + ', '.join(SP.fails))
    return 1 if SP.fails else 0


if __name__ == '__main__':
    sys.exit(main())
