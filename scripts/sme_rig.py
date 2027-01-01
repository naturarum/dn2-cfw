#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The machine scripts/sme_unit.py and scripts/mu_unit.py test sample-store 1.3 on (notes/SMP16-library-format-and-design.md; 1.2 with
SM_UNIT_BUILD=SMGT SM_UNIT_DSP=RC8A): the mod's linked code in digikit's
ColdFire emulator, stand-ins for the kernel's calls, the +Drive and the link port, and a DSP: a fast one in Python that keeps the
link's protocol (smp_link.c, smp_eng.c), or the real image in sharcvm.

The loader is a task of its own here. A frame lets it run until it sleeps on a semaphore, has read or written the +Drive, or has
sent 512 words over the link; then the frame interrupt and the other tasks' calls run, wherever it stands. With slice_ it stops after
that many instructions instead, anywhere but with interrupts off (by unicorn's count: its timer stops leave registers wrong).
"""
import json
import os
import struct
import sys
import zlib

_R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('DT2_SYX', os.path.join(_R, 'out/SM2/SM2.syx'))
os.environ.setdefault('DT2_SECTIONS', os.path.join(_R, 'out/SM2/emu/sections'))
os.environ.setdefault('DIGIKIT', os.path.join(_R, 'vendor/digikit'))
os.environ.setdefault('SM_UNIT_BUILD', 'SMJT')
os.environ.setdefault('SM_UNIT_DSP', 'MS2A')
os.environ.setdefault('SMP_ENG_AT', '0x2e5ac0')
os.environ.setdefault('SMP_DIR1K', '1')
os.environ.setdefault('SMP_CYCLE', '1')      # RC8A on
MULTI = os.environ['SM_UNIT_BUILD'].startswith(('SMH', 'SMJ', 'FB1', 'FU1', 'MT1', 'WT', 'AL1'))        # 1.3: multi-samples, slots 1025 to 1151
if os.environ['SM_UNIT_DSP'] == 'MS2A':
    os.environ.setdefault('SMP_MULTI', '1')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import sm2_unit as U  # noqa: E402
import verify_smp4 as V4  # noqa: E402
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE  # noqa: E402
from unicorn import m68k_const as K  # noqa: E402

S, S2, ROOT = U.S, U.S2, U.ROOT
S.POOL = V4.POOL
M = 0xffffffff
FS_WRITE, LOCK, UNLOCK = 0x4012ee4c, 0x40001608, 0x4000172a
TASK_CREATE, TASK_RESUME, SEM_INIT, SEM_TAKE, SEM_GIVE = 0x400012c8, 0x40001314, 0x40001398, 0x400013a6, 0x4000148c
USB_LOCK, USB_UNLOCK, USB_PUT = 0x40004668, 0x40004678, 0x40004734
RG, REGION = 0x8c000000, 0x46800000
SLOTS_N, PROTO = (1152, 11) if MULTI else (1024, 10)
S4, S5, DATA5, CARD_END = 0x7c0000, 0x888000, 0x8c0000, 0x2e1a000
SUPER, JA, JB, FOLD, ACT, LIST, MARK, INDEX, EXTRA = (S5 + x for x in (0, 0x10, 0x90, 0x200, 0x240, 0x248, 0x2a0, 0x400, 0x1000))
OS_SLOT, OS_NAME, PROJECT_UP, OS_WORK, OS_KIT = 0x405ce899, 0x4121997c, 0x446488d0, 0x405ce96c, 0x800052a0
HELLO, WRITE, STATUS, CLEAR, LOAD, OUTLINE, PUT, END, ABORT, REMOVE, RENAME = 1, 3, 5, 6, 13, 17, 18, 19, 20, 21, 22
LIB, FOLDERS, SLOTS, SLOT, ASSIGN, SWAP, FILE, MKDIR, RENDIR, RMDIR, MVDIR, READ = range(32, 44)
REGS = [getattr(K, 'UC_M68K_REG_%s%d' % (c, i)) for c in 'DA' for i in range(8)] + [K.UC_M68K_REG_PC, K.UC_M68K_REG_SR]
STEPS = ('idle', 'waiting', 'loading', 'checking', 'directory', 'saving')
STATES = ('empty', 'waiting', 'loading', 'loaded', 'bad', 'missing', 'noroom')


def n_of(bank, slot):
    return 128 * 'ABCDEFGH'.index(bank) + slot


def word(n):
    return (n & 127) << 8 | n >> 7


def direct(num):
    return num >> 7 << 8 | 0x80 | num & 127


def ext(frames):
    return 2 * frames + 511 & ~511


def pattern(n, k):
    return [((i * (7919 + 2 * k)) % 40001) - 20000 for i in range(n)]


def pcm(frames):
    return struct.pack('<%dh' % len(frames), *frames)


def sum16(frames):
    return sum(x & 0xffff for x in frames) & M


def ident(frames):
    return zlib.crc32(pcm(frames))


def f32bits(x):
    return struct.unpack('>I', struct.pack('>f', x))[0]


def outline_of(frames):
    out = bytearray()
    n = len(frames)
    for c in range(128):
        seg = frames[c * n // 128:max(c * n // 128 + 1, (c + 1) * n // 128)]
        out += struct.pack('bb', max(-127, min(seg) * 127 // 32768), min(127, max(seg) * 127 // 32767))
    return bytes(out)


class FastDsp:
    """the DSP's side of the link, and its memory as a dict of 4 KB pages"""

    def __init__(self):
        self.pages, self.seq, self.frames, self.sum, self.refused = {}, 0, 0, 0, 0
        self.lp = None
        self.verify = None
        self.mute = self.lose = self.heads = False
        self.log = []

    def write(self, off, b):
        i = 0
        while i < len(b):
            a = off + i
            k = min(4096 - (a & 4095), len(b) - i)
            self.pages.setdefault(a >> 12, bytearray(4096))[a & 4095:(a & 4095) + k] = b[i:i + k]
            i += k

    def read(self, off, n):
        p = b''.join(bytes(self.pages.get(q, b'')) or bytes(4096) for q in range(off >> 12, (off + n + 4095 >> 12) + 1))
        return p[off & 4095:(off & 4095) + n]

    def rd32(self, off):
        return struct.unpack('<I', self.read(off, 4))[0]

    def lp_word(self, b):
        if self.lp and self.lp[1] < self.lp[2]:
            self.write(self.lp[0] + 4 * self.lp[1], b)
            self.lp[1] += len(b) // 4

    lp_bytes = lp_word

    def block(self, t):
        if self.verify:
            off, left, acc = self.verify
            k = min(left, 4096)
            w = struct.unpack('<%dH' % (2 * k), self.read(off, 4 * k))
            acc += sum(w)
            self.verify = (off + 4 * k, left - k, acc) if left > k else None
            if not self.verify:
                self.sum = self.sum + acc & M
                self.frames += 1
        if t[0] == 0xD5A1 and ~sum(t[:29]) & 0xffff == t[29] and t[1] != self.seq and not self.lose:
            self.seq = t[1]
            idx, n, cnt = t[2] | t[28] << 16, t[3], t[6] | t[7] << 16
            if n == 0:
                self.log.append(('cmd', t[4], idx, cnt))
                if t[4] == 1:
                    self.write(0, bytes(4))
                    self.frames = self.sum = 0
                    self.verify = self.lp = None
                elif t[4] == 4:
                    self.lp = [4 * idx, 0, cnt]
                    self.sum = self.sum + 0x4E4F504C & M
                    self.frames += 1
                elif t[4] == 5:
                    self.lp = None
                    self.sum = self.sum + 0x46504C00 & M
                    self.frames += 1
                elif t[4] == 6:
                    self.verify = (4 * idx, cnt, 0)
            elif n & 0x8000:
                v = (self.lp[2] - self.lp[1] if self.lp else 0) if idx == 0x30FFF034 else self.rd32(idx - V4.POOL)
                self.sum = self.sum + v & M
                self.frames += 1
            else:
                w = [t[4 + 2 * i] | t[5 + 2 * i] << 16 for i in range(n)]
                self.log.append(('words', idx, n, tuple(w)))
                self.write(4 * idx, struct.pack('<%dI' % n, *w))
                self.sum = self.sum + idx + sum(w) & M
                self.frames += 1
        if self.mute:
            return [0, 0, 0, 0]
        r = [0xD5A4 | self.seq << 16, self.frames, self.sum, self.refused]
        if self.heads:                                   # two playing voices' positions, as smp_voice.h packs them
            self.turn = (getattr(self, 'turn', 0) + 2) % 16
            for v in (self.turn, self.turn + 1):
                w = v << 28 | 0x0123456 + v
                r += [w, v << 28 | ((w ^ w >> 8 ^ w >> 16 ^ w >> 24) & 0xff) << 20 | 0x4321]
        return r


class RealDsp(U.DSP):
    """the engine (SM_UNIT_DSP) in sharcvm; the link port's DMA writes from the last LP on's word index"""

    def __init__(self, bytes_=0x400000):
        super().__init__()
        S.map_big(self.d.vm, [V4.POOL], size=bytes_)
        self.lp, self.last = None, 0
        self.sym = {k: int(v, 16) for k, v in self.info['symbols'].items()}

    def read(self, off, n):
        return bytes(self.d.vm.read(V4.POOL + off, n))

    def rd32(self, off):
        return self.d.vm.rd32(V4.POOL + off)

    def lp_word(self, b):
        if self.lp:
            self.d.vm.write(V4.POOL + self.lp[0] + 4 * self.lp[1], b)
            self.lp[1] += len(b) // 4

    lp_bytes = lp_word

    def block(self, t):
        if t[0] == 0xD5A1 and t[3] == 0 and t[4] == 4 and t[1] != self.last:
            self.last = t[1]
            self.lp = [4 * (t[2] | t[28] << 16), 0]
        return super().block(t)


class Rig:
    def __init__(self, card=None, dsp=None, slice_=0, link=False):
        self.cf = U.CF(card=card)
        self.uc = uc = self.cf.uc
        self.cf.call = self.call
        self.dsp, self.slice = dsp, slice_
        have = [(a, b) for a, b, _ in uc.mem_regions()]
        for a in range(REGION, REGION + 0x1000000, 0x100000):
            if not any(x <= a <= y for x, y in have):
                uc.mem_map(a, 0x100000)
        if not any(x <= RG <= y for x, y in have):
            uc.mem_map(RG, 0x1000)
        for a, f in ((TASK_CREATE, self._create), (TASK_RESUME, None), (SEM_INIT, self._sem_init), (SEM_TAKE, self._take),
                     (SEM_GIVE, self._give), (FS_WRITE, self._fs), (LOCK, self._lock), (UNLOCK, self._lock), (USB_LOCK, self._usb), (USB_UNLOCK, self._usb), (USB_PUT, self._usb)):
            uc.mem_write(a, b'\x4e\x71\x4e\x75' if a == SEM_TAKE else b'\x4e\x75')
            if f:
                uc.hook_add(UC_HOOK_CODE, f, begin=a, end=a)
        uc.hook_add(UC_HOOK_CODE, self._taken, begin=SEM_TAKE + 2, end=SEM_TAKE + 2)
        uc.hook_add(UC_HOOK_CODE, self._count, begin=U.CARD_WRITE, end=U.CARD_WRITE)
        for a in (U.CARD_READ, U.CARD_WRITE):       # the stand-ins return through a second instruction, where the loader may stop
            uc.mem_write(a, b'\x4e\x71\x4e\x75')
            uc.hook_add(UC_HOOK_CODE, self._pause, begin=a + 2, end=a + 2)
        uc.hook_add(UC_HOOK_CODE, self._read_fail, begin=U.CARD_READ, end=U.CARD_READ)
        self.read_fail, self.fs_ret, self.fs_log, self.fs_cut, self.locks = None, 0, [], None, 0      # read_fail: sector -> true, that read fails
        self.link = link                    # the store's own byte-by-byte code; else sms_feed() hands its buffer over whole
        uc.hook_add(UC_HOOK_CODE, self._feed, begin=self.cf.mp['sms_feed'], end=self.cf.mp['sms_feed'])
        z = self.cf.mp.get('zero32') or self.cf.mp.get('sample-store:zero32')
        if z:
            uc.hook_add(UC_HOOK_CODE, self._zero, begin=z, end=z)
        uc.hook_add(UC_HOOK_MEM_WRITE, self._w, begin=RG + 2, end=RG + 3)
        uc.hook_add(UC_HOOK_MEM_READ, self._r, begin=RG + 2, end=RG + 3)
        lay = json.load(open(U.MAP.replace('.map.json', '.json')))['link']['layout']
        self.bss = (lay['bss'][0], lay['bss'][1] - lay['bss'][0])
        self.cut_at, self.writes, self.wlog = None, 0, None      # wlog: a list keeps every write (sector, bytes)
        self.ready = True
        self.fresh = True
        self.project(-1, b'NEW PROJECT', kit=None)
        uc.mem_write(0x4461c6b0, struct.pack('>I', CARD_END))

    # --- the kernel ---
    def _create(self, uc, addr, size, data):
        _, entry, prio, stack, n = self.cf._args(5)
        self.created += 1
        self.prio = prio
        sp = stack + n - 8
        uc.mem_write(sp, struct.pack('>I', U.SENT))
        self.ctx = {r: 0 for r in REGS}
        self.ctx[K.UC_M68K_REG_A7], self.ctx[K.UC_M68K_REG_PC], self.ctx[K.UC_M68K_REG_SR] = sp, entry, 0x2000

    def _sem_init(self, uc, addr, size, data):
        sem, n = self.cf._args(2)
        self.sem[sem] = n

    def _give(self, uc, addr, size, data):
        sem, = self.cf._args(1)
        self.sem[sem] = self.sem.get(sem, 0) + 1

    def _take(self, uc, addr, size, data):
        if not self.in_task:
            raise RuntimeError('a semaphore waited for outside the loader')
        sem, = self.cf._args(1)
        if self.took:                       # stopped between this hook and the return: taken already
            return
        if self.sem.get(sem, 0):            # counted here: digikit lets every wait on the kernel's own words succeed
            self.sem[sem] -= 1
            self.took = True
        else:
            self.blocked = sem
            uc.emu_stop()

    def _taken(self, uc, addr, size, data):
        self.took = False

    # --- the +Drive, the USB output, the link port ---
    def _count(self, uc, addr, size, data):
        self.writes += 1
        if self.wlog is not None:
            sector, n, buf = self.cf._args(3)
            self.wlog.append((sector, bytes(uc.mem_read(buf, n)) + bytes(-n % 512)))
        if self.cut_at is not None and self.writes >= self.cut_at:
            self.cf.card_fail = True

    def _pause(self, uc, addr, size, data):
        if self.in_task and not self.slice and not self.paused:
            self.paused = True
            self.pause_at = addr
            uc.emu_stop()

    def _usb(self, uc, addr, size, data):
        if addr != USB_PUT:
            self.locked = addr == USB_LOCK
            return
        n, ptr = self.cf._args(2)
        if not self.locked or n > 144:
            raise RuntimeError('a USB write without its lock, or too long')
        self.usb += bytes(uc.mem_read(ptr, n))
        if self.usb[-1] == 0xF7:
            self.cf.sent.append((self.usb, 2))
            self.usb = b''

    def _feed(self, uc, addr, size, data):
        if self.link or not self.ready:
            return
        buf, n = self.cf._args(2)
        if self.dsp:
            self.dsp.lp_bytes(bytes(uc.mem_read(buf, n)))
        sp = uc.reg_read(K.UC_M68K_REG_A7)
        uc.reg_write(K.UC_M68K_REG_D0, 0)
        uc.reg_write(K.UC_M68K_REG_A7, sp + 4)
        uc.reg_write(K.UC_M68K_REG_PC, self.cf.rd32(sp))

    def _zero(self, uc, addr, size, data):
        """a large area cleared at once: a store costs the emulator 40 us. Small ones run as they are"""
        at, n = self.cf._args(2)
        if n < 4096:
            return
        uc.mem_write(at, bytes(4 * n))
        sp = uc.reg_read(K.UC_M68K_REG_A7)
        uc.reg_write(K.UC_M68K_REG_A7, sp + 4)
        uc.reg_write(K.UC_M68K_REG_PC, self.cf.rd32(sp))

    def _read_fail(self, uc, addr, size, data):
        if self.read_fail and self.read_fail(self.cf._args(1)[0]):
            uc.reg_write(K.UC_M68K_REG_D0, M)

    def _lock(self, uc, addr, size, data):
        if self.cf._args(1)[0] == 0x1234 + 0x1e030:      # the file system's; the drawing code has others
            self.locks += 1 if addr == LOCK else -1

    def _fs(self, uc, addr, size, data):
        """the OS's "write into a project's file": (fs, buffer, slot, sector in the file, bytes)"""
        _, buf, slot, sec, n = self.cf._args(5)
        assert self.locks == 1 or slot == 128
        self.fs_log.append((slot, sec, n))
        if not self.fs_ret and (self.fs_cut is None or len(self.fs_log) <= self.fs_cut):       # fs_cut: the power goes after so many
            b, at = bytes(uc.mem_read(buf, n)), (0x50000 if slot == 128 else 0x58000 + 0x8000 * slot) + sec
            for i in range(n // 512):
                self.cf.card[at + i] = b[512 * i:512 * i + 512]
        uc.reg_write(K.UC_M68K_REG_D0, self.fs_ret)

    def _w(self, uc, access, addr, size, value, data):
        clk = value >> 7 & 1
        if self.clk and not clk:
            self.latch.append(value >> 8 & 0xff)
            if len(self.latch) == 4:
                if self.dsp:
                    self.dsp.lp_word(bytes(self.latch))
                self.latch.clear()
                self.words += 1
                if not self.words & 511:
                    uc.emu_stop()
        self.clk = clk

    def _r(self, uc, access, addr, size, value, data):
        uc.mem_write(RG + 2, struct.pack('>H', self.clk << 7 | (1 if self.ready else 0)))
        if not self.ready:                  # time goes on while it waits
            fc = self.cf.mp['frame_count']
            uc.mem_write(fc, struct.pack('>I', self.cf.rd32(fc) + 1 & M))

    # --- the machine ---
    def call(self, name, *args):
        """one of the mod's routines, as the OS calls it. Without an instruction count: it makes unicorn ten times slower"""
        uc, sp = self.uc, self.cf.sp0 - 4 * (len(args) + 1)
        uc.mem_write(sp, struct.pack('>%dI' % (len(args) + 1), U.SENT, *[a & M for a in args]))
        uc.reg_write(K.UC_M68K_REG_A7, sp)
        uc.emu_start(self.cf.mp[name], U.SENT)
        if uc.reg_read(K.UC_M68K_REG_A7) != sp + 4 or uc.reg_read(K.UC_M68K_REG_PC) != U.SENT:
            raise RuntimeError('%s did not come back: at %s' % (name, self.sym(uc.reg_read(K.UC_M68K_REG_PC))))
        return uc.reg_read(K.UC_M68K_REG_D0)

    def sym(self, pc):
        n = max(((v, k) for k, v in self.cf.mp.items() if v <= pc), default=(0, '?'))
        return '%s+%#x' % (n[1], pc - n[0])

    def project(self, slot, name, kit=None):
        """what the OS says of its project: the slot, the name, the kit that plays (a list of (type, SAMP) for 16 tracks)"""
        self.uc.mem_write(PROJECT_UP, struct.pack('>I', 1))
        self.uc.mem_write(OS_SLOT, struct.pack('b', slot))
        self.uc.mem_write(OS_NAME, name[:16].ljust(16, b'\0'))
        at = REGION + 0xf00000
        if kit is not None:
            self.uc.mem_write(at, bytes(0x5d71))
            for i, (t, w) in enumerate(kit):
                self.uc.mem_write(at + 0x34 + 0x48b * i + 0xde, bytes([t]))
                self.uc.mem_write(at + 0x34 + 0x48b * i + 0x4c, struct.pack('>H', w))
        self.uc.mem_write(OS_KIT, struct.pack('>I', at if kit is not None else 0))

    def boot(self, status=0):
        """power-on: the mod's memory as the loader leaves it, then the init task's hook"""
        uc = self.uc
        uc.mem_write(self.bss[0], bytes(self.bss[1]))
        uc.mem_write(REGION, bytes(0x900000 if not self.fresh else 1))
        uc.mem_write(REGION + 0x900000, bytes(0x200000 if not self.fresh else 1))
        self.fresh = False
        self.in_task, self.blocked, self.ctx, self.created = False, None, None, 0
        self.words, self.sem, self.took = 0, {}, False
        self.usb, self.locked, self.clk, self.latch = b'', 0, 0, bytearray()
        self.pipe = [None, None]
        self.cf.set_reply([0, 0, 0, 0])
        for i in range(30):
            uc.mem_write(U.TAIL0 + 4 * i, b'\0\0')
        for a in (0x4058f210, 0x4058f224):  # not inside a SysEx message, nothing queued
            uc.mem_write(a, bytes(4))
        self.cf.call('smps_card_ready', status)
        return self

    def task(self, count):
        """a slice of the loader; -> False when it sleeps"""
        uc = self.uc
        if self.ctx is None:
            return False
        if self.blocked is not None:
            if not self.sem.get(self.blocked, 0):
                return False
            self.blocked = None
        for r, v in self.ctx.items():
            uc.reg_write(r, v)
        self.in_task, self.paused, self.pause_at = True, False, None
        pc = self.ctx[K.UC_M68K_REG_PC]
        if pc in (U.CARD_READ + 2, U.CARD_WRITE + 2):
            self.paused = True              # it stopped here before: go on
        while True:
            uc.emu_start(pc, U.SENT, count=count)
            pc = self.pause_at or uc.reg_read(K.UC_M68K_REG_PC)
            if self.blocked is not None or not uc.reg_read(K.UC_M68K_REG_SR) & 0x700:
                break
            count = 40                      # not while interrupts are off
        self.in_task = False
        self.ctx = {r: uc.reg_read(r) for r in REGS}
        self.ctx[K.UC_M68K_REG_PC] = pc
        if self.blocked is not None:
            self.ctx[K.UC_M68K_REG_PC] = SEM_TAKE
        uc.reg_write(K.UC_M68K_REG_SR, 0x2000)
        return self.blocked is None

    def frame(self):
        self.cf.call('smps_frame', 0xa80, U.TX_BUF)
        t = self.cf.tail()
        ans = self.dsp.block(t) if self.dsp else [0, 0, 0, 0]
        self.pipe.append(ans)
        self.cf.set_reply(self.pipe.pop(0) or [0, 0, 0, 0])
        if t[0] == 0xD5A1:
            for i in range(30):
                self.uc.mem_write(U.TAIL0 + 4 * i, b'\0\0')

    def idle(self):
        mp = self.cf.mp
        return self.blocked == mp['ld_sem'] and not self.sem.get(mp['ld_sem'], 0)

    def run(self, frames=1):
        for _ in range(frames):
            self.frame()
            self.task(self.slice)

    def settle(self, limit=30000, first=0):
        """frames until the loader has nothing to do; -> how many"""
        for f in range(limit):
            self.run()
            if f >= first and self.idle():
                return f + 1
        raise RuntimeError('the loader does not come to rest: %s' % self.state())

    def named(self):
        """until the store knows which slot the OS's project is in (act_hold): the power may be cut then, and the list is still this project's"""
        while 'act_until' in self.cf.mp and self.v('act_until'):
            self.run(64)
        self.settle()

    def up(self, limit=30000):
        """from boot() until the library is read, the project known and everything loaded"""
        for f in range(limit):
            self.run()
            if self.idle() and self.v('id_seen'):
                return f + 1
        raise RuntimeError('not up: %s' % self.state())

    def v(self, name, i=0):
        return self.cf.rd32(self.cf.mp[name] + 4 * i)

    # --- messages ---
    def ask(self, cmd, body=b'', source=2):
        msg = bytes([0xF0, 0x7D, 0x44, 0x57, 0x53, cmd]) + U.pack7(body) + b'\xF7'
        self.uc.mem_write(U.SCR, msg)
        self.cf.sent.clear()
        self.cf.call('smps_sysex', U.SCR, len(msg), source)
        if not self.cf.sent:
            return None
        r = self.cf.sent[-1][0]
        assert r[:5] == bytes([0xF0, 0x7D, 0x44, 0x57, 0x53]) and r[-1] == 0xF7 and all(x < 0x80 for x in r[1:-1]) and r[5] == cmd | 0x40
        return r[6], U.unpack7(r[7:-1])

    def state(self, cmd=STATUS, body=b''):
        st, b = self.ask(cmd, body)
        if len(b) < 68:
            return dict(status=st)
        w = lambda o: struct.unpack('>I', b[o:o + 4])[0]
        h = lambda o: struct.unpack('>H', b[o:o + 2])[0]
        r = dict(status=st, version=b[0], flags=b[1], step=STEPS[b[2]], card=struct.unpack('b', b[3:4])[0], rev_lib=w(4), rev_list=w(8),
                 free=w(12), sectors=w(16), samples=h(20), folders=h(22), have=w(24), done=w(28), total=w(32), need=w(36), pool=w(40),
                 slot=struct.unpack('>h', b[44:46])[0], used=h(46), name=b[48:64].rstrip(b'\0').decode(), gen=w(64))
        if len(b) >= 70:
            r['num'] = h(68)
        return r

    def put(self, frames, name='S', folder=0, rate=1.0, kind=1, beats=0, piece=6144, sum_add=0, settle=True, outline=None, id_xor=0, hz=None):
        """a sample into the library; -> its number, or the failing answer"""
        r = self.state(PUT, struct.pack('>HHIIII', kind, folder, len(frames), f32bits(rate), sum16(frames) + sum_add & M, int(48000 * rate) if hz is None else hz)
                       + name.encode().ljust(24, b'\0') + struct.pack('>H', beats) + (outline or outline_of(frames)) + struct.pack('>I', ident(frames) ^ id_xor))
        if r['status']:
            return r
        num = r['num']
        if len(frames) > 15000 and not sum_add and not id_xor:         # a store costs the emulator 40 us: a long sample goes onto the +Drive by hand
            f = ('open', 'busy', 'finish', 'num', 'have', 'sum', 'crc', 'off', 'bytes', 'psum', 'pcrc', 'unit', 'units')
            at = self.cf.mp.get('put') or self.cf.mp['sample-store:put']
            d = pcm(frames).ljust(ext(len(frames)), b'\0')
            sector = DATA5 + 16 * self.cf.rd32(at + 4 * f.index('unit'))
            for i in range(len(d) // 512):
                self.cf.card[sector + i] = d[512 * i:512 * i + 512]
            self.uc.mem_write(at + 16, struct.pack('>III', 2 * len(frames), sum16(frames), ident(frames) ^ M))
            piece = 1 << 30
        for o in range(0, len(frames) if piece != 1 << 30 else 0, piece):
            w = frames[o:o + piece]
            for _ in range(200):
                s = self.state(WRITE, struct.pack('>I', o) + struct.pack('>%dH' % len(w), *[x & 0xffff for x in w]))
                if s['status'] != 5:
                    break
                self.run()
            if s['status']:
                return s
            while self.state()['flags'] & 2:
                self.run()
        s = self.state(END)
        if s['status']:
            return s
        if settle:
            self.settle()
        return num

    def assign(self, *pairs):
        r = self.state(ASSIGN, b''.join(struct.pack('>HH', n, num) for n, num in pairs))
        return r['status']

    def lib(self):
        """the whole library through LIB: {number: dict}"""
        out, first = {}, 1
        while first:
            st, b = self.ask(LIB, struct.pack('>HB', first, 14))
            assert st == 0
            first = struct.unpack('>H', b[:2])[0]
            for i in range(b[2]):
                e = b[3 + 60 * i:63 + 60 * i]
                num, kind, folder, sector, fr, rate, sm = struct.unpack('>HHHIIII', e[:22])
                hz, birth, beats, ident_ = struct.unpack('>IIHI', e[46:60])
                out[num] = dict(kind=kind, folder=folder, sector=sector, frames=fr, rate=rate, sum=sm, name=e[22:46].rstrip(b'\0').decode(),
                                hz=hz, birth=birth, beats=beats, id=ident_)
        return out

    def folders(self):
        out, first = {}, 1
        while first:
            st, b = self.ask(FOLDERS, struct.pack('>H', first))
            first = struct.unpack('>H', b[:2])[0]
            for i in range(b[2]):
                e = b[3 + 28 * i:31 + 28 * i]
                out[struct.unpack('>H', e[:2])[0]] = (struct.unpack('>H', e[2:4])[0], e[4:].rstrip(b'\0').decode())
        return out

    def slots(self):
        """{n: (number, state)} of the used slots"""
        out = {}
        for first in range(0, SLOTS_N, 128):
            st, b = self.ask(SLOTS, struct.pack('>HB', first, 128))
            assert st == 0 and len(b) == 514 and struct.unpack('>H', b[:2])[0] == first
            b = b[2:]
            for i in range(128):
                num, s, u = struct.unpack('>HBB', b[4 * i:4 * i + 4])
                if u:
                    out[first + i] = (num, STATES[s])
        return out

    def tables(self):
        """what LIB, FOLDERS and SLOTS would say, from the tables in RAM (quicker): (library, folders, slots)"""
        rd = lambda a, n: bytes(self.uc.mem_read(REGION + a, n))
        ix, fo, li, vi = rd(0x100000, 64 * 16256), rd(0x50000, 32 * 512), rd(0x40000, 32 * SLOTS_N), rd(0x4a000, 16 * SLOTS_N)
        lib, folders, sl = {}, {}, {}
        for num in range(1, 16256):
            e = ix[64 * num:64 * num + 64]
            if e[0] or e[1]:
                kind, folder, sector, fr, rate, sm = struct.unpack('>HHIIII', e[:20])
                assert struct.unpack('>I', e[60:])[0] == zlib.crc32(e[:60]), 'entry %d' % num
                hz, birth, beats, _, ident_ = struct.unpack('>IIHHI', e[44:60])
                lib[num] = dict(kind=kind, folder=folder, sector=sector, frames=fr, rate=rate, sum=sm, name=e[20:44].rstrip(b'\0').decode(), hz=hz, birth=birth, beats=beats, id=ident_)
        for f in range(1, 512):
            if fo[32 * f + 1]:
                folders[f] = (struct.unpack('>H', fo[32 * f + 2:32 * f + 4])[0], fo[32 * f + 4:32 * f + 28].rstrip(b'\0').decode())
        for n in range(1, SLOTS_N):
            if li[32 * n + 3] & 1:
                sl[n] = (struct.unpack('>H', li[32 * n:32 * n + 2])[0], STATES[vi[16 * n + 10]])
        return lib, folders, sl

    def dir(self, n):
        """the DSP's own entry n: offset, frames, rate"""
        return struct.unpack('<IIf', self.dsp.read(8 + 16 * n, 12))

    def dir_ok(self):
        return self.dsp.read(0, 8) == b'DWS3' + struct.pack('<I', SLOTS_N)

    def holds(self, n, frames, rate=1.0):
        """the DSP has these frames at entry n"""
        off, fr, r = self.dir(n)
        return fr == len(frames) and off >= 0x10000 and abs(r - rate) < 1e-9 and self.dsp.read(off, 2 * len(frames)) == pcm(frames)


# --- the +Drive as a reader of its own sees it ---
def on_card(card, sector, n):
    return b''.join(card.get(sector + i, bytes(512)) for i in range(n))


def seal(b):
    return b[:508] + struct.pack('>I', zlib.crc32(b[:508]))


def cat06(samples, seq=7, copy=0):
    """a 0.6 library: {slot: (frames, offset, rate, name)} -> its sectors (notes/SMP10 2)"""
    c = bytearray(20480)
    c[0:12] = b'DWS4' + struct.pack('>II', 4, seq)
    card = {}
    for n, (fr, off, rate, name) in samples.items():
        c[64 + 48 * (n - 1):64 + 48 * n] = (struct.pack('>5I', 1, off, len(fr), f32bits(rate), sum16(fr)) + name.encode().ljust(16, b'\0')
                                            + struct.pack('>I', int(48000 * rate)) + bytes(8))
        c[4096 + 256 * (n - 1):4096 + 256 * n] = outline_of(fr)
        d = pcm(fr).ljust(ext(len(fr)), b'\0')
        for i in range(len(d) // 512):
            card[S4 + 128 + (off - 0x10000) // 512 + i] = d[512 * i:512 * i + 512]
    c[12:16] = struct.pack('>I', zlib.crc32(bytes(c)))
    for i in range(40):
        card[S4 + 48 * copy + i] = bytes(c[512 * i:512 * i + 512])
    return card
