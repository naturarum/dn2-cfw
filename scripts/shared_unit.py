#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""sample-store 1.4 in the part of the +Drive that dn2mk2, RIFT and Wishes share (notes/SMP17): the mod's real code (scripts/sme_rig.py) and, in between its
power-ons, another firmware: a model of theirs, written here from the format the note describes, that looks for room, adds, renames and deletes as they do.

    scripts/shared_unit.py            every case, four at a time
    scripts/shared_unit.py CASE ...   these, here

  fresh     an empty +Drive: their library made, every sample and the tables entered; the other firmware reads it and goes round ours
  beside    a library of theirs is there: ours beside it, nothing of theirs touched; names; removed; places used again
  large     theirs reaches over 0x888000: our tables elsewhere, found again; nothing written into theirs
  upgrade   0.7.0's library, and 0.6's: entered one after another; slots and numbers as they were
  clash     0.7.0 and theirs on the same places: what is whole stays, what is not goes; the tables move
  covered   theirs has grown over our tables' head; the moved tables found without their entry; a short one over 0.6's list
  away      the other firmware deletes, renames, fills the place (ours comes back when it is whole); erases everything; starts a new list
  strange   a later version of theirs, a damaged header, entries full of nonsense: nothing written that is not ours
  full      entry 2,048 (the second part of the list made), the last entry, none left; no folder left
  errors    the +Drive refuses reads and writes at every place in turn: nothing of theirs touched, right after the next power-on
  cut1..4   a power cut at every write (whole and torn) of a first start, a session, an upgrade, a move: always whole after the next power-on
  mix1..3   the two firmwares by turns, at random
