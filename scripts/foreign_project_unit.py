#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""multitone-dn2: another firmware's project is asked about before it opens. The mod's linked code in the rig of sme_rig.py, the +Drive a
dict of sectors, the stamps written and read by Multitone's own Python (conformance/mtkit), not by the code under test. Stand-ins: the
OS's window functions, its LOAD past the entry the mod hooks, and what the OS does around the places the mod hooks. A SAVE goes through
the OS's slot writer (0x40040190) and its write into the project's file; what it packs, its locks and the card are stand-ins. A LOAD and a
NEW that succeeded are the OS's own instructions there (0x40042ed2, 0x40042af0), a message goes in at its SysEx router (0x4012194e).

    SM_UNIT_BUILD=MT1T venv/bin/python scripts/foreign_project_unit.py
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'vendor/elekloader/examples/multitone-dn2/multitone/conformance'))
os.environ.setdefault('SM_UNIT_BUILD', 'MT1T')
sys.dont_write_bytecode = True
import shared_unit as SU  # noqa: E402
import sme_rig as R  # noqa: E402
from permit import Permit  # noqa: E402
from mtkit import identity as I, mtdata as M  # noqa: E402
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE, m68k_const as K  # noqa: E402

SU.R = R
A7, FP, PC, D0 = K.UC_M68K_REG_A7, K.UC_M68K_REG_A6, K.UC_M68K_REG_PC, K.UC_M68K_REG_D0
NEXT_BANK, FLAGS, FRAMES, MAIN_VIEW, READY, SECTORS = 0x40296048, 0x40287a60, 0x4058f8d4, 0x44648980, 0x4461c68c, 0x4461c6b0
MRAM, TICK = 0x405ce858, 0x466768b0
WISHES = I.Identity(3, I.pack_version('2.2.0'), 'w0ts', 'Wishes').pack()
STOCK = I.Identity(0, I.pack_version('1.12'), 'Elektron', 'DN2').pack()
SCREEN, VIEW, NODE, MAIN, CB, HEAP = (0x47ec0000 + x for x in (0, 0x100, 0x200, 0x300, 0x400, 0x1000))     # free here, and RAM to the kit
FS, DATA = 0x47ed0000, 0x47ef8000       # the OS's file system object (all of it zero), and what a SAVE writes
CODE, OBJ = 0x47ec8000, 0x47ec8100       # stand-in code of ours, and an object whose virtual function 10 is an rts
SLOT_WRITE, PACK, PICKED, LOADED, NEW, SWITCHED, ROUTER = 0x40040190, 0x400e15f8, 0x400f68b0, 0x40042ed2, 0x40042af0, 0x4003eb62, 0x4012194e
WINDOW = CODE + 0x200                    # the copy of its caller's functor that the OS's window keeps as long as it is open
SLOT = 5
bad = 0


def check(what, ok, more=''):
    global bad
    bad += not ok
    print('%s %s %s' % ('ok  ' if ok else 'FAIL', what, more))


def bank_head(unsaved=0):
    """the first sector of a working project the OS takes: 'COKi', the sum over the words from 8, their count"""
    h = bytearray(512)
    h[0:4], h[12:16], h[0x3e] = b'COKi', struct.pack('>I', 240), unsaved
    n = (240 + 8) >> 2
    h[4:8] = struct.pack('>I', sum(struct.unpack_from('>I', h, 8 + 4 * k)[0] ^ (k + 1) for k in range(n)) & 0xffffffff)
    return bytes(h)


def drive(who=None, types=(), at='slot'):
    """a slot project (its first sector) and a working project in bank A; WHO has stamped them"""
    head = (struct.pack('>II', 0xBEEFBACE, 5) + b'SONG ONE'.ljust(16, b'\0')).ljust(512, b'\x11')
    c = {M.slot_sector(SLOT): head, 0x40000: bank_head()}
    if who:
        k = M.kernel_section(who, types=types)
        c[M.STAMP_WS + 1 + SLOT] = M.stamp_sector(M.crc32(head), k)
        c[M.STAMP_WS] = M.stamp_sector(0x40000, k)
    return c


