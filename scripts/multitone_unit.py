#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""multitone-dn2: the receiver's answers, what each command writes, and a RESTART that waits for guest-ok's report. The linked code of
out/MT1T in the rig of sme_rig.py, the +Drive a dict of sectors, Multitone's kernel two words in memory. The records are written and read
here, not by the code under test. Messages go in at the OS's SysEx router (0x4012194e), which the mod hooks; LOCK runs the OS's own setter.

    SM_UNIT_BUILD=MT1T venv/bin/python scripts/multitone_unit.py
"""
import os
import struct
import sys
import zlib

os.environ.setdefault('SM_UNIT_BUILD', 'MT1T')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'vendor/elekloader/examples/multitone-dn2/multitone/conformance'))
sys.dont_write_bytecode = True
import shared_unit as SU  # noqa: E402
import sme_rig as R  # noqa: E402
from mtkit import remote as RC  # noqa: E402
from permit import Permit  # noqa: E402
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE  # noqa: E402

SU.R = R
READY, SECTORS, NEXT_BANK, HEART, TIMER = 0x4461c68c, 0x4461c6b0, 0x40296048, 0x80001a2c, 0xfc07000c
KERNEL, STATE = 0x47f00000, 0x47f00100
IMAGE, IMAGE_N, BANKS = 0x405ce85c, 12890388, (0x40000, 0x48000)
ROOT, SLOT1, MSG = 0x4d8000, 0x4dc000, 0x47ec0000
HEADER_LOG, ERASE_ASKED, PART = 0x4d80e0, 0x4d80f0, 0x4000     # a slot's part of the +Drive: 8 MiB, its header in the first sector
FS, PROTECTED = 0x47ed0000, 0x800                               # the OS's file system object (zeros here), its protection bitmaps
IMG = 0x100000                                                  # the smallest OS image a slot takes
HEAD = bytes.fromhex('f000203c7d03')
USB_CMD, USB_PRIME, USB_EP1 = 0xfc0b0140, 0xfc0b01b0, 0xfc0b01c4      # on the bus: bit 0; what is ready to be sent; endpoint 1's switches
JOBS, QUEUE = 0x44648930, 0x47ed8000                           # the OS's queue of jobs (its SAVEs): the pointer to it, and one made here
bad = 0


def check(what, ok, more=''):
    global bad
    bad += not ok
    print('%s %s %s' % ('ok  ' if ok else 'FAIL', what, more))


def root(pick=1, pending=1, tries=1):
    b = struct.pack('>7I', 0x4d54524f, 1, pick, pending, tries, 0, 0)
    return (b + struct.pack('>I', zlib.crc32(b))).ljust(512, b'\0')


def bank(mark=0x43):
    """the first sector of a working project the OS takes: 'COKi', the sum over the words from 8, their count"""
    h = bytearray(512)
    h[0:4], h[12:16] = b'COKi', struct.pack('>I', 240)
    n = (240 + 8) >> 2
    h[4:8] = struct.pack('>I', sum(struct.unpack_from('>I', h, 8 + 4 * k)[0] ^ (k + 1) for k in range(n)) & 0xffffffff)
    h[0] = mark
    return bytes(h)


def pack7(b):
    out = bytearray()
    for i in range(0, len(b), 7):
        g = b[i:i + 7]
        out.append(sum((x >> 7) << (6 - k) for k, x in enumerate(g)))
        out += bytes(x & 127 for x in g)
    return bytes(out)


def unpack7(b):
    out = bytearray()
    for i in range(0, len(b), 8):
        out += bytes(x | (b[i] << (k + 1) & 0x80) for k, x in enumerate(b[i + 1:i + 8]))
    return bytes(out)


def begin2(slot=2, img=IMG, ranges=((0, 0x40),), base=0x112, n=None, size=None):
    """BEGIN2's fields: the slot, the payload, the image and the container's ranges (offset, length)"""
    size = (img + 511 & ~511) + sum(b + 3 & ~3 for _, b in ranges) if size is None else size
    b = struct.pack('>4I', slot, size & 0xffffffff, 0, base) + bytes(32) + struct.pack('>3I', img, 0, len(ranges) if n is None else n)
    return b + b''.join(struct.pack('>3I', o, m, 0) for o, m in ranges).ljust(48, b'\0')[:48]


def header(mark=b'SLOT TWO'):
    """a slot's header as BEGIN2 and END leave one (format 2)"""
    b = struct.pack('>6I', 0x4d54534c, 2, 0x112, IMG + 0x40, 0, 0) + mark.ljust(32, b'\0') + struct.pack('>3I', IMG, 0, 1) + struct.pack('>3I', 0, 0x40, 0)
    b = b.ljust(124, b'\0')
    return (b + struct.pack('>I', zlib.crc32(b))).ljust(512, b'\0')


