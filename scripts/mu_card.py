#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""A +Drive for digikit's emulator (scripts/sme_boot.py) with samples and multi-samples on it, made by sample-store 1.3's own code on
scripts/sme_rig.py: folders KEYS, DRUMS and PADS; GRAND PIANO (90 zones, three velocity layers) and KIT 808 (16 zones) in MULTI's slots 1 and 2,
KICK, SNARE and PAD in SAMPLER's 1 to 3, STRINGS in no slot. The list belongs to whatever project the OS starts with.

    cd vendor/digikit && uv run python ../../scripts/mu_card.py OUT.pickle
"""
import os
import pickle
import struct
import sys

sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools/dspsplice')]
sys.dont_write_bytecode = True
import mu_unit as MU  # noqa: E402
import sme_rig as R  # noqa: E402
import verify_msm1 as VS  # noqa: E402

MU.R, MU.VS = R, VS


def main():
    r = MU.fresh()
    N = lambda s: s.encode().ljust(24, b'\0')
    F = {n: r.state(R.MKDIR, struct.pack('>H', 0) + N(n))['num'] for n in ('KEYS', 'DRUMS', 'PADS')}
    S = R.pattern(600, 3)
    piano = [dict(lo=lo, hi=min(lo + 2, 108), vlo=a, vhi=b, loop=lo > 60, frames=S[:300]) for lo in range(21, 109, 3) for a, b in ((0, 49), (50, 99), (100, 127))]
    drums = [dict(lo=36 + i, hi=36 + i, frames=S[:400 + i]) for i in range(16)]
    m = [MU.put(r, VS.extent(z, n), n, F[f]) for z, n, f in ((piano, 'GRAND PIANO', 'KEYS'), (drums, 'KIT 808', 'DRUMS'), ([dict(lo=0, hi=127, frames=R.pattern(90000, 4))], 'STRINGS', 'KEYS'))]
    s = [r.put(R.pattern(n, k), name, F[f]) for n, k, name, f in ((9000, 1, 'KICK', 'DRUMS'), (7000, 2, 'SNARE', 'DRUMS'), (40000, 5, 'PAD', 'PADS'))]
    r.assign((1025, m[0]), (1026, m[1]), (1, s[0]), (2, s[1]), (3, s[2]))
    r.settle()
    card = dict(r.cf.card)
    b = bytearray(card[R.ACT])
    b[8:12] = struct.pack('>i', -3)             # kept whatever project the OS has
    card[R.ACT] = R.seal(bytes(b))
    pickle.dump({k: bytes(v) for k, v in card.items()}, open(sys.argv[1], 'wb'))
    print(len(card), 'sectors', r.slots())


if __name__ == '__main__':
    main()
