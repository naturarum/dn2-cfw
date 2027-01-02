#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The header of the shared library's second part (entries 2,048 to 16,383) is blank or spoiled, but entries are still behind it (l_behind in
sample-store-dn2/shared.c, notes/SMP17). Of a write cut short, or left from an older library: nobody can say which. Their samples stay, ours go elsewhere, and
nothing is written behind that header. One that lies on a sample of the first 2,048 is a leftover and holds nothing.

    cd vendor/digikit; uv run python ../../scripts/blank_ext_unit.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import shared_unit as SU  # noqa: E402
import sme_rig as R  # noqa: E402

SU.R = R
SPOILED = (('zeros', bytes(512)), ('0xff', b'\xff' * 512), ('noise', SU.noise(512, 77)))
SECOND = range(SU.XH, SU.XI + 1792)


def second(card):
    return {s: card.get(s, bytes(512)) for s in SECOND}


def theirs_kept(what, b):
    """three samples of theirs, all past 2,047, on the first sectors ours would take"""
    card = {}
    o = SU.Other(card)
    o.make()
    at, data = R.DATA5, [SU.noise(30000 + 700 * i, i) for i in range(3)]
    for i, d in enumerate(data):
        o.add(d, b'FAR %d' % i, at=at, k=5000 + i)
        at += (len(d) + 511) // 512
    foreign = SU.snap(o)
    places = SU.spans(o, foreign)
    good = card[SU.XH]
    card[SU.XH] = b
    before = second(card)
    r = SU.on(SU.rig(card))
    known = {len(f): f for f in (R.pattern(9000 + 100 * i, 10 + i) for i in range(3))}
    nums = [r.put(f, 'S%d' % n) for n, f in known.items()]
    st = r.state()
    bad = SU.writes_ok(r.wlog, places)
    SU.check('%s: three samples taken, none on theirs' % what, st['card'] == 0 and all(isinstance(n, int) for n in nums) and not bad, [st['card'], nums, bad])
    SU.check('%s: nothing written behind that header, nor the header' % what, second(r.cf.card) == before)
    SU.on(r)
    SU.check('%s: off and on: ours are whole, each with its entry' % what, not SU.state_of(r, {}, known), SU.state_of(r, {}, known))
    r.cf.card[SU.XH] = good
    SU.on(r)
    SU.check('%s: the header there again: theirs whole too, no two on one place' % what, not SU.state_of(r, foreign, known), SU.state_of(r, foreign, known))


def leftovers():
    """an old library's entries under a new one: those on its samples hold nothing, and the second part can be made"""
    card = {}
    o = SU.Other(card)
    o.make()
    new = SU.noise(400 * 512, 1)
    o.add(new, b'NEW', at=R.DATA5, k=0)
    foreign = SU.snap(o)
    o.put(4000, o.entry(R.DATA5 + 16, 2000, 8, b'OLD'))
    card[SU.XH] = bytes(512)
    r = SU.on(SU.rig(card))
    f = R.pattern(3000, 3)
    n = r.put(f, 'OURS')
    bad = SU.state_of(r, foreign, {3000: f})
    SU.check('a leftover on a sample of the first 2,048 holds nothing', isinstance(n, int) and not bad and r.v('l_free') == 16384 - 3, [n, bad, r.v('l_free')])


def part_one_full():
    """no place among the first 2,048: with entries behind the header there is none at all, and nothing is written"""
    card = {}
    o = SU.Other(card)
    o.make()
    b = b''.join(SU.Other.entry(SU.DATA + 2 * k, 400, 2, b'F%d' % k) for k in range(2047))
    o.wr(SU.IDX, b.ljust(256 * 512, b'\0'))
    o.add(SU.noise(6000, 1), b'FAR', at=R.DATA5, k=9000)
    card[SU.XH] = bytes(512)
    before = second(card)
    r = SU.on(SU.rig(card))
    r.wlog = []
    x = r.put(R.pattern(2000, 9), 'NONE')
    o = SU.Other(r.cf.card)
    SU.check('the first 2,048 full: a new one is refused, and the second part stays as it is', isinstance(x, dict) and x['status'] == 9 and second(r.cf.card) == before and len(o.entries()) == 2048, [x, len(o.entries())])


def ours_behind():
    """our own entries and that of our tables are behind the spoiled header: every sample stays and gets another entry"""
    card = {}
    o = SU.Other(card)
    o.make()
    b = b''.join(SU.Other.entry(SU.DATA + 2 * k, 400, 2, b'F%d' % k) for k in range(2048))
    o.wr(SU.IDX, b.ljust(256 * 512, b'\0'))
    r = SU.on(SU.rig(card))
    known = {len(f): f for f in (R.pattern(1000 + 10 * i, i) for i in range(4))}
    for n, f in known.items():
        r.put(f, 'S%d' % n)
    o = SU.Other(r.cf.card)
    past = [k for k in o.entries() if k >= 2048]
    for k in range(100):
        o.drop(k)
    r.cf.card[SU.XH] = bytes(512)
    before = second(r.cf.card)
    SU.on(r)
    bad = SU.state_of(r, {}, known)
    SU.check('five entries of ours behind it: all samples there, entered among the first', len(past) == 5 and not bad and second(r.cf.card) == before, [len(past), bad])
    r.put(R.pattern(2222, 5), 'MORE')
    known[2222] = R.pattern(2222, 5)
    SU.on(r)
    SU.check('and one more, off and on', not SU.state_of(r, {}, known), SU.state_of(r, {}, known))


def main():
    for what, b in SPOILED:
        theirs_kept(what, b)
    leftovers()
    part_one_full()
    ours_behind()
    print('PASS' if not SU.fails else 'FAIL: ' + ', '.join(SU.fails))
    return 1 if SU.fails else 0


if __name__ == '__main__':
    sys.exit(main())
