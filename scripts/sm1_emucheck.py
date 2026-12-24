#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""SM1 (notes/SMP1-sample-machine-plan.md, step 3): read what a key script left in the ColdFire emulator
(scripts/pack-emu.sh SM1 run t63b_live scripts/SCRIPT.script): each track's sound type byte (the working sounds,
0x4210d0c0 + 0x48b t, byte 0xde), the machine type words of the frame sent to the DSP (0x80005e60, big-endian 16-bit
words, word 0x94 + 2 v for voice slot v) and the row word 2 of each slot (0xde + 0x92 v: WaveTone's TBL1, the
SAMPLE voice's sample choice), against the warm snapshot.

    venv/bin/python scripts/sm1_emucheck.py SCRIPT [NAME]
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
FRAME, FLEN = 0x80005e60, 0xa80


def state(m):
    fr = struct.unpack('>%dH' % (FLEN // 2), m.read(FRAME, FLEN))
    return {'sound_types': [m.read(SOUNDS + SOUND_SIZE * t + SOUND_TYPE, 1)[0] for t in range(16)],
            'frame_types': [fr[(0x94 + 2 * v) // 2] for v in range(16)],
            'frame_row_word2': [fr[(0xde + 0x92 * v) // 2] for v in range(16)],
            'frame_cmd': fr[0]}


def main():
    script = sys.argv[1]
    name = sys.argv[2] if len(sys.argv) > 2 else 'SM1'
    emu = os.path.join(ROOT, 'out', name, 'emu')
    res = {'warm': state(S.Mem(os.path.join(emu, 'warm800M.snap'))),
           'end': state(S.Mem(os.path.join(emu, script, 'end.snap')))}
    for k in ('warm', 'end'):
        print(k, json.dumps(res[k]))
    json.dump(res, open(os.path.join(emu, script, 'emucheck.json'), 'w'), indent=1)


if __name__ == '__main__':
    main()
