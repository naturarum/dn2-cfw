#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The shared library's first sector is blank, but its list is still there (l_open in sample-store-dn2/shared.c, notes/SMP17). It is not a card without a library:
a new list would be written over the other one's entries, and its samples would count as free space. With entries of theirs behind it nothing is written, and STATUS
says so. With ours alone, or none and their first folder, the sector is written again.

    cd vendor/digikit; uv run python ../../scripts/blank_super_unit.py
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import shared_unit as SU  # noqa: E402
import sme_rig as R  # noqa: E402
from unicorn import UC_HOOK_CODE, m68k_const as K  # noqa: E402

SU.R = R
LOCKED = -20


def start(card):
    r = SU.rig(card)
    r.dsp = R.FastDsp()
    r.boot()
    r.run(12000)
    return r


def blank_start(card, b=bytes(512)):
    card[SU.SUP] = b
    before = dict(card)
    return start(card), before


def more():
    # theirs, past the first 2,048 entries alone
    card = {}
    o = SU.Other(card)
    o.make()
    o.add(SU.noise(6000, 1), b'FAR', k=5000)
    r, before = blank_start(card)
    SU.check('an entry past 2,047 is one too: nothing is written', not r.wlog and r.cf.card == before and r.state()['card'] == LOCKED, [len(r.wlog), r.state()['card']])
    # a second part of a later kind, and only that one has an entry
    card[SU.XH] = SU.Other.head(0x444E3258, 16384, 0xA55AC33C, ver=3)
    r, before = blank_start(card)
    SU.check('the same with a second part of a later kind', not r.wlog and r.cf.card == before and r.state()['card'] == LOCKED, [len(r.wlog), r.state()['card']])
    # no entry, folders of theirs
    card = {}
    o = SU.Other(card)
    o.make()
    o.wr(SU.FLD, b'INCOMING'.ljust(32, b'\0') + b'DRUMS'.ljust(32, b'\0') + b'PADS'.ljust(32, b'\0'))
    card[SU.SUP] = bytes(512)
    r = SU.on(SU.rig(card))
    f = SU.Other(r.cf.card).folders()
    SU.check('their folders and no sample: the folders stay', f[:3] == [b'INCOMING', b'DRUMS', b'PADS'] and SU.Other(r.cf.card).there(), f[:5])
    # ours alone, 100 of them; one of them renamed over there
    r = SU.on(SU.rig({}))
    for i in range(100):
        r.put(R.pattern(600 + i, i), 'S%d' % i)
    o = SU.Other(r.cf.card)
    o.rename(next(k for k, t in o.entries().items() if t['name'] == b'S50'), b'RENAMED')
    lib, was = r.tables()[0], o.entries()
    ours = dict(r.cf.card)
    r, _ = blank_start(dict(ours))
    r.up()
    r.settle()
    st, o = r.state(), SU.Other(r.cf.card)
    n = r.put(R.pattern(4000, 7), 'NEW')
    SU.check('only entries of ours behind it: the sector is written again, all is there, and a new one is taken', st['card'] == 0 and st['samples'] == 100 and len(o.entries()) == len(was) + 1
             and all(o.entries()[k] == t for k, t in was.items()) and isinstance(n, int), [st['card'], st['samples'], len(o.entries()), n])
    # the same with one of theirs, the last of all
    card = dict(ours)
    o = SU.Other(card)
    k = o.add(SU.noise(6000, 1), b'THEIRS', k=1999)
    r, before = blank_start(card)
    st = r.state()
    same = r.cf.card == before
    at = r.cf.mp.get('l_used') or r.cf.mp['sample-store:l_used']
    SU.check('and no place of theirs counts as known any more', not any(r.uc.mem_read(at, 16384 // 8)) and not r.v('l_tab') and not r.v('l_have'))
    x = r.put(R.pattern(4000, 7), 'NEW')
    r2 = start(dict(before))
    SU.check('one of theirs among them: nothing is written, ours are there, a new one is refused, at the next power-on too',
             same and r.cf.card == before and not r.wlog and st['card'] == LOCKED and st['samples'] == 100 and not isinstance(x, int) and r2.state()['card'] == LOCKED and not r2.wlog, [same, len(r.wlog), st['card'], st['samples'], x])
    # what it cannot write stays as it is
    r = SU.rig(dict(ours))
    r.cf.card[SU.SUP] = bytes(512)
    r.dsp, r.cf.card_fail = R.FastDsp(), True
    r.boot()
    r.run(9000)
    SU.check('the +Drive refuses the sector: no other write gets through, and the next power-on has it', {s for s in ours if r.cf.card.get(s) != ours[s]} == {SU.SUP}, len(r.wlog))
    r.cf.card_fail = False
    SU.on(r)
    SU.check('there again', r.state()['samples'] == 100 and SU.Other(r.cf.card).there(), r.state()['samples'])


def first_write_fails():
    """the +Drive refuses the one write that puts the sector back, once: the loader's own retry, a second later, has to come through"""
    r = SU.on(SU.rig({}))
    for i in range(3):
        r.put(R.pattern(600 + i, i), 'S%d' % i)
    r = SU.rig(dict(r.cf.card))
    r.cf.card[SU.SUP] = bytes(512)
    tries = []

    def refuse(uc, at, size, _):
        if r.cf._args(1)[0] == SU.SUP:
            tries.append(1)
            if len(tries) == 1:             # the stand-in has written it by now: taken back
                r.cf.card[SU.SUP] = bytes(512)
                uc.reg_write(K.UC_M68K_REG_D0, R.M)
    r.uc.hook_add(UC_HOOK_CODE, refuse, begin=R.U.CARD_WRITE, end=R.U.CARD_WRITE)
    r.dsp = R.FastDsp()
    r.boot()
    r.run(12000)
    st = r.state()
    n = r.put(R.pattern(4000, 7), 'NEW')
    SU.check('the sector refused once: written at the next try, all is there, and a new one is taken', len(tries) == 2 and st['card'] == 0 and st['samples'] == 3 and SU.Other(r.cf.card).there()
             and isinstance(n, int), [len(tries), st['card'], st['samples'], n])


def second_part():
    """a second part of a later kind (its header is not theirs of today): nobody knows what lies behind it, so nothing is written, whatever the first sector says"""
    later = SU.Other.head(0x444E3258, 16384, 0xA55AC33C, ver=3)
    for what, first, entries in (('the first part whole', None, True), ('the first part whole and empty', None, False), ('a blank first sector, only their folders', bytes(512), False)):
        card = {}
        o = SU.Other(card)
        o.make()
        if entries:
            o.add(SU.noise(6000, 1), b'THEIRS')
        card[SU.XH] = later
        if first:
            card[SU.SUP] = first
        before = dict(card)
        r = start(card)
        x = r.put(R.pattern(3000, 1), 'OURS')
        SU.check('a second part of a later kind, %s: nothing is written, and STATUS says so' % what, not r.wlog and r.cf.card == before and r.state()['card'] == LOCKED and not isinstance(x, int),
                 [len(r.wlog), r.state()['card'], x])


def cuts():
    """the power goes at any write of a session of ours, and the sector is blank afterwards"""
    r = SU.on(SU.rig({}))
    r.put(R.pattern(900, 1), 'FIRST')
    start_, r.wlog = dict(r.cf.card), []
    a = r.put(R.pattern(1100, 2), 'SECOND')
    r.put(R.pattern(1300, 3), 'THIRD')
    r.state(R.REMOVE, struct.pack('>H', a))
    r.settle()
    log, r.wlog, bad, seen = r.wlog, None, [], set()
    for k in range(len(log) + 1):
        c = dict(start_)
        for s, b in log[:k]:
            for q in range(len(b) // 512):
                c[s + q] = b[512 * q:512 * q + 512]
        c[SU.SUP] = bytes(512)
        r.cf.card = c
        SU.on(r)
        names = sorted(e['name'] for e in r.tables()[0].values())
        x = SU.state_of(r, {}, None)
        seen.add(tuple(names))
        if x or 'FIRST' not in names or r.state()['card']:
            bad.append((k, names, x, r.state()['card']))
    SU.check('blank after a cut at every write of a session: never locked, never less than was saved', not bad and len(seen) >= 4, [len(log), sorted(seen), bad[:3]])


def main():
    for what, b in (('zeros', bytes(512)), ('0xff', b'\xff' * 512)):
        card = {}
        o = SU.Other(card)
        o.add(SU.noise(6000, 1), b'THEIRS')
        o.add(SU.noise(9000, 2), b'THEIRS TOO')
        card[SU.SUP] = b
        before = dict(card)
        r = start(card)
        st = r.state()
        SU.check('a blank first sector (%s), a list behind it: nothing is written, and STATUS says so' % what, not r.wlog and r.cf.card == before and st['flags'] & 32, [len(r.wlog), st['card'], st['flags']])
        r.cf.card[SU.SUP] = o.head(0x444E324C, 2048, 0x5AA5C33C)
        SU.on(r)
        names = [e['name'] for e in SU.Other(r.cf.card).entries().values()]
        SU.check('the sector there again: both samples, and our tables beside them', names[:2] == [b'THEIRS', b'THEIRS TOO'] and len(names) == 3, names)
        # nothing that counts behind it: a card without a library, as ever
        card = {SU.SUP: b, SU.IDX: SU.noise(512, 3), SU.IDX + 255: b'\xff' * 512}
        r = SU.on(SU.rig(card))
        x = r.put(R.pattern(3000, 1), 'OURS')
        SU.check('a blank first sector (%s), nothing behind it: a library is made' % what, SU.Other(r.cf.card).there() and len(SU.Other(r.cf.card).entries()) == 2, x)
    more()
    first_write_fails()
    second_part()
    cuts()
    print('PASS' if not SU.fails else 'FAIL: ' + ', '.join(SU.fails))
    return 1 if SU.fails else 0


if __name__ == '__main__':
    sys.exit(main())
