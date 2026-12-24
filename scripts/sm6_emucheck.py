#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""SM6 (notes/SMP6-sample-page-and-one-build.md): read what scripts/sm6-page.script left in the ColdFire emulator
(scripts/pack-emu.sh SM6 run t63b_live scripts/sm6-page.script --ssi0-hz --ips 150e6): for every voice slot whose
frame type is 5, the eight words of SYN slots 25..32 in the raw row (0x80003b12 + 0xca v + 2 k), in the smoothed row
(0x800068e4 + 2 (17 + 101 v + k)) and in the frame sent to the DSP (0x80005e60 + 0xda + 0x92 v + 2 i), and each
track's sound type. sample-store 0.4 writes the frame's words from the raw row: frame == raw is its check.

    venv/bin/python scripts/sm6_emucheck.py [SCRIPT] [NAME]
"""
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import t61_snap_tables as S  # noqa: E402

SOUNDS, SOUND_SIZE, SOUND_TYPE = 0x4210d0c0, 0x48b, 0xde
FRAME, FLEN, RAW, OUT = 0x80005e60, 0xa80, 0x80003b12, 0x800068e4
KNOBS = ['TUNE', 'PLAY', '-', 'SAMP', 'STRT', 'LEN', 'LOOP', 'LEV']


def state(m):
    fr = struct.unpack('>%dH' % (FLEN // 2), m.read(FRAME, FLEN))
    types = [fr[(0x94 + 2 * v) // 2] for v in range(16)]
    rows = {}
    for v in range(16):
        if types[v] == 5:
            raw = struct.unpack('>8H', m.read(RAW + 0xca * v + 50, 16))
            out = struct.unpack('>8H', m.read(OUT + 2 * (17 + 101 * v + 25), 16))
            frm = fr[(0xda + 0x92 * v) // 2:(0xda + 0x92 * v) // 2 + 8]
            rows[v] = dict(raw=['%.2f' % (x / 256) for x in raw], smoothed=['%.2f' % (x / 256) for x in out],
                           frame=['%.2f' % (x / 256) for x in frm], frame_is_raw=list(frm) == list(raw))
    return {'sound_types': [m.read(SOUNDS + SOUND_SIZE * t + SOUND_TYPE, 1)[0] for t in range(16)],
            'frame_types': types, 'trig_mask': '%#06x' % fr[0x22 // 2], 'rows': rows}


def main():
    script = sys.argv[1] if len(sys.argv) > 1 else 'sm6-page'
    name = sys.argv[2] if len(sys.argv) > 2 else 'SM6'
    emu = os.path.join(ROOT, 'out', name, 'emu')
    res = state(S.Mem(os.path.join(emu, script, 'end.snap')))
    print('knobs   ', KNOBS)
    print(json.dumps({k: v for k, v in res.items() if k != 'rows'}))
    for v, r in res['rows'].items():
        for k in ('raw', 'smoothed', 'frame'):
            print('slot %2d %-8s %s' % (v, k, r[k]))
        print('slot %2d frame is raw: %s' % (v, r['frame_is_raw']))
    json.dump(res, open(os.path.join(emu, script, 'emucheck.json'), 'w'), indent=1)


if __name__ == '__main__':
    main()
