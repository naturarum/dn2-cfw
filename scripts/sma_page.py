#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""SMA: sample-machine 0.3's page 2 drawn in the emulator: smp2_draw from the linked image, called with a 128x64
Bitmap of our own, stock's own PIXEL, HLINE, VLINE, FILLRECT, TEXTF and page dots running from the image, and a
stand-in for the routine that gives a knob's shown value. Pictures into out/SMA/page2/ (PNG, 4x).

  cd vendor/digikit
  DT2_SYX=../../out/SM2/SM2.syx DT2_SECTIONS=../../out/SM2/emu/sections uv run python ../../scripts/sma_page.py
"""
import math
import os
import struct
import sys
import zlib

os.environ['SM_UNIT_BUILD'] = os.environ.get('SM_UNIT_BUILD', 'SMA')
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
    vals = {}

    def shown(u, addr, size, data):
        sp = u.reg_read(U.A7)
        row = struct.unpack('>I', bytes(u.mem_read(sp + 8, 4)))[0]
        lk = struct.unpack('>I', bytes(u.mem_read(sp + 12, 4)))[0]
        u.mem_write(lk, b'\0')
        u.reg_write(U.DREG[0], vals.get(ROWS.get(row, -1), 0) & 0xffffffff)
    uc.mem_write(SHOWN, b'\x4e\x75')
    uc.hook_add(UC_HOOK_CODE, shown, begin=SHOWN, end=SHOWN)

    def draw(name, knobs, stb, slot_used=True, outline=None):
        uc.mem_write(BMP, struct.pack('>6I', 0x402069c4, 128, 64, 2, PIX, MASK) + bytes(8))
        uc.mem_write(PIX, bytes(1024))
        uc.mem_write(MASK, bytes(1024))
        vals.clear()
        vals.update(knobs)
        uc.mem_write(STB, struct.pack('>16I', *stb))
        slot = (knobs.get(3, 0) + 128) >> 8
        if 1 <= slot <= 64:
            uc.mem_write(CAT + 64 + 48 * (slot - 1), struct.pack('>I', 1 if slot_used else 0))
            nm = b'KICK 808ISH'.ljust(16, b'\0')
            # the name in the DSP's directory copy (sample-machine reads it there)
            uc.mem_write(0x46800000, struct.pack('>HHHH', 0x5744, 0x3253, 64, 0))
            for i in range(8):
                w = nm[2 * i] | (nm[2 * i + 1] << 8)
                uc.mem_write(0x46800000 + 2 * (2 * (2 + 8 * (slot - 1) + 4) + i), struct.pack('>H', w if slot_used else 0))
            uc.mem_write(OUTL + 256 * (slot - 1), outline or bytes(256))
        cf.call('smp2_draw', VIEW, BMP, count=20_000_000)
        pix = bytes(uc.mem_read(PIX, 1024))
        rows = []
        for y in range(63, -1, -1):
            rows.append([(struct.unpack_from('>I', pix, 4 * (x * 2 + y // 32))[0] >> (31 - (y & 31))) & 1 for x in range(128)])
        out = os.path.join(U.ROOT, 'out', U.BUILD, 'page2')
        os.makedirs(out, exist_ok=True)
        open(os.path.join(out, name + '.png'), 'wb').write(png(rows))
        txt = '\n'.join(''.join('#' if p else '.' for p in r) for r in rows)
        open(os.path.join(out, name + '.txt'), 'w').write(txt + '\n')
        print(name, 'pixels set:', sum(map(sum, rows)), flush=True)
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
    draw('03-loading', K(), [0x44575354, 2, 43 << 20, 100 << 20, 0, 0, 4, 0, 0, 0, 0, 0, 0, 0, 0, 0], outline=bytes(kick))
    draw('04-held', K(), [0x44575354, 7, 0, 0, 0, 0, 8, 0, 0, 0, 0, 0, 0, 0, 0, 0], outline=bytes(kick))
    draw('05-failed', K(), [0x44575354, 5, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0], outline=bytes(kick))
    draw('06-empty', K(samp=7), loaded, slot_used=False)
    draw('07-off', K(samp=0), loaded)
    draw('08-no-store', K(), [0] * 16, outline=bytes(kick))


if __name__ == '__main__':
    main()
