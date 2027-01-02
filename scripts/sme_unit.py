#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""sample-store 1.3's real code (1.2's with SM_UNIT_BUILD=SMGT SM_UNIT_DSP=RC8A; MULTI's own cases: scripts/mu_unit.py; scripts/sme_rig.py; notes/SMP16-library-format-and-design.md), a case at a time or all of them, four at a time:

    scripts/sme_unit.py            every case, each in a process of its own (about a minute)
    scripts/sme_unit.py CASE ...   these, one after another, here
    scripts/sme_unit.py -p CASE ...  these, four at a time

  codegen    the built code has no instruction that reads (aN)+ and forms its destination from the same aN
  library    an empty +Drive; samples into folders; LIB, FOLDERS, OUTLINE, READ; the +Drive's bytes; rename, move, folders;
             a removed sample's place and number used again
  refuse     every message that makes no sense: its status, and nothing changed
  slots      assign (several, one twice), swap, empty, remove (the slot says so), the same sample sent again (the slot has it)
  persist    after power off and on: the library, the folders, the slots, the sound memory
  cut1..3    a power cut at every +Drive write of a long session of changes, before it and with a part of it written: afterwards the
             state before or after the change it hit, every sample whole
  takeover   0.6's library: its samples in the same slots, where they lie, its own sectors untouched; a cut at every write;
             changed by 0.6 afterwards: taken over again
  later      entries of kinds this store does not know (a later firmware's): kept, with their places, through power-ons, changes and 0.6;
             their messages; nothing plays them; damaged ones go
  repair     a damaged folder with 900 samples while 0.6's list changed too, a cut at every write; a +Drive error; two entries on one place
  project    saved, changed, loaded again; another unit's numbers; a file changed without its list; one without SAMPLER; a new one;
             loaded before the library was read; another firmware's project at power-on
  preset     saved and read: the slot, another project's slot, no slot (then put on a track), 0.6's, one with an empty slot, an
             unknown sample; kits; a sound of another machine untouched
  loader     a project change in the middle of a load; what both have stays; no note while the directory is the old one's; the
             playing kit first; a sample sent during a load; samples that share a run
  memory     a sound memory of 1 MB: full, no room, freed, placed anew
  dsp        no answer, lost frames, the link stuck, a wrong sum on the +Drive (that sample alone), then all well
  guard      two power-ons whose load did not end: held; LOAD, or another project, goes on
  knobs      the words SAMPLER's voices send; the modulation inside the bank; listening to a sample before choosing it
  errors     the +Drive refuses a piece, an outline, a transaction, everything
  play       the real sound engine (RC8A in sharcvm): slots in three banks, a guest, bit for bit; gone when its slot is emptied
  preempt    the loader stopped after 150 to 40,000 instructions, wherever that is, changes of every kind in between
"""
import json
import os
import re
import struct
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CASES = ('codegen', 'library', 'refuse', 'slots', 'persist', 'cut1', 'cut2', 'cut3', 'takeover', 'later', 'repair', 'project', 'preset', 'loader', 'memory', 'whole',
         'savekit', 'many', 'sounds', 'units', 'reads', 'dsp', 'guard', 'knobs', 'errors', 'play', 'preempt')
BUILD = os.environ.get('SM_UNIT_BUILD', 'SMJT')
if len(sys.argv) > 1 and sys.argv[1] == 'memory':
    os.environ['SM_UNIT_BUILD'] = BUILD[:3] + 'U'
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
fails = []


def check(name, cond, row=''):
    if not cond:
        fails.append(name)
    print(('ok   ' if cond else 'FAIL ') + name, (json.dumps(row, default=str) if row != '' else '')[:700], flush=True)


def fresh(card=None, dsp=True, **k):
    r = R.Rig(card=card, dsp=R.FastDsp() if dsp else None, **k)
    r.boot()
    r.up()
    return r


def view(r):
    """what a user sees: the library without its places, the folders, the slots"""
    lib, folders, sl = r.tables()
    return dict(lib={n: {k: v for k, v in e.items() if k not in ('sector', 'birth')} for n, e in lib.items()}, folders=folders, slots=sl)


def shared(s, n):
    """1.4: a write into the list that dn2mk2, RIFT and Wishes share (scripts/shared_unit.py looks at what is in it)"""
    return 0x6f0000 <= s and s + n // 512 <= 0x700105


def names(r):
    return {n: e['name'] for n, e in r.lib().items()}


# ---------------------------------------------------------------- cases

def codegen():
    r = R.Rig()
    mp = r.cf.mp
    lo = next(min(x) for w in (0x47700000, 0x47e00000) for x in [[v for v in mp.values() if w <= v < w + 0x100000]] if x)      # the mods' window: low (FB1) or top
    hi = mp['__bss_start']
    code = bytes(r.uc.mem_read(lo, hi - lo))
    # tables, not code: the parameter rows, and the lists the linker makes at the end (ev_..., param_rows; the names that end in _n are
    # counts, 0 as a rule, not places: taken for a place, one of them left the whole code out of this check until 29 Dec 2026)
    rows = mp.get('smp_rows', 0)
    data = [(mp[k], mp[k] + n) for k, n in (('bm_sin', 256), ('bm_mark', 1024), ('bm_font', 100)) if k in mp]          # the start-up animation's (linked with FB1)
    links = min((v for k, v in mp.items() if (k.startswith('ev_') or k == 'param_rows') and lo <= v < hi), default=hi)

    # a switch's table right behind its jump, jmp (2,%pc,%dn.l): words, each the way from the table to a case. The cases lie behind it, so it ends
    # where the nearest of them begins. Multitone's receiver has one; 1198 1420 in it is two such words, no move. Read as nop, so that the code
    # behind it is taken apart from its first instruction on
    plain = bytearray(code)
    for p in range(0, len(code) - 6, 2):
        if code[p:p + 2] == b'\x4e\xfb' and code[p + 2] & 0x8f == 0x08 and code[p + 3] == 2:
            at = end = p + 4
            near = 0x8000
            while end - at < near and end + 2 <= len(code):
                near = min(near, struct.unpack('>H', code[end:end + 2])[0])
                end += 2
            plain[at:end] = b'\x4e\x71' * ((end - at) // 2)
    code = bytes(plain)

    def scan(code):
        with tempfile.NamedTemporaryFile(suffix='.bin') as tf:
            tf.write(code)
            tf.flush()
            dis = subprocess.run(['m68k-elf-objdump', '-D', '-b', 'binary', '-m', 'm68k:5407', '--adjust-vma=%#x' % lo, tf.name],
                                 capture_output=True, text=True).stdout
        sus, n = [], 0
        for line in dis.splitlines():
            at = re.match(r'\s*([0-9a-f]+):\t', line)
            if not at or rows <= int(at.group(1), 16) < rows + 8 * 0x54 or int(at.group(1), 16) >= links or any(a <= int(at.group(1), 16) < b for a, b in data):
                continue
            n += 1
            m = re.search(r'\t(move[bwl]?|add[bwl]?|sub[bwl]?|or[bwl]?|and[bwl]?)\s+%a(\d)@\+,(.*)', line)
            if m and ('%a' + m.group(2)) in m.group(3):
                sus.append(line.strip())
        return sus, n

    sus, n = scan(code)
    check('codegen', n > 10000 and not sus, dict(bytes=hi - lo, instructions=n, suspicious=sus[:4]))
    # the same with the bad copy put into one routine near the start and one near the end: the scan has to see both
    at = [mp['core_tick'], mp['smps_card_ready']]
    bad = bytearray(code)
    for v in at:
        bad[v - lo:v - lo + 4] = b'\x11\x98\x18\x00'       # move.b (%a0)+,(0,%a0,%d1.l)
    found = {int(x.split(':')[0], 16) for x in scan(bytes(bad))[0]}
    check('codegen sees a bad copy', len(at) == 2 and found == set(at), dict(put=[hex(v) for v in at], found=[hex(v) for v in sorted(found)]))


def library():
    r = fresh()
    s = r.state()
    check('empty', s['version'] == R.PROTO and s['flags'] == 0 and s['samples'] == s['folders'] == 0 and s['free'] == s['sectors'] == ((R.CARD_END - 0x200000) & ~0x7ff) - R.DATA5
          and not r.lib() and not r.slots() and r.dir_ok() and r.prio == 2 and r.created == 1, s)
    sup = r.cf.card[R.SUPER]
    check('superblock', sup == R.seal(sup) and sup[:8] == b'DWS5\0\0\0\5' and r.cf.card[R.SUPER + 8] == sup)
    d = r.state(R.MKDIR, struct.pack('>H', 0) + b'DRUMS'.ljust(24, b'\0'))
    e = r.state(R.MKDIR, struct.pack('>H', d['num']) + b'KICKS'.ljust(24, b'\0'))
    A, B, C = R.pattern(9000, 1), R.pattern(5001, 2), R.pattern(12800, 3)
    a, b, c = r.put(A, 'ALPHA WITH A LONG NAME24', e['num'], beats=16), r.put(B, 'beta \x01x', 0, 0.5), r.put(C, 'GAMMA', d['num'])
    L = r.lib()
    want = {a: ('ALPHA WITH A LONG NAME24', e['num'], 16), b: ('beta ', 0, 0), c: ('GAMMA', d['num'], 0)}
    check('put', {n: (x['name'], x['folder'], x['beats']) for n, x in L.items()} == want and r.folders() == {1: (0, 'DRUMS'), 2: (1, 'KICKS')}
          and all(L[n]['sum'] == R.sum16(f) and L[n]['id'] == R.ident(f) and L[n]['frames'] == len(f) for n, f in ((a, A), (b, B), (c, C))) and L[b]['rate'] == R.f32bits(0.5)
          and L[b]['hz'] == 24000 and not r.slots(), {n: (x['name'], hex(x['sector'])) for n, x in L.items()})
    ok = all(L[n]['sector'] >= R.DATA5 and not (L[n]['sector'] - R.DATA5) % 16
             and R.on_card(r.cf.card, L[n]['sector'], R.ext(len(f)) // 512) == R.pcm(f).ljust(R.ext(len(f)), b'\0') for n, f in ((a, A), (b, B), (c, C)))
    st, o = r.ask(R.OUTLINE, struct.pack('>H', b))
    rd = [r.ask(R.READ, struct.pack('>HIH', c, at, k)) for at, k in ((0, 384), (300, 384), (12799, 1), (12416, 384))]
    good = all(x[0] == 0 and x[1] == struct.pack('>HI', c, at) + R.pcm(C[at:at + k]) for x, (at, k) in zip(rd, ((0, 384), (300, 384), (12799, 1), (12416, 384))))
    check('on the +Drive', ok and st == 0 and o == struct.pack('>H', b) + R.outline_of(B) and good)
    s = r.state()
    check('counts', s['samples'] == 3 and s['folders'] == 2 and s['free'] == s['sectors'] - 16 * sum((R.ext(len(f)) // 512 + 15) // 16 for f in (A, B, C)), s)
    rs = [r.state(R.RENAME, struct.pack('>H', b) + b'BETA TWO'.ljust(24, b'\0')), r.state(R.FILE, struct.pack('>HHH', d['num'], a, b)),
          r.state(R.RENDIR, struct.pack('>H', 2) + b'BASS'.ljust(24, b'\0')), r.state(R.MVDIR, struct.pack('>HH', 2, 0)), r.state(R.RMDIR, struct.pack('>H', 2))]
    r.settle()
    check('change', all(x['status'] == 0 for x in rs) and {n: (x['name'], x['folder']) for n, x in r.lib().items()} ==
          {a: ('ALPHA WITH A LONG NAME24', 1), b: ('BETA TWO', 1), c: ('GAMMA', 1)} and r.folders() == {1: (0, 'DRUMS')}, r.folders())
    x = r.state(R.REMOVE, struct.pack('>HH', a, b))
    r.settle()
    s = r.state()
    D = R.pattern(8000, 4)
    n = r.put(D, 'DELTA')
    L2 = r.lib()
    check('remove', x['status'] == 0 and s['samples'] == 1 and n == c + 1 and L2[n]['sector'] == L[a]['sector'] and set(L2) == {c, n}, dict(new=n, at=hex(L2[n]['sector'])))
    # numbers go round before one is given again
    r.uc.mem_write(r.cf.mp['num_next'], struct.pack('>I', 16255))
    k1, k2 = r.put(D, 'LAST'), r.put(D, 'FIRST')
    check('numbers', (k1, k2) == (16255, 1), (k1, k2))
    st, b0 = r.ask(R.LIB, struct.pack('>HB', 2, 1))
    check('LIB in pieces', struct.unpack('>H', b0[:2])[0] == n and b0[2] == 1 and struct.unpack('>H', b0[3:5])[0] == c, b0[:5].hex())
    r.state(R.CLEAR, b'CLR5')
    r.settle()
    s = r.state()
    check('clear', s['samples'] == s['folders'] == 0 and s['free'] == s['sectors'] and not r.lib(), s)


def refuse():
    r = fresh()
    A = R.pattern(9000, 1)
    a = r.put(A, 'A')
    r.state(R.MKDIR, struct.pack('>H', 0) + b'D'.ljust(24, b'\0'))
    r.settle()
    before, card = view(r), dict(r.cf.card)
    H = lambda *x: struct.pack('>%dH' % len(x), *x)
    N = b'N'.ljust(24, b'\0')
    P = lambda kind=1, folder=0, frames=9000, rate=1.0: struct.pack('>HHIIII', kind, folder, frames, R.f32bits(rate), 0, 48000) + N + bytes(2 + 256 + 4)
    t = [('ASSIGN no body', R.ASSIGN, b'', 1), ('ASSIGN odd', R.ASSIGN, H(1), 1), ('ASSIGN n 0', R.ASSIGN, H(0, a), 1), ('ASSIGN n 128', R.ASSIGN, H(128, a), 1),
         ('ASSIGN n 1024', R.ASSIGN, H(1024, a), 1), ('ASSIGN unknown', R.ASSIGN, H(1, a, 2, 77), 7), ('ASSIGN 65', R.ASSIGN, H(1, a) * 65, 1),
         ('ASSIGN 16256', R.ASSIGN, H(1, 16256), 7), ('ASSIGN 65535', R.ASSIGN, H(1, 65535), 7),
         ('SWAP itself', R.SWAP, H(1, 1), 1), ('SWAP 0', R.SWAP, H(0, 1), 1), ('RENAME unknown', R.RENAME, H(9) + N, 7), ('RENAME short', R.RENAME, H(a) + N[:5], 1),
         ('RENAME 16400', R.RENAME, H(16400) + N, 7),
         ('FILE bad folder', R.FILE, H(5, a), 1), ('FILE 600', R.FILE, H(600, a), 1), ('FILE unknown', R.FILE, H(1, a, 9), 7), ('REMOVE unknown', R.REMOVE, H(a, 9), 7),
         ('REMOVE odd', R.REMOVE, H(a) + b'\0', 1), ('REMOVE 0', R.REMOVE, H(0), 7), ('MKDIR in 7', R.MKDIR, H(7) + N, 1), ('RENDIR 0', R.RENDIR, H(0) + N, 7), ('RENDIR 600', R.RENDIR, H(600) + N, 7),
         ('MVDIR into itself', R.MVDIR, H(1, 1), 1), ('MVDIR unknown', R.MVDIR, H(3, 0), 7), ('RMDIR unknown', R.RMDIR, H(2), 7),
         ('WRITE no put', R.WRITE, bytes(4) + bytes(512), 1), ('END no put', R.END, b'', 2), ('CLEAR word', R.CLEAR, b'CLR', 1), ('unknown command', 60, b'', 1),
         ('LIB 0', R.LIB, H(0) + b'\1', 1), ('LIB 15', R.LIB, H(1) + b'\x0f', 1), ('SLOTS past', R.SLOTS, H(R.SLOTS_N - 24) + bytes([128]), 1), ('SLOT 256', R.SLOT, H(256), 1),
         ('OUTLINE none', R.OUTLINE, H(9), 7), ('OUTLINE 60000', R.OUTLINE, H(60000), 7), ('READ past', R.READ, struct.pack('>HIH', a, 8999, 2), 1), ('READ wrap', R.READ, struct.pack('>HIH', a, 0xffffffff, 2), 1),
         ('READ 385', R.READ, struct.pack('>HIH', a, 0, 385), 1), ('PUT short', R.PUT, P()[:-1], 1), ('PUT kind', R.PUT, P(kind=3), 1), ('PUT a multi-sample too short', R.PUT, P(kind=2, frames=47), 1) if R.MULTI else ('PUT a multi-sample', R.PUT, P(kind=2), 1), ('PUT folder', R.PUT, P(folder=9), 1),
         ('PUT 3 frames', R.PUT, P(frames=3), 1), ('PUT too long', R.PUT, P(frames=0x18ff0000 // 2 + 1), 1), ('PUT wraps', R.PUT, P(frames=0xffffff00), 1), ('PUT rate', R.PUT, P(rate=-1.0), 1)]
    bad = []
    for what, cmd, body, want in t:
        got = r.ask(cmd, body)[0]
        if got != want:
            bad.append((what, got, want))
    r.settle()
    check('refused, and nothing changed', not bad and view(r) == before and r.cf.card == card and r.state()['flags'] == 0, dict(cases=len(t), wrong=bad))
    # a put gone wrong
    b = struct.pack('>HHIIII', 1, 0, 3000, R.f32bits(1.0), 5, 48000) + N + bytes(262)
    p1, p2, p3 = r.state(R.PUT, b), r.state(R.PUT, b), r.ask(R.PUT, b[:4] + struct.pack('>I', 3001) + b[8:])[0]
    p4 = r.ask(R.PUT, b[:20] + b'M' + b[21:])[0]
    w = lambda o, n: r.ask(R.WRITE, struct.pack('>I', o) + bytes(2 * n))[0]
    x = [w(256, 256), w(0, 100), w(0, 3001), r.ask(R.END)[0]]
    x.append(w(0, 3000))
    x.append(r.ask(R.WRITE, struct.pack('>I', 0) + bytes(200))[0])
    r.settle()
    x.append(w(0, 3000))                    # the piece just taken, again
    x.append(r.ask(R.END)[0])
    fr = r.state()['free']
    x.append(r.ask(R.ABORT)[0])
    r.settle()
    s = r.state()
    check('a put gone wrong', p1['status'] == 0 and p2['status'] == 0 and p2['num'] == p1['num'] and p3 == p4 == 5 and x == [2, 1, 2, 2, 0, 5, 0, 3, 0] and s['free'] == fr + 16 and s['flags'] == 0 and view(r) == before, x)
    n = [r.ask(R.HELLO, source=s_) for s_ in (8, 16)] + [r.cf.call('smps_sysex', 0, 3, 2) and None]
    check('DIN MIDI and strays get no answer', n[0] is None and n[1] is None)


def slots():
    r = fresh()
    S = {k: R.pattern(3000 + 500 * k, k) for k in range(1, 6)}
    num = {k: r.put(f, 'S%d' % k) for k, f in S.items()}
    A1, A2, C5, H127 = 1, 2, R.n_of('C', 5), R.n_of('H', 127)
    st = r.assign((A1, num[1]), (C5, num[2]), (H127, num[3]), (A2, num[1]))
    now = r.slots()
    r.settle()
    check('assign', st == 0 and set(now) == {A1, A2, C5, H127} and {x[1] for x in now.values()} <= {'waiting', 'loading'}
          and r.slots() == {A1: (num[1], 'loaded'), A2: (num[1], 'loaded'), C5: (num[2], 'loaded'), H127: (num[3], 'loaded')}
          and r.holds(A1, S[1]) and r.holds(C5, S[2]) and r.holds(H127, S[3]) and r.dir(A1) == r.dir(A2)
          and all(r.dir(n)[1] == 0 for n in range(1024) if n not in (A1, A2, C5, H127)), r.slots())
    s = r.state()
    check('what it takes', s['need'] == sum(R.ext(len(S[k])) for k in (1, 2, 3)) and s['used'] == 4, (s['need'], s['used']))
    w = r.writes
    r.state(R.SWAP, struct.pack('>HH', A1, C5))
    r.settle()
    st, rec = r.ask(R.SLOT, struct.pack('>H', C5))
    check('swap', r.holds(A1, S[2]) and r.holds(C5, S[1]) and r.slots()[C5] == (num[1], 'loaded') and rec[:2] == struct.pack('>H', num[1]) and rec[16:18] == b'S1' and rec[32] == 3,
          dict(writes=r.writes - w))
    n0 = len(r.dsp.log)
    r.assign((A2, 0), (9, num[4]))
    r.settle()
    lp = [x for x in r.dsp.log[n0:] if x[:2] == ('cmd', 4)]
    check('empty one, fill one: only what is new is loaded', r.dir(A2)[1] == 0 and A2 not in r.slots() and r.holds(9, S[4]) and len(lp) == 1 and lp[0][3] * 4 == R.ext(len(S[4])), lp)
    r.state(R.REMOVE, struct.pack('>H', num[1]))
    r.settle()
    st, rec = r.ask(R.SLOT, struct.pack('>H', C5))
    check('removed from the library', r.slots()[C5] == (0, 'missing') and r.dir(C5)[1] == 0 and rec[16:18] == b'S1' and rec[2:8] == struct.pack('>HI', 3, R.ident(S[1])), r.slots())
    back = r.put(S[1], 'S1 AGAIN')
    check('sent again', back != num[1] and r.slots()[C5] == (back, 'loaded') and r.holds(C5, S[1]), r.slots()[C5])
    r.state(R.RENAME, struct.pack('>H', back) + b'NEW NAME'.ljust(24, b'\0'))
    r.settle()
    check('renamed in its slot too', r.ask(R.SLOT, struct.pack('>H', C5))[1][16:24] == b'NEW NAME')


def session(r, step):
    """a long session of changes; step(name, f) runs each"""
    S = {k: R.pattern(2000 + 700 * k, k) for k in range(1, 8)}
    ids = {}

    def put(k, folder=0):
        def f():
            ids[k] = r.put(S[k], 'S%d' % k, folder, piece=2048, settle=False)
        return f
    msg = lambda cmd, *h, tail=b'': lambda: r.state(cmd, struct.pack('>%dH' % len(h), *[ids.get(x[1], 0) if isinstance(x, tuple) else x for x in h]) + tail)
    n = lambda k: ('id', k)
    name = lambda s: s.encode().ljust(24, b'\0')
    for what, f in (('put 1', put(1)), ('mkdir', msg(R.MKDIR, 0, tail=name('ONE'))), ('put 2', put(2, 1)), ('put 3', put(3)), ('assign', msg(R.ASSIGN, 1, n(1), 2, n(2), 300, n(3))),
                    ('file', msg(R.FILE, 1, n(1), n(3))), ('rename', msg(R.RENAME, n(2), tail=name('RENAMED'))), ('swap', msg(R.SWAP, 1, 300)),
                    ('remove', msg(R.REMOVE, n(2))), ('put 4 over it', put(4)), ('assign 4', msg(R.ASSIGN, 2, n(4), 5, n(1))), ('rendir', msg(R.RENDIR, 1, tail=name('TWO'))),
                    ('remove two', msg(R.REMOVE, n(1), n(3))), ('put 5 over them', put(5)), ('rmdir', msg(R.RMDIR, 1)), ('put 1 again', put(1))):
        step(what, f)
    return S


def cut(part, of=3):
    """the session's writes are recorded once; a power cut is the +Drive with the first k of them, and, the harder case, with a part
    of the next one"""
    r = fresh()
    start, views, at = dict(r.cf.card), [('start', view(r))], [0]
    r.wlog = []

    def step(what, f):
        f()
        r.settle()
        views.append((what, view(r)))
        at.append(len(r.wlog))
    byframes = {len(f): f for f in session(r, step).values()}
    log, r.wlog = r.wlog, None
    if part == 1:
        print('session: %d writes, changes end at %s' % (len(log), at[1:]), flush=True)
    bad, seen, cuts = [], {}, 0
    for k in range(part - 1, len(log), of):
        i = max(j for j, x in enumerate(at) if x <= k)          # done before the cut: at least i changes
        n = len(log[k][1]) // 512
        for torn in sorted({0, 1, n - 1} - {n}):                # sectors of write k that arrived
            r.cf.card = dict(start)
            for sector, b in log[:k]:
                for q in range(len(b) // 512):
                    r.cf.card[sector + q] = b[512 * q:512 * q + 512]
            for q in range(torn):
                r.cf.card[log[k][0] + q] = log[k][1][512 * q:512 * q + 512]
            r.dsp = R.FastDsp()
            r.boot()
            r.up()
            v, cuts = view(r), cuts + 1
            ok = [j for j in (i, i + 1) if v == views[j][1]]
            sound = all(st in ('loaded', 'missing') and (st == 'missing' or r.holds(q, byframes[r.dir(q)[1]])) for q, (_, st) in v['slots'].items())
            data = all(R.on_card(r.cf.card, e['sector'], R.ext(e['frames']) // 512)[:2 * e['frames']] == R.pcm(byframes[e['frames']]) for e in r.tables()[0].values())
            what = 'before' if ok == [i] else 'after' if ok == [i + 1] else 'same' if ok else 'neither'
            seen[what] = seen.get(what, 0) + 1
            if not ok or not sound or not data:
                bad.append((k, torn, views[i + 1][0], ok, sound, data, v if not ok else ''))
    check('a cut at every write, whole and torn', not bad, dict(cuts=cuts, writes=len(log), state=seen, bad=bad[:2]))


def persist():
    r = fresh()
    S = session(r, lambda w, f: (f(), r.settle()))
    v, L = view(r), r.lib()
    r.dsp = R.FastDsp()
    r.boot()
    early = r.ask(R.STATUS)
    busy = r.ask(R.LIB, struct.pack('>HB', 1, 14))
    r.up()
    w = r.writes
    r.settle(first=2000)
    check('the messages say what the tables hold', r.tables() == (r.lib(), r.folders(), r.slots()))
    check('off and on', view(r) == v and r.lib() == L and r.state()['flags'] == 0 and early[1][1] & 32 and busy[0] == 5
          and all(st == 'loaded' and r.holds(n, next(f for f in S.values() if len(f) == L[num]['frames'])) for n, (num, st) in v['slots'].items() if num), dict(slots=v['slots'], writes_when_idle=r.writes - w))
    n = r.put(R.pattern(4444, 9), 'NEXT')
    check('and on', n not in L and r.lib()[n]['birth'] == max(e['birth'] for e in L.values()) + 1)


def takeover():
    A, B, C = R.pattern(9000, 1), R.pattern(5001, 2), R.pattern(7000, 3)
    offB = 0x10000 + R.ext(len(A))
    old = R.cat06({1: (A, 0x10000, 1.0, 'KICK'), 3: (B, offB, 0.5, 'SNARE'), 64: (C, 0x18000000, 1.0, 'FAR')}, seq=7)
    r = fresh(card=dict(old))
    L = r.lib()
    want = {1: ('KICK', A, 1.0), 3: ('SNARE', B, 0.5), 64: ('FAR', C, 1.0)}
    sl = r.slots()
    ok = set(sl) == set(want) and all(L[sl[n][0]]['name'] == w[0] and sl[n][1] == 'loaded' and r.holds(n, w[1], w[2]) for n, w in want.items())
    check('taken over', ok and all(e['sector'] < 0x888000 for e in L.values()) and r.folders() == {1: (0, 'FROM 0.6')} and all(e['folder'] == 1 for e in L.values())
          and all(r.ask(R.OUTLINE, struct.pack('>H', sl[n][0]))[1][2:] == R.outline_of(w[1]) for n, w in want.items()), {n: (e['name'], hex(e['sector'])) for n, e in L.items()})
    check('0.6 is as it was', all(r.cf.card[s] == b for s, b in old.items()) and not [s for s, n in r.cf.card_writes if s < 0x888000 and not shared(s, n)])
    good = view(r)
    r.cf.card, r.dsp, r.wlog = dict(old), R.FastDsp(), []
    r.boot()
    r.up()
    log, r.wlog, bad, cuts = r.wlog, None, [], 0
    for k in range(len(log)):
        n = len(log[k][1]) // 512
        for torn in sorted({0, n // 2} - {n}):
            r.cf.card = dict(old)
            for sector, b in log[:k]:
                for q in range(len(b) // 512):
                    r.cf.card[sector + q] = b[512 * q:512 * q + 512]
            for q in range(torn):
                r.cf.card[log[k][0] + q] = log[k][1][512 * q:512 * q + 512]
            r.dsp, cuts = R.FastDsp(), cuts + 1
            r.boot()
            r.up()
            if view(r) != good or r.state()['flags']:
                bad.append((k, torn, view(r)['slots'], r.state()['flags']))
    check('a cut at every write of the takeover, whole and torn', not bad, dict(writes=len(log), cuts=cuts, bad=bad[:1]))
    # 0.6.1 for a while, then 0.6 again, which replaces slot 1's sample by a longer one, empties 3, and comes back
    mine = r.put(R.pattern(4000, 7), 'MINE')
    r.assign((2, mine))
    r.settle()
    D = R.pattern(15000, 5)
    r.cf.card.update(R.cat06({1: (D, 0x10000, 1.0, 'NEW KICK'), 64: (C, 0x18000000, 1.0, 'FAR')}, seq=8, copy=1))
    r.dsp = R.FastDsp()
    r.boot()
    r.up()
    L, sl = r.lib(), r.slots()
    nm = sorted(e['name'] for e in L.values())
    check('0.6 changed it in between', nm == ['FAR', 'MINE', 'NEW KICK'] and sl[2] == (mine, 'loaded') and sl[64][1] == 'loaded' and sl[1] == (0, 'missing') and sl[3] == (0, 'missing')
          and r.folders() == {1: (0, 'FROM 0.6')}, dict(names=nm, slots=sl))
    r.dsp = R.FastDsp()
    w0 = len(r.cf.card_writes)
    r.boot()
    r.up()
    check('and stays so', sorted(e['name'] for e in r.lib().values()) == nm and len(r.cf.card_writes) - w0 <= 6, r.cf.card_writes[w0:])
    ids = {e['name']: e['id'] for e in L.values()}
    check('0.6\'s have their ids soon', ids == {'FAR': R.ident(C), 'MINE': R.ident(R.pattern(4000, 7)), 'NEW KICK': R.ident(D)} and r.ask(R.SLOT, struct.pack('>H', 64))[1][2:8] == struct.pack('>HI', 3, R.ident(C)), ids)
    # 0.6 sends the same sample again, somewhere else: its slot has it again
    r.cf.card.update(R.cat06({2: (D, 0x90000, 1.0, 'KICK SENT AGAIN'), 64: (C, 0x18000000, 1.0, 'FAR')}, seq=9))
    r.assign((1, next(n for n, e in L.items() if e['name'] == 'NEW KICK')))
    r.settle()
    r.dsp = R.FastDsp()
    r.boot()
    r.up()
    r.settle()
    L, sl = r.lib(), r.slots()
    check('0.6 sent a sample again', sorted(e['name'] for e in L.values()) == ['FAR', 'KICK SENT AGAIN', 'MINE'] and L[sl[1][0]]['name'] == 'KICK SENT AGAIN' and r.holds(1, D), sl)
    # a damaged sample of 0.6's gets no id: its slot still knows the right one by its sum
    card = R.cat06({1: (A, 0x10000, 1.0, 'KICK'), 3: (B, offB, 0.5, 'SNARE')}, seq=7)
    q = next(x for x in card if card[x][:64] == R.pcm(A)[:64])
    card[q] = card[q][:9] + bytes([card[q][9] ^ 1]) + card[q][10:]
    r2 = fresh(card=card)
    L2, s2 = r2.lib(), r2.slots()
    bad = next(n for n, e in L2.items() if e['name'] == 'KICK')
    r2.state(R.REMOVE, struct.pack('>H', bad))
    n2 = r2.put(A, 'KICK AGAIN')
    r2.settle()
    check('a damaged sample gets no id', L2[bad]['id'] == 0 and s2[1][1] == 'bad' and s2[3][1] == 'loaded' and r2.slots()[1] == (n2, 'loaded') and r2.holds(1, A), (s2, r2.slots()))
    # both copies of 0.6's catalog damaged, or not to be read, where there is a library: it stays; where there is none: an empty one, not a crash
    keep = r.lib(), r.slots()
    was = dict(r.cf.card)
    for how in ('damaged', 'not read'):
        r.dsp = R.FastDsp()
        if how == 'damaged':
            for q in (R.S4, R.S4 + 48):
                r.cf.card[q] = r.cf.card[q][:100] + bytes([r.cf.card[q][100] ^ 1]) + r.cf.card[q][101:]
        else:
            r.cf.card = dict(was)
            r.read_fail = lambda q: R.S4 <= q < R.S4 + 96
        r.boot()
        r.up()
        check('0.6\'s catalog %s: the library stays' % how, (r.lib(), r.slots()) == keep, r.slots())
    r.read_fail = None
    c = R.cat06({1: (A, 0x10000, 1.0, 'KICK')}, seq=7)
    c[R.S4] = c[R.S4][:100] + b'\xff' + c[R.S4][101:]
    r.cf.card, r.dsp = c, R.FastDsp()
    r.boot()
    r.up()
    check('a damaged catalog', not r.lib() and not r.slots() and r.state()['flags'] == 0)


def later():
    """a later firmware's entries: kinds this store does not know are kept, with their data's places, whatever happens here"""
    import zlib

    def odd(kind, sector, frames, name, birth, folder=0, rate=0, bad=0, count=0):
        b = (struct.pack('>HHIIII', kind, folder, sector, count or len(frames), rate, R.sum16(frames)) + name.encode().ljust(24, b'\0')
             + struct.pack('>IIHHI', 0, birth, 7, 9, 0x12345678))
        return b + struct.pack('>I', zlib.crc32(b) ^ bad)
    S = {k: R.pattern(60000, k) for k in range(1, 4)}            # 240 sectors each
    W, X = R.pattern(60000, 8), R.pattern(4100, 9)
    aw, ax = R.DATA5 + 240 * 5, R.DATA5 + 240 * 9
    card = made(S, [(1, 1), (6, 3)])
    li = card[R.LIST]                                            # slot 5 names one of them, as no store does
    card[R.LIST] = li[:160] + struct.pack('>HHIII', 20, 3, 0x12345678, len(W), 48000) + b'WAVES'.ljust(16, b'\0') + li[192:]
    ours = {20: odd(3, aw, W, 'WAVES', 4, folder=1), 21: odd(900, ax, X, 'SOMETHING', 5, rate=0xffffffff)}
    gone = {22: odd(3, R.DATA5 + 240 * 12, X, 'DAMAGED', 6, bad=1), 23: odd(3, R.CARD_END, X, 'OUTSIDE', 7), 24: odd(3, aw + 3, X, 'CROOKED', 8),
            25: odd(3, R.DATA5 + 240 * 13, X, 'TOO LONG', 9, count=0xfffffff0)}
    ix = bytearray(R.on_card(card, R.INDEX, 2048))
    for num, e in {**ours, **gone}.items():
        ix[64 * num:64 * num + 64] = e
    for i in range(2048):
        card[R.INDEX + i] = bytes(ix[512 * i:512 * i + 512])
    data = {}
    for at, f in ((aw, W), (ax, X)):
        d = R.pcm(f).ljust(R.ext(len(f)), b'\0')
        for i in range(len(d) // 512):
            card[at + i] = data[at + i] = d[512 * i:512 * i + 512]
    card[R.EXTRA + 20] = data[R.EXTRA + 20] = bytes(range(256)) * 2
    fo = struct.pack('>HH', 1, 0) + b'TABLES'.ljust(24, b'\0')
    card[R.FOLD] = bytes(32) + fo + struct.pack('>I', zlib.crc32(fo)) + bytes(448)

    def kept(r, folder=1):
        """both entries as the later firmware wrote them, on the +Drive and in LIB, and every sector of their data"""
        ix = R.on_card(r.cf.card, R.INDEX, 2048)
        L = r.lib()
        return all(ix[64 * n:64 * n + 64] == e for n, e in ours.items()) and all(r.cf.card[a] == b for a, b in data.items()) \
            and (L[20]['kind'], L[20]['folder'], L[20]['name'], L[21]['kind'], L[21]['name'], L[21]['rate']) == (3, folder, 'WAVES', 900, 'SOMETHING', 0xffffffff)
    r = fresh(card=card)
    s, L = r.state(), r.lib()
    used = 3 * 240 + 240 + 32                                    # 4,100 frames: 17 sectors, two units
    check('kept at power-on, the bad ones not', kept(r) and set(L) == {1, 2, 3, 20, 21} and s['samples'] == 5 and s['sectors'] - s['free'] == used and r.folders() == {1: (0, 'TABLES')},
          (sorted(L), s['sectors'] - s['free']))
    check('the slots: ours play, one that names theirs is empty of sound', r.slots()[1] == (1, 'loaded') and r.slots()[6] == (3, 'loaded') and r.slots()[5][1] == 'missing' and r.dir(5)[1] == 0, r.slots())
    st = [r.assign((7, 20)), r.assign((7, 21)), r.state(R.RMDIR, struct.pack('>H', 1))['status'], r.put(X, 'THEIRS', kind=3)['status'], r.ask(R.READ, struct.pack('>HIH', 20, 100, 200))]
    check('no slot has them, their folder is not empty, their data can be read', st[:4] == [7, 7, 8, 1] and st[4][0] == 0 and st[4][1][6:] == struct.pack('<200h', *W[100:300]), st[:4])
    r.cf.call('sms_hear', 0, 0x0100, R.direct(20))
    r.settle()
    check('nor does listening play one', not [i for i in range(1, 8) if r.dir(128 * i)[1]] and r.state()['flags'] == 0)
    r.cf.call('sms_hear', -1, 0, 0)
    # samples sent, removed and sent again fill every free place round theirs; their index sector is written many times
    mine = {}
    for k in range(12):
        f = R.pattern(60000 if k % 3 else 5000, 20 + k)
        mine[r.put(f, 'M%d' % k)] = f
    r.state(R.REMOVE, struct.pack('>HHH', 2, *list(mine)[3:5]))
    for n in list(mine)[3:5]:
        del mine[n]
    for k in range(4):
        f = R.pattern(30000, 50 + k)
        mine[r.put(f, 'N%d' % k)] = f
    r.settle()
    near = [n for n in mine if 16 <= n < 24]

    def whole(r):
        L = r.lib()
        return all(R.on_card(r.cf.card, L[n]['sector'], R.ext(len(f)) // 512)[:2 * len(f)] == R.pcm(f) for n, f in mine.items())
    check('samples come and go round them', kept(r) and whole(r) and not {20, 21} & set(mine), dict(numbers=sorted(mine), in_their_index_sector=near))
    for q in range(2):
        r.dsp = R.FastDsp()
        r.boot()
        r.up()
        r.settle()
        check('off and on, %d' % (q + 1), kept(r) and whole(r) and set(r.lib()) == {1, 3, 20, 21} | set(mine) and r.state()['flags'] == 0, sorted(r.lib()))
    # 0.6 in between
    r.cf.card.update(R.cat06({1: (R.pattern(9000, 1), 0x10000, 1.0, 'KICK')}, seq=8))
    r.dsp = R.FastDsp()
    r.boot()
    r.up()
    r.settle()
    check('0.6 in between', kept(r) and whole(r) and 'KICK' in names(r).values(), names(r))
    # what the user does with them by hand: into another folder, renamed, removed
    r.state(R.FILE, struct.pack('>HH', 0, 20))
    r.state(R.RENAME, struct.pack('>H', 21) + b'NEW NAME'.ljust(24, b'\0'))
    r.settle()
    r.dsp = R.FastDsp()
    r.boot()
    r.up()
    L = r.lib()
    e = R.on_card(r.cf.card, R.INDEX, 2048)[64 * 20:64 * 22]
    check('moved and renamed: nothing else of them changes', L[20]['folder'] == 0 and L[21]['name'] == 'NEW NAME' and L[21]['kind'] == 900
          and e[:2] + e[4:60] == ours[20][:2] + ours[20][4:60] and e[64:84] + e[108:124] == ours[21][:20] + ours[21][44:60], e.hex())
    f0 = r.state()['free']
    r.state(R.REMOVE, struct.pack('>HH', 20, 21))
    r.settle()
    check('removed: their places are free again', r.state()['free'] == f0 + 240 + 32 and not {20, 21} & set(r.lib()))
    # a folder that is gone or damaged: what was in it is at the top from then on, however often its neighbours are saved
    for what in ('gone', 'damaged'):
        card = made(S, [(1, 1)])
        ix = bytearray(R.on_card(card, R.INDEX, 2048))
        for num, e in ((4, odd(3, aw, W, 'WAVES', 4, folder=2)), (5, entry(5, ax, X, 'IN A FOLDER', birth=5))):
            if num == 5:
                e = e[:2] + struct.pack('>H', 2) + e[4:60]
                e += struct.pack('>I', zlib.crc32(e))
            ix[64 * num:64 * num + 64] = e
        for i in range(2048):
            card[R.INDEX + i] = bytes(ix[512 * i:512 * i + 512])
        card.update({k: v for k, v in data.items() if k >= R.DATA5})
        if what == 'damaged':
            card[R.FOLD] = bytes(64) + fo + struct.pack('>I', zlib.crc32(fo) ^ 1) + bytes(416)
        r = fresh(card=card)
        got = [sorted(r.lib())]
        for q in range(3):
            r.state(R.RENAME, struct.pack('>H', 1) + (b'NEIGHBOUR %d' % q).ljust(24, b'\0'))
            r.settle()
            r.dsp = R.FastDsp()
            r.boot()
            r.up()
            got.append(sorted(r.lib()))
        L, s = r.lib(), r.state()
        check('a folder that is %s: what was in it stays' % what, got == [[1, 2, 3, 4, 5]] * 4 and L[4]['folder'] == L[5]['folder'] == 0 and L[4]['kind'] == 3 and s['sectors'] - s['free'] == used
              and all(r.cf.card[a] == b for a, b in data.items() if a >= R.DATA5), (got, s['sectors'] - s['free']))
    # a folder in a folder that is damaged
    f3 = struct.pack('>HH', 1, 2) + b'INNER'.ljust(24, b'\0')
    card = made(S, [(1, 1)])
    card[R.FOLD] = bytes(64) + fo + struct.pack('>I', zlib.crc32(fo) ^ 1) + f3 + struct.pack('>I', zlib.crc32(f3)) + bytes(384)
    r = fresh(card=card)
    d = [r.folders()]
    r.state(R.MKDIR, struct.pack('>H', 3) + b'NEW'.ljust(24, b'\0'))
    r.settle()
    r.dsp = R.FastDsp()
    r.boot()
    r.up()
    d.append(r.folders())
    check('a folder whose own is damaged is at the top', d == [{3: (0, 'INNER')}, {3: (0, 'INNER'), 1: (3, 'NEW')}], d)
    # the ends: a place that runs over the end of all numbers, a long one that fits (longer than the sound memory), one that does not
    card = made(S, [(1, 1)])
    ix = bytearray(R.on_card(card, R.INDEX, 2048))
    big = 0x20000000                                             # 1 GB of words' bytes: 2,097,152 sectors
    for num, e in {4: odd(3, 0xfffffff0, X, 'ROUND THE END', 4, count=4096), 5: odd(3, R.DATA5 + 240 * 20, X, 'LONG', 5, count=big), 6: odd(3, R.CARD_END - 16, X, 'OVER THE END', 6, count=big),
                   7: entry(7, 0xfffffff0, R.pattern(4096, 1), 'A SAMPLE ROUND THE END')}.items():
        ix[64 * num:64 * num + 64] = e
    for i in range(2048):
        card[R.INDEX + i] = bytes(ix[512 * i:512 * i + 512])
    r = fresh(card=card)
    s = r.state()
    check('the ends of the +Drive', sorted(r.lib()) == [1, 2, 3, 5] and s['sectors'] - s['free'] == 3 * 240 + 2 * big // 512 and s['flags'] == 0 and r.slots()[1] == (1, 'loaded'), (sorted(r.lib()), s['sectors'] - s['free']))


def repair():
    """a damaged folder with many samples, 0.6's list changed at the same time, the power cut at every write; a +Drive error on the way;
    two entries on one place"""
    import zlib
    S = {k: [((i * 7 + k * 31) % 2000) - 1000 for i in range(64)] for k in range(1, 901)}        # 113 sectors of entries: two transactions
    card = made(S, [(1, 1), (900, 900)])
    ix = bytearray(R.on_card(card, R.INDEX, 2048))
    for k in S:
        e = ix[64 * k:64 * k + 2] + struct.pack('>H', 2) + ix[64 * k + 4:64 * k + 60]
        ix[64 * k:64 * k + 64] = e + struct.pack('>I', zlib.crc32(e))
    for i in range(2048):
        card[R.INDEX + i] = bytes(ix[512 * i:512 * i + 512])
    A, B = R.pattern(900, 1), R.pattern(1000, 2)
    card.update(R.cat06({1: (A, 0x10000, 1.0, 'KICK'), 2: (B, 0x10000 + R.ext(len(A)), 1.0, 'SNARE')}, seq=8))
    what = lambda r: ({n: (e['name'], e['folder'], e['kind'], e['frames']) for n, e in r.tables()[0].items()}, r.folders(), r.slots())
    r = R.Rig(card=dict(card), dsp=R.FastDsp())
    r.wlog = []
    r.boot()
    r.up()
    r.settle(first=600)
    log, r.wlog, good = r.wlog, None, what(r)
    kick = [n for n, e in good[0].items() if e[0] == 'KICK']
    check('900 samples of a damaged folder at the top, 0.6\'s two in theirs', len(good[0]) == 902 and all(good[0][k][1] == 0 for k in S) and len(kick) == 1 and good[0][kick[0]][1] != 0, dict(writes=len(log), folders=good[1]))
    bad, cuts = [], 0
    seen = 0
    for k in range(len(log)):
        seen += shared(log[k][0], len(log[k][1]))
        if shared(log[k][0], len(log[k][1])) and seen % 41:        # 902 entries of the list, one after another: some of them
            continue
        for torn in sorted({0, len(log[k][1]) // 1024} - {len(log[k][1]) // 512}):
            c = dict(card)
            for sector, b in log[:k] + [(log[k][0], log[k][1][:512 * torn])]:
                for q in range(len(b) // 512):
                    c[sector + q] = b[512 * q:512 * q + 512]
            r.cf.card, r.dsp, cuts = c, R.FastDsp(), cuts + 1
            r.boot()
            r.up()
            r.settle(first=600)
            v = what(r)
            if v != good or r.state()['flags']:
                bad.append((k, torn, len(v[0]), sorted(set(good[0]) - set(v[0]))[:4], v[1], r.state()['flags']))
    check('a cut at every write of the repair, whole and torn', not bad, dict(writes=[(hex(a), len(b) // 512) for a, b in log], cuts=cuts, bad=bad[:3]))
    tries = [0]                                                  # the last thing the reading looks at fails, twice

    def fail(q):
        tries[0] += q == R.MARK
        return q == R.MARK and tries[0] <= 2
    r.cf.card, r.dsp, r.read_fail = dict(card), R.FastDsp(), fail
    r.boot()
    for _ in range(9000):
        if tries[0] > 2:
            break
        r.run()
    r.up()
    r.read_fail = None
    r.settle(first=600)
    ok = what(r) == good
    r.dsp = R.FastDsp()
    r.boot()
    r.up()
    check('an error after the repair began, then another try', tries[0] == 3 and ok and what(r) == good and r.state()['flags'] == 0, (tries, r.state()))
    # two entries on one place, whatever their kinds: the one with the higher birth
    P = {k: R.pattern(60000, k) for k in range(1, 4)}
    res = {}
    for births in ((5, 50), (50, 5)):
        for kind in (1, 3):
            c = made(P)
            ix = bytearray(R.on_card(c, R.INDEX, 2048))
            for num, birth, kd in ((2, births[0], 1), (9, births[1], kind)):
                e = struct.pack('>H', kd) + entry(num, R.DATA5 + 240, P[2], 'N%d' % num, birth=birth)[2:60]
                ix[64 * num:64 * num + 64] = e + struct.pack('>I', zlib.crc32(e))
            for i in range(2048):
                c[R.INDEX + i] = bytes(ix[512 * i:512 * i + 512])
            q = fresh(card=c)
            a = sorted(q.lib()), q.state()['sectors'] - q.state()['free']
            q.settle(first=600)
            q.dsp = R.FastDsp()
            q.boot()
            q.up()
            res['%s kind %d' % (births, kind)] = a == ([1, 3, 9] if births[1] > births[0] else [1, 2, 3], 720) and sorted(q.lib()) == a[0]
    check('two on one place, a sample and another kind', all(res.values()), res)
    # the superblock names, for 0.6's slots, a number that is empty, one that is not 0.6's sample, and a right one: a cut can leave the first
    F = R.pattern(900, 1)

    def named(m):
        """m sectors of entries of a damaged folder, all to be saved, and such a superblock"""
        n = 8 * m - 1
        c = made({k: S[k] for k in range(1, n + 1)} if n else {})
        ix = bytearray(R.on_card(c, R.INDEX, 2048))
        for k in range(1, n + 1):
            e = ix[64 * k:64 * k + 2] + struct.pack('>H', 2) + ix[64 * k + 4:64 * k + 60]
            ix[64 * k:64 * k + 64] = e + struct.pack('>I', zlib.crc32(e))
        o = R.cat06({3: (F, 0x10000, 1.0, 'KICK')}, seq=8)
        c.update(o)
        e = entry(3, R.S4 + 128, F, 'KICK', birth=3)
        ix[192:256] = e
        for i in range(2048):
            c[R.INDEX + i] = bytes(ix[512 * i:512 * i + 512])
        num = [n + 1, 2, 3] + [0] * 61                           # slot 1: empty, the next to be given; slot 2: one sent to 0.6.1; slot 3: right
        c[R.SUPER] = c[R.SUPER + 8] = R.seal((b'DWS5' + struct.pack('>III64H', 5, 8, 0, *num)).ljust(512, b'\0'))
        return c, n
    said = lambda r: [struct.unpack('>3H', r.cf.card[a][16:22]) for a in (R.SUPER, R.SUPER + 8)]
    res = {}
    for m in (1, 96, 97, 98, 99, 100, 101):
        c, n = named(m)
        q = fresh(card=c)
        q.settle(first=600)
        N = q.put(R.pattern(500, 9), 'NEXT')
        q.dsp = R.FastDsp()
        q.boot()
        q.up()
        L = q.lib()
        res[m] = (said(q), N == n + 1, len(L) == n + 1 and all(e['folder'] == 0 for e in L.values()) and L[N]['name'] == 'NEXT' and L[3]['name'] == 'KICK')
    check('what 0.6\'s slots name, with a transaction just full', all(x == ([(0, 0, 3)] * 2, True, True) for x in res.values()), res)


KITS, KSZ, TAIL = 0xae0200, 0x2a00, 0x28b0
STORED = 0x46b00000 + 0x200000                  # a stored project in the emulated memory, in the region's unused part


def stored(r, sounds, seed=1):
    """a stored project: sounds {(kit, track): (type, SAMP)}; -> its address"""
    import random
    rnd = random.Random(seed)
    b = bytearray(0xc4b004)
    b[0:4] = b'\xbe\xef\xba\xce'
    for k in range(129):
        o = KITS + KSZ * k
        b[o:o + 4] = b'\xbe\xef\xba\xce'
        b[o + 8:o + 24] = bytes(rnd.randrange(65, 90) for _ in range(16))
        for t in range(16):
            s = o + 0x3c + 0x167 * t
            b[s:s + 8] = b'\xbe\xef\xba\xce\0\0\0\3'
        b[o + 0x28ab:o + 0x28af] = b'\xba\xce\xf0\x0c'
    for (k, t), (typ, w) in sounds.items():
        s = KITS + KSZ * k + 0x3c + 0x167 * t
        b[s + 0xf4] = typ
        b[s + 0x64:s + 0x66] = struct.pack('>H', w)
    r.uc.mem_write(STORED, bytes(b[:0x4f0000]) if len(b) > 0x500000 else bytes(b))
    return bytes(b)


class Proj:
    """a stored project lies in memory of its own (12.9 MB)"""
    AT = 0x50000000

    def __init__(self, r):
        self.r = r
        r.uc.mem_map(self.AT, 0xd00000)

    def load(self, b):
        self.r.uc.mem_write(self.AT, b)

    def save(self):
        self.r.cf.call('smps_project_packed', self.AT)
        return bytes(self.r.uc.mem_read(self.AT, 0xc4b004))

    def unpack(self):
        self.r.cf.call('smps_project_unpacked', self.AT)


def make_stored(sounds, seed=1):
    class X:
        class uc:
            @staticmethod
            def mem_write(a, b):
                pass
    return stored(X, sounds, seed)


def tails(b):
    return b''.join(b[KITS + KSZ * k + TAIL:KITS + KSZ * k + KSZ] for k in range(129))


def tail_of(b, k):
    """kit k's end read by the note alone: ({n: (flags, sum or id, frames)}, its hash fits, its name's CRC) or None"""
    import zlib
    o = KITS + KSZ * k
    t = b[o + TAIL:o + KSZ]
    magic, crc, h, name = struct.unpack('>4sIII', t[320:])
    if magic != b'DWSL' or crc != zlib.crc32(bytes([k]) + t[:320]):
        return None
    x = 0x44575331
    for w in struct.unpack('>%dI' % (0x28ac // 4), b[o:o + 0x28ac]):
        x = ((x << 5 | x >> 27) & R.M) + w & R.M
    out = {}
    for j in range(10):
        num, fl, sm, fr = struct.unpack('>HHII', t[32 * j:32 * j + 12])
        if fl & 1:
            out[10 * k + j + 1] = (fl, sm, fr)
    return out, x == h, name


def file_list(b):
    """the whole list of a stored project, or None; the kits' hashes that do not fit"""
    import zlib
    t = [tail_of(b, k) for k in range(129)]
    if not any(t):
        return None, 129
    out = {}
    for x in t:
        if x:
            out.update(x[0])
    return out, sum(not x or not x[1] or x[2] != zlib.crc32(b[8:24]) for x in t)


