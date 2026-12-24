#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""full_library.py OUT_DIR FREE_MB: test files that fill the SAMPLER library's 400 MB (419.4 million bytes).

FULL 1 to FULL 8 share the free room but 8.7 MB; FULL 9 (4 MB) goes on top. Mono, 16-bit, 48 kHz. File n plays the nth
note of a C major scale, a pluck every second, all the way through: wherever STRT stands, the note says which file it is.
"""
import sys, wave
from pathlib import Path
import numpy as np

HZ = 48000
SCALE = [0, 2, 4, 5, 7, 9, 11, 12, 14]

def write(path, n, size):
    seconds = size // (2 * HZ)
    t = np.arange(HZ) / HZ
    f = 261.63 * 2 ** (SCALE[n - 1] / 12)
    one = 0.5 * np.exp(-5 * t) * (np.sin(2 * np.pi * f * t) + 0.3 * np.sin(4 * np.pi * f * t))
    one[:48] *= np.linspace(0, 1, 48)
    one[-480:] *= np.linspace(1, 0, 480)
    pcm = np.round(one * 32767).astype('<i2').tobytes()
    with wave.open(str(path), 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(HZ)
        for _ in range(seconds):
            w.writeframesraw(pcm)
    return seconds * 2 * HZ

out, free = Path(sys.argv[1]), float(sys.argv[2]) * 1e6
out.mkdir(parents=True, exist_ok=True)
total = 0
for n in range(1, 10):
    size = int((free - 8.7e6) / 8) if n < 9 else 4_000_000
    got = write(out / f'FULL {n}.wav', n, size)
    total += got
    print(f'FULL {n}.wav  {got / 1e6:.2f} MB  {got // (2 * HZ)} s')
print(f'{total / 1e6:.1f} MB of {free / 1e6:.1f} MB free')
