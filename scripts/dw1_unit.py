#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""DW1 (notes/WOW01): delay-wow's dw_frame called directly in digikit's emulator (Unicorn, ColdFire), from DW1's warm
snapshot, as the frame handler calls it after the FX smoother: before each call the smoothed TIME word (row 16 k 32)
is set to the kit's value, as the smoother would leave it; after it, the word dw_frame left is what the frame would
carry. Six seconds of frames (9,000) per case. Writes the TIME words per frame to out/DW1/dw1_unit.json, for
scripts/dw1_pitch.py to play through Elektron's delay in sharcvm.

  cd vendor/digikit
  DT2_SYX=../../out/DW1/DW1.syx DT2_SECTIONS=../../out/DW1/emu/sections uv run python ../../scripts/dw1_unit.py \
      ../../out/DW1/emu/warm800M.snap ../../out/DW1/build/DW1-main.syx.map.json ../../out/DW1/dw1_unit.json
"""
import json
import os
import struct
import sys

sys.path.insert(0, os.environ.get('DIGIKIT', os.getcwd()))

from unicorn import m68k_const as K  # noqa: E402

from emu.longrun import build  # noqa: E402

SMOOTH16 = 0x800068e4 + 0xcc2
TEMPO = 0x80005e60 + 0xd8
SENT = 0x47ef0000
AREG = [getattr(K, 'UC_M68K_REG_A%d' % i) for i in range(8)]
DREG = [getattr(K, 'UC_M68K_REG_D%d' % i) for i in range(8)]
FRAMES = 9000


def main():
    snap, mapf, outf = sys.argv[1:4]
    mp = {k: int(v, 16) for k, v in json.load(open(mapf)).items() if isinstance(v, str) and v.startswith('0x')}
    m = build(snap, softfloat=True, bitmap=True, dsp=True, unblock=True, deferred_components=('timers',))[0]
    uc = m.uc
    rd16 = lambda a: struct.unpack('>h', bytes(uc.mem_read(a, 2)))[0]   # noqa: E731
    sp0 = uc.reg_read(AREG[7]) & ~3

    def run(wow, tempo_bpm, time_word=31 << 8):
        uc.mem_write(TEMPO, struct.pack('>H', int(tempo_bpm * 120)))
        uc.mem_write(SMOOTH16 + 2 * 40, struct.pack('>h', wow))
        others = {k: rd16(SMOOTH16 + 2 * k) for k in range(25, 70) if k not in (32,)}
        seq, regs_ok = [], True
        for _ in range(FRAMES):
            uc.mem_write(SMOOTH16 + 2 * 32, struct.pack('>h', time_word))
            uc.mem_write(sp0 - 4, struct.pack('>I', SENT))
            uc.reg_write(AREG[7], sp0 - 4)
            for r in DREG[2:]:
                uc.reg_write(r, 0x5a5a5a5a)
            uc.emu_start(mp['dw_frame'], SENT, count=5000)
            regs_ok &= all(uc.reg_read(r) == 0x5a5a5a5a for r in DREG[2:]) and uc.reg_read(AREG[7]) == sp0
            seq.append(rd16(SMOOTH16 + 2 * 32))
        same_others = all(rd16(SMOOTH16 + 2 * k) == v for k, v in others.items())
        d = [w - time_word for w in seq]
        return {'wow_word': wow, 'bpm': tempo_bpm, 'time_word': time_word, 'min_offset': min(d),
                'max_offset': max(d), 'regs_ok': regs_ok, 'other_words_untouched': same_others, 'words': seq}

    cases = [run(0x0000, 120), run(0x0100, 120), run(0x4000, 120), run(0x7f00, 120), run(0x7f00, 81),
             run(0x7f00, 160, time_word=5 << 8)]
    ok = (cases[0]['min_offset'] == cases[0]['max_offset'] == 0 and cases[1]['min_offset'] == cases[1]['max_offset'] == 0
          and all(c['regs_ok'] and c['other_words_untouched'] for c in cases))
    for c in cases:
        print('WOW word %04x at %3d BPM, TIME %04x: offsets %d..%d words, registers kept %s, other FX words untouched %s'
              % (c['wow_word'], c['bpm'], c['time_word'], c['min_offset'], c['max_offset'], c['regs_ok'],
                 c['other_words_untouched']))
    json.dump({'ok': ok, 'frames': FRAMES, 'cases': cases}, open(outf, 'w'))
    print('WOW 0 and 1 leave TIME as it is: %s' % ok)


if __name__ == '__main__':
    main()
