#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""SMA: sample-store 0.8's real code and the real SM8A DSP (scripts/sma_unit.py's rig) behind a line protocol, so the
web library's own code (tools/patcher/web/test_library_unit.mjs) can be run against the unit's code instead of its
stand-in. Lines on stdin, one answer line each on stdout:

  M <hex>     a SysEx message from USB; then a few frames pass   -> R <hex of the answer> or R -
  T <n>       n frames pass                                      -> T
  X <slot>    look inside                                        -> X <json: catalog entry, DSP entry, data equal>
  BOOT        power off and on (the +Drive kept, a fresh DSP)    -> B
  FAIL <0|1>  the +Drive refuses writes                          -> F
  Q           quit

  cd vendor/digikit
  DT2_SYX=../../out/SM2/SM2.syx DT2_SECTIONS=../../out/SM2/emu/sections uv run python ../../scripts/sma_bridge.py
"""
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
real_out = sys.stdout
sys.stdout = sys.stderr                     # the rig prints; the protocol has stdout to itself
import sma_unit as A  # noqa: E402

B, U, POOL = A.B, A.U, A.POOL


class Unit:
    def __init__(self, card=None):
        self.rig = A.Rig(card=card, dsp=B.dsp_new())
        self.pipe, self.lpon = [None, None], 0
        self.rig.cf.call('smps_card_ready', 0)

    def frames(self, n):
        r = self.rig
        for _ in range(n):
            r.cf.call('smps_frame', 0xa80, U.TX_BUF)
            t = r.cf.tail()
            link = t[0] == 0xD5A1
            if link and t[3] == 0 and t[4] == 4 and t[1] != self.lpon:
                self.lpon = t[1]
                r.lp_base, r.lp_n = POOL + 4 * (t[2] | (t[28] << 16)), 0
            self.pipe.append(r.dsp.block(t))
            r.cf.set_reply(self.pipe.pop(0) or [0, 0, 0, 0])
            if link:
                for i in range(30):
                    r.uc.mem_write(U.TAIL0 + 4 * i, b'\0\0')
            if r.job():
                r.run_task()

    def message(self, raw):
        cf = self.rig.cf
        cf.uc.mem_write(U.SCR, raw)
        cf.sent.clear()
        cf.call('smps_sysex', U.SCR, len(raw), 2)
        ans = bytes(cf.sent[-1][0]) if cf.sent else None
        self.frames(12)
        return ans

    def look(self, slot):
        r = self.rig
        e = r.ask(16, bytes([slot, 1]))[1]
        used, off, frames = e[3] & 1, struct.unpack('>I', e[4:8])[0], struct.unpack('>I', e[8:12])[0]
        d = r.dsp_entry(slot)
        n = A.ext(frames) if used else 0
        card = b''.join(r.cf.card.get(A.sector_of(off) + i, bytes(512)) for i in range(n // 512)) if used else b''
        dsp = r.dsp.d.vm.read(POOL + off, n) if used else b''
        sm = sum(struct.unpack('<%dH' % (len(card) // 2), card)) & 0xffffffff if used else 0
        return dict(used=used, offset=off, frames=frames, name=e[20:36].rstrip(b'\0').decode('latin1'),
                    dsp_offset=d[0], dsp_frames=d[1], data_equal=card == dsp, sum_ok=sm == struct.unpack('>I', e[16:20])[0],
                    magic=r.dsp_dir()[0] == 0x32535744)


def main():
    u = Unit()
    for line in sys.stdin:
        a = line.split()
        if not a:
            continue
        if a[0] == 'Q':
            break
        if a[0] == 'M':
            ans = u.message(bytes.fromhex(a[1]))
            print('R ' + (ans.hex() if ans else '-'), file=real_out, flush=True)
        elif a[0] == 'T':
            u.frames(int(a[1]))
            print('T', file=real_out, flush=True)
        elif a[0] == 'X':
            print('X ' + json.dumps(u.look(int(a[1]))), file=real_out, flush=True)
        elif a[0] == 'BOOT':
            u = Unit(card=dict(u.rig.cf.card))
            print('B', file=real_out, flush=True)
        elif a[0] == 'FAIL':
            u.rig.cf.card_fail = a[1] == '1'
            print('F', file=real_out, flush=True)


if __name__ == '__main__':
    main()
