#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""PT1: call arp-modes 0.4's am_ofs (ARP OFS IN SCALE) directly in digikit's emulator (Unicorn, ColdFire), from PT1's
warm snapshot, against a rule written here in Python from the firmware's scale table (0x4020e358, 35 rows of 8 s32,
-1 after the last note).

  cd vendor/digikit
  DT2_SYX=../../out/PT1/PT1.syx DT2_SECTIONS=../../out/PT1/emu/sections uv run python ../../scripts/pt1_unit.py \
      ../../out/PT1/emu/warm800M.snap ../../out/PT1/build/PT1-main.syx.map.json ../../out/PT1/pt1_unit.json

A fake playing pattern in spare RAM (the sequencer's pointer 0x42c5b9a0 pointed at it): the pattern's SCALE/MODE/ROOT
at + 0x1dd40 + 0x1d/0x1e/0x1f, the per-track bits at + 0x1dd40 + 0x21 (bit 0 MODE, 1 ROOT, 2 SCALE from the track),
track t's at + 0x6a5 t + 0x492/0x493/0x494. Digiwerk's settings bytes 0x405ce940: 'D' 'W' 1 flags.
"""
import json
import os
import struct
import sys

sys.path.insert(0, os.environ.get('DIGIKIT', os.getcwd()))

from unicorn import m68k_const as K  # noqa: E402

from emu.longrun import build  # noqa: E402

PLAYING, SCALE_TAB, ARPST, DW = 0x42c5b9a0, 0x4020e358, 0x405994a8, 0x405ce940
PAT, SENT = 0x47e80000, 0x47ef0000
DREG = [getattr(K, 'UC_M68K_REG_D%d' % i) for i in range(8)]
AREG = [getattr(K, 'UC_M68K_REG_A%d' % i) for i in range(8)]


def main():
    snap, mapf, outf = sys.argv[1:4]
    mp = {k: int(v, 16) for k, v in json.load(open(mapf)).items() if isinstance(v, str) and v.startswith('0x')}
    m = build(snap, softfloat=True, bitmap=True, dsp=True, unblock=True, deferred_components=('timers',))[0]
    uc = m.uc
    rd = lambda a, n: bytes(uc.mem_read(a, n))          # noqa: E731
    sp0 = uc.reg_read(AREG[7]) & ~3
    tab = [struct.unpack('>8i', rd(SCALE_TAB + 32 * s, 32)) for s in range(35)]

    def cls_of(sc, md):
        if sc < 0 or sc > 34 or md == 5:
            return None
        m_ = 0
        for n in tab[sc]:
            if n < 0:
                break
            m_ |= 1 << (n % 12)
        return m_ or None

    def ref(note, oct12, ofs, sc, rt, md, on):
        stock = note + oct12 + ofs
        cls = cls_of(sc, md)
        if not on or not ofs or cls is None:
            return stock
        rt %= 12
        has = lambda x: (cls >> ((x - rt) % 12)) & 1   # noqa: E731
        n = note
        if not has(n):
            for k in range(1, 12):
                if has(n - k):
                    n -= k
                    break
                if has(n + k):
                    n += k
                    break
        step = 1 if ofs > 0 else -1
        for _ in range(abs(ofs)):
            n += step
            while not has(n):
                n += step
        return n + oct12

    def setup(t, sc, rt, md, per_track, on):
        uc.mem_write(PAT, bytes(0x1dd40 + 0x40))
        hd = PAT + 0x1dd40
        if per_track:
            uc.mem_write(hd + 0x21, bytes([7]))
            tr = PAT + 0x6a5 * t
            uc.mem_write(tr + 0x492, struct.pack('bbb', sc, md, rt))
            uc.mem_write(hd + 0x1d, struct.pack('bbb', 3, 0, 5))      # a different pattern scale, to be ignored
        else:
            uc.mem_write(hd + 0x1d, struct.pack('bbb', sc, md, rt))
        uc.mem_write(PLAYING, struct.pack('>I', PAT))
        uc.mem_write(DW, b'DW\x01' + bytes([1 if on else 0]))

    def call(note, oct12, ofs, t):
        uc.mem_write(sp0 - 20, struct.pack('>Iiiii', SENT, note, oct12, ofs, ARPST + 40 * t))
        uc.reg_write(AREG[7], sp0 - 20)
        for r in DREG[2:]:
            uc.reg_write(r, 0x5a5a5a5a)
        uc.emu_start(mp['am_ofs'], SENT, count=20000)
        ok_regs = all(uc.reg_read(r) == 0x5a5a5a5a for r in DREG[2:]) and uc.reg_read(AREG[7]) == sp0 - 16
        return struct.unpack('>i', struct.pack('>I', uc.reg_read(DREG[0])))[0], ok_regs

    res = {'cases': 0, 'fail': [], 'regs_ok': True}
    for (t, per_track) in ((0, False), (5, True)):
        for sc in (-1, 0, 1, 2, 7, 12, 20, 34):
            for md in (0, 5):
                for rt in (0, 2, 9, 11):
                    for on in (False, True):
                        setup(t, sc, rt, md, per_track, on)
                        for note in range(46, 75, 3):
                            for ofs in (-9, -7, -3, -1, 0, 1, 2, 4, 7, 12):
                                for oct12 in (0, 24):
                                    got, regs = call(note, oct12, ofs, t)
                                    want = ref(note, oct12, ofs, sc, rt, md, on)
                                    res['cases'] += 1
                                    res['regs_ok'] &= regs
                                    if got != want and len(res['fail']) < 30:
                                        res['fail'].append([t, sc, md, rt, on, note, ofs, oct12, got, want])
    # unset 'D' 'W' (a unit's flash before Digiwerk wrote it): the flag reads OFF even with flags 0xff
    setup(0, 0, 0, 0, False, True)
    uc.mem_write(DW, b'\xff\xff\xff\xff')
    got, _ = call(52, 0, 2, 0)
    res['no_marker_is_off'] = got == 54
    # C major check by hand (if row 0 is a major scale): E (52) + 2 -> G (55)
    res['scale0'] = [n for n in tab[0] if n >= 0]
    ok = not res['fail'] and res['regs_ok'] and res['no_marker_is_off']
    res['ok'] = ok
    json.dump(res, open(outf, 'w'), indent=1)
    print('am_ofs: %d cases, %d failures, registers kept: %s, no marker = off: %s; scale row 0 = %s' % (
        res['cases'], len(res['fail']), res['regs_ok'], res['no_marker_is_off'], res['scale0']))
    for f in res['fail'][:10]:
        print('  FAIL t sc md rt on note ofs oct12 got want:', f)
    print('ALL OK' if ok else 'FAIL')


if __name__ == '__main__':
    main()
