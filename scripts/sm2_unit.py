#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""SM2 (notes/SMP1-sample-machine-plan.md, step 4): sample-store 0.1's three parts, called directly in digikit's
emulator (Unicorn, ColdFire) from SM2's warm snapshot, with the DSP's end played by the real SM1B image in sharcvm.

  cd vendor/digikit
  DT2_SYX=../../out/SM2/SM2.syx DT2_SECTIONS=../../out/SM2/emu/sections uv run python ../../scripts/sm2_unit.py

The code under test is the build's as it is now: the warm snapshot's main OS image is replaced by out/SM2/SM2.main.bin
(scripts/sm2_build.py), its mod code copied to RAM and its .bss zeroed as core's boot copier does, so a rebuilt mod
needs no new cold boot here (the cold boot and the live runs are SM01's).

What stands in for the hardware: the stock block driver's two routines and the stock SysEx sender are made to
return at once, and a hook at each does its work here (a Python card of sectors; the sent message kept); DSPI2's
status reads "previous transfer done". Everything else is the mod's own code as linked.

The pump: for each SPI frame, smps_frame(0xa80) is called; the 30 tail words it left in the PUSHR staging entries go
into the DSP frame's tail; SM1B runs one block in sharcvm; its 16 answer bytes come back into the ColdFire's reply
buffer DELAY frames later (0..3: the pipeline's depth on the unit is not known here).

  usb      HELLO; BEGIN, WRITE x n, END with a pool of two test samples: every answer OK, the image in RAM;
  card     the header sector and the image on the card as sent; a second copy never torn (header cleared first);
  feed     pumped at each DELAY: the feed ends DONE, the DSP's pool word for word the pool, its frame count and sum
           the feed's; a SAMPLE voice then plays the sample exactly (the float32 model of verify_smp1.py);
  boot     a fresh machine, the card as left: smps_card_ready(0) loads the image and the feed fills a fresh DSP;
  faults   END with a wrong sum; WRITE out of order; BEGIN too long; a message from DIN; a card that refuses the
           write; a card with a bad header or a bad sum; a DSP that never answers (nothing is written to the tail);
           every third frame lost; a DSP that answers but never takes a frame (the feed ends FAILED and stops);
           a command byte of 0x80; the driver called with the test mode's buffer; CLEAR.
"""
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.environ.get('DIGIKIT', os.getcwd()))
sys.dont_write_bytecode = True
for p in ('tools/dspsplice', 'tools/sharcvm'):
    sys.path.insert(0, os.path.join(ROOT, p))

from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_READ  # noqa: E402
from unicorn import m68k_const as K  # noqa: E402

from emu.longrun import build  # noqa: E402

import verify_smp1 as S  # noqa: E402
import verify_smp2 as S2  # noqa: E402

# scripts/sm4_unit.py (SMP2) runs this with SM4's code (sample-store 0.2) and the DSP SM2A, on SM2's warm snapshot
BUILD = os.environ.get('SM_UNIT_BUILD', 'SM2')
DSPNAME = os.environ.get('SM_UNIT_DSP', 'SM1B')
if DSPNAME in S.BIG:
    S.POOL = 0x84000000
SNAP = os.path.join(ROOT, 'out/SM2/emu/warm800M.snap')
MAP = os.path.join(ROOT, 'out/%s/build/%s-main.syx.map.json' % (BUILD, BUILD))
CARD_READ, CARD_WRITE, SYSEX_SEND, SR = 0x4012c87a, 0x4012ca60, 0x401236d2, 0xEC03802C
TAIL0, REPLY = 0x80003a12, 0x800053a4 + 0xa9c
SECTOR0 = 0x7c0000
SENT, SCR = 0x47ef0000, 0x47ee0000
TX_BUF = 0x80005e60                                         # the engine's frame; the test mode's handler sends its own
CAP, DIRW = 114688, 52
FD = ('IDLE', 'WAITDSP', 'RESET', 'DATA', 'VERIFY', 'DONE', 'FAILED')
DREG = [getattr(K, 'UC_M68K_REG_D%d' % i) for i in range(8)]
A7 = K.UC_M68K_REG_A7


class CF:
    """the ColdFire with the mod, the card and the SysEx sender faked"""

    def __init__(self, card=None):
        self.mp = {k: int(v, 16) for k, v in json.load(open(MAP)).items() if isinstance(v, str) and v.startswith('0x')}
        self.m = build(SNAP, softfloat=True, bitmap=True, dsp=True, unblock=True, deferred_components=('timers',))[0]
        uc = self.uc = self.m.uc
        lay = json.load(open(MAP.replace('.map.json', '.json')))['link']['layout']
        img = open(os.path.join(ROOT, 'out/%s/%s.main.bin' % (BUILD, BUILD)), 'rb').read()
        uc.mem_write(0x40000400, img)
        n = lay['ddr'][1] - lay['ddr'][0]
        have = [(a, b) for a, b, _ in uc.mem_regions()]
        for a in range(lay['ddr'][0] & ~0xFFFFF, lay['bss'][1], 0x100000):          # the low window (scripts/fb_build.py) is not in the snapshot
            if not any(x <= a <= y for x, y in have):
                uc.mem_map(a, 0x100000)
        uc.mem_write(lay['ddr'][0], img[lay['run_load'] - 0x40000400:lay['run_load'] - 0x40000400 + n])
        uc.mem_write(lay['bss'][0], bytes(lay['bss'][1] - lay['bss'][0]))
        self.sp0 = (uc.reg_read(A7) & ~3) - 0x400
        self.card = card if card is not None else {}
        self.card_fail = False
        self.sent = []
        self.card_writes = []
        for a in (CARD_READ, CARD_WRITE, SYSEX_SEND):
            uc.mem_write(a, b'\x4e\x75')                    # rts
        uc.hook_add(UC_HOOK_CODE, self._card_read, begin=CARD_READ, end=CARD_READ)
        uc.hook_add(UC_HOOK_CODE, self._card_write, begin=CARD_WRITE, end=CARD_WRITE)
        uc.hook_add(UC_HOOK_CODE, self._send, begin=SYSEX_SEND, end=SYSEX_SEND)
        uc.hook_add(UC_HOOK_MEM_READ, lambda u, t, a, s, v, d: u.mem_write(SR, struct.pack('>I', 0x90000000)),
                    begin=SR, end=SR + 3)

    def _args(self, n):
        sp = self.uc.reg_read(A7)
        return struct.unpack('>%dI' % n, bytes(self.uc.mem_read(sp + 4, 4 * n)))

    def _card_read(self, uc, addr, size, data):
        sector, n, buf = self._args(3)
        out = b''.join(self.card.get(sector + i, bytes(512)) for i in range((n + 511) // 512))
        uc.mem_write(buf, out[:n])
        uc.reg_write(DREG[0], 0xffffffff if self.card_fail else 0)

    def _card_write(self, uc, addr, size, data):
        sector, n, buf = self._args(3)
        self.card_writes.append((sector, n))
        if self.card_fail:
            uc.reg_write(DREG[0], 0xffffffff)
            return
        raw = bytes(uc.mem_read(buf, n)) + bytes(-n % 512)
        for i in range(len(raw) // 512):
            self.card[sector + i] = raw[512 * i:512 * i + 512]
        uc.reg_write(DREG[0], 0)

    def _send(self, uc, addr, size, data):
        ptr, n, abort, port = self._args(4)
        self.sent.append((bytes(uc.mem_read(ptr, n)), port))

    def call(self, name, *args, count=40_000_000):
        uc = self.uc
        sp = self.sp0 - 4 * (len(args) + 1)
        uc.mem_write(sp, struct.pack('>%dI' % (len(args) + 1), SENT, *[a & 0xffffffff for a in args]))
        uc.reg_write(A7, sp)
        uc.emu_start(self.mp[name], SENT, count=count)
        if uc.reg_read(A7) != sp + 4:
            raise RuntimeError('%s: the stack is not as it was' % name)
        return uc.reg_read(DREG[0])

    def rd32(self, a):
        return struct.unpack('>I', bytes(self.uc.mem_read(a, 4)))[0]

    def fd(self):
        v = struct.unpack('>10I', bytes(self.uc.mem_read(self.mp['fd'], 40)))
        return dict(zip(('state', 'seq', 'pos', 'n', 'phase', 'frames', 'sum', 'ticks', 'timeouts', 'tries'), v))

    def tail(self):
        return [struct.unpack('>H', bytes(self.uc.mem_read(TAIL0 + 4 * i, 2)))[0] for i in range(30)]

    def set_reply(self, longs):
        b = b''.join(struct.pack('>HH', x & 0xffff, x >> 16) for x in longs)
        self.uc.mem_write(REPLY, b)

    def sysex(self, cmd, body=b'', source=2):
        msg = bytes([0xF0, 0x7D, 0x44, 0x57, 0x53, cmd]) + pack7(body) + b'\xF7'
        self.uc.mem_write(SCR, msg)
        self.sent.clear()
        self.call('smps_sysex', SCR, len(msg), source)
        if not self.sent:
            return None
        raw, port = self.sent[-1]
        assert raw[:5] == bytes([0xF0, 0x7D, 0x44, 0x57, 0x53]) and raw[-1] == 0xF7 and all(b < 0x80 for b in raw[1:-1])
        body = unpack7(raw[7:-1])
        st = dict(cmd=raw[5], status=raw[6], port=port)
        if len(body) >= 24:
            st.update(version=body[0], rx_on=body[1], fd=FD[body[2]] if body[2] < len(FD) else body[2], card=body[3],
                      cap=struct.unpack('>I', body[4:8])[0], img_words=struct.unpack('>I', body[8:12])[0],
                      rx_have=struct.unpack('>I', body[12:16])[0], fd_frames=struct.unpack('>I', body[16:20])[0],
                      img_sum=struct.unpack('>I', body[20:24])[0])
        return st


def pack7(b):
    out = bytearray()
    for i in range(0, len(b), 7):
        g = b[i:i + 7]
        out.append(sum(0x40 >> j for j, x in enumerate(g) if x & 0x80))
        out += bytes(x & 0x7f for x in g)
    return bytes(out)


def unpack7(p):
    out = bytearray()
    for i in range(0, len(p), 8):
        hi = p[i]
        out += bytes(x | (0x80 if hi & (0x40 >> j) else 0) for j, x in enumerate(p[i + 1:i + 8]))
    return bytes(out)


def words_of(pool):
    """the pool's bytes (the DSP's memory order) -> the image's 16-bit words"""
    pool = pool + bytes(-len(pool) % 4)
    return list(struct.unpack('<%dH' % (len(pool) // 2), pool))


def send_image(cf, words, piece=96, bad_sum=False):
    log = [cf.sysex(2, struct.pack('>I', len(words)))]
    for off in range(0, len(words), piece):
        w = words[off:off + piece]
        log.append(cf.sysex(3, struct.pack('>I', off) + struct.pack('>%dH' % len(w), *w)))
    log.append(cf.sysex(4, struct.pack('>I', (sum(words) + (1 if bad_sum else 0)) & 0xffffffff)))
    return log


class DSP:
    def __init__(self):
        self.d, self.info = S.make(DSPNAME)
        self.blocks = 0

    def block(self, tail_words):
        S2.set_tail(self.d, struct.pack('<30H', *tail_words))
        S2.P.run(self.d, 1)
        self.blocks += 1
        return list(S2.replies(self.d.vm)[0])


def pump(cf, dsp, delay, limit=20000, lose_every=0, mute=False, never_take=False):
    """-> (frames pumped, the feed's end state, frames whose tail carried the link's magic)"""
    pipe = [None] * delay
    sent = 0
    for f in range(limit):
        cf.call('smps_frame', 0xa80, TX_BUF)
        t = cf.tail()
        is_link = t[0] == 0xD5A1
        sent += is_link
        if lose_every and f % lose_every == lose_every - 1:
            t = [0] * 30                                    # the DSP never sees this frame's tail
        if never_take and is_link:
            t = [0] * 30
        ans = dsp.block(t)
        if mute:
            ans = [0, 0, 0, 0]
        pipe.append(ans)
        cf.set_reply(pipe.pop(0) or [0, 0, 0, 0])
        if is_link:
            for i in range(30):                             # as comp-link or the stock zeros would leave it next
                cf.uc.mem_write(TAIL0 + 4 * i, b'\0\0')
        st = cf.fd()['state']
        if st >= 5:
            return f + 1, FD[st], sent
    return limit, FD[cf.fd()['state']], sent


def play_ok(dsp, pool, blocks=80):
    d, info = dsp.d, dsp.info
    sym = {k: int(v, 16) for k, v in info['symbols'].items()}
    S2.set_tail(d, bytes(60))
    m = S.Model(pool)
    bad, taps = 0, {}
    for b in range(blocks):
        S.set_voice(d.frame, 13, note=60, sel=0, trig=b == 0)
        S.block_probed(d, [(sym['smp_resume'], lambda: taps.update(x=d.vm.rdf(S.BUF0 + 0x80 * 13, 32)))])
        if b == 0:
            m.start(0, 60.0)
        bad += S.bits(taps['x']) != S.bits(m.render())
    S.set_voice(d.frame, 13, note=60, sel=0, trig=False)
    return bad


def main():
    res = {}
    pool = S.pool_bytes(S.test_samples())
    words = words_of(pool)

    cf = CF()
    res['hello'] = cf.sysex(1)
    print('hello', res['hello'], flush=True)
    log = send_image(cf, words)
    res['usb'] = dict(messages=len(log), all_ok=all(x and x['status'] == 0 for x in log), end=log[-1])
    img = bytes(cf.uc.mem_read(cf.mp['img'], 2 * len(words)))
    res['usb']['image_in_ram'] = img == struct.pack('>%dH' % len(words), *words)
    print('usb', res['usb'], flush=True)

    hdr = cf.card.get(SECTOR0, b'')
    data = b''.join(cf.card.get(SECTOR0 + 1 + i, b'') for i in range((2 * len(words) + 511) // 512))
    res['card'] = dict(header=hdr[:16].hex(), header_ok=hdr[:4] == b'DWS1' and struct.unpack('>3I', hdr[4:16]) == (1, len(words), sum(words) & 0xffffffff),
                       data_ok=data[:2 * len(words)] == img, writes=cf.card_writes[:3] + cf.card_writes[-1:],
                       first_write_clears_header=cf.card_writes[0] == (SECTOR0, 512) and cf.card_writes[-1] == (SECTOR0, 512),
                       sectors_touched=[hex(min(cf.card)), hex(max(cf.card))])
    print('card', res['card'], flush=True)
    card_after = dict(cf.card)

    res['feed'] = {}
    for delay in (0, 1, 2, 3):
        if delay:
            cf.call('smps_card_ready', 0)                   # the image again from the card: a new feed
        dsp = DSP()
        n, st, sent = pump(cf, dsp, delay)
        got = dsp.d.vm.read(S.POOL, len(pool))
        ls = S2.link_state(dsp.d.vm)
        f = cf.fd()
        r = dict(frames_pumped=n, end=st, tail_frames=sent, pool_equal=got == pool, dsp_frames=ls['frames'], feed_frames=f['frames'],
                 sums_equal=ls['sum'] == f['sum'], dsp_refused=ls['refused'], timeouts=f['timeouts'], tries=f['tries'])
        if delay in (0, 2):
            r['play_mismatches'] = play_ok(dsp, pool)
        res['feed'][str(delay)] = r
        print('feed delay', delay, r, flush=True)
        del dsp

    # boot: a fresh machine, the card as the save left it
    cb = CF(card=dict(card_after))
    before = cb.fd()['state']
    cb.call('smps_card_ready', 0)
    st = cb.sysex(5)
    dsp = DSP()
    n, end, sent = pump(cb, dsp, 2)
    res['boot'] = dict(feed_before=FD[before], status=st, frames_pumped=n, end=end, pool_equal=dsp.d.vm.read(S.POOL, len(pool)) == pool)
    print('boot', res['boot'], flush=True)

    # faults
    fl = {}
    c = CF()
    fl['wrong_sum'] = dict(end=send_image(c, words, bad_sum=True)[-1], card_writes=len(c.card_writes), fd=FD[c.fd()['state']])
    c.sysex(2, struct.pack('>I', len(words)))
    fl['out_of_order'] = c.sysex(3, struct.pack('>I', 96) + bytes(192))['status']
    fl['too_long'] = c.sysex(2, struct.pack('>I', CAP + 2))['status']
    fl['odd'] = c.sysex(2, struct.pack('>I', 101))['status']
    fl['from_din'] = c.sysex(1, source=8)
    fl['not_a_command'] = c.sysex(0x80)
    fl['other_header'] = (c.uc.mem_write(SCR, bytes([0xF0, 0x00, 0x20, 0x3C, 1, 2, 0xF7])), c.sent.clear(),
                          c.call('smps_sysex', SCR, 7, 2), len(c.sent))[-1]
    c.card_fail = True
    e = send_image(c, words)[-1]
    fl['card_refuses'] = dict(status=e['status'], fd=e['fd'], card=e['card'])
    c.card_fail = False
    bad = dict(card_after)
    bad[SECTOR0] = b'XWS1' + bad[SECTOR0][4:]
    c2 = CF(card=bad)
    c2.call('smps_card_ready', 0)
    fl['bad_header'] = c2.sysex(5)
    bad = dict(card_after)
    bad[SECTOR0 + 3] = bytes(512)
    c3 = CF(card=bad)
    c3.call('smps_card_ready', 0)
    fl['bad_sum_on_card'] = c3.sysex(5)
    c4 = CF(card=dict(card_after))
    c4.call('smps_card_ready', 7)
    fl['card_down'] = c4.sysex(5)
    # the feed against awkward DSPs
    c5 = CF(card=dict(card_after))
    c5.call('smps_card_ready', 0)
    dsp = DSP()
    n, end, sent = pump(c5, dsp, 2, limit=400, mute=True)
    fl['dsp_silent'] = dict(end=end, tail_frames=sent)
    n, end, sent = pump(c5, dsp, 2, lose_every=3)
    fl['every_third_lost'] = dict(frames_pumped=n, end=end, pool_equal=dsp.d.vm.read(S.POOL, len(pool)) == pool, timeouts=c5.fd()['timeouts'])
    c6 = CF(card=dict(card_after))
    c6.call('smps_card_ready', 0)
    dsp = DSP()
    n, end, sent = pump(c6, dsp, 1, limit=2000, never_take=True)
    after = pump(c6, dsp, 1, limit=50)
    fl['never_takes'] = dict(frames_pumped=n, end=end, tail_frames=sent, tail_frames_after_failed=after[2])
    # the driver's other caller (the test mode's buffer): nothing happens, whatever the feed's state
    c7 = CF(card=dict(card_after))
    c7.call('smps_card_ready', 0)
    c7.set_reply([0xD5A2, 0, 0, 0])
    before = c7.fd()
    for _ in range(60):
        c7.call('smps_frame', 0xa80, 0x4244198c)
    fl['test_mode_buffer'] = dict(fd_unchanged=c7.fd() == before, tail_magic=c7.tail()[0] == 0xD5A1)
    # CLEAR: the image forgotten, its header cleared on the card; the next power-on finds none
    c8 = CF(card=dict(card_after))
    c8.call('smps_card_ready', 0)
    st = c8.sysex(6)
    c9 = CF(card=dict(c8.card))
    c9.call('smps_card_ready', 0)
    fl['clear'] = dict(answer=st, header_now=c8.card[SECTOR0][:16].hex(), writes=c8.card_writes, after_power_on=c9.sysex(5))
    res['faults'] = fl
    print('faults', fl, flush=True)

    ok = (res['hello'] and res['hello']['status'] == 0 and res['hello']['cap'] == CAP and res['hello']['port'] == 2
          and res['usb']['all_ok'] and res['usb']['image_in_ram'] and res['usb']['end']['fd'] == 'WAITDSP'
          and res['card']['header_ok'] and res['card']['data_ok'] and res['card']['first_write_clears_header']
          and all(r['end'] == 'DONE' and r['pool_equal'] and r['sums_equal'] and r['dsp_frames'] == r['feed_frames']
                  and r['dsp_refused'] == 0 and r.get('play_mismatches', 0) == 0 for r in res['feed'].values())
          and res['boot']['feed_before'] == 'IDLE' and res['boot']['end'] == 'DONE' and res['boot']['pool_equal']
          and fl['wrong_sum']['end']['status'] == 3 and fl['wrong_sum']['card_writes'] == 0 and fl['wrong_sum']['fd'] == 'IDLE'
          and fl['out_of_order'] == 2 and fl['too_long'] == 1 and fl['odd'] == 1 and fl['from_din'] is None
          and fl['not_a_command'] is None and fl['test_mode_buffer'] == dict(fd_unchanged=True, tail_magic=False)
          and fl['clear']['answer']['status'] == 0 and fl['clear']['answer']['img_words'] == 0
          and fl['clear']['answer']['fd'] == ('IDLE' if BUILD == 'SM2' else 'WAITDSP') and fl['clear']['header_now'] == '00' * 16
          and fl['clear']['writes'] == [(SECTOR0, 512)] and fl['clear']['after_power_on']['img_words'] == 0
          and fl['other_header'] == 0 and fl['card_refuses']['status'] == 4 and fl['card_refuses']['fd'] == 'WAITDSP'
          and fl['bad_header']['img_words'] == 0 and fl['bad_header']['fd'] == 'IDLE'
          and fl['bad_sum_on_card']['img_words'] == 0 and fl['card_down']['img_words'] == 0
          and fl['dsp_silent'] == dict(end='WAITDSP', tail_frames=0)
          and fl['every_third_lost']['end'] == 'DONE' and fl['every_third_lost']['pool_equal']
          and fl['never_takes']['end'] == 'FAILED' and fl['never_takes']['tail_frames_after_failed'] == 0)
    res['verdict'] = 'PASS' if ok else 'FAIL'
    print(res['verdict'])
    json.dump(res, open(os.path.join(ROOT, 'out/%s/sm2_unit.json' % BUILD), 'w'), indent=1, default=str)
    return ok


if __name__ == '__main__':
    main()
