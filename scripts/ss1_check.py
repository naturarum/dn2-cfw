#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The screensaver mod's built code (out/NAME's linked main OS) in digikit's ColdFire harness (notes/SCR1):

  draw    ss_draw called for frames of the whole 45 minutes: every picture equals the model's (the preview the owner
          chose, out/SCR1/wavefold.js's law, here in Python), the screen filled with 1s before each call; black at the end;
  tick    ss_tick counts a view's frames from 0, asks for a redraw each time, switches the lights off once, at the last
          frame, and does nothing after it;
  cost    instructions a frame, mean and worst;
  sites   the four patched places hold what mod.json says.

    cd vendor/digikit
    DT2_SYX=../../out/SM2/SM2.syx DT2_SECTIONS=../../out/SM2/emu/sections uv run python ../../scripts/ss1_check.py [NAME]
"""
import json
import os
import struct
import sys

NAME = sys.argv[1] if len(sys.argv) > 1 else 'JN4A'
os.environ['SM_UNIT_BUILD'] = NAME
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, 'scripts')]
sys.dont_write_bytecode = True
import ss1_art as A  # noqa: E402
import sm2_unit as U  # noqa: E402
from unicorn import UC_HOOK_CODE  # noqa: E402

ONE, SIN, ROUNDS = A.ONE, A.sine(), A.ROUNDS
FRAMES, FOLDING, REST = 81000, 330, 60
LEN = FOLDING + REST
VIEW, BMP, PIX, BUF = 0x10500000, 0x10500100, 0x10500200, 1024     # a scratch page of the harness
INVALIDATE, LIGHTS, BASE = 0x4011ca9a, 0x4011fb94, 0x4011c946


def cos1(p):
    return (ONE - SIN[(p + 64) & 255]) >> 1


def model(f):
    """the picture as 64 rows of 128, row 0 on top"""
    b = [[0] * 128 for _ in range(64)]
    if f >= FRAMES:
        return b
    k, n = divmod(f, LEN)
    a, c = ROUNDS[k % len(ROUNDS)], ROUNDS[(k + 1) % len(ROUNDS)]
    env = cos1(n * 256 // FOLDING) if n < FOLDING else 0
    r = 0 if n < FOLDING else cos1((n - FOLDING) * 128 // REST)
    gain, bias = ONE + ((a[0] - 16) * env >> 4), a[1] * env >> 4
    step = a[2] * 256 + ((c[2] - a[2]) * 256 * r >> 12)
    amp, mid, last = min(26, f >> 1, (FRAMES - 1 - f) >> 1), 32 * 256 + (SIN[(f >> 4) & 255] * 3 >> 4), -1
    for i in range(256):
        v = (gain * SIN[(((i - 128) * step >> 12) + f) & 255] >> 12) + bias
        t = (v + ONE) % (4 * ONE)
        y = (4 * ONE - t if t > 2 * ONE else t) - ONE
        row = max(0, min(63, (mid - (amp * y >> 4)) >> 8))
        lo = min(row, last + 1 if last < row else row) if last >= 0 else row
        hi = max(row, last - 1 if last > row else row) if last >= 0 else row
        for q in range(lo, hi + 1):
            b[q][i >> 1] = 1
        last = row
    return b


def main():
    cf, res = U.CF(), {}
    uc, ok = cf.uc, True
    cf.m.ensure(0x10500000)
    w = lambda a, *v: uc.mem_write(a, struct.pack('>%dI' % len(v), *v))
    rd = lambda a: struct.unpack('>I', bytes(uc.mem_read(a, 4)))[0]
    w(BMP, 0, 128, 64, 2, PIX, PIX)                      # a Bitmap: width, height, words a column, the pixels

    def check(name, cond, row):
        nonlocal ok
        ok = ok and bool(cond)
        res[name] = dict(row, ok=bool(cond))
        print(('ok   ' if cond else 'FAIL ') + name, json.dumps(row), flush=True)

    frames = sorted(set(list(range(0, 7 * LEN, 7)) + list(range(0, FRAMES, 601)) + list(range(FRAMES - 60, FRAMES + 3))))
    bad, lit = [], 0
    for f in frames:
        uc.mem_write(PIX, b'\xff' * BUF)
        w(VIEW + 0x7c, f)
        cf.call('ss_draw', VIEW, BMP)
        words = struct.unpack('>256I', bytes(uc.mem_read(PIX, BUF)))
        want = model(f)
        got = [[words[2 * x + ((63 - r) >> 5)] >> (31 - ((63 - r) & 31)) & 1 for x in range(128)] for r in range(64)]
        lit += sum(map(sum, got))
        if got != want:
            bad.append(f)
    check('draw', not bad and lit, dict(frames=len(frames), differ=len(bad), first=bad[:4], lit_percent=round(100 * lit / len(frames) / 8192, 1)))
    count, cost = [0], []                                # counting is slow: a sample of the frames, the busy rounds in it
    h = uc.hook_add(UC_HOOK_CODE, lambda *a: count.__setitem__(0, count[0] + 1))
    for f in range(60, 7 * LEN, 45):
        w(VIEW + 0x7c, f)
        count[0] = 0
        cf.call('ss_draw', VIEW, BMP)
        cost.append(count[0])
    uc.hook_del(h)
    check('cost', max(cost) < 150_110, dict(mean=round(sum(cost) / len(cost)), worst=max(cost), start_up_animation_worst=150_110))

    seen = []
    for a, n in ((INVALIDATE, 'redraw'), (LIGHTS, 'lights'), (BASE, 'base')):
        uc.mem_write(a, b'\x4e\x75')
        uc.hook_add(UC_HOOK_CODE, lambda u, ad, s, d, n=n: seen.append((n, cf._args(1)[0])), begin=a, end=a)
    w(VIEW + 0x7c, 0)
    for _ in range(3):
        cf.call('ss_tick', VIEW)
    first = (rd(VIEW + 0x7c), list(seen))
    seen.clear()
    w(VIEW + 0x7c, FRAMES - 2)
    for _ in range(4):
        cf.call('ss_tick', VIEW)
    end = (rd(VIEW + 0x7c), list(seen))
    seen.clear()
    cf.call('ss_lights', 0)
    check('tick', first == (3, [('base', VIEW), ('redraw', VIEW)] * 3)
          and end == (FRAMES, [('base', VIEW), ('redraw', VIEW), ('base', VIEW), ('lights', 0), ('redraw', VIEW), ('base', VIEW), ('base', VIEW)])
          and not seen, dict(first_count=first[0], end=[e[0] for e in end[1]], lights_off_at_opening=len(seen)))
    at = lambda a, n: bytes(uc.mem_read(a, n)).hex()
    sites = {hex(a): at(a, n) for a, n in ((0x4002cd88, 4), (0x4002e43a, 6), (0x40205ca4, 4), (0x40205cc0, 4))}
    check('sites', sites == {'0x4002cd88': '307c0384', '0x4002e43a': '4eb9%08x' % cf.mp['ss_lights'],
                             '0x40205ca4': '%08x' % cf.mp['ss_draw'], '0x40205cc0': '%08x' % cf.mp['ss_tick']}, sites)
    print('PASS' if ok else 'FAIL')
    json.dump(res, open(os.path.join(ROOT, 'out', NAME, 'ss1_check.json'), 'w'), indent=1)
    return ok


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
