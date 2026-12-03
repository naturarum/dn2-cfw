#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""SF1 (notes/SF01 stage 3): read what scripts/sf1-knob.script left in the ColdFire emulator (scripts/pack-emu.sh NAME run
t63b_live scripts/sf1-knob.script): filter-spread's state, page 13's record (FLTR 2) and row 0x3d's display entry, the
SPRD word (k 80, row word 55) of every voice row of the frame sent to the DSP (0x80005e60, big-endian 16-bit words),
every other frame word that changed against the warm snapshot (grouped by voice row), and k 80 in the parameter
mirror's voice rows (this emulator runs no DSP: the frame may stay as it was).

    venv/bin/python scripts/sf1_emucheck.py NAME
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

FRAME, FLEN = 0x80005e60, 0xa80
ROW0, RSTRIDE, RWORDS = 0xda, 0x92, 73
MIRROR, MSTRIDE = 0x80003b12, 0xca


def frame(m):
    return struct.unpack('>%dH' % (FLEN // 2), m.read(FRAME, FLEN))


def where(off):
    if ROW0 <= off < ROW0 + 16 * RSTRIDE:
        v, w = divmod(off - ROW0, RSTRIDE)
        return 'row %d word %d (k %d)' % (v, w // 2, w // 2 + 25)
    return 'word 0x%x' % off


def main():
    name = sys.argv[1] if len(sys.argv) > 1 else 'SF1M'
    emu = os.path.join(ROOT, 'out', name, 'emu')
    run = os.path.join(emu, 'sf1-knob')
    mp = json.load(open(os.path.join(ROOT, 'out', name, 'build', name + '-main.syx.map.json')))
    w, e = S.Mem(os.path.join(emu, 'warm800M.snap')), S.Mem(os.path.join(run, 'end.snap'))
    res = {'fsp_state': e.s32(int(mp['fsp_state'], 16)), 'fsp_ticks': e.s32(int(mp['fsp_ticks'], 16))}
    _, _, rows, lev = S.page_rec(e, 13)
    res['page13'] = ['%x' % r for r in rows] + ['level %x' % lev]
    d = S.DISP + S.XROW * 0x3d
    dw = S.DISP + S.XROW * 0x48
    res['disp_3d_eq_vol_1_8'] = [e.u32(d + 4 * i) for i in range(1, 9)] == [e.u32(dw + 4 * i) for i in range(1, 9)]
    res['disp_3d_flags'] = e.u32(d)
    res['row_3d_names'] = S.row_names(e, 0x3d)
    # the parameter mirror's 16 voice rows (101 words each from 0x80003b12, k 0..100): k 80 is SPRD
    res['mirror_k80_end'] = [e.s16(MIRROR + MSTRIDE * v + 2 * 80) for v in range(16)]
    fw, fe = frame(w), frame(e)
    res['sprd_words_end'] = [fe[(ROW0 + RSTRIDE * v) // 2 + 55] for v in range(16)]
    res['sprd_words_warm'] = [fw[(ROW0 + RSTRIDE * v) // 2 + 55] for v in range(16)]
    owners = [fe[0xa5a // 2 + r] for r in range(16)]
    res['owners_end'] = owners
    ch = [(2 * i, a, b) for i, (a, b) in enumerate(zip(fw, fe)) if a != b]
    res['frame_changed'] = ['%s: %04x -> %04x' % (where(o), a, b) for o, a, b in ch]
    tj = os.path.join(run, 't63b.json')
    if os.path.exists(tj):
        t = json.load(open(tj))
        res['texts_last'] = [x[3] for x in t.get('texts', [])][:60] if isinstance(t, dict) else None
    print(json.dumps(res, indent=1))
    json.dump(res, open(os.path.join(run, 'sf1_emucheck.json'), 'w'), indent=1)


if __name__ == '__main__':
    main()