class Machine(R.Rig):
    """the author's rig, where the OS's write into a project's file can be the OS's own code again"""
    own_write = False

    def _fs(self, *a):
        if not self.own_write:
            super()._fs(*a)

    def os_write(self):
        name, a, n = os.environ['SM_UNIT_BUILD'], R.FS_WRITE, 0xc0
        with open('%s/out/%s/%s.main.bin' % (R.ROOT, name, name), 'rb') as fh:
            fh.seek(a - 0x40000400)
            self.uc.mem_write(a, fh.read(n))
        for a, code in ((0x4018e83a, '4e75'), (0x4018d316, '4e75'), (0x4012d484, '70024e75')):     # its lock, and "the card is up"
            self.uc.mem_write(a, bytes.fromhex(code))
        self.own_write = True


class Unit:
    def __init__(self, card, active=-1):
        self.r = Machine(card=card, dsp=R.FastDsp())
        SU.on(self.r)                       # the sample store up first: what it writes is not looked at here
        self.r.wlog, self.was = [], dict(card)
        self.uc, self.cf, self.strings, self.loads, self.heap, self.fn = self.r.cf.uc, self.r.cf, [], [], HEAP, None
        w = self.w
        for a, v in ((READY, 1), (NEXT_BANK, 0xffffffff), (FLAGS, 0), (MAIN_VIEW, MAIN), (MAIN + 44, SCREEN), (SCREEN + 28, NODE), (NODE, SCREEN + 20),
                     (NODE + 8, VIEW), (SCREEN + 0x20, 0), (MRAM, 0)):
            w(a, v)
        w(SECTORS, 0x3a00000)
        for a, f in ((0x40120544, self._new), (0x401ceab8, self._str), (0x401cd008, None), (0x40188366, None), (0x40112d0e, self._window),
                     (0x40118492, self._list), (0x4018df60, None), (0x4011cb9e, None), (0x401883ac, None), (0x4011d5de, None)):
            self.uc.mem_write(a, b'\x4e\x75')
            if f:
                self.uc.hook_add(UC_HOOK_CODE, f, begin=a, end=a)
        # the window copies the functor (its last argument) with the functor's own manager, operation 2
        self.uc.mem_write(0x40112d0e, bytes.fromhex('206f0010' '23e80008%08x' '23e8000c%08x' '48780002' '2f08' '4879%08x' '22680008' '4e91' '4fef000c' '4e75'
                                                           % (WINDOW + 8, WINDOW + 12, WINDOW)))
        # and the caller drops its own (operation 3); any other functor is a stand-in here, with nothing to drop
        self.uc.mem_write(0x40188366, bytes.fromhex('206f0004' '20280008' '6718' 'b0b9%08x' '6610' '2240' '48780003' '2f08' '2f08' '4e91' '4fef000c' '4e75' % (WINDOW + 8)))
        self.uc.mem_write(0x4009dd94, b'\x4e\x71' * 3 + b'\x4e\x5e\x4e\x75')         # past the hook: unlk fp, rts
        self.uc.hook_add(UC_HOOK_CODE, self._load, begin=0x4009dd94, end=0x4009dd94)
        self.uc.mem_write(0x4012d890, b'\x70\x00\x4f\xef\x00\x18\x4e\x75')           # the OS's own answer: not protected
        for a, code in ((0x4018f96a, '4e75'), (0x4018eb16, '70014e75'), (PICKED, '70014e75'), (0x400f6b2c, '70014e75'), (SWITCHED, '4e75'),
                        (0x40042eda, '4fef00084e75'), (0x40042afa, '4fef00084e75'), (CODE, '42a7' + '4ef9%08x' % NEW), (CODE + 16, '4e75')):
            self.uc.mem_write(a, bytes.fromhex(code))
        for k in range(16):
            w(OBJ + 16 + 4 * k, CODE + 16)
        w(OBJ, OBJ + 16)
        self.uc.mem_write(PACK, b'\x4e\xf9' + struct.pack('>I', CODE + 32))
        self.cf.mp.update(_load=0x4009dd8c, _wp=0x4012d888, _slot_write=SLOT_WRITE, _loaded=LOADED, _new=CODE, _router=ROUTER)
        self.r.os_write()
        self.uc.mem_write(R.OS_SLOT, struct.pack('b', active))

    def w(self, a, v):
        self.uc.mem_write(a, struct.pack('>I', v))

    def rd(self, a):
        return self.r.cf.rd32(a)

    def v(self, name):
        return self.rd(self.cf.mp[name])

    def _new(self, uc, *_):
        uc.reg_write(D0, self.heap)
        self.heap += 0x200

    def _str(self, uc, *_):
        self.strings.append(bytes(uc.mem_read(self.cf._args(2)[1], 64)).split(b'\0')[0].decode())

    def _window(self, uc, *_):
        self.fn = self.cf._args(4)[3]
        self.fn = self.rd(self.fn + 12)

    _list = _window

    def _load(self, uc, *_):
        self.loads.append(struct.unpack('>4I', bytes(uc.mem_read(uc.reg_read(FP) + 8, 16))))

    def call(self, name, *a):
        return R.U.CF.call(self.cf, name, *a, count=400_000_000)

    def answer(self, x):
        self.w(CB + 64, x)
        self.cf.mp['_answer'] = self.fn
        self.call('_answer', 0, x)
        self.close()

    def close(self):
        """the window goes, and its copy of the functor with it (operation 3)"""
        if self.rd(WINDOW + 8):
            self.cf.mp['_manager'] = self.rd(WINDOW + 8)
            self.call('_manager', WINDOW, WINDOW, 3)
            self.w(WINDOW + 8, 0)

    def tick(self, n=1, frames=400):
        for _ in range(n):
            self.w(TICK, self.rd(TICK) + 32 & 4095)
            self.w(FRAMES, self.rd(FRAMES) + frames)
            self.call('mt_pj_tick', SCREEN)

    def switched(self, new=False):
        """the OS's own end of a LOAD, or of a NEW, that succeeded"""
        self.uc.reg_write(FP, CODE + 0x90)
        self.call('_new' if new else '_loaded')

    def load(self):
        return self.call('_load', SLOT, 0, 0, 1)

    def boot(self):
        self.call('mt_h_boot')
        self.call('mt112_next')

    def protected(self, slot):
        return self.call('_wp', 0, slot)

    def save(self, slot):
        """the OS's SAVE onto a slot, its first 64 KiB -> (the file's answer: 0 written, 3 write-protected; the sectors of the slot written)"""
        n, said = len(self.r.wlog), CODE + 0x60
        self.uc.mem_write(DATA, struct.pack('>II', 0xBEEFBACE, 5) + b'SAVED HERE'.ljust(16, b'\0'))
        self.uc.mem_write(CODE + 32, bytes.fromhex('42a7' '487900008000' '42a7' '2f39%08x' '4879%08x' '4879%08x' '4eb9%08x' '4fef0018' '23c0%08x' '4a80' '57c0' '4e75'
                                                   % (said + 4, DATA, FS, R.FS_WRITE, said)))      # FS_WRITE(FS, DATA, slot, 0, 0x8000, 0); -> written?
        self.uc.mem_write(CODE + 0x80, bytes(16))
        self.w(said, 0xffffffff)
        self.w(said + 4, slot)
        ok = self.call('_slot_write', OBJ, slot, CODE + 0x80) & 255
        x = self.rd(said)
        if bool(ok) != (x == 0):
            raise RuntimeError('the slot writer said %d, the file %d' % (ok, x))
        return x, sum(len(b) // 512 for s, b in self.r.wlog[n:] if M.slot_sector(slot) <= s < M.slot_sector(slot) + 0x8000)

    def off_and_on(self, active):
        """this session's stamp, the OS's power-off write into the next bank, power on with the working project of slot ACTIVE"""
        self.w(NEXT_BANK, 1)
        self.tick(20)
        card = dict(self.r.cf.card)
        card[0x48000], card[0x40000] = bank_head(), bytes(512)
        u = Unit(card, active)
        u.boot()
        return u


def slot_no():
    card = drive(WISHES, (51, 54))
    u = Unit(card)
    was = u.was
    u.load()
    check('a Wishes project: LOAD asks, nothing is loaded', not u.loads and u.v('mt_sc_asks') == 1, u.strings)
    u.answer(0)
    u.tick(20)
    check('NO: never loaded, 0 sectors written', not u.loads and not u.r.wlog and card == was)
    check('NO: the slot is not marked', u.protected(SLOT) == 0)


def slot_yes():
    card = drive(WISHES, (51, 54))
    u = Unit(card)
    was = u.was
    u.load()
    u.answer(1)
    check('YES: not from inside the window', not u.loads)
    u.tick(1, 0)
    check('YES: loaded once, as asked for', u.loads == [(SLOT, u.loads[0][1], 0, 1)] if u.loads else False, u.loads)
    check('YES: the slot is write-protected, its neighbours are not', (u.protected(SLOT), u.protected(SLOT - 1), u.protected(SLOT + 1), u.protected(128)) == (1, 0, 0, 0))
    check('YES: the slot as it was', card[M.slot_sector(SLOT)] == was[M.slot_sector(SLOT)] and not u.r.wlog)
    u.load()
    check('YES: the same slot again asks again', u.v('mt_sc_asks') == 2)


def slot_own():
    for who, name in ((None, 'no stamp (the OS, Digiwerk to 0.7.2)'), (STOCK, 'stamped by the OS'), ('own', 'stamped by this build')):
        card = drive(None if who == 'own' else who)
        u = Unit(card)
        if who == 'own':
            u.save(SLOT)
            st = M.stamp_read(card.get(M.STAMP_WS + 1 + SLOT, bytes(512)), M.crc32(card[M.slot_sector(SLOT)]))
            check('a save stamps the slot, tied to it', st is not None, len(u.r.wlog))
            wish = I.Descriptor(identity=I.Identity(3, I.pack_version('2.2.0'), 'w0ts', 'Wishes'), own_types=None, types_run=frozenset(range(128)),
                                opens=(I.Opens('w0ts', 'Wishes', 0, I.pack_version('2.2.0')), I.Opens('Elektron', 'DN2', 0, I.pack_version('1.12'))), ranges=())
            v, last = M.slot_verdict(wish, card[M.slot_sector(SLOT)], card.get(M.STAMP_WS + 1 + SLOT, bytes(512)))
            check('Wishes asks about it', v == M.NOT_LISTED, M.slot_line(last))
        n = len(u.r.wlog)
        u.load()
        check('%s: loaded without a question, 0 sectors written' % name, len(u.loads) == 1 and u.v('mt_sc_asks') == 0 and len(u.r.wlog) == n)


def slot_types():
    u = Unit(drive(STOCK, (51,)))
    u.load()
    check('a machine this firmware has not: asked', not u.loads and u.v('mt_sc_asks') == 1, u.strings)


def work_held():
    card = drive(WISHES, (51,))
    u = Unit(card)
    was = u.was
    u.boot()
    check('power-on, a Wishes working project: held, the OS starts empty', u.v('mt112_armed') == 1 and u.rd(FLAGS) & 1)
    check('held: no bank for the power-off write', u.rd(NEXT_BANK) == 0xffffffff)
    u.tick(40)
    check('held: asked', u.v('mt112_asked') == 1, u.strings)
    u.tick(200)
    check('held: 0 sectors written', not u.r.wlog and card == was)
    u.answer(0)
    u.tick(200)
    check('LOAD A PROJECT: still held, 0 sectors written', u.v('mt112_armed') == 1 and u.rd(NEXT_BANK) == 0xffffffff and card == was)
    u.switched()
    u.tick(3)
    check('a project loaded: released, the OS picks its bank', u.v('mt112_armed') == 0 and u.rd(NEXT_BANK) != 0xffffffff, u.rd(NEXT_BANK))


def work_new():
    card = drive(WISHES, (51,))
    u = Unit(card)
    u.boot()
    u.tick(40)
    u.answer(1)
    u.tick(1, 0)
    check('START NEW: released', u.v('mt112_armed') == 0 and u.rd(NEXT_BANK) != 0xffffffff)
    check('START NEW: the old bank as it was', card[0x40000] == bank_head())
    u = Unit(drive(WISHES, (51,)))
    u.boot()
    u.tick(40)
    held = u.v('mt112_armed')
    u.switched(new=True)
    u.tick(3)
    check('a NEW project from the menu: released too', held == 1 and u.v('mt112_armed') == 0)


def work_own():
    for who, name in ((None, 'no stamp'), (STOCK, 'stamped by the OS')):
        u = Unit(drive(who))
        u.boot()
        check('power-on, %s: opened, no question' % name, u.v('mt112_armed') == 0 and not u.rd(FLAGS) & 1 and u.v('mt112_state') == 1)
    card = drive()
    u = Unit(card)
    u.boot()
    u.w(NEXT_BANK, 1)
    u.tick(20)
    secs = {s for s, _ in u.r.wlog}
    st = M.stamp_read(card.get(M.STAMP_WS, bytes(512)), 0x48000)
    check('running: only the working stamp is written, for the next bank', secs == {M.STAMP_WS} and st is not None, [hex(s) for s in secs])
    card = dict(card)
    card[0x48000], card[0x40000] = bank_head(), bytes(512)
    u = Unit(card)
    u.boot()
    check('its own working project at the next power-on: opened, no question', u.v('mt112_armed') == 0 and u.v('mt112_state') == 1)


def read_only_after_power_off():
    u = Unit(drive(WISHES, (51, 54)))
    u.load()
    u.answer(1)
    u.tick(1, 0)
    slot = {s: u.r.cf.card[s] for s in (M.slot_sector(SLOT), M.STAMP_WS + 1 + SLOT)}
    check('opened read-only: SAVE onto its slot is refused, 0 sectors', u.save(SLOT) == (3, 0))
    u = u.off_and_on(SLOT)
    check('power off and on: it opens as ours, no question', u.v('mt112_armed') == 0 and u.v('mt112_state') == 1)
    u.tick()
    check('power off and on: the slot is read-only again, no other', [n for n in range(129) if u.protected(n)] == [SLOT])
    got = u.save(SLOT)
    check('power off and on: SAVE is refused, 0 sectors, slot and stamp as they were', got == (3, 0) and all(u.r.cf.card[s] == b for s, b in slot.items()), got)
    got = u.save(20)
    check('SAVE AS to another slot is written', got == (0, 64), got)
    u = u.off_and_on(20)
    u.tick()
    check('off and on with the slot SAVE AS wrote: SAVE writes', u.save(20) == (0, 64) and not u.protected(SLOT))
    for who, what in ((None, 'no stamp'), (STOCK, 'stamped by the OS')):
        u = Unit(drive(who)).off_and_on(SLOT)
        u.tick()
        check('off and on with a slot, %s: SAVE writes' % what, not u.protected(SLOT) and u.save(SLOT) == (0, 64))
    u = Unit(drive(WISHES, (51,))).off_and_on(-1)
    u.tick()
    check('off and on with a project in no slot: nothing is read-only', not any(u.protected(n) for n in range(129)))
    for who, after in ((STOCK, 0), (WISHES, 1)):
        u = Unit(drive(who)).off_and_on(SLOT)
        u.r.read_fail = lambda s: s == M.STAMP_WS + 1 + SLOT
        u.tick()
        first, u.r.read_fail = u.save(SLOT), None
        u.tick(1, 1600)
        check('its stamp cannot be read at power-on: SAVE refused; read a second later: %s' % ('read-only' if after else 'as any other'),
              first == (3, 0) and u.protected(SLOT) == after, first)


def restart_while_held():
    """a RESTART over USB while the question is open: the project that is held stays as it is (a restart otherwise: multitone_unit.py)"""
    card = drive(WISHES, (51,))
    u = Unit(card)
    was, uc, reset = u.was, u.uc, []
    u.boot()
    u.tick(40)
    uc.mem_write(0x400015a0, b'\x4e\x75')                               # the OS's lock of the +Drive
    have = [(a, b) for a, b, _ in uc.mem_regions()]
    for a in (0xec090000, 0xfc070000, 0xfc0b0000, 0x48000000, 0x4ff0f000):      # the reset's register, the timer, USB, the kernel's marks
        if not any(x <= a <= y for x, y in have):
            uc.mem_map(a & ~0xfff, 0x1000)
    uc.hook_add(UC_HOOK_MEM_WRITE, lambda uc, *_: (reset.append(1), uc.emu_stop()), begin=0xec090000, end=0xec090000)
    uc.mem_write(DATA, bytes.fromhex('f000203c7d03' + '000001' + '0a' + 'f7'))
    Permit(u.r.cf)                                                      # remote-dn2 may be in the build too: REMOTE CONTROL is on
    u.call('_router', DATA, 11, 2)
    u.w(0xfc07000c, 0x7fffffff)
    try:
        u.call('mt_tick')
    except RuntimeError:
        if not reset:
            raise
    check('a restart while it is held: it restarts, 0 sectors written', bool(reset) and not u.r.wlog and card == was)


def read_errors():
    """a sector that cannot be read is tried four times. If it never can, a LOAD is not asked about and a working project opens: shown here, not
    wished for"""
    def fails(u, sector, n):
        left = [n]

        def f(s):
            left[0] -= s == sector
            return s == sector and left[0] >= 0
        u.r.read_fail = f
    for sector, what in ((M.slot_sector(SLOT), "the slot's first sector"), (M.STAMP_WS + 1 + SLOT, "the slot's stamp")):
        u = Unit(drive(WISHES, (51,)))
        fails(u, sector, 3)
        u.load()
        check('%s cannot be read three times: LOAD asks all the same' % what, not u.loads and u.v('mt_sc_asks') == 1, u.strings)
    for sector, what in ((M.STAMP_WS, "the working project's stamp"), (0x40000, "the working project's first sector")):
        u = Unit(drive(WISHES, (51,)))
        fails(u, sector, 3)
        u.boot()
        check('%s cannot be read three times at power-on: held all the same' % what, u.v('mt112_armed') == 1 and not u.r.wlog)
    for sector, what in ((M.slot_sector(SLOT), "the slot's first sector"), (M.STAMP_WS + 1 + SLOT, "the slot's stamp")):
        u = Unit(drive(WISHES, (51,)))
        u.r.read_fail = lambda s, bad=sector: s == bad
        u.load()
        check('%s cannot be read: LOAD goes on without the question, 0 sectors written' % what, len(u.loads) == 1 and u.v('mt_sc_asks') == 0 and not u.r.wlog, (u.loads, u.strings))
    u = Unit(drive(WISHES, (51,)))
    u.r.read_fail = lambda s: s == M.STAMP_WS
    u.boot()
    check("the working project's stamp cannot be read at power-on: it opens without the question", u.v('mt112_armed') == 0 and not u.r.wlog, u.v('mt112_state'))


def no_answer():
    """the window goes without an answer; and a LOAD before the question of the power-on could be asked"""
    u = Unit(drive(WISHES, (51,)))
    u.load()
    u.close()
    u.tick()
    check('the window closed without an answer: as NO', not u.loads and not u.r.wlog and u.protected(SLOT) == 0)
    u.load()
    check('and the next LOAD asks again', u.v('mt_sc_asks') == 2 and not u.loads, u.v('mt_sc_asks'))
    u = Unit(drive(WISHES, (51,)))
    u.boot()
    u.w(MAIN_VIEW, 0)                               # no quiet main page yet
    u.tick(5)
    asked = u.v('mt112_asked')
    u.switched()
    u.tick(2)
    check('held, and a LOAD before the question: that project is the working one, nothing is held any more', asked == 0 and u.v('mt112_armed') == 0, (asked, u.v('mt112_armed')))


def two_buffers():
    """a slot's stamp is written by another task of the OS than the working project's: each has its own sector in memory"""
    u, at = Unit(drive()), {}
    u.uc.hook_add(UC_HOOK_CODE, lambda uc, *_: at.setdefault(u.cf._args(3)[0], u.cf._args(3)[2]), begin=R.U.CARD_WRITE, end=R.U.CARD_WRITE)
    u.boot()
    u.tick(200)
    u.save(SLOT)
    a, b = at.get(M.STAMP_WS), at.get(M.STAMP_WS + 1 + SLOT)
    check('the slot\'s stamp and the working project\'s do not share a sector in memory', bool(a and b) and abs((a & 0xf7ffffff) - (b & 0xf7ffffff)) >= 512, (a and hex(a), b and hex(b)))


def old_stamp():
    """a stamp says for which bank it is, not for which project. A firmware that writes none, over two power cycles, is back in that bank"""
    card = drive(WISHES, (51,))
    card[0x40000] = bank_head(unsaved=1)            # another project than the one stamped
    u = Unit(card)
    u.boot()
    check("the user's own project behind an old stamp of Wishes: held too, 0 sectors written", u.v('mt112_armed') == 1 and not u.r.wlog)


for f in (slot_no, slot_yes, slot_own, slot_types, work_held, work_new, work_own, read_only_after_power_off, restart_while_held, read_errors, no_answer, two_buffers, old_stamp):
    print('--', f.__name__)
    f()
print('FAILED %d' % bad if bad else 'all pass')
sys.exit(bad != 0)
