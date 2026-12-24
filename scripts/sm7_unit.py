#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""SM7 (notes/SMP7-engine-home-and-fast-link.md): sample-store 0.5's real code (digikit's emulator, as
scripts/sm2_unit.py runs it) against the real SM5A DSP image in sharcvm, and against a stand-in for the DSP's link
port on the Rapid GPIO lines.

  cd vendor/digikit
  DT2_SYX=../../out/SM2/SM2.syx DT2_SECTIONS=../../out/SM2/emu/sections uv run python ../../scripts/sm7_unit.py

  usb      HELLO answers version 5; a 'DWS2' pool sent in WRITEs of 7,000 words: every answer OK, the image in the
           region and on the card; a message longer than the buffer refused;
  feed     pumped: DONE, the DSP's pool word for word; the engine armed from the first block, entry 5 is 5;
  x        a peek answers the word; a call and an arm are refused by the mod (status 1) and nothing reaches the DSP;
  lp_on    X's LP on: DONE with 'LPON' added; one past 1 MB: DONE with 0 added (the DSP refused it); LP off: its value;
  lp_send  LP sends 3,000 words to a stand-in receiver that latches a byte on each falling clock edge and packs four,
           low byte first (the link port's way): every word is lp_word(seed, i), 512 a frame; with ready low for a
           while it waits and goes on; with ready never coming it gives up (STALLED) after its limit; BEGIN, X and a
           second LP are refused while it sends; LP 2 stops it.
"""
import json
import os
import struct
import sys

os.environ.setdefault('SM_UNIT_BUILD', 'SM7')
os.environ.setdefault('SM_UNIT_DSP', 'SM5A')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import sm2_unit as U  # noqa: E402
import sm4_unit as U4  # noqa: E402
import sm5_unit as U5  # noqa: E402
import verify_smp4 as V4  # noqa: E402
from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE  # noqa: E402

S, S2, ROOT = U.S, U.S2, U.ROOT
S.POOL = V4.POOL
IMG = 0x46800000
LP_ON, LP_OFF = 0x4E4F504C, 0x46504C00
RG = 0x8c000000
LS = ('IDLE', 'SEND', 'DONE', 'STALLED', 'STOPPED')
M = 0xffffffff


def lp_word(seed, i):
    return (((seed + i) * 0x9E3779B1) & M) ^ 0xA5A5A5A5


class Port:
    """the DSP's link port 0 as the Rapid GPIO lines see it: bits 15-8 data, bit 7 the clock (a byte latched on the
    falling edge), bit 0 ready (read back from the stand-in)"""

    def __init__(self, cf):
        self.uc = cf.uc
        self.ready = True
        self.clk = 0
        self.bytes = bytearray()
        try:
            self.uc.mem_read(RG, 4)
        except Exception:
            self.uc.mem_map(RG, 0x1000)
        self.uc.hook_add(UC_HOOK_MEM_WRITE, self._w, begin=RG + 2, end=RG + 3)
        self.uc.hook_add(UC_HOOK_MEM_READ, self._r, begin=RG + 2, end=RG + 3)

    def _w(self, uc, access, addr, size, value, data):
        clk = (value >> 7) & 1
        if self.clk and not clk:
            self.bytes.append((value >> 8) & 0xff)
        self.clk = clk

    def _r(self, uc, access, addr, size, value, data):
        uc.mem_write(RG + 2, struct.pack('>H', (self.clk << 7) | (1 if self.ready else 0)))

    def words(self):
        b = bytes(self.bytes[:len(self.bytes) & ~3])
        return list(struct.unpack('<%dI' % (len(b) // 4), b))


def lp(cf, body=b''):
    msg = U5.ours(12, body)
    c, st, bd = U5.raw(cf, msg)
    top, count, sent, frames, waited, seed = struct.unpack('>6I', bd[:24])
    return dict(status=st, state=LS[top >> 24], rgpio=hex(top & 0xffff), count=count, sent=sent, frames=frames,
                waited=waited, seed=seed)


def main():
    res, ok = {}, True

    def check(name, cond, row):
        nonlocal ok
        ok = ok and bool(cond)
        res[name] = dict(row, ok=bool(cond))
        print(('ok   ' if cond else 'FAIL ') + name, json.dumps(row, default=str)[:420], flush=True)

    pool = V4.pool_bytes(V4.test_samples())
    words = U.words_of(pool)
    cf = U.CF()
    hello = cf.sysex(1)
    log = U.send_image(cf, words, piece=7000)
    ram = bytes(cf.uc.mem_read(IMG, 2 * len(words)))
    want = struct.pack('>%dH' % len(words), *words)
    hdr = cf.card.get(U.SECTOR0, b'')
    long_msg = U5.ours(3, bytes(14400))
    too_long = U5.raw(cf, long_msg)
    check('usb', hello['version'] == 5 and all(x and x['status'] == 0 for x in log) and ram == want and hdr[:4] == b'DWS2'
          and too_long[1] == 1,
          dict(version=hello['version'], messages=len(log), image_words=len(words), ram_equal=ram == want,
               header=hdr[:16].hex(), too_long_status=too_long[1]))

    dsp = U4_dsp()
    vm = dsp.d.vm
    sym = {k: int(v, 16) for k, v in dsp.info['symbols'].items()}
    n, end, sent = U.pump(cf, dsp, 2, limit=40000)
    check('feed', end == 'DONE' and vm.read(V4.POOL, len(pool)) == pool and vm.rd32(V4.LOOKUP5) == 5
          and vm.rd32(V4.ENG_AT) == V4.ARMED and vm.rd32(V4.ENG_AT + 4) == sym['smp_eng_pc'],
          dict(frames=n, end=end, pool_equal=vm.read(V4.POOL, len(pool)) == pool, lookup5=vm.rd32(V4.LOOKUP5),
               armed=hex(vm.rd32(V4.ENG_AT)), entry_is_pc=vm.rd32(V4.ENG_AT + 4) == sym['smp_eng_pc']))

    pk = U5.do(cf, dsp, 2, U5.PEEK, V4.POOL, 1)
    st0 = S2.link_state(vm)
    call = U5.x(cf, U5.CALL, 7, 0, sym['smp_place_pc'])
    arm = U5.x(cf, 4, 0, 0, sym['smp_eng_pb'])
    for _ in range(20):
        cf.call('smps_frame', 0xa80, U.TX_BUF)
        dsp.block(cf.tail())
    st1 = S2.link_state(vm)
    want0 = struct.unpack('<I', pool[:4])[0]
    check('x', pk['state'] == 'DONE' and pk['value'] == want0 and call['status'] == 1 and arm['status'] == 1
          and st1['frames'] == st0['frames'] and vm.rd32(V4.ENG_AT + 4) == sym['smp_eng_pc'],
          dict(peek=pk['state'], value=hex(pk['value']), call_status=call['status'], arm_status=arm['status'],
               dsp_frames_unchanged=st1['frames'] == st0['frames']))

    dst = (0x88000000 - V4.POOL) >> 2
    on = U5.do(cf, dsp, 2, 5, dst, 0, 0x4000)
    over = U5.do(cf, dsp, 2, 5, dst, 0, 0x40001)
    off = U5.do(cf, dsp, 2, 6)
    check('lp_on', on['state'] == 'DONE' and on['value'] == LP_ON and over['state'] == 'DONE' and over['value'] == 0
          and off['state'] == 'DONE' and off['value'] == LP_OFF,
          dict(on=(on['state'], hex(on['value'])), over_1mb=(over['state'], over['value']), off=(off['state'], hex(off['value']))))

    port = Port(cf)
    seed = 0x1234
    a = lp(cf, b'\x01' + struct.pack('>2I', 3000, seed))
    busy = [cf.sysex(2, struct.pack('>I', 2048))['status'], U5.x(cf, U5.PEEK, V4.POOL, 1)['status'],
            lp(cf, b'\x01' + struct.pack('>2I', 10, 1))['status']]
    frames = 0
    while lp(cf)['state'] == 'SEND' and frames < 50:
        if frames == 2:
            port.ready = False
        if frames == 5:
            port.ready = True
        cf.call('smps_frame', 0xa80, U.TX_BUF)
        frames += 1
    b = lp(cf)
    got = port.words()
    good = got == [lp_word(seed, i) for i in range(3000)]
    check('lp_send', a['status'] == 0 and b['state'] == 'DONE' and b['sent'] == 3000 and good and busy == [5, 5, 5]
          and b['waited'] == 3,
          dict(start=a['state'], end=b['state'], sent=b['sent'], frames=b['frames'], waited=b['waited'], words_ok=good,
               received=len(got), busy_begin_x_lp=busy))

    port.ready = False
    lp(cf, b'\x01' + struct.pack('>2I', 100, 9))
    cf.call('smps_frame', 0xa80, U.TX_BUF)
    ls_at = cf.mp['ls']
    cf.uc.mem_write(ls_at + 20, struct.pack('>I', 1498))     # stalls: two frames short of the limit
    cf.call('smps_frame', 0xa80, U.TX_BUF)
    mid = lp(cf)
    cf.call('smps_frame', 0xa80, U.TX_BUF)
    c = lp(cf)
    port.ready = True
    lp(cf, b'\x01' + struct.pack('>2I', 100000, 9))
    cf.call('smps_frame', 0xa80, U.TX_BUF)
    stop = lp(cf, b'\x02')
    cf.call('smps_frame', 0xa80, U.TX_BUF)
    after = lp(cf)
    check('lp_stall_stop', mid['state'] == 'SEND' and c['state'] == 'STALLED' and c['sent'] == 0
          and stop['state'] == 'STOPPED' and after['sent'] == 512,
          dict(before_limit=mid['state'], at_limit=c['state'], sent=c['sent'], stop=stop['state'], sent_when_stopped=after['sent']))

    res['verdict'] = 'PASS' if ok else 'FAIL'
    print(res['verdict'])
    json.dump(res, open(os.path.join(ROOT, 'out', U.BUILD, 'sm7_unit.json'), 'w'), indent=1, default=str)
    return ok


def U4_dsp():
    dsp = U.DSP()
    S.map_big(dsp.d.vm, U4.AREAS, size=4 * U4.WORDS)
    return dsp


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
