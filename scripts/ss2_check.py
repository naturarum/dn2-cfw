#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The screensaver mod 0.2's built code (out/NAME's linked main OS) in digikit's ColdFire harness (notes/SCR1):

  draw    ss_draw called for frames of the whole 45 minutes: every picture equals the model's (the film the owner chose on
          28 Dec 2026, out/SCR1/brand_model.py's b, here in Python), the screen filled with 1s before each call; black at the end;
  tick    ss_tick counts a view's frames from 0, asks for a redraw each time, switches the lights off once, at the last
          frame, and does nothing after it;
  panel   the seven rounds with the panel's serial line as it is, 15,625 bytes a second through the OS's ring of 4 KB: the OS's writer
          never has to wait, which would stop every task below the UI's, and there are at least 15 pictures a second;
  cost    instructions a frame, mean and worst;
  sites   the four patched places hold what mod.json says.

    cd vendor/digikit
    DT2_SYX=../../out/SM2/SM2.syx DT2_SECTIONS=../../out/SM2/emu/sections uv run python ../../scripts/ss2_check.py [NAME]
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

ROUNDS, FRAMES, FOLDING, REST, LEN = A.ROUNDS, A.FRAMES, A.FOLDING, A.REST, A.LEN
VIEW, BMP, PIX, BUF = 0x10500000, 0x10500100, 0x10500200, 1024     # a scratch page of the harness
INVALIDATE, LIGHTS, BASE = 0x4011ca9a, 0x4011fb94, 0x4011c946


model = A.picture                                                  # the film, frame by frame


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
    # 10 bytes for each 8 x 8 pixels that change and one to show them (0x40131fd2, 0x40131f04), the ring's state where the writer reads it
    def parts(f):
        b = model(f)
        return [[b[y + i][x:x + 8] for i in range(8)] for y in range(0, 64, 8) for x in range(0, 128, 8)]
    cf.m.ensure(0xfc045474)
    for a in (0x4058e5d8, 0x4058e5dc):
        w(a, 0)
    now, queue, waited, most, last, gap, drawn, old = 0.0, 0.0, 0.0, 0, 0, 0, 0, parts(LEN)
    for f in range(LEN, 8 * LEN):
        due = (f - LEN) / 30                                                # a tick that had to wait for the writer comes late
        queue, now = max(0.0, queue - 15625 * max(0.0, due - now)), max(now, due)
        uc.mem_write(0xfc045474, struct.pack('>H', int(queue)))             # what the DMA has left
        uc.mem_write(0xfc04547c, struct.pack('>H', 0))
        w(0x4058e5d0, 0)
        w(VIEW + 0x7c, f - 1)
        seen.clear()
        cf.call('ss_tick', VIEW)
        if ('redraw', VIEW) not in seen:
            continue
        new = parts(f)
        n = 1 + 10 * sum(x != y for x, y in zip(new, old))
        full = max(0.0, queue + n - 4096)
        waited, now, queue, old = waited + full / 15625, now + full / 15625, queue + n - full, new
        most, gap, last, drawn = max(most, queue), max(gap, f - (last or f)), f, drawn + 1
    seen.clear()
    check('panel', waited == 0 and gap <= 2, dict(seconds=round(7 * LEN / 30, 1), ui_waits_s=round(waited, 1), most_in_the_ring=round(most),
          pictures_a_second=round(drawn / (7 * LEN / 30), 1), longest_gap_in_30ths=gap))
    at = lambda a, n: bytes(uc.mem_read(a, n)).hex()
    sites = {hex(a): at(a, n) for a, n in ((0x4002cd88, 4), (0x4002e43a, 6), (0x40205ca4, 4), (0x40205cc0, 4))}
    check('sites', sites == {'0x4002cd88': '307c0384', '0x4002e43a': '4eb9%08x' % cf.mp['ss_lights'],
                             '0x40205ca4': '%08x' % cf.mp['ss_draw'], '0x40205cc0': '%08x' % cf.mp['ss_tick']}, sites)
    print('PASS' if ok else 'FAIL')
    json.dump(res, open(os.path.join(ROOT, 'out', NAME, 'ss2_check.json'), 'w'), indent=1)
    return ok


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
