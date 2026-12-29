#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""MSA (notes/MSM1-multi-sample-study.md): scripts/sma_unit.py for sample-store 1.1-ms1 (the library with multi-samples)
and the DSP MS1A: sma_unit.py's cases as they are but for what 1.1 changes on purpose (the version 9, slots up to 84),
then the multi-sample's own cases (the section "multi-samples" near the end). Default build MSAT (with SMP_TEST); MSA is
the public one.

  cd vendor/digikit
  DT2_SYX=../../out/SM2/SM2.syx DT2_SECTIONS=../../out/SM2/emu/sections uv run python ../../scripts/msa_unit.py

SM_UNIT_ONLY=multi runs the multi-sample cases, in a process of their own: the two halves together hold more emulators
than tools/sharcvm/memguard.py lets one process keep (2 GB), so a full check is the script run twice, without and with it.

sma_unit.py's own text follows.

SMA (notes/SMP10-sampler-library-design.md): sample-store 0.8's real code (digikit's emulator) against the real
SM8A DSP in sharcvm, with scripts/sm8_unit.py's stand-ins for the kernel calls and the +Drive. The link port's
stand-in writes each word where the DSP's DMA would: from the pool word index of the last LP on. The loader task's
body is run whenever the mod gave it a job.

  cd vendor/digikit
  DT2_SYX=../../out/SM2/SM2.syx DT2_SECTIONS=../../out/SM2/emu/sections uv run python ../../scripts/sma_unit.py

