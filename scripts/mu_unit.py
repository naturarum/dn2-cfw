#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""MULTI's part of sample-store 1.3 (notes/MSM1-multi-sample-study.md section 11), the mod's real code on scripts/sme_rig.py's machine, a case at
a time or all of them, four at a time. SAMPLER's part has its own suite, scripts/sme_unit.py.

    scripts/mu_unit.py                every case, each in a process of its own (under a minute)
    scripts/mu_unit.py CASE ...       these, one after another, here

  store      a multi-sample sent, listed, read back; its slot, its zones' table and key map; samples and multi-samples keep to
             their slots; renamed, swapped, removed; after power off and on
  refuse     one that is none: refused while it is sent; one with a table that makes no sense: out, and never named to the DSP; damaged on the
             +Drive: out, the others play
  choice     the zone by key and velocity, round robin, chance, PLAY's five; p-locks and the LFO on MULT; the sound's own transposition;
             silence; the frame interrupt's time at its worst
  play       the real sound engine (MS2A in sharcvm): what the store names, bit for bit the model; heard without a slot; its slot emptied
  project    the slots in a project's file, a new project, presets and kits with both machines, a sound put on a track
  loader     the playing kit's first; another project in the middle of a load; the +Drive's browser moving on; no room
  cut1..2    a power cut at every +Drive write of a session with multi-samples: the state before or after, each whole
  back       the +Drive given to 1.2's store (RV06, DW08) and back: nothing of the multi-samples is lost
  preempt    the loader stopped anywhere while notes start: what is named to the DSP is always what the DSP has
The second review's findings (28 Dec 2026), each once a fault:
  crowd      (with that review) a random session in a sound memory of 1 MB: slots, listening, sounds without a slot, samples removed and sent again,
             new projects, all mixed; at every rest: it does come to rest, every slot loaded and right, no table and no place lost or used twice
  tables     more multi-samples in a session than there are tables: one after another in a slot, two projects with 75 each, 127 slots and one heard
  listen     a sound memory of 1 MB: a multi-sample under the browser's bar never moves a sample of the project; a slot comes before it; a sample
             that is listened to and a slot that needs its room do not take turns for ever; one that found no room is asked for again
  asks       a sound that names a sample that is gone; two tracks with a multi-sample each and no slot, played in turns; a note as the bar moves
  during     a transfer's end, a new name and a slot's change in the middle of a long load: on the +Drive before it ends, and under the project
             that is loading, whose slot the OS names only after its list
  samename   a power cut at every write while a project loads that has the same name as the one before; and in a new project
  cutload    a power cut at every +Drive write of a session that goes on while a large multi-sample loads
  words      SAMP's and MULT's word left in a sound of the other machine; STRT and names as each machine reads them
