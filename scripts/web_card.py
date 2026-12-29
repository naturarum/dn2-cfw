#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The +Drive of the web patcher's tour (tools/patcher/web/tour.js, 0.7) for digikit's emulator, made by sample-store's own code on scripts/sme_rig.py:
our own sounds with their own waveforms (scripts/ms2_packs.py's KIT, two synthesised here) in folders, in SAMPLER's slots A1 to A10, and two multi-samples
in MULTI's slots 1 and 2: STRUCK STRINGS (75 zones as that pack has them, their sound cut short) and KIT.

    cd vendor/digikit && uv run python ../../scripts/web_card.py PACKS_DIR OUT.pickle       PACKS_DIR: what ms2_packs.py made
"""
import array
import glob
import math
import os
import pickle
import struct
import sys
import wave

sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools/dspsplice')]
sys.dont_write_bytecode = True
import mu_unit as MU  # noqa: E402
import sme_rig as R  # noqa: E402
import verify_msm1 as VS  # noqa: E402

MU.R, MU.VS = R, VS


def wav(path):
    with wave.open(path) as w:
        return array.array('h', w.readframes(w.getnframes())).tolist()


def made(secs, f):
    n = int(48000 * secs)
    x = [f(i / 48000) for i in range(n)]
    m = max(abs(v) for v in x)
    return [round(29000 * v / m) for v in x]


def main():
    packs, out = sys.argv[1:3]
    r = MU.fresh()
    N = lambda s: s.encode().ljust(24, b'\0')
    F = {n: r.state(R.MKDIR, struct.pack('>H', 0) + N(n))['num'] for n in ('BASS', 'DRUMS', 'KEYS', 'PADS')}
    kit = [(os.path.basename(p)[2:-4].upper(), wav(p)) for p in sorted(glob.glob(os.path.join(packs, 'KIT', '*.wav')))]
    saw = lambda f, t, k=14: sum(math.sin(2 * math.pi * f * h * t) / h for h in range(1, k))
    sounds = [(n, x, 'DRUMS') for n, x in kit] + [
        ('BASS SAW A', made(1.1, lambda t: saw(55, t, 24) * math.exp(-2.4 * t) * min(1, 200 * t)), 'BASS'),
        ('PAD AMAJ', made(3.0, lambda t: sum(saw(f, t, 6) for f in (110, 110.6, 138.6, 164.8)) * math.sin(math.pi * t / 3.0) ** 0.7), 'PADS')]
    s = [r.put(x, n, F[f]) for n, x, f in sounds]
    pat = R.pattern(700, 3)
    strings = [dict(lo=0 if k == 24 else k - 1, hi=127 if k == 96 else k + 1, vlo=a, vhi=b, frames=pat[:300 + k]) for k in range(24, 97, 3) for a, b in ((0, 49), (50, 99), (100, 127))]
    m = [MU.put(r, VS.extent(strings, 'STRUCK STRINGS'), 'STRUCK STRINGS', F['KEYS']), MU.put(r, VS.extent([dict(lo=36 + i, hi=36 + i, frames=x[:600]) for i, (n, x) in enumerate(kit)], 'KIT'), 'KIT', F['DRUMS'])]
    r.assign((1025, m[0]), (1026, m[1]), *[(i + 1, n) for i, n in enumerate(s)])
    r.settle()
    card = dict(r.cf.card)
    b = bytearray(card[R.ACT])
    b[8:12] = struct.pack('>i', -3)             # kept whatever project the OS has
    card[R.ACT] = R.seal(bytes(b))
    pickle.dump({k: bytes(v) for k, v in card.items()}, open(out, 'wb'))
    pickle.dump({n: R.outline_of(x) for n, (_, x, _) in zip(s, sounds)}, open(out + '.outlines', 'wb'))      # for scripts/web_walk.py
    print(len(card), 'sectors', r.slots())


if __name__ == '__main__':
    main()