Cases: empty, put (three samples, one far into the pool), heads (SM9A: the voices' positions), play, dir, refuse, replace, rename, swap, remove,
writeerr, boot, badsum, guard, catalog (the newer copy damaged; both), move (apart; down over itself), cut (a move
cut after every possible +Drive write, then power-on), clear, nodsp, stall, knobs, prof, peek.
"""
import json
import os
import struct
import sys
import zlib

os.environ['SM_UNIT_BUILD'] = os.environ.get('SM_UNIT_BUILD', 'MSAT')
os.environ.setdefault('SM_UNIT_DSP', 'MS1A')
os.environ.setdefault('SMP_ENG_AT', '0x2e5ac0')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import sm8_unit as B  # noqa: E402
from unicorn import UC_HOOK_CODE  # noqa: E402

U, U5, V4, S = B.U, B.U5, B.V4, B.S
M = 0xffffffff
S0, CATB, MARK, DATA, DATA0, POOLB = 0x7C0000, 48, 96, 128, 0x10000, 0x19000000
POOL = V4.POOL
CAT_RAM, IMG = 0x46802000, 0x46800000
QF = ('active', 'start', 'pc', 'seq', 'frames', 'sum', 'base', 'seen_f', 'seen_s', 'same', 'ticks', 'timeouts', 'tries', 'task',
      'done', 'total', 'value', 'full', 'end', 't0', 'card_f', 'send_f')
LIBF = ('ready', 'seq', 'held', 'failed0', 'failed1', 'failed2', 'loaded0', 'loaded1', 'loaded2', 'dirok', 'resume', 'card', 'last',
        'why')
PUTF = ('open', 'slot', 'have', 'sum', 'busy', 'off', 'bytes', 'psum')
STEP = ('idle', 'waiting', 'loading', 'checking', 'directory', 'done', 'failed', 'held', 'moving', 'saving')
FAR = 0x18000000
USB_LOCK, USB_UNLOCK, USB_PUT = 0x40004668, 0x40004678, 0x40004734
FAKE_USB = True
ENG_NOTES = int(os.environ.get('SMP_ENG_AT', '0x2e5a00'), 0) + 8      # SmpEng's third word; the joined 0.6 DSP has it at 0x2e5ac0
PUBLIC = U.BUILD == 'MSA'                   # built without SMP_TEST: it must not answer the test commands


def sector_of(off):
    return S0 + DATA + ((off - DATA0) >> 9)


def ext(frames):
    return (2 * frames + 511) & ~511


class Rig(B.Rig):
    def __init__(self, card=None, dsp=None, far=()):
        super().__init__(card=card, dsp=dsp)
        self.lp_base, self.lp_n = POOL, 0
        self.cut_at = None                  # the +Drive stops taking writes after this many (a power cut)
        self.writes = 0
        self.cf.uc.hook_add(UC_HOOK_CODE, self._count, begin=U.CARD_WRITE, end=U.CARD_WRITE)
        self.usb, self.locked = b'', 0
        if FAKE_USB:                        # sample-store 1.0 writes to the USB output itself (scripts/smd_dump.py runs that
            for a in (USB_LOCK, USB_UNLOCK, USB_PUT):       # output's real code)
                self.cf.uc.mem_write(a, b'\x4e\x75')
                self.cf.uc.hook_add(UC_HOOK_CODE, self._usb, begin=a, end=a)
        self.cf.uc.mem_write(0x446488d0, struct.pack('>I', 1))      # MIDI out is up
        for a in (0x4058f210, 0x4058f224):                          # not inside a SysEx message, nothing queued
            self.cf.uc.mem_write(a, bytes(4))
        if dsp is not None and far:
            S.map_big(dsp.d.vm, [POOL + a for a in far], size=0x10000)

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

    def _count(self, uc, addr, size, data):
        self.writes += 1
        if self.cut_at is not None and self.writes >= self.cut_at:
            self.cf.card_fail = True

    def _w(self, uc, access, addr, size, value, data):
        clk = (value >> 7) & 1
        if self.clk and not clk:
            self.bytes.append((value >> 8) & 0xff)
            if len(self.bytes) % 4 == 0 and self.dsp is not None:
                self.dsp.d.vm.write(self.lp_base + 4 * self.lp_n, bytes(self.bytes[-4:]))
                self.lp_n += 1
        self.clk = clk

    def st(self, name, fields):
        v = struct.unpack('>%dI' % len(fields), bytes(self.uc.mem_read(self.cf.mp[name], 4 * len(fields))))
        return dict(zip(fields, v))

    def q(self):
        return self.st('q', QF)

    def lib(self):
        return self.st('lib', LIBF)

    def put(self):
        return self.st('put', PUTF)

    def job(self):
        return self.cf.rd32(self.cf.mp['ld'])

    def heads(self):
        return struct.unpack('>32I', bytes(self.uc.mem_read(0x46801080, 128)))

    def settle(self, limit=12000, answer=True):
        """frames until no plan runs and the task has nothing; the task run whenever it has a job"""
        pipe = [None, None]
        lpon = 0
        for f in range(limit):
            self.cf.call('smps_frame', 0xa80, U.TX_BUF)
            t = self.cf.tail()
            link = t[0] == 0xD5A1
            if link and t[3] == 0 and t[4] == 4 and t[1] != lpon:      # LP on: where the DMA writes from
                lpon = t[1]
                self.lp_base, self.lp_n = POOL + 4 * (t[2] | (t[28] << 16)), 0
            ans = self.dsp.block(t) if (self.dsp is not None and answer) else [0, 0, 0, 0]
            pipe.append(ans)
            self.cf.set_reply(pipe.pop(0) or [0, 0, 0, 0])
            if link:
                for i in range(30):
                    self.uc.mem_write(U.TAIL0 + 4 * i, b'\0\0')
            if self.job():
                self.run_task()
            if not self.q()['active'] and not self.job() and not self.put()['busy'] and f > 1:
                return f + 1
        return limit

    def ask(self, cmd, body=b''):
        r = U5.raw(self.cf, U5.ours(cmd, body))
        return (r[1], bytes(r[2])) if r else (None, b'')

    def state(self, cmd=5, body=b''):
        s, b = self.ask(cmd, body)
        if len(b) < 32:
            return dict(status=s, raw=b.hex())
        v = struct.unpack('>7I', b[4:32])
        return dict(status=s, version=b[0], flags=b[1], step=STEP[b[2]] if b[2] < len(STEP) else b[2],
                    card=struct.unpack('b', b[3:4])[0], room=v[0], seq=v[1], have=v[2], done=v[3], total=v[4],
                    failed=v[5] | (v[6] << 32) | (struct.unpack('>I', b[32:36])[0] << 64 if len(b) >= 36 else 0))

    def dsp_dir(self):
        w = struct.unpack('<514I', self.dsp.d.vm.read(POOL, 4 * 514))
        return w

    def dsp_entry(self, slot):
        w = self.dsp_dir()
        return w[2 + 8 * (slot - 1):2 + 8 * slot]

    def cat(self, which):
        return b''.join(self.cf.card.get(S0 + (CATB if which else 0) + i, bytes(512)) for i in range(40))

    def mark(self):
        m = self.cf.card.get(S0 + MARK, bytes(512))
        return dict(magic=m[:4], loading=struct.unpack('>I', m[4:8])[0], moving=struct.unpack('>I', m[8:12])[0],
                    done=struct.unpack('>I', m[28:32])[0])


def cat_ok(c):
    if c[:4] != b'DWS4' or struct.unpack('>I', c[4:8])[0] != 4:
        return None
    crc = struct.unpack('>I', c[12:16])[0]
    return struct.unpack('>I', c[8:12])[0] if zlib.crc32(c[:12] + bytes(4) + c[16:]) == crc else None


def entry(frames, off, rate=1.0, name='S', flags=1):
    data = struct.pack('<%dh' % len(frames), *frames)
    sm = sum(x & 0xffff for x in frames) & M
    nm = name.encode()[:16].ljust(16, b'\0')
    return (struct.pack('>IIII', flags, off, len(frames), struct.unpack('>I', struct.pack('>f', rate))[0])
            + struct.pack('>I', sm) + nm + struct.pack('>I', int(rate * 48000)) + bytes(8)), data


def outline_of(frames):
    out = bytearray()
    n = len(frames)
    for c in range(128):
        seg = frames[c * n // 128:max(c * n // 128 + 1, (c + 1) * n // 128)]
        out += struct.pack('bb', max(-127, min(seg) * 127 // 32768), min(127, max(seg) * 127 // 32767))
    return bytes(out)


def put_sample(rig, slot, frames, off, rate=1.0, name='S', piece=6144, sum_add=0):
    e, data = entry(frames, off, rate, name)
    if sum_add:
        e = e[:16] + struct.pack('>I', (struct.unpack('>I', e[16:20])[0] + sum_add) & M) + e[20:]
    log = [rig.state(18, bytes([slot]) + e + outline_of(frames))]
    rig.settle()
    if log[0]['status'] != 0:
        return log
    for o in range(0, len(frames), piece):
        w = frames[o:o + piece]
        st = rig.state(3, struct.pack('>I', o) + struct.pack('>%dH' % len(w), *[x & 0xffff for x in w]))
        log.append(st)
        rig.settle()
    log.append(rig.state(19))
    rig.settle()
    log.append(rig.state(5))
    return log


def model_pool(slot, frames, rate, name='S'):
    return V4.pool_bytes([([0] * 4, 1.0, 'D')] * (slot - 1) + [(frames, rate, name)])


def plays(rig, sym, slot, frames, rate=1.0, blocks=40):
    ref, _ = S.make(B.S2.REF)
    p = V4.play(rig.dsp.d, ref, sym, model_pool(slot, frames, rate), {13: (60 << 8, V4.K(samp=slot))}, blocks)
    return p['mismatches'] == 0 and p['peak'] > 0.05, dict(mismatches=p['mismatches'], peak=round(p['peak'], 4))


def pattern(n, k):
    return [((i * (7919 + 2 * k)) % 40001) - 20000 for i in range(n)]

# ---- multi-samples (notes/MSM1): sample-store 1.1's own cases ----
ZT, KMAP, MVOICE, STB = 0x46840000, 0x468a4000, 0x46801100, 0x46801000


def multi_zones():
    """verify_msm1's five zones, then two velocity layers, a round of three on one key, and two random halves"""
    import math
    import verify_msm1 as VM
    z = VM.test_zones()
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


def multi_entry(ext, off, name='MULTI', zones=0):
    words = struct.unpack('<%dH' % (len(ext) // 2), ext)
    nm = name.encode()[:16].ljust(16, b'\0')
    return (struct.pack('>IIII', 1, off, len(words), 0x3f800000) + struct.pack('>I', sum(words) & M) + nm
            + struct.pack('>I', zones) + bytes(8)), words


def put_multi(rig, slot, ext, off, name='MULTI', zones=0, piece=6144, extra=b''):
    e, words = multi_entry(ext, off, name, zones)
    log = [rig.state(18, bytes([slot]) + e + extra)]
    rig.settle()
    if log[0]['status'] != 0:
        return log
    for o in range(0, len(words), piece):
        w = words[o:o + piece]
        log.append(rig.state(3, struct.pack('>I', o) + struct.pack('>%dH' % len(w), *w)))
        rig.settle()
    log.append(rig.state(19))
    rig.settle()
    log.append(rig.state(5))
    return log


def voice_note(rig, v, key, vel=100, mult=1, play=4, strt=0.0, tune=64.0, lev=100.0, trig=True, mod=None, sound_note=0):
    """a note on voice v of type 6 as the frame handler leaves it, through the store's frame hook -> the row's 8 words"""
    uc, F = rig.cf.uc, U.TX_BUF
    uc.mem_write(F + 0x94 + 2 * v, struct.pack('>H', 6))
    uc.mem_write(F + 0x22, struct.pack('>H', (1 << v) if trig else 0))
    raw = {0: int(tune * 256), 1: play << 8, 2: 0x1234, 3: mult << 8, 4: int(strt * 256), 5: 0x777, 6: 0x55, 7: int(lev * 256)}
    for k, x in raw.items():
        i = 42 + 101 * v + k
        uc.mem_write(0x80003b12 + 0xca * v + 2 * (25 + k), struct.pack('>H', x))
        uc.mem_write(0x8000de60 + 4 * i, struct.pack('>I', x << 16))
        uc.mem_write(0x800068e4 + 2 * i, struct.pack('>H', (mod or {}).get(k, x)))
    uc.mem_write(0x8000dda0 + 4 * v, struct.pack('>I', key << 16))
    uc.mem_write(0x8000dd40 + 2 * v, struct.pack('>H', vel << 8))
    uc.mem_write(0x80007677 + 0x99 * v, struct.pack('b', sound_note))       # the sound's own transposition, in the voice's record
    rig.cf.call('smps_frame', 0xa80, F)
    row = struct.unpack('>8H', bytes(uc.mem_read(F + 0xda + 0x92 * v, 16)))
    uc.mem_write(F + 0x94 + 2 * v, struct.pack('>H', 0))
    uc.mem_write(F + 0x22, struct.pack('>H', 0))
    return row


def multi_cases(check, sym_of):
    import verify_msm1 as VM
    zones = multi_zones()
    ext = VM.extent(zones, 'TESTPACK')
    nz = len(zones)
    TOP = 0x18FE0000        # near the pool's top (the harness has its own memory at the very end: sm4_unit's last area;
                            # the pool's last byte is verify_msm1.py's case)
    MOFF = 0x20000
    A = pattern(9000, 1)
    rig = Rig(dsp=B.dsp_new(), far=(TOP,))
    cf, uc = rig.cf, rig.cf.uc
    sym = sym_of(rig.dsp)
    cf.call('smps_card_ready', 0)
    rig.settle(50)
    ref, _ = S.make('RC6A')
    stb = lambda: struct.unpack('>16I', bytes(uc.mem_read(STB, 64)))
    mv = lambda v: struct.unpack('>2I', bytes(uc.mem_read(MVOICE + 8 * v, 8)))
    on_card = lambda off, n: b''.join(cf.card.get(sector_of(off) + i, bytes(512)) for i in range(n // 512))

    # --- a sample in slot 2 and the multi-sample in slot 65 ---
    ls = put_sample(rig, 2, A, DATA0, 1.0, 'ALPHA')
    lm = put_multi(rig, 65, ext, MOFF, 'TESTPACK', nz)
    d65 = rig.ask(16, bytes([65, 1]))
    cat = rig.cat(0) if (cat_ok(rig.cat(0)) or 0) > (cat_ok(rig.cat(1)) or 0) else rig.cat(1)
    e65, _ = multi_entry(ext, MOFF, 'TESTPACK', nz)
    head = 64 + 32 * nz
    zt = bytes(uc.mem_read(ZT, head))
    km = struct.unpack('>128H', bytes(uc.mem_read(KMAP, 256)))
    want_km = []
    for k in range(128):
        hit = [i for i, z in enumerate(zones) if z.get('lo', 0) <= k <= z.get('hi', 127)]
        want_km.append(hit[0] if hit else 0xffff)
    zm = rig.ask(25, bytes([65, 0, 0, 64]))
    zm2 = rig.ask(25, bytes([65, 0, 8, 4]))
    zm_ok = (zm[0] == 0 and len(zm[1]) == 258 and zm[1][:2] == struct.pack('>H', nz)
             and zm[1][2:2 + 4 * nz] == b''.join(ext[64 + 32 * i:68 + 32 * i] for i in range(nz)) and zm[1][2 + 4 * nz:] == bytes(4 * (64 - nz))
             and zm2 == (0, struct.pack('>H', nz) + b''.join(ext[64 + 32 * i:68 + 32 * i] for i in range(8, nz)) + bytes(4 * (12 - nz)))
             and rig.ask(25, bytes([66, 0, 0, 8]))[0] == 7 and rig.ask(25, bytes([2, 0, 0, 8]))[0] == 1
             and rig.ask(25, bytes([65, 0, 0, 65]))[0] == 1 and rig.ask(25, bytes([65, 0, 0]))[0] == 1)
    st = stb()
    lib = rig.lib()
    check('multi: put', zm_ok and all(x['status'] == 0 for x in ls + lm) and lm[-1]['step'] == 'done' and lm[-1]['failed'] == 0
          and on_card(MOFF, len(ext)) == ext and rig.dsp.d.vm.read(POOL + MOFF, len(ext)) == ext
          and d65 == (0, e65) and cat[3136:3184] == e65 and cat[4096:] == rig.cat(0)[4096:] and len(cat) == 20480
          and zt == ext[:head] and list(km) == want_km and st[7] == 1 and st[15] == 1 and st[14] == 0 and lib['loaded2'] == 1
          and rig.dsp_dir()[0] == 0x32535744 and rig.dsp_entry(2)[:2] == (DATA0, len(A)),
          dict(pieces=len(lm) - 3, last=lm[-1], on_card=on_card(MOFF, len(ext)) == ext, entry_at_3136=cat[3136:3184] == e65,
               header_in_ram=zt == ext[:head], key_map=list(km) == want_km, zones_over_usb=zm_ok, flags=dict(read=st[7], loaded=st[15], failed=st[14])))

    # --- the choice: key, velocity, round robin, random; what the row says ---
    base = MOFF >> 2
    rows = {}

    def chosen(key, vel=100, **kw):
        r = voice_note(rig, 5, key, vel, **kw)
        return (r[3] if (r[2] | r[5] << 16) == base else None), r

    exp = [(30, 100, 0, 3), (50, 100, 1, 3), (65, 100, 2, 2), (72, 100, 3, 3), (80, 20, 4, 3), (80, 63, 4, 3), (80, 64, 5, 3),
           (80, 127, 5, 3), (0, 1, 0, 3), (47, 0, 0, 3), (48, 127, 1, 3)]
    got = []
    for key, vel, z, mode in exp:
        zz, r = chosen(key, vel)
        got.append((key, vel, zz, r[1] >> 8))
    key_ok = got == exp
    forced = [chosen(65, play=p)[1][1] >> 8 for p in (0, 1, 2, 3)] == [0, 1, 2, 3]
    rr = [chosen(84)[0] for _ in range(7)]
    rnd = [chosen(100)[0] for _ in range(400)]
    r1 = voice_note(rig, 5, 65, 100, tune=70.5, strt=33.25, lev=90.0)
    passed = (r1[0], r1[4], r1[6], r1[7]) == (int(70.5 * 256), int(33.25 * 256), 0, 90 << 8)
    r2 = voice_note(rig, 5, 30, 100, trig=False)                   # no trigger: the choice stays the last note's
    kept = (r2[2], r2[3], r2[5]) == (r1[2], r1[3], r1[5])
    m5 = mv(5)
    r3 = voice_note(rig, 5, 65, 100, mod={0: 80 << 8, 3: 0})       # stock's modulation moves TUNE, and MULT to "off"
    modded = r3[0] == 80 << 8 and (r3[2], r3[5]) == (0, 0)
    off_ = [voice_note(rig, 5, 65, 100, mult=m) for m in (0, 2, 20, 21)]
    silent = all((r[2], r[5]) == (0, 0) for r in off_)
    # the sound's own transposition moves the note that sounds, so the zone is that note's (stock adds it before the glide)
    moved = [chosen(60, sound_note=12)[0], chosen(72, sound_note=-12)[0], chosen(30, sound_note=-60)[0], chosen(100, 100, sound_note=60)[0] in (9, 10),
             chosen(84, sound_note=-4)[0], chosen(80, 100, sound_note=4)[0] in (6, 7, 8)]
    other = bytes(uc.mem_read(U.TX_BUF + 0xda + 0x92 * 6, 16))     # another voice's row is not touched
    check('multi: choice', key_ok and forced and rr == [6, 7, 8, 6, 7, 8, 6] and set(rnd) == {9, 10}
          and 120 < rnd.count(9) < 280 and passed and kept and m5 == (1 | 2 << 8 | 65 << 24, base) and modded and silent
          and moved == [3, 2, 0, True, 5, True] and other == bytes(16),
          dict(key_and_velocity=key_ok, got=got[:4], play_forced=forced, round_robin=rr, random=dict(zone9=rnd.count(9), zone10=rnd.count(10)),
               knobs_passed=passed, kept_without_trigger=kept, with_the_sounds_transposition=moved, voice_record=[hex(x) for x in m5], modulated=modded,
               off_or_empty_slot_silent=silent))

    # --- the row the store wrote, played by the DSP: bit for bit the model ---
    def sounds(rig_, key, vel, mem, note=None, blocks=40, **kw):
        row = voice_note(rig_, 5, key, vel, **kw)
        k = dict(enumerate(row))
        p = VM.play(rig_.dsp.d, ref, sym, {13: (6, (key << 8) if note is None else note, k, VM.Model(mem))}, blocks)
        return p['mismatches'] == 0 and p['peak'] > 0.02, dict(zone=row[3], mismatches=p['mismatches'], peak=p['peak'])

    mem = {MOFF: ext}
    snd = {name: sounds(rig, key, vel, mem, **kw) for name, key, vel, kw in (
        ('zone0', 40, 100, {}), ('loop_auto', 64, 100, {}), ('loop_forced_once', 64, 100, dict(play=3)),
        ('fixed_pitch', 72, 100, {}), ('soft_layer', 80, 30, {}), ('loud_layer', 80, 110, {}), ('round_robin', 84, 100, {}),
        ('start_at_a_third', 40, 100, dict(strt=40.0)), ('reverse', 50, 100, dict(play=0)))}
    glide = sounds(rig, 64, 100, mem, note=(52 << 8) + 128)      # the pitch is the frame's note (a glide), the zone the key's
    check('multi: play', all(x[0] for x in snd.values()) and glide[0] and glide[1]['zone'] == 2,
          dict({k: x[1] for k, x in snd.items()}, glide=glide[1]))

    # --- refusals: nothing changes ---
    before = (rig.cat(0), rig.cat(1), rig.lib()['seq'])
    e66, _ = multi_entry(ext, 0x40000, 'X', nz)
    r_outline = rig.ask(18, bytes([66]) + e66 + bytes(256))[0]     # a multi-sample has no outline
    r_slot = rig.ask(18, bytes([85]) + e66)[0]
    r_short = rig.ask(18, bytes([66]) + multi_entry(ext[:64], 0x40000)[0])[0]
    r_over = rig.ask(18, bytes([66]) + multi_entry(ext, MOFF + 512)[0])[0]
    r_over2 = rig.ask(18, bytes([5]) + entry(A, MOFF + 1024, 1.0, 'S')[0] + bytes(256))[0]     # a sample over the multi-sample
    r_swap = rig.ask(23, bytes([2, 65]))[0], rig.ask(23, bytes([65, 2]))[0]
    r_ol = rig.ask(17, bytes([65]))[0]
    r_mv = rig.ask(24, bytes([65]) + struct.pack('>I', DATA0 + 512))[0]        # over the sample
    rig.settle(10)
    after = (rig.cat(0), rig.cat(1), rig.lib()['seq'])
    check('multi: refuse', (r_outline, r_slot, r_short, r_over, r_over2, r_swap, r_ol, r_mv) == (1, 1, 1, 6, 6, (1, 1), 1, 6)
          and before == after and rig.state()['flags'] == 0,
          dict(with_outline=r_outline, slot_85=r_slot, too_short=r_short, over_itself=r_over, sample_over_it=r_over2,
               swap_with_a_sample=r_swap, outline_asked=r_ol, move_over_a_sample=r_mv, catalog_unchanged=before == after))

    # --- a header that makes no sense: loaded and checked as bytes, never played ---
    bad = bytearray(VM.extent(zones[:2], 'BADMAGIC'))
    bad[1] ^= 0x20
    lb = put_multi(rig, 66, bytes(bad), 0x30000, 'BADMAGIC', 2)
    past = bytearray(VM.extent(zones[:2], 'PASTEND'))
    struct.pack_into('<I', past, 64 + 32 + 8, 5000)                # zone 1 says it has more frames than the extent holds
    lp = put_multi(rig, 67, bytes(past), 0x34000, 'PASTEND', 2)
    order = bytearray(VM.extent([zones[1], zones[0]], 'ORDER'))    # zones not in rising order of their low key
    lo_ = put_multi(rig, 68, bytes(order), 0x38000, 'ORDER', 2)
    wild = []                                                      # a level, a rate or a tracking that is no number, or out of range
    places = (0x16000, 0x18000, 0x1a000, 0x1c000, 0x1e000, 0x2a000, 0x2c000)      # free in the piece of pool the harness's DSP has
    for j, (word, value) in enumerate(((20, float('nan')), (20, 17.0), (12, 0.0), (12, float('inf')), (28, float('nan')), (28, -17.0))):
        e = bytearray(VM.extent(zones[:2], 'WILD%d' % j))
        struct.pack_into('<f', e, 64 + 32 + word, value)
        wild.append(put_multi(rig, 69 + j, bytes(e), places[j], 'WILD%d' % j, 2))
    fine = bytearray(VM.extent(zones[:2], 'EDGES'))                # the ranges' own ends are read
    struct.pack_into('<3f', fine, 64 + 12, 65536.0, 0.0, 16.0)
    struct.pack_into('<f', fine, 64 + 28, -16.0)
    lf = put_multi(rig, 75, bytes(fine), places[6], 'EDGES', 2)
    st = stb()
    rows_ = [voice_note(rig, 5, 40, 100, mult=m) for m in (2, 3, 4, 5, 6, 7, 8, 9, 10)]
    check('multi: bad header', all(x[-1]['step'] == 'done' and x[-1]['failed'] == 0 for x in [lb, lp, lo_, lf] + wild) and st[15] == 0x7ff
          and st[7] == (1 | 1 << 10) and all((r[2], r[5]) == (0, 0) for r in rows_) and chosen(40)[0] == 0
          and rig.ask(25, bytes([69, 0, 0, 8]))[0] == 7,
          dict(loaded=hex(st[15]), readable=hex(st[7]), never_named_to_the_dsp=all((r[2], r[5]) == (0, 0) for r in rows_)))
    for m in (66, 67, 68, 69, 70, 71, 72, 73, 74, 75):
        rig.ask(21, bytes([m]))
        rig.settle()

    # --- the most a note's start can cost in the frame interrupt: every voice starts a note whose zone is the last one tried ---
    deep = [dict(lo=0, hi=127, vlo=0, vhi=0, frames=[0, 0, 0, 0]) for _ in range(63)] + [dict(lo=0, hi=127, vlo=1, vhi=127, frames=zones[0]['frames'])]
    put_multi(rig, 66, VM.extent(deep, 'DEEP'), 0x30000, 'DEEP', 64)
    count = [0]
    hook = uc.hook_add(UC_HOOK_CODE, lambda u, a, sz, d: count.__setitem__(0, count[0] + 1))

    def frame16(typ, trig):
        F = U.TX_BUF
        for v in range(16):
            uc.mem_write(F + 0x94 + 2 * v, struct.pack('>H', typ))
            uc.mem_write(0x80003b12 + 0xca * v + 2 * 28, struct.pack('>H', 2 << 8))
            i = 42 + 101 * v + 3
            uc.mem_write(0x8000de60 + 4 * i, struct.pack('>I', 2 << 24))
            uc.mem_write(0x800068e4 + 2 * i, struct.pack('>H', 2 << 8))
            uc.mem_write(0x8000dda0 + 4 * v, struct.pack('>I', (40 + 3 * v) << 16))
            uc.mem_write(0x8000dd40 + 2 * v, struct.pack('>H', 100 << 8))
            uc.mem_write(0x80007677 + 0x99 * v, b'\0')
        uc.mem_write(F + 0x22, struct.pack('>H', 0xffff if trig else 0))
        count[0] = 0
        cf.call('smps_frame', 0xa80, F)
        n = count[0]
        zs = [struct.unpack('>H', bytes(uc.mem_read(F + 0xda + 0x92 * v + 6, 2)))[0] for v in range(16)]
        for v in range(16):
            uc.mem_write(F + 0x94 + 2 * v, struct.pack('>H', 0))
        uc.mem_write(F + 0x22, struct.pack('>H', 0))
        return n, zs

    idle, _ = frame16(0, False)
    held, _ = frame16(6, False)
    worst, zs = frame16(6, True)
    samp, _ = frame16(5, True)
    uc.hook_del(hook)
    check('multi: the frame interrupt at its worst', zs == [63] * 16 and worst - idle < 40000,
          dict(no_sample_voice=idle, sixteen_sampler_voices=samp, sixteen_multi_voices_sounding=held,
               sixteen_multi_notes_each_trying_64_zones=worst, a_note_at_its_worst=(worst - held) // 16))
    rig.ask(21, bytes([66]))
    rig.settle()

    # --- rename, move (to the pool's top), swap, remove ---
    seq0 = rig.lib()['seq']
    rn = rig.state(22, bytes([65]) + b'GRAND'.ljust(16, b'\0'))
    rig.settle()
    named = rig.ask(16, bytes([65, 1]))[1][20:36] == b'GRAND'.ljust(16, b'\0') and chosen(40)[0] == 0
    mvv = rig.state(24, bytes([65]) + struct.pack('>I', TOP))
    rig.settle()
    base = TOP >> 2
    at_top = (struct.unpack('>I', rig.ask(16, bytes([65, 1]))[1][4:8])[0] == TOP and on_card(TOP, len(ext)) == ext
              and rig.dsp.d.vm.read(POOL + TOP, len(ext)) == ext and stb()[7] & 1 and stb()[15] & 1)
    top_plays = sounds(rig, 64, 100, {TOP: ext})
    sw = rig.state(23, bytes([65, 70]))
    rig.settle()
    st = stb()
    swapped = (rig.ask(16, bytes([65, 1]))[1] == bytes(48) and rig.ask(16, bytes([70, 1]))[1][20:25] == b'GRAND'
               and st[15] == 1 << 5 and st[7] == 1 << 5 and (lambda r: (r[2], r[5]) == (0, 0))(voice_note(rig, 5, 64, 100, mult=1))
               and bytes(uc.mem_read(ZT + 0x5000 * 5, head)) == ext[:head])
    sw_plays = sounds(rig, 64, 100, {TOP: ext}, mult=6)
    rm = rig.state(21, bytes([70]))
    rig.settle()
    st = stb()
    gone = (rig.ask(16, bytes([70, 1]))[1] == bytes(48) and st[15] == 0 and st[7] == 0
            and (lambda r: (r[2], r[5]) == (0, 0))(voice_note(rig, 5, 64, 100, mult=6)) and plays(rig, sym, 2, A)[0])
    check('multi: rename, move, swap, remove', rn['status'] == 0 and named and mvv['status'] == 0 and at_top and top_plays[0]
          and sw['status'] == 0 and swapped and sw_plays[0] and rm['status'] == 0 and gone and rig.lib()['seq'] == seq0 + 4,
          dict(renamed=named, at_the_pools_top=at_top, plays_there=top_plays[1], swapped=swapped, plays_from_slot_70=sw_plays[1],
               removed=gone, commits=rig.lib()['seq'] - seq0))

    # --- power-on with a sample, two multi-samples (one at the pool's top) and one whose sound is damaged ---
    put_multi(rig, 65, ext, MOFF, 'TESTPACK', nz)
    put_multi(rig, 84, ext, TOP, 'LAST', nz)
    small = VM.extent(zones[:3], 'HURT')
    put_multi(rig, 72, small, 0x30000, 'HURT', 3)
    card = dict(cf.card)
    hurt = sector_of(0x30000) + 2
    card[hurt] = bytes([card[hurt][0] ^ 1]) + card[hurt][1:]
    r2 = Rig(card=card, dsp=B.dsp_new(), far=(TOP,))
    r2.cf.call('smps_card_ready', 0)
    n2 = r2.settle()
    s2 = r2.state()
    st2 = struct.unpack('>16I', bytes(r2.cf.uc.mem_read(STB, 64)))
    sym2 = sym_of(r2.dsp)
    p65 = (lambda row: VM.play(r2.dsp.d, ref, sym2, {13: (6, 64 << 8, dict(enumerate(row)), VM.Model({MOFF: ext}))}, 30))(
        voice_note(r2, 5, 64, 100, mult=1))
    p84 = (lambda row: VM.play(r2.dsp.d, ref, sym2, {13: (6, 40 << 8, dict(enumerate(row)), VM.Model({TOP: ext}))}, 30))(
        voice_note(r2, 5, 40, 100, mult=20))
    hurt_row = voice_note(r2, 5, 40, 100, mult=8)
    check('multi: power-on', s2['step'] == 'done' and s2['failed'] == 1 << 71 and st2[15] == (1 | 1 << 19) and st2[7] == (1 | 1 << 7 | 1 << 19)
          and st2[14] == 1 << 7 and st2[12] == 2 and p65['mismatches'] == 0 and p65['peak'] > 0.02 and p84['mismatches'] == 0
          and p84['peak'] > 0.02 and (hurt_row[2], hurt_row[5]) == (0, 0) and plays(r2, sym2, 2, A)[0] and r2.mark()['loading'] == 0,
          dict(frames=n2, step=s2['step'], failed=hex(s2['failed']), loaded=hex(st2[15]), samples_loaded=hex(st2[12]),
               slot65=dict(mismatches=p65['mismatches'], peak=round(p65['peak'], 4)),
               slot84=dict(mismatches=p84['mismatches'], peak=round(p84['peak'], 4)), damaged_one_left_out=(hurt_row[2], hurt_row[5]) == (0, 0)))

    # --- clear: nothing left of either kind ---
    cl = r2.state(6, b'CLR')
    r2.settle()
    st2 = struct.unpack('>16I', bytes(r2.cf.uc.mem_read(STB, 64)))
    check('multi: clear', cl['status'] == 0 and r2.ask(16, bytes([65, 1]))[1] == bytes(48) and r2.ask(16, bytes([84, 1]))[1] == bytes(48)
          and st2[15] == 0 and st2[7] == 0 and (lambda r: (r[2], r[5]) == (0, 0))(voice_note(r2, 5, 64, 100, mult=1)),
          dict(empty=r2.ask(16, bytes([65, 1]))[1] == bytes(48)))



def main():
    res, ok = {}, True

    def check(name, cond, row):
        nonlocal ok
        ok = ok and bool(cond)
        res[name] = dict(row, ok=bool(cond))
        print(('ok   ' if cond else 'FAIL ') + name, json.dumps(row, default=str)[:520], flush=True)

    def finish():
        res['verdict'] = 'PASS' if ok else 'FAIL'
        print(res['verdict'])
        json.dump(res, open(os.path.join(B.ROOT, 'out', U.BUILD, 'msa_unit.json'), 'w'), indent=1, default=str)
        return ok

    A, Bs, C = pattern(9000, 1), pattern(5001, 2), pattern(7000, 3)
    offA, offB, offC = DATA0, DATA0 + ext(len(A)), FAR
    dsp = B.dsp_new()
    rig = Rig(dsp=dsp, far=(FAR,))
    cf = rig.cf
    sym = {k: int(v, 16) for k, v in dsp.info['symbols'].items()}
    cf.call('smps_card_ready', 0)
    rig.settle(50)

    # what was built: no instruction that reads through (aN)+ and forms its destination from the same aN (GCC 16.2
    # wrote one for a copy between two known addresses; the ColdFire uses the aN already moved on)
    import re
    import subprocess
    import tempfile
    lo = min(v for v in cf.mp.values() if 0x47e00000 <= v < 0x47f00000)
    hi = max(v for v in cf.mp.values() if 0x47e00000 <= v < 0x47f00000) + 0x400
    with tempfile.NamedTemporaryFile(suffix='.bin') as tf:
        tf.write(bytes(cf.uc.mem_read(lo, hi - lo)))
        tf.flush()
        dis = subprocess.run(['m68k-elf-objdump', '-D', '-b', 'binary', '-m', 'm68k:5407', '--adjust-vma=%#x' % lo, tf.name],
                             capture_output=True, text=True).stdout
    # the parameter rows are a table, not code (eight rows of 0x54 bytes: pointers and numbers)
    rows = cf.mp.get('smp_rows', 0)
    # nor are the lists the linker builds from the mods' contributions, pointers up to the .bss (ev_..., param_rows)
    links = (min((v for k, v in cf.mp.items() if k.startswith('ev_') or k == 'param_rows'), default=0), cf.mp.get('__bss_start', 0))
    sus = []
    for line in dis.splitlines():
        m = re.search(r'\t(move[bwl]?|add[bwl]?|sub[bwl]?|or[bwl]?|and[bwl]?)\s+%a(\d)@\+,(.*)', line)
        if m and ('%a' + m.group(2)) in m.group(3):
            at = int(line.split(':')[0], 16)
            if not rows <= at < rows + 8 * 0x54 and not links[0] <= at < links[1]:
                sus.append(line.strip())
    check('codegen', len(dis) > 10000 and not sus, dict(bytes=hi - lo, lines=len(dis.splitlines()), suspicious=sus[:4]))
    if os.environ.get('SM_UNIT_ONLY') == 'codegen':
        return finish()
    sym_of = lambda dsp_: {k: int(v, 16) for k, v in dsp_.info['symbols'].items()}
    if os.environ.get('SM_UNIT_ONLY') == 'multi':
        multi_cases(check, sym_of)
        return finish()

    h = rig.state(1)
    d0 = rig.ask(16, bytes([1, 8]))
    check('empty', h['version'] == 9 and h['flags'] == 0 and h['step'] == 'idle' and h['seq'] == 0
          and h['room'] == POOLB - DATA0 and d0[0] == 0 and d0[1] == bytes(384) and rig.calls.count('create') == 1,
          dict(state=h, dir_bytes=len(d0[1])))

    # --- put: three samples; the third far into the pool ---
    la = put_sample(rig, 3, A, offA, 1.0, 'ALPHA')
    writes_a = [x for x in la[1:-2]]
    lb = put_sample(rig, 1, Bs, offB, 0.5, 'BETA')
    lc = put_sample(rig, 64, C, offC, 1.0, 'GAMMA')
    on_card = lambda fr, off: b''.join(cf.card.get(sector_of(off) + i, bytes(512)) for i in range(ext(len(fr)) // 512))
    want = lambda fr: struct.pack('<%dh' % len(fr), *fr).ljust(ext(len(fr)), b'\0')
    in_dsp = lambda fr, off: rig.dsp.d.vm.read(POOL + off, ext(len(fr)))
    seqs = (cat_ok(rig.cat(0)), cat_ok(rig.cat(1)))
    good = (all(x['status'] == 0 for x in la + lb + lc) and all(x['flags'] & 2 for x in writes_a)
            and la[0]['flags'] & 1 and la[-1]['step'] == 'done' and la[-1]['flags'] == 0
            and all(on_card(f, o) == want(f) and in_dsp(f, o) == want(f) for f, o in ((A, offA), (Bs, offB), (C, offC))))
    w = rig.dsp_dir()
    check('put', good and w[0] == 0x32535744 and w[1] == 64 and rig.dsp_entry(3)[:2] == (offA, len(A))
          and rig.dsp_entry(1)[:2] == (offB, len(Bs)) and rig.dsp_entry(64)[:2] == (offC, len(C))
          and rig.dsp_entry(2) == (0,) * 8 and sorted(x for x in seqs if x) == [2, 3] and rig.lib()['seq'] == 3,
          dict(pieces_a=len(writes_a), last=la[-1], card_and_dsp_equal=good, catalog_seqs=seqs,
               entry3=rig.dsp_entry(3)[:2], entry64=[hex(x) for x in rig.dsp_entry(64)[:2]]))

    # --- 0.9: the voices' positions (SM9A and later): the DSP's 32 reply bytes through the store's frame hook ---
    if 'smp_eng_heads_pc' in sym or os.environ['SM_UNIT_DSP'] not in ('SM8A',):
        fr0 = bytes(dsp.d.frame)
        wrong, live, torn = [], 0, None
        reply = lambda: b''.join(struct.pack('>HH', x & 0xffff, x >> 16)
                                 for x in struct.unpack('<8I', dsp.d.vm.read(B.S2.REPLY[0], 32)))
        eng = lambda v: struct.unpack('<8I', dsp.d.vm.read(V4.ENG_AT + V4.EV0 + V4.EV * v, 32))
        last = {}
        for b in range(48):
            V4.set_voice(dsp.d.frame, 13, 60 << 8, V4.K(samp=3), b == 0)
            V4.set_voice(dsp.d.frame, 6, 60 << 8, V4.K(samp=64, play=1, strt=10.0, length=60.0, loop=30.0), b == 0)
            dsp.block([0] * 30)
            rep = reply()
            if b == 40:                     # a pair read while it was written: the old one stays
                pair = struct.unpack('>H', rep[18:20])[0] >> 12
                torn = (pair, rig.heads()[2 * pair:2 * pair + 2])
                rep = rep[:16] + struct.pack('>H', struct.unpack('>H', rep[16:18])[0] ^ 0x0100) + rep[18:]
            cf.uc.mem_write(U.REPLY, rep)
            cf.call('smps_frame', 0xa80, U.TX_BUF)
            h = rig.heads()
            if b == 40:
                torn = torn + (h[2 * torn[0]:2 * torn[0] + 2],)
                continue
            for i in (0, 1):
                v = (struct.unpack('>H', rep[18 + 8 * i:20 + 8 * i])[0]) >> 12
                e = eng(v)
                said = (v << 28 | (0x8000000 | e[2] >> 1 if e[0] else 0))
                sec = (e[4] - POOL) >> 9 if e[0] else 0
                if h[2 * v] != said or h[2 * v + 1] & 0xfffff != sec:
                    wrong.append((b, v, hex(h[2 * v]), hex(said)))
                live += bool(e[0])
                if e[0]:
                    last[v] = sec << 9
        dsp.d.frame[:] = fr0
        cf.uc.mem_write(U.REPLY, bytes(32))
        cf.call('smps_frame', 0xa80, U.TX_BUF)
        check('heads', not wrong and live >= 8 and last == {13: offA, 6: offC} and torn[1] == torn[2] and not any(rig.heads()),
              dict(pairs_live=live, wrong=wrong[:3], samples={k: hex(v) for k, v in last.items()}, torn_pair_kept=torn[1] == torn[2],
                   cleared_without_a_dsp=not any(rig.heads())))

    pa, ra = plays(rig, sym, 3, A)
    pb, rb = plays(rig, sym, 1, Bs, 0.5)
    pc, rc = plays(rig, sym, 64, C)
    check('play', pa and pb and pc, dict(slot3=ra, slot1=rb, slot64_at_384MB=rc))

    s, d = rig.ask(16, bytes([1, 8]))
    s2, d64 = rig.ask(16, bytes([64, 1]))
    s3, o3 = rig.ask(17, bytes([3]))
    ea, _ = entry(A, offA, 1.0, 'ALPHA')
    check('dir', s == 0 and len(d) == 384 and d[96:144] == ea and d[48:96] == bytes(48) and s2 == 0
          and d64[4:12] == struct.pack('>II', offC, len(C)) and d64[20:25] == b'GAMMA' and o3 == outline_of(A)
          and rig.ask(16, bytes([80, 8]))[0] == 1 and rig.ask(17, bytes([0]))[0] == 1 and rig.ask(17, bytes([65]))[0] == 1,
          dict(entry3_equal=d[96:144] == ea, outline_equal=o3 == outline_of(A)))

    # --- refusals: nothing changes ---
    before = (rig.cat(0), rig.cat(1), rig.lib()['seq'])
    eX, _ = entry(A, offA + 512, 1.0, 'X')              # over slot 3's and slot 1's data
    r_over = rig.ask(18, bytes([5]) + eX + bytes(256))[0]
    eY, _ = entry(A, 0x30000 + 100, 1.0, 'Y')
    r_align = rig.ask(18, bytes([5]) + eY + bytes(256))[0]
    eZ, _ = entry(A, POOLB - 512, 1.0, 'Z')
    r_end = rig.ask(18, bytes([5]) + eZ + bytes(256))[0]
    eS, _ = entry([1, 2], 0x30000, 1.0, 'SHORT')
    r_short = rig.ask(18, bytes([5]) + eS + bytes(256))[0]
    r_slot = rig.ask(18, bytes([85]) + ea + bytes(256))[0]
    r_noput = rig.ask(3, struct.pack('>I', 0) + bytes(512))[0]
    r_endno = rig.ask(19)[0]
    r_rm = rig.ask(21, bytes([7]))[0]
    r_clr = rig.ask(6, b'NO!')[0]
    eW, _ = entry(Bs, 0x30000, 1.0, 'W')
    rig.ask(18, bytes([7]) + eW + bytes(256))
    r_open = rig.ask(18, bytes([8]) + eW + bytes(256))[0]
    r_order = rig.ask(3, struct.pack('>I', 512) + bytes(512))[0]
    r_part = rig.ask(3, struct.pack('>I', 0) + bytes(200))[0]
    r_early = rig.ask(19)[0]
    r_rmopen = rig.ask(21, bytes([3]))[0]
    r_abort = rig.ask(20)[0]
    wsum = put_sample(rig, 7, Bs, 0x30000, 1.0, 'W', sum_add=1)
    r_abort2 = rig.ask(20)[0]
    rig.settle(10)
    after = (rig.cat(0), rig.cat(1), rig.lib()['seq'])
    check('refuse', (r_over, r_align, r_end, r_short, r_slot, r_noput, r_endno, r_rm, r_clr, r_open, r_order, r_part,
                     r_early, r_rmopen, r_abort) == (6, 1, 1, 1, 1, 1, 2, 7, 1, 5, 2, 1, 2, 5, 0)
          and wsum[-2]['status'] == 3 and r_abort2 == 0 and before == after and rig.state()['flags'] == 0
          and not rig.ask(16, bytes([7, 1]))[1][3],
          dict(overlap=r_over, misaligned=r_align, past_end=r_end, too_short=r_short, bad_slot=r_slot, write_no_put=r_noput,
               end_no_put=r_endno, remove_empty=r_rm, clear_word=r_clr, put_while_open=r_open, out_of_order=r_order,
               part_sector=r_part, end_early=r_early, remove_while_open=r_rmopen, wrong_sum=wsum[-2]['status'],
               catalog_unchanged=before == after))

    # --- a +Drive write error on a piece: not taken; sent again, taken ---
    D = pattern(3000, 4)
    eD, _ = entry(D, 0x30000, 1.0, 'DELTA')
    rig.ask(18, bytes([9]) + eD + outline_of(D))
    rig.settle()
    cf.card_fail = True
    piece = struct.pack('>I', 0) + struct.pack('>3000H', *[x & 0xffff for x in D])
    rig.ask(3, piece)
    rig.settle()
    cf.card_fail = False
    s1 = rig.state()
    rig.ask(3, piece)
    rig.settle()
    s2_ = rig.state()
    e1 = rig.state(19)
    rig.settle()
    s3_ = rig.state()
    check('writeerr', s1['have'] == 0 and s1['card'] != 0 and s2_['have'] == 6000 and s2_['card'] == 0 and e1['status'] == 0
          and s3_['step'] == 'done' and in_dsp(D, 0x30000) == want(D),
          dict(after_error=dict(have=s1['have'], card=s1['card']), after_again=s2_['have'], end=e1['status'], step=s3_['step']))

    # --- replace slot 3 with another sample elsewhere: the old one goes first ---
    E = pattern(4000, 5)
    eE, _ = entry(E, 0x38000, 1.0, 'EPSILON')
    r0 = rig.state(18, bytes([3]) + eE + outline_of(E))
    mid_flags = r0['flags']
    rig.settle()
    gone = rig.dsp_entry(3)[:2] == (0, 0) and rig.ask(16, bytes([3, 1]))[1] == bytes(48)
    for o in range(0, len(E), 6144):
        ww = E[o:o + 6144]
        rig.ask(3, struct.pack('>I', o) + struct.pack('>%dH' % len(ww), *[x & 0xffff for x in ww]))
        rig.settle()
    rig.ask(19)
    rig.settle()
    pe, re_ = plays(rig, sym, 3, E)
    check('replace', r0['status'] == 0 and mid_flags & 1 and gone and rig.dsp_entry(3)[:2] == (0x38000, len(E)) and pe
          and plays(rig, sym, 1, Bs, 0.5)[0],
          dict(old_entry_gone_first=gone, new_entry=[hex(x) for x in rig.dsp_entry(3)[:2]], play=re_))

    # --- rename, swap, remove ---
    seq0 = rig.lib()['seq']
    rn = rig.state(22, bytes([1]) + b'BETA TWO'.ljust(16, b'\0'))
    rig.settle()
    name_card = rig.ask(16, bytes([1, 1]))[1][20:36]
    name_dsp = struct.pack('<4I', *rig.dsp_entry(1)[4:8])
    sw = rig.state(23, bytes([1, 20]))
    rig.settle()
    moved = (rig.dsp_entry(1) == (0,) * 8 and rig.dsp_entry(20)[:2] == (offB, len(Bs))
             and rig.ask(16, bytes([20, 1]))[1][20:28] == b'BETA TWO' and rig.ask(17, bytes([20]))[1] == outline_of(Bs)
             and rig.ask(17, bytes([1]))[1] == bytes(256))
    p20, _ = plays(rig, sym, 20, Bs, 0.5)
    sw2 = rig.state(23, bytes([20, 64]))
    rig.settle()
    both = rig.dsp_entry(64)[:2] == (offB, len(Bs)) and rig.dsp_entry(20)[:2] == (offC, len(C))
    rm = rig.state(21, bytes([20]))
    rig.settle()
    removed = rig.dsp_entry(20) == (0,) * 8 and rig.ask(16, bytes([20, 1]))[1] == bytes(48)
    bad_swap = rig.ask(23, bytes([40, 41]))[0], rig.ask(23, bytes([5, 5]))[0]
    check('rename, swap, remove', rn['status'] == 0 and name_card == b'BETA TWO'.ljust(16, b'\0') and name_dsp == name_card
          and sw['status'] == 0 and moved and p20 and sw2['status'] == 0 and both and rm['status'] == 0 and removed
          and bad_swap == (7, 1) and rig.lib()['seq'] == seq0 + 4 and plays(rig, sym, 64, Bs, 0.5)[0],
          dict(renamed=name_card.rstrip(b'\0').decode(), to_empty_slot=moved, two_used=both, removed=removed,
               swap_two_empty=bad_swap[0], commits=rig.lib()['seq'] - seq0))

    # the library now: 3 EPSILON at 0x38000, 9 DELTA at 0x30000, 64 BETA TWO at offB; A's and C's data unused
    card = dict(cf.card)
    held_lib = {3: (E, 0x38000, 1.0), 9: (D, 0x30000, 1.0), 64: (Bs, offB, 0.5)}

    def boot(c, far=(), dsp_=True):
        r = Rig(card=dict(c), dsp=B.dsp_new() if dsp_ else None, far=far)
        r.cf.call('smps_card_ready', 0)
        return r

    # --- power-on: every sample loaded and checked ---
    r2 = boot(card)
    first = r2.state()
    marks = []
    orig = r2.run_task

    def watch():
        orig()
        marks.append(r2.mark()['loading'])
    r2.run_task = watch
    n2 = r2.settle()
    s2b = r2.state()
    sym2 = {k: int(v, 16) for k, v in r2.dsp.info['symbols'].items()}
    allp = all(plays(r2, sym2, sl, fr, rt)[0] for sl, (fr, off, rt) in held_lib.items())
    check('boot', first['flags'] & 4 and s2b['step'] == 'done' and s2b['flags'] == 0 and s2b['failed'] == 0 and allp
          and marks[0] == 1 and r2.mark()['loading'] == 0 and r2.dsp_entry(1) == (0,) * 8
          and all(r2.dsp_entry(sl)[:2] == (off, len(fr)) for sl, (fr, off, rt) in held_lib.items()),
          dict(frames=n2, state=s2b, mark_while_loading=marks[:1], mark_after=r2.mark()['loading'], all_play=allp,
               bytes_loaded=s2b['total']))

    # --- one sample's data damaged on the +Drive: it is left out, the others load ---
    c3 = dict(card)
    sec = sector_of(0x30000) + 2
    bb = bytearray(c3[sec])
    bb[100] ^= 0x5A
    c3[sec] = bytes(bb)
    r3 = boot(c3)
    r3.settle()
    s3b = r3.state()
    sym3 = {k: int(v, 16) for k, v in r3.dsp.info['symbols'].items()}
    check('badsum', s3b['step'] == 'done' and s3b['failed'] == 1 << 8 and r3.dsp_entry(9)[:2] == (0, 0)
          and struct.pack('<4I', *r3.dsp_entry(9)[4:8])[:5] == b'DELTA' and plays(r3, sym3, 3, E)[0]
          and plays(r3, sym3, 64, Bs, 0.5)[0],
          dict(step=s3b['step'], failed_slots=[i + 1 for i in range(64) if s3b['failed'] >> i & 1],
               entry9=r3.dsp_entry(9)[:2]))

    # --- the boot guard ---
    c4 = dict(card)
    mk = bytearray(512)
    mk[:4] = b'DWSM'
    mk[4:8] = struct.pack('>I', 1)
    c4[S0 + MARK] = bytes(mk)
    r4 = boot(c4)
    for _ in range(30):
        r4.cf.call('smps_frame', 0xa80, U.TX_BUF)
    s4 = r4.state()
    names4 = r4.ask(16, bytes([3, 1]))[1][20:27]
    sent4 = len(r4.bytes)
    l4 = r4.state(13, b'\x01')
    r4.settle()
    s4b = r4.state()
    check('guard', s4['step'] == 'held' and s4['flags'] & 8 and sent4 == 0 and names4 == b'EPSILON' and l4['status'] == 0
          and s4b['step'] == 'done' and not s4b['flags'] & 8 and r4.mark()['loading'] == 0
          and r4.dsp_entry(3)[:2] == (0x38000, len(E)),
          dict(at_power_on=s4['step'], sent_while_held=sent4, after_load=s4b['step']))

    # --- the catalog's two copies: the newer one damaged -> the one before; both -> an empty library ---
    newer = 0 if (cat_ok(rig.cat(0)) or 0) > (cat_ok(rig.cat(1)) or 0) else 1
    c5 = dict(card)
    sec5 = S0 + (CATB if newer else 0) + 3
    bb = bytearray(c5[sec5])
    bb[7] ^= 1
    c5[sec5] = bytes(bb)
    r5 = boot(c5, far=(FAR,))
    r5.settle()
    seq5 = r5.lib()['seq']
    had20 = r5.ask(16, bytes([20, 1]))[1][3] & 1            # before the last change (the remove), slot 20 was used
    c6 = dict(c5)
    sec6 = S0 + (0 if newer else CATB) + 5
    bb = bytearray(c6[sec6])
    bb[9] ^= 1
    c6[sec6] = bytes(bb)
    r6 = boot(c6, far=(FAR,))
    r6.settle(50)
    s6 = r6.state()
    check('catalog', seq5 == rig.lib()['seq'] - 1 and had20 == 1 and r5.state()['step'] == 'done' and s6['seq'] == 0
          and s6['step'] == 'idle' and len(r6.bytes) == 0,
          dict(newer_copy='B' if newer else 'A', seq_with_newer_damaged=seq5, seq_now=rig.lib()['seq'],
               slot20_back=bool(had20), both_damaged=dict(seq=s6['seq'], step=s6['step'])))

    # --- move: to a free place apart; then down over itself ---
    m1 = rig.state(24, bytes([3]) + struct.pack('>I', FAR + 0x4000))
    rig.settle()
    sm1 = rig.state()
    ok1 = (on_card(E, FAR + 0x4000) == want(E) and in_dsp(E, FAR + 0x4000) == want(E)
           and rig.dsp_entry(3)[:2] == (FAR + 0x4000, len(E)) and plays(rig, sym, 3, E)[0] and rig.mark()['moving'] == 0)
    m2 = rig.state(24, bytes([3]) + struct.pack('>I', FAR + 0x4000 - 1024))
    rig.settle()
    ok2 = (on_card(E, FAR + 0x3c00) == want(E) and in_dsp(E, FAR + 0x3c00) == want(E)
           and rig.dsp_entry(3)[:2] == (FAR + 0x3c00, len(E)) and plays(rig, sym, 3, E)[0])
    up = rig.ask(24, bytes([3]) + struct.pack('>I', FAR + 0x3c00 + 512))[0]
    over = rig.ask(24, bytes([3]) + struct.pack('>I', 0x30000))[0]
    same = rig.ask(24, bytes([3]) + struct.pack('>I', FAR + 0x3c00))[0]
    check('move', m1['status'] == 0 and sm1['step'] == 'done' and ok1 and m2['status'] == 0 and ok2
          and (up, over, same) == (6, 6, 0) and rig.ask(16, bytes([3, 1]))[1][4:8] == struct.pack('>I', FAR + 0x3c00),
          dict(apart=ok1, down_over_itself=ok2, up_over_itself=up, over_another=over, same_place=same))

    # --- a move down over itself cut after every possible +Drive write, then power-on: the sample whole ---
    base = dict(cf.card)
    src, dst = FAR + 0x3c00, FAR + 0x3c00 - 2048
    cuts, bad = 0, []
    k = 1
    while True:
        rk = Rig(card=dict(base), dsp=B.dsp_new(), far=(FAR,))
        rk.cf.call('smps_card_ready', 0)
        rk.settle()
        rk.writes = 0
        rk.cut_at = k
        rk.ask(24, bytes([3]) + struct.pack('>I', dst))
        rk.settle()
        cut = rk.cf.card_fail
        rk.cf.card_fail = False
        rn_ = boot(rk.cf.card, far=(FAR,))
        rn_.settle()
        off_now = struct.unpack('>I', rn_.ask(16, bytes([3, 1]))[1][4:8])[0]
        data_ok = (b''.join(rn_.cf.card.get(sector_of(off_now) + i, bytes(512)) for i in range(ext(len(E)) // 512)) == want(E)
                   and rn_.dsp.d.vm.read(POOL + off_now, ext(len(E))) == want(E) and rn_.state()['step'] == 'done'
                   and rn_.state()['failed'] == 0 and rn_.mark()['moving'] == 0 and off_now in (src, dst)
                   and rn_.dsp.d.vm.read(POOL + 0x30000, ext(len(D))) == want(D))
        if not data_ok:
            bad.append((k, hex(off_now), rn_.state()['step']))
        if not cut:
            break
        cuts += 1
        k += 1
    check('cut', cuts >= 8 and not bad and off_now == dst, dict(cut_points=cuts, bad=bad[:4], last_offset=hex(off_now)))

    # --- clear: an empty library; a put afterwards writes every entry before the magic ---
    cl = rig.state(6, b'CLR')
    rig.settle()
    scl = rig.state()
    magic_gone = rig.dsp_dir()[0] != 0x32535744
    lp = put_sample(rig, 2, A, DATA0, 1.0, 'AGAIN')
    w2 = rig.dsp_dir()
    check('clear', cl['status'] == 0 and scl['step'] == 'idle' and magic_gone and rig.ask(16, bytes([64, 1]))[1] == bytes(48)
          and lp[-1]['step'] == 'done' and w2[0] == 0x32535744 and w2[2 + 8:2 + 16][:2] == (DATA0, len(A))
          and all(x == 0 for x in w2[2:10]) and all(x == 0 for x in w2[18:514]) and plays(rig, sym, 2, A)[0],
          dict(magic_gone=magic_gone, after_put=lp[-1]['step'], only_slot2_live=all(x == 0 for x in w2[18:514])))

    # --- no DSP answer: the +Drive part is done, the state says failed ---
    r7 = Rig(dsp=B.dsp_new())
    r7.cf.call('smps_card_ready', 0)
    e7, _ = entry(Bs, DATA0, 1.0, 'MUTE')
    r7.ask(18, bytes([1]) + e7 + outline_of(Bs))
    r7.ask(3, struct.pack('>I', 0) + struct.pack('>%dH' % len(Bs), *[x & 0xffff for x in Bs]))
    r7.settle(answer=False)
    r7.ask(19)
    n7 = r7.settle(answer=False)
    s7 = r7.state()
    check('nodsp', s7['step'] == 'failed' and s7['flags'] & 16 and not s7['flags'] & 4 and s7['seq'] == 1
          and r7.ask(16, bytes([1, 1]))[1][20:24] == b'MUTE' and n7 < 6000,
          dict(step=s7['step'], frames=n7, catalog_seq=s7['seq']))

    # --- the DSP's ready line never comes: the load fails, no hang ---
    r8 = Rig(card=dict(card), dsp=B.dsp_new())
    code = bytes(r8.uc.mem_read(r8.task, 0x800))
    i8 = code.find(b'\x4e\x40')                 # trap #0 (the yield): a NOP, no scheduler in the harness
    r8.uc.mem_write(r8.task + i8, b'\x4e\x71')
    r8.ready = False
    r8.cf.call('smps_card_ready', 0)
    n8 = r8.settle(8000)
    s8 = r8.state()
    check('stall', i8 >= 0 and s8['step'] == 'failed' and r8.mark()['loading'] == 1 and len(r8.bytes) == 0,
          dict(step=s8['step'], frames=n8, mark=r8.mark()['loading']))

    # --- knobs (notes/SMP9 2), PROF, X's peek ---
    uc = cf.uc
    F = U.TX_BUF
    cases = [(17376, 17376 << 16, 17376, 17376), (17376, 15000 << 16, 16000, 18376), (1000, 1000 << 16, 0, 0),
             (32000, 20000 << 16, 0x7fff, 0x7fff), (100, (100 << 16) + 0x8000, 101, 100)]
    v = 3
    uc.mem_write(F + 0x94 + 2 * v, struct.pack('>H', 5))
    for kk, (raw, smo, mod, _) in enumerate(cases):
        uc.mem_write(0x80003b12 + 0xca * v + 2 * (25 + kk), struct.pack('>H', raw))
        uc.mem_write(0x8000de60 + 4 * (42 + 101 * v + kk), struct.pack('>I', smo))
        uc.mem_write(0x800068e4 + 2 * (42 + 101 * v + kk), struct.pack('>H', mod))
    cf.call('smps_frame', 0xa80, U.TX_BUF)
    got = [struct.unpack('>H', bytes(uc.mem_read(F + 0xda + 0x92 * v + 2 * kk, 2)))[0] for kk in range(len(cases))]
    uc.mem_write(F + 0x94 + 2 * v, struct.pack('>H', 0))
    if PUBLIC:
        # the public build: the memory reads and the profile are refused like any unknown command, with no bytes at all
        want = [rig.ask(63)] * 4
        asked = [rig.ask(10, struct.pack('>IBB', 0x40000400, 4, 4)), rig.ask(11, struct.pack('>IBB', S0, 0, 0)),
                 rig.ask(14), rig.ask(8, b'\x01' + struct.pack('>III', ENG_NOTES, 1, 0))]
        rig.settle()
        check('knobs, no test commands', got == [c[3] for c in cases] and asked == want and want[0] == (1, b'')
              and rig.ask(8) == (1, b''), dict(knobs=got, answers=asked))
        return finish()
    rig.ask(14, b'\x01')
    tcb = 0x46834000
    uc.mem_write(tcb + 8, struct.pack('>I', 0x4664bc9c + 4 * 6))
    uc.mem_write(0x4664bcdc, struct.pack('>I', tcb))
    for _ in range(20):
        cf.call('smps_frame', 0xa80, U.TX_BUF)
    uc.mem_write(0x4664bcdc, struct.pack('>I', 0))
    pr = rig.ask(14)[1]
    rig.dsp.d.vm.write(ENG_NOTES, struct.pack('<I', 0x12345678))
    x1 = rig.ask(8, b'\x01' + struct.pack('>III', ENG_NOTES, 1, 0))
    rig.settle()
    x2 = rig.ask(8)
    stb = struct.unpack('>7I', bytes(uc.mem_read(0x46801000, 28)))
    check('knobs, prof, peek', got == [c[3] for c in cases] and struct.unpack('>I', pr[:4])[0] == 20
          and struct.unpack('>I', pr[4 + 24:8 + 24])[0] == 20 and x1[0] == 0 and x2[1][0] == 3
          and struct.unpack('>I', x2[1][12:16])[0] == 0x12345678 and stb[0] == 0x44575354,
          dict(knobs=got, prof_frames=struct.unpack('>I', pr[:4])[0], peek=hex(struct.unpack('>I', x2[1][12:16])[0]),
               status_block=hex(stb[0])))

    return finish()


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