class Unit:
    def __init__(self, slot=True):
        self.r = r = R.Rig(card={ROOT: root(), BANKS[0]: bank()}, dsp=R.FastDsp())
        SU.on(r)                                    # the sample store up first: what it writes is not looked at here
        self.uc, self.cf, self.card, self.reset, self.beat = r.cf.uc, r.cf, r.cf.card, [], 0
        have = [(a, b) for a, b, _ in self.uc.mem_regions()]
        for a in (KERNEL, TIMER & ~0xfff, 0xec090000, 0xfc0b0000, 0x48000000, 0x4ff0f000):
            if not any(x <= a <= y for x, y in have):
                self.uc.mem_map(a, 0x10000 if a == KERNEL else 0x1000)
        self.uc.mem_write(KERNEL, struct.pack('>4I', 0x4d544b54, 1, STATE, 0) if slot else bytes(16))
        self.w(STATE, 1)
        for a, v in ((READY, 1), (SECTORS, 0x3a00000), (NEXT_BANK, 1), (NEXT_BANK + 4, 0), (HEART, 0), (TIMER, 0)):
            self.w(a, v)
        self.uc.mem_write(IMAGE, bank() + bytes(range(1, 252)) * 40)
        self.uc.mem_write(0x400015a0, b'\x4e\x75')  # the OS's lock of the +Drive
        self.cf.mp['_router'] = 0x4012194e
        self.permit = Permit(self.cf)                           # with remote-dn2 in the build too: REMOTE CONTROL is on
        self.uc.hook_add(UC_HOOK_MEM_WRITE, lambda uc, *_: (self.reset.append(1), uc.emu_stop()), begin=0xec090000, end=0xec090000)
        r.wlog = []

    def w(self, a, v):
        self.uc.mem_write(a, struct.pack('>I', v))

    def ask(self, cmd, body=b'', source=2):
        """a message to the receiver -> (its status, its data), or None"""
        m = HEAD + pack7(bytes((0, 1, cmd)) + body) + b'\xf7'
        self.uc.mem_write(MSG, m)
        n = len(self.cf.sent)
        self.cf.call('_router', MSG, len(m), source)
        return self.said(cmd) if len(self.cf.sent) > n else None

    def said(self, cmd):
        a = bytes(self.cf.sent[-1][0])
        x = unpack7(a[6:-1])
        return (x[3], x[4:]) if a[:6] == HEAD and x[:3] == bytes((0, 1, cmd | 0x80)) else a

    def tick(self, n=1, sound=True):
        """N passes of the screen's loop, 1/30 s each, in the order the mods are called; stops at a reset"""
        for _ in range(n):
            self.beat += sound
            self.w(HEART, self.beat)
            self.w(TIMER, struct.unpack('>I', self.uc.mem_read(TIMER, 4))[0] + 4400000 & 0xffffffff)
            try:
                R.U.CF.call(self.cf, 'gok_tick')
                R.U.CF.call(self.cf, 'mt_tick', count=400_000_000)
            except RuntimeError:
                if not self.reset:
                    raise
            if self.reset:
                return

    def does(self, cmd, body=b''):
        """-> (the status, the sectors this one message wrote)"""
        self.r.wlog.clear()
        a = self.ask(cmd, body)
        return a and a[0], self.wrote()

    def info(self):
        s, d = self.ask(1)
        return s, struct.unpack_from('>16I', d)

    def wrote(self):
        return sorted({s for s, _ in self.r.wlog})


