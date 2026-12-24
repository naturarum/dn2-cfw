#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""SMB (notes/SMP11-one-page.md): sample-machine 0.4's page drawn in the emulator: smp_draw from the linked image,
called with a 128x64 Bitmap of our own and a stand-in view; stock's PIXEL, lines, boxes and TEXTF run from the image.
The view's own cell and LEVEL knob (slots 45 and 46) only record their calls here: STRT, LEN, LOOP and the track's
LEVEL are seen in the live emulator (scripts/sm9-page.script). Pictures into out/SMB/page/ (PNG, 4x).

  cd vendor/digikit
  DT2_SYX=../../out/SM2/SM2.syx DT2_SECTIONS=../../out/SM2/emu/sections uv run python ../../scripts/smb_page.py

SM_UNIT_BUILD=SMD: sample-machine 1.0, with the pictures 13 to 17 (LEN 0 and its neighbours).
"""
import math
import os
import struct
import sys
import zlib

os.environ['SM_UNIT_BUILD'] = os.environ.get('SM_UNIT_BUILD', 'SMB')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import sm2_unit as U  # noqa: E402
from unicorn import UC_HOOK_CODE  # noqa: E402

SHOWN, BMP, PIX, MASK, VIEW = 0x4006538e, 0x46840000, 0x46840100, 0x46840800, 0x46841000
FONT_H, FONT_VT, FONT_DATA = 0x44508ef8, 0x402069dc, 0x40291ca0
STB, CAT, OUTL = 0x46801000, 0x46802000, 0x46803000
ROWS = {0x156: 0, 0x157: 1, 0x158: 3, 0x159: 4, 0x15a: 5, 0x15b: 6, 0x15c: 7}


def png(rows, scale=4):
    h, w = len(rows), len(rows[0])
    raw = b''
    for r in rows:
        line = b''.join((b'\xec\xf0\xff' if p else b'\x08\x0a\x10') * scale for p in r)
        raw += (b'\0' + line) * scale
    def chunk(t, d):
        return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d))
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w * scale, h * scale, 8, 2, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b''))


def main():
    cf = U.CF()
    uc = cf.uc
    for a, n in ((0x46800000, 0x100000), (0x44508000, 0x1000)):
        try:
            uc.mem_read(a, 4)
        except Exception:
            uc.mem_map(a & ~0xfff, (n + 0xfff) & ~0xfff)
    uc.mem_write(FONT_H, struct.pack('>II', FONT_VT, FONT_DATA))
    uc.mem_write(0x44508eb8, struct.pack('>II', FONT_VT, 0x402906b4))      # the 3x6 box font
    vals, locks, calls = {}, set(), []
    VT, CELL, LEVEL = 0x46842000, 0x46843000, 0x46843010
    uc.mem_write(VIEW, struct.pack('>I', VT))
    uc.mem_write(VT + 4 * 45, struct.pack('>II', CELL, LEVEL))
    uc.mem_write(CELL, b'\x4e\x75')
    uc.mem_write(LEVEL, b'\x4e\x75')

    def cell(u, addr, size, data):
        sp = u.reg_read(U.A7)
        calls.append(struct.unpack('>11i', bytes(u.mem_read(sp + 4, 44)))[2:] if addr == CELL else 'level')
    uc.hook_add(UC_HOOK_CODE, cell, begin=CELL, end=CELL)
    uc.hook_add(UC_HOOK_CODE, cell, begin=LEVEL, end=LEVEL)

    def shown(u, addr, size, data):
        sp = u.reg_read(U.A7)
        row = struct.unpack('>I', bytes(u.mem_read(sp + 8, 4)))[0]
        lk = struct.unpack('>I', bytes(u.mem_read(sp + 12, 4)))[0]
        u.mem_write(lk, b'\1' if ROWS.get(row, -1) in locks else b'\0')
        u.reg_write(U.DREG[0], vals.get(ROWS.get(row, -1), 0) & 0xffffffff)
    uc.mem_write(SHOWN, b'\x4e\x75')
    uc.hook_add(UC_HOOK_CODE, shown, begin=SHOWN, end=SHOWN)
    for a in (0x40046bfe, 0x40055bba):       # sample-machine 0.5 on: the shown track, a held trig: track 1, none
        uc.mem_write(a, b'\x70\x00\x4e\x75')

    def draw(name, knobs, stb, slot_used=True, outline=None, held=0, lock=(), frames=11244):
        locks.clear()
        locks.update(lock)
        calls.clear()
        uc.mem_write(VIEW + 400, bytes([held]))
        uc.mem_write(BMP, struct.pack('>6I', 0x402069c4, 128, 64, 2, PIX, MASK) + bytes(8))
        uc.mem_write(PIX, bytes(1024))
        uc.mem_write(MASK, bytes(1024))
        vals.clear()
        vals.update(knobs)
        uc.mem_write(STB, struct.pack('>16I', *stb))
        slot = (knobs.get(3, 0) + 128) >> 8
        if 1 <= slot <= 64:
            uc.mem_write(CAT + 64 + 48 * (slot - 1), struct.pack('>III', 1 if slot_used else 0, 0x10000, frames))
            nm = b'MAMMOTH KICK'.ljust(16, b'\0')
            # the name in the DSP's directory copy (sample-machine reads it there)
            uc.mem_write(0x46800000, struct.pack('>HHHH', 0x5744, 0x3253, 64, 0))
            for i in range(8):
                w = nm[2 * i] | (nm[2 * i + 1] << 8)
                uc.mem_write(0x46800000 + 2 * (2 * (2 + 8 * (slot - 1) + 4) + i), struct.pack('>H', w if slot_used else 0))
            uc.mem_write(OUTL + 256 * (slot - 1), outline or bytes(256))
        cf.call('smp_draw', VIEW, BMP, count=20_000_000)
        pix = bytes(uc.mem_read(PIX, 1024))
        rows = []
        for y in range(63, -1, -1):
            rows.append([(struct.unpack_from('>I', pix, 4 * (x * 2 + y // 32))[0] >> (31 - (y & 31))) & 1 for x in range(128)])
        out = os.path.join(U.ROOT, 'out', U.BUILD, 'page')
        os.makedirs(out, exist_ok=True)
        open(os.path.join(out, name + '.png'), 'wb').write(png(rows))
        txt = '\n'.join(''.join('#' if p else '.' for p in r) for r in rows)
        open(os.path.join(out, name + '.txt'), 'w').write(txt + '\n')
        cells = [c for c in calls if c != 'level']
        assert calls.count('level') == 1 and [c[2] for c in cells] == [0x159, 0x15a, 0x15b], calls
        print(name, 'pixels set:', sum(map(sum, rows)), 'cells', cells, flush=True)
        return rows

    kick = bytearray()
    for c in range(128):
        a = int(127 * math.exp(-c / 30) * (0.6 + 0.4 * abs(math.sin(c / 3))))
        kick += struct.pack('bb', -a, a)
    K = lambda tune=64, play=3, samp=1, strt=0, ln=120, loop=0, lev=100: {0: tune << 8, 1: play << 8, 3: samp << 8, 4: strt << 8,
                                                                         5: ln << 8, 6: loop << 8, 7: lev << 8}
    loaded = [0x44575354, 5, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0]
    draw('01-whole', K(), loaded, outline=bytes(kick))
    draw('02-part-loop', K(play=2, strt=20, ln=60, loop=40, tune=71), loaded, outline=bytes(kick))
    draw('03-reverse', K(play=0, strt=10, ln=100, tune=52, lev=40, samp=1), loaded, outline=bytes(kick))
    draw('04-reverse-loop', {**K(play=1, strt=30, ln=60, loop=70, lev=127), 0: (57 << 8) + 128}, loaded, outline=bytes(kick))
    draw('05-key-held', K(), loaded, outline=bytes(kick), held=1)
    draw('06-locks', K(), loaded, outline=bytes(kick), lock=(0, 1, 3, 7))
    draw('07-loading', K(), [0x44575354, 2, 43 << 20, 100 << 20, 0, 0, 4, 0, 0, 0, 0, 0, 0, 0, 0, 0], outline=bytes(kick))
    draw('08-held', K(), [0x44575354, 7, 0, 0, 0, 0, 8, 0, 0, 0, 0, 0, 0, 0, 0, 0], outline=bytes(kick))
    draw('09-failed', K(), [0x44575354, 5, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0], outline=bytes(kick))
    draw('10-empty', K(samp=64), loaded, slot_used=False)
    draw('11-off', K(samp=0, tune=4), loaded)
    draw('12-no-store', K(), [0] * 16, outline=bytes(kick))
    # sample-machine 1.0: nothing to play, said on the page; the shortest part that plays says nothing
    if U.BUILD in ('SMD', 'SMDT'):
        text = lambda a: draw(a[0], a[1], loaded, outline=bytes(kick), frames=a[2])
        text(('13-len-0', K(ln=0), 11244))
        text(('14-strt-end', K(strt=120), 11244))
        text(('15-one-frame', {**K(), 5: 5}, 11244))         # 5/256 of a 120th of 11,244 frames: 1.8
        text(('16-three-frames', {**K(), 5: 8}, 11244))      # 2.9: it plays
        text(('17-long-short', {**K(), 5: 1}, 14318592))     # 466 frames of the owner's long sample: it plays


if __name__ == '__main__':
    main()
