#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""WOW01: can the main processor alone put wow and flutter on Elektron's own delay? (the owner's idea, 2026-12-03)

The ColdFire sends the delay's TIME as a frame word (knob << 8, a fractional low byte allowed), once per 32-sample
block; the DSP glides its read point to a new TIME (a tape-like pitch bend, T3.11). So a mod could add a slow wave to
the TIME word every frame, at no DSP cost. This renders Elektron's delay in sharcvm (tools/sharcvm/fx.py) with TIME
changed every block as such a mod would (the word quantised to 1/256 of a knob step, as the frame carries it), and
measures what comes out:

  1. a steady 1 kHz tone, FDBK 0 (one echo, wet only): the echo's instantaneous pitch from zero crossings, against the
     pitch the wobble asks for (peak deviation, and the residue: steps or zipper the glide leaves);
  2. plucked notes and chords with FDBK 40 (several echoes), as WAVs to listen to: dry TIME, wow, wow + flutter.

    venv/bin/python scripts/wow_study.py [--quick]

Outputs: out/WOW01/*.wav (48 kHz, 24-bit, wet + dry mixed as the FX send would at VOL 100) and out/WOW01/wow.json.
"""
import json
import math
import os
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools' / 'sharcvm'))
sys.dont_write_bytecode = True
from fx import FxRunner, write_wav, SR, BLOCK  # noqa: E402
import stockmap  # noqa: E402

OUT = ROOT / 'out' / 'WOW01'
BPM = 120.0
T0 = 31                         # TIME knob 31 (screen 32): (31 + 1) * 90000 / 120 + 24 = 24,024 samples, 0.5 s
STEP = 90000.0 / BPM            # samples per knob step of TIME


def time_word(knob):
    """The frame word a mod would send for a fractional TIME: knob << 8, rounded to the word."""
    return max(0, min(127 * 256 + 255, int(round(knob * 256)))) / 256.0


class Wobble:
    """A wow (sine, rate fw, peak pitch deviation pw) + flutter (sine, ff, pf) + a slow random drift, as delay
    samples -> knob steps. Pitch deviation p at rate f needs a delay swing of p * SR / (2 pi f) samples."""

    def __init__(self, pw=0.0, fw=0.55, pf=0.0, ff=8.0, drift=0.0, seed=3):
        self.pw, self.fw, self.pf, self.ff, self.drift = pw, fw, pf, ff, drift
        self.rng = random.Random(seed)
        self.d, self.dv = 0.0, 0.0

    def knobs(self, t):
        s = 0.0
        if self.pw:
            s += self.pw * SR / (2 * math.pi * self.fw) * math.sin(2 * math.pi * self.fw * t)
        if self.pf:
            s += self.pf * SR / (2 * math.pi * self.ff) * math.sin(2 * math.pi * self.ff * t)
        if self.drift:
            # a slow random walk (about 0.2 Hz), its pitch effect about `drift`
            self.dv += (self.rng.random() - 0.5) * 0.02
            self.dv *= 0.995
            self.d += self.dv * self.drift * SR / (2 * math.pi * 0.2) * 0.05
            self.d *= 0.9995
            s += self.d
        return s / STEP

    def pitch(self, t):
        """the pitch deviation (fraction) the wave asks for: -d(delay)/dt / SR"""
        p = 0.0
        if self.pw:
            p -= self.pw * math.cos(2 * math.pi * self.fw * t)
        if self.pf:
            p -= self.pf * math.cos(2 * math.pi * self.ff * t)
        return p


def render(inp_l, inp_r, wob, fdbk, preroll=1.5, quantise=True):
    fx = FxRunner('delay', bpm=BPM)
    p = stockmap.params('delay', dict(TIME=T0, X=0, WID=64, FDBK=fdbk, HPF=0, LPF=127))
    fx.set_params(**p)
    z = [0.0] * BLOCK
    for _ in range(int(preroll * SR) // BLOCK):
        fx.block(z, z)
    n = len(inp_l) // BLOCK * BLOCK
    oL, oR = [], []
    for i in range(0, n, BLOCK):
        t = i / SR
        k = T0 + (wob.knobs(t) if wob else 0.0)
        fx.set_params(TIME=stockmap.scale(time_word(k) if quantise else k))
        a, b = fx.block(inp_l[i:i + BLOCK], inp_r[i:i + BLOCK])
        oL += a
        oR += b
    return oL, oR


def zero_cross_pitch(x, f0, t_from, t_to, win=0.02):
    """the instantaneous frequency (as a fraction off f0) from upward zero crossings, linearly interpolated,
    averaged over `win`-second windows from t_from to t_to: [(t, deviation)]"""
    zc = []
    a, b = int(t_from * SR), int(t_to * SR)
    for i in range(a + 1, b):
        if x[i - 1] < 0 <= x[i]:
            zc.append(i - 1 + (-x[i - 1]) / (x[i] - x[i - 1]))
    out = []
    j = 0
    t = t_from
    while t + win <= t_to:
        lo, hi = t * SR, (t + win) * SR
        pts = [z for z in zc if lo <= z < hi]
        if len(pts) > 3:
            per = (pts[-1] - pts[0]) / (len(pts) - 1)
            out.append((t + win / 2, SR / per / f0 - 1.0))
        t += win
        j += 1
    return out


def tone_case(name, wob, seconds, quantise=True):
    f0 = 1000.0
    n = int(seconds * SR)
    x = [0.3 * math.sin(2 * math.pi * f0 * i / SR) for i in range(n)]
    L, _ = render(x, x, wob, fdbk=0, quantise=quantise)
    echo = T0 * STEP + STEP + 24          # the echo's delay in samples, at rest
    t_from = echo / SR + 0.6
    tr = zero_cross_pitch(L, f0, t_from, seconds - 0.1)
    # TIME moves the read point: the pitch asked for at time t is the wave's at t, seen through the glide's lag (fitted)
    got = [d for _, d in tr]
    best = None
    for lag_ms in range(0, 400, 5):
        w_ = [wob.pitch(t - lag_ms / 1000.0) if wob else 0.0 for t, _ in tr]
        e_ = math.sqrt(sum((g - v) ** 2 for g, v in zip(got, w_)) / max(1, len(got)))
        if best is None or e_ < best[0]:
            best = (e_, lag_ms, w_)
    rms_err, lag, w = best
    peak_got = max(abs(g) for g in got) if got else 0.0
    peak_want = max(abs(v) for v in w) if w else 0.0
    res = {'case': name, 'peak_pitch_got_pct': round(100 * peak_got, 4), 'peak_pitch_asked_pct': round(100 * peak_want, 4),
           'residue_rms_pct': round(100 * rms_err, 4), 'lag_ms': lag, 'windows': len(tr)}
    print('%-28s asked %.3f %%  got %.3f %%  residue rms %.4f %%  lag %d ms' % (
        name, res['peak_pitch_asked_pct'], res['peak_pitch_got_pct'], res['residue_rms_pct'], lag))
    write_wav(str(OUT / ('tone_%s.wav' % name)), L, L)
    return res


def plucks(seconds, seed=1):
    """a short phrase: plucked notes and a chord, L = R"""
    rnd = random.Random(seed)
    n = int(seconds * SR)
    x = [0.0] * n
    notes = [(0.0, 220.0), (0.5, 277.2), (1.0, 329.6), (1.5, 440.0), (2.25, 220.0), (2.25, 277.2), (2.25, 329.6)]
    for t0, f in notes:
        i0 = int(t0 * SR)
        for k in range(int(1.2 * SR)):
            if i0 + k >= n:
                break
            t = k / SR
            env = math.exp(-t * 3.5) * min(1.0, t * 300)
            x[i0 + k] += 0.18 * env * (math.sin(2 * math.pi * f * t) + 0.35 * math.sin(4 * math.pi * f * t)
                                       + 0.15 * math.sin(6 * math.pi * f * t + rnd.random()))
    return x


def music_case(name, wob, seconds):
    x = plucks(seconds)
    L, R = render(x, x, wob, fdbk=40)
    g = 100 / 127.0
    write_wav(str(OUT / ('music_%s.wav' % name)), [a + g * b for a, b in zip(x, L)], [a + g * b for a, b in zip(x, R)])
    print('wrote music_%s.wav' % name)


def main():
    quick = '--quick' in sys.argv
    os.makedirs(OUT, exist_ok=True)
    secs = 4.0 if quick else 6.0
    res = {'bpm': BPM, 'time_knob': T0, 'samples_per_knob_step': STEP, 'word_step_samples': STEP / 256, 'tone': []}
    res['tone'].append(tone_case('none', None, secs))
    res['tone'].append(tone_case('wow0.25_0.55Hz', Wobble(pw=0.0025), secs))
    res['tone'].append(tone_case('wow0.5_0.55Hz', Wobble(pw=0.005), secs))
    res['tone'].append(tone_case('wow1.0_0.55Hz', Wobble(pw=0.01), secs))
    res['tone'].append(tone_case('wow0.5_unquantised', Wobble(pw=0.005), secs, quantise=False))
    res['tone'].append(tone_case('flutter0.1_8Hz', Wobble(pf=0.001), secs))
    res['tone'].append(tone_case('flutter0.2_8Hz', Wobble(pf=0.002), secs))
    if not quick:
        ms = 4.5
        music_case('dry_time', None, ms)
        music_case('wow0.5', Wobble(pw=0.005, drift=0.002), ms)
        music_case('wow0.5_flutter0.1', Wobble(pw=0.005, pf=0.001, drift=0.002), ms)
        music_case('wow1.5_worn', Wobble(pw=0.015, fw=0.4, pf=0.002, drift=0.004), ms)
    json.dump(res, open(OUT / 'wow.json', 'w'), indent=1)


if __name__ == '__main__':
    main()
