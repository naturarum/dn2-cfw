#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""A sample of ours is deleted by another firmware, which then puts one of its own, as long as ours, at the same place (l_match in sample-store-dn2/shared.c,
notes/SMP17). Its entry has our sample's place and length, but it is not ours: REMOVE must not delete it, and the next sample must not go over it. Nor may that
happen where nobody can tell. One of ours that was renamed over there is read once, not at every power-on.

    cd vendor/digikit; uv run python ../../scripts/same_place_unit.py
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import shared_unit as SU  # noqa: E402
import sme_rig as R  # noqa: E402
from unicorn import UC_HOOK_MEM_WRITE  # noqa: E402

SU.R = R
N = 3000
NAMES = 0x888000 + 0x2c0


def swapped(name, total=None):
    """our sample OURS, a stay-behind LAST, then OURS deleted over there and theirs, as long, at its place -> rig, its number, their entry, their frames"""
    r = SU.on(SU.rig({}))
    r.put(R.pattern(N, 1), 'OURS')
    r.put(R.pattern(N + 500, 2), 'LAST')
    num, e = next((k, e) for k, e in r.tables()[0].items() if e['name'] == 'OURS')
    o = SU.Other(r.cf.card)
    k = next(k for k, t in o.entries().items() if t['sector'] == e['sector'])
    secs = o.entries()[k]['secs']
    data = R.pcm(R.pattern(N, 77))
    o.drop(k)
    o.wr(e['sector'], data)
    o.put(k, o.entry(e['sector'], N, secs, name, total=SU.zlib.adler32(data) if total is None else total))
    return SU.on(r), num, k, e['sector'], data


def reads(r):
    """a power-on -> the bytes it reads"""
    n = [0]

    def seen(sector):
        n[0] += r.cf._args(2)[1]
        return False
    r.read_fail = seen
    SU.on(r)
    r.read_fail = None
    return n[0]


def kept(what, r, num, k, at, data, name, gone):
    """after a REMOVE of ours and a new sample as long, whatever we took it for: their entry and frames are what they were"""
    e = SU.Other(r.cf.card).raw()[k]
    SU.check(what + (': ours is gone' if gone else ': ours stays in the list'), (num not in r.tables()[0]) == gone, sorted(r.tables()[0]))
    if not gone:
        r.state(R.REMOVE, struct.pack('>H', num))
        r.settle()
    r.put(R.pattern(N, 5), 'NEXT')
    SU.on(r)
    o = SU.Other(r.cf.card)
    over = [t for i, t in o.entries().items() if i != k and t['sector'] < at + 12 and t['sector'] + t['secs'] > at]
    SU.check(what + ': after a REMOVE and a new sample theirs is what it was', o.raw()[k] == e and o.entries()[k]['name'] == name and o.rd(at, 12)[:2 * N] == data and not over, [o.entries().get(k), over])


def seen():
    """the sector that says which renamed samples have been read (SEC_NAMES in sample-store-dn2/store.c)"""
    def renamed():
        r = SU.on(SU.rig({}))
        num = r.put(R.pattern(N, 1), 'OURS')
        o = SU.Other(r.cf.card)
        k = next(k for k, t in o.entries().items() if t['name'] == b'OURS')
        o.rename(k, b'A NEW NAME')
        return SU.on(r), num, k, o.entries()[k]
    # frames of theirs at the place, and the sector says that this very entry is ours: believed with its checksum, and only then
    for sealed in (True, False):
        r, num, k, e = renamed()
        o, theirs = SU.Other(r.cf.card), R.pcm(R.pattern(N, 77))
        o.wr(e['sector'], theirs)
        o.put(k, o.entry(e['sector'], N, e['secs'], b'THEIRS', total=SU.zlib.adler32(theirs)))
        b = bytearray(r.cf.card.get(NAMES, bytes(512)))
        SU.check('the sector has one pair', struct.unpack('>4I', b[:16])[0] == 0x4457534e and struct.unpack('>4I', b[:16])[3] == 0, bytes(b[:16]).hex())
        b[8:12] = struct.pack('>I', struct.unpack('<I', o.raw()[k][60:])[0])
        b[508:] = struct.pack('>I', SU.zlib.crc32(bytes(b[:508])) ^ (0 if sealed else 1))
        r.cf.card[NAMES] = bytes(b)
        SU.on(r)
        SU.check('the sector says that theirs is ours, %s' % ('whole: taken for ours (so this test meets it)' if sealed else 'damaged: read, and found out'), (num in r.tables()[0]) == sealed, sorted(r.tables()[0]))
    # their entry had no sum yet: the frames can change, and the entry stays the same. It is not remembered
    r = SU.on(SU.rig({}))
    num = r.put(R.pattern(N, 1), 'OURS')
    o = SU.Other(r.cf.card)
    k, e = next((k, t) for k, t in o.entries().items() if t['name'] == b'OURS')
    bare = o.entry(e['sector'], N, e['secs'], b'A NEW NAME', total=0)
    o.put(k, bare)
    SU.on(r)
    here = num in r.tables()[0]
    o = SU.Other(r.cf.card)
    o.put(k, bare)
    o.wr(e['sector'], R.pcm(R.pattern(N, 77)))
    SU.on(r)
    SU.check('renamed, without a sum: ours; other frames under the same entry: found out', here and num not in r.tables()[0], [here, sorted(r.tables()[0])])
    # more than the sector has room for
    r = SU.on(SU.rig({}))
    for i in range(70):
        r.put(R.pattern(N, 30 + i), 'S%d' % i)
    plain = reads(r)
    o = SU.Other(r.cf.card)
    for k, t in o.entries().items():
        if t['name'][:1] == b'S':
            o.rename(k, b'NEW ' + t['name'])
    checks, over = {struct.unpack('<I', e[60:])[0] for e in o.raw() if e[:4] != bytes(4)}, []
    end = r.cf.mp.get('l_next') or r.cf.mp.get('sample-store:l_next')       # a store that does not remember them has none
    if end:
        h = r.uc.hook_add(UC_HOOK_MEM_WRITE, lambda uc, kind, at, size, v, _: over.append(at) if v & 0xffffffff in checks else None, begin=end + 512, end=end + 767)
    first, second, third = reads(r), reads(r), reads(r)
    if end:
        r.uc.hook_del(h)
    whole = (2 * N + 511) // 512 * 512
    SU.check('seventy renamed: 63 are remembered, seven are read each time, all are ours', first >= plain + 70 * whole and plain + 7 * whole <= second <= plain + 7 * whole + 512 and second == third and len(r.tables()[0]) == 70,
             [plain, first, second, third, len(r.tables()[0])])
    SU.check('and nothing goes behind the sector they are put together in', end and not over, len(over))


