#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""How SAMPLER loops a single cycle, and what it plays at LEN 0 (notes/SMP16 section 13): the engine's bit-exact model
(tools/dspsplice/verify_smp4.py) as it is in DW07 and DW08, against a repaired one, as it was first tried. The engine's own repair is recipe RC8A (verify_smp4's model with SMP_CYCLE=1; verify_cycle.py), which also
rounds to the nearest frame.

    uv run --no-project --python venv/bin/python --with numpy --with unicorn python scripts/smp_cycles.py
"""
import math
import os
import sys
os.environ['SMP_DIR1K'] = '1'
sys.path.insert(0, 'tools/dspsplice')
import numpy as np
import verify_smp4 as V
f32 = V.f32
def pool(frames, rate): return V.pool_bytes([(frames, rate, 'X')])
def knobs(play, strt=0., length=120., loop=0.):
    k = V.K(play=play, strt=strt, length=length, loop=loop); k[3] = 1 << 8
    return k
def play(frames, note, k, blocks, rate=1.0):
    m = V.Model(pool(frames, rate)); out = []
    for b in range(blocks): out += m.block(note << 8, k, b == 0)
    return np.array(out), m
def pitch(x, near):
    x = x[2048:]; w = np.blackman(len(x)); n = 1 << 21
    X = np.abs(np.fft.rfft(x * w, n)); f = np.arange(len(X)) * 48000 / n
    s = (f > near * .93) & (f < near * 1.07); return f[s][np.argmax(X[s])]
def clean(x, f):
    """what is not a harmonic of the wave's own pitch's first partial, against it, dB"""
    t = np.arange(len(x)) / 48000; A = np.stack([np.cos(2*np.pi*f*t), np.sin(2*np.pi*f*t)], 1)
    c, *_ = np.linalg.lstsq(A, x, rcond=None); y = A @ c
    return 10 * np.log10(np.mean((x - y) ** 2) / np.mean(y ** 2))
FLOOR = 32
class New(V.Model):
    """the loop is [loop, end): its last frame runs into its first; LEN 120 is the sample's end; never fewer than FLOOR frames"""
    def start(self, k):
        k = dict(k)
        if not V.Model.start(self, {**k, 4: 0, 5: 30720}): return 0
        n = len(self.data); fr = f32(f32(float(n)) * f32(0.000032552083))
        a = int(f32(f32(float(k[4])) * fr)); b = n if k[4] + k[5] >= 30720 else a + int(f32(f32(float(k[5])) * fr))
        b = min(b, n); fl = min(FLOOR, n)
        if b - a < fl: b = min(a + fl, n); a = b - fl
        l = min(max(int(f32(f32(float(k[6])) * fr)), a), b - fl)
        self.lo, self.end, self.loop = a, b, l
        self.pos, self.frac = (a, 0) if self.mode >= 2 else ((b - 1, 0) if self.mode == 1 else (b - 2, 0xffff))
        return 1
    def block(self, note, k, trig):
        if self.mode not in (1, 2) and not trig: return V.Model.block(self, note, k, trig)
        if trig:
            self.start(k); self.hi = self.end - 2
            if self.mode not in (1, 2): return V.Model.block(self, note, k, False)
        st = self.step(note, k); si, sf = st >> 16, st & 0xffff; P = self.end - self.loop
        g = f32(self.lev * f32(0.0000152587890625)); out = []
        for _ in range(32):
            j = self.pos + 1
            if j >= self.end: j = self.loop
            fa, fb = float(self.data[self.pos]), float(self.data[j])
            out.append(f32(f32(fa + f32((fb - fa) * f32(self.frac / 65536))) * g))
            if self.mode == 2:
                self.frac += sf; self.pos += si + (self.frac >> 16); self.frac &= 0xffff
                while self.pos >= self.end: self.pos -= P
            else:
                if self.frac < sf: self.frac += 0x10000; self.pos -= 1
                self.frac -= sf; self.pos -= si
                while self.pos < self.loop: self.pos += P
        return out
def run(cls, frames, note, k, blocks):
    m = cls(pool(frames, 1.0)); out = []
    for b in range(blocks): out += m.block(note << 8, k, b == 0)
    return np.array(out), m
print('cycle  note  wanted Hz |  DW08: cents, rest dB |  repaired: cents, rest dB | repaired in reverse')
for n in (2048, 600, 337, 256, 168, 100, 64, 32):
    c = [round(26000 * math.sin(2 * math.pi * i / n)) for i in range(n)]
    for note in (48, 60, 72):
        want = 48000 / n * 2 ** ((note - 60) / 12); row = []
        for cls, mode in ((V.Model, 2), (New, 2), (New, 1)):
            x, m = run(cls, c, note, knobs(mode), 750); got = pitch(x, want)
            row += [1200 * math.log2(got / want), clean(x[2048:2048 + 16384], got)]
        print('%5d  %3d  %9.2f |  %+7.1f %7.1f      |  %+7.1f %7.1f           |  %+7.1f %7.1f' % (n, note, want, *row))
print('\nLEN 0 on a 48,000-frame sample, LEN 0.05, STRT 120:  (peak DW08, peak repaired, frames in the loop)')
s = [round(20000 * math.sin(2 * math.pi * 220 * i / 48000) * math.exp(-i / 40000)) for i in range(48000)]
for name, kk in (('LEN 0', dict(length=0.)), ('LEN 0.05', dict(length=.05)), ('STRT 120', dict(strt=120.)), ('STRT 60 LEN 0', dict(strt=60., length=0.))):
    a, _ = run(V.Model, s, 60, knobs(2, **kk), 40); b, m = run(New, s, 60, knobs(2, **kk), 40)
    print('%-14s %.4f  %.4f  %d' % (name, abs(a).max(), abs(b).max(), m.end - m.loop))