def answers():
    u = Unit()
    s, v = u.info()
    check('INFO: started from slot 1, not reported yet, number 7, the device\'s size', s == 0 and (v[4], v[5], v[6], v[7], v[9], v[13], v[14]) == (1, 1, 1, 1, 0, 7, 0x3a00000), v)
    check('INFO writes nothing', not u.r.wlog)
    check('the same from MIDI, not USB: no answer', u.ask(1, source=0) is None)
    s, d = u.ask(7, struct.pack('>I', 1))
    check('SLOT: an empty slot is zeros', s == 0 and not any(d[:128]))
    check('PICK 0, Elektron\'s OS: only the root', u.ask(5, struct.pack('>I', 0))[0] == 0 and u.wrote() == [ROOT] and u.card[ROOT][8:12] == bytes(4))
    check('PICK of an empty slot is refused', u.ask(5, struct.pack('>I', 2))[0] != 0 and u.card[ROOT][8:12] == bytes(4))
    check('an unknown command: said so', u.ask(99)[0] == 2)


def install():
    """BEGIN2, WRITE and END: what is refused, and that every sector lies in the slot asked for"""
    u = Unit()
    u.card[SLOT1 + PART] = header()
    check('BEGIN, the old format: refused, 0 sectors', u.does(2, begin2()) == (1, []))
    for what, b in (('slot 0', begin2(0)), ('slot 63', begin2(63)), ('slot 0xffffffff', begin2(0xffffffff)), ('another OS', begin2(base=0x113)),
                    ('an image too small', begin2(img=IMG - 512)), ('an image over 5 MiB', begin2(img=0x500200)), ('no range', begin2(n=0)),
                    ('5 ranges', begin2(n=5)), ('a first range not at 0', begin2(ranges=((4, 0x40),))), ('an empty range', begin2(ranges=((0, 0x40), (0x40, 0)))),
                    ('ranges that overlap', begin2(ranges=((0, 0x40), (0x20, 0x40)))), ('a range past the container', begin2(ranges=((0, 0x40), (0x37fff0, 0x40)))),
                    ('ranges of 2 MiB', begin2(ranges=((0, 0x200000),))), ('a length that does not fit them', begin2(size=IMG + 0x44)),
                    ('a length of 4 GiB less 1', begin2(size=0xffffffff)), ('one byte missing', begin2()[:-1])):
        got = u.does(8, b), u.does(3, struct.pack('>I', 0) + bytes(512))
        check('BEGIN2, %s: refused, and a WRITE after it, 0 sectors' % what, got == ((1, []), (1, [])), got)
    check('and the slot is as it was', u.card[SLOT1 + PART] == header())
    got = u.does(8, begin2())
    check('BEGIN2: taken; the log, and the slot\'s header is zeroed', got == (0, [HEADER_LOG, SLOT1 + PART]) and u.card[SLOT1 + PART] == bytes(512), got)

    def write(at, n=512, fill=0x5a):
        return u.does(3, struct.pack('>I', at) + bytes([fill]) * n)
    for what, a in (('not the next one', (512,)), ('not on a sector', (1,)), ('too short', (0, 511)), ('empty', (0, 0)), ('past the end', (IMG + 0x200,)), ('at 0xfffffe00', (0xfffffe00,))):
        got = write(*a)
        check('WRITE, %s: refused, 0 sectors' % what, got == (1, []), got)
    got = write(0), write(0, fill=0x5b), write(512), write(0)
    check('WRITE: one sector each, right after the header; the last one again is taken, an older one is not',
          got == ((0, [SLOT1 + PART + 1]), (0, [SLOT1 + PART + 1]), (0, [SLOT1 + PART + 2]), (1, [])), got)
    check('END before the last sector: refused, no header', u.does(4) == (1, []) and u.card[SLOT1 + PART] == bytes(512))
    check('WRITE after END: refused', write(1024) == (1, []))