def main():
    r, num, k, at, data = swapped(b'THEIRS')
    names = sorted(e['name'] for e in r.tables()[0].values())
    SU.check('another\'s sample at the place of one of ours, as long: ours is gone, the other stays', names == ['LAST'], names)
    if num in r.tables()[0]:
        r.state(R.REMOVE, struct.pack('>H', num))
        r.settle()
    r.put(R.pattern(N, 5), 'NEXT')
    SU.on(r)
    o = SU.Other(r.cf.card)
    SU.check('after a REMOVE and a new sample its entry and its frames are what they were', o.entries().get(k, {}).get('name') == b'THEIRS' and o.rd(at, 12)[:2 * N] == data, o.entries().get(k))
    kept('its sum not worked out yet', *swapped(b'THEIRS', 0), b'THEIRS', True)
    kept('a sum that is wrong', *swapped(b'THEIRS', 12345), b'THEIRS', False)
    # the place cannot be read at that power-on
    r, num, k, at, data = swapped(b'THEIRS', 12345)
    r.read_fail = lambda s: s == at
    SU.on(r)
    r.read_fail = None
    kept('the place cannot be read', r, num, k, at, data, b'THEIRS', False)
    r = SU.on(SU.rig({}))
    num = r.put(R.pattern(N, 1), 'OURS')
    o = SU.Other(r.cf.card)
    k = next(k for k, t in o.entries().items() if t['name'] == b'OURS')
    at = o.entries()[k]['sector']
    o.rename(k, b'A NEW NAME')
    r.read_fail = lambda s: s == at
    SU.on(r)
    r.read_fail = None
    kept('ours renamed, and it cannot be read', r, num, k, at, R.pcm(R.pattern(N, 1)), b'A NEW NAME', False)
    # twelve of ours renamed: read once; then one of them is replaced
    r = SU.on(SU.rig({}))
    nums = [r.put(R.pattern(14000, 30 + i), 'S%d' % i) for i in range(12)]
    plain = reads(r)
    o = SU.Other(r.cf.card)
    for k, t in o.entries().items():
        if t['name'][:1] == b'S':
            o.rename(k, b'NEW ' + t['name'])
    first, second, third = reads(r), reads(r), reads(r)
    SU.check('twelve renamed over there: read whole at the next power-on, and not again', first >= plain + 12 * 28000 and plain + 512 >= second == third and len(r.tables()[0]) == 12, [plain, first, second, third])
    k, t = next((k, t) for k, t in o.entries().items() if t['name'] == b'NEW S11')
    data = R.pcm(R.pattern(14000, 99))
    o.wr(t['sector'], data)
    o.put(k, o.entry(t['sector'], 14000, t['secs'], b'THEIRS', total=SU.zlib.adler32(data)))
    SU.on(r)
    SU.check('the last of them replaced by one of theirs: found out all the same', len(r.tables()[0]) == 11 and nums[11] not in r.tables()[0] and o.entries()[k]['name'] == b'THEIRS', sorted(r.tables()[0]))
    # ours, renamed over there: it stays ours
    r = SU.on(SU.rig({}))
    r.put(R.pattern(N, 1), 'OURS')
    o = SU.Other(r.cf.card)
    k = next(k for k, t in o.entries().items() if t['name'] == b'OURS')
    o.rename(k, b'A NEW NAME')
    before = dict(r.cf.card)
    SU.on(r)
    SU.check('ours, renamed over there: still ours, one entry, their name', [e['name'] for e in r.tables()[0].values()] == ['OURS'] and SU.Other(r.cf.card).entries() == SU.Other(before).entries(), SU.Other(r.cf.card).entries())
    # damaged as well: neither what ours was nor what the entry says
    s = next(e['sector'] for e in r.tables()[0].values())
    r.cf.card[s] = SU.noise(512, 9)
    o.rename(k, b'ANOTHER ONE')
    SU.on(r)
    SU.check('renamed and damaged: ours, as before', [e['name'] for e in r.tables()[0].values()] == ['OURS'], r.tables()[0])
    seen()
    print('PASS' if not SU.fails else 'FAIL: ' + ', '.join(SU.fails))
    return 1 if SU.fails else 0


if __name__ == '__main__':
    sys.exit(main())