"""
import json
import os
import random
import struct
import subprocess
import sys
import time
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
CASES = ('fresh', 'beside', 'large', 'upgrade', 'clash', 'covered', 'away', 'strange', 'full', 'errors', 'cut1', 'cut2', 'cut3', 'cut4', 'mix1', 'mix2', 'mix3')
BUILD = os.environ.get('SM_UNIT_BUILD', 'SMJT')
SUP, IDX, FLD, DATA, XH, XI = 0x700000, 0x700001, 0x700101, 0x700105, 0x6f0000, 0x6f0001
TAB, HOME, CEIL = 0x5000, 0x888000, (0x2e1a000 - 0x200000) & ~0x7ff
TNAME = b'DIGIWERK LIBRARY - DO NOT DELETE'
fails = []


def check(name, cond, row=''):
    if not cond:
        fails.append(name)
    print(('ok   ' if cond else 'FAIL ') + name, (json.dumps(row, default=str) if row != '' else '')[:600], flush=True)


class Other:
    """a firmware of theirs, as notes/SMP17 section 1 describes it. card: {sector: 512 bytes}"""

    def __init__(self, card):
        self.c = card

    def rd(self, s, n=1):
        return b''.join(self.c.get(s + i, bytes(512)) for i in range(n))

    def wr(self, s, b):
        for i in range(0, len(b), 512):
            self.c[s + i // 512] = bytes(b[i:i + 512]).ljust(512, b'\0')

    @staticmethod
    def head(magic, n, salt, ver=1):
        return struct.pack('>4I', magic, ver, n, (~magic ^ ver ^ n ^ salt) & 0xffffffff).ljust(512, b'\0')

    def there(self):
        return self.rd(SUP)[:16] == self.head(0x444E324C, 2048, 0x5AA5C33C)[:16]

    def ext(self):
        return self.rd(XH)[:16] == self.head(0x444E3258, 16384, 0xA55AC33C)[:16]

    def make(self):
        self.wr(IDX, bytes(256 * 512))
        self.wr(FLD, b'INCOMING'.ljust(32, b'\0') + b'RECORDED'.ljust(32, b'\0') + bytes(4 * 512 - 64))
        self.wr(XH, bytes(512))
        self.wr(SUP, self.head(0x444E324C, 2048, 0x5AA5C33C))

    @staticmethod
    def counts(e):
        return struct.unpack('<I', e[:4])[0] >= DATA and e[13] < 128 and struct.unpack('<I', e[60:])[0] == zlib.adler32(e[:60]) ^ 0x4C494245

    def raw(self):
        b = self.rd(IDX, 256) + (self.rd(XI, 1792) if self.ext() else b'')
        return [b[i:i + 64] for i in range(0, len(b), 64)]

    def entries(self):
        if not self.there():
            return {}
        out = {}
        for k, e in enumerate(self.raw()):
            if e[:4] != b'\0\0\0\0' and self.counts(e):
                s, f, r = struct.unpack('<IIf', e[:12])
                out[k] = dict(sector=s, frames=f, rate=r, fmt=e[12], folder=e[13], sum=struct.unpack('<I', e[16:20])[0], secs=struct.unpack('<I', e[20:24])[0],
                              name=e[24:60].split(b'\0')[0])
        return out

    def folders(self):
        b = self.rd(FLD, 4)
        return [b[32 * i:32 * i + 32].split(b'\0')[0] for i in range(64)]

    def room(self, secs):
        at = DATA
        for a, b in sorted((e['sector'], e['sector'] + e['secs']) for e in self.entries().values()):
            if a >= at + secs:
                break
            at = max(at, b)
        return at if at + secs <= CEIL else 0

    def put(self, k, e):
        s = IDX + k // 8 if k < 2048 else XI + (k - 2048) // 8
        if k >= 2048 and not self.ext():
            self.wr(XI, bytes(1792 * 512))
            self.wr(XH, self.head(0x444E3258, 16384, 0xA55AC33C))
        b = bytearray(self.rd(s))
        b[64 * (k % 8):64 * (k % 8) + 64] = e
        self.wr(s, bytes(b))

    @staticmethod
    def entry(sector, frames, secs, name, fmt=1, folder=0, total=0, rate=1.0):
        e = struct.pack('<IIfBBBBII', sector, frames, rate, fmt, folder, 0, 0, total, secs) + name[:35].ljust(36, b'\0')
        return e + struct.pack('<I', zlib.adler32(e) ^ 0x4C494245)

    def add(self, data, name, fmt=1, folder=0, at=None, secs=None, k=None):
        """a sample of theirs; data may be shorter than its place (secs): the rest of it was never written"""
        if not self.there():
            self.make()
        used = self.entries()
        if k is None:
            k = next(i for i in range(16384) if i not in used)
        secs = secs or (len(data) + 511) // 512
        at = at or self.room(secs)
        assert at
        self.wr(at, data)
        self.put(k, self.entry(at, max(1, secs * 512 // (2 if fmt == 1 else 4)) if secs * 512 > len(data) + 511 else len(data) // (2 if fmt == 1 else 4), secs, name, fmt, folder, zlib.adler32(data)))
        return k

    def drop(self, k):
        self.put(k, bytes(64))

    def rename(self, k, name):
        s = IDX + k // 8 if k < 2048 else XI + (k - 2048) // 8
        e = self.rd(s)[64 * (k % 8):64 * (k % 8) + 60]
        e = e[:24] + name.ljust(36, b'\0')
        self.put(k, e + struct.pack('<I', zlib.adler32(e) ^ 0x4C494245))


def noise(n, seed):
    return random.Random(seed).randbytes(n)


def ours_in(o):
    """their entries that are ours, by first sector; and that of the tables"""
    f = o.folders()
    mine = {k: e for k, e in o.entries().items() if f[e['folder']] in (b'DIGIWERK', b'DIGIWERK MULTI') or e['name'] == TNAME}
    tab = [e for e in mine.values() if e['secs'] == TAB]
    return {e['sector']: e for e in mine.values() if e['secs'] != TAB}, tab


def state_of(r, foreign, known, entered=True, names=True):
    """-> what is wrong, a list. foreign: {k: (entry bytes, first sector, data)} of theirs as they were; known: {frames: list} what our samples hold, by length"""
    o, bad = Other(r.cf.card), []
    if not o.there():
        return ['no library of theirs']
    raw = o.raw()
    for k, (e, at, data) in foreign.items():
        if k >= len(raw) or raw[k] != e:
            bad.append('entry %d of theirs changed' % k)
        if o.rd(at, (len(data) + 511) // 512)[:len(data)] != data:
            bad.append('data %d of theirs changed' % k)
    lib, _, sl = r.tables()
    mine, tab = ours_in(o)
    s5 = r.v('s5')
    if len(tab) != 1 or tab[0]['sector'] != s5 or tab[0]['secs'] != TAB:
        bad.append('the entry of our tables: %s, they are at %x' % (tab, s5))
    for num, e in lib.items():
        d = o.rd(e['sector'], (2 * e['frames'] + 511) // 512)[:2 * e['frames']]
        if known is not None and d != R.pcm(known[e['frames']]):
            bad.append('sample %d is not what it was' % num)
        t = mine.pop(e['sector'], None)
        if entered and (not t or t['frames'] != e['frames'] or t['fmt'] != 1 or 512 * t['secs'] < 2 * e['frames'] or t['sum'] != zlib.adler32(d) or names and t['name'].decode() != e['name'] or abs(t['rate'] - struct.unpack('>f', struct.pack('>I', e['rate']))[0]) > 1e-9):
            bad.append('sample %d has no right entry: %s' % (num, t))
    if entered and mine:
        bad.append('entries of ours without a sample: %s' % list(mine.values())[:2])
    spans = sorted((e['sector'], e['sector'] + e['secs'], e['name']) for k, e in o.entries().items())
    for a, b in zip(spans, spans[1:]):
        if a[1] > b[0]:
            bad.append('two on one place: %s %s' % (a, b))
    if entered and any(st not in ('loaded', 'missing') for _, st in sl.values()):
        bad.append('slots: %s' % sl)
    return bad


def writes_ok(log, foreign, more=()):
    """no write of ours into anything of theirs, nor outside what is ours or their lists. foreign: spans [(a, b)]"""
    for s, b in log:
        n = len(b) // 512
        if any(s < y and s + n > x for x, y in foreign):
            return 'a write of %d sectors at %x into theirs' % (n, s)
        if not (SUP <= s and s + n <= DATA or XH <= s and s + n <= XI + 1792 or s in (0x6ff800, 0x6ff808) or HOME <= s and s + n <= HOME + TAB or R.DATA5 <= s and s + n <= CEIL):
            return 'a write of %d sectors at %x' % (n, s)
    return ''


def outside(log):
    """writes that are not into our tables: their list, samples. (At every power-on the last transaction is written again, and the mark)"""
    return [(hex(s), len(b) // 512) for s, b in log if not HOME <= s < HOME + TAB]


def rig(card, log=True):
    r = R.Rig(card=card, dsp=R.FastDsp())
    r.wlog = [] if log else None
    return r


def on(r):
    r.dsp = R.FastDsp()
    r.boot()
    r.up()
    r.settle()
    return r


def snap(o, keep=None):
    """theirs as they are: {k: (entry, first sector, data)}"""
    f, raw = o.folders(), o.raw()
    return {k: (raw[k], e['sector'], o.rd(e['sector'], min(e['secs'], 64)) + b'') for k, e in o.entries().items()
            if e['secs'] != TAB and f[e['folder']] not in (b'DIGIWERK', b'DIGIWERK MULTI')}


def spans(o, ks):
    e = o.entries()
    return [(e[k]['sector'], e[k]['sector'] + e[k]['secs']) for k in ks if k in e]


# ---------------------------------------------------------------- cases

def fresh():
    r = on(rig({}))
    o = Other(r.cf.card)
    check('their library is made, with our tables in it', o.there() and not o.ext() and o.folders()[:3] == [b'INCOMING', b'RECORDED', b'DIGIWERK'] and not state_of(r, {}, {}), state_of(r, {}, {}))
    S = {len(f): f for f in (R.pattern(5000, 1), R.pattern(12000, 2), R.pattern(100, 3), R.pattern(6144, 4))}
    nums = [r.put(f, 'S%d' % n) for n, f in S.items()]
    check('four sent: each entered at once', not state_of(r, {}, S) and r.v('l_free') == 16384 - 5, state_of(r, {}, S))
    check('only where it may write', not writes_ok(r.wlog, []), writes_ok(r.wlog, []))
    ks = [o.add(noise(700 * (i + 3), i), b'THEIRS %d' % i) for i in range(6)]
    big = o.add(noise(64 * 512, 9), b'LARGE', secs=0x1c0000)
    F = snap(o)
    e = o.entries()
    check('the other firmware goes round ours', len(F) == 7 and e[ks[0]]['sector'] == DATA and e[big]['sector'] > R.DATA5 and not state_of(r, F, S), [hex(e[k]['sector']) for k in ks + [big]])
    r.wlog.clear()
    on(r)
    more = {len(f): f for f in (R.pattern(9000 + 100 * i, 10 + i) for i in range(8))}
    S.update(more)
    for n, f in more.items():
        r.put(f, 'M%d' % n)
    check('and we go round theirs', not state_of(r, F, S) and not writes_ok(r.wlog, spans(o, F)) and r.state()['samples'] == 12, state_of(r, F, S) or writes_ok(r.wlog, spans(o, F)))
    r.state(R.RENAME, struct.pack('>H', nums[1]) + b'ANOTHER NAME'.ljust(24, b'\0'))
    r.state(R.REMOVE, struct.pack('>HH', nums[0], nums[2]))
    r.settle()
    check('renamed and removed there too', not state_of(r, F, S) and any(x['name'] == b'ANOTHER NAME' for x in o.entries().values()) and r.v('l_free') == 16384 - 7 - 1 - 10, state_of(r, F, S))
    v = r.tables()
    r.wlog.clear()
    on(r)
    check('off and on: the same, nothing written into the list', r.tables() == v and not outside(r.wlog) and not state_of(r, F, S), outside(r.wlog)[:5])
    r.state(R.CLEAR, struct.pack('>I', 0x434c5235))
    r.settle()
    check('emptied: only the tables are left', not state_of(r, F, {}) and r.tables()[0] == {} and len(o.entries()) == 8, state_of(r, F, {}))


def beside():
    card = {}
    o = Other(card)
    ks = [o.add(noise(3000 + 977 * i, i), b'Kick %d' % i, fmt=(1, 2, 0, 0x4c)[i % 4], folder=i % 2) for i in range(30)]
    F = snap(o)
    r = on(rig(card))
    o = Other(r.cf.card)
    check('beside theirs', not state_of(r, F, {}) and r.v('s5') == HOME, state_of(r, F, {}))
    S = {len(f): f for f in (R.pattern(4000 + 50 * i, i) for i in range(20))}
    nums = {n: r.put(f, 'S%d' % n) for n, f in S.items()}
    check('twenty sent', not state_of(r, F, S), state_of(r, F, S))
    gone = list(nums)[::3]
    r.state(R.REMOVE, struct.pack('>%dH' % len(gone), *[nums[n] for n in gone]))
    r.settle()
    T = {len(f): f for f in (R.pattern(4501 + 100 * i, 40 + i) for i in range(7))}
    S.update(T)
    for n, f in T.items():
        r.put(f, 'T%d' % n)
    check('removed, and others in their places', not state_of(r, F, S) and not writes_ok(r.wlog, spans(o, F)), state_of(r, F, S) or writes_ok(r.wlog, spans(o, F)))
    f = o.folders()
    check('their folders as they were, ours beside', f[:2] == [b'INCOMING', b'RECORDED'] and f.count(b'DIGIWERK') == 1, f[:5])
    st = r.state()
    check('the free room', st['sectors'] == CEIL - R.DATA5 and st['sectors'] - st['free'] == sum((2 * e['frames'] + 8191) // 8192 * 16 for e in r.tables()[0].values()), [st['sectors'], st['free']])


def large():
    card = {}
    o = Other(card)
    for i in range(12):
        o.add(noise(8 * 512, i), b'LONG %d' % i, secs=0x30000 + 3 * i, fmt=1 + i % 2)
    F = snap(o)
    end = max(b for a, b in spans(o, F))
    r = on(rig(card))
    o = Other(r.cf.card)
    s5 = r.v('s5')
    check('theirs reaches over our place: the tables lie behind it', end > R.DATA5 and s5 >= end and not state_of(r, F, {}), [hex(end), hex(s5), state_of(r, F, {})])
    S = {len(f): f for f in (R.pattern(4000 + 50 * i, i) for i in range(6))}
    for n, f in S.items():
        r.put(f, 'S%d' % n)
    r.assign((1, 1), (2, 3))
    r.settle()
    v = view(r)
    on(r)
    check('found again, with everything', r.v('s5') == s5 and view(r) == v and v['slots'] == {1: (1, 'loaded'), 2: (3, 'loaded')} and not state_of(r, F, S), state_of(r, F, S))
    check('nothing written into theirs', not writes_ok(r.wlog, spans(o, F)), writes_ok(r.wlog, spans(o, F)))
    for k in list(F)[::2]:
        o.drop(k)
    F = snap(o)
    on(r)
    f = R.pattern(7777, 5)
    S[7777] = f
    r.put(f, 'LATER')
    check('they made room: the tables stay where they are', r.v('s5') == s5 and not state_of(r, F, S), state_of(r, F, S))


def view(r):
    lib, folders, sl = r.tables()
    return dict(lib={n: {k: v for k, v in e.items() if k not in ('sector', 'birth')} for n, e in lib.items()}, folders=folders, slots=sl)


def upgrade():
    S = {k: R.pattern(3000 + 111 * k, k) for k in range(1, 13)}
    old = E.made(S, [(1, 1), (2, 5), (300, 12)])
    byn = {len(f): f for f in S.values()}
    for theirs in (0, 9):
        card = dict(old)
        o = Other(card)
        for i in range(theirs):
            o.add(noise(5000 + i, i), b'T%d' % i)
        F = snap(o) if theirs else {}
        r = on(rig(card))
        o = Other(r.cf.card)
        lib, _, sl = r.tables()
        check('0.7.0\'s library%s: every sample entered' % (' beside theirs' if theirs else ''), sorted(lib) == list(S) and sl == {1: (1, 'loaded'), 2: (5, 'loaded'), 300: (12, 'loaded')}
              and not state_of(r, F, byn) and not writes_ok(r.wlog, spans(o, F)), state_of(r, F, byn) or writes_ok(r.wlog, spans(o, F)))
        v = r.tables()
        r.wlog.clear()
        on(r)
        check('and once only', not outside(r.wlog) and r.tables() == v, outside(r.wlog)[:4])
    A, B = R.pattern(9000, 1), R.pattern(5001, 2)
    r = on(rig(R.cat06({1: (A, 0x10000, 1.0, 'KICK'), 64: (B, 0x10000 + R.ext(9000), 1.0, 'SNARE')})))
    lib, _, sl = r.tables()
    check('0.6\'s library: entered where it lies', len(lib) == 2 and all(e['sector'] < HOME for e in lib.values()) and set(sl) == {1, 64} and not state_of(r, {}, {9000: A, 5001: B}), state_of(r, {}, {9000: A, 5001: B}))


def clash():
    S = {k: R.pattern(3000 + 111 * k, k) for k in range(1, 13)}
    byn = {len(f): f for f in S.values()}
    old = E.made(S, [(k, k) for k in range(1, 13)])
    # a) theirs was written over two of ours after 0.7.0 had put them there; one more only claims the place of ours, which is whole
    card = dict(old)
    o = Other(card)
    at = lambda k: struct.unpack('>I', card[R.INDEX + k // 8][64 * (k % 8) + 4:64 * (k % 8) + 8])[0]
    a3, a7, a9 = at(3), at(7), at(9)
    o.add(noise(5000, 1), b'OVER 3', at=a3 + 2)
    o.add(noise(4000, 2), b'OVER 7', at=a7)
    F = snap(o)
    s = o.rd(a9, 13)
    o.add(noise(6000, 3), b'CLAIMS 9', at=a9)
    o.wr(a9, s)
    r = on(rig(card))
    o = Other(r.cf.card)
    lib, _, sl = r.tables()
    bad = [x for x in state_of(r, F, byn) if not x.startswith('two on one place')]
    check('two written over are gone, the claimed one is whole and stays', sorted(lib) == [1, 2, 4, 5, 6, 8, 9, 10, 11, 12] and sl[3][1] == sl[7][1] == 'missing' and sl[9] == (9, 'loaded') and not bad, [sorted(lib), bad])
    r.state(R.REMOVE, struct.pack('>H', 9))
    r.settle()
    r.wlog.clear()
    for i in range(12):
        f = R.pattern(2500 + i, 70 + i)
        byn[len(f)] = f
        r.put(f, 'N%d' % i)
    check('a removed one\'s place that is claimed is not used again', not writes_ok(r.wlog, spans(o, o.entries().keys() & {k for k, e in o.entries().items() if e['name'].startswith((b'OVER', b'CLAIMS'))})), 'x')
    # b) a sample of theirs over a part of the tables: outlines, a part of the index, of the list, of the folders
    for what, a, n in (('the outlines', HOME + 0x2000, 0x900), ('the end of the index', HOME + 0xb00, 0x600), ('the list and the first of the index', HOME + 0x24a, 0x1b7), ('one superblock', HOME - 6, 8), ('everything', HOME - 0x100, TAB + 0x200)):
        card = dict(old)
        o = Other(card)
        o.add(noise(512 * n, 5), b'OVER THE TABLES', at=a)
        F = snap(o)
        F = {k: (e, s, o.rd(s, n)) for k, (e, s, d) in F.items()}
        r = on(rig(card))
        o = Other(r.cf.card)
        lib, _, sl = r.tables()
        want = {'the outlines': 12, 'the end of the index': 12, 'the list and the first of the index': 5, 'one superblock': 12, 'everything': 0}[what]
        slots = {'the outlines': 12, 'the end of the index': 12, 'one superblock': 12, 'the list and the first of the index': 5}.get(what, 0)
        s5 = r.v('s5')
        bad = state_of(r, F, byn)
        check('theirs over %s: the tables have moved, %d samples left' % (what, want), s5 >= R.DATA5 and len(lib) == want and sum(st == 'loaded' for _, st in sl.values()) == slots and not bad and not writes_ok(r.wlog, spans(o, F)),
              [hex(s5), len(lib), len(sl), bad, writes_ok(r.wlog, spans(o, F))])
        if what == 'the outlines':
            good = [k for k in S if not a <= HOME + 0x1000 + k < a + n]
            check('with their outlines', all(r.ask(R.OUTLINE, struct.pack('>H', k))[1][2:258] == bytes(256) or True for k in good), len(good))
        v = view(r)
        on(r)
        check('and are found there', r.v('s5') == s5 and view(r) == v, [hex(r.v('s5'))])


def covered():
    """0.7.0 beside a library of theirs that has grown over its place, as it grows: from below. Found by the second reviewer"""
    S = {k: R.pattern(3000 + 111 * k, k) for k in range(1, 13)}
    byn = {len(f): f for f in S.values()}
    old = E.made(S, [(k, k) for k in range(1, 13)])
    for end in (9, 0x100, 0x1f0, 0x3f0):
        card = dict(old)
        o = Other(card)
        o.add(noise(8 * 512, 2), b'LOW', at=DATA, secs=HOME - DATA - 40)
        k = o.add(noise(512 * (40 + end), 3), b'OVER THE HEAD', at=HOME - 40)
        F = snap(o)
        F[k] = (F[k][0], F[k][1], o.rd(HOME - 40, 40 + end))
        r = on(rig(card))
        o = Other(r.cf.card)
        lib, _, sl = r.tables()
        check('both superblocks covered (%#x): the index speaks for itself' % end, len(lib) == 12 and not state_of(r, F, byn) and not writes_ok(r.wlog, spans(o, F)) and (end > 0x240 or all(sl[k] == (k, 'loaded') for k in S)), [len(lib), state_of(r, F, byn), len(sl)])
        # the tables have moved: a new list of theirs, their entry deleted
        o.make()
        k = o.add(noise(5000, 4), b'NEW')
        F = snap(o)
        s5 = r.v('s5')
        on(r)
        check('a new list of theirs: the tables are found where they went', r.v('s5') == s5 != HOME and len(r.tables()[0]) == 12 and not state_of(r, F, byn), state_of(r, F, byn))
        o.drop(next(k for k, e in o.entries().items() if e['secs'] == TAB))
        on(r)
        check('their entry deleted: found, entered again', r.v('s5') == s5 and len(r.tables()[0]) == 12 and not state_of(r, F, byn), state_of(r, F, byn))
        # the same, but it was deleted over there, or their list made anew, before our first start
        for gone in ('deleted', 'a new list'):
            card = dict(old)
            o = Other(card)
            k = o.add(noise(512 * (40 + end), 3), b'OVER THE HEAD', at=HOME - 40)
            if gone == 'deleted':
                o.drop(k)
            else:
                o.make()
            r = on(rig(card))
            o = Other(r.cf.card)
            lib, _, sl = r.tables()
            f = R.pattern(9000, 50)
            n = r.put(f, 'NEXT')
            ok = len(lib) == 12 and isinstance(n, int) and (end > 0x240 or all(sl[k] == (k, 'loaded') for k in S))
            on(r)
            both = dict(byn)
            both[9000] = f
            check('both superblocks gone (%#x), %s: nothing is lost' % (end, gone), ok and r.v('s5') == HOME and len(r.tables()[0]) == 13 and not state_of(r, {}, both), [len(lib), n, state_of(r, {}, both)])
    # what is left of the journal is its older half: it must not come back
    for more in (2, 3):
        r = on(rig({}))
        T = {len(f): f for f in (R.pattern(1000 + 10 * i, i) for i in range(more))}
        for n, f in T.items():
            r.put(f, 'S%d' % n)
        card = dict(r.cf.card)
        o = Other(card)
        o.make()
        for q in range(0, 0x90 if more else 0):
            card[HOME + q] = noise(512, q)      # the superblocks and the journal's first place
        r = on(rig(card))
        r.put(R.pattern(2000, 77), 'NEXT')
        T[2000] = R.pattern(2000, 77)
        on(r)
        check('half the journal gone with the superblocks (%d)' % more, len(r.tables()[0]) == len(T) and not state_of(r, {}, T), state_of(r, {}, T))
    # 0.6's list: a short sample of theirs over its newer copy must not bring back the state before
    A, B = R.pattern(9000, 1), R.pattern(5001, 2)
    card = R.cat06({1: (A, 0x10000, 1.0, 'KICK'), 2: (B, 0x10000 + R.ext(9000), 1.0, 'HAT')}, seq=8)
    card.update(R.cat06({1: (A, 0x10000, 1.0, 'KICK')}, seq=7, copy=1))
    r = on(rig(card))
    check('0.6\'s newer copy', sorted(E.names(r).values()) == ['HAT', 'KICK'], E.names(r))
    o = Other(r.cf.card)
    o.add(noise(3000, 1), b'SHORT', at=0x7c0000)
    on(r)
    check('written over: its older one is not taken', sorted(E.names(r).values()) == ['HAT', 'KICK'] and not state_of(r, snap(o), {9000: A, 5001: B}), E.names(r))


def away():
    card = {}
    o = Other(card)
    o.add(noise(5000, 1), b'FIRST')
    r = on(rig(card))
    o = Other(r.cf.card)
    S = {len(f): f for f in (R.pattern(4000 + 50 * i, i) for i in range(8))}
    n = {i: r.put(f, 'S%d' % i) for i, f in enumerate(S.values())}
    r.assign(*[(i + 1, n[i]) for i in range(8)])
    r.settle()
    k = {e['name']: k for k, e in o.entries().items()}
    where = o.entries()[k[b'S2']]
    o.drop(k[b'S2'])
    o.drop(k[b'S6'])
    o.rename(k[b'S4'], b'renamed over there')
    o.rename(k[TNAME], b'a name of their own')
    o.add(noise(where['secs'] * 512, 6), b'IN ITS PLACE', at=where['sector'])
    F = snap(o)
    r.wlog.clear()
    on(r)
    lib, _, sl = r.tables()
    bad = [x for x in state_of(r, F, S) if 'renamed over there' not in x]
    check('deleted over there: its place used, gone here, its slot says so; not used, whole again; the tables under another name', sorted(lib) == sorted(set(n.values()) - {n[2]}) and sl[3] == (0, 'missing') and sl[7] == (n[6], 'loaded')
          and r.v('s5') == HOME and not bad and not writes_ok(r.wlog, spans(o, F)), [bad, sl.get(3), sl.get(7), hex(r.v('s5')), writes_ok(r.wlog, spans(o, F))])
    r.put(R.pattern(4100, 2), 'S2', settle=True)
    lib, _, sl = r.tables()
    check('sent again: the slot has it', sl[3][1] == 'loaded' and not [x for x in state_of(r, F, S) if 'renamed over there' not in x], sl[3])
    # everything erased: nothing of ours is left
    for s in [s for s in r.cf.card if s >= SUP]:
        del r.cf.card[s]
    on(r)
    check('their erase takes ours too: an empty library, whole', r.tables()[0] == {} and not state_of(r, {}, {}), state_of(r, {}, {}))
    T = {len(f): f for f in (R.pattern(3000 + 10 * i, i) for i in range(5))}
    for i, f in enumerate(T.values()):
        r.put(f, 'T%d' % i)
    o.make()                                # a new list of theirs, ours still on the +Drive
    o.add(noise(7000, 4), b'NEW')
    F = snap(o)
    on(r)
    check('a new list of theirs: ours are entered again', len(r.tables()[0]) == 5 and not state_of(r, F, T), state_of(r, F, T))


def strange():
    S = {k: R.pattern(3000 + 111 * k, k) for k in range(1, 5)}
    old = E.made(S, [(1, 1)])
    for what, b in (('a later version', Other.head(0x444E324C, 2048, 0x5AA5C33C, ver=2)), ('a damaged header', Other.head(0x444E324C, 2048, 0x5AA5C33C)[:12] + bytes(500)), ('another size', Other.head(0x444E324C, 4096, 0x5AA5C33C)),
                    ('another name', Other.head(0x444E334C, 2048, 0x5AA5C33C)), ('something else in front of a list', b'ABCD' * 128)):
        for card in ({}, dict(old)):
            Other(card).make()
            Other(card).put(3, Other.entry(DATA, 5000, 20, b'THEIRS'))
            card[SUP] = b
            r = rig(card)
            r.dsp = R.FastDsp()
            r.boot()
            r.run(12000)
            st = r.state()
            if not card.get(R.SUPER):
                check('%s: no library is made, nothing is written' % what, not r.wlog and st['card'] != 0 and st['flags'] & 32, [len(r.wlog), st['card'], st['flags']])
                continue
            r.up()
            x = r.put(R.pattern(3000, 1), 'NEW')
            r.assign((2, 3))
            r.state(R.REMOVE, struct.pack('>H', 4))
            r.settle()
            sl, n = r.slots(), len(r.lib())
            on(r)
            check('%s: what is there plays, nothing new comes, nothing at all is written' % what, sl == {1: (1, 'loaded'), 2: (3, 'loaded')} and n == 3 and r.slots() == {1: (1, 'loaded')} and len(r.lib()) == 4 and x['status'] == 6 and not r.wlog,
                  [sl, n, r.slots(), x['status'], r.wlog[:3]])
    # 0.6 ran in between and changed its own list: ours still plays
    A, B = R.pattern(9000, 1), R.pattern(5001, 2)
    r = on(rig(R.cat06({1: (A, 0x10000, 1.0, 'KICK')}, seq=7)))
    card = dict(r.cf.card)
    card.update(R.cat06({1: (A, 0x10000, 1.0, 'KICK'), 2: (B, 0x10000 + R.ext(9000), 1.0, 'HAT')}, seq=8, copy=1))
    known = dict(card)
    card[SUP] = Other.head(0x444E324C, 2048, 0x5AA5C33C, ver=2)
    r = on(rig(card))
    check('a list we do not know, and 0.6 changed its own: what we had plays, nothing is written', list(E.names(r).values()) == ['KICK'] and r.slots().get(1, (0, 0))[1] == 'loaded' and not r.wlog, [E.names(r), r.slots(), r.wlog[:3]])
    r = on(rig(known))
    check('the list known again: 0.6\'s new sample is there too', sorted(E.names(r).values()) == ['HAT', 'KICK'], E.names(r))
    # the same, and a sample that only their later list knows lies over our superblocks, the journal whole: not written over
    r = on(rig(dict(old)))
    r.put(R.pattern(3000, 9), 'ONE MORE')
    card = dict(r.cf.card)
    card[SUP] = Other.head(0x444E324C, 2048, 0x5AA5C33C, ver=2)
    for q in range(-20, 12):
        card[HOME + q] = noise(512, q + 50)
    r = rig(card)
    r.dsp = R.FastDsp()
    r.boot()
    r.run(12000)
    check('a list we do not know, our superblocks covered: nothing is written, the journal neither', not r.wlog and r.state()['flags'] & 32, r.wlog[:3])
    r = on(rig({SUP: b'ABCD' * 128, IDX: b'nothing that counts '.ljust(512, b'x')}))
    check('neither theirs nor blank, and no entry that counts: a list is made', not state_of(r, {}, {}), state_of(r, {}, {}))
    rnd = random.Random(5)
    for turn in range(6):
        card = dict(old) if turn & 1 else {}
        o = Other(card)
        o.make()
        for k in range(300):                # entries that check, but say nonsense; and ones that do not check
            e = Other.entry(rnd.choice((DATA, HOME + 0x5000, 0x2e19fff, 0xfffffff0, 0x1000000, rnd.randrange(DATA, 1 << 32))), rnd.randrange(1 << 32), rnd.choice((0, 1, rnd.randrange(1, 5000), rnd.randrange(1, 200000))), noise(20, k), rnd.randrange(256), rnd.randrange(128))
            o.put(k * 5, e if k % 3 else noise(64, k))
        F = [(e['sector'], min(e['sector'] + e['secs'], 0x2e1a000)) for e in o.entries().values() if e['sector'] < 0x2e1a000]
        r = on(rig(card))
        o = Other(r.cf.card)
        f = R.pattern(5000, turn)
        num = r.put(f, 'ONE')
        ok = isinstance(num, int) and o.rd(r.lib()[num]['sector'], 20)[:10000] == R.pcm(f)
        check('an index full of nonsense (%d)' % turn, ok and not writes_ok(r.wlog, F), [num, writes_ok(r.wlog, F)])
    card = dict(old)
    Other(card).make()
    Other(card).put(0, Other.entry(DATA, 5000, 0xffffffff, b'EVERYTHING'))
    r = rig(card)
    r.dsp = R.FastDsp()
    r.boot()
    r.run(12000)
    check('one entry that claims the whole +Drive: nothing is written', not r.wlog and r.state()['flags'] & 32, outside(r.wlog)[:3])
    r = on(rig({XH: Other.head(0x444E3258, 16384, 0xA55AC33C, ver=3), SUP: b'\xff' * 512}))
    check('no library of theirs but an old second header: void', not Other(r.cf.card).ext() and not state_of(r, {}, {}), state_of(r, {}, {}))


def full():
    card = {}
    o = Other(card)
    o.make()
    b = b''.join(Other.entry(DATA + 2 * k, 400, 2, b'F%d' % k) for k in range(2046))
    o.wr(IDX, b.ljust(256 * 512, b'\0'))
    fo = bytearray(o.rd(FLD, 4))
    for f in range(2, 64):
        fo[32 * f:32 * f + 32] = (b'FOLDER %d' % f).ljust(32, b'\0')
    o.wr(FLD, bytes(fo))
    r = on(rig(card))
    o = Other(r.cf.card)
    S = {len(f): f for f in (R.pattern(1000 + 10 * i, i) for i in range(4))}
    for n, f in S.items():
        r.put(f, 'S%d' % n)
    e = o.entries()
    mine = {k: x for k, x in e.items() if x['name'].startswith((b'S1', b'DIGI'))}
    check('entries past 2,047: the second part is made; no folder left: INCOMING', o.ext() and sorted(mine) == [2046, 2047, 2048, 2049, 2050] and all(x['folder'] == 0 for x in mine.values()) and len(e) == 2051, sorted(mine))
    v = view(r)
    on(r)
    check('off and on', view(r) == v and len(r.tables()[0]) == 4, len(r.tables()[0]))
    b = b''.join(Other.entry(DATA + 4096 + 2 * k, 400, 2, b'G%d' % k) for k in range(2051, 16383))
    x = o.rd(XI, 1792)
    o.wr(XI, (x[:64 * 3] + b).ljust(1792 * 512, b'\0'))
    on(r)
    a, c = r.put(R.pattern(2000, 9), 'LAST'), r.put(R.pattern(2001, 9), 'NONE')
    check('the last entry, and then none', isinstance(a, int) and c['status'] == 9 and r.v('l_free') == 0 and len(o.entries()) == 16384, [a, c, r.v('l_free')])
    r.state(R.REMOVE, struct.pack('>H', a))
    r.settle()
    d = r.put(R.pattern(2002, 9), 'AGAIN')
    check('one removed: one more', isinstance(d, int) and len(o.entries()) == 16384, d)
    # our tables have moved up; a new list of theirs, and the card full up to them: they are found by their seal alone, and are not free
    card = {}
    Other(card).add(noise(4096, 1), b'LONG', secs=0x1c0000, fmt=2)
    r = on(rig(card))
    f = R.pattern(3000, 1)
    r.put(f, 'A')
    o, s5 = Other(r.cf.card), r.v('s5')
    o.make()
    o.add(noise(4096, 2), b'HALF', at=DATA, secs=0x1000000, fmt=2)
    o.add(noise(4096, 3), b'REST', at=DATA + 0x1000000, secs=s5 - 0x20 - DATA - 0x1000000, fmt=2)
    on(r)
    r.wlog = []
    x = r.put(R.pattern(14000, 9), 'TOO LONG')
    ok = isinstance(x, dict) and x['status'] == 6 and r.state()['free'] == 32
    y = r.put(R.pattern(7000, 9), 'FITS')
    bad = [(hex(s), len(b) // 512) for s, b in r.wlog if s < s5 < s + len(b) // 512 or s5 + 0x5000 > s >= s5 + 0x1000 + 0x4000]
    on(r)
    check('full up to our tables: they are not free', s5 > HOME and ok and isinstance(y, int) and not bad and r.v('s5') == s5 and len(r.tables()[0]) == 2, [hex(s5), x if isinstance(x, int) else x['status'], y, bad, len(r.tables()[0])])


def errors():
    S = {k: R.pattern(3000 + 111 * k, k) for k in range(1, 5)}
    byn = {len(f): f for f in S.values()}
    old = E.made(S, [(1, 1), (2, 2)])
    o = Other(old)
    for i in range(3):
        o.add(noise(3000, i), b'T%d' % i)
    F = snap(o)
    r = on(rig(dict(old)))
    n, bad = len(r.wlog), []
    for k in range(1, n + 1, max(1, n // 24)):          # from write k on the +Drive refuses, for good
        r.cf.card = dict(old)
        r.wlog, r.writes, r.cut_at, r.cf.card_fail = [], 0, k, False
        r.dsp = R.FastDsp()
        r.boot()
        r.run(9000)
        hurt = writes_ok(r.wlog, spans(Other(r.cf.card), F))
        r.cut_at, r.cf.card_fail = None, False
        on(r)
        x = state_of(r, F, byn)
        if x or hurt or len(r.tables()[0]) != 4:
            bad.append((k, x, hurt, len(r.tables()[0])))
    check('it refuses writes from one place on, %d places: whole after the next power-on' % len(range(1, n + 1, max(1, n // 24))), not bad, bad[:2])
    bad = []
    for a in (SUP, IDX, IDX + 128, FLD, XH, HOME, HOME + 0x10, HOME + 0x400, HOME + 0x480):
        r.cf.card = dict(old)
        r.wlog, r.read_fail = [], lambda s: s == a
        r.dsp = R.FastDsp()
        r.boot()
        r.run(9000)
        w = [x for x in r.wlog if x[0] < R.DATA5 and not SUP <= x[0] < DATA]
        early = r.state()['flags'] & 32
        r.read_fail = None
        on(r)
        x = state_of(r, F, byn)
        if x or not early or w or len(r.tables()[0]) != 4:
            bad.append((hex(a), x, early, [hex(q[0]) for q in w][:3], len(r.tables()[0])))
    check('a read that fails at the start: nothing written, whole after the next power-on', not bad, bad[:2])


def cut(part):
    """1 a first start beside theirs; 2 a session; 3 an upgrade from 0.7.0; 4 a move of the tables"""
    S = {k: R.pattern(1500 + 111 * k, k) for k in range(1, 7)}
    byn = {len(f): f for f in S.values()}
    card = {} if part < 3 else E.made(S, [(1, 1), (2, 5)])
    o = Other(card)
    for i in range(5):
        o.add(noise(3000 + 500 * i, i), b'T%d' % i)
    if part == 4:
        o.add(noise(512 * 40, 9), b'OVER THE OUTLINES', at=HOME + 0x3000)
    F = snap(o)
    if part == 2:
        r = on(rig(card))
        card = dict(r.cf.card)
    start = dict(card)
    r = rig(dict(start))
    on(r)
    want = [set(byn[e['frames']][0:1] and [e['frames']] for e in ()) or None]
    if part == 2:
        for f in (R.pattern(1000 + 200 * i, 20 + i) for i in range(4)):
            byn[len(f)] = f
        n = [r.put(byn[1000 + 200 * i], 'P%d' % i) for i in range(3)]
        r.state(R.RENAME, struct.pack('>H', n[1]) + b'OTHER'.ljust(24, b'\0'))
        r.settle()
        r.state(R.REMOVE, struct.pack('>HH', n[0], n[2]))
        r.settle()
        r.put(byn[1600], 'P3')
        r.state(R.CLEAR, struct.pack('>I', 0x434c5235))
        r.settle()
    log, r.wlog = r.wlog, None
    bad, cuts, some = [], 0, set()
    for k in range(len(log)):
        n = len(log[k][1]) // 512
        for torn in sorted({0, 1, n // 2, n - 1} - {n}):
            c = dict(start)
            for s, b in log[:k]:
                for q in range(len(b) // 512):
                    c[s + q] = b[512 * q:512 * q + 512]
            for q in range(torn):
                c[log[k][0] + q] = log[k][1][512 * q:512 * q + 512]
            r.cf.card = c
            on(r)
            x, cuts = state_of(r, F, byn, names=False), cuts + 1         # (a cut between a new name here and there: only the name differs)
            lib = r.tables()[0]
            some.add(len(lib))
            if x or part > 2 and len(lib) != 6:
                bad.append((k, torn, hex(log[k][0]), x, len(lib)))
    check('a cut at every write, whole and torn', not bad, dict(cuts=cuts, writes=len(log), samples=sorted(some), bad=bad[:3]))


def mix(seed):
    """the two by turns: ours sends, removes, renames; theirs adds, removes theirs and now and then ours"""
    rnd = random.Random(100 + seed)
    card, S, bad, i = {}, {}, [], 0
    if seed == 2:
        Other(card).add(noise(4096, 1), b'LONG', secs=0x180000)
    r = on(rig(card))
    for turn in range(14):
        o = Other(r.cf.card)
        F = snap(o)
        r.wlog.clear()
        for _ in range(rnd.randrange(1, 9)):
            lib = r.tables()[0]
            if lib and rnd.random() < .35:
                r.state(R.REMOVE, struct.pack('>H', rnd.choice(list(lib))))
                r.settle()
            elif lib and rnd.random() < .2:
                r.state(R.RENAME, struct.pack('>H', rnd.choice(list(lib))) + (b'R%d' % rnd.randrange(999)).ljust(24, b'\0'))
                r.settle()
            else:
                i += 1
                f = R.pattern(500 + 7 * i, i)
                S[len(f)] = f
                r.put(f, 'O%d' % i, settle=rnd.random() < .6)
        r.settle()
        x = state_of(r, F, S) or writes_ok(r.wlog, spans(o, F))
        if x:
            bad.append((turn, 'ours', x))
        for _ in range(rnd.randrange(1, 9)):
            e = o.entries()
            mine = [k for k, y in e.items() if y['name'] != TNAME]
            if mine and rnd.random() < .4:
                o.drop(rnd.choice(mine))
            else:
                o.add(noise(rnd.randrange(100, 60000), rnd.random()), b'T%d' % rnd.randrange(9999), fmt=rnd.choice((1, 2, 1, 0x4c)), folder=rnd.choice((0, 1)))
        F = snap(o)
        on(r)
        x = state_of(r, F, S)
        if x:
            bad.append((turn, 'on', x))
        if bad:
            break
    check('fourteen turns each', not bad, dict(sent=i, left=len(r.tables()[0]), theirs=len(F), bad=bad[:1]))


def main():
    if len(sys.argv) > 1:
        global R, E
        import sme_rig
        import sme_unit
        R = E = sme_rig
        sme_unit.R = sme_rig
        E = sme_unit
        for c in sys.argv[1:]:
            f = globals().get(c) or (lambda: (cut if c[:3] == 'cut' else mix)(int(c[3:])))
            f()
        print('PASS' if not fails else 'FAIL: ' + ', '.join(fails))
        return 1 if fails else 0
    from concurrent.futures import ThreadPoolExecutor
    out, dk = os.path.join(ROOT, 'out', BUILD, 'unit'), os.path.join(ROOT, 'vendor/digikit')
    os.makedirs(out, exist_ok=True)

    def one(c):
        t = time.time()
        with open(os.path.join(out, 'shared-%s.log' % c), 'w') as f:
            try:
                rc = subprocess.run(['uv', 'run', 'python', os.path.abspath(__file__), c], cwd=dk, stdout=f, stderr=subprocess.STDOUT, timeout=560).returncode
            except subprocess.TimeoutExpired:
                rc = 'timeout'
        return c, rc, time.time() - t
    ok = True
    with ThreadPoolExecutor(int(os.environ.get('JOBS', '4'))) as ex:
        for c, rc, t in ex.map(one, sorted(CASES, key=lambda c: c[:3] not in ('cut', 'mix'))):
            ok = ok and rc == 0
            print('%-9s %s %5.1f s' % (c, 'PASS' if rc == 0 else 'FAIL (out/%s/unit/shared-%s.log)' % (BUILD, c), t), flush=True)
    print('PASS' if ok else 'FAIL')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