def without_tails(b):
    b = bytearray(b)
    for k in range(129):
        b[KITS + KSZ * k + TAIL:KITS + KSZ * k + KSZ] = bytes(336)
    return bytes(b)


def project():
    r = fresh()
    p = Proj(r)
    S = {k: R.pattern(2000 + 700 * k, k) for k in range(1, 7)}
    num = {k: r.put(f, 'S%d' % k) for k, f in S.items()}
    H9 = R.n_of('H', 9)
    r.assign((1, num[1]), (2, num[2]), (H9, num[3]))
    r.settle()
    one = r.slots()
    plain = make_stored({(0, 0): (5, 0x0100), (3, 5): (5, 0x0907)})
    p.load(plain)
    f1 = p.save()
    fl = file_list(f1)
    check('saved with its list', without_tails(f1) == plain and len(f1) == len(plain) and fl == ({n: (3, R.ident(S[k]), len(S[k])) for n, k in ((1, 1), (2, 2), (H9, 3))}, 0), fl)
    r.assign((1, num[4]), (2, 0), (7, num[5]))
    r.settle()
    p.load(make_stored({(0, 0): (5, 0x0100)}, seed=2))
    f2 = p.save()
    two = r.slots()
    g0 = r.state()['gen']
    p.load(f1)
    n0 = len(r.dsp.log)
    p.unpack()
    r.project(4, b'ONE')
    r.settle()
    v1 = r.slots()
    p.load(f2)
    p.unpack()
    r.project(5, b'TWO')
    r.settle()
    check('a load is a new generation', r.state()['gen'] > g0)
    check('loaded: its own slots', v1 == one and r.slots() == two and r.holds(1, S[4]) and r.dir(2)[1] == 0 and r.holds(7, S[5]), dict(one=v1, two=r.slots()))
    hdr = r.cf.card[R.ACT]
    check('the active list knows its project', hdr == R.seal(hdr) and hdr[:4] == b'DWSA' and struct.unpack('>i', hdr[8:12])[0] == 5 and hdr[12:15] == b'TWO', hdr[:28].hex())
    r.dsp = R.FastDsp()
    r.boot()
    r.up()
    check('off and on: the same project', r.slots() == two)
    # a power cycle in which another firmware loaded project 4 (its file on the +Drive), or one that is not saved
    def on_drive(slot, b):
        for k in range(len(b) // 512 + 1):
            x = b[512 * k:512 * k + 512].ljust(512, b'\0')
            r.cf.card[0x58000 + 0x8000 * slot + k] = x
    on_drive(4, f1)
    r.dsp = R.FastDsp()
    r.project(4, b'ONE')
    r.boot()
    r.up()
    check('another project than the list\'s at power-on: its file\'s list', r.slots() == one, r.slots())
    r.assign((3, num[6]))
    r.settle()
    # saved since by a firmware that does not know the list (0.6): the same project, a new one it made in the same buffer, a damaged end; without SAMPLER
    def loaded(b):
        r.cf.call('smps_project_new')
        p.load(bytes(b))
        p.unpack()
        r.settle()
        return r.slots()
    x = bytearray(f2)
    x[KITS + 0x3c + 0x20] ^= 1
    same = loaded(x)
    y = bytearray(x)
    y[8:16] = b'NEW ONE\0'
    new = loaded(y)
    z = bytearray(f2)
    z[8:16] = b'RENAMED\0'
    ren = loaded(z)
    q = bytearray(f2)
    q[KITS + KSZ * 1 + TAIL + 5] ^= 4           # kit 1's ten: n 11 to 20
    dam = loaded(q)
    u = bytearray(f2)
    u[KITS + KSZ * 3:KITS + KSZ * 4] = u[KITS:KITS + KSZ]       # a kit cloned whole over another: its end is not that kit's
    clone = loaded(u)
    none = loaded(make_stored({(0, 0): (1, 0x0100)}))
    check('saved by another firmware, renamed, damaged, cloned: the list stays; not in a new project it made', same == ren == dam == clone == two and new == {} and none == {}, dict(same=same, new=new, ren=ren, dam=dam, clone=clone))
    # another unit: other numbers, the same samples; one it does not have
    r2 = fresh()
    p2 = Proj(r2)
    m = {k: r2.put(S[k], 'X%d' % k) for k in (3, 5, 4)}
    p2.load(f1)
    p2.unpack()
    r2.settle()
    c = r2.slots()
    r2.put(S[1], 'S1')
    d = r2.slots()
    check('on another unit: by their sound', c == {1: (0, 'missing'), 2: (0, 'missing'), H9: (m[3], 'loaded')} and d[1][1] == 'loaded' and r2.holds(1, S[1]) and r2.holds(H9, S[3]), dict(before=c, after=d))
    # a new project, and events before the library is read
    r.cf.call('smps_project_new')
    r.settle()
    check('a new project starts empty', r.slots() == {})
    for ev in ('unpacked', 'new'):
        r.dsp = R.FastDsp()
        r.project(4, b'ONE')
        r.boot()
        if ev == 'new':
            r.cf.call('smps_project_new')
        else:
            p.load(f1)
            p.unpack()
        r.up()
        check('%s before the library is read' % ev, r.slots() == (one if ev == 'unpacked' else {}), r.slots())
    # all 1,016 slots in one file
    allb = [(n, num[1 + n % 6]) for n in range(1, 1024) if n & 127]
    for i in range(0, len(allb), 64):
        assert r.assign(*allb[i:i + 64]) == 0
    r.settle()
    full = r.slots()
    p.load(plain)
    f = p.save()
    r.cf.call('smps_project_new')
    r.settle()
    p.load(f)
    p.unpack()
    r.settle()
    s = r.state()
    check('1,016 slots', len(full) == 1016 and r.slots() == full and s['used'] == 1016 and all(x[1] == 'loaded' for x in full.values()) and s['need'] == sum(R.ext(len(x)) for x in S.values()), dict(used=s['used']))
    # 0.6's projects on a unit that had 0.6
    A = R.pattern(9000, 1)
    r3 = fresh(card=R.cat06({1: (A, 0x10000, 1.0, 'KICK'), 40: (S[2], 0x40000, 1.0, 'HAT')}))
    p3 = Proj(r3)
    first = r3.slots()
    r3.assign((1, 0), (9, r3.put(S[3], 'NEW')))
    r3.settle()
    p3.load(plain)
    p3.unpack()
    r3.settle()
    leg = r3.slots()
    p3.load(make_stored({(0, 0): (1, 0x0100)}))
    p3.unpack()
    r3.settle()
    pool = bytearray(make_stored({}))
    pool[0xc32c04 + 0x167 * 77 + 0xf4] = 5
    e = r3.slots()
    p3.load(bytes(pool))
    p3.unpack()
    r3.settle()
    check('0.6\'s projects: with SAMPLER its 64, without none', set(first) == {1, 40} and leg == first and e == {} and r3.slots() == first, dict(first=first, legacy=leg, none=e))


SND_AT = 0x47300000


def preset():
    r = fresh(card=R.cat06({5: (R.pattern(9000, 1), 0x10000, 1.0, 'OLD5'), 6: (R.pattern(6000, 8), 0x20000, 1.0, 'OLD6')}))
    S = {k: R.pattern(2000 + 700 * k, k) for k in range(1, 5)}
    num = {k: r.put(f, 'S%d' % k) for k, f in S.items()}
    old = {n: x[0] for n, x in r.slots().items()}
    C3 = R.n_of('C', 3)
    r.assign((1, num[1]), (C3, num[2]))
    r.settle()

    def record(typ, w, kind=0):
        b = bytearray(364)
        b[0:4] = struct.pack('>I', 3)
        b[4] = kind
        s = 5
        b[s:s + 8] = b'\xbe\xef\xba\xce\0\0\0\3'
        b[s + 0x1c:s + 0xf4] = bytes((7 * i) & 0xff for i in range(0xd8))
        for q in range(4, 36, 4):
            b[s + 0x1c + 2 * q:s + 0x1e + 2 * q] = b'\0\0'
        b[s + 0x64:s + 0x66] = struct.pack('>H', w)
        b[s + 0xf4] = typ
        return bytes(b)

    def do(fn, b):
        r.uc.mem_write(SND_AT, b)
        r.cf.call(fn, SND_AT)
        return bytes(r.uc.mem_read(SND_AT, len(b)))
    samp = lambda b, o=5: struct.unpack('>H', b[o + 0x64:o + 0x66])[0]
    raw = record(5, R.word(C3))
    disk = do('smps_preset_write', raw)
    diff = [i for i in range(364) if raw[i] != disk[i]]
    spare = {5 + 0x1c + 2 * q + j for q in range(4, 29, 4) for j in (0, 1)}
    check('saved: only the words the OS leaves zero', set(diff) <= spare and diff, dict(bytes=len(diff)))
    back = do('smps_preset_read', disk)
    check('read in the same project: as it was', back == raw)
    r.state(R.SWAP, struct.pack('>HH', C3, 9))
    r.settle()
    moved = samp(do('smps_preset_read', disk))
    r.assign((9, 0))
    r.settle()
    none = samp(do('smps_preset_read', disk))
    check('its slot moved, its slot gone', moved == R.word(9) and none == R.direct(num[2]), (hex(moved), hex(none)))
    other = [do('smps_preset_write', record(3, 0x0100)) == record(3, 0x0100), do('smps_preset_read', record(3, 0x0500)) == record(3, 0x0500),
             do('smps_preset_write', record(5, 0x0100, 1)) == record(5, 0x0100, 1)]
    check('other machines, MIDI presets: untouched', all(other), other)
    o5 = samp(do('smps_preset_read', record(5, 0x0500)))
    r.assign((5, num[4]))
    r.settle()
    o5b = samp(do('smps_preset_read', record(5, 0x0500)))
    o9 = samp(do('smps_preset_read', record(5, 0x0900)))
    check('0.6\'s presets: its slot\'s sample, wherever it is now', o5 == R.word(5) and o5b == R.direct(old[5]) and o9 == 0x0900, (hex(o5), hex(o5b), hex(o9)))
    e = do('smps_preset_write', record(5, 0x2000))
    f = do('smps_preset_read', e)
    check('saved with an empty slot: as it was', samp(f) == 0x2000 and f == record(5, 0x2000))
    r.state(R.REMOVE, struct.pack('>H', num[2]))
    r.settle()
    g = samp(do('smps_preset_read', disk))
    r.assign((30, num[3]))
    r.settle()
    d3 = do('smps_preset_write', record(5, R.word(30)))
    r.state(R.REMOVE, struct.pack('>H', num[3]))
    r.settle()
    m1 = do('smps_preset_write', record(5, R.word(30)))
    m2 = samp(do('smps_preset_read', d3))
    num[3] = r.put(S[3], 'S3 BACK')
    r.assign((31, num[3]), (30, 0))
    r.settle()
    m3 = samp(do('smps_preset_read', m1))
    r.assign((31, 0))
    r.settle()
    check('its sample is not in the library: none, not another; a slot that misses it says which', g == 0x0080 and m2 == R.word(30) and m3 == R.word(31), (hex(g), hex(m2), hex(m3)))
    r.put(S[2], 'S2 BACK')
    h = samp(do('smps_preset_read', disk))
    d = R.lib_num = next(n for n, x in r.lib().items() if x['name'] == 'S2 BACK')
    check('sent again: found by its sound', h == R.direct(d), hex(h))

    def sound(typ, w):
        b = bytearray(0x48b)
        b[0xde] = typ
        b[0x4c:0x4e] = struct.pack('>H', w)
        return bytes(b)
    ls = lambda b, o=0: struct.unpack('>H', b[o + 0x4c:o + 0x4e])[0]
    x = ls(do('smps_sound_in', sound(5, R.direct(d))))
    r.settle()
    y = ls(do('smps_sound_in', sound(5, R.direct(d))))
    k = [ls(do('smps_sound_in', sound(t, w))) for t, w in ((5, 0x0502), (2, R.direct(d)), (5, 0x0080), (5, R.direct(9999)))]
    check('put on a track: the first empty slot, once', x == R.word(2) and y == x and r.slots()[2] == (d, 'loaded') and k == [0x0502, R.direct(d), 0x0080, R.direct(9999)], (hex(x), [hex(q) for q in k]))
    kit = bytearray(0x5d71)
    for i in range(16):
        kit[0x34 + 0x48b * i:0x34 + 0x48b * (i + 1)] = sound(5 if i < 5 else 0, R.direct(num[3]) if i in (0, 3) else R.direct(old[6]) if i == 1 else 0x0101)
    out = do('smps_kit_in', bytes(kit))
    r.settle()
    w = [ls(out, 0x34 + 0x48b * i) for i in range(6)]
    check('a kit into the pattern', w[0] == w[3] == R.word(3) and w[1] == R.word(6) and w[2] == w[4] == 0x0101 and r.slots()[3] == (num[3], 'loaded'), [hex(q) for q in w])
    sk = bytearray(0x2a00)
    for i in range(16):
        s_ = 0x3c + 0x167 * i
        sk[s_ + 0xf4] = 5 if i != 7 else 1
        sk[s_ + 0x64:s_ + 0x66] = struct.pack('>H', R.word((1, 2, 3)[i % 3]))
    kd = do('smps_kit_write', bytes(sk))
    r.assign((1, num[4]), (2, num[1]), (3, 0))
    r.settle()
    kr = do('smps_kit_read', kd)
    w = [struct.unpack('>H', kr[0x3c + 0x167 * i + 0x64:0x3c + 0x167 * i + 0x66])[0] for i in range(16)]
    want = [R.word(2), R.direct(d), R.direct(num[3])]
    check('a stored kit', all(w[i] == want[i % 3] for i in range(16) if i != 7) and w[7] == R.word(2) and kd[0x3c + 0x167 * 7:0x3c + 0x167 * 8] == bytes(sk[0x3c + 0x167 * 7:0x3c + 0x167 * 8]), [hex(q) for q in w])


def loader():
    r = fresh()
    p = Proj(r)
    S = {k: R.pattern(40000 + 100 * k, k) for k in range(1, 9)}
    num = {k: r.put(f, 'S%d' % k) for k, f in S.items()}
    r.assign(*[(k, num[k]) for k in range(1, 5)])
    r.settle()
    p.load(make_stored({(0, 0): (5, 0x0100)}))
    one, v1 = p.save(), r.slots()
    r.assign((1, num[5]), (3, num[6]), (4, 0), (10, num[7]))
    p.load(make_stored({(0, 0): (5, 0x0100)}, 3))
    two = p.save()
    for _ in range(3):
        r.run()
    mid = r.state()
    p.load(one)
    p.unpack()
    now = r.state()
    muted = [r.v('mute')]
    while r.v('mute'):
        r.run()
        muted.append(r.v('mute'))
    dirs = [r.dir(n)[:2] for n in (1, 2, 3, 4, 10)]
    r.settle()
    check('another project in the middle of a load', r.slots() == v1 and all(r.holds(k, S[k]) for k in range(1, 5)) and r.dir(10)[1] == 0, dict(was=mid['step'], done=mid['done'], total=mid['total'], frames_without_notes=len(muted)))
    n0 = len(r.dsp.log)
    p.load(two)
    p.unpack()
    r.project(2, b'TWO', kit=[(5, R.word(10))] + [(0, 0x0100)] * 15)
    r.settle()
    log = [x for x in r.dsp.log[n0:] if x[0] == 'cmd' and x[1] == 4]
    keep = r.holds(2, S[2])
    check('only what the new one lacks is loaded, its kit\'s first', keep and r.holds(1, S[5]) and r.holds(3, S[6]) and r.holds(10, S[7]) and sum(x[3] for x in log) * 4 == sum(R.ext(len(S[k])) for k in (5, 6, 7))
          and r.dir(10)[0] < r.dir(1)[0], dict(streams=[(x[2] * 4, x[3] * 4) for x in log], dir10=r.dir(10)[:2], dir1=r.dir(1)[:2]))
    # samples sent while others load
    r.dsp = R.FastDsp()
    r.boot()
    while r.state()['flags'] & 32 or r.state()['step'] != 'loading':
        r.run()
    a = r.put(R.pattern(20000, 9), 'DURING', settle=False)
    s = r.state()
    r.settle()
    check('a sample sent during a load', a in r.lib() and all(x[1] == 'loaded' for x in r.slots().values()) and R.on_card(r.cf.card, r.lib()[a]['sector'], 79)[:40000] == R.pcm(R.pattern(20000, 9)), dict(step_after=s['step'], flags=s['flags']))
    # the sample removed while it is being loaded, its place written over
    r.assign((20, num[8]), (21, num[4]))
    r.run()
    r.state(R.REMOVE, struct.pack('>H', num[8]))
    b = r.put(R.pattern(40000, 11), 'OVER IT')
    r.settle()
    sl = r.slots()
    check('removed while it loads', sl[20] == (0, 'missing') and sl[21][1] == 'loaded' and r.holds(21, S[4]) and r.dir(20)[1] == 0 and r.lib()[b]['frames'] == 40000, sl)


def memory():
    r = fresh()
    POOL = r.state()['pool']
    big = {k: R.pattern(150000, k) for k in range(1, 5)}            # 300,032 bytes each, 1 MB in all
    num = {k: r.put(f, 'B%d' % k) for k, f in big.items()}
    st = [r.assign((k, num[k])) for k in range(1, 5)]
    r.settle()
    check('full', POOL == 0x100000 and st == [0, 0, 0, 6] and all(r.holds(k, big[k]) for k in (1, 2, 3)) and set(r.slots()) == {1, 2, 3}, dict(status=st, need=r.state()['need']))
    small = {k: R.pattern(37000, k) for k in range(5, 12)}          # 74,240 each
    num.update({k: r.put(f, 'S%d' % k) for k, f in small.items()})
    r.assign((2, 0))
    st = r.assign(*[(k, num[k]) for k in (5, 6, 7, 8, 9, 10)])
    r.settle()
    ok = st == 0 and all(r.holds(k, small[k]) for k in (5, 6, 7, 8, 9, 10))
    # now holes: every other small one goes, and a big one must fit again: all placed anew
    r.assign((5, 0), (7, 0), (9, 0))
    r.settle()
    n0 = len(r.dsp.log)
    r.assign((6, 0), (4, num[4]))
    r.settle()
    check('in pieces: placed anew', ok and r.holds(4, big[4]) and all(r.holds(k, big[k]) for k in (1, 3)) and all(r.holds(k, small[k]) for k in (8, 10)) and all(x[1] == 'loaded' for x in r.slots().values()), r.slots())
    # a list that does not fit (made on another unit's terms): what fits is there, the rest says so
    p = Proj(r)
    b = bytearray(make_stored({(0, 0): (5, 0x0100)}))
    for k in range(1, 5):
        r.uc.mem_write(R.REGION + 0x40000 + 32 * k, struct.pack('>HHIII', num[k], 1, R.sum16(big[k]), 150000, 48000) + b'B%d'.ljust(16, b'\0')[:16])
    p.load(bytes(b))
    f = p.save()
    r.cf.call('smps_project_new')
    r.settle()
    p.load(f)
    p.unpack()
    r.settle()
    sl = r.slots()
    check('more than fits', sorted(x[1] for n, x in sl.items() if n <= 4) == ['loaded'] * 3 + ['noroom'], sl)
    r.assign((1, 0))
    r.settle()
    check('and when one goes', {x[1] for x in r.slots().values()} == {'loaded'} and r.state()['flags'] == 0, r.slots())


def whole():
    """all 1,016 slots while voices play and messages are answered: the DSP's directory entry by entry"""
    r = fresh()
    r.dsp.heads = True
    S = {k: R.pattern(1000 + 100 * k, k) for k in range(1, 9)}
    num = {k: r.put(f, 'S%d' % k) for k, f in S.items()}
    pairs = [(n, 1 + n % 8) for n in range(1, 1024) if n & 127]
    for i in range(0, len(pairs), 64):
        assert r.assign(*[(n, num[k]) for n, k in pairs[i:i + 64]]) == 0
        for k in num:
            assert r.ask(R.OUTLINE, struct.pack('>H', num[k]))[0] == 0
    r.settle()
    for k in num:
        r.ask(R.READ, struct.pack('>HIH', num[k], 0, 384))
    r.assign((5, num[2]))
    r.settle()
    r.run(40)
    r.assign((6, num[3]))
    r.settle()
    r.run(40)
    want = dict(pairs)
    want[6] = 3
    want[5] = 2
    bad = [n for n, k in want.items() if not r.holds(n, S[k])]
    check('every entry of the directory', not bad and r.dir_ok(), dict(wrong=len(bad), which=bad[:12]))


def savekit():
    """SAVE KIT, SAVE PATTERN ... TO PROJ: the OS writes one part of the project's file (0x4012ee4c)"""
    r = fresh()
    p = Proj(r)
    S = {k: R.pattern(2000 + 700 * k, k) for k in range(1, 8)}
    num = {k: r.put(f, 'S%d' % k) for k, f in S.items()}
    H9 = R.n_of('H', 9)
    BUF, base = 0x46f80000, 0x58000 + 0x8000 * 4
    want = lambda **k: {int(n[1:]): (3, R.ident(S[v]), len(S[v])) for n, v in k.items()}
    rd = lambda: R.on_card(r.cf.card, base, 0xc4b200 // 512)[:0xc4b004]

    def file(b, slot=4):
        for k in range(len(b) // 512 + 1):
            r.cf.card[0x58000 + 0x8000 * slot + k] = b[512 * k:512 * k + 512].ljust(512, b'\0')

    def kit_of(b, k, samp):
        """kit k as the OS packs it into a buffer of its own: other bytes, no end"""
        x = bytearray(b[KITS + KSZ * k:KITS + KSZ * (k + 1)])
        x[TAIL:] = b'\x55' * 336
        x[0x1000] ^= 0x21
        for t, w in samp.items():
            x[0x3c + 0x167 * t + 0xf4] = 5
            x[0x3c + 0x167 * t + 0x64:0x3c + 0x167 * t + 0x66] = struct.pack('>H', w)
        return bytes(x)

    def save_kit(x, k, slot=4):
        r.uc.mem_write(BUF, x)
        r.fs_log.clear()
        return r.cf.call('smps_kit_to_project', 0x1234, BUF, slot, (KITS + KSZ * k) // 512, KSZ)

    def loaded(b):
        r.cf.call('smps_project_new')
        p.load(b)
        p.unpack()
        r.settle()
        return {n: x[0] for n, x in r.slots().items()}
    base_list = ((1, num[1]), (2, num[2]), (H9, num[3]))
    r.assign(*base_list)
    r.settle()
    raw = bytearray(make_stored({(0, 0): (5, 0x0100), (5, 0): (5, 0x0200)}))
    raw[8:12] = b'FOUR'
    p.load(bytes(raw))
    f = p.save()
    file(f)
    r.project(4, b'FOUR')
    r.settle(first=1100)
    # slot 1 and 2 have others now, 7 and 300 are new, H9 is empty
    r.assign((1, num[4]), (2, num[5]), (7, num[6]), (300, num[7]), (H9, 0))
    r.settle()
    x = kit_of(f, 5, {0: R.word(1), 3: R.word(7)})
    ret = save_kit(x, 5)
    b = rd()
    k5 = b[KITS + KSZ * 5:KITS + KSZ * 6]
    others = [k for k in range(129) if k != 5 and b[KITS + KSZ * k:KITS + KSZ * k + TAIL] != f[KITS + KSZ * k:KITS + KSZ * k + TAIL]]
    fl = file_list(b)
    check('a kit saved: the file has the slots as they are now, and the one only it had', ret == 0 and k5[:TAIL] == x[:TAIL] and not others and b[:KITS] == f[:KITS]
          and fl == (want(n1=4, n2=5, n7=6, n300=7, **{'n%d' % H9: 3}), 0) and len(r.fs_log) == 3, dict(fl=fl, writes=[(a, hex(c), n) for a, c, n in r.fs_log]))
    ld = loaded(b)
    check('and loaded so', ld == {1: num[4], 2: num[5], 7: num[6], 300: num[7], H9: num[3]}, ld)
    # a kit whose own end holds new slots: n 51 to 60 in kit 5's
    r.project(4, b'FOUR')
    r.assign((55, num[1]))
    r.settle()
    ret = save_kit(kit_of(b, 5, {0: R.word(55)}), 5)
    b2 = rd()
    check('a slot in the saved kit\'s own end', ret == 0 and file_list(b2) == ({**fl[0], 55: (3, R.ident(S[1]), len(S[1]))}, 0) and len(r.fs_log) == 1, r.fs_log)
    # a pattern
    r.assign((56, num[2]), (1000, num[2]))
    r.settle()
    r.uc.mem_write(BUF, bytes(range(256)) * 2)
    r.fs_log.clear()
    ret = r.cf.call('smps_pattern_to_project', 0x1234, BUF, 4, 1, 512)
    b3 = rd()
    fl3 = file_list(b3)
    check('a pattern saved', ret == 0 and b3[512:1024] == bytes(range(256)) * 2 and set(fl3[0]) == {1, 2, 7, 55, 56, 300, 1000, H9} and fl3[1] == 0 and len(r.fs_log) == 3, (sorted(fl3[0]), r.fs_log))
    # the temp area; a write-protected project; another project's slot
    c0 = dict(r.cf.card)
    r.assign((60, num[2]))
    r.settle()
    t = save_kit(kit_of(b3, 5, {}), 5, slot=128), list(r.fs_log)
    r.fs_ret = 3
    q = save_kit(kit_of(b3, 5, {}), 5), rd() == b3
    r.fs_ret = 0
    check('the temp area: the kit alone; write-protected: nothing', t == (0, [(128, (KITS + KSZ * 5) // 512, KSZ)]) and q == (3, True), (t, q))
    # a read that fails: an error, and nothing written, not even the kit
    bad = []
    for q in (base, base + (KITS + KSZ * 5) // 512 + 20, base + (KITS + KSZ * 128) // 512 + 20):
        r.read_fail = lambda x, q=q: x == q
        ret = save_kit(kit_of(b3, 5, {}), 5)
        bad.append((ret, len(r.fs_log), rd() == b3, bytes(r.uc.mem_read(BUF + TAIL, 336)) in (bytes(336), b3[KITS + KSZ * 5 + TAIL:KITS + KSZ * 6])))
    r.read_fail = None
    check('a read that fails: Save Error, nothing written', all(x == (2, 0, True, True) for x in bad), bad)
    # a file of 0.6's, without a list: it gets the whole one, or none if the power goes on the way
    raw7 = kit_of(bytes(raw), 7, {2: R.word(2)})
    file(bytes(raw))
    save_kit(raw7, 7)
    n_all, b4 = len(r.fs_log), rd()
    fl4 = file_list(b4)
    check('a file without a list gets the whole one', fl4[1] == 0 and set(fl4[0]) == set(r.slots()) and without_tails(b4)[:KITS + KSZ * 7] == bytes(raw)[:KITS + KSZ * 7] and n_all == 130, (sorted(fl4[0]), fl4[1], n_all))
    all_ = {n: x[0] for n, x in r.slots().items()}

    def cuts(before, k, x, at, ok):
        bad = []
        for c in at:
            r.project(4, b'FOUR')
            r.settle(first=1100)
            r.assign(*[(n, all_.get(n, 0)) for n in {*all_, *r.slots()}])
            r.settle()
            file(before)
            r.fs_cut = c
            save_kit(x, k)
            r.fs_cut = None
            y = loaded(rd())
            if not ok(y) or any(rd()[KITS + KSZ * j:KITS + KSZ * j + TAIL] != before[KITS + KSZ * j:KITS + KSZ * j + TAIL] for j in range(129) if j != k):
                bad.append((c, y))
        return bad
    bad = cuts(bytes(raw), 7, raw7, (0, 1, 3, 60, 115, 116, 117, 120, 129, 130), lambda y: y in ({}, all_))
    check('a cut on the way: none of it or all of it, and no kit harmed', not bad, bad[:2])
    # the file has another project's list, left by 0.6: that one goes, and a cut never leaves a part of the new one
    p.load(b3)
    x = bytearray(b3)
    x[8:12] = b'FIVE'
    x[KITS + 0x500] ^= 1
    left = loaded(bytes(x))
    r.project(4, b'FOUR')
    r.assign(*all_.items())
    r.settle()
    file(bytes(x))
    save_kit(kit_of(bytes(x), 7, {}), 7)
    y = loaded(rd())
    bad = cuts(bytes(x), 7, kit_of(bytes(x), 7, {}), (1, 12, 13, 14, 60, 130, 142, 143), lambda y: y in ({}, all_))
    check('another project\'s list left in the file: replaced whole', left == {} and y == all_ and not bad, dict(left=left, now=sorted(y), bad=bad[:2]))
    # renamed: the kits themselves say that the list is right
    x = bytearray(b3)
    x[8:12] = b'NAME'
    file(bytes(x))
    r.project(4, b'NAME')
    r.settle(first=1100)
    ret = save_kit(kit_of(bytes(x), 5, {}), 5)
    y = file_list(rd())
    check('a renamed project', ret == 0 and y[1] == 0 and set(y[0]) >= set(fl3[0]) and len(r.fs_log) == 129, (y[1], len(r.fs_log)))
    # the store without its library: the kit keeps its ten
    r.dsp = R.FastDsp()
    r.read_fail = lambda q: q == R.FOLD
    file(b3)
    r.boot()
    r.run(50)
    r.project(4, b'FOUR')
    ret = save_kit(kit_of(b3, 5, {}), 5)
    b5 = rd()
    r.uc.mem_write(p.AT, b3)
    r.uc.mem_write(p.AT + KITS + KSZ * 9 + 0x500, b'\x99')
    whole = p.save()
    check('no library: the file\'s list stays', ret == 0 and r.state()['flags'] & 32 and file_list(b5) == fl3 and file_list(whole)[0] == fl3[0], (file_list(b5)[1], len(r.fs_log)))
    r.read_fail = None
    r.run(9000)
    r.up()
    check('and is read a second later', r.state()['flags'] == 0 and r.lib(), r.state())


def entry(num, sector, frames, name, birth=None, ident=True):
    import zlib
    b = struct.pack('>HHIIII', 1, 0, sector, len(frames), R.f32bits(1.0), R.sum16(frames)) + name.encode().ljust(24, b'\0') + struct.pack('>IIHHI', 48000, birth or num, 0, 0, R.ident(frames) if ident else 0)
    return b + struct.pack('>I', zlib.crc32(b))


def made(samples, slots=()):
    """a +Drive with this library, made by the note alone: samples {number: frames}, slots [(n, number)]"""
    card, ix, li, at = {}, bytearray(64 * 16384), bytearray(32 * 1152), R.DATA5
    for k, f in samples.items():
        d = R.pcm(f).ljust(R.ext(len(f)), b'\0')
        for i in range(len(d) // 512):
            card[at + i] = d[512 * i:512 * i + 512]
        ix[64 * k:64 * k + 64] = entry(k, at, f, 'S%d' % k)
        at += (len(d) // 512 + 15) // 16 * 16
    for n, k in slots:
        li[32 * n:32 * n + 32] = struct.pack('>HHIII', k, 3, R.ident(samples[k]), len(samples[k]), 48000) + (b'S%d' % k).ljust(16, b'\0')
    for i in range(2048):
        card[R.INDEX + i] = bytes(ix[512 * i:512 * i + 512])
    for i in range(72):
        card[R.LIST + i] = bytes(li[512 * i:512 * i + 512])
    card[R.SUPER] = card[R.SUPER + 8] = R.seal((b'DWS5' + struct.pack('>III', 5, 0, 0)).ljust(512, b'\0'))
    card[R.ACT] = R.seal((b'DWSA' + struct.pack('>Ii', 1, -1) + b'NEW PROJECT'.ljust(16, b'\0')).ljust(512, b'\0'))
    return card


def many():
    """more different samples in one session than the pool's table holds"""
    u = [n for n in range(1, 1024) if n & 127]
    S = {k: [((i * 7 + k * 31) % 2000) - 1000 for i in range(64)] for k in range(1, 1901)}
    r = fresh(card=made(S, [(u[i], i + 1) for i in range(700)]))
    top, at, have = [r.v('n_blobs')], 701, {u[i]: i + 1 for i in range(700)}
    while at < 1900:
        for i in range(0, 700, 64):
            new = {u[i + j]: at + j for j in range(min(64, 700 - i, 1901 - at))}
            if new:
                r.assign(*new.items())
                have.update(new)
                at += len(new)
            r.settle()
            top.append(r.v('n_blobs'))
    bad = [n for n, k in have.items() if not r.holds(n, S[k])]
    check('1,900 samples, 700 at a time', not bad and max(top) <= (1300 if R.MULTI else 1100) and max(top) > 1000 and all(x[1] == 'loaded' for x in r.slots().values()) and r.state()['flags'] == 0, dict(most=max(top), wrong=bad[:5]))
    lim = [w for w in r.cf.card_writes if (w[0] < R.S5 or w[0] + w[1] // 512 > R.S5 + 0x1000) and not shared(*w)]
    check('nothing written but the tables', not lim, lim[:3])
    # all 1,016 slots with a sample of their own, twice
    for turn in (0, 500):
        pairs = [(n, 1 + (i + turn) % 1900) for i, n in enumerate(u)]
        for i in range(0, len(pairs), 64):
            r.assign(*pairs[i:i + 64])
        r.settle()
        bad = [n for n, k in pairs if not r.holds(n, S[k])]
        check('1,016 different samples', not bad and r.v('n_blobs') <= (1300 if R.MULTI else 1100), dict(blobs=r.v('n_blobs'), wrong=bad[:5]))


def sounds():
    """what a sample is: a sample and its reverse, a run whose sample goes, a guest whose sample goes"""
    r = fresh()
    A = R.pattern(5000, 1)
    Z = A[::-1]
    a = r.put(A, 'SNARE')
    r.assign((1, a), (2, a))
    r.settle()
    r.state(R.REMOVE, struct.pack('>H', a))
    z = r.put(Z, 'SNARE REVERSED')
    x = r.slots()
    b = r.put(A, 'SNARE AGAIN')
    y = r.slots()
    check('a sample\'s reverse is another one', R.sum16(A) == R.sum16(Z) and x == {1: (0, 'missing'), 2: (0, 'missing')} and y == {1: (b, 'loaded'), 2: (b, 'loaded')} and r.holds(1, A), (x, y))
    w = r.put(A, 'SHUFFLED', id_xor=1)
    check('the words in another order than PUT said: refused', isinstance(w, dict) and w['status'] == 3, w)
    r.state(R.ABORT)
    # the slots after a power-on by which the sample came back under another number
    r.state(R.REMOVE, struct.pack('>H', b))
    r.settle()
    c = r.put(A, 'ONCE MORE')
    ix = R.on_card(r.cf.card, R.INDEX, 2048)
    n = 12000
    ix = ix[:64 * c] + bytes(64) + ix[64 * c + 64:64 * n] + entry(n, r.lib()[c]['sector'], A, 'MOVED') + ix[64 * n + 64:]
    for i in range(2048):
        r.cf.card[R.INDEX + i] = ix[512 * i:512 * i + 512]
    for q in (R.JA, R.JB):
        r.cf.card[q] = bytes(512)
    r.dsp = R.FastDsp()
    r.boot()
    r.up()
    check('found again at power-on', r.slots() == {1: (n, 'loaded'), 2: (n, 'loaded')} and r.holds(2, A), r.slots())
    # removed at every point of its run
    S = {k: R.pattern(60000, k) for k in range(1, 4)}
    E, res = R.ext(60000), {}
    for stop, done, gone in (('loading', 0, 3), ('loading', E, 1), ('loading', 2 * E, 1), ('loading', 1, 1), ('loading', E, 2), ('checking', 0, 2)):
        q = fresh(card=made(S))
        q.slice = 400
        q.assign((1, 1), (2, 2), (3, 3))
        for _ in range(200000):
            q.run()
            s = q.state()
            if s['step'] == stop and s['done'] >= done:
                break
        n0 = len(q.dsp.log)
        q.state(R.REMOVE, struct.pack('>H', gone))
        q.slice = 0
        q.settle()
        sl = q.slots()
        res['%s %d, %d goes' % (stop, done, gone)] = all((sl[k] == (0, 'missing') and q.dir(k)[1] == 0) if k == gone else (sl[k] == (k, 'loaded') and q.holds(k, S[k])) for k in S) and not [x for x in q.dsp.log[n0:] if x[:2] == ('cmd', 1)]
    check('removed while its run loads: the others are themselves, and nothing starts over', all(res.values()), res)
    q.cf.call('sms_hear', 0, 0x0100, R.direct(1))
    q.settle()
    g = [i for i in range(1, 8) if q.dir(128 * i)[1]]
    q.state(R.REMOVE, struct.pack('>H', 1))
    q.settle()
    check('a guest whose sample goes', not g or not [i for i in range(1, 8) if any(q.dir(128 * i)[:2])], g)


def units():
    """a removed sample's place is written over only when the removal is on the +Drive"""
    S = {k: R.pattern(60000, k) for k in range(1, 7)}
    r = R.Rig(card=made(S, [(4, 4)]), dsp=R.FastDsp())
    r.boot()
    while r.state()['flags'] & 32 or r.state()['step'] != 'loading':
        r.run()
    r.wlog, start = [], dict(r.cf.card)
    r.state(R.REMOVE, struct.pack('>H', 1))
    N = R.pattern(14000, 9)
    b = r.put(N, 'NEW', settle=False)
    r.settle()
    log, r.wlog = r.wlog, None
    first = next(i for i, (a, d) in enumerate(log) if a >= R.DATA5)
    bad = []
    for k in range(len(log) + 1):
        card = dict(start)
        for a, d in log[:k]:
            for i in range(len(d) // 512):
                card[a + i] = d[512 * i:512 * i + 512]
        q = R.Rig(card=card, dsp=R.FastDsp())
        q.boot()
        q.up()
        L = q.lib()
        for num, e in L.items():
            f = S.get(num) if num != b else N
            if R.on_card(card, e['sector'], R.ext(e['frames']) // 512)[:2 * e['frames']] != R.pcm(f):
                bad.append((k, num))
    check('a cut at any write: every sample in the library is whole', log[first][0] == R.DATA5 and not bad and r.lib()[b]['sector'] == R.DATA5, dict(writes=len(log), bad=bad[:4]))
    # an entry over two others' places (no store of ours leaves that): the younger one counts
    card = made(S)
    ix = bytearray(R.on_card(card, R.INDEX, 2048))
    ix[64 * 9:64 * 10] = entry(9, R.DATA5 + 16, S[2], 'YOUNG', birth=50)
    for i in range(2048):
        card[R.INDEX + i] = bytes(ix[512 * i:512 * i + 512])
    q = fresh(card=card)
    s, L = q.state(), q.lib()
    q.state(R.REMOVE, struct.pack('>H', 9))
    q.settle()
    s2 = q.state()
    check('two on one place: the younger one counts', set(L) == {3, 4, 5, 6, 9} and s['samples'] == 5 and s['sectors'] - s['free'] == 5 * 240 and s2['free'] == s['free'] + 240, (sorted(L), s['sectors'] - s['free']))
    # a journal that names a sector outside the tables
    card = made(S)
    import zlib
    data = b'\xee' * 1024
    card[R.JA] = R.seal((b'DWSJ' + struct.pack('>IIIII', 9, 2, zlib.crc32(data), R.DATA5, R.S4)).ljust(512, b'\0'))
    card[R.JA + 1] = card[R.JA + 2] = data[:512]
    c0 = {a: card.get(a) for a in (R.DATA5, R.S4)}
    q = fresh(card=card)
    check('a journal that names other sectors: not followed', all(q.cf.card.get(a) == b_ for a, b_ in c0.items()) and len(q.lib()) == 6)


def reads():
    """reads of the +Drive that fail at power-on"""
    r = fresh()
    p = Proj(r)
    A = R.pattern(9000, 1)
    a = r.put(A, 'A')
    r.assign((1, a), (900, a))
    r.settle()
    p.load(make_stored({(0, 0): (5, 0x0100)}))
    f = p.save()
    v = view(r)
    res = {}
    for name, sec in (('journal', R.JA), ('superblock', R.SUPER), ('folders', R.FOLD), ('list', R.LIST), ('index', R.INDEX), ('active', R.ACT), ('mark', R.MARK)):
        left = [2]

        def fail(q, sec=sec, left=left):
            if q == sec and left[0]:
                left[0] -= 1
                return True
            return False
        r.dsp, r.read_fail = R.FastDsp(), fail
        r.boot()
        r.run(300)
        off = r.state()['flags'] & 32
        r.read_fail = fail
        for _ in range(8000):
            r.run()
            if not r.state()['flags'] & 32:
                break
        r.up()
        res[name] = bool(off) and view(r) == v and r.state()['flags'] == 0 and r.holds(900, A)
    r.read_fail = None
    check('each part refused twice: the store comes up all the same', all(res.values()), res)
    # the file of the project the OS has cannot be read: the list, the only copy there is, stays
    for k in range(len(f) // 512 + 1):
        r.cf.card[0x58000 + 0x8000 * 6 + k] = f[512 * k:512 * k + 512].ljust(512, b'\0')
    r.dsp = R.FastDsp()
    r.project(6, b'SIX')
    base, n = 0x58000 + 0x8000 * 6, [0]

    def fail(q):
        n[0] += base <= q < base + 0x8000
        return base <= q < base + 0x8000 and n[0] < 4
    r.read_fail = fail
    r.boot()
    r.run(1500)
    mid = r.slots()
    r.up()
    r.settle()
    check('a project\'s file refused at first', set(mid) == {1, 900} and r.slots() == v['slots'] and n[0] > 3, (mid, n))
    r.read_fail = lambda q: base <= q < base + 0x8000
    r.dsp = R.FastDsp()
    r.project(6, b'SEVEN')
    act = r.cf.card[R.ACT]
    r.boot()
    r.run(9000)
    p.load(f)
    g = p.save()
    a = r.v('id_seen'), r.cf.card[R.ACT] == act, g == f, r.state()['flags'] & 16, r.assign((3, 1)), r.cf.call('sms_put_slot', 3, 1) and 0
    r.read_fail = None
    p.load(make_stored({(0, 0): (1, 0x0100)}))
    p.unpack()
    r.up()
    r.settle()
    check('and always: nothing is decided, nothing saved over, until another project is loaded', a[:5] == (0, True, True, 16, 5) and r.slots() == {} and r.v('id_seen') == 1 and r.state()['flags'] == 0, (a, r.slots()))


def dsp():
    S = {k: R.pattern(2000 + 700 * k, k) for k in range(1, 5)}
    r = fresh(link=True)
    num = {k: r.put(f, 'S%d' % k) for k, f in S.items()}
    r.assign(*[(k, num[k]) for k in S])
    r.settle()
    good = r.slots()
    # the DSP loses frames now and then
    class Lossy(R.FastDsp):
        k = 0

        def block(self, t):
            self.k += 1
            self.lose = self.k % 3 == 0
            return super().block(t)
    r.dsp = Lossy()
    r.boot()
    r.up()
    check('every third frame lost', r.slots() == good and all(r.holds(k, S[k]) for k in S) and r.state()['flags'] == 0)
    # it does not answer: the library works, nothing loads; then it does
    r.dsp = R.FastDsp()
    r.dsp.mute = True
    r.boot()
    r.uc.mem_write(r.cf.mp['frame_count'], struct.pack('>I', 600))
    for _ in range(300):
        r.run()
    n = r.put(R.pattern(3333, 9), 'X', settle=False)
    s = r.state()
    sl = r.slots()
    r.dsp.mute = False
    r.settle()
    check('no answer from the DSP, then one', n in names(r) and s['step'] == 'waiting' and {x[1] for x in sl.values()} == {'waiting'} and r.slots() == good, (s['step'], sl))
    # the link's ready line sticks: given up after three tries, LOAD starts again
    r.dsp = R.FastDsp()
    r.boot()
    r.ready = False
    r.up()
    s, sl = r.state(), r.slots()
    r.ready = True
    r.state(R.LOAD, b'\1')
    r.settle()
    check('the link stuck, then LOAD', s['flags'] & 4 == 0 and {x[1] for x in sl.values()} == {'waiting'} and r.slots() == good and all(r.holds(k, S[k]) for k in S), sl)
    # one sample damaged on the +Drive
    L = r.lib()
    sec = L[num[2]]['sector']
    keep = r.cf.card[sec]
    r.cf.card[sec] = bytes([keep[0] ^ 1]) + keep[1:]
    r.dsp = R.FastDsp()
    r.boot()
    r.up()
    sl = r.slots()
    ok = {k: x[1] for k, x in sl.items()} == {1: 'loaded', 2: 'bad', 3: 'loaded', 4: 'loaded'} and r.dir(2)[1] == 0 and all(r.holds(k, S[k]) for k in (1, 3, 4))
    r.cf.card[sec] = keep
    r.state(R.LOAD, b'\1')
    r.settle()
    check('one damaged on the +Drive: only that one is missing', ok and r.slots() == good, sl)
    # a verify the DSP never answers, a wrong count in its answer
    class Deaf(R.FastDsp):
        def block(self, t):
            v = self.verify
            a = super().block(t)
            if v and not self.verify and self.n > 0:
                self.n -= 1
                self.sum ^= 0x100
                a[2] = self.sum
            return a
    r.dsp = Deaf()
    r.dsp.n = 1
    r.boot()
    r.up()
    check('a wrong answer to a check', r.slots() == good and all(r.holds(k, S[k]) for k in S), r.slots())


def guard():
    r = fresh()
    S = {k: R.pattern(60000 + 700 * k, k) for k in range(1, 4)}
    num = {k: r.put(f, 'S%d' % k) for k, f in S.items()}
    r.assign(*[(k, num[k]) for k in S])
    r.settle()
    mark = lambda: struct.unpack('>I', r.cf.card.get(R.MARK, bytes(512))[4:8])[0]
    marks = [mark()]

    def off_in_load():
        r.dsp = R.FastDsp()
        r.boot()
        while r.state()['step'] != 'loading':
            r.run()
        marks.append(mark())
    off_in_load()
    off_in_load()
    r.dsp = R.FastDsp()
    r.boot()
    r.up()
    r.run(50)
    s, sl = r.state(), r.slots()
    n = r.put(R.pattern(3000, 9), 'WHILE HELD')
    held = r.state()['flags'] & 8
    r.state(R.LOAD, b'\1')
    r.settle()
    check('held after two broken loads, LOAD goes on', marks == [0, 1, 2] and s['flags'] == 8 and {x[1] for x in sl.values()} == {'waiting'} and held and n in names(r)
          and all(r.holds(k, S[k]) for k in S) and mark() == 0, dict(marks=marks, flags=s['flags'], after=mark()))
    off_in_load()
    r.dsp = R.FastDsp()
    r.boot()
    r.up()
    check('one broken load does not hold', r.state()['flags'] == 0 and all(r.holds(k, S[k]) for k in S) and mark() == 0)
    off_in_load()
    off_in_load()
    r.dsp = R.FastDsp()
    r.boot()
    r.up()
    r.cf.call('smps_project_new')
    r.settle()
    check('another project ends the hold', r.state()['flags'] == 0 and mark() == 0)


FR, RAW, SMO, MOD = 0x80005e60, 0x80003b12, 0x8000de60, 0x800068e4


def knobs():
    r = fresh()
    S = {k: R.pattern(3000 + 700 * k, k) for k in range(1, 4)}
    long_ = R.pattern(500000, 5)
    num = {k: r.put(f, 'S%d' % k) for k, f in S.items()}
    L = r.put(long_, 'LONG')
    r.assign((1, num[1]))
    r.settle()

    def voice(v, samp, mod=0, typ=5, track=0, others=0x1234):
        i = 42 + 101 * v
        for k in range(8):
            raw = samp if k == 3 else others + k
            r.uc.mem_write(RAW + 0xca * v + 2 * (25 + k), struct.pack('>H', raw))
            r.uc.mem_write(SMO + 4 * (i + k), struct.pack('>I', raw << 16))
            r.uc.mem_write(MOD + 2 * (i + k), struct.pack('>H', max(0, min(0x7fff, raw + mod))))
        r.uc.mem_write(FR + 0x94 + 2 * v, struct.pack('>H', typ))
        r.uc.mem_write(0x40288305 + 0x14 * v, struct.pack('b', track))

    def sent(v):
        return struct.unpack('>8H', bytes(r.uc.mem_read(FR + 0xda + 0x92 * v, 16)))

    def words(*a, **k):
        voice(2, *a, **k)
        r.frame()
        return sent(2)
    a = [words(R.word(n))[3] for n in (0, 1, 127, R.n_of('C', 5), R.n_of('H', 127))]
    check('slots', a == [0, 0x0100, 0x7f00, 0x0502, 0x7f07], [hex(x) for x in a])
    m = [words(0x0502, mod=d)[3] for d in (0x100, -0x100, 0x7f, 0x80, -0x90, 0x7000, -0x700)]
    check('modulated inside the bank', m == [0x0602, 0x0402, 0x0502, 0x0602, 0x0402, 0x7502, 0x0002], [hex(x) for x in m])
    o = words(0x0502, mod=0x40)
    check('the other knobs as in 0.6', o[:3] == (0x1234 + 0x40, 0x1235 + 0x40, 0x1236 + 0x40) and o[7] == 0x1234 + 7 + 0x40, [hex(x) for x in o])
    r.uc.mem_write(FR + 0xda + 0x92 * 2, bytes(16))
    check('another machine\'s voice is left alone', words(0x0502, typ=1) == (0,) * 8)
    g0 = words(R.direct(num[2]))[3]
    r.settle()
    g1 = words(R.direct(num[2]))[3]
    check('a library value: silent, then its guest', g0 == 0 and 1 <= g1 <= 7 and r.holds(128 * g1, S[2]), (hex(g0), hex(g1), r.dir(128 * g1)))
    check('one that is not there', words(0x0080)[3] == 0 and words(R.direct(9999))[3] == 0)
    r.settle()
    # listening: only this track, only its own sample
    r.cf.call('sms_hear', 3, 0x0100, R.direct(L))
    r.settle()
    h = [words(0x0100, track=3)[3], words(0x0100, track=4)[3], words(0x0200, track=3)[3]]
    off, fr, _ = r.dir(128 * h[0])
    check('listening', 1 <= h[0] <= 7 and h[1:] == [0x0100, 0x0200] and fr == 480000 and r.dsp.read(off, 4000) == R.pcm(long_[:2000]), ([hex(x) for x in h], fr))
    r.cf.call('sms_hear', 3, 0x0100, 0x0300)
    h2 = words(0x0100, track=3)[3]
    r.cf.call('sms_hear', -1, 0, 0)
    h3 = words(0x0100, track=3)[3]
    check('to a slot, and off', (h2, h3) == (0x0300, 0x0100))
    # the long one into a slot: all of it, the guest's first seconds gone
    r.cf.call('sms_put_slot', 5, L)
    r.settle()
    check('then chosen: whole', r.holds(5, long_) and r.slots()[5] == (L, 'loaded'))
    # eight samples through seven guests
    more = [r.put(R.pattern(2000 + 10 * k, k), 'G%d' % k) for k in range(8)]
    seen = []
    for q in more:
        words(R.direct(q))
        r.settle()
        w = words(R.direct(q))[3]
        seen.append(w)
        assert 1 <= w <= 7 and r.dir(128 * w)[1] == 2000 + 10 * more.index(q)
        r.uc.mem_write(r.cf.mp['frame_count'], struct.pack('>I', r.v('frame_count') + 1000))         # the oldest was played more than two seconds ago then
    check('guests take turns', len(set(seen)) == 7, seen)
    # no note while another project's list waits for the DSP
    r.cf.call('smps_project_new')
    q = words(0x0100)[3]
    r.settle()
    check('no note from the old directory', q == 0 and words(0x0100)[3] == 0x0100, hex(q))


def errors():
    r = fresh()
    A, B = R.pattern(9000, 1), R.pattern(5000, 2)
    a = r.put(A, 'A')
    h = struct.pack('>HHIIII', 1, 0, 5000, R.f32bits(1.0), R.sum16(B), 48000) + b'B'.ljust(24, b'\0') + bytes(2) + R.outline_of(B) + struct.pack('>I', R.ident(B))
    piece = struct.pack('>I', 0) + struct.pack('>5000H', *[x & 0xffff for x in B])
    r.state(R.PUT, h)
    r.cf.card_fail = True
    r.state(R.WRITE, piece)
    r.settle()
    s1 = r.state()
    r.cf.card_fail = False
    r.state(R.WRITE, piece)
    r.settle()
    s2 = r.state()
    r.cf.card_fail = True
    r.state(R.END)
    r.settle()
    s3 = r.state()
    r.cf.card_fail = False
    e = r.state(R.END)
    r.settle()
    s4 = r.state()
    check('a piece, an outline refused, then taken', s1['have'] == 0 and s1['card'] == -1 and s1['flags'] == 0x11 and s2['have'] == 10000 and s2['flags'] == 1 and s3['flags'] & 0x11 == 0x11
          and e['status'] == 0 and s4['flags'] == 0 and names(r) == {a: 'A', e['num']: 'B'}, (s1, s3))
    r.cf.card_fail = True
    st = r.assign((1, a), (2, e['num']))
    n = r.writes
    r.settle()
    s = r.state()
    tried = r.writes - n
    r.cf.card_fail = False
    r.state(R.RENAME, struct.pack('>H', a) + b'A2'.ljust(24, b'\0'))
    r.settle()
    v = view(r)
    r.dsp = R.FastDsp()
    r.boot()
    r.up()
    check('a transaction refused: kept, saved with the next', st == 0 and s['flags'] & 16 and tried < 20 and view(r) == v and v['slots'][2][1] == 'loaded' and v['lib'][a]['name'] == 'A2', dict(tried=tried, v=v['slots']))
    # the places refused after the journal took it
    r.writes, r.cut_at = 0, 2
    r.assign((3, a))
    r.settle()
    r.cut_at, r.cf.card_fail = None, False
    before = r.slots()
    r.state(R.RENAME, struct.pack('>H', a) + b'A3'.ljust(24, b'\0'))
    r.settle()
    r.dsp = R.FastDsp()
    r.boot()
    r.up()
    check('refused after the journal: written the next time', 3 in before and r.slots() == before and names(r)[a] == 'A3', r.slots())
    for status, fail in ((9, False), (0, True)):
        r.cf.card_fail = fail
        r.dsp = R.FastDsp()
        r.boot(status)
        r.run(8000 if fail else 600)
        x = [r.ask(R.HELLO), r.ask(R.LIB, struct.pack('>HB', 1, 1)), r.ask(R.ASSIGN, struct.pack('>HH', 1, 1))]
        r.cf.call('smps_project_new')
        check('no +Drive (%s)' % ('it answers no read' if fail else 'status 9'), x[0][0] == 0 and x[0][1][1] & 32 and x[1][0] == x[2][0] == 4, [q[0] for q in x])
    r.cf.card_fail = False


def play():
    d = R.RealDsp()
    r = R.Rig(dsp=d, link=True)
    r.boot()
    r.up()
    S = {1: (R.pattern(4000, 1), 1.0), R.n_of('C', 5): (R.pattern(3001, 2), 0.5), R.n_of('H', 127): (R.pattern(5000, 3), 1.0)}
    G = R.pattern(2500, 4)
    num = {n: r.put(f, 'N%d' % n, rate=q) for n, (f, q) in S.items()}
    g = r.put(G, 'GUEST')
    r.assign(*num.items())
    r.settle()
    ref, _ = R.S.make(R.S2.REF)
    V4 = R.V4
    out = {}

    class M1(V4.Model):                     # the model plays its one sample whatever the word says
        def start(self, k):
            return super().start({**k, 3: 1 << 8})
    old, V4.Model = V4.Model, M1

    def heard(w, f, q, **k):
        p = V4.play(d.d, ref, d.sym, V4.pool_bytes([(f, q, 'X')]), {13: (60 << 8, {**V4.K(**k), 3: w})}, 30)
        return p['mismatches'] == 0 and p['peak'] > 0.05
    for n, (f, q) in S.items():
        out[n] = heard(R.word(n), f, q)
    r.cf.call('sms_hear', 0, 0x0100, R.direct(g))
    r.settle()
    gi = next(q for q in range(1, 8) if r.dir(128 * q)[1])
    out['guest'] = heard(gi, G, 1.0, play=1, loop=10.0)
    check('slots of three banks and a guest', all(out.values()), out)
    V4.set_voice(d.d.frame, 13, 60 << 8, {**V4.K(play=2), 3: 0x0100}, True)
    r.run(1)
    V4.set_voice(d.d.frame, 13, 60 << 8, {**V4.K(play=2), 3: 0x0100}, False)
    on = lambda: d.d.vm.rd32(V4.ENG_AT + V4.EV0 + V4.EV * 13)
    r.run(3)
    a = on()
    r.assign((1, 0))
    r.settle(first=60)
    check('its slot emptied: the voice ends', a == 1 and on() == 0 and r.dir(1)[1] == 0, (a, on()))
    # 100 slots at once while a voice plays: it goes on bit for bit
    H = R.n_of('H', 127)
    m = V4.Model(V4.pool_bytes([(S[H][0], 1.0, 'X')]))
    kn, bad, blocks = V4.K(play=2, loop=10.0), 0, 0
    many = [r.put(R.pattern(600 + 2 * q, q), 'M%d' % q) for q in range(8)]
    left = {}
    run = d.block

    def block(t):
        nonlocal bad, blocks
        V4.set_voice(d.d.frame, 13, 60 << 8, {**kn, 3: R.word(H)}, blocks == 0)
        a = run(t)
        want = m.block(60 << 8, {**kn, 3: 1 << 8}, blocks == 0)
        bad += not (d.d.vm.rd32(V4.ENG_AT + V4.EV0 + V4.EV * 13) and d.d.vm.rd32(V4.ENG_AT + V4.EV0 + V4.EV * 13 + 8) == m.pos)
        blocks += 1
        return a
    d.block = block
    r.run(5)
    n0 = len(r.slots())
    for i in (0, 1):
        r.assign(*[(R.n_of('E', 1 + 64 * i + q), many[q % 8]) for q in range(50)])
    r.settle(first=30)
    check('100 slots at once while a voice plays: it goes on', bad == 0 and blocks > 60 and len(r.slots()) == n0 + 100, dict(blocks=blocks, off_the_model=bad))
    d.block = run
    V4.Model = old


def preempt():
    import random
    rnd = random.Random(int(os.environ.get('SEED', '5')))
    r = R.Rig(dsp=R.FastDsp())
    r.boot()
    r.up()
    S = {k: R.pattern(3000 + 100 * k, k) for k in range(1, 7)}
    num = {k: r.put(f, 'S%d' % k) for k, f in S.items()}
    p = Proj(r)
    want = {}
    r.assign(*[(k, num[k]) for k in S])
    r.settle()
    p.load(make_stored({(0, 0): (5, 0x0100)}))
    f1, v1 = p.save(), r.slots()
    some = [1, 2, 3, 4, 5, 6, 127, R.n_of('B', 1), R.n_of('C', 9), R.n_of('E', 64), R.n_of('H', 127)]
    r.slice = 1
    t0, n = time.time(), 0
    while time.time() - t0 < 35:
        r.slice = rnd.choice((150, 700, 3000, 9000, 40000))
        r.run(rnd.randrange(1, 4))
        k, c = rnd.randrange(1, 7), rnd.random()
        if c < 0.4:
            r.assign((rnd.choice(some), num[k] if rnd.random() < 0.8 else 0))
        elif c < 0.5:
            r.state(R.SWAP, struct.pack('>HH', *rnd.sample(some, 2)))
        elif c < 0.53:                          # out of the library and in again, under another number
            r.state(R.REMOVE, struct.pack('>H', num[k]))
            r.run(rnd.randrange(3))
            r.slice = 40000
            x = r.put(S[k], 'AGAIN %d' % n, settle=False)
            while isinstance(x, dict):
                r.state(R.ABORT)
                r.run(20)
                x = r.put(S[k], 'AGAIN %d' % n, settle=False)
            while r.state()['flags'] & 3:
                r.run(1)
            num[k] = x
        elif c < 0.7:                           # the +Drive's browser: listened to, on or off
            r.cf.call('sms_hear', rnd.choice((0, 0, -1)), 0x0100, R.direct(num[k]))
        elif c < 0.85:
            r.state(R.RENAME, struct.pack('>H', num[k]) + ('R%d' % n).encode().ljust(24, b'\0'))
        elif c < 0.95:
            p.unpack()
        else:
            r.cf.call('smps_project_new')
        n += 1
    r.slice = 0
    r.cf.call('sms_hear', -1, 0, 0)
    r.settle()
    r.named()
    v = view(r)
    ok = all(st == 'loaded' and r.holds(q, S[next(k for k in S if num[k] == m)]) for q, (m, st) in v['slots'].items()) and all(r.dir(q)[1] == 0 for q in range(1, 1024) if q & 127 and q not in v['slots'])
    r.dsp = R.FastDsp()
    r.boot()
    r.up()
    check('%d changes, the loader stopped anywhere' % n, ok and view(r) == v and r.state()['flags'] == 0, v['slots'])


def main():
    if len(sys.argv) > 1 and sys.argv[1] in CASES:
        global R
        import sme_rig
        R = sme_rig
        for c in sys.argv[1:]:
            f = globals().get(c) or (lambda n=int(c[3:]): cut(n))
            f()
        print('PASS' if not fails else 'FAIL: ' + ', '.join(fails))
        return 1 if fails else 0
    from concurrent.futures import ThreadPoolExecutor
    out = os.path.join(ROOT, 'out', BUILD, 'unit')
    os.makedirs(out, exist_ok=True)
    dk = os.path.join(ROOT, 'vendor/digikit')

    def one(c):
        t = time.time()
        with open(os.path.join(out, c + '.log'), 'w') as f:
            try:
                rc = subprocess.run(['uv', 'run', 'python', os.path.abspath(__file__), c], cwd=dk, stdout=f, stderr=subprocess.STDOUT, timeout=400).returncode
            except subprocess.TimeoutExpired:
                rc = 'timeout'
        return c, rc, time.time() - t
    ok = True
    order = sorted(CASES, key=lambda c: c not in ('repair', 'cut1', 'cut2', 'cut3', 'takeover', 'project'))
    want = [c for c in order if c in sys.argv[2:]] or order if len(sys.argv) > 2 and sys.argv[1] == '-p' else order
    with ThreadPoolExecutor(int(os.environ.get("JOBS", "4"))) as ex:
        for c, rc, t in ex.map(one, want):
            ok = ok and rc == 0
            print('%-9s %s %5.1f s' % (c, 'PASS' if rc == 0 else 'FAIL (out/%s/unit/%s.log)' % (BUILD, c), t), flush=True)
    print('PASS' if ok else 'FAIL')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