def forget():
    u = Unit()
    u.card[SLOT1], u.card[SLOT1 + PART] = header(b'SLOT ONE'), header()
    check('FORGET 0 and 63: refused, 0 sectors', (u.does(6, struct.pack('>I', 0)), u.does(6, struct.pack('>I', 63))) == ((1, []), (1, [])))
    got = u.does(6, struct.pack('>I', 2))
    check('FORGET of a slot not picked: the log and its header, the root as it was', got == (0, [HEADER_LOG, SLOT1 + PART]) and u.card[ROOT] == root()
          and u.card[SLOT1 + PART] == bytes(512) and u.card[SLOT1] == header(b'SLOT ONE'), got)
    got = u.does(6, struct.pack('>I', 1))
    check('FORGET of the picked one, which runs: taken, no slot is picked any more', got == (0, [ROOT, HEADER_LOG, SLOT1]) and u.card[ROOT][8:12] == bytes(4), got)
    u.card[SLOT1 + PART] = header()
    note = header()[:192]
    got = u.does(14, struct.pack('>I', 2) + b'LIVE SET')
    check('NOTE: only the slot\'s header sector, and in it only the note', got == (0, [SLOT1 + PART]) and u.card[SLOT1 + PART][:192] == note
          and b'LIVE SET' in u.card[SLOT1 + PART][192:256] and u.card[SLOT1 + PART][256:] == bytes(256), got)


def lock():
    """LOCK: the OS's own setter, its bitmap in one sector"""
    u = Unit()
    if not any(a <= FS <= b for a, b, _ in u.uc.mem_regions()):
        u.uc.mem_map(FS, 0x20000)
    u.uc.mem_write(FS, bytes(0x1f000))
    u.w(0x44648940, FS)
    u.uc.mem_write(FS + 0x1de78, b'\x01')           # the bitmap is read
    for k in (5, 9):
        u.uc.mem_write(FS + 16 + 28 * k, b'\x01')   # those two hold a project: the OS protects no empty slot
    for a, code in ((0x4018e83a, '4e75'), (0x4018d316, '4e75'), (0x4012d484, '70024e75')):      # its lock, and "the card is up"
        u.uc.mem_write(a, bytes.fromhex(code))

    def ask(kind, on, bank, *ids):
        return u.does(11, struct.pack('>4I', kind, on, bank, len(ids)) + b''.join(struct.pack('>I', i) for i in ids))
    for what, a in (('project 128, the temp slot', (2, 1, 0, 128)), ('a kind it has not', (3, 1, 0, 0)), ('a state of 2', (2, 2, 0, 0)), ('a bank of 1', (2, 1, 1, 0)),
                    ('no items', (2, 1, 0)), ('33 items', (2, 1, 0, *range(33)))):
        got = ask(*a)
        check('LOCK, %s: refused, 0 sectors' % what, got == (1, []), got)
    for on in (1, 0):
        got = ask(2, on, 0, 5, 9)
        check('LOCK %d of projects 5 and 9: kept, 0 sectors, no answer yet' % on, got == (None, []), got)
        u.r.wlog.clear()
        u.tick()
        got, bits = u.said(11), bytes(u.uc.mem_read(FS + 0x1de79, 16))
        check('then the OS\'s setter, in the screen\'s loop: its one sector, those two bits', got[0] == 0 and u.wrote() == [PROTECTED]
              and bits == (bytes((0x20, 2)) if on else b'').ljust(16, b'\0'), (got, bits.hex(), [hex(x) for x in u.wrote()]))
    ask(2, 1, 0, 6)
    u.r.wlog.clear()
    u.tick()
    check('LOCK of an empty project: the OS refuses, the answer says so, 0 sectors', u.said(11)[0] == 5 and not u.r.wlog, u.said(11))


def erase():
    """ERASE: the mod only leaves a request; Multitone erases at the next power-on"""
    u = Unit()
    u.card[SLOT1 + PART] = header()
    words = {1: b'SMPL', 2: b'DATA', 3: b'SLOT', 4: b'EVRY', 0: b'STOP'}

    def ask(op, target=0, word=None):
        return u.does(12, struct.pack('>3I', op, target, 77 if op else 0) + (word or words[op]))
    for what, a in (('without its word', (4, 0, b'evry')), ('of a kind it has not', (5, 0, b'EVRY')), ('of a slot with a firmware', (3, 2)), ('of slot 0', (3, 0)),
                    ('of slot 63', (3, 63)), ('of the data of number 1', (2, 1))):
        got = ask(*a)
        check('ERASE %s: refused, 0 sectors' % what, got == (1, []), got)
    before = dict(u.card)
    got = ask(4)
    check('ERASE EVERYTHING: taken, not asked about on the device; one sector, the request', got == (0, [ERASE_ASKED]) and u.card[ERASE_ASKED][:4] == b'MTER'
          and all(u.card[s] == b for s, b in before.items() if s != ERASE_ASKED), got)
    check('a second one: refused while it waits', ask(1) == (1, []))
    got = ask(0)
    check('CANCEL: the request is zeroed', got == (0, [ERASE_ASKED]) and u.card[ERASE_ASKED] == bytes(512), got)


