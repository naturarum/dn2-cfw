#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""fast-usb-dn2 0.1 with sample-store: a sample's frames as raw USB blocks of 64 KiB between PUT and END. The mods' real code on scripts/sme_rig.py's
machine, which gets what it lacks here: the kit's own task, the OS's USB driver as far as the kit calls it, and a host that sends blocks. What is on the
+Drive afterwards is held against the same samples sent with WRITE: the whole card, sector by sector.

    scripts/fast_unit.py              every case, four at a time
    scripts/fast_unit.py CASE ...     these, here

  whole     samples of nine lengths, and a multi-sample: the card is the one the SysEx way leaves, and so is what LIB says
  mode      message 44: there and back; what refuses a switch; an answer that never went out; USB CONFIG by hand; the lease
  cable     pulled after every step of a transfer: the rest by SysEx, or ABORT; the card as without the accident
  gone      a host that says nothing any more: after 10 seconds the send is open for SysEx again; a page that comes later
  starved   the screen keeps the kit's task and the loader waiting for 12 seconds: the send goes on afterwards; for ever: it ends after a minute
  wrong     headers, sums, lengths and an order that are wrong; START where none may be: nothing taken, the rest by SysEx
  drive     the +Drive refuses a block; a journal that has to be written first and cannot
  twice     sample after sample; one broken off, the next one whole; STOP while a block is being written
  between   questions, names, slots and removals while the blocks come; other samples are loaded meanwhile
  stuck     the USB controller does not let go of the channel: no more blocks, the rest and the next one by SysEx, until the host finds the Digitone anew
  leave     the ways out of a mode: every endpoint emptied and off before the connection goes; the OS's own four, with a controller that never
            lets go of anything: they come back (0.7.2's do not)
  anywhere  the loader and the kit's task stopped at any instruction, not only where they wait
  without   the build that leaves the mod out (FU1N): messages 44 and 45 are answered as one that nobody knows; samples come by SysEx
  cut1..2   a power cut at every write (whole and torn) of a first sample and of a second: always whole after the next power-on

Not here: the USB controller itself, the caches and how fast it is. Those need a unit.
"""
import json
import os
import random
import struct
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
os.environ.setdefault('SM_UNIT_BUILD', 'FU1T')
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
CASES = ('whole', 'mode', 'cable', 'gone', 'starved', 'wrong', 'drive', 'twice', 'between', 'stuck', 'leave', 'anywhere', 'without', 'cut1', 'cut2')
if len(sys.argv) > 1 and sys.argv[1] == 'without':
    os.environ['SM_UNIT_BUILD'] = os.environ['SM_UNIT_BUILD'][:3] + 'N'
BUILD = os.environ['SM_UNIT_BUILD']
USB, BLOCKS = 44, 45
BLOCK, PIECE, ALIAS = 0x10000, 0x4000, 0x08000000
AT, AT_BYTES = 0x47120000, 0x23000                          # store.h's SMS_FAST
MODE, ENTRY, FRAMES, COUNTDOWN = 0x4058F2A8, 0x4058F2A4, 0x4058F8D4, 0x4058F280
QUEUED = 0x4058F224
PORTSC, FLUSH, STAT, CTRL2 = 0xFC0B0184, 0xFC0B01B4, 0xFC0B01B8, 0xFC0B01C8
USBCMD, CTRL1 = 0xFC0B0140, 0xFC0B01C4                      # bit 0 of the first: on the bus
OWN = AT + 0x20000 + 0x2000 + 0x80                          # the kit's 24 transfer descriptors of 64 bytes, behind its stack and headers
WAYS = {'USB MIDI': 0x4000436E, 'Overbridge\'s endpoint 2': 0x40004D34, 'USB AUDIO/MIDI': 0x40004054, 'Overbridge': 0x400035EE}
IDLE, RUN, DONE, ERROR = range(4)
fails = []


def check(name, cond, row=''):
    if not cond:
        fails.append(name)
    print(('ok   ' if cond else 'FAIL ') + name, (json.dumps(row, default=str) if row != '' else '')[:700], flush=True)


def machine():
    """the class, made when sme_rig is there (it reads the build on import)"""
    import sme_rig as R
    from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    from unicorn import m68k_const as K

    class Rig(R.Rig):
        OWN = ('ctx', 'blocked', 'took', 'paused', 'pause_at')          # what sme_rig keeps of a task

        def __init__(self, card=None, dsp=None, **more):
            super().__init__(card=card, dsp=dsp or R.FastDsp(), **more)
            uc, self.host, self.pulled, self.speed, self.setting = self.uc, None, False, 2, 0
            self.wlog = []
            uc.mem_map(AT + ALIAS & ~0xfffff, 0x100000)
            self.os = {a: bytes(uc.mem_read(a, 2)) for a in WAYS.values()}
            for a, f in ((0x4000141A, self._wait), (0x4000155C, self._signal), (0x40005A86, self._queue),
                         (0x400059AA, self._retire), (0x40005F30, self._reply), (0x400044B8, None), (0x4000436E, None), (0x40006C16, self._select),
                         (0x40006BAC, None), (0x40006BC6, self._again), (0x400BB798, self._setting)):
                uc.mem_write(a, b'\x4e\x71\x4e\x75' if a == 0x4000141A else b'\x4e\x75')
                if f:
                    uc.hook_add(UC_HOOK_CODE, f, begin=a, end=a)
            uc.hook_add(UC_HOOK_CODE, self._taken, begin=0x4000141C, end=0x4000141C)
            uc.hook_add(UC_HOOK_MEM_READ, self._regs, begin=PORTSC, end=STAT + 3)
            uc.hook_add(UC_HOOK_MEM_WRITE, self._ctrl2, begin=CTRL2, end=CTRL2 + 3)
            uc.hook_add(UC_HOOK_MEM_WRITE, self._off, begin=USBCMD, end=USBCMD + 3)

        # --- the kit's task ---
        def _create(self, uc, addr, size, data):
            if self.cf._args(5)[1] != self.cf.mp.get('xf_main'):
                return super()._create(uc, addr, size, data)
            mine = {k: getattr(self, k) for k in self.OWN}
            super()._create(uc, addr, size, data)
            self.kit = dict(ctx=self.ctx, blocked=None, took=False, paused=False, pause_at=None)
            self.kit_prio, self.created = self.prio, self.created - 1
            for k, v in mine.items():
                setattr(self, k, v)

        def _wait(self, uc, addr, size, data):          # an event: as a semaphore that counts to one
            self._take(uc, addr, size, data)

        def _signal(self, uc, addr, size, data):
            self.sem[self.cf._args(1)[0]] = 1

        def kit_task(self, count):
            if not self.kit:
                return
            mine = {k: getattr(self, k) for k in self.OWN}
            for k, v in self.kit.items():
                setattr(self, k, v)
            self.task(count)
            if self.blocked is not None and self.blocked == self.cf.mp.get('event', self.cf.mp.get('fast-usb:event')):
                self.ctx[K.UC_M68K_REG_PC] = 0x4000141A
            self.kit = {k: getattr(self, k) for k in self.OWN}
            for k, v in mine.items():
                setattr(self, k, v)

        # --- the OS's USB driver ---
        def _usb(self, uc, addr, size, data):
            super()._usb(uc, addr, size, data)
            if addr == R.USB_PUT:                       # the writer gets on in its ring: that is how the store knows that an answer went out
                uc.mem_write(0x4058F228, struct.pack('>I', self.cf.rd32(0x4058F228) + self.cf._args(1)[0] & 0xffff))

        def _off(self, uc, access, addr, size, value, data):
            if self.cf.rd32(USBCMD) & 1 and not value & 1:   # off the bus: what the endpoints are then
                self.left.append(struct.unpack('>3I', uc.mem_read(CTRL1, 12)))

        def _queue(self, uc, addr, size, data):
            pipe, t = self.cf._args(2)
            assert OWN <= t - ALIAS < OWN + 24 * 64 and not t & 63 and t not in self.pipes.get(pipe, [])
            self.pipes.setdefault(pipe, []).append(t)
            if self.full:                               # the OS does not take it
                self.pipes[pipe].pop()
            uc.reg_write(K.UC_M68K_REG_D0, -1 & R.M if self.full else 0)

        def _retire(self, uc, addr, size, data):
            self.pipes.pop(self.cf._args(1)[0], None)

        def _reply(self, uc, addr, size, data):
            n, p = self.cf._args(2)
            self.answer = bytes(uc.mem_read(p, n))

        def _select(self, uc, addr, size, data):
            uc.mem_write(MODE, struct.pack('>I', self.cf._args(1)[0]))
            uc.mem_write(ENTRY, struct.pack('>I', 0x40287AF0 + 40 * self.cf._args(1)[0]))
            self.modes.append(self.cf._args(1)[0])

        def _again(self, uc, addr, size, data):
            self.modes.append('again')

        def _setting(self, uc, addr, size, data):
            uc.reg_write(K.UC_M68K_REG_D0, self.setting)

        def _regs(self, uc, access, addr, size, value, data):
            uc.mem_write(PORTSC, struct.pack('>I', self.speed << 26))
            uc.mem_write(FLUSH, struct.pack('>II', self.stuck, 0))

        def _ctrl2(self, uc, access, addr, size, value, data):
            self.stalled = bool(value & 1)

        def _count(self, uc, addr, size, data):
            super()._count(uc, addr, size, data)
            if self.refuse:                             # refuse: sector -> true, that write fails
                self.cf.card_fail = bool(self.refuse(self.cf._args(1)[0]))

        # --- the machine ---
        def boot(self, status=0):
            self.kit, self.pipes, self.answer, self.modes, self.stalled, self.left = None, {}, b'', [], False, []
            self.host = self.refuse = None
            self.full = False
            self.stuck = 0                              # ENDPTFLUSH's bits that never go away
            self.uc.mem_write(MODE, struct.pack('>I', 2))
            self.uc.mem_write(ENTRY, struct.pack('>I', 0x40287AF0 + 80))
            for a in (COUNTDOWN, 0x4030628C, 0x40306264, 0x4058EEDC, 0x4058EEB0):
                self.uc.mem_write(a, bytes(4))
            self.uc.mem_write(0x445090AC, b'\0')
            return super().boot(status)

        def run(self, frames=1):
            for _ in range(frames):
                super().run()
                self.kit_task(self.slice)
                self.later(1)
                if self.host and not self.pulled and next(self.host, 'end') == 'end':
                    self.host = None

        def later(self, frames):
            self.uc.mem_write(FRAMES, struct.pack('>I', self.cf.rd32(FRAMES) + frames & R.M))

        def fn(self, at, *args):
            self.cf.mp['a function'] = at
            return self.call('a function', *args)

        def tick(self, frames=0):
            self.later(frames)
            n = len(self.modes)
            self.call('fast_tick')
            if len(self.modes) > n:
                self.teardown()

        def teardown(self):
            """the OS takes its USB down: its table entry's second routine"""
            if self.cf.rd32(ENTRY) == self.cf.mp['xf_entry']:
                self.fn(self.cf.rd32(self.cf.mp['xf_entry'] + 4))

        def enumerate(self):
            """the host finds it, a bus reset, and sets its configuration"""
            self.pipes = {}
            self.uc.mem_write(USBCMD, struct.pack('>I', 1))
            self.uc.mem_write(CTRL1, struct.pack('>I', 0x00CC00CC))
            self.call('mt_usb_speed_hook')
            if self.cf.rd32(ENTRY) == self.cf.mp['xf_entry']:
                self.fn(self.cf.rd32(self.cf.mp['xf_entry']), 1)

        def way_out(self, at):
            """one of the OS's own ways out of a mode, its first instruction as this build has it -> it came back"""
            uc, sp = self.uc, self.cf.sp0 - 4
            stub = bytes(uc.mem_read(0x4000436E, 2))
            for a, b in self.os.items():
                uc.mem_write(a, b)
            uc.ctl_flush_tb()
            uc.mem_write(sp, struct.pack('>I', R.U.SENT))
            uc.reg_write(K.UC_M68K_REG_A7, sp)
            uc.emu_start(at, R.U.SENT, count=2000000)
            back = uc.reg_read(K.UC_M68K_REG_PC) == R.U.SENT and uc.reg_read(K.UC_M68K_REG_A7) == sp + 4
            uc.mem_write(0x4000436E, stub)
            uc.ctl_flush_tb()
            return back

        def swap(self, *body):
            """message 44 -> its status and the 18 bytes by name"""
            st, b = self.ask(USB, bytes(body))
            return dict(status=st, why=b[2], action=b[3], now=b[6], flags=b[7], saved=b[8], refuses=b[10], last=b[11], lease=b[12] << 8 | b[13],
                        offered=struct.unpack('>I', b[14:18])[0]) if len(b) == 18 else dict(status=st, body=b)

        def blocks(self, *body):
            """message 45 -> its status and the first 16 bytes by name"""
            st, b = self.ask(BLOCKS, bytes(body))
            if len(b) != 32:
                return dict(status=st, body=b)
            return dict(status=st, state=b[1], err=b[2], flags=b[3], total=le(b, 4), asked=le(b, 8), done=le(b, 12))

        def control(self):
            """the page's question over the control pipe: the same 32 bytes"""
            self.uc.mem_write(0x4664BF10, bytes((0xC1, 0x21, 0, 0, 2, 0, 32, 0)))
            self.answer = b''
            return self.call('xf_request'), self.answer

        def fast(self, lease=180):
            """the switch, made"""
            a = self.swap(1, 18, 0, lease >> 8, lease & 255)
            self.tick(302)
            self.enumerate()
            return a

        def unplug(self):
            self.host, self.pulled = None, True
            self.teardown()
            self.call('mt_usb_unplug_hook')

        def clear_halt(self):
            self.uc.mem_write(CTRL2, struct.pack('>I', self.cf.rd32(CTRL2) & ~1))
            self.stalled = False

        def deliver(self, data):
            """one transfer of the host's -> True, or False: nobody takes it now"""
            q = self.pipes.get(2)
            if not q:
                return False
            t = q.pop(0)
            at, n, cb = self.cf.rd32(t + 8) - ALIAS, self.cf.rd32(t + 32), self.cf.rd32(t + 36)
            assert AT <= at and at + n <= AT + AT_BYTES
            self.uc.mem_write(at, data[:n])
            self.uc.mem_write(at + ALIAS, data[:n])
            self.fn(self.cf.rd32(t + 56), t)               # the OS tells the descriptor's owner, then the transfer's
            self.fn(cb, min(len(data), n), at)
            return True

        # --- a sample ---
        def head(self, f, name, kind=1, sum_add=0):
            r = self.state(R.PUT, struct.pack('>HHIIII', kind, 0, len(f), R.f32bits(1.0), R.sum16(f) + sum_add & R.M, 48000) + name.encode().ljust(24, b'\0')
                           + bytes(2) + R.outline_of(f) + struct.pack('>I', R.ident(f)))
            return r

        def pieces(self, f):
            """the rest of it with WRITE, from where the store is"""
            for _ in range(4000):
                s = self.state()
                if s['flags'] & 2:
                    self.run()
                    continue
                if s['have'] >= 2 * len(f):
                    return s
                o = s['have'] // 2
                w = f[o:o + 6144]
                s = self.state(R.WRITE, struct.pack('>I', o) + struct.pack('>%dH' % len(w), *[x & 0xffff for x in w]))
                if s['status'] not in (0, 5):
                    return s
                self.run()
            raise RuntimeError('the pieces do not get on: %s' % s)

        def end(self):
            s = self.state(R.END)
            self.settle()
            return s['status']

        def sysex(self, f, name, **more):
            r = self.head(f, name, **more)
            if r['status']:
                return r
            self.pieces(f)
            return self.end() or r['num']

        def usb_blocks(self, f, spoil=None):
            """START, then a host that sends: a generator, one transfer a step. spoil(k, header, data) -> the same, wrong"""
            a = self.blocks(1, 0)
            d = R.pcm(f)

            def go():
                for k in range(0, len(d), BLOCK):
                    b = d[k:k + BLOCK]
                    h = header(k // BLOCK, k, b)
                    if spoil:
                        h, b = spoil(k // BLOCK, h, b)
                    for x in [h] + [b[i:i + PIECE] for i in range(0, len(b), PIECE)]:
                        while not self.deliver(x):
                            if self.stalled:
                                return
                            yield
                        yield
            if not a['status']:
                self.host = go()
            return a

        def through(self, limit=4000):
            """frames until the blocks have all come or have broken off -> what 45 says"""
            for _ in range(limit):
                s = self.blocks(0)
                if s['state'] != RUN and not self.busy():
                    return s
                self.run()
            raise RuntimeError('the blocks do not get on: %s, %s' % (s, self.state()))

        def busy(self):
            return self.call('xf_busy') != 0

        def quick(self, f, name, **more):
            """a sample the fast way -> its number or what refused it"""
            r = self.head(f, name, **more)
            if r['status']:
                return r
            a = self.usb_blocks(f)
            if a['status']:
                return a
            s = self.through()
            return s if s['state'] != DONE else self.end() or r['num']

    return Rig


def le(b, o):
    return struct.unpack('<I', b[o:o + 4])[0]


def header(seq, at, b, kind=1, magic=0x31305857):
    """a block's 32 bytes (the kit's spec/fast-transfer.md): two running sums over its big-endian words"""
    s1 = s2 = 0
    for w in struct.unpack('>%dI' % ((len(b) + 3) // 4), b.ljust(len(b) + 3 & ~3, b'\0')):
        s1 = s1 + w & 0xffffffff
        s2 = s2 + s1 & 0xffffffff
    return struct.pack('<8I', magic, kind, seq, at, len(b), s1, s2, 0)


def new(card=None, fast=True, **more):
    r = Rig(card=card, **more)
    r.boot()
    r.up()
    r.settle()
    if fast:
        r.fast()
    return r


def differ(a, b):
    """the sectors two cards differ in; one never written is zeros"""
    z = bytes(512)
    return [hex(s) for s in sorted(set(a) | set(b)) if a.get(s, z) != b.get(s, z)]


def same(name, r, q, row=''):
    """the card of r is q's, and so are the tables; q went the SysEx way"""
    for x in (r, q):
        x.settle()
    d = differ(r.cf.card, q.cf.card)
    bad = [] if not d else ['%d sectors: %s' % (len(d), d[:4])]
    if r.tables() != q.tables():
        bad.append('the tables in RAM')
    bad += SU.state_of(r, {}, None)
    check(name, not bad, bad or row)


def multi(frames=9000):
    """a multi-sample's bytes as far as the store looks at them: 'DWM1' and its length"""
    d = bytearray(R.pcm(R.pattern(frames, 3)))
    d[0:4] = b'DWM1'
    d[12:16] = struct.pack('<I', 2 * frames)
    return list(struct.unpack('<%dh' % frames, bytes(d)))


# ---------------------------------------------------------------- cases
LENGTHS = (4, 40, 256, 257, 32767, 32768, 32769, 65536 + 8193, 3 * 32768)


def whole():
    r, q, n = new(), new(fast=False), 0
    for i, k in enumerate(LENGTHS):
        f = R.pattern(k, i)
        a, b = r.quick(f, 'S%d' % k), q.sysex(f, 'S%d' % k)
        d = r.cf.card
        e = r.tables()[0].get(a if isinstance(a, int) else 0)
        ok = isinstance(a, int) and a == b and e and b''.join(d[e['sector'] + j] for j in range((2 * k + 511) // 512))[:2 * k] == R.pcm(f)
        n += 2 * k
        if not ok:
            check('%d frames' % k, False, [a, b])
    same('%d samples, %d bytes: the card and the tables are those of the SysEx way' % (len(LENGTHS), n), r, q, len(r.cf.card))
    f = multi()
    a, b = r.quick(f, 'MULTI', kind=2), q.sysex(f, 'MULTI', kind=2)
    same('a multi-sample too', r, q, [a, b])
    check('it is one', isinstance(a, int) and r.tables()[0][a]['kind'] == 2, a)
    f = R.pattern(9000, 4)                                  # says it is a multi-sample and is none
    x = [y.head(f, 'NONE', kind=2)['status'] for y in (r, q)]
    s = (r.usb_blocks(f), r.through())[1]
    w = q.state(R.WRITE, bytes(4) + struct.pack('>2048H', *[v & 0xffff for v in f[:2048]]))
    check('one that is none is refused, as WRITE refuses it', x == [0, 0] and s['err'] == 5 and r.state()['have'] == 0 and w['status'] == 1, [s, w['status']])
    for y in (r, q):
        y.blocks(2)
        y.state(R.ABORT)
    same('and leaves nothing', r, q)
    for y in (r, q):
        y.boot()
        y.up()
    same('off and on', r, q, len(r.tables()[0]))


def mode():
    r = new(fast=False)
    a = r.swap(0)
    check('as it starts: USB MIDI, the fast one offered', a['status'] == 0 and a['now'] == 2 and a['offered'] >> 18 & 1 and not a['flags'] & 1, a)
    a = r.swap(1, 18, 0, 0, 180)
    r.tick(200)
    b = r.swap(0)
    r.tick(102)
    r.enumerate()
    c = r.swap(0)
    check('there: only 200 ms after the answer', a['action'] == 1 and b['now'] == 2 and b['flags'] & 4 and c['now'] == 18 and c['flags'] & 1 and r.modes == ['again'], [a, b, c, r.modes])
    n, x = r.control()
    check('the control request answers 45\'s 32 bytes', n == 1 and len(x) == 32 and x[1] == IDLE and le(x, 24) == BLOCK, x.hex())
    a = r.swap(2)
    r.tick(302)
    r.enumerate()
    b = r.swap(0)
    check('and back', a['action'] == 1 and b['now'] == 2 and not b['flags'] & 1 and r.modes == ['again', 'again'] and r.cf.rd32(ENTRY) == 0x40287AF0 + 80, [a, b])
    r.speed = 0
    a = r.swap(1, 18, 0, 0, 180)
    r.speed = 2
    r.uc.mem_write(MODE, struct.pack('>I', 5))
    r.uc.mem_write(0x4058EEDC, struct.pack('>I', 1))
    b = r.swap(1, 18, 0, 0, 180)
    r.uc.mem_write(MODE, struct.pack('>I', 6))
    r.uc.mem_write(0x4030628C, struct.pack('>I', 1))
    c = r.swap(1, 18, 0, 0, 180)
    r.uc.mem_write(MODE, struct.pack('>I', 2))
    r.uc.mem_write(0x4058EEDC, bytes(4))
    r.uc.mem_write(0x4030628C, bytes(4))
    f = R.pattern(8000, 1)
    r.head(f, 'S')
    r.state(R.WRITE, bytes(4) + struct.pack('>6144H', *[x & 0xffff for x in f[:6144]]))
    d = r.swap(1, 18, 0, 0, 180)
    check('refused: a slow port, USB audio or Overbridge running, a piece being written', [x['why'] for x in (a, b, c, d)] == [4, 10, 9, 5] and all(x['status'] == 5 and not x['action'] for x in (a, b, c, d)), [a, b, c, d])
    r.pieces(f)
    r.end()
    a = [r.swap(1, 18), r.swap(1, 3, 0, 0, 0), r.swap(7), r.swap(*range(40)), r.blocks(1), r.blocks(9), r.blocks()]
    check('nonsense is refused', all(x['status'] == 1 for x in a), [x['status'] for x in a])
    r.swap(1, 18, 0, 0, 180)
    r.uc.mem_write(r.cf.mp['ut_sent_at'], bytes(4))
    r.tick(200)
    a = r.swap(0)
    check('an answer that never went out: no switch', a['now'] == 2 and a['last'] == 12 and not a['flags'] & 4, a)
    r.swap(1, 18, 0, 0, 180)                                # the store dropped it: the USB's writer is still busy with an older one
    r.tick(302)
    r.enumerate()
    r.swap(2)
    r.tick(302)
    r.enumerate()
    r.uc.mem_write(QUEUED, struct.pack('>I', 0x801))
    n = r.ask(USB, bytes((1, 18, 0, 0, 180)))
    r.uc.mem_write(QUEUED, bytes(4))
    r.tick(302)
    a = r.swap(0)
    check('an answer that the store dropped: no switch', n is None and a['now'] == 2 and a['last'] == 12, [n, a])
    r.fast()
    r.modes.clear()
    r.call('ut_hand')
    a = r.swap(0)
    check('USB CONFIG chosen by hand ends it', a['now'] == 2 and a['last'] == 13 and r.modes == ['again'], [a, r.modes])
    r.fast()
    r.modes.clear()
    r.uc.mem_write(MODE, struct.pack('>I', 9))              # usb-multi-dn2's, which goes round the OS's setter
    r.tick()
    r.tick(200 * 1500)
    check('USB MULTI chosen by hand: it stays, also when the lease would have ended', r.cf.rd32(MODE) == 9 and r.v('xf_on') == 0 and 2 not in r.modes, r.modes)
    r = new(fast=False)
    r.fast(lease=20)
    for _ in range(3):
        r.tick(19 * 1500)
        a = r.swap(0)
    r.tick(21 * 1500)
    r.tick(302)
    b = r.swap(0)
    check('the lease: asking keeps it, silence ends it', a['now'] == 18 and b['now'] == 2 and b['last'] == 15, [a, b])


def cable():
    f, g = R.pattern(65536 + 5000, 1), R.pattern(3000, 2)
    q = new(fast=False)
    q.sysex(f, 'LONG')
    q.sysex(g, 'NEXT')
    p = new(fast=False)
    p.sysex(g, 'NEXT')
    steps, bad, seen = 0, [], set()
    for step in range(0, 400):
        for rest in ('WRITE', 'ABORT'):
            r = new()
            r.head(f, 'LONG')
            r.usb_blocks(f)
            r.run(step)
            over = r.host is None and not r.busy()
            r.unplug()
            r.run(60)
            s, b = r.state(), r.blocks(0)
            if b['state'] == RUN or r.busy() or s['have'] % BLOCK and s['have'] != 2 * len(f) or not s['flags'] & 1 or r.swap(0)['now'] != 2:
                bad.append((step, rest, 'left', s, b))
            seen.add(s['have'])
            r.pulled = False
            if rest == 'WRITE':
                r.pieces(f)
                x = r.end()
            else:
                x = r.state(R.ABORT)['status']
                r.settle()
            y = r.sysex(g, 'NEXT')
            d = differ(r.cf.card, q.cf.card) if rest == 'WRITE' else SU.state_of(r, {}, None) + [k for k in r.tables()[0].items() if k[1]['name'] != 'NEXT']
            if x or not isinstance(y, int) or d:
                bad.append((step, rest, x, y, d[:3]))
            steps += 1
        if over:
            break
    check('pulled after each of %d steps, on with SysEx or given up' % (step + 1), not bad and over, dict(runs=steps, arrived=sorted(seen), bad=bad[:2]))


def gone():
    f = R.pattern(2 * 32768 + 100, 1)
    q = new(fast=False)
    q.sysex(f, 'S')
    r = new()
    r.head(f, 'S')
    r.usb_blocks(f)
    while r.state()['have'] < BLOCK:
        r.run()
    r.host = None
    r.run(50)
    a = [r.state(R.WRITE, struct.pack('>I', 32768) + bytes(200))['status'], r.state(R.ABORT)['status'], r.state()['have'], r.swap(2)['why']]
    r.tick(14000)
    b = r.blocks(0)
    r.tick(1100)
    c = r.blocks(0)
    check('WRITE, ABORT and the way back wait while blocks may come; 10 seconds of silence end it', a == [5, 5, BLOCK, 5] and b['state'] == RUN and c['state'] == ERROR and c['err'] == 8, [a, b, c])
    r.pieces(f)
    r.end()
    same('the rest by SysEx', r, q)
    r = new()                                               # the page is closed in the middle; another one comes at once
    r.head(f, 'S')
    r.usb_blocks(f)
    r.run(5)
    r.host = None
    r.run(40)
    a = r.blocks(2)
    r.run(5)
    b = r.state(R.ABORT)['status']
    r.settle()
    c = r.quick(f, 'S')
    e = SU.state_of(r, {}, None)
    check('another page: STOP, ABORT, and its own sample', a['status'] == 0 and b == 0 and isinstance(c, int) and len(r.tables()[0]) == 1 and not e, [a, b, c, e])
    r = new()                                               # nobody comes: the lease's end
    r.head(f, 'S')
    r.usb_blocks(f)
    r.run(5)
    r.host = None
    r.run(40)
    r.tick(15100)
    r.tick(180 * 1500)
    r.tick(302)
    a, s = r.swap(0), r.state()
    check('nobody comes: back to USB MIDI, the PUT open as after a page that went away today', a['now'] == 2 and a['last'] == 15 and s['flags'] & 1 and not r.tables()[0], [a, s['flags']])


def starved():
    f = R.pattern(3 * 32768 + 100, 1)
    q = new(fast=False)
    q.sysex(f, 'S')
    r = new()
    r.head(f, 'S')
    r.usb_blocks(f)
    for _ in range(60):                                     # interrupts only: two blocks come, no task below the screen runs
        r.later(1)
        next(r.host, None)
    a = r.blocks(0)
    for _ in range(12):                                     # the screen's pass goes on, for 12 seconds
        r.tick(1500)
    b = r.blocks(0)
    check('both buffers full and no time for the kit\'s task for 12 seconds: the send is not given up', a['asked'] == 2 * BLOCK and a['done'] == 0 and b['state'] == RUN, [a, b])
    if b['state'] != RUN:
        return
    s = r.through()
    x = r.end()
    check('and it goes on', s['state'] == DONE and not x, [s, x])
    same('the card as by SysEx', r, q)
    r = new()                                               # the same, and the host goes away meanwhile
    r.head(f, 'S')
    r.usb_blocks(f)
    for _ in range(60):
        r.later(1)
        next(r.host, None)
    r.host = None
    for _ in range(12):
        r.tick(1500)
    r.run(50)
    a = r.blocks(0)
    r.tick(14000)
    b = r.blocks(0)
    r.tick(1100)
    c = r.blocks(0)
    check('a host that went away meanwhile: what came is written, 10 seconds later it ends', a['done'] == 2 * BLOCK and b['state'] == RUN and c['state'] == ERROR and c['err'] == 8, [a, b, c])
    r = new()                                               # and the task never runs again: the send may not hold the mode for good
    r.head(f, 'S')
    r.usb_blocks(f)
    for _ in range(60):
        r.later(1)
        next(r.host, None)
    for _ in range(55):
        r.tick(1500)
    a = r.blocks(0)
    for _ in range(6):
        r.tick(1500)
    b = r.blocks(0)
    check('no time for the kit\'s task at all: after 55 seconds it still waits, after 61 it has ended, nothing written',
          a['state'] == RUN and b['state'] == ERROR and b['err'] == 8 and b['done'] == 0, [a, b])


def wrong():
    f = R.pattern(2 * 32768 + 3000, 1)
    q = new(fast=False)
    q.sysex(f, 'S')

    def put(b, at, v):
        return b[:at] + struct.pack('<I', v) + b[at + 4:]
    spoils = {'magic': (1, lambda h, b: (put(h, 0, 1), b)), 'kind': (1, lambda h, b: (put(h, 4, 2), b)), 'number': (2, lambda h, b: (put(h, 8, 7), b)),
              'place': (2, lambda h, b: (put(h, 12, 512), b)), 'length': (2, lambda h, b: (put(h, 16, 512), b)), 'too long': (2, lambda h, b: (put(h, 16, 0x20000), b)),
              'sum 1': (4, lambda h, b: (put(h, 20, 5), b)), 'sum 2': (4, lambda h, b: (put(h, 24, 5), b)), 'a bit': (4, lambda h, b: (h, b[:999] + bytes([b[999] ^ 4]) + b[1000:])),
              'two words changed over': (4, lambda h, b: (h, b[:8] + b[12:16] + b[8:12] + b[16:])), 'short header': (1, lambda h, b: (h[:31], b)), 'short data': (3, lambda h, b: (h, b[:-1]))}
    bad = []
    for name, (err, fn) in spoils.items():
        for at in range(3):
            r = new()
            r.head(f, 'S')
            r.usb_blocks(f, spoil=lambda k, h, b: fn(h, b) if k == at else (h, b))
            s = r.through()
            have = r.state()['have']
            r.host = None
            r.pieces(f)
            x = r.end()
            if s['state'] != ERROR or s['err'] != err or not r.stalled or have > at * BLOCK or have % BLOCK or x or differ(r.cf.card, q.cf.card):
                bad.append((name, at, s, have, x))
    check('%d kinds of wrong blocks, first, middle and last: not taken, the rest by SysEx' % len(spoils), not bad, bad[:2])
    r = new(fast=False)
    r.head(f, 'S')
    a = r.blocks(1, 0)
    r.state(R.ABORT)
    r.fast()
    b = r.blocks(1, 0)
    r.head(f, 'S')
    c = r.usb_blocks(f)
    d = r.blocks(1, 0)
    r.blocks(2)
    r.run(5)
    r.state(R.WRITE, bytes(4) + struct.pack('>6144H', *[x & 0xffff for x in f[:6144]]))
    r.run(5)
    e = r.blocks(1, 0)
    p = new()
    p.head(f, 'S')
    p.state(R.WRITE, bytes(4) + struct.pack('>6144H', *[x & 0xffff for x in f[:6144]]))
    g = p.blocks(1, 0)                                      # the first piece is with the loader, nothing has been counted yet
    check('START: not while a piece is being written', g['status'] == 5 and g['state'] != RUN, g)
    p.run(5)
    p.state(R.ABORT)
    p.settle()
    at = p.uc.mem_write(AT, R.pcm(f)[:BLOCK]) or AT
    p.head(f, 'S')
    n = 2 * len(f)
    g = [p.call('smps_fast_put', *x, at) for x in ((512, 512), (BLOCK, 512), (n, 512), (0, 0), (0, 100), (0, n + 512))]
    check('a block goes where the sample has got to, whole sectors, and not past its end', g == [R.M] * 6 and not p.state()['flags'] & 2, g)
    check('START: not in USB MIDI, not without a PUT, not twice, not when a part has come', [x['status'] for x in (a, b, c, d, e)] == [5, 5, 0, 5, 5], [x['status'] for x in (a, b, c, d, e)])
    r.host = None
    r.pieces(f)
    r.end()
    r.settle()
    p = new(fast=False)
    p.head(f, 'S')
    p.state(R.ABORT)
    p.sysex(f, 'S')
    same('and the sample is whole all the same', r, p)
    r = new()
    r.head(f, 'S', sum_add=1)
    r.usb_blocks(f)
    a, b = r.through(), r.state(R.END)
    check('a sum of PUT\'s that is wrong: END says so, as for SysEx', a['state'] == DONE and b['status'] == 3 and not r.tables()[0], [a, b['status']])
    r = new()
    r.head(f, 'S')
    r.usb_blocks(f)
    r.run(8)
    r.blocks(2)
    r.run(20)
    a = r.state(R.END)
    check('END before everything has come: refused, the PUT stays', a['status'] and a['flags'] & 1 and not r.tables()[0], a)
    r = new()
    r.full = True
    r.head(f, 'S')
    r.usb_blocks(f)
    r.run(3)
    a = r.blocks(0)
    r.host, r.full = None, False
    r.pieces(f)
    r.end()
    check('the OS does not queue a transfer: the rest by SysEx', a['state'] == ERROR and a['err'] == 6 and not differ(r.cf.card, q.cf.card), a)


def drive():
    f = R.pattern(3 * 32768, 1)
    q = new(fast=False)
    q.sysex(f, 'S')
    bad = []
    for k in range(3):
        r = new()
        r.head(f, 'S')
        r.writes, r.cut_at, r.cf.card_fail = 0, k or None, not k        # (the write it counts to is still made)
        r.usb_blocks(f)
        s = r.through()
        r.cut_at, r.cf.card_fail, r.host = None, False, None
        have = r.state()['have']
        r.pieces(f)
        x = r.end()
        if s['err'] != 5 or have != k * BLOCK or x or differ(r.cf.card, q.cf.card):
            bad.append((k, s, have, x))
    check('a block the +Drive refuses is not counted; the rest by SysEx', not bad, bad)
    # a removal at every step of the blocks. The +Drive takes it before the next block; and where it does not, that block does not count
    late, lost, met = [], [], 0
    for step in range(16):
        for fail in (False, True):
            r = new()
            n = r.sysex(R.pattern(5000, 7), 'OLD')
            r.head(f, 'S')
            r.usb_blocks(f)
            r.run(step)
            r.wlog.clear()
            s = r.state(R.REMOVE, struct.pack('>H', n))
            if s['status']:
                late.append((step, 'REMOVE', s['status']))
            if fail:
                r.refuse = lambda sector: sector < R.DATA5
            s = r.through()
            r.refuse, r.cf.card_fail, r.host = None, False, None
            first = next((i for i, (a, b) in enumerate(r.wlog) if a >= R.DATA5), None)
            have = r.state()['have']
            if not fail and first == 0:
                late.append((step, 'the block first'))
            if fail and s['state'] == ERROR:
                met += 1
                if first is not None or s['err'] != 5:
                    lost.append((step, s, first, have))
            if have < 2 * len(f):
                r.pieces(f)
            x = r.end()
            if x or len(r.tables()[0]) != 1 or SU.state_of(r, {}, None):
                lost.append((step, fail, x, SU.state_of(r, {}, None)))
    check('a removal at every step: saved before the next block', not late, late[:3])
    check('one the +Drive refuses: the block that waits for it is not written and not counted', not lost and met, [met, lost[:3]])
    out = []
    for way in ('usb_blocks', 'pieces'):                    # a removal still to be saved comes before the piece
        r = new(fast=way == 'usb_blocks')
        n = r.sysex(R.pattern(5000, 7), 'OLD')
        r.wlog.clear()
        r.state(R.REMOVE, struct.pack('>H', n))
        r.head(f, 'S')
        getattr(r, way)(f)
        if way == 'usb_blocks':
            r.through()
        first = next(i for i, (s, b) in enumerate(r.wlog) if s >= R.DATA5)
        out.append((r.end(), first, r.wlog[:first], r))
    check('a removal is saved before the first block, as before the first piece', out[0][:3] == out[1][:3] and out[0][1] > 0 and not differ(out[0][3].cf.card, out[1][3].cf.card), out[0][:2])


def twice():
    F = [R.pattern(k, i) for i, k in enumerate((40000, 32768, 90000, 700, 65536))]
    r, q = new(), new(fast=False)
    for i, f in enumerate(F):
        r.quick(f, 'S%d' % i)
        q.sysex(f, 'S%d' % i)
    same('five in a row', r, q, len(r.tables()[0]))
    for stop in range(0, 14):
        r, q = new(), new(fast=False)
        r.head(F[2], 'GIVEN UP')
        r.usb_blocks(F[2])
        r.run(stop)
        r.blocks(2)
        r.host = None
        while r.busy():
            r.run()
        a = r.state(R.ABORT)['status']
        r.settle()
        b = [r.quick(F[0], 'A'), r.quick(F[1], 'B')]
        x = SU.state_of(r, {}, None)
        lib = r.tables()[0]
        if a or not all(isinstance(y, int) for y in b) or x or sorted(e['name'] for e in lib.values()) != ['A', 'B']:
            check('STOP after %d steps, then two more' % stop, False, [a, b, x])
    check('one stopped after 0 to 13 steps, then two more: only these are there', not fails)
    r, q = new(), new(fast=False)
    for i, f in enumerate(F):                               # by turns
        (r.quick if i & 1 else r.sysex)(f, 'S%d' % i)
        q.sysex(f, 'S%d' % i)
    same('the two ways by turns', r, q)


def between():
    f, g = R.pattern(4 * 32768 + 77, 1), [R.pattern(6000 + i, 5 + i) for i in range(4)]
    out = []
    for way in (0, 1):
        r = new(fast=not way)
        n = [r.sysex(x, 'G%d' % i) for i, x in enumerate(g)]
        r.head(f, 'LONG')
        if not way:
            r.usb_blocks(f)
        asks = [(R.STATUS, b''), (R.ASSIGN, struct.pack('>HH', 5, n[0])), (R.RENAME, struct.pack('>H', n[1]) + b'OTHER'.ljust(24, b'\0')), (R.LIB, struct.pack('>HB', 1, 14)),
                (R.REMOVE, struct.pack('>H', n[2])), (R.SLOTS, struct.pack('>HB', 0, 128)), (R.ASSIGN, struct.pack('>HH', 6, n[3])), (R.PUT, b''), (R.FOLDERS, struct.pack('>H', 1))]
        got = []
        for cmd, body in asks:
            got.append(r.ask(cmd, body)[0])
            if way:
                r.run(2)
            else:
                r.run(1)
        if way:
            r.pieces(f)
        else:
            s = r.through()
            got.append(s['state'])
        x = r.end()
        r.run(4000)
        r.settle()
        out.append((got, x, r))
    (a, x, r), (b, y, q) = out
    lib = [{(e['name'], e['frames'], e['sum']) for e in z.tables()[0].values()} for z in (r, q)]
    check('questions and changes while the blocks come: the same answers, the sample whole', a == b + [DONE] and x == y == 0 and lib[0] == lib[1] and not SU.state_of(r, {}, None), [a, b, x, y])
    check('and what was put into slots meanwhile is loaded', r.slots() == q.slots() and r.holds(5, g[0]) and r.holds(6, g[3]), r.slots())


def stuck():
    f, g = R.pattern(3 * 32768, 1), R.pattern(20000, 2)
    q = new(fast=False)
    q.sysex(f, 'S')
    q.sysex(g, 'NEXT')
    r = new()
    r.head(f, 'S')
    r.usb_blocks(f)
    while r.state()['have'] < BLOCK:
        r.run()
    r.stuck, r.host = 4, None
    a = r.blocks(2)
    while r.busy() and r.state()['flags'] & 2:
        r.run()
    have = r.state()['have']
    r.uc.mem_write(AT + ALIAS, b'\xa5' * 2 * BLOCK)          # it may go on writing into the two blocks
    r.uc.mem_write(AT, b'\xa5' * 2 * BLOCK)
    r.pieces(f)
    x = r.end()
    check('the rest of the sample by SysEx', a['state'] == ERROR and have % BLOCK == 0 and have and x == 0, [a, have, x])
    r.head(g, 'NEXT')
    n = len(r.pipes.get(2, []))
    a, b, c = r.blocks(1, 0), r.swap(2), r.v('xf_state')
    check('no more blocks, and no switch', a['status'] == 5 and b['why'] == 5 and c != RUN and len(r.pipes.get(2, [])) == n, [a, b, c, n])
    r.pieces(g)
    r.end()
    same('the next one by SysEx, as if nothing had been', r, q)
    left = bytes(r.uc.mem_read(AT, 2 * BLOCK)) == bytes(r.uc.mem_read(AT + ALIAS, 2 * BLOCK)) == b'\xa5' * 2 * BLOCK
    check('and none of it, the shared list and the loader included, has touched the two blocks', left)
    r.stuck = 0
    r.enumerate()
    h = R.pattern(40000, 3)
    x, y = r.quick(h, 'AGAIN'), q.sysex(h, 'AGAIN')
    same('found anew: the fast way again', r, q, [x, y])


def ways(stuck):
    out = {}
    for name, at in WAYS.items():
        r = new(fast=False)
        r.uc.mem_write(CTRL1, struct.pack('>3I', 0x00CC00CC, 0x00CC00CC, 0x00CC00CC))
        r.stuck = stuck
        out[name] = r.way_out(at)
    return out


def leave():
    r = new()
    r.swap(2)
    r.tick(302)
    r.enumerate()
    check('there and back: the connection goes with endpoints 1 to 3 off', len(r.left) >= 1 and not any(map(any, r.left)) and r.modes == ['again', 'again'], [r.left, r.modes])
    check('the OS\'s own ways out of a mode come back', all(ways(0).values()), ways(0))
    check('and with a controller that never lets go', all(ways(0xF000F).values()), ways(0xF000F))


def anywhere():
    bad, runs = [], 0
    for seed in range(12):
        rnd = random.Random(seed)
        f = [R.pattern(rnd.randrange(30000, 80000), seed + i) for i in range(2)]
        r, q = new(), new(fast=False)
        for i, x in enumerate(f):
            r.head(x, 'S%d' % i)
            r.slice = rnd.randrange(3000, 90000)
            r.usb_blocks(x)
            stop = rnd.randrange(200) if rnd.random() < .5 else None
            k = 0
            while r.blocks(0)['state'] == RUN or r.busy():
                r.run()
                k += 1
                if k == stop:
                    r.blocks(2)
                    r.host = None
                if k % 7 == 0:
                    r.tick()
            r.host = None
            r.slice = 0
            r.pieces(x)
            y, z = r.end(), q.sysex(x, 'S%d' % i)
            runs += 1
            if y or not isinstance(z, int):
                bad.append((seed, i, y, z))
        d = differ(r.cf.card, q.cf.card)
        if d:
            bad.append((seed, d[:4]))
    check('%d samples, the tasks stopped anywhere, half of them with a STOP somewhere' % runs, not bad, bad[:2])


def cut(part):
    f, g = R.pattern(2 * 32768 + 900, 1), R.pattern(40000, 2)
    start = {}
    if part == 2:
        r = new()
        r.quick(g, 'FIRST')
        start = dict(r.cf.card)
    r = new(dict(start))
    r.wlog.clear()
    base = dict(r.cf.card)
    n = r.quick(f, 'LONG')
    log, r.wlog = r.wlog, None
    known, bad, cuts, some = {len(f): f, len(g): g}, [], 0, set()
    for k in range(len(log) + 1):
        size = len(log[k][1]) // 512 if k < len(log) else 0
        for torn in sorted({0, 1, size // 2, size - 1} & set(range(size))) or [0]:
            c = dict(base)
            for s, b in log[:k]:
                for i in range(len(b) // 512):
                    c[s + i] = b[512 * i:512 * i + 512]
            for i in range(torn):
                c[log[k][0] + i] = log[k][1][512 * i:512 * i + 512]
            r.cf.card = c
            r.dsp = R.FastDsp()
            r.boot()
            r.up()
            r.settle()
            names = sorted(e['name'] for e in r.tables()[0].values())
            some.add(tuple(names))
            x, cuts = SU.state_of(r, {}, known), cuts + 1
            if x or names not in (['FIRST'] * (part - 1), ['FIRST'] * (part - 1) + ['LONG']):
                bad.append((k, torn, names, x))
    check('a cut at every write, whole and torn', isinstance(n, int) and not bad and len(some) == 2, dict(cuts=cuts, writes=len(log), left=sorted(some), bad=bad[:2]))


def without():
    r = R.Rig(dsp=R.FastDsp())
    r.boot()
    r.up()
    f = R.pattern(20000, 3)
    n = r.put(f, 'BY SYSEX')
    r.assign((3, n))
    r.settle()
    asked = [r.ask(c, b) for c, b in ((USB, bytes([0, 0, 0, 0])), (USB, bytes([1, 18, 0, 180])), (BLOCKS, bytes(8)), (46, bytes(4)))]
    check('the mod is not in this build', 'xf_busy' not in r.cf.mp and 'fast-usb:event' not in r.cf.mp)
    check('44 and 45 are answered as a message that nobody knows', all(a == asked[3] for a in asked), asked)
    check('a sample by SysEx is whole', isinstance(n, int) and r.holds(3, f), n)
    global Rig
    Rig = machine()
    a, b = ways(0), ways(0xF000F)
    check('without the mod, the OS\'s ways out of a mode come back, but not one with a controller that never lets go', all(a.values()) and not any(b.values()), [a, b])


def main():
    if len(sys.argv) > 1:
        global R, SU, Rig
        import shared_unit as SU
        import sme_rig as R
        SU.R = R
        Rig = machine()
        for c in sys.argv[1:]:
            (globals().get(c) or (lambda: cut(int(c[3:]))))()
        print('PASS' if not fails else 'FAIL: ' + ', '.join(fails))
        return 1 if fails else 0
    from concurrent.futures import ThreadPoolExecutor
    out, dk = os.path.join(ROOT, 'out', BUILD, 'unit'), os.path.join(ROOT, 'vendor/digikit')
    os.makedirs(out, exist_ok=True)

    def one(c):
        t = time.time()
        with open(os.path.join(out, 'fast-%s.log' % c), 'w') as f:
            try:
                rc = subprocess.run(['uv', 'run', 'python', os.path.abspath(__file__), c], cwd=dk, stdout=f, stderr=subprocess.STDOUT, timeout=1500).returncode
            except subprocess.TimeoutExpired:
                rc = 'timeout'
        return c, rc, time.time() - t
    ok = True
    with ThreadPoolExecutor(int(os.environ.get('JOBS', '4'))) as ex:
        for c, rc, t in ex.map(one, CASES):
            ok = ok and rc == 0
            print('%-9s %s %5.1f s' % (c, 'PASS' if rc == 0 else 'FAIL (out/%s/unit/fast-%s.log)' % (BUILD, c), t), flush=True)
    print('PASS' if ok else 'FAIL')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
