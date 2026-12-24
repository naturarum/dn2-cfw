#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""SM8 (notes/SMP8-400mb-streaming-design.md): sample-store 0.6's real code (digikit's emulator, as
scripts/sm2_unit.py runs it) against the real SM6A DSP image in sharcvm. The OS's task and semaphore calls are
stand-ins that record their calls; the loader task's body is run by the harness whenever the frame interrupt gives it
work. A stand-in for the DSP's link port latches a byte on each falling clock edge, packs four, low byte first, and
writes the words into the DSP's memory from the pool's start, as the DMA would.

  cd vendor/digikit
  DT2_SYX=../../out/SM2/SM2.syx DT2_SECTIONS=../../out/SM2/emu/sections uv run python ../../scripts/sm8_unit.py

  usb       HELLO answers version 6 and 400 MB; a 'DWS2'-directory pool sent in 6,144-word pieces: each piece on the
            card at its sectors in the pool's byte order, the header 'DWS3' (words, sum, flags 0) written at END, the
            directory in RAM; a piece that does not start on a sector, or a short one before the end, refused;
  load      after END: reset, LP on, the task marks the header "loading", streams every byte (the first eight as
            zeros), the DMA's count read, LP off, the first two words, the DSP's verify: DONE, the header's mark
            cleared, the DSP's pool word for word the image, a SAMPLE note bit for bit verify_smp4's model;
  boot      a fresh machine with the card as left: the task created once, the directory read back, the load DONE;
  guard     a header marked "loading": HELD, nothing sent; LOAD 1 then loads it;
  verify    one byte changed on the card: the load FAILED at the verify, the mark left set;
  stall     ready never comes: the stream gives up (FAILED) without a hang.
"""
import json
import os
import struct
import sys

os.environ.setdefault('SM_UNIT_BUILD', 'SM8')
os.environ.setdefault('SM_UNIT_DSP', 'SM6A')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import sm2_unit as U  # noqa: E402
import sm4_unit as U4  # noqa: E402
import sm5_unit as U5  # noqa: E402
import verify_smp4 as V4  # noqa: E402
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE  # noqa: E402

S, S2, ROOT = U.S, U.S2, U.ROOT
S.POOL = V4.POOL
IMG, SECTOR0 = 0x46800000, 0x7C0000
TASK_CREATE, TASK_RESUME, SEM_INIT, SEM_TAKE, SEM_GIVE = 0x400012c8, 0x40001314, 0x40001398, 0x400013a6, 0x4000148c
RG = 0x8c000000
LD = ('IDLE', 'WAITDSP', 'RESET', 'LPON', 'STREAM', 'DRAIN', 'LPOFF', 'MAGIC', 'VERIFY', 'DONE', 'FAILED', 'HELD', 'FORGET')
FIELDS = ('state', 'frames', 'sum', 'base', 'ticks', 'timeouts', 'tries', 'job', 'streamed', 'bytes', 'sent', 'card_f',
          'send_f', 't0', 'total_f', 'vsum', 'why', 'err')
M = 0xffffffff
PIECE = 6144


class Rig:
    """the mod's machine with stand-ins for the kernel calls and the link port, and the DSP"""

    def __init__(self, card=None, dsp=None):
        self.cf = U.CF(card=card)
        uc = self.uc = self.cf.uc
        try:
            uc.mem_write(IMG, bytes(4))
        except Exception:
            uc.mem_map(IMG, 0x100000)
        for a in (TASK_CREATE, TASK_RESUME, SEM_INIT, SEM_TAKE, SEM_GIVE):
            uc.mem_write(a, b'\x4e\x75')
        self.calls = []
        for a, name in ((TASK_CREATE, 'create'), (TASK_RESUME, 'resume'), (SEM_INIT, 'sem_init'), (SEM_GIVE, 'give')):
            uc.hook_add(UC_HOOK_CODE, lambda u, ad, sz, d, n=name: self.calls.append(n), begin=a, end=a)
        self.takes = 0
        uc.hook_add(UC_HOOK_CODE, self._take, begin=SEM_TAKE, end=SEM_TAKE)
        try:
            uc.mem_read(RG, 4)
        except Exception:
            uc.mem_map(RG, 0x1000)
        self.ready, self.clk, self.bytes = True, 0, bytearray()
        uc.hook_add(UC_HOOK_MEM_WRITE, self._w, begin=RG + 2, end=RG + 3)
        uc.hook_add(UC_HOOK_MEM_READ, self._r, begin=RG + 2, end=RG + 3)
        self.dsp = dsp
        self.task = self.cf.mp['ld_task']

    def _take(self, uc, addr, size, data):
        self.takes += 1
        if self.takes > 1:                  # the task's second wait: back to sleep, the harness's run ends
            uc.emu_stop()

    def _w(self, uc, access, addr, size, value, data):
        clk = (value >> 7) & 1
        if self.clk and not clk:
            self.bytes.append((value >> 8) & 0xff)
            if len(self.bytes) % 4 == 0 and self.dsp is not None:
                k = len(self.bytes) // 4 - 1
                self.dsp.d.vm.write(V4.POOL + 4 * k, bytes(self.bytes[-4:]))
        self.clk = clk

    def _r(self, uc, access, addr, size, value, data):
        uc.mem_write(RG + 2, struct.pack('>H', (self.clk << 7) | (1 if self.ready else 0)))
        if not self.ready:                  # time goes on while it waits
            fc = self.cf.mp['frame_count']
            uc.mem_write(fc, struct.pack('>I', (self.cf.rd32(fc) + 1) & M))

    def ld(self):
        v = struct.unpack('>18I', bytes(self.uc.mem_read(self.cf.mp['ld'], 72)))
        r = dict(zip(FIELDS, v))
        r['state'] = LD[r['state']]
        return r

    def run_task(self):
        """the loader task's body, from its entry until it waits again"""
        uc = self.uc
        self.takes = 0
        sp = self.cf.sp0 - 8
        uc.mem_write(sp, struct.pack('>I', U.SENT))
        uc.reg_write(U.A7, sp)
        uc.emu_start(self.task, U.SENT, count=400_000_000)

    def pump(self, limit=60000, stop=('DONE', 'FAILED', 'HELD', 'IDLE')):
        """frames until the load ends; the task run whenever the frame interrupt gave it work"""
        pipe = [None, None]
        for f in range(limit):
            self.cf.call('smps_frame', 0xa80, U.TX_BUF)
            t = self.cf.tail()
            ans = self.dsp.block(t)
            pipe.append(ans)
            self.cf.set_reply(pipe.pop(0) or [0, 0, 0, 0])
            if t[0] == 0xD5A1:
                for i in range(30):
                    self.uc.mem_write(U.TAIL0 + 4 * i, b'\0\0')
            st = self.ld()
            if st['job'] in (1, 2) and (st['job'] == 2 or st['streamed'] == 0):
                self.run_task()
            if self.ld()['state'] in stop and f > 2:
                return f + 1, self.ld()
        return limit, self.ld()


