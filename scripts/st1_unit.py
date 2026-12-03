#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""ST1: call stability-dn2's two routines directly in digikit's emulator (Unicorn, ColdFire), from ST1's warm
snapshot, with set inputs in spare RAM, and compare with what stock does.

  cd vendor/digikit
  DT2_SECTIONS=../../out/ST1/emu/sections uv run python ../../scripts/st1_unit.py \
      ../../out/ST1/emu/warm800M.snap ../../out/ST1/build/ST1-main.syx.map.json ../../out/ST1/st1_unit.json

sg_count (song guard): stored counts 0, 1, 5, 98, 99, 100, 101, 21503 (0x53ff, the damaged project on record),
0x7fff, -1, -32768; the live song's count must be the stored one for 0..99 and 0 otherwise; d0 = that value.

sl_copy (frame send): frames of 0, 1, 2, 3, 4, 5, 7, 8 and 1344 words (0xa80 bytes, the size every caller sends)
of distinct words; the buffer must hold 0x8001:word per entry and nothing past the last; on arrival at 0x400cfa8e
a1 = the buffer, a0 = the buffer + 4n, a3 = the frame + 2n, d0 = n, d1, a2, d3-d7, a4-a6 and sp as before. The
stock loop's 24 bytes (position-independent) are run from spare RAM on the same inputs for the same checks and for
the instruction counts.
"""
import json
import os
import struct
import sys

sys.path.insert(0, os.environ.get('DIGIKIT', os.getcwd()))

from unicorn import UC_HOOK_CODE
from unicorn import m68k_const as K

from emu.longrun import build

SCR = 0x47e80000                 # spare RAM in the mods' 1 MB pool (the link ends at 0x47e02f38)
STORED, LIVE = SCR, SCR + 0x2000
BUF, FRAME, STOCKLOOP, SENT = SCR + 0x10000, SCR + 0x20000, SCR + 0x30000, SCR + 0x30100
BACK = 0x400cfa8e
STOCK24 = bytes.fromhex('42822248e280b0826f0e30bc800152825888315bfffe60ee')
DREG = [getattr(K, 'UC_M68K_REG_D%d' % i) for i in range(8)]
AREG = [getattr(K, 'UC_M68K_REG_A%d' % i) for i in range(8)]


def main():
    snap, mapf, outf = sys.argv[1:4]
    mp = {k: int(v, 16) for k, v in json.load(open(mapf)).items() if isinstance(v, str) and v.startswith('0x')}
    m = build(snap, softfloat=True, bitmap=True, dsp=True, unblock=True, deferred_components=('timers',))[0]
    uc = m.uc
    rd = lambda a, n: bytes(uc.mem_read(a, n))          # noqa: E731
    sp0 = uc.reg_read(AREG[7]) & ~3
    count = [0]
    uc.hook_add(UC_HOOK_CODE, lambda *a: count.__setitem__(0, count[0] + 1))
    res = {'sg_count': [], 'sl_copy': [], 'ok': True}

    def regs():
        return [uc.reg_read(r) for r in DREG] + [uc.reg_read(r) for r in AREG]

    # --- song guard
    for c in (0, 1, 5, 98, 99, 100, 101, 21503, 0x7fff, -1, -32768):
        uc.mem_write(STORED + 2891, struct.pack('>h', c))
        uc.mem_write(LIVE + 3679, b'\xaa\xbb\xcc\xdd')
        uc.reg_write(AREG[3], STORED)
        uc.reg_write(AREG[2], LIVE)
        uc.reg_write(DREG[0], 0x12345678)
        uc.reg_write(AREG[7], sp0 - 4)
        uc.mem_write(sp0 - 4, struct.pack('>I', SENT))
        uc.emu_start(mp['sg_count'], SENT, count=100)
        live = struct.unpack('>i', rd(LIVE + 3679, 4))[0]
        want = c if 0 <= c <= 99 else 0
        ok = live == want and uc.reg_read(DREG[0]) == want and uc.reg_read(AREG[7]) == sp0
        res['sg_count'].append({'stored': c, 'live': live, 'want': want, 'ok': ok})
        res['ok'] &= ok

    # --- send loop: ours (via sl_copy, stops at 0x400cfa8e) and stock's 24 bytes (stops after them)
    uc.mem_write(STOCKLOOP, STOCK24)

    def run(entry, stop, n):
        words = [(0x1357 * i + 0x2468) & 0xffff for i in range(n)]
        uc.mem_write(FRAME, struct.pack('>%dH' % n, *words) + b'\xee' * 16)
        uc.mem_write(BUF, b'\x5a' * (4 * n + 16))
        init = {'d1': 0x11111111, 'd3': 0x33333333, 'd4': 0x44444444, 'd5': 0x55, 'd6': 0x66, 'd7': 0x77,
                'a2': 0x22222222, 'a4': 0x4444, 'a5': 0x5555, 'a6': 0x6666}
        for k, v in init.items():
            uc.reg_write((DREG if k[0] == 'd' else AREG)[int(k[1])], v)
        uc.reg_write(DREG[0], 2 * n)
        uc.reg_write(DREG[2], 0xdeadbeef)
        uc.reg_write(AREG[0], BUF)
        uc.reg_write(AREG[1], 0)
        uc.reg_write(AREG[3], FRAME)
        uc.reg_write(AREG[7], sp0)
        count[0] = 0
        uc.emu_start(entry, stop, count=200000)
        r = regs()
        got = rd(BUF, 4 * n + 16)
        want = b''.join(struct.pack('>HH', 0x8001, w) for w in words) + b'\x5a' * 16
        chk = {'buffer': got == want, 'pc': uc.reg_read(K.UC_M68K_REG_PC) == stop,
               'a1': r[9] == BUF, 'a0': r[8] == BUF + 4 * n, 'a3': r[11] == FRAME + 2 * n, 'd0': r[0] == n,
               'sp': r[15] == sp0}
        for k, v in init.items():
            chk[k] = r[(0 if k[0] == 'd' else 8) + int(k[1])] == v
        return chk, count[0] - 1, '%#x' % r[2]

    for n in (0, 1, 2, 3, 4, 5, 7, 8, 1344):
        ours, ni, d2 = run(mp['sl_copy'], BACK, n)
        stock, ns, d2s = run(STOCKLOOP, STOCKLOOP + 24, n)
        ok = all(ours.values()) and all(stock.values())
        res['sl_copy'].append({'words': n, 'ok': ok, 'ours': {k: v for k, v in ours.items() if not v} or 'all ok',
                               'stock': {k: v for k, v in stock.items() if not v} or 'all ok',
                               'instructions': {'ours': ni, 'stock': ns}, 'd2': {'ours': d2, 'stock': d2s}})
        res['ok'] &= ok
    # --- lfo-dejavu 0.3's dv_mode_b: d3 = WAVE, d7 = MODE (0 on WAVE >= 7) as 0.2; lane flags (a3 +0, +2)
    # cleared when the MODE it returns is FREE (0) or TRIG (1), kept otherwise
    res['dv_mode_b'] = []
    PAR, FL = SCR + 0x4000, SCR + 0x4100
    for wave in (0, 3, 6, 7, 12, 16):
        for mode in (0, 1, 2, 3, 4):
            uc.mem_write(PAR + 0x2a, struct.pack('>b', wave))
            uc.mem_write(PAR + 0x2e, struct.pack('>b', mode))
            uc.mem_write(FL, b'\x01\x77\x01\x77')
            uc.reg_write(AREG[4], PAR)
            uc.reg_write(AREG[3], FL)
            uc.reg_write(AREG[7], sp0 - 4)
            uc.mem_write(sp0 - 4, struct.pack('>I', SENT))
            uc.emu_start(mp['dv_mode_b'], SENT, count=100)
            d3, d7 = uc.reg_read(DREG[3]), uc.reg_read(DREG[7])
            w7 = mode if wave < 7 else 0
            fl = rd(FL, 4)
            wfl = b'\x00\x77\x00\x77' if w7 <= 1 else b'\x01\x77\x01\x77'
            ok = d3 == wave and d7 == w7 and fl == wfl and uc.reg_read(AREG[7]) == sp0
            res['dv_mode_b'].append({'wave': wave, 'mode': mode, 'd7': d7, 'flags': fl.hex(), 'ok': ok})
            res['ok'] &= ok
    print('dv_mode_b: %d of %d ok' % (sum(e['ok'] for e in res['dv_mode_b']), len(res['dv_mode_b'])))
    json.dump(res, open(outf, 'w'), indent=1)
    for e in res['sg_count']:
        print('sg_count %6d -> %3d %s' % (e['stored'], e['live'], 'ok' if e['ok'] else 'FAIL'))
    for e in res['sl_copy']:
        print('sl_copy %4d words: %s; instructions ours %d, stock %d' % (
            e['words'], 'ok' if e['ok'] else 'FAIL ours %s stock %s' % (e['ours'], e['stock']),
            e['instructions']['ours'], e['instructions']['stock']))
    print('ALL OK' if res['ok'] else 'FAIL')


if __name__ == '__main__':
    main()