"""
import json
import os
import pickle
import struct
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CASES = ('play', 'preempt', 'crowd', 'store', 'refuse', 'choice', 'project', 'loader', 'cut1', 'cut2', 'back', 'tables', 'listen', 'asks', 'during', 'during2', 'samename', 'cutload', 'words')         # crowd and listen: a sound memory of 1 MB
BUILD = os.environ.get('SM_UNIT_BUILD', 'SMJT')
sys.path[:0] = [HERE, os.path.join(ROOT, 'tools/dspsplice')]
sys.dont_write_bytecode = True
fails = []
MULTI = 1024
FR, RAW, SMO, MOD, DDA0, DD40, SNOTE = 0x80005e60, 0x80003b12, 0x8000de60, 0x800068e4, 0x8000dda0, 0x8000dd40, 0x80007677


def check(name, cond, row=''):
    if not cond:
        fails.append(name)
    print(('ok   ' if cond else 'FAIL ') + name, (json.dumps(row, default=str) if row != '' else '')[:900], flush=True)


def zones():
    """verify_msm1's five zones, then two velocity layers, a round of three on one key, and two halves by chance"""
    import math
    z = VS.test_zones()
    z[4] = dict(z[4], hi=83, vhi=63)
    ramp = [((i * 7919) % 40001) - 20000 for i in range(1201)]
    tri = [(abs((i % 200) - 100) - 50) * 300 for i in range(1500)]
    saw = [((i % 160) - 80) * 200 for i in range(1300)]
    sq = [9000 if (i // 60) % 2 else -9000 for i in range(1100)]
    sine2 = [int(round(12000 * math.sin(2 * math.pi * 880 * i / 48000))) for i in range(2000)]
    z += [dict(lo=73, hi=83, vlo=64, vhi=127, frames=ramp),
          dict(lo=84, hi=84, frames=tri, rr=1 | 3 << 8), dict(lo=84, hi=84, frames=saw, rr=2 | 3 << 8),
          dict(lo=84, hi=84, frames=sq, rr=3 | 3 << 8),
          dict(lo=85, hi=127, frames=sine2, rr=0 << 16 | 128 << 24), dict(lo=85, hi=127, frames=tri, rr=128 << 16 | 255 << 24)]
    return z


def words_of(piece):
    return list(struct.unpack('<%dh' % (len(piece) // 2), piece))


def put(r, pack, name='PACK', folder=0, **k):
    """a multi-sample into the library -> its number"""
    return r.put(words_of(pack), name, folder, kind=2, outline=bytes(256), hz=struct.unpack_from('<I', pack, 8)[0], **k)


def has(r, n, piece):
    """the DSP has this multi-sample at entry n, and the store its table"""
    off, fr, _ = r.dir(n)
    z = r.cf.call('sms_zones', LISTNUM(r, n))
    return 2 * fr == len(piece) and off >= 0x10000 and r.dsp.read(off, len(piece)) == piece and z != 0 \
        and bytes(r.uc.mem_read(z, 64 + 32 * struct.unpack_from('<I', piece, 8)[0])) == piece[:64 + 32 * struct.unpack_from('<I', piece, 8)[0]]


def LISTNUM(r, n):
    return struct.unpack('>H', bytes(r.uc.mem_read(R.REGION + 0x40000 + 32 * n, 2)))[0]


def note(r, v, key, vel=100, word=0x0108, play=4, strt=0.0, tune=64.0, lev=100.0, trig=True, mod=None, sound_note=0, track=0, typ=6, run=True):
    """a frame in which voice v (of MULTI) has these knobs, and starts a note; -> its row, eight words"""
    raw = {0: int(tune * 256), 1: play << 8, 2: 0x5a5a, 3: word, 4: int(strt * 256), 5: 0x5a5a, 6: 0x5a5a, 7: int(lev * 256)}
    uc = r.uc
    for k in range(8):
        i = 42 + 101 * v + k
        uc.mem_write(RAW + 0xca * v + 2 * (25 + k), struct.pack('>H', raw[k]))
        uc.mem_write(SMO + 4 * i, struct.pack('>I', raw[k] << 16))
        uc.mem_write(MOD + 2 * i, struct.pack('>H', max(0, min(0x7fff, raw[k] + (mod or {}).get(k, 0)))))
    uc.mem_write(FR + 0x94 + 2 * v, struct.pack('>H', typ))
    uc.mem_write(DDA0 + 4 * v, struct.pack('>I', key << 16))
    uc.mem_write(DD40 + 2 * v, struct.pack('>H', vel << 8))
    uc.mem_write(SNOTE + 0x99 * v, struct.pack('b', sound_note))
    uc.mem_write(0x40288305 + 0x14 * v, struct.pack('b', track))
    uc.mem_write(FR + 0x22, struct.pack('>H', (1 << v) if trig else 0))
    if run:
        r.frame()
        uc.mem_write(FR + 0x22, b'\0\0')
        return row(r, v)


def row(r, v):
    return struct.unpack('>8H', bytes(r.uc.mem_read(FR + 0xda + 0x92 * v, 16)))


def mvoice(r, v):
    a, z = struct.unpack('>2I', bytes(r.uc.mem_read(R.REGION + 0x1100 + 8 * v, 8)))
    return a & 0xffff, a >> 16, z


def view(r):
    lib, folders, sl = r.tables()
    return dict(lib={n: {k: v for k, v in e.items() if k not in ('sector', 'birth')} for n, e in lib.items()}, folders=folders, slots=sl)


def fresh(card=None):
    r = R.Rig(card=card, dsp=R.FastDsp())
    r.boot()
    r.up()
    return r


def again(r):
    r.dsp = R.FastDsp()
    r.boot()
    r.up()


# ---------------------------------------------------------------- cases

def store():
    r = fresh()
    big, small = VS.extent(zones(), 'BIG'), VS.extent(zones()[:3], 'SMALL')
    A = R.pattern(9000, 1)
    a, m, s = r.put(A, 'ALPHA'), put(r, big, 'BIG PIANO'), put(r, small, 'SMALL ONE')
    L = r.lib()
    check('sent and listed', all(isinstance(x, int) for x in (a, m, s)) and (L[m]['kind'], L[m]['frames'], L[m]['hz'], L[m]['name']) == (2, len(big) // 2, 11, 'BIG PIANO')
          and R.on_card(r.cf.card, L[m]['sector'], len(big) // 512) == big and L[s]['kind'] == 2 and r.state()['version'] == 11, L[m])
    st, b = r.ask(R.READ, struct.pack('>HIH', m, 0, 208))
    check('its head read back', st == 0 and b[6:] == big[:416])
    x = [r.assign((MULTI + 1, m)), r.assign((MULTI + 127, s)), r.assign((1, a)), r.assign((MULTI + 2, a)), r.assign((2, m)), r.assign((MULTI, m)), r.assign((1152, m)),
         r.state(R.SWAP, struct.pack('>HH', 1, MULTI + 1))['status'], r.cf.call('sms_put_slot', 5, m), r.cf.call('sms_put_slot', MULTI + 5, a)]
    r.settle()
    sl = r.slots()
    check('each to its own slots', x == [0, 0, 0, 7, 7, 1, 1, 1, 7, 7] and sl == {1: (a, 'loaded'), MULTI + 1: (m, 'loaded'), MULTI + 127: (s, 'loaded')} and r.dir_ok(), (x, sl))
    z = r.cf.call('sms_zones', m)
    km = struct.unpack('>128H', bytes(r.uc.mem_read(0x47100000 + 256 * ((z - 0x46e80000) // 0x5000), 256)))
    want = [next((i for i, q in enumerate(zones()) if q.get('lo', 0) <= k <= q.get('hi', 127)), 0xffff) for k in range(128)]
    check('in the DSP, with its table and key map', has(r, MULTI + 1, big) and has(r, MULTI + 127, small) and r.holds(1, A) and list(km) == want
          and r.cf.call('sms_zones', a) == 0 and r.cf.call('sms_zones', 999) == 0)
    y = [r.cf.call('sms_num_of', w) for w in (0x0108, 0x7f08, 0x0208, 0x0100, 0x0008)] + [r.cf.call('sms_first_free', q) for q in (1, MULTI + 1, MULTI + 127)] + [r.cf.call('sms_slot_of', q) for q in (a, m)]
    check('for the screens', y == [m, s, 0, a, 0, 2, MULTI + 2, MULTI + 2, 1, MULTI + 1], y)
    e = [r.state(R.RENAME, struct.pack('>H', m) + b'GRAND'.ljust(24, b'\0'))['status'], r.state(R.SWAP, struct.pack('>HH', MULTI + 1, MULTI + 9))['status']]
    r.settle()
    st, b = r.ask(R.SLOT, struct.pack('>H', MULTI + 9))
    check('renamed, swapped', e == [0, 0] and r.slots()[MULTI + 9] == (m, 'loaded') and MULTI + 1 not in r.slots() and has(r, MULTI + 9, big) and r.dir(MULTI + 1)[1] == 0
          and b[16:21] == b'GRAND' and struct.unpack('>I', b[12:16])[0] == 11, b[:33].hex())
    v = view(r)
    again(r)
    check('after power off and on', view(r) == v and has(r, MULTI + 9, big) and has(r, MULTI + 127, small) and r.holds(1, A))
    r.state(R.REMOVE, struct.pack('>H', m))
    r.settle()
    n = put(r, big, 'BACK')
    check('removed; sent again, its slot has it', r.slots()[MULTI + 9] == (n, 'loaded') and has(r, MULTI + 9, big) and n != m, r.slots())
    r.assign((MULTI + 9, 0), (MULTI + 127, 0))
    r.settle()
    check('slots emptied', r.dir(MULTI + 9)[1] == r.dir(MULTI + 127)[1] == 0 and r.cf.call('sms_zones', n) == 0 and r.slots() == {1: (a, 'loaded')})
    # all 127 slots
    many = [put(r, VS.extent([dict(lo=0, hi=127, frames=R.pattern(700 + 2 * k, k))], 'M%d' % k), 'M%d' % k) for k in range(20)]
    for i in range(0, 127, 60):
        r.assign(*[(MULTI + q, many[q % 20]) for q in range(1 + i, min(128, 61 + i))])
    r.settle()
    of = [r.uc.mem_read(r.cf.mp['zt_of'] + 2 * q, 2) for q in range(1, 128)]
    check('127 slots', len(r.slots()) == 128 and all(x[1] == 'loaded' for x in r.slots().values()) and all(bytes(q) != b'\0\0' for q in of) and r.state()['flags'] == 0)


def refuse():
    r = fresh()
    good = VS.extent(zones()[:3], 'GOOD')
    g = put(r, good, 'GOOD')
    r.assign((MULTI + 1, g))
    r.settle()
    before = view(r)
    bad = bytearray(good)
    bad[1] ^= 0x20
    x = put(r, bytes(bad))
    ab = r.state(R.ABORT)['status']
    r.settle()
    long_ = bytearray(good)
    struct.pack_into('<I', long_, 12, len(good) + 512)
    y = put(r, bytes(long_))
    r.state(R.ABORT)
    r.settle()
    check('no multi-sample: refused while it is sent', x['status'] == 1 and ab == 0 and y['status'] == 1 and view(r) == before and r.state()['flags'] == 0, (x, y))
    wild = []
    for what, at, fmt, val in (('zones 0', 8, '<I', 0), ('zones 513', 8, '<I', 513), ('low key order', 64, 'B', 60), ('high under low', 65 + 32, 'B', 40), ('velocity', 66, 'B', 100),
                               ('frames past the end', 64 + 32 + 8, '<I', 9000), ('sound in the table', 68, '<I', 64), ('odd place', 68, '<I', 514), ('rate 0', 64 + 12, '<f', 0.0), ('rate infinite', 64 + 12, '<f', float('inf')),
                               ('level not a number', 64 + 20, '<f', float('nan')), ('level 17', 64 + 20, '<f', 17.0), ('tracking -17', 64 + 28, '<f', -17.0)):
        b = bytearray(good)
        struct.pack_into(fmt, b, at, val)
        if what == 'velocity':
            b[67] = 50
        wild.append((what, put(r, bytes(b), what[:20].upper())))
    r.assign(*[(MULTI + 10 + i, q) for i, (_, q) in enumerate(wild)])
    r.settle()
    sl = r.slots()
    rows = [note(r, 5, 40, word=R.word(MULTI + 10 + i)) for i in range(len(wild))]
    check('a table that makes no sense: out', all(sl[MULTI + 10 + i][1] == 'bad' for i in range(len(wild))) and all(q[3] == 0 for q in rows) and all(r.dir(MULTI + 10 + i)[1] == 0 for i in range(len(wild)))
          and sl[MULTI + 1] == (g, 'loaded') and note(r, 5, 40)[3] == MULTI + 1, [w for i, (w, _) in enumerate(wild) if sl[MULTI + 10 + i][1] != 'bad'])
    edge = bytearray(good)
    struct.pack_into('<3f', edge, 64 + 12, 65536.0, 0.0, 16.0)
    struct.pack_into('<f', edge, 64 + 28, -16.0)
    struct.pack_into('<I', edge, 64 + 16, 0)
    e = put(r, bytes(edge), 'EDGES')
    r.assign((MULTI + 2, e))
    r.settle()
    check('the ranges\' own ends are fine', r.slots()[MULTI + 2] == (e, 'loaded'))
    # damaged on the +Drive after it was sent: in its table, in its sound
    two = [put(r, VS.extent(zones()[:2], n), n) for n in ('TABLE', 'SOUND')]
    r.assign((MULTI + 3, two[0]), (MULTI + 4, two[1]))
    r.settle()
    L = r.lib()
    for num, off, x in ((two[0], 0, 1), (two[1], 3, 0x20)):          # not the same bit: one up and one down cancel in the sum of the two
        q = L[num]['sector'] + off
        b = bytearray(r.cf.card[q])
        b[40] ^= x
        r.cf.card[q] = bytes(b)
    again(r)
    sl = r.slots()
    check('damaged on the +Drive: only these are out', sl[MULTI + 3][1] == sl[MULTI + 4][1] == 'bad' and sl[MULTI + 1][1] == sl[MULTI + 2][1] == 'loaded' and has(r, MULTI + 1, good)
          and note(r, 5, 40, word=R.word(MULTI + 4))[3] == 0 and all(x == 0 for x in (r.cf.call('sms_zones', two[0]), r.cf.call('sms_zones', two[1]))), {n - MULTI: x for n, x in sl.items()})
    free = [struct.unpack('>H', bytes(r.uc.mem_read(r.cf.mp['zt_num'] + 2 * i, 2)))[0] for i in range(128)]
    check('no table is left behind', sorted(x for x in free if x) == sorted((g, e)), [x for x in free if x])


def choice():
    from unicorn import UC_HOOK_CODE
    r = fresh()
    Z = zones()
    p = VS.extent(Z, 'PACK')
    m, a = put(r, p), r.put(R.pattern(3000, 1), 'A')
    r.assign((MULTI + 1, m), (1, a))
    r.settle()
    exp = [(30, 100, 0, 3), (50, 100, 1, 3), (65, 100, 2, 2), (72, 100, 3, 3), (80, 20, 4, 3), (80, 63, 4, 3), (80, 64, 5, 3), (80, 127, 5, 3), (0, 1, 0, 3), (47, 0, 0, 3), (48, 127, 1, 3)]
    got = [(k, v, q[2], q[1] >> 8) for k, v, q in ((k, v, note(r, 5, k, v)) for k, v, _, _ in exp)]
    check('by key and velocity; AUTO as each zone says', got == exp and all(note(r, 5, k)[3] == MULTI + 1 for k in (0, 127)), [x for x in zip(got, exp) if x[0] != x[1]][:3])
    f = [note(r, 5, 65, play=q)[1] >> 8 for q in range(4)]
    rr = [note(r, 5, 84)[2] for _ in range(7)]
    rnd = [note(r, 5, 100)[2] for _ in range(400)]
    check('PLAY forced; a round; chance', f == [0, 1, 2, 3] and rr == [6, 7, 8, 6, 7, 8, 6] and set(rnd) == {9, 10} and 120 < rnd.count(9) < 280, dict(play=f, round=rr, zone9_of_400=rnd.count(9)))
    q = note(r, 5, 65, tune=70.5, strt=33.25, lev=90.0)
    kept = note(r, 5, 30, trig=False)
    check('the other knobs; no new choice without a trigger', q[:5] == (int(70.5 * 256), 2 << 8, 2, MULTI + 1, int(33.25 * 256)) and q[5:] == (0, 0, 90 << 8) and kept[1:4] == q[1:4] and mvoice(r, 5) == (m, 65, 2), (q, kept))
    note(r, 5, 65)
    r.assign((MULTI + 3, m))
    r.settle()
    lo = [note(r, 5, 65, word=w, mod={3: d})[3] - MULTI for w, d in ((0x0108, 0), (0x0208, 0), (0x0208, 0x100), (0x0208, -0x100), (0x0108, 0x1ff), (0x0308, -0x7fff), (0x0100, 0), (0x0300, 0))]
    check('MULT: slots, locks, the LFO', lo == [1, -MULTI, 3, 1, 3, -MULTI, 1, 3], lo)
    t = [note(r, 5, k, 100, sound_note=n)[2] for k, n in ((60, 12), (72, -12), (30, -60), (84, -4))] + [note(r, 5, 100, 100, sound_note=60)[2] in (9, 10), note(r, 5, 80, 100, sound_note=4)[2] in (6, 7, 8)]
    check('the note that sounds: the sound\'s transposition counts', t == [3, 2, 0, 5, True, True], t)
    off = [note(r, 5, 65, word=w)[3] for w in (0, 0x0008, 0x0508, 0x7f08, 0x0080, R.direct(9999))]
    r.uc.mem_write(FR + 0xda + 0x92 * 6, bytes(16))
    note(r, 5, 65)
    check('nothing there: silence; no other voice\'s row touched', off == [0] * 6 and row(r, 6) == (0,) * 8 and mvoice(r, 5)[0] == m, off)
    check('SAMPLER beside it', note(r, 4, 60, word=0x0100, typ=5)[3] == 0x0100 and note(r, 4, 60, word=0x0108, typ=5)[3] == 0x0100)
    # the time in the frame interrupt at its worst: sixteen notes in one frame, each trying 64 zones
    deep = [dict(lo=0, hi=127, vlo=0, vhi=0, frames=[0, 0, 0, 0]) for _ in range(63)] + [dict(lo=0, hi=127, vlo=1, vhi=127, frames=Z[0]['frames'])]
    d = put(r, VS.extent(deep, 'DEEP'), 'DEEP')
    r.assign((MULTI + 2, d))
    r.settle()
    count = [0]
    hook = r.uc.hook_add(UC_HOOK_CODE, lambda u, a_, sz, d_: count.__setitem__(0, count[0] + 1))
    r.uc.ctl_flush_tb()                     # what ran before was translated without the hook

    def frame16(typ, trig, w):
        for v in range(16):
            note(r, v, 40 + 3 * v, word=w, typ=typ, run=False)
        r.uc.mem_write(FR + 0x22, struct.pack('>H', 0xffff if trig else 0))
        count[0] = 0
        r.cf.call('smps_frame', 0xa80, R.U.TX_BUF)
        return count[0]
    none, sampler, held = frame16(0, False, 0), frame16(5, True, 0x0100), frame16(6, False, 0x0208)
    usual, worst = frame16(6, True, 0x0108), frame16(6, True, 0x0208)
    zs = [row(r, v)[2] for v in range(16)]
    r.uc.hook_del(hook)
    r.uc.ctl_flush_tb()
    check('the frame interrupt', zs == [63] * 16 and none > 100 and usual > none and worst > usual and worst - none < 40000, dict(no_sample_voice=none, sampler_16_notes=sampler, multi_16_sounding=held, multi_16_notes=usual, multi_16_notes_of_64_zones=worst))


def play():
    import verify_multi as VM
    d = R.RealDsp()
    r = R.Rig(dsp=d, link=False)
    r.boot()
    r.up()
    Z = zones()
    p, q = VS.extent(Z, 'PACK'), VS.extent(Z[:3], 'THREE')
    A = R.pattern(4000, 1)
    m, g, a = put(r, p), put(r, q, 'GUEST'), r.put(A, 'ALPHA')
    r.assign((MULTI + 1, m), (1, a))
    r.settle()
    ref, _ = R.S.make('RC9E')

    def sounds(piece, key, vel=100, at=None, blocks=40, **kw):
        w = note(r, 5, key, vel, **kw)
        r.uc.mem_write(FR + 0x94 + 10, b'\0\0')
        n = w[3]
        VM.REG.clear()
        VM.REG[r.dir(n)[0]] = n
        k = dict(enumerate(w))
        x = VM._play(d.d, ref, d.sym, {13: (6, (key << 8) if at is None else at, k, VM.Model({r.dir(n)[0]: piece}))}, blocks)
        return n >= MULTI and x['mismatches'] == 0 and x['peak'] > 0.02, dict(zone=w[2], peak=x['peak'], wrong=x['mismatches'])
    out = {name: sounds(p, key, vel, **kw) for name, key, vel, kw in (
        ('zone 0', 40, 100, {}), ('a loop', 64, 100, {}), ('the loop played once', 64, 100, dict(play=3)), ('reversed loop', 64, 100, dict(play=1)), ('fixed pitch', 72, 100, {}),
        ('soft', 80, 30, {}), ('loud', 80, 110, {}), ('round robin', 84, 100, {}), ('from a third', 40, 100, dict(strt=40.0)), ('reverse', 50, 100, dict(play=0)))}
    glide = sounds(p, 64, 100, at=(52 << 8) + 128)
    check('what the store names, bit for bit', all(x[0] for x in out.values()) and glide[0] and glide[1]['zone'] == 2, dict({k: x[1] for k, x in out.items()}, glide=glide[1]))
    n0 = note(r, 5, 40, word=R.direct(g))[3]
    r.settle()
    y = sounds(q, 40, word=R.direct(g))
    r.cf.call('sms_hear', 3, 0x0108, R.direct(g))
    h = [note(r, 5, 40, word=0x0108, track=3)[3], note(r, 5, 40, word=0x0108, track=4)[3]]
    r.cf.call('sms_hear', -1, 0, 0)
    check('without a slot: silent, then heard', n0 == 0 and y[0] and h == [MULTI, MULTI + 1], (n0, y, h))
    # its slot emptied while it plays
    V4 = R.V4
    w = dict(enumerate(note(r, 5, 64)))
    r.uc.mem_write(FR + 0x94 + 10, b'\0\0')
    V4.set_voice(d.d.frame, 13, 64 << 8, w, True, typ=6)
    r.run(1)
    V4.set_voice(d.d.frame, 13, 64 << 8, w, False, typ=6)
    r.run(3)
    on = lambda: d.d.vm.rd32(V4.ENG_AT + V4.EV0 + V4.EV * 13)
    s0 = on()
    r.assign((MULTI + 1, 0))
    r.settle(first=60)
    check('its slot emptied: the voice ends', s0 == 1 and on() == 0 and r.dir(MULTI + 1)[1] == 0 and r.holds(1, A))


def project():
    r = fresh()
    P = SU.Proj(r)
    pk = {k: VS.extent([dict(lo=0, hi=127, frames=R.pattern(1500 + 300 * k, k))], 'P%d' % k) for k in range(1, 5)}
    num = {k: put(r, b, 'P%d' % k) for k, b in pk.items()}
    S = R.pattern(4000, 9)
    a = r.put(S, 'A')
    r.assign((MULTI + 1, num[1]), (MULTI + 50, num[2]), (MULTI + 127, num[3]), (7, a))
    r.settle()
    P.load(SU.make_stored({(0, 0): (6, 0x0108)}))
    one, v1 = P.save(), r.slots()
    lst, wrong = SU.file_list(one)
    check('in the project\'s file', wrong == 0 and set(lst) == {7, MULTI + 1, MULTI + 50, MULTI + 127} and lst[MULTI + 50][2] == len(pk[2]) // 2, sorted(lst))
    r.cf.call('smps_project_new')
    r.settle()
    e = r.slots()
    silent = note(r, 5, 40)[3]
    P.load(one)
    P.unpack()
    m0 = [r.v('mute'), note(r, 5, 40)[3]]
    r.settle()
    check('a new one is empty; loaded again: as it was', e == {} and silent == 0 and m0 == [1, 0] and r.slots() == v1 and has(r, MULTI + 1, pk[1]) and has(r, MULTI + 127, pk[3]) and note(r, 5, 40)[3] == MULTI + 1)
    # a record of a multi-sample's slot that names a sample's number (a file from another unit): found by its sound, never the sample
    r.uc.mem_write(P.AT, one)
    b = bytearray(one)
    o = SU.KITS + SU.KSZ * 102 + SU.TAIL + 32 * 4                 # n = 1025
    assert struct.unpack('>H', b[o:o + 2])[0] == num[1]
    b[o:o + 2] = struct.pack('>H', a)
    import zlib
    t = SU.KITS + SU.KSZ * 102 + SU.TAIL
    b[t + 324:t + 328] = struct.pack('>I', zlib.crc32(bytes([102]) + bytes(b[t:t + 320])))
    P.load(bytes(b))
    P.unpack()
    r.settle()
    check('another unit\'s numbers', r.slots() == v1, r.slots())

    # presets and kits
    def record(typ, w):
        q = bytearray(364)
        q[0:4] = struct.pack('>I', 3)
        q[5:13] = b'\xbe\xef\xba\xce\0\0\0\3'
        q[5 + 0x64:5 + 0x66] = struct.pack('>H', w)
        q[5 + 0xf4] = typ
        return bytes(q)

    def do(fn, q):
        r.uc.mem_write(SU.SND_AT, q)
        r.cf.call(fn, SU.SND_AT)
        return bytes(r.uc.mem_read(SU.SND_AT, len(q)))
    samp = lambda q, at=5: struct.unpack('>H', q[at + 0x64:at + 0x66])[0]
    w50 = R.word(MULTI + 50)
    disk = do('smps_preset_write', record(6, w50))
    same = do('smps_preset_read', disk) == record(6, w50)
    r.state(R.SWAP, struct.pack('>HH', MULTI + 50, MULTI + 9))
    r.settle()
    moved = samp(do('smps_preset_read', disk))
    r.assign((MULTI + 9, 0))
    r.settle()
    gone = samp(do('smps_preset_read', disk))
    as5 = samp(do('smps_preset_read', disk[:5 + 0xf4] + b'\5' + disk[5 + 0xf5:]))         # the same words in a SAMPLER sound: no sample has that sound
    check('a preset brings its multi-sample', same and moved == R.word(MULTI + 9) and gone == R.direct(num[2]) and as5 == 0x0080, [hex(x) for x in (moved, gone, as5)])

    def sound(typ, w):
        q = bytearray(0x48b)
        q[0xde] = typ
        q[0x4c:0x4e] = struct.pack('>H', w)
        return bytes(q)
    ls = lambda q, at=0: struct.unpack('>H', q[at + 0x4c:at + 0x4e])[0]
    x = ls(do('smps_sound_in', sound(6, gone)))
    r.settle()
    k = [ls(do('smps_sound_in', sound(t_, w))) for t_, w in ((6, gone), (5, R.direct(a)), (6, R.direct(a)), (5, gone), (6, 0x0108))]
    check('put on a track: the first empty slot of its kind, once', x == R.word(MULTI + 2) and r.slots()[MULTI + 2] == (num[2], 'loaded') and k == [x, R.word(7), R.direct(a), gone, 0x0108], [hex(q) for q in [x] + k])
    kit = bytearray(0x2a00)
    for i in range(16):
        at = 0x3c + 0x167 * i
        kit[at + 0xf4] = (6, 5, 1)[i % 3]
        kit[at + 0x64:at + 0x66] = struct.pack('>H', (R.word(MULTI + 1), R.word(7), 0x1234)[i % 3])
    kd = do('smps_kit_write', bytes(kit))
    r.assign((MULTI + 1, 0), (MULTI + 77, num[1]), (7, 0), (300, a))
    r.settle()
    kr = do('smps_kit_read', kd)
    w = [samp(kr, 0x3c + 0x167 * i) for i in range(16)]
    check('a kit with both machines', all(w[i] == (R.word(MULTI + 77), R.word(300), 0x1234)[i % 3] for i in range(16)), [hex(q) for q in w[:3]])


def loader():
    r = fresh()
    P = SU.Proj(r)
    pk = {k: VS.extent([dict(lo=0, hi=127, frames=R.pattern(60000 + 100 * k, k))], 'P%d' % k) for k in range(1, 7)}
    num = {k: put(r, b, 'P%d' % k) for k, b in pk.items()}
    r.assign(*[(MULTI + k, num[k]) for k in (1, 2, 3)])
    r.settle()
    P.load(SU.make_stored({(0, 0): (6, 0x0108)}))
    one, v1 = P.save(), r.slots()
    r.assign((MULTI + 1, num[4]), (MULTI + 3, 0), (MULTI + 9, num[5]))
    P.load(SU.make_stored({(0, 0): (6, 0x0108)}, 3))
    two = P.save()
    while r.state()['step'] != 'loading':
        r.run()
    mid = r.state()['step']
    P.load(one)
    P.unpack()
    r.settle()
    check('another project in the middle of a load', mid == 'loading' and r.slots() == v1 and all(has(r, MULTI + k, pk[k]) for k in (1, 2, 3)) and r.dir(MULTI + 9)[1] == 0, mid)
    P.load(two)
    P.unpack()
    r.project(2, b'TWO', kit=[(5, 0x0100), (6, R.word(MULTI + 9))] + [(0, 0)] * 14)
    n0 = len(r.dsp.log)
    r.settle()
    log = [x for x in r.dsp.log[n0:] if x[0] == 'cmd' and x[1] == 4 and x[2] != 2]
    check('the playing kit\'s first, what both have stays', has(r, MULTI + 9, pk[5]) and has(r, MULTI + 1, pk[4]) and has(r, MULTI + 2, pk[2]) and sum(4 * x[3] for x in log) == len(pk[4]) + len(pk[5])
          and r.dir(MULTI + 9)[0] < r.dir(MULTI + 1)[0], [(x[2] * 4, x[3] * 4) for x in log])
    # the +Drive's browser: the bar moves on while one loads
    pk[6] = VS.extent([dict(lo=0, hi=127, frames=R.pattern(500000, 6))], 'LARGE')
    num[6] = put(r, pk[6], 'LARGE')
    r.cf.call('sms_hear', 0, 0x0108, R.direct(num[6]))
    r.slice = 300                           # else the machine here runs a whole load in one frame
    while r.state()['step'] != 'loading' or not r.state()['done'] or r.state()['total'] != len(pk[6]):
        r.run()
    at = r.state()['done']
    r.cf.call('sms_hear', 0, 0x0108, R.direct(num[3]))
    r.slice = 0
    r.settle()
    h = note(r, 5, 40, word=0x0108)[3]
    g = r.dir(MULTI)
    check('the browser\'s bar moved on: that load ends early', 0 < at < len(pk[6]) and h == MULTI and r.dsp.read(g[0], len(pk[3])) == pk[3] and r.v('guest', 16) >> 16 == num[3] and r.state()['total'] == 0, (at, len(pk[6])))
    r.cf.call('sms_hear', 0, 0x0108, 0)
    r.cf.call('sms_put_slot', MULTI + 30, num[3])
    r.settle()
    check('chosen then: it is there already', has(r, MULTI + 30, pk[3]) and r.dir(MULTI + 30)[0] == g[0])


def cut(part, of=2):
    r = fresh()
    pk = {k: VS.extent(zones()[k:k + 2] if k < 4 else zones()[:k], 'P%d' % k) for k in range(1, 6)}
    pk = {k: b for k, b in pk.items() if sum(len(x) == len(b) for x in pk.values()) == 1}
    A = R.pattern(2700, 1)
    start, views, at, ids = dict(r.cf.card), [('start', view(r))], [0], {}
    r.wlog = []

    def step(what, f):
        f()
        r.settle()
        views.append((what, view(r)))
        at.append(len(r.wlog))
    ks = sorted(pk)[:3]
    send = lambda k: lambda: ids.__setitem__(k, put(r, pk[k], 'P%d' % k, piece=2048, settle=False))
    msg = lambda cmd, *h, tail=b'': lambda: r.state(cmd, struct.pack('>%dH' % len(h), *[ids[x] if isinstance(x, str) or x in ('a',) else x for x in h]) + tail)
    num = lambda k: ids[k]
    for what, f in (('put 1', send(ks[0])), ('put a sample', lambda: ids.__setitem__('a', r.put(A, 'A', settle=False))), ('put 2', send(ks[1])),
                    ('assign', lambda: r.assign((MULTI + 1, num(ks[0])), (1, ids['a']), (MULTI + 100, num(ks[1])))), ('swap', msg(R.SWAP, MULTI + 1, MULTI + 100)),
                    ('remove', lambda: r.state(R.REMOVE, struct.pack('>H', num(ks[0])))), ('put 3 over it', send(ks[2])), ('assign 3', lambda: r.assign((MULTI + 100, num(ks[2])))),
                    ('rename', lambda: r.state(R.RENAME, struct.pack('>H', num(ks[1])) + b'NEW'.ljust(24, b'\0'))), ('put 1 again', send(ks[0]))):
        step(what, f)
    by = {len(b) // 2: b for b in pk.values()}
    by[len(A)] = R.pcm(A)
    log, r.wlog = r.wlog, None
    bad, seen, cuts = [], {}, 0
    for k in range(part - 1, len(log), of):
        i = max(j for j, x in enumerate(at) if x <= k)
        n = len(log[k][1]) // 512
        for torn in sorted({0, 1, n - 1} - {n}):
            r.cf.card = dict(start)
            for sector, b in log[:k]:
                for q in range(len(b) // 512):
                    r.cf.card[sector + q] = b[512 * q:512 * q + 512]
            for q in range(torn):
                r.cf.card[log[k][0] + q] = log[k][1][512 * q:512 * q + 512]
            again(r)
            v, cuts = view(r), cuts + 1
            ok = [j for j in (i, i + 1) if v == views[j][1]]
            sound = all(st in ('loaded', 'missing') and (st == 'missing' or r.dsp.read(r.dir(q)[0], len(by[r.dir(q)[1]])) == by[r.dir(q)[1]]) for q, (_, st) in v['slots'].items())
            data = all(R.on_card(r.cf.card, e['sector'], R.ext(e['frames']) // 512)[:2 * e['frames']] == by[e['frames']] for e in r.tables()[0].values())
            seen['before' if ok == [i] else 'after' if ok == [i + 1] else 'same' if ok else 'neither'] = seen.get('before' if ok == [i] else 'after' if ok == [i + 1] else 'same' if ok else 'neither', 0) + 1
            if not ok or not sound or not data:
                bad.append((k, torn, views[i + 1][0], ok, sound, data))
    check('a cut at every write, whole and torn', not bad and cuts > 20, dict(cuts=cuts, writes=len(log), state=seen, bad=bad[:3]))


def back(*_):
    """the +Drive with multi-samples, then 1.2's store on it (another build of the mod: in a process of its own), then 1.3's again"""
    r = fresh()
    Z = zones()
    p, q = VS.extent(Z, 'PACK'), VS.extent(Z[:2], 'TWO')
    A = R.pattern(5000, 1)
    m, n, a = put(r, p, 'PACK'), put(r, q, 'TWO'), r.put(A, 'A')
    r.state(R.MKDIR, struct.pack('>H', 0) + b'KEYS'.ljust(24, b'\0'))
    r.state(R.FILE, struct.pack('>HH', 1, m))
    r.assign((MULTI + 1, m), (MULTI + 7, n), (3, a))
    r.settle()
    v = view(r)
    with tempfile.TemporaryDirectory() as td:
        f = os.path.join(td, 'card')
        pickle.dump(dict(r.cf.card), open(f, 'wb'))
        env = dict(os.environ, SM_UNIT_BUILD='SMGT', SM_UNIT_DSP='RC8A')
        env.pop('SMP_MULTI', None)
        x = subprocess.run([sys.executable, os.path.abspath(__file__), 'back12', f], env=env, capture_output=True, text=True)
        print(x.stdout[-600:], x.stderr[-600:], end='')
        card = pickle.load(open(f, 'rb')) if x.returncode == 0 else {}
    r.cf.card = card
    again(r)
    w = view(r)
    v['lib'][a]['name'] = 'A ON 1.2'
    v['slots'][9] = (next((k for k, e in w['lib'].items() if e['name'] == 'SENT ON 1.2'), 0), 'loaded')
    lib = {k: e for k, e in w['lib'].items() if e['name'] != 'SENT ON 1.2'}
    check('back on 1.3: every multi-sample, its folder and its slot', x.returncode == 0 and lib == v['lib'] and w['folders'] == v['folders'] and w['slots'] == v['slots'] and has(r, MULTI + 1, p) and has(r, MULTI + 7, q), w['slots'])


def back12(f):
    """(the other process) 1.2: it lists them, plays none, keeps them through its own changes"""
    r = fresh(card=pickle.load(open(f, 'rb')))
    L = r.lib()
    kinds = sorted(e['kind'] for e in L.values())
    a = next(k for k, e in L.items() if e['name'] == 'A')
    b = r.put(R.pattern(7000, 5), 'SENT ON 1.2')
    r.assign((9, b))
    r.state(R.RENAME, struct.pack('>H', a) + b'A ON 1.2'.ljust(24, b'\0'))
    r.settle()
    P = SU.Proj(r)
    P.load(SU.make_stored({(0, 0): (5, 0x0300)}))
    lst, _ = SU.file_list(P.save())
    check('1.2: version 10, both kinds listed, its saved project keeps their slots', r.state()['version'] == 10 and kinds == [1, 2, 2] and {MULTI + 1, MULTI + 7} <= set(lst) and r.slots()[3][1] == 'loaded', sorted(lst))
    pickle.dump(dict(r.cf.card), open(f, 'wb'))


def preempt():
    import random
    rnd = random.Random(int(os.environ.get('SEED', '7')))
    r = fresh()
    pk = {k: VS.extent([dict(lo=0, hi=60, frames=R.pattern(900 + 100 * k, k)), dict(lo=61, hi=127, frames=R.pattern(800 + 60 * k, k + 9))] + [dict(lo=70, hi=127, vlo=1, vhi=2, frames=[1, 2, 3, 4])] * k, 'P%d' % k)
          for k in range(1, 7)}
    num = {k: put(r, b, 'P%d' % k) for k, b in pk.items()}
    A = R.pattern(3000, 1)
    a = r.put(A, 'A')
    some = [MULTI + q for q in (1, 2, 3, 64, 126, 127)]
    r.assign(*[(n, num[i + 1]) for i, n in enumerate(some[:4])], (1, a))
    r.settle()
    P = SU.Proj(r)
    P.load(SU.make_stored({(0, 0): (6, 0x0108)}))
    P.save()
    t0, n, named, wrong = time.time(), 0, 0, []
    heads = {b[16:32]: b for b in pk.values()}

    def look(w):
        """what a frame named to the DSP, against what the DSP has at that moment"""
        nonlocal named
        if not w[3]:
            return
        named += 1
        off, fr, _ = r.dir(w[3])
        h = r.dsp.read(off, 32) if off >= 0x10000 else b''
        b = heads.get(h[16:32]) if off >= 0x10000 else None
        if r.dsp.read(0, 4) != b'DWS3' or b is None or 2 * fr != len(b) or r.dsp.read(off, len(b)) != b or w[2] >= struct.unpack_from('<I', b, 8)[0]:
            wrong.append((n, w, hex(off), fr))
    while time.time() - t0 < 30:
        r.slice = rnd.choice((700, 3000, 9000, 40000, 0))
        for _ in range(rnd.choice((1, 2, 4, 30, 60))):
            k = rnd.randrange(1, 7)
            word = R.word(rnd.choice(some)) if rnd.random() < 0.8 else R.direct(num[k])
            look(note(r, 5, rnd.randrange(128), rnd.randrange(1, 128), word=word))
            r.task(r.slice)
        c = rnd.random()
        k = rnd.randrange(1, 7)
        if c < 0.4:
            r.assign((rnd.choice(some), num[k] if rnd.random() < 0.8 else 0))
        elif c < 0.5:
            r.state(R.SWAP, struct.pack('>HH', *rnd.sample(some, 2)))
        elif c < 0.55:
            r.state(R.REMOVE, struct.pack('>H', num[k]))
            r.run(rnd.randrange(3))
            r.slice = 40000
            x = put(r, pk[k], 'AGAIN %d' % n, settle=False)
            while isinstance(x, dict):
                r.state(R.ABORT)
                r.run(20)
                x = put(r, pk[k], 'AGAIN %d' % n, settle=False)
            while r.state()['flags'] & 3:
                r.run(1)
            num[k] = x
        elif c < 0.7:
            r.cf.call('sms_hear', rnd.choice((0, 0, -1)), 0x0108, R.direct(num[k]))
        elif c < 0.85:
            r.assign((1, rnd.choice((0, a))))
        elif c < 0.97:
            r.state(R.RENAME, struct.pack('>H', num[k]) + ('R%d' % n).encode().ljust(24, b'\0'))
        elif c < 0.99:
            P.unpack()
        else:
            r.cf.call('smps_project_new')
        n += 1
    r.slice = 0
    r.cf.call('sms_hear', -1, 0, 0)
    r.settle()
    r.named()
    v = view(r)
    ok = all(st == 'loaded' and (r.holds(q, A) if q == 1 else has(r, q, pk[next(k for k in pk if num[k] == m)])) for q, (m, st) in v['slots'].items())
    again(r)
    check('%d changes, %d notes, the loader stopped anywhere' % (n, named), not wrong and named > 200 and ok and view(r) == v and r.state()['flags'] == 0, dict(wrong=wrong[:3], slots=v['slots']))


def crowd():
    """SMHU"""
    import random
    rnd = random.Random(int(os.environ.get('SEED', '3')))
    r = fresh()
    room = r.state()['pool']
    size = {k: rnd.randrange(5000, 60000) for k in range(1, 9)}
    msize = {k: rnd.randrange(8000, 190000) for k in range(1, 9)}
    S = {k: R.pattern(n, k) for k, n in size.items()}
    M = {k: one(n, k + 20, 'M%d' % k) for k, n in msize.items()}
    num = {('s', k): r.put(f, 'S%d' % k) for k, f in S.items()}
    num.update({('m', k): put(r, b, 'M%d' % k) for k, b in M.items()})
    data = {('s', k): R.pcm(f).ljust(R.ext(len(f)), b'\0') for k, f in S.items()}
    data.update({('m', k): b for k, b in M.items()})
    r.settle()
    mp, rd = r.cf.mp, lambda a, n: bytes(r.uc.mem_read(a, n))           # noqa: E731
    dead, wrong, over, t0, n, rests, notes, silent, heard = [9999], [], set(), time.time(), 0, 0, 0, 0, 0
    bar = None

    def rest():
        nonlocal rests, silent, heard
        rests += 1
        slice_, r.slice = r.slice, 0
        r.settle()
        r.slice = slice_
        who = {v: k for k, v in num.items()}
        lib, _, sl = r.tables()
        nb = r.v('n_blobs')
        bl = [struct.unpack('>IIIHH', rd(mp['blobs'] + 16 * i, 16)) for i in range(nb)]
        zt = [x for x in struct.unpack('>128H', rd(mp['zt_num'], 256)) if x]
        bad = []
        for i, (off, by, fr, m, part) in enumerate(bl):
            if off < 0x10000 or off + by > 0x110000 or (i and off < bl[i - 1][0] + bl[i - 1][1]):
                bad.append(('places', i, bl[i]))
        multis = [m for _, _, _, m, _ in bl if (who.get(m) or ('m',))[0] == 'm' and (m in who or m in zt)]
        if sorted(zt) != sorted(multis) or len(set(zt)) != len(zt):
            bad.append(('tables', sorted(zt), sorted(multis)))
        full = sum(len(data[who[m]]) for m in {x[0] for x in sl.values()} if m in who) > room        # a sample sent again gets its slot back, whatever came since
        for q, (m, st) in sl.items():
            k = who.get(m)
            off, fr, _ = r.dir(q)
            if full and st == 'noroom' and not fr:
                over.add(n)
                continue
            if (st == 'missing') != (m == 0) or (m and (st != 'loaded' or r.dsp.read(off, len(data[k])) != data[k] or (q > MULTI) != (k[0] == 'm'))):
                bad.append(('slot', q, m, st, hex(off), fr))
            if m and q > MULTI and r.cf.call('sms_zones', m) == 0:
                bad.append(('no table', q, m))
        for q in list(range(1, 13)) + list(range(MULTI + 1, MULTI + 9)):
            if q not in sl and r.dir(q)[1]:
                bad.append(('an empty slot plays', q))
        if bar in who and who[bar][0] == 'm':
            st, by = r.cf.call('sms_num_state', bar), len(data[who[bar]])
            keep = sorted((o, b) for o, b, _, m, _ in bl if any(x[0] == m for x in sl.values()) or m in [struct.unpack('>H', rd(mp['guest'] + 8 * g, 2))[0] for g in range(1, 9)])
            gap, at = 0, 0x10000
            for o, b in keep + [(0x110000, 0)]:
                gap, at = max(gap, o - at), o + b
            if st == 3:
                heard += 1
                if r.dsp.read(r.dir(MULTI)[0], by) != data[who[bar]]:
                    bad.append(('the one that is heard', bar))
            else:
                silent += 1
                if st != 6 or gap >= by:
                    bad.append(('not heard though there is room', bar, st, gap, by))
        if bad:
            wrong.append((n, bad[:3]))

    def look(w, kind):
        if not w[3]:
            return
        if kind == 6:
            off, fr, _ = r.dir(w[3])
            h = r.dsp.read(off, 32) if off >= 0x10000 else b''
            b = next((x for x in M.values() if x[16:32] == h[16:32]), None)
            if b is None or 2 * fr != len(b) or r.dsp.read(off, len(b)) != b or w[2] != 0:
                wrong.append((n, 'note', w, hex(off), fr))
    slots = list(range(1, 13)) + list(range(MULTI + 1, MULTI + 9))
    while time.time() - t0 < 32 and not wrong:
        r.slice = rnd.choice((700, 3000, 9000, 40000, 40000))
        for _ in range(rnd.choice((1, 3, 10, 40, 200))):
            typ = rnd.choice((5, 6))
            q = rnd.choice([x for x in slots if (x > MULTI) == (typ == 6)])
            word = R.word(q) if rnd.random() < 0.6 else R.direct(rnd.choice(list(num.values()) + dead))
            trig = rnd.random() < 0.7
            w = note(r, rnd.choice((5, 6, 7)), rnd.randrange(128), rnd.randrange(1, 128), word=word, typ=typ, trig=trig)
            if trig:                        # a voice that only goes on may name an entry that has gone since: it fades
                look(w, typ)
            notes += 1
            r.task(r.slice)
        if rnd.random() < 0.5:              # else the voices go on: SAMPLER's ask for their samples in every frame
            r.uc.mem_write(FR + 0x94, bytes(32))
        r.uc.mem_write(FR + 0x22, bytes(2))
        c, k = rnd.random(), rnd.choice(list(num))
        if c < 0.42:
            q = rnd.choice([x for x in slots if (x > MULTI) == (k[0] == 'm')])
            r.assign((q, num[k] if rnd.random() < 0.72 else 0))
        elif c < 0.47:
            r.state(R.SWAP, struct.pack('>HH', *rnd.sample([x for x in slots if (x > MULTI) == (k[0] == 'm')], 2)))
        elif c < 0.55:
            r.state(R.REMOVE, struct.pack('>H', num[k]))
            dead.append(num[k])
            r.run(rnd.randrange(3))
            r.slice = 0
            x = put(r, M[k[1]], 'M') if k[0] == 'm' else r.put(S[k[1]], 'S')
            num[k] = x
        elif c < 0.80:
            on = rnd.random() < 0.8
            m = rnd.choice(list(num.values()) + dead)
            r.cf.call('sms_hear', 0 if on else -1, 0x0108, R.direct(m) if rnd.random() < 0.85 else 0x0108)
            w = r.v('hear', 3)
            bar = (((w >> 8) & 127) << 7 | (w & 127)) if on and w & 0x80 else None
        elif c < 0.83:
            r.cf.call('smps_project_new')
            bar = None                      # nothing is listened to from here on (list_install)
        if rnd.random() < 0.35:
            rest()
        n += 1
    rest()
    r.slice = 0
    r.uc.mem_write(FR + 0x94, bytes(32))
    r.cf.call('sms_hear', -1, 0, 0)
    r.named()
    v = view(r)
    again(r)
    check('%d changes, %d notes, %d rests in %d kB' % (n, notes, rests, room >> 10), not wrong and rests > 10 and heard + silent and view(r) == v, dict(wrong=wrong[:2], heard=heard, no_room=silent, too_large=len(over)))


def one(n, k, name):
    """a multi-sample of one zone"""
    return VS.extent([dict(lo=0, hi=127, frames=R.pattern(n, k))], name)


def tables():
    r = fresh()
    pk = [one(700 + 2 * k, k, 'M%d' % k) for k in range(150)]
    num = [put(r, b, 'M%d' % k) for k, b in enumerate(pk)]
    bad = []
    for k in range(140):
        r.assign((MULTI + 1, num[k]))
        r.settle()
        if r.slots()[MULTI + 1] != (num[k], 'loaded') or not has(r, MULTI + 1, pk[k]) or note(r, 5, 60)[3] != MULTI + 1:
            bad.append((k, r.slots()))
    check('140, one after another in a slot', not bad, bad[:2])

    def fill(ks):
        for i in range(0, len(ks), 60):
            r.assign(*[(MULTI + 1 + i + j, num[k]) for j, k in enumerate(ks[i:i + 60])])
        r.settle()
        return sum(has(r, MULTI + 1 + j, pk[k]) for j, k in enumerate(ks)), sorted({x for _, x in r.slots().values()})
    r.cf.call('smps_project_new')
    r.settle()
    a = fill(range(75))
    r.cf.call('smps_project_new')
    r.settle()
    b = fill(range(75, 150))
    check('two projects with 75 each', a == b == (75, ['loaded']), (a, b))
    c = fill(range(127))
    h = []
    for k in (130, 140, 149):
        r.cf.call('sms_hear', 0, 0x0108, R.direct(num[k]))
        r.settle()
        h.append(has_guest(r, pk[k]) and note(r, 5, 60)[3] == MULTI)
    r.cf.call('sms_hear', -1, 0, 0)
    free = sum(x == 0 for x in struct.unpack('>128H', bytes(r.uc.mem_read(r.cf.mp['zt_num'], 256))))
    check('127 slots and one that is heard: every table', c == (127, ['loaded']) and h == [True] * 3 and free == 0 and r.dir_ok(), (c, h, free))


def has_guest(r, piece):
    off, fr, _ = r.dir(MULTI)
    return 2 * fr == len(piece) and r.dsp.read(off, len(piece)) == piece


def listen():
    """a sound memory of 1 MB (SMHU)"""
    NOROOM = 6
    r = fresh()
    S = {k: R.pattern(37000, k) for k in range(1, 13)}          # 74,240 bytes each, 12 of them 890,880
    num = {k: r.put(f, 'S%d' % k) for k, f in S.items()}
    big, small = one(150000, 5, 'BIG'), one(9000, 6, 'SMALL')
    m, q = put(r, big, 'BIG'), put(r, small, 'SMALL')
    r.assign(*[(k, num[k]) for k in S])
    r.settle()
    r.assign(*[(k, 0) for k in (2, 4, 6, 8)])
    r.settle()
    keep = [k for k in S if k not in (2, 4, 6, 8)]
    here = lambda: sum(r.dir(k)[1] != 0 for k in keep)          # noqa: E731
    low, n0, r.slice = 99, len(r.dsp.log), 3000
    r.cf.call('sms_hear', 0, 0x0108, R.direct(m))
    for f in range(4000):
        note(r, 5, 60)
        r.task(r.slice)
        low = min(low, here())
        if r.idle():
            break
    sent = sum(4 * x[3] for x in r.dsp.log[n0:] if x[0] == 'cmd' and x[1] == 4 and x[2] != 2)
    st = r.cf.call('sms_num_state', m)
    check('it fits in pieces only: the project stays, and it says so', low == len(keep) and sent == 0 and st == NOROOM and r.dir(MULTI)[1] == 0, (low, sent, st))
    r.cf.call('sms_hear', 0, 0x0108, R.direct(q))
    r.settle()
    a = has_guest(r, small)
    r.cf.call('sms_put_slot', MULTI + 1, m)                      # chosen: now it is worth placing everything anew
    r.cf.call('sms_hear', -1, 0, 0)
    r.settle()
    check('a small one is heard; the large one in a slot', a and has(r, MULTI + 1, big) and all(r.holds(k, S[k]) for k in keep) and r.dir_ok(), r.slots())
    # the whole project comes while notes play one that is heard
    r.assign((MULTI + 1, 0), *[(k, 0) for k in keep])
    r.settle()
    again(r)
    r.cf.call('sms_hear', 0, 0x0108, R.direct(m))
    r.settle()
    a = has_guest(r, big)
    r.slice = 3000
    r.assign(*[(k, num[k]) for k in S])
    for f in range(20000):
        note(r, 5, 60)
        r.task(r.slice)
        if r.idle():
            break
    sl = r.slots()
    check('the project\'s samples come before what is heard', a and all(x == (num[k], 'loaded') for k, x in sl.items()) and len(sl) == 12 and all(r.holds(k, S[k]) for k in S)
          and r.dir(MULTI)[1] == 0 and r.cf.call('sms_num_state', m) == NOROOM, sl)
    # a project that is too large (another unit's, whose list no message would take): what cannot fit throws nothing out, however often the
    # loader looks
    huge = put(r, one(300000, 8, 'HUGE'), 'HUGE')
    r.assign((MULTI + 1, q))
    r.settle()
    r.uc.mem_write(R.REGION + 0x40000 + 32 * (MULTI + 1), struct.pack('>H', huge))
    r.uc.mem_write(r.cf.mp['sms'] + 32, struct.pack('>I', r.v('sms', 8) + 1))          # rev_list
    r.cf.call('sms_unhold')
    r.settle()
    before = r.slots()
    r.cf.call('sms_hear', 0, 0x0108, R.direct(q))
    r.settle()
    n0 = len(r.dsp.log)
    for _ in range(5):
        r.cf.call('sms_unhold')
        r.settle()
    sent = sum(4 * x[3] for x in r.dsp.log[n0:] if x[0] == 'cmd' and x[1] == 4 and x[2] != 2)
    check('what cannot fit throws nothing out', before[MULTI + 1] == (huge, 'noroom') and sum(x == 'loaded' for _, x in before.values()) == 12 and has_guest(r, small) and sent == 0 and r.slots() == before,
          dict(sent=sent, huge=before[MULTI + 1], loaded=sum(x == 'loaded' for _, x in before.values()), guest=has_guest(r, small), same=r.slots() == before,
               lost={k: (x, r.slots().get(k)) for k, x in before.items() if r.slots().get(k) != x or x[1] != 'loaded'}))
    r.cf.call('sms_hear', -1, 0, 0)
    r.assign((MULTI + 1, 0))
    # a sample that is listened to, and a slot that fits only without it: the slot has it, and the loader comes to rest
    G = R.pattern(100000, 30)
    g, rows = r.put(G, 'G'), []
    for w, bar in ((R.direct(g), None), (0x0100, R.direct(g))):          # a voice's own, the browser's
        r.assign((12, 0), *[(k, num[k]) for k in range(1, 12)])
        r.settle()
        if bar:
            r.cf.call('sms_hear', 0, 0x0100, bar)
        for _ in range(400):
            note(r, 4, 60, word=w, typ=5, trig=False)
            r.task(0)
        there = r.dir((note(r, 4, 60, word=w, typ=5)[3] & 7) << 7)[1] == 100000
        r.assign((12, num[12]))
        for f in range(3000):
            note(r, 4, 60, word=w, typ=5, trig=False)
            r.task(0)
            if r.idle():
                break
        rows.append((there, r.idle(), r.slots()[12][1], sum(x[1] == 'loaded' for x in r.slots().values())))
        r.cf.call('sms_hear', -1, 0, 0)
        r.uc.mem_write(FR + 0x94, bytes(32))
    check('a slot and a sample that is listened to do not push each other out for ever', rows == [(True, True, 'loaded', 12)] * 2, rows)
    # a large multi-sample was listened to a moment ago: the next sample gets its room; and one that finds none has it once there is some
    r.assign(*[(k, 0) for k in (9, 10, 11, 12)])
    r.settle()
    mid = one(200000, 5, 'MID')
    t, h = put(r, mid, 'MID'), r.put(R.pattern(90000, 31), 'H')
    again(r)                                # in one piece
    r.cf.call('sms_hear', 0, 0x0108, R.direct(t))
    r.settle()
    a = has_guest(r, mid)
    note(r, 5, 60)
    r.uc.mem_write(FR + 0x94, bytes(32))
    r.cf.call('sms_hear', -1, 0, 0)
    sounds = lambda x: x[3] and r.dir((x[3] & 7) << 7 | x[3] >> 8)[1] == 90000         # noqa: E731
    first = next((f for f in range(3000) if (sounds(note(r, 4, 60, word=R.direct(h), typ=5)), r.task(0))[0]), None)
    r.uc.mem_write(FR + 0x94, bytes(32))
    r.assign(*[(k, num[k]) for k in (9, 10, 11, 12)])
    r.run(3100)
    r.settle()
    for _ in range(200):
        note(r, 4, 60, word=R.direct(h), typ=5)
        r.task(0)
    none = bool(sounds(note(r, 4, 60, word=R.direct(h), typ=5)))
    r.assign((11, 0), (12, 0))
    later = next((f for f in range(4000) if (sounds(note(r, 4, 60, word=R.direct(h), typ=5)), r.task(0))[0]), None)
    r.uc.mem_write(FR + 0x94, bytes(32))
    check('after a large multi-sample a sample is heard at once; without room it is asked for again', a and first is not None and first < 400 and not none and later is not None and later < 2000, (a, first, none, later))
    # nine voices, each on a sample of its own without a slot, and seven places: the slots have theirs, and the loader comes to rest
    r.assign(*[(k, 0) for k in S])
    r.settle()
    G9 = [r.put(R.pattern(20000 + 10 * k, k + 40), 'G%d' % k) for k in range(9)]

    def nine():
        for v in range(9):
            note(r, v, 60, word=R.direct(G9[v]), typ=5, trig=False, run=False)
        r.frame()
        r.task(0)
    for _ in range(3000):
        nine()
    n0, quiet = len(r.dsp.log), 0
    r.assign(*[(k, num[k]) for k in (1, 2, 3)])
    for _ in range(3000):
        nine()
        quiet += r.idle()
    streams = sum(x[0] == 'cmd' and x[1] == 4 and x[2] != 2 for x in r.dsp.log[n0:])
    check('more voices with samples of their own than there are places', all(r.slots()[k][1] == 'loaded' for k in (1, 2, 3)) and streams <= 8 and quiet > 2000, (r.slots(), streams, quiet))
    r.uc.mem_write(FR + 0x94, bytes(32))
    # a slot's sample while one to be heard is on its way
    r.assign(*[(k, 0) for k in S])
    r.settle()
    again(r)
    r.slice = 300
    r.cf.call('sms_hear', 0, 0x0108, R.direct(m))
    while r.state()['step'] != 'loading' or not r.state()['done']:
        r.run()
    at = r.state()['done']
    r.assign((3, num[3]))
    order = []
    for f in range(20000):
        r.run()
        if not order and r.dir(3)[1]:
            order = [r.dir(MULTI)[1] != 0]
        if r.idle():
            break
    check('a slot waits: it goes first, then the other from its start', 0 < at < len(big) and order == [False] and r.holds(3, S[3]) and has_guest(r, big), (at, order))


def asks():
    r = fresh()
    A, B = R.pattern(3000, 1), R.pattern(5000, 2)
    a, b = r.put(A, 'A'), r.put(B, 'B')
    big = one(300000, 5, 'BIG')
    m = put(r, big, 'BIG')
    rows = []
    for w in (R.direct(9999), R.direct(m)):          # SAMPLER: a number that is gone, a multi-sample's
        again(r)
        r.assign((1, 0), (2, 0))
        r.settle()
        r.assign((1, b), (2, a))
        r.cf.call('sms_hear', 0, 0x0108, R.direct(m))
        n0, f = len(r.dsp.log), 0
        while f < 60000 and not (r.idle() and r.dir(MULTI)[1]):
            note(r, 3, 60, word=w, typ=5, trig=False)
            r.task(300)                     # a little at a time, or the load is over before the next frame asks
            f += 1
        rows.append((has_guest(r, big), r.holds(1, B) and r.holds(2, A), sum(x[0] == 'cmd' and x[1] == 4 for x in r.dsp.log[n0:]) <= 3, r.v('gwant')))
        r.uc.mem_write(FR + 0x94 + 6, b'\0\0')
    check('a sample that is gone is not asked for at every frame', rows == [(True, True, True, 0)] * 2, rows)
    again(r)
    r.cf.call('sms_hear', -1, 0, 0)
    X, Y = one(400000, 1, 'X'), one(400000, 2, 'Y')
    x, y = put(r, X, 'X'), put(r, Y, 'Y')
    r.assign((1, 0), (2, 0))
    r.settle()
    r.slice, n0, heard = 3000, len(r.dsp.log), [0, 0]
    note(r, 5, 60, word=R.direct(x))
    r.task(3000)
    r.assign((1, a))
    for i in range(40):
        for v, num in ((5, x), (6, y)):
            heard[v - 5] += note(r, v, 60, word=R.direct(num))[3] != 0
            r.run(187)
    streams = sum(q[0] == 'cmd' and q[1] == 4 and q[2] != 2 for q in r.dsp.log[n0:])
    check('two without a slot, in turns: one plays, nothing is loaded again and again', heard[0] > 20 and heard[1] == 0 and streams <= 3 and r.holds(1, A), (heard, streams))
    r.run(3300)
    r.slice = 0
    note(r, 6, 60, word=R.direct(y))
    r.settle()
    check('the other one after two seconds of quiet', note(r, 6, 60, word=R.direct(y))[3] == MULTI and has_guest(r, Y))
    # a note as the bar moves never plays the one before
    r.assign((MULTI + 1, x), (MULTI + 2, y))
    r.settle()
    r.assign((MULTI + 1, 0), (MULTI + 2, 0))
    r.settle()
    wrong = 0
    for sl in (3000, 20000, 60000):
        for t in range(20):
            p, q = ((x, y), (y, x))[t & 1]
            r.slice = 0
            r.cf.call('sms_hear', 0, 0x0108, R.direct(p))
            r.settle()
            r.slice = sl + 7 * t
            r.cf.call('sms_hear', 0, 0x0108, R.direct(q))
            for f in range(400):
                k = note(r, 5, 60)
                if k[3] and (mvoice(r, 5)[0] != q or not has_guest(r, X if q == x else Y)):
                    wrong += 1
                if r.idle():
                    break
    check('a note as the bar moves: the new one or none', wrong == 0, wrong)


def during():
    r = fresh()
    big = one(3000000, 5, 'BIG')
    m, a = put(r, big, 'BIG'), r.put(R.pattern(4000, 7), 'OLD NAME')
    r.assign((MULTI + 1, m))
    r.slice = 300
    while r.state()['step'] != 'loading' or not r.state()['done']:
        r.run()
    A = R.pattern(3000, 1)
    st = [r.state(R.PUT, struct.pack('>HHIIII', 1, 0, len(A), R.f32bits(1.0), R.sum16(A), 48000) + b'A'.ljust(24, b'\0') + struct.pack('>H', 0) + R.outline_of(A) + struct.pack('>I', R.ident(A)))['status'],
          r.state(R.WRITE, struct.pack('>I', 0) + struct.pack('>%dH' % len(A), *[x & 0xffff for x in A]))['status']]
    while r.state()['flags'] & 2:
        r.run()
    e = r.state(R.END)
    st += [e['status'], r.state(R.RENAME, struct.pack('>H', a) + b'NEW NAME'.ljust(24, b'\0'))['status'], r.assign((9, a))]
    left = lambda: [r.v(n, i) for n, k in (('d_misc', 1), ('d_list', 3), ('d_fold', 1), ('d_index', 64), ('home_due', 1)) for i in range(k)]         # noqa: E731
    f, clean = 0, lambda: not r.state()['flags'] & 2 and r.state()['step'] == 'loading' and not any(left())         # noqa: E731
    while f < 4000 and not clean():
        r.run()
        f += 1
    s = r.state()
    check('written while the load goes on', st == [0] * 5 and s['flags'] & 4 and s['done'] < len(big) // 2 and f < 400, (st, f, s['step'], s['done'], len(big)))
    card = dict(r.cf.card)
    r.settle()
    whole = has(r, MULTI + 1, big) and r.holds(9, R.pattern(4000, 7)) and r.dir_ok()
    r.cf.card = card                        # the power went off in the middle of it
    again(r)
    L = r.lib()
    n = [k for k, x in L.items() if x['name'] == 'A']
    check('the load is right all the same; a power cut there loses none of it', whole and L[a]['name'] == 'NEW NAME' and len(n) == 1 and R.on_card(r.cf.card, L[n[0]]['sector'], 12)[:6000] == R.pcm(A)
          and r.slots() == {9: (a, 'loaded'), MULTI + 1: (m, 'loaded')} and has(r, MULTI + 1, big), (whole, r.slots()))


def during2():
    """the list is saved under the project it belongs to, also while that project loads"""
    rows = []
    for order in ('as the OS does it', 'and an entry is being saved', 'the same project again'):
        r = fresh()
        P = SU.Proj(r)
        m, a, b = put(r, one(3000000, 5, 'BIG'), 'BIG'), r.put(R.pattern(3000, 1), 'A'), r.put(R.pattern(4000, 2), 'B')
        r.project(2, b'PROJECT B')
        r.settle()
        r.assign((MULTI + 1, m))
        r.settle()
        P.load(SU.make_stored({(0, 0): (6, 0x0108)}))
        two = bytes(P.save())
        if order != 'the same project again':
            r.project(1, b'PROJECT A')
            r.cf.call('smps_project_new')
            r.settle()
            r.assign((1, a))
        r.settle(first=2100)
        again(r)
        r.slice = 300
        P.load(two)
        if order == 'and an entry is being saved':
            r.slice = 0
            r.state(R.RENAME, struct.pack('>H', b) + b'BB'.ljust(24, b'\0'))
            w0 = r.writes
            while r.writes == w0:
                r.run()
        r.uc.mem_write(R.OS_NAME, b'PROJECT B'.ljust(16, b'\0'))         # the OS: the name, the list, a working copy, the slot
        P.unpack()
        r.slice = 300
        r.run(300)
        r.uc.mem_write(R.OS_SLOT, struct.pack('b', 2))
        cuts = []
        late = order == 'the same project again'
        for change in (5, 6):
            while not late and (r.state()['step'] != 'loading' or not r.state()['done']):      # the same project's samples are there already
                r.run()
            if late and change == 6:        # its slot number does not change: the store waits ten seconds for it
                r.slice = 0
                r.run(15500)
            r.assign((change, b))
            r.run(400)
            e = r.state()
            q = R.Rig(card=dict(r.cf.card), dsp=R.FastDsp())    # the power is cut; the OS comes back with B, whose file is in its place
            for i in range(0xc3e000 // 512):
                q.cf.card[((2 + 11) << 15) + i] = two[512 * i:512 * i + 512]
            q.project(2, b'PROJECT B')
            q.boot()
            q.up()
            cuts.append((e['done'] < e['total'] or late, r.cf.card[R.ACT][8:12].hex(), sorted(q.slots())))
        rows.append(cuts)
    good = [[(True, '00000002', [5, MULTI + 1]), (True, '00000002', [5, 6, MULTI + 1])]] * 2 + [[(True, 'fffffffe', [MULTI + 1]), (True, '00000002', [5, 6, MULTI + 1])]]
    check('under the project that is loading; the same project loaded again: from ten seconds after', rows == good, rows)


def samename():
    """a power cut while a project loads that has the name of the one before, and in a new project from one called NEW PROJECT"""
    def go(a_name, b_name, new=False):
        r = fresh()
        P = SU.Proj(r)
        a, b, c = [r.put(R.pattern(3000 + 500 * k, k), 'S%d' % k) for k in range(3)]
        m = put(r, one(400000, 5, 'BIG'), 'BIG')

        def store(slot, name, *pairs):
            r.project(slot, name)
            r.cf.call('smps_project_new')
            r.settle()
            r.assign(*pairs)
            r.settle()
            st = bytearray(SU.make_stored({(0, 0): (5, 0x0100)}))
            st[8:24] = name.ljust(16, b'\0')
            P.load(bytes(st))
            f = P.save()
            for i in range(0xc3e000 // 512):
                r.cf.card[((slot + 11) << 15) + i] = f[512 * i:512 * i + 512]
            return f
        B = store(2, b_name, (2, b), (MULTI + 1, m))
        store(1, a_name, (1, a))
        r.assign((9, c))                    # A, changed and not saved
        r.settle(first=2100)
        again(r)
        was = sorted(r.slots())
        start, r.wlog, r.slice = dict(r.cf.card), [], 2000
        r.uc.mem_write(R.OS_NAME, b_name.ljust(16, b'\0'))
        r.run(3)
        r.state(R.RENAME, struct.pack('>H', c) + b'CC'.ljust(24, b'\0'))
        r.run(2)
        if new:
            r.cf.call('smps_project_new')
        else:
            P.load(B)
            P.unpack()
        r.run(600)
        r.uc.mem_write(R.OS_SLOT, struct.pack('b', -1 if new else 2))
        r.run(5)
        r.assign((5, c))
        r.run(600)
        r.slice = 0
        r.settle()
        log, r.wlog, res = r.wlog, None, {}
        for k in range(len(log) + 1):
            for up, slot, name in (('A', 1, a_name), ('B', -1 if new else 2, b_name)):
                card = dict(start)
                for sec, d in log[:k]:
                    for q in range(len(d) // 512):
                        card[sec + q] = d[512 * q:512 * q + 512]
                r.cf.card = card
                r.project(slot, name)
                again(r)
                res.setdefault(up, set()).add(tuple(sorted(r.slots())))
        return was, res, len(log)
    M1 = MULTI + 1
    for what, args, allowed in (('two names', (b'PROJ A', b'PROJ B'), {'A': {(1, 9), (1,)}, 'B': {(2, M1), (2, 5, M1)}}), ('one name', (b'SAME', b'SAME'), {'A': {(1, 9), (1,)}, 'B': {(2, M1), (2, 5, M1)}}),
                                ('a new project', (b'NEW PROJECT', b'NEW PROJECT', True), {'A': {(1, 9), (1,)}, 'B': None})):
        was, res, n = go(*args)
        check('%s: a cut at each of %d writes: every project its own list' % (what, n), was == [1, 9] and all(allowed[u] is None or res[u] <= allowed[u] for u in res) and n > 4, {u: sorted(x) for u, x in res.items()})


def cutload():
    r = fresh()
    big = one(3500000, 5, 'BIG')
    A, B, P = R.pattern(2700, 1), R.pattern(1900, 2), one(2100, 3, 'P')
    m, old = put(r, big, 'BIG'), r.put(R.pattern(4000, 7), 'OLD')
    by = {len(big) // 2: big, len(P) // 2: P, len(A): R.pcm(A), len(B): R.pcm(B), 4000: R.pcm(R.pattern(4000, 7))}
    again(r)
    start, ids = dict(r.cf.card), {}
    what = lambda: (lambda v: (v['lib'], v['folders'], {n: x[0] for n, x in v['slots'].items()}))(view(r))         # noqa: E731
    states, r.wlog = [what()], []
    r.assign((MULTI + 1, m))
    states.append(what())
    r.slice = 300
    while r.state()['step'] != 'loading' or not r.state()['done']:
        r.run()
    N = lambda t: t.encode().ljust(24, b'\0')          # noqa: E731
    H = lambda *x: struct.pack('>%dH' % len(x), *x)     # noqa: E731

    def sent(k, num):
        while r.state()['flags'] & 2:       # as the page waits
            r.run()
        ids[k] = num
    for f in (lambda: sent('a', r.put(A, 'A', settle=False)), lambda: r.assign((1, ids['a']), (9, old)), lambda: sent('p', put(r, P, 'P', piece=2048, settle=False)),
              lambda: r.assign((MULTI + 3, ids['p'])), lambda: r.state(R.RENAME, H(old) + N('NEW')), lambda: r.state(R.MKDIR, H(0) + N('DIR')), lambda: r.state(R.SWAP, H(1, 9)),
              lambda: r.state(R.REMOVE, H(old)), lambda: sent('b', r.put(B, 'B', settle=False)), lambda: r.assign((2, ids['b'])), lambda: r.assign((MULTI + 3, 0)),
              lambda: r.state(R.RENAME, H(ids['a']) + N('A TWO'))):
        f()
        states.append(what())
        r.run(25)
        states.append(what())
    mid = r.state()
    r.slice = 0
    r.settle()
    states.append(what())
    ok_load = has(r, MULTI + 1, big) and r.dir_ok()
    log, r.wlog = r.wlog, None
    bad, last, seen = [], 0, set()
    for k in range(len(log) + 1):
        n = len(log[k][1]) // 512 if k < len(log) else 0
        for torn in sorted({0, 1, n - 1} - {n, -1}) if n else [0]:
            r.cf.card = dict(start)
            for sector, b in log[:k]:
                for q in range(len(b) // 512):
                    r.cf.card[sector + q] = b[512 * q:512 * q + 512]
            for q in range(torn):
                r.cf.card[log[k][0] + q] = log[k][1][512 * q:512 * q + 512]
            again(r)
            v = what()
            j = [i for i, x in enumerate(states) if x == v and i >= last]
            whole = all(R.on_card(r.cf.card, e['sector'], R.ext(e['frames']) // 512)[:2 * e['frames']] == by[e['frames']][:2 * e['frames']] for e in r.tables()[0].values())
            slots = all(st == 'loaded' or st == 'missing' for _, st in r.slots().values()) and r.dir_ok()
            if not j or not whole or not slots:
                bad.append((k, torn, bool(j), whole, slots))
            elif not torn:
                last = j[0]
                seen.add(last)
    check('the load went on meanwhile, and is right', mid['flags'] & 4 and mid['done'] < len(big) and mid['total'] >= len(big) and ok_load, (mid['step'], mid['done'], mid['total']))
    check('a cut at every write: a state the session went through, never an older one again, every sample whole', not bad and states[last] == states[-1] and len(seen) > 8,
          dict(writes=len(log), states=len(seen), bad=bad[:4]))


def words():
    r = fresh()
    a, a2, m, m2 = r.put(R.pattern(3000, 1), 'A'), r.put(R.pattern(3100, 3), 'A2'), put(r, one(3000, 2, 'P'), 'P'), put(r, one(3100, 4, 'P2'), 'P2')
    r.assign((1, a), (128 + 2, a2), (MULTI + 1, m), (MULTI + 2, m2))
    r.settle()

    def do(fn, q):
        r.uc.mem_write(SU.SND_AT, bytes(q))
        r.cf.call(fn, SU.SND_AT)
        return bytes(r.uc.mem_read(SU.SND_AT, len(q)))

    def through(typ, w):
        q = bytearray(364)
        q[0:4], q[5 + 0x64:5 + 0x66], q[5 + 0xf4] = struct.pack('>I', 3), struct.pack('>H', w), typ
        return struct.unpack('>H', do('smps_preset_read', do('smps_preset_write', q))[5 + 0x64:5 + 0x66])[0]
    got = [through(5, 0x0108), through(5, 0x0209), through(6, 0x0100), through(6, 0x0203), through(5, 0x0201)]
    row_ = [note(r, 4, 60, word=0x0108, typ=5)[3], note(r, 4, 60, word=0x0209, typ=5)[3], note(r, 5, 60, word=0x0203)[3]]
    check('each machine reads the other one\'s word as a slot of its own', got == [0x0100, 0x0201, 0x0108, 0x0208, 0x0201] and row_ == [0x0100, 0x0201, MULTI + 2], ([hex(x) for x in got], [hex(x) for x in row_]))


def main():
    global R, SU, VS
    if len(sys.argv) > 1 and sys.argv[1] in ('listen', 'crowd'):         # they fill a sound memory of 1 MB: scripts/mu_build.py's SMHU, not SMH or SMHT
        if os.environ.get('SM_UNIT_BUILD') in ('SMH', 'SMHT', 'SMJ', 'SMJT', 'FB1', 'FB1T', 'FU1', 'FU1T', 'AL1', 'AL1T'):
            print('SKIP: needs the build with 1 MB of sound memory; leave SM_UNIT_BUILD unset')
            return 1
        os.environ.setdefault('SM_UNIT_BUILD', 'SMJU')
    if len(sys.argv) > 1 and (sys.argv[1] in CASES or sys.argv[1] == 'back12'):
        import sme_rig as R_
        import sme_unit as SU_
        import verify_msm1 as VS_
        R, SU, VS = R_, SU_, VS_
        SU.R = R
        if sys.argv[1] == 'back12':
            back12(sys.argv[2])
        else:
            for c in sys.argv[1:]:
                (globals().get(c) or (lambda c=c: cut(int(c[3:]))))()
        print('PASS' if not fails else 'FAIL: ' + ', '.join(fails))
        return 1 if fails else 0
    from concurrent.futures import ThreadPoolExecutor
    out = os.path.join(ROOT, 'out', BUILD, 'unit')
    os.makedirs(out, exist_ok=True)

    def one(c):
        t = time.time()
        with open(os.path.join(out, 'mu-' + c + '.log'), 'w') as f:
            try:
                rc = subprocess.run(['uv', 'run', 'python', os.path.abspath(__file__), c], cwd=os.path.join(ROOT, 'vendor/digikit'), stdout=f, stderr=subprocess.STDOUT, timeout=400).returncode
            except subprocess.TimeoutExpired:
                rc = 'timeout'
        return c, rc, time.time() - t
    ok = True
    with ThreadPoolExecutor(int(os.environ.get('JOBS', '4'))) as ex:
        for c, rc, t in ex.map(one, CASES):
            ok = ok and rc == 0
            print('%-9s %s %5.1f s' % (c, 'PASS' if rc == 0 else 'FAIL (out/%s/unit/mu-%s.log)' % (BUILD, c), t), flush=True)
    print('PASS' if ok else 'FAIL')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
