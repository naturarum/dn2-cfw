#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""wide-types' real code (vendor/elekloader/examples/wide-types-dn2; scripts/wt_build.py) on scripts/sme_rig.py's machine. The OS's own code loads and
saves; what is compared is every byte of the stored form and every live sound.

    scripts/wide_unit.py            every case, one after another (SM_UNIT_BUILD=FB1T: 0.7.2 without the mod, where the new numbers must fail. That
                                    build comes from scripts/fb_build.py FB1T)
    scripts/wide_unit.py CASE ...   these

  links      the two links the mod knows, worked out here from the format alone (Multitone's spec/envelope.md 2, 3 and 3.1)
  old        a project with 5 and 6 opened and saved. Its sha256 is printed, to compare builds; one without SAMPLER and MULTI: not one byte changes
  types      the 256 values of the stored machine without a link: the ones 0.7.2 plays, and FM TONE
  project    the new numbers in kits and in the pool: the live sounds are, byte for byte, those of the same project with 5 and 6
  parts      SAVE KIT ... TO PROJ, and a working project of which the OS stores only a part: what is not stored again stays as it was, and loads
  power      the working project over a power-on
  record     a link to a record that has another firmware's fields too: found on the +Drive, also past other cells; other owners and
             machines, a lost record, a damaged link, a refusing +Drive: FM TONE, nothing else changed; a record that comes later is found then
  list       a renamed project with new numbers keeps its list of samples (the ends of its kits still fit)
  preset     sample-store's marks: a preset with a new number, and one with 5
  stores     the OS's own "save preset" (0x401300bc) and "save kit" (0x40131604) up to the +Drive, and the preset's entry in the browser's list
  sysex      a preset record as the OS sends it (0x400dda5a); one that comes in, put on the +Drive (0x4012ef0c) and loaded (0x400dd730)
  legacy     0.6's list of samples goes to a project with the new numbers as to one with the old
  cells      (wide-types 0.2) the two records on the +Drive: written once, where another firmware looks for them, not before a sound was saved
             with one of our machines or loaded with its new number
  older      (wide-types 0.2) a project of this build opened and saved by 0.7.2 (FB1T) and by wide-types 0.1 (WT1T), whose builds have to be in out/
"""
import hashlib
import json
import os
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
os.environ.setdefault('SM_UNIT_BUILD', 'WT2T')
os.environ.setdefault('SM_UNIT_DSP', 'MS5A')
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import sme_rig as R  # noqa: E402
import sme_unit as S  # noqa: E402

S.R = R
check, fails = S.check, S.fails
LIVE, IMG, OUT, PROG, SND_L, SND_S = 0x41219970, 0x50000000, 0x51000000, 0x50F00000, 0x50F10000, 0x50F20001
SIZE = 0xc4b004
FS, REC, KIT, KIT_L = 0x50E00000, 0x50F30000, 0x46f80000, 15677212
KITS, KSZ, TAIL, POOL, SND, TYPE = S.KITS, S.KSZ, S.TAIL, 0xc32c04, 0x167, 0xf4
LSND, LTYPE = 0x48b, 0xde
WORDS = (0x24, 0x2c, 0x34, 0x3c, 0x44, 0x4c, 0x54)
CELL0, CELLS = 0x5d8000, 92160
WRITES = True                                                   # wide-types 0.2: the OS's saver stores the new numbers. 0.1: 5 and 6
MASK = 0xffffffff


# ---------------------------------------------------------------- the format, from its description

def xxh32(b, seed):
    p1, p2, p3, p4, p5 = 2654435761, 2246822519, 3266489917, 668265263, 374761393
    rot = lambda x, r: (x << r | x >> 32 - r) & MASK
    i = 0
    if len(b) >= 16:
        v = [seed + p1 + p2 & MASK, seed + p2 & MASK, seed, seed - p1 & MASK]
        while i + 16 <= len(b):
            v = [rot(x + w * p2 & MASK, 13) * p1 & MASK for x, w in zip(v, struct.unpack('<4I', b[i:i + 16]))]
            i += 16
        h = sum(rot(x, r) for x, r in zip(v, (1, 7, 12, 18))) & MASK
    else:
        h = seed + p5 & MASK
    h = h + len(b) & MASK
    while i + 4 <= len(b):
        h = rot(h + struct.unpack('<I', b[i:i + 4])[0] * p3 & MASK, 17) * p4 & MASK
        i += 4
    for x in b[i:]:
        h = rot(h + x * p5 & MASK, 11) * p1 & MASK
    h = (h ^ h >> 15) * p2 & MASK
    h = (h ^ h >> 13) * p3 & MASK
    return h ^ h >> 16


def names_of(rec):
    return xxh32(rec, 0x57495348), xxh32(rec, 0x4e324d58)           # 'WISH', 'N2MX'


def link(rec, version=2):
    h0, h1 = names_of(rec)
    head = 0x5700 | version
    x = xxh32(b'', head ^ h0 ^ (h1 << 7 | h1 >> 25) & MASK ^ len(rec) << 16)
    return struct.pack('>HIIHH', head, h0, h1, len(rec), (x ^ x >> 16) & 0xffff)


def field(tag, v):
    return struct.pack('>HH', tag, len(v)) + v


def record(owner, machine, other=b''):
    """the kernel's section with the type, and other sections behind it -> the stored byte, the record"""
    return 0x80 | owner >> 7, field(1, field(0x4006, struct.pack('>H', (owner & 0x7f) << 9 | machine))) + other


def cell(rec, version=2):
    h0, h1 = names_of(rec)
    p = struct.pack('>IBBHII3xB', 0x444e3257, 1, 1, len(rec), h0, h1, 2 if version == 2 else 0) + rec
    p = p.ljust(508, b'\0')
    a, b = 1, 0
    for x in p:
        a = a + x & MASK
        b = b + a & MASK
    return p + struct.pack('>I', (b << 16 & MASK ^ a) ^ 0x57495348)


def home(rec, i=0):
    return CELL0 + (names_of(rec)[0] % CELLS + i) % CELLS


SAMPLER, MULTI = record(7, 0), record(7, 1)


# ---------------------------------------------------------------- the machine

def rig(card=None):
    r = S.fresh(card=card)
    r.uc.mem_map(IMG, 0x2000000)
    r.uc.mem_write(0x4461c68c, struct.pack('>I', 1))                # the +Drive is up
    r.cf.mp.update(os_sound_load=0x400dd34e, os_sound_save=0x400dd80a)
    return r


def call(r, name, *a):
    return R.U.CF.call(r.cf, name, *a, count=4_000_000_000) & 0xff


def pack(r, at=OUT):
    assert call(r, 'smps_h_pack', at, LIVE, 0, MASK, PROG)
    return bytes(r.uc.mem_read(at, SIZE))


def unpack(r, b):
    r.uc.mem_write(IMG, bytes(b))
    assert call(r, 'smps_h_unpack', LIVE, IMG, PROG)
    r.settle()
    return bytes(r.uc.mem_read(IMG, SIZE))


def live(r):
    """the project in memory"""
    return bytes(r.uc.mem_read(LIVE, 0x1200000))


def places():
    """every stored sound of a project: 129 kits of 16, the pool's 128"""
    return [KITS + KSZ * k + 0x3c + SND * i for k in range(129) for i in range(16)] + [POOL + SND * i for i in range(128)]


def put(b, at, typ, lk=bytes(14)):
    b[at + TYPE] = typ
    for i, w in enumerate(WORDS):
        b[at + w:at + w + 2] = lk[2 * i:2 * i + 2]


def base(r):
    """the project the rig's boot built, each sound with a name and values of its own, SAMPLER and MULTI on some; as the OS itself saves it"""
    b = bytearray(pack(r))
    for n, at in enumerate(places()):
        b[at + 12:at + 20] = b'SND%05d' % n
        b[at + 0x64:at + 0x66] = struct.pack('>H', 0x0100 + (n % 100 << 8))
        put(b, at, (5, 6, 1, 0, 3)[n % 5])
    unpack(r, b)
    return narrow(pack(r))


def summed(b):
    """the sums that the ends of the kits have of them, made again"""
    b = bytearray(b)
    for k in range(129):
        at = KITS + KSZ * k
        if b[at + TAIL + 320:at + TAIL + 324] == b'DWSL':
            b[at + TAIL + 328:at + TAIL + 332] = struct.pack('>I', kit_hash(b[at:at + 0x28ac]))
    return bytes(b)


def narrow(b):
    """the new numbers become 5 and 6"""
    b = bytearray(b)
    for at in places():
        lk = b''.join(bytes(b[at + w:at + w + 2]) for w in WORDS)
        for t, (byte, rec) in ((5, SAMPLER), (6, MULTI)):
            if b[at + TYPE] == byte and lk == link(rec):
                put(b, at, t)
    return summed(b)


def wide(b):
    """5 and 6 become the new numbers"""
    b = bytearray(b)
    for at in places():
        if b[at + TYPE] in (5, 6):
            t, rec = (SAMPLER, MULTI)[b[at + TYPE] - 5]
            put(b, at, t, link(rec))
    return summed(b)


def saved(b):
    """what this build stores for the project b, which has 5 and 6"""
    return wide(b) if WRITES else bytes(b)


def types_of(b):
    return [b[at + TYPE] for at in places()]


def differ(a, b):
    return [hex(i) for i in range(min(len(a), len(b))) if a[i] != b[i]][:8] if a != b else []


# ---------------------------------------------------------------- cases

def links():
    src = open(os.path.join(os.path.dirname(HERE), 'vendor/elekloader/examples/wide-types-dn2/types.c'), encoding='utf-8').read()
    want = ['0x%08X' % x for t in (SAMPLER, MULTI) for x in names_of(t[1])]
    check('the links in the source are those of the two records', all(w + 'u' in src for w in want), want)
    check('the records', [(t, x.hex()) for t, x in (SAMPLER, MULTI)] == [(0x80, '00010006400600020e00'), (0x80, '00010006400600020e01')])


def old():
    r = rig()
    a = base(r)
    n = types_of(a)
    kept = unpack(r, a)
    b = pack(r)
    check('a project with the old numbers, opened and saved: ' + ('the new numbers, and nothing else' if WRITES else 'not one byte changes'), b == saved(a) and kept == a and n.count(5) > 400 and n.count(6) > 400, dict(
        differ=differ(saved(a), b), sha256=hashlib.sha256(b).hexdigest(), sampler=n.count(5), multi=n.count(6)))
    c = bytearray(a)
    for at in places():
        if c[at + TYPE] in (5, 6):
            put(c, at, 2)
    c = summed(c)
    unpack(r, c)
    d = pack(r)
    check('one without SAMPLER and MULTI: not one byte changes', d == c, differ(c, d))


def types():
    r = rig()
    a = base(r)
    b = bytearray(a)
    for n, at in enumerate(places()):
        put(b, at, n & 0xff)
    unpack(r, b)
    got = types_of(narrow(pack(r)))
    want = [t if t <= 6 or t == 255 else 0 for t in (n & 0xff for n in range(len(got)))]
    check('the 256 values without a link: 0 to 6 and 255 stay, the rest is FM TONE', got == want, [(n & 0xff, g) for n, (g, w) in enumerate(zip(got, want)) if g != w][:8])


def project():
    r = rig()
    a = base(r)
    unpack(r, a)
    la = live(r)
    w = wide(a)
    check('the new numbers are in it', types_of(w).count(0x80) == types_of(a).count(5) + types_of(a).count(6) and 5 not in types_of(w) and 6 not in types_of(w))
    kept = unpack(r, w)
    lb = live(r)
    b = pack(r)
    check('opened: the project in memory is that of the old numbers, byte for byte', la == lb, differ(la, lb))
    check('its stored form is not touched', kept == w, differ(kept, w))
    check('saved: ' + ('the same bytes again' if WRITES else 'the old project, byte for byte'), b == saved(a), dict(differ=differ(saved(a), b), lost=sum(x != y for x, y in zip(types_of(a), types_of(narrow(b))))))
    unpack(r, b)
    check('opened again: the same', live(r) == la)


def one(r, a, typ, lk):
    """a sound of that number and link in a project -> the type it is saved with, and whether nothing else changed"""
    at = places()[3]
    b = bytearray(a)
    put(b, at, typ, lk)
    unpack(r, b)
    c = pack(r)
    whole = summed(c) == c                                      # the ends of the kits fit what the OS stored
    c = narrow(c)
    want = bytearray(a)
    want[at + TYPE] = c[at + TYPE]
    return c[at + TYPE], whole and c == summed(want)


def record_():
    r = rig()
    a = base(r)
    other = field(3, field(0x0001, b'theirs'))
    put_ = lambda rec, i=0, v=2: r.cf.card.__setitem__(home(rec, i), cell(rec, v))
    s, m = record(7, 0, other)[1], record(7, 1, other)[1]
    put_(s)
    r.cf.card[home(m)] = cell(record(7, 0, field(4, b'\0\1\0\0'))[1])       # another record in its place, then a damaged one
    r.cf.card[home(m, 1)] = b'DN2W' + bytes(508)
    put_(m, 2)
    got = [one(r, a, 0x80, link(x)) for x in (s, m)]
    check('beside another firmware\'s fields: found', got == [(5, True), (6, True)], got)
    bad = {}
    for what, own, mach, t in (('machine 2', 7, 2, None), ('machine 511', 7, 511, None), ('owner 3', 3, 0, None), ('owner 0', 0, 0, None), ('owner 135', 135, 0, None), ('a lamp', 0x2007, 0, None)):
        t, rec = record(own, mach)
        put_(rec)
        bad[what] = one(r, a, t, link(rec))
    lost = record(7, 0, field(9, field(1, b'gone')))[1]
    bad['no such record'] = one(r, a, 0x80, link(lost))
    k = bytearray(link(SAMPLER[1]))
    k[9] ^= 1
    bad['a damaged link'] = one(r, a, 0x80, bytes(k))
    bad['a link with its version 1'] = one(r, a, 0x80, link(SAMPLER[1], 1))
    v1 = field(1, b'xx')
    put_(v1, 0, 1)
    bad['a record of version 1'] = one(r, a, 0x80, link(v1, 1))
    bad['our link, another byte'] = one(r, a, 0x81, link(SAMPLER[1]))
    check('not ours, not there, not whole: FM TONE, the rest of the project as it was', all(x == (0, True) for x in bad.values()), bad)
    n5 = one(r, a, 5, link(MULTI[1]))
    check('an old number counts, whatever lies in the link\'s place', n5 == (5, True), n5)
    # the +Drive refuses: twice, always; then it answers again
    x = record(7, 1, field(5, field(1, b'zz')))[1]
    put_(x)
    left = [2]

    def refuse(sector):
        if sector == home(x) and left[0]:
            left[0] -= 1
            return True
        return False
    r.read_fail = refuse
    twice = one(r, a, 0x80, link(x))
    y = record(7, 0, field(5, field(1, b'yy')))[1]
    put_(y)
    r.read_fail = lambda s: s == home(y)
    never = one(r, a, 0x80, link(y))
    fixed = one(r, a, 0x80, link(SAMPLER[1]))
    r.read_fail = None
    again = one(r, a, 0x80, link(y))
    check('a read refused twice: found; always: FM TONE, and found once it answers; ours need no +Drive', (twice, never, fixed, again) == ((6, True), (0, True), (5, True), (5, True)),
          (twice, never, fixed, again))
    z = record(7, 1, field(5, field(1, b'late')))[1]
    late = [one(r, a, 0x80, link(z))]
    put_(z)
    late.append(one(r, a, 0x80, link(z)))
    check('a record that comes later is found then', late == [(0, True), (6, True)], late)
    r.uc.mem_write(0x4461c68c, bytes(4))
    off = one(r, a, 0x80, link(m)), one(r, a, 0x80, link(MULTI[1]))
    check('no +Drive', off == ((0, True), (6, True)), off)


def list_():
    r = rig()
    num = {k: r.put(R.pattern(2000 + 700 * k, k), 'S%d' % k) for k in (1, 2, 3)}
    r.assign((1, num[1]), (2, num[2]))
    r.settle()
    mine = r.slots()
    b = bytearray(wide(base(r)))
    out = {}
    for what, x in (('as it is', b), ('renamed', bytearray(b))):
        if what == 'renamed':
            x[8:16] = b'RENAMED\0'
        call(r, 'smps_project_new')
        r.settle()
        assert not r.slots()
        unpack(r, x)
        out[what] = r.slots()
    check('its samples stay in their slots, renamed too', all(v == mine for v in out.values()) and mine, out)


def kit_hash(b):
    """sample-store's sum of a stored kit"""
    h = 0x44575331
    for w in struct.unpack('>%dI' % (len(b) // 4), bytes(b)):
        h = (h << 5 | h >> 27) + w & MASK
    return h


def sound(r, b):
    """the OS's loader and saver on one stored sound -> live, stored again"""
    r.uc.mem_write(SND_S, bytes(b))
    r.uc.mem_write(SND_L, bytes(LSND))
    assert call(r, 'os_sound_load', SND_L, SND_S)
    v = bytes(r.uc.mem_read(SND_L, LSND))
    r.uc.mem_write(SND_S, bytes(SND))
    assert call(r, 'os_sound_save', SND_S, SND_L, 0)
    return v, bytes(r.uc.mem_read(SND_S, SND))


def preset_():
    r = rig()
    num = r.put(R.pattern(3000, 1), 'ONE')
    r.assign((9, num))
    r.settle()
    a = base(r)
    s = bytearray(a[places()[0]:places()[0] + SND])
    put(s, 0, 5)
    s[0x64:0x66] = struct.pack('>H', R.word(9))
    head = struct.pack('>IB', 3, 0)

    def do(fn, b):
        r.uc.mem_write(OUT, head + bytes(b))
        r.cf.call(fn, OUT)
        return bytes(r.uc.mem_read(OUT + 5, SND))
    disk = do('smps_preset_write', s)
    back = do('smps_preset_read', disk)
    old_live, new = sound(r, back)
    w = bytearray(s)
    if WRITES:
        put(w, 0, *(SAMPLER[0], link(SAMPLER[1])))
    check('a preset of 0.7.2: its stamp, its sample, its machine as before', disk[0x24:0x26] in (b'DW', b'DX') and back == bytes(s) and new == bytes(w) and old_live[LTYPE] == 5,
          dict(stamp=disk[0x24:0x26].hex(), read=differ(back, bytes(s)), saved=differ(new, bytes(w)), live=old_live[LTYPE]))
    for t, (byte, rec) in ((5, SAMPLER), (6, MULTI)):
        w, n = bytearray(s), bytearray(s)
        put(w, 0, byte, link(rec))
        put(n, 0, t)
        v, saved = sound(r, do('smps_preset_read', w))
        vn, sn = sound(r, n)
        check('a preset with the new number of %d: the sound of the old one, and its SAMP word' % t, v == vn and saved == sn == bytes(w if WRITES else n) and v[LTYPE] == t, dict(live=v[LTYPE], differ=differ(v, vn)))
        again, was = do('smps_preset_write', saved), do('smps_preset_write', n)
        check('saved as a preset: as 0.7.2 saves it', again[TYPE] == t and again == was and again[0x24] == 0x44, again[TYPE])
        check('and read again: its machine and its sample', do('smps_preset_read', again) == bytes(n))
    if not WRITES:
        return                                                  # the OS hands sample-store 5 and 6 only
    kit_n, kit_w = (x[KITS:KITS + TAIL] for x in (a, wide(a)))

    def kit(b):
        r.uc.mem_write(OUT, bytes(b))
        r.cf.call('smps_kit_write', OUT)
        return bytes(r.uc.mem_read(OUT, TAIL))
    ty = [kit(kit_w)[0x3c + SND * i + TYPE] for i in range(16)]
    check('a kit saved on its own: as 0.7.2 saves it', kit(kit_w) == kit(kit_n) and 0x80 not in ty and 5 in ty and 6 in ty, ty)
    foreign = bytearray(s)
    t, rec = record(3, 0)
    put(foreign, 0, t, link(rec))
    check('another firmware\'s number is not touched', do('smps_preset_write', foreign) == bytes(foreign))
    r.dsp = R.FastDsp()
    r.boot()                                                    # the library is not read yet
    early = [do('smps_preset_write', x) for x in (w, n)]
    check('before the library is read: 5 and 6, no link', early[0] == early[1] == bytes(n), early[0][TYPE])


def os_(r):
    """the OS's object for presets and kits, as far as its saves need it, and its heap"""
    uc, heap = r.uc, [0x51D00000]

    def malloc(uc, addr, size, data):
        n, = r.cf._args(1)
        uc.reg_write(R.K.UC_M68K_REG_D0, heap[0])
        heap[0] += n + 31 & ~15

    def stub(at, code):
        uc.mem_write(at, bytes.fromhex(code))
        uc.ctl_remove_cache(at, at + 8)
    stub(0x40120544, '4e714e75')                                # malloc, free
    uc.hook_add(R.UC_HOOK_CODE, malloc, begin=0x40120544, end=0x40120544)
    stub(0x40120550, '4e75')
    for at, code in ((0x400f7304, '70014e75'), (0x400f7d9e, '70014e75'), (0x4012d484, '70024e75')):     # the place exists, twice; the +Drive is up
        stub(at, code)
    tab = FS + 0x30000
    uc.mem_write(tab, bytes(uc.mem_read(0x40208ea4, 0xc0)))
    stub(tab + 0x400, '70004e75')
    for at in (8, 128, 132, 140):                               # write-protected: no; the two that tell the screens
        uc.mem_write(tab + at, struct.pack('>I', tab + 0x400))
    uc.mem_write(FS, struct.pack('>I', tab))
    r.cf.mp.update(preset_save=0x401300bc, preset_put=0x4012ef0c, preset_load=0x400dd730, preset_dump=0x400dda5a, kit_save=0x40131604, kit_pack=0x400ddfa8)


def preset_on(r, n):
    """preset n's sound on the +Drive, and its machine in the browser's list"""
    return r.cf.card[2 * (2048 + n)][5:5 + SND], struct.unpack('>i', r.uc.mem_read(FS + 36 * n + 0xe4c, 4))[0]


def stores():
    r = rig()
    num = r.put(R.pattern(3000, 1), 'ONE')
    r.assign((9, num))
    r.settle()
    a = base(r)
    unpack(r, a)
    os_(r)
    for t in (5, 6):
        s = bytearray(a[places()[0]:places()[0] + SND])
        put(s, 0, t)
        s[0x64:0x66] = struct.pack('>H', R.word(9))
        v = sound(r, s)[0]
        r.uc.mem_write(SND_L, v)
        assert call(r, 'preset_save', FS, SND_L, 7) == 0
        got, shown = preset_on(r, 7)
        rest = bytearray(got)
        put(rest, 0, t)
        check('the OS saves a preset of %d: that number, the sample\'s marks, nothing else' % t, got[TYPE] == t and got[0x24] == 0x44 and rest == s, dict(type=got[TYPE], differ=differ(rest, bytes(s))))
        check('and lists it so', shown == t, shown)
        r.uc.mem_write(SND_L, bytes(LSND))
        r.uc.mem_write(REC, struct.pack('>IB', 3, 0) + got)
        r.cf.call('smps_preset_read', REC)
        assert call(r, 'preset_load', SND_L, REC)
        check('loaded: the same sound', bytes(r.uc.mem_read(SND_L, LSND)) == v)
    r.cf.card_writes.clear()
    assert call(r, 'kit_save', FS, LIVE + KIT_L, 3) == 0
    at = r.cf.card_writes[0][0]
    k = b''.join(r.cf.card[at + i] for i in range(21))
    got = [k[0x3c + SND * i + TYPE] for i in range(16)]
    check('the OS saves a kit on its own: 5 and 6', got == types_of(a)[:16], got)


def sysex():
    r = rig()
    a = base(r)
    os_(r)
    for t, (byte, rec) in ((5, SAMPLER), (6, MULTI)):
        s = bytearray(a[places()[0]:places()[0] + SND])
        put(s, 0, t)
        n, w = bytes(s), bytearray(s)
        put(w, 0, byte, link(rec))
        v = sound(r, n)[0]
        r.uc.mem_write(SND_L, v)
        assert call(r, 'preset_dump', REC, SND_L, 1)
        out = bytes(r.uc.mem_read(REC + 5, SND))
        check('%d sent: with ' % t + ('the new number' if WRITES else 'the old number'), out == (bytes(w) if WRITES else n), out[TYPE])
        for what, x in (('the old', n), ('the new', bytes(w))):
            r.uc.mem_write(REC, struct.pack('>IB', 3, 0) + x)
            r.uc.mem_write(SND_L, bytes(LSND))
            assert call(r, 'preset_load', SND_L, REC)
            check('%d comes in with %s number: that sound' % (t, what), bytes(r.uc.mem_read(SND_L, LSND)) == v, r.uc.mem_read(SND_L + LTYPE, 1)[0])
            assert call(r, 'preset_put', FS, REC, 7) == 0
            got, shown = preset_on(r, 7)
            check('put on the +Drive: with %d, and listed so' % t, got == n and shown == t, dict(type=got[TYPE], listed=shown))
    t, rec = record(3, 0)
    put(w, 0, t, link(rec))
    r.uc.mem_write(REC, struct.pack('>IB', 3, 0) + bytes(w))
    assert call(r, 'preset_put', FS, REC, 7) == 0
    check('another firmware\'s: as it came', preset_on(r, 7)[0] == bytes(w))
    r.uc.mem_write(REC, struct.pack('>IB', 3, 1) + bytes(w))
    r.uc.mem_write(REC + 5 + TYPE, b'\x80')
    x = bytes(r.uc.mem_read(REC, 364))
    assert call(r, 'preset_put', FS, REC, 7) == 0
    check('a MIDI preset: as it came', r.cf.card[2 * (2048 + 7)][:364] == x)


def parts():
    r = rig()
    a = base(r)
    f = bytearray(a)
    f[8:24] = b'FOUR'.ljust(16, b'\0')
    unpack(r, f)
    f = narrow(pack(r))
    kits = slice(0, 129 * 16)
    pool = slice(129 * 16, None)
    base_ = 0x58000 + 0x8000 * 4
    r.cf.mp.update(kit_pack=0x400ddfa8)
    for what, x, new in (('the new', wide(f), 1), ('the old', f, 0)):
        for k in range(len(x) // 512 + 1):
            r.cf.card[base_ + k] = x[512 * k:512 * k + 512].ljust(512, b'\0')
        unpack(r, x)
        la = live(r)
        r.project(4, b'FOUR')
        r.settle(first=1100)
        assert call(r, 'kit_pack', KIT, LIVE + KIT_L, 0)
        assert r.cf.call('smps_kit_to_project', 0x1234, KIT, 4, KITS // 512, KSZ) == 0
        b = b''.join(r.cf.card[base_ + k] for k in range(SIZE // 512 + 1))[:SIZE]
        tb, tx = types_of(b), types_of(x)
        check('%s numbers, one kit saved to its project: that kit as this build stores, the others and the pool as they were' % what,
              tb[:16] == types_of(saved(f))[:16] and tb[16:] == tx[16:] and narrow(b) == f and summed(b) == b, dict(kit=tb[:6], left_new=tb[16:].count(0x80)))
        unpack(r, b)
        check('and loaded: the same project', live(r) == la and types_of(narrow(pack(r))) == types_of(f))
        for mask, name, mine, rest in ((0x10, 'the pool', pool, kits), (2, 'the kits', kits, pool)):
            r.uc.mem_write(IMG, x)
            assert call(r, 'smps_h_pack', IMG, LIVE, 0, mask, PROG)
            b = bytes(r.uc.mem_read(IMG, SIZE))
            tb = types_of(b)
            ok = tb[mine] == types_of(saved(f))[mine] and tb[rest] == tx[rest]
            unpack(r, b)
            check('of the working project only %s stored: the rest as it was, and it loads' % name, ok and live(r) == la, tb[rest].count(0x80))
        check('all of it saved: %s' % ('the new numbers' if WRITES else 'the old project'), pack(r) == saved(f))


def power():
    r = rig()
    num = r.put(R.pattern(3000, 1), 'ONE')
    r.assign((9, num))
    r.settle()
    a = base(r)
    unpack(r, a)
    la, b = live(r), pack(r)
    r.dsp = R.FastDsp()
    r.boot()
    r.uc.mem_write(LIVE, bytes(0x1200000))
    unpack(r, b)                                                # the OS does this before anything else plays; the library is not read yet
    check('the working project after a power-on: the same', live(r) == la and types_of(b) == types_of(saved(a)))
    r.up()
    check('and saved: the same', pack(r) == b)


def older():
    """in a process of its own for each build: digikit's machine is made for one"""
    with tempfile.TemporaryDirectory() as d:
        r = rig()
        f = base(r)
        unpack(r, f)
        for name, b in (('old', f), ('new', pack(r))):
            open(os.path.join(d, name), 'wb').write(b)
        for build, fm in (('FB1T', True), ('WT1T', False)):
            p = subprocess.run([sys.executable, os.path.abspath(__file__), '--open', d], env=dict(os.environ, SM_UNIT_BUILD=build), capture_output=True, text=True)
            got = json.loads(p.stdout.splitlines()[-1]) if not p.returncode else p.stderr[-300:]
            want = dict(memory=[[5, 0], [6, 0]] if fm else [], stored=['0xf4'] if fm else [], types=[0, 1, 3] if fm else [0, 1, 3, 5, 6])
            check('a project of this build in %s' % ('0.7.2: FM TONE, every other value as it was; saved there: FM TONE for good' if fm else
                                                     'wide-types 0.1: as before; saved there: the old project'), got == want, got)


def open_(d):
    """older(), in the older build: what differs in memory, in a stored sound after a save, and the machines it has then"""
    r = rig()
    f, n = (open(os.path.join(d, x), 'rb').read() for x in ('old', 'new'))
    unpack(r, f)
    la = live(r)
    unpack(r, n)
    lb, s = live(r), pack(r)
    at = {p + i: i for p in places() for i in range(SND)}
    ends = {KITS + KSZ * k + TAIL + 328 + i for k in range(129) for i in range(4)}      # the kits' sums
    print(json.dumps(dict(memory=sorted({(x, y) for x, y in zip(la, lb) if x != y}), stored=sorted({hex(at.get(i, -1)) for i in range(SIZE) if f[i] != s[i] and i not in ends}),
                          types=sorted(set(types_of(s))))))


def cells():
    at = {home(t[1]): cell(t[1]) for t in (SAMPLER, MULTI)}
    region = lambda r: {s: b for s, b in r.cf.card.items() if CELL0 <= s < CELL0 + CELLS}

    def ticks(r, n=20):
        r.cf.card_writes.clear()
        for _ in range(n):
            r.cf.call('os_tick')
        return [s for s, _ in r.cf.card_writes if CELL0 <= s < CELL0 + CELLS]
    r = rig()
    jsr, to = struct.unpack('>HI', r.uc.mem_read(0x4002e464, 6))       # the screen's loop, where core calls every mod's ev_tick
    assert jsr == 0x4eb9
    r.cf.mp['os_tick'] = to
    r.uc.mem_write(0x4011d5d4, b'\x4e\x75')                        # what the OS called there
    none = ticks(r), region(r)
    a = base(r)
    s = bytearray(a[places()[2]:places()[2] + SND])             # type 1
    r.dsp = R.FastDsp()
    r.boot()
    r.up()
    sound(r, s)
    check('no machine of ours: nothing is written', none == ([], {}) and s[TYPE] == 1 and ticks(r) == [])
    put(s, 0, 5)
    r.uc.mem_write(SND_S, bytes(s))
    assert call(r, 'os_sound_load', SND_L, SND_S)
    check('one with an old number only loaded: nothing is written', ticks(r) == [])
    sound(r, s)
    w = ticks(r)
    check('the two records, where another firmware looks for them', region(r) == at and sorted(w) == sorted(at), [hex(x) for x in w])
    sound(r, s)
    check('once', ticks(r, 300) == [])

    def again(card, **k):
        r.cf.card = dict(card)
        r.dsp = R.FastDsp()
        r.boot()
        r.up()
        for q, v in k.items():
            setattr(r, q, v)
        sound(r, s)
        return ticks(r, 1000)
    check('at the next power-on they are there', again(at) == [] and region(r) == at)
    h = home(SAMPLER[1])
    other = cell(record(3, 1)[1])
    check('their place is taken: the next one', len(again({h: other, h + 1: b'DN2W' + bytes(508)})) == 2 and region(r) == {
        h: other, h + 1: b'DN2W' + bytes(508), h + 2: at[h], home(MULTI[1]): at[home(MULTI[1])]}, [hex(x) for x in region(r)])
    full = {h + i: other for i in range(64)}
    check('no place in 64: left out, nothing written over', len(again(full)) == 1 and all(region(r)[x] == b for x, b in full.items()))
    n = [0]

    def refuse(x):
        n[0] += x == h
        return x == h
    w = again({}, read_fail=refuse)
    r.read_fail = None
    check('the +Drive refuses: five tries, then not before the next power-on', w == [] and n[0] == 5 and region(r) == {} and ticks(r, 1000) == [], n[0])


def legacy():
    r = rig(card=R.cat06({5: (R.pattern(9000, 1), 0x10000, 1.0, 'OLD5'), 6: (R.pattern(6000, 8), 0x20000, 1.0, 'OLD6')}))
    a = bytearray(base(r))
    for k in range(129):
        a[KITS + KSZ * k + TAIL:KITS + KSZ * (k + 1)] = bytes(KSZ - TAIL)       # no list in it
    out = []
    for b in (a, wide(a)):
        r.cf.call('smps_project_new')
        r.settle()
        unpack(r, b)
        out.append(r.slots())
    check('0.6\'s list, for the old numbers and the new', out[0] == out[1] and set(out[0]) == {5, 6}, out)


CASES = dict(links=links, old=old, types=types, project=project, record=record_, list=list_, preset=preset_, stores=stores, sysex=sysex, parts=parts, power=power, legacy=legacy)
if WRITES:
    CASES.update(cells=cells, older=older)


def main():
    if sys.argv[1:2] == ['--open']:
        return open_(sys.argv[2])
    for c in sys.argv[1:] or CASES:
        print('--- ' + c, flush=True)
        CASES[c]()
    print('PASS' if not fails else 'FAIL: ' + ', '.join(fails))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