def send(cf, words, piece=PIECE):
    log = [cf.sysex(2, struct.pack('>I', len(words)))]
    for off in range(0, len(words), piece):
        w = words[off:off + piece]
        log.append(cf.sysex(3, struct.pack('>I', off) + struct.pack('>%dH' % len(w), *w)))
    log.append(cf.sysex(4, struct.pack('>I', sum(words) & M)))
    return log


def card_image(card, nbytes):
    return b''.join(card.get(SECTOR0 + 1 + i, bytes(512)) for i in range((nbytes + 511) // 512))[:nbytes]


def dsp_new():
    dsp = U.DSP()
    S.map_big(dsp.d.vm, U4.AREAS, size=4 * U4.WORDS)
    return dsp


def main():
    res, ok = {}, True

    def check(name, cond, row):
        nonlocal ok
        ok = ok and bool(cond)
        res[name] = dict(row, ok=bool(cond))
        print(('ok   ' if cond else 'FAIL ') + name, json.dumps(row, default=str)[:440], flush=True)

    # a pool larger than one piece and not a whole number of pieces
    samples = V4.test_samples() + [([((i * 31337) % 50001) - 25000 for i in range(9000)], 1.0, "BIG")]
    pool = V4.pool_bytes(samples)
    pool += bytes(-len(pool) % 4)
    words = U.words_of(pool)
    dsp = dsp_new()
    rig = Rig(dsp=dsp)
    cf = rig.cf
    hello = cf.sysex(1)
    bad_off = U5.raw(cf, U5.ours(2, struct.pack('>I', len(words))))
    bad = U5.raw(cf, U5.ours(3, struct.pack('>I', 0) + struct.pack('>100H', *words[:100])))   # short, not the end
    log = send(cf, words)
    hdr = cf.card.get(SECTOR0, b'')
    on_card = card_image(cf.card, len(pool))
    ram = bytes(cf.uc.mem_read(IMG, 2 * 1028))
    want_dir = struct.pack('>1028H', *words[:1028])
    check('usb', hello['version'] == 6 and hello['cap'] == 0x0C800000 and bad[1] == 1 and all(x and x['status'] == 0 for x in log)
          and hdr[:4] == b'DWS3' and struct.unpack('>4I', hdr[4:20]) == (3, len(words), sum(words) & M, 0)
          and on_card == pool and ram == want_dir,
          dict(version=hello['version'], cap=hex(hello['cap']), short_piece_status=bad[1], messages=len(log),
               header=hdr[:20].hex(), card_equal=on_card == pool, directory_in_ram=ram == want_dir))

    marks = []
    orig = rig.run_task

    def run_task_watch():
        orig()
        marks.append(struct.unpack('>I', cf.card.get(SECTOR0, bytes(512))[16:20])[0])
    rig.run_task = run_task_watch
    n, st = rig.pump()
    sym = {k: int(v, 16) for k, v in dsp.info['symbols'].items()}
    ref, _ = S.make(S2.REF)
    pool_ok = dsp.d.vm.read(V4.POOL, len(pool)) == pool
    p1 = V4.play(dsp.d, ref, sym, pool, {13: (60 << 8, V4.K(samp=4))}, 60)
    flag_after = struct.unpack('>I', cf.card.get(SECTOR0, bytes(512))[16:20])[0]
    check('load', st['state'] == 'DONE' and st['sent'] == len(pool) and st['vsum'] == sum(words) & M and pool_ok
          and marks[:1] == [1] and flag_after == 0 and p1['mismatches'] == 0 and p1['peak'] > 0.1 and 'give' in rig.calls,
          dict(frames=n, state=st['state'], sent=st['sent'], bytes=st['bytes'], vsum_ok=st['vsum'] == sum(words) & M,
               pool_equal=pool_ok, mark_while_loading=marks[:1], mark_after=flag_after, play_mismatches=p1['mismatches'],
               peak=p1['peak'], card_frames=st['card_f'], send_frames=st['send_f']))

    # boot: a fresh machine, the card as left
    card = dict(cf.card)
    dsp2 = dsp_new()
    rig2 = Rig(card=dict(card), dsp=dsp2)
    rig2.cf.call('smps_card_ready', 0)
    st0 = rig2.ld()
    ram2 = bytes(rig2.uc.mem_read(IMG, 2 * 1028))
    n2, st2 = rig2.pump()
    check('boot', rig2.calls.count('create') == 1 and rig2.calls.count('resume') == 1 and st0['state'] == 'WAITDSP'
          and ram2 == want_dir and st2['state'] == 'DONE' and dsp2.d.vm.read(V4.POOL, len(pool)) == pool,
          dict(created=rig2.calls.count('create'), first_state=st0['state'], directory=ram2 == want_dir, state=st2['state'],
               frames=n2))

    # the boot guard: a header marked "loading"
    card3 = dict(card)
    h = bytearray(card3[SECTOR0])
    h[16:20] = struct.pack('>I', 1)
    card3[SECTOR0] = bytes(h)
    dsp3 = dsp_new()
    rig3 = Rig(card=card3, dsp=dsp3)
    rig3.cf.call('smps_card_ready', 0)
    held = rig3.ld()['state']
    for _ in range(30):
        rig3.cf.call('smps_frame', 0xa80, U.TX_BUF)
    still = rig3.ld()['state']
    sent_held = len(rig3.bytes)
    load = U5.raw(rig3.cf, U5.ours(13, b'\x01'))
    n3, st3 = rig3.pump()
    check('guard', held == 'HELD' and still == 'HELD' and sent_held == 0 and load[1] == 0 and st3['state'] == 'DONE'
          and dsp3.d.vm.read(V4.POOL, len(pool)) == pool,
          dict(at_power_on=held, after_30_frames=still, sent_while_held=sent_held, load_status=load[1], state=st3['state']))

    # one byte changed on the card: the verify fails, the mark stays
    card4 = dict(card)
    sec = SECTOR0 + 1 + 3
    b = bytearray(card4[sec])
    b[100] ^= 0x5A
    card4[sec] = bytes(b)
    dsp4 = dsp_new()
    rig4 = Rig(card=card4, dsp=dsp4)
    rig4.cf.call('smps_card_ready', 0)
    n4, st4 = rig4.pump()
    mark4 = struct.unpack('>I', rig4.cf.card.get(SECTOR0, bytes(512))[16:20])[0]
    check('verify', st4['state'] == 'FAILED' and LD[st4['why']] == 'VERIFY' and mark4 == 1,
          dict(state=st4['state'], step=LD[st4['why']], mark=mark4, vsum=hex(st4['vsum'])))

    # ready never comes: the stream gives up
    dsp5 = dsp_new()
    rig5 = Rig(card=dict(card), dsp=dsp5)
    task = rig5.task
    code = bytes(rig5.uc.mem_read(task, 0x400))
    i = code.find(b'\x4e\x40')                  # trap #0 (the yield): a NOP here, no scheduler in the harness
    rig5.uc.mem_write(task + i, b'\x4e\x71')
    rig5.ready = False
    rig5.cf.call('smps_card_ready', 0)
    n5, st5 = rig5.pump(limit=4000)
    check('stall', st5['state'] == 'FAILED' and LD[st5['why']] == 'STREAM' and st5['sent'] == 0,
          dict(state=st5['state'], step=LD[st5['why']], sent=st5['sent'], frames=n5, trap_found=i >= 0))

    res['verdict'] = 'PASS' if ok else 'FAIL'
    print(res['verdict'])
    json.dump(res, open(os.path.join(ROOT, 'out', U.BUILD, 'sm8_unit.json'), 'w'), indent=1, default=str)
    return ok


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