def flashed():
    u = Unit(slot=False)
    u.tick(3)
    check('flashed: INFO says no slot', u.info()[1][7] == 0 and u.info()[1][9] == 1)
    check('flashed: RESTART is taken', u.ask(10)[0] == 0)
    for a, v in ((USB_CMD, 1), (USB_PRIME, 0x000e0006), (USB_EP1, 0x00cc00cc), (USB_EP1 + 4, 0x00880088), (USB_EP1 + 8, 0x00880000)):
        u.w(a, v)                                   # on the bus with three endpoints on and something to send, by a controller that never lets go
    seen = []
    u.uc.hook_add(UC_HOOK_MEM_WRITE, lambda uc, t, a, n, v, d: seen.append((v & 1, struct.unpack('>3I', uc.mem_read(USB_EP1, 12)))), begin=USB_CMD, end=USB_CMD)
    u.tick(20)
    check('flashed: it restarts at once, the root as it was', bool(u.reset) and u.card[ROOT] == root())
    check('and leaves the USB before that, endpoints 1 to 3 off first', seen[:1] == [(0, (0, 0, 0))], seen)


def restart():
    u = Unit()
    u.tick(100)
    check('RESTART three seconds after the start: taken', u.ask(10)[0] == 0)
    u.tick(700)
    check('it waits: no reset, 0 sectors written', not u.reset and not u.r.wlog, [hex(s) for s in u.wrote()[:5]])
    check('INFO is answered meanwhile', u.info()[0] == 0)
    u.tick(200)
    b = u.card[ROOT]
    check('guest-ok has reported: pending and tries 0, slot 1 still picked', struct.unpack_from('>3I', b, 8) == (1, 0, 0) and zlib.crc32(b[:28]) == struct.unpack_from('>I', b, 28)[0])
    whole = b''.join(u.card.get(BANKS[1] + k, bytes(512)) for k in range((IMAGE_N + 511) // 512))[:IMAGE_N]
    check('then the restart: the working project in the next bank, the old one without its mark', bool(u.reset) and whole == bytes(u.uc.mem_read(IMAGE, IMAGE_N)) and u.card[BANKS[0]][0] == 0)
    rest = [s for s in u.wrote() if s != ROOT and not BANKS[0] <= s < BANKS[1] + 0x8000]
    check('and nothing else is written', not rest, [hex(s) for s in rest[:5]])


def stopped():
    """the sound engine stops: no report, so no restart that would hide it"""
    u = Unit()
    u.tick(100)
    u.ask(10)
    u.tick(3000, sound=False)
    check('the sound engine stopped: no restart, the start stays unreported', not u.reset and u.card[ROOT] == root() and not u.r.wlog)


def refused():
    u = Unit(slot=False)
    u.tick(3)
    u.uc.hook_add(UC_HOOK_CODE, lambda uc, *_: setattr(u.cf, 'card_fail', u.cf._args(1)[0] >= BANKS[1] + 0x1000), begin=R.U.CARD_WRITE, end=R.U.CARD_WRITE)
    u.ask(10)
    u.tick(20)
    check('the +Drive refuses the working project: no restart, the old bank is whole', not u.reset and u.card[BANKS[0]] == bank())


def during_a_save():
    """a RESTART while the OS has a job: a SAVE is one, made of many writes. The OS puts a job in at the end of its queue (+60) and takes it from
    the front (+44) once it is done, each with the queue's mutex (+4)"""
    def on():
        u = Unit(slot=False)
        u.tick(3)
        u.held, u.free = 0, True
        u.uc.mem_write(0x4000169e, bytes.fromhex('7000' '1039%08x' '4e75' % (QUEUE + 0x100)))    # the mutex, asked for without a wait: ours, or
                                                                                                # (free = False) another task's
        def take(uc, *_):
            uc.mem_write(QUEUE + 0x100, bytes([u.free]))
            u.held += u.free and u.cf._args(1)[0] == QUEUE + 4
        u.uc.hook_add(UC_HOOK_CODE, take, begin=0x4000169e, end=0x4000169e)
        u.uc.hook_add(UC_HOOK_CODE, lambda uc, *_: setattr(u, 'held', u.held - (u.cf._args(1)[0] == QUEUE + 4)), begin=R.UNLOCK, end=R.UNLOCK)
        u.w(JOBS, QUEUE)
        return u

    def job(u, n):
        u.w(QUEUE + 44, 0x47ed9000)
        u.w(QUEUE + 60, 0x47ed9000 + 16 * n)
    u = on()
    job(u, 1)
    taken = u.ask(10)[0]
    u.tick(60)
    check('RESTART during a SAVE: taken, and it waits: no reset, 0 sectors written, the queue left to the OS', taken == 0 and not u.reset and not u.r.wlog and u.held == 0,
          (taken, u.reset, u.held))
    check('INFO is answered meanwhile', u.info()[0] == 0)
    job(u, 0)
    u.tick(3)
    check('the SAVE is done: the working project written, then the restart, with the queue held so that no SAVE begins', bool(u.reset) and u.card[BANKS[1]][:4] == b'COKi'
          and u.held == 1, (u.reset, u.held))
    u = on()
    job(u, 0)
    u.free = False
    u.ask(10)
    u.tick(30)
    waits = not u.reset and not u.r.wlog
    u.free = True
    u.tick(3)
    check('another task at the queue: it waits too, then restarts', waits and bool(u.reset), (waits, u.reset))
    u = on()
    job(u, 1)
    u.ask(10)
    u.tick(300)
    job(u, 0)
    u.tick(60)
    check('a job that takes longer than 5 seconds: the request is dropped, no restart later', not u.reset and not u.r.wlog and u.held == 0, (u.reset, u.held))
    u.ask(10)
    u.tick(20)
    check('asked again: it restarts', bool(u.reset))


def shared():
    """REMOTE CONTROL is one setting for all firmwares in Multitone's slots: read at power-on, Digiwerk's own counts while it was never set.
    What the row does is in remote_unit.py"""
    if not Unit().permit.there:
        return print('no remote-dn2 in this build')
    broken = RC.make(RC.ON)[:-1] + b'\0'
    for what, slot, sector, own, want in (
            ('no such sector, its own off', True, None, 0, 0), ('no such sector, its own on', True, None, 1, 1), ('never set, its own on', True, RC.make(RC.NEVER), 1, 1),
            ('on, its own off', True, RC.make(RC.ON), 0, 1), ('off, its own on', True, RC.make(RC.OFF), 1, 0), ('broken, its own off', True, broken, 0, 0),
            ('of a later version, its own off', True, RC.make(RC.ON, version=2), 0, 0), ('on, but flashed as the OS, its own off', False, RC.make(RC.ON), 0, 0),
            ('off, but flashed as the OS, its own on', False, RC.make(RC.OFF), 1, 1)):
        u = Unit(slot=slot)
        if sector:
            u.card[RC.SECTOR] = sector
        u.uc.mem_write(0x405ce940, b'DW\1' + bytes([own << 1]))
        u.cf.mp['_remote'] = u.permit.real
        u.r.wlog.clear()
        u.cf.call('mt_h_boot')
        got = u.cf.call('_remote')
        check('the shared setting %s: REMOTE CONTROL is %s, 0 sectors written' % (what, 'on' if want else 'off'), got == want and not u.r.wlog, (got, u.r.wlog))


for f in (shared, answers, install, forget, lock, erase, flashed, restart, stopped, refused, during_a_save):
    print('--', f.__name__)
    f()
print('FAILED %d' % bad if bad else 'all pass')
sys.exit(bad != 0)
