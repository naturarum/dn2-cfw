#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""SF1 (notes/SF01 stage 3): write vendor/elekloader/examples/filter-spread-dn2/mod.json, filter-spread-dn2 0.2, the
SPRD knob of the stereo Multimode filter, every site checked against the stock image first. Row 0x3d (sound slot
k 80, "Delay Time" of the amp group, on no page in stock, stored as id 86, sent in each voice's frame row word 55,
never read by the stock DSP): long name "Stereo Spread", group name "Filter" (the stock string FLTR rows use), knob
label "SPRD". The page cell (FLTR 2, knob B) is placed at run time by filter_spread.c.

    venv/bin/python scripts/sf1_make_mod.py [--list]
"""
import json
import os
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMAGE = os.path.join(ROOT, 'ele3_out', '02_type3.unpacked.bin')
OUT = os.path.join(ROOT, 'vendor', 'elekloader', 'examples', 'filter-spread-dn2', 'mod.json')
LOAD = 0x40000400
DESC, ROW = 0x401f83a4, 0x3c
LONG, GROUP, SHORT = 0x28, 0x2c, 0x30
SOUND_MAP = 0x401fd330          # sound slot k -> stored id (k 0..99, 32-bit)

img = open(IMAGE, 'rb').read()


def rd(a, n):
    return img[a - LOAD:a - LOAD + n]


def u32(a):
    return struct.unpack('>I', rd(a, 4))[0]


def cstr(a):
    return rd(a, 40).split(b'\0')[0].decode()


a = DESC + 0x3d * ROW
words = struct.unpack('>15I', rd(a, ROW))
want = (0xb, 80, 0, 0x7f00, 0, 0, 0xffffffff, 0xffffffff, 0x40, 0, 0x40210ab7, 0x40210a20, 0x40210dd1, 0x400e3030,
        0x40218a2a)
if words != want:
    raise SystemExit('row 0x3d is not stock: %s' % ' '.join('%08x' % w for w in words))
if (cstr(words[10]), cstr(words[11]), cstr(words[12])) != ('Delay Time', 'Amp', 'DEL'):
    raise SystemExit('row 0x3d: not the stock names')
wd = struct.unpack('>15I', rd(DESC + 0x35 * ROW, ROW))
if cstr(wd[11]) != 'Filter' or wd[0] != 0xd:
    raise SystemExit('row 0x35 (WDTH) is not the stock Filter row')
smap = struct.unpack('>100I', rd(SOUND_MAP, 400))
if smap[80] != 86 or smap.count(86) != 1:
    raise SystemExit('the sound map does not store k 80 alone as id 86')

sites = [
    {'addr': '0x%08x' % (a + LONG), 'stock': rd(a + LONG, 4).hex(), 'op': 'ptr', 'target': 'fsp_long',
     'note': 'row 0x3d +0x28 long name: "Delay Time" -> "Stereo Spread"'},
    {'addr': '0x%08x' % (a + GROUP), 'stock': rd(a + GROUP, 4).hex(), 'op': 'bytes', 'new': '%08x' % wd[11],
     'note': 'row 0x3d +0x2c group name: "Amp" -> "Filter" (the stock string of the FLTR rows)'},
    {'addr': '0x%08x' % (a + SHORT), 'stock': rd(a + SHORT, 4).hex(), 'op': 'ptr', 'target': 'fsp_short',
     'note': 'row 0x3d +0x30 knob label: "DEL" -> "SPRD"'},
    # 0.2 (DWK2): FLTR 2's draw (0x4006e7d4) asks for a knob picture for rows 44 + n, n <= 16, with bit n of 0x100c1
    {'addr': '0x4006e946', 'stock': '7010', 'op': 'bytes', 'new': '7011',
     'note': 'FLTR 2 draw: moveq #16 -> #17, the picture mask covers rows 44..61'},
    {'addr': '0x4006e95a', 'stock': '000100c1', 'op': 'bytes', 'new': '000300c1',
     'note': 'FLTR 2 draw: andi.l #0x100c1 -> #0x300c1, row 61 (0x3d, SPRD) gets its picture'},
]
for s_ in sites[3:]:
    if rd(int(s_['addr'], 16), len(s_['stock']) // 2).hex() != s_['stock']:
        raise SystemExit('not stock at %s' % s_['addr'])

strip = lambda ss: [{k: v for k, v in s.items() if k != 'note'} for s in ss]      # noqa: E731
mod = {
    'id': 'filter-spread',
    'version': '0.2',
    'title': 'Stereo filter SPRD knob (SF1)',
    'category': 'Examples',
    'license': 'GPL-2.0-or-later',
    'author': 'naturarum',
    'description': 'EXPERIMENT. For dn2-cfw\'s SF1 builds, whose DSP runs the MULTI-MODE filter in stereo: the second '
                   'filter page (FLTR 2) gets SPRD on knob B, "Stereo Spread", 0..127, default 0 (mono, as stock). '
                   'It is the hidden stock row "Delay Time" (sound slot 80), which Elektron\'s code already saves with '
                   'the sound, takes p-locks on and sends to the DSP per voice; the stock DSP never reads it. No MIDI '
                   'CC, no LFO destination. 0.2: its picture, the two channels\' peaks moving apart. On a stock DSP '
                   'the knob does nothing.',
    'device': 'digitone-mk2',
    'os': '1.12',
    'sources': ['filter_spread.c'],
    'subscribe': [{'event': 'ev_tick', 'fn': 'fsp_tick', 'order': 50}],
    'exports': ['fsp_state', 'fsp_ticks', 'fsp_gvalue', 'fsp_gx', 'fsp_gy', 'fsp_gflag', 'fsp_gcount'],
    'sites': strip(sites),
    'requires': ['core'],
}

if __name__ == '__main__':
    if '--list' in sys.argv:
        for s in sites:
            print(s['addr'], s['op'], s.get('target', s.get('new')), '-', s['note'])
        sys.exit(0)
    with open(OUT, 'w') as f:
        json.dump(mod, f, indent=1, ensure_ascii=False)
        f.write('\n')
    print('%s: %d sites' % (os.path.relpath(OUT, ROOT), len(sites)))
