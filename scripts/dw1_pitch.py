#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""DW1 (notes/WOW01): play the TIME words delay-wow's dw_frame produced in the emulator (out/DW1/dw1_unit.json,
scripts/dw1_unit.py) through Elektron's delay in sharcvm, one word per 32-sample block as the frame carries them, with a
steady 1 kHz tone (FDBK 0, wet), and measure the echo's pitch wobble; also a musical render per WOW for listening.

    venv/bin/python scripts/dw1_pitch.py
"""
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools' / 'sharcvm'))
sys.path.insert(0, str(ROOT / 'scripts'))
sys.dont_write_bytecode = True
from fx import FxRunner, write_wav, SR, BLOCK  # noqa: E402
import stockmap  # noqa: E402
import wow_study as W  # noqa: E402

OUT = ROOT / 'out' / 'DW1'


def render(x, words, bpm, fdbk):
    fx = FxRunner('delay', bpm=bpm)
    fx.set_params(**stockmap.params('delay', dict(TIME=words[0] / 256, X=0, WID=64, FDBK=fdbk, HPF=0, LPF=127)))
    z = [0.0] * BLOCK
    for _ in range(int(1.5 * SR) // BLOCK):
        fx.block(z, z)
    oL, oR = [], []
    for j, i in enumerate(range(0, len(x) // BLOCK * BLOCK, BLOCK)):
        fx.set_params(TIME=stockmap.scale(words[min(j, len(words) - 1)] / 256))
        a, b = fx.block(x[i:i + BLOCK], x[i:i + BLOCK])
        oL += a
        oR += b
    return oL, oR


def main():
    d = json.load(open(OUT / 'dw1_unit.json'))
    res = []
    for c in d['cases']:
        words, bpm = c['words'], c['bpm']
        secs = len(words) * BLOCK / SR
        f0 = 1000.0
        x = [0.3 * math.sin(2 * math.pi * f0 * i / SR) for i in range(int(secs * SR))]
        L, _ = render(x, words, bpm, fdbk=0)
        echo = (c['time_word'] / 256 + 1) * 90000 / bpm + 24
        tr = W.zero_cross_pitch(L, f0, echo / SR + 0.6, secs - 0.1)
        dev = [v for _, v in tr]
        pk = max(abs(v) for v in dev) if dev else 0.0
        r = {'wow_word': c['wow_word'], 'bpm': bpm, 'time_word': c['time_word'], 'peak_pitch_pct': round(100 * pk, 3)}
        res.append(r)
        print('WOW %3d at %3d BPM (TIME %d): peak pitch %.3f %%' % (c['wow_word'] >> 8, bpm, c['time_word'] >> 8,
                                                                    r['peak_pitch_pct']))
        if c['bpm'] == 120 and c['time_word'] == 31 << 8 and c['wow_word'] in (0x0100, 0x4000, 0x7f00):
            m = W.plucks(secs)
            mL, mR = render(m, words, bpm, fdbk=40)
            g = 100 / 127.0
            write_wav(str(OUT / ('wow%03d.wav' % (c['wow_word'] >> 8))), [a + g * b for a, b in zip(m, mL)],
                      [a + g * b for a, b in zip(m, mR)])
    json.dump(res, open(OUT / 'dw1_pitch.json', 'w'), indent=1)


if __name__ == '__main__':
    main()
