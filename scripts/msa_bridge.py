#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""MSA: scripts/sma_bridge.py for sample-store 1.1-ms1 and the DSP MS1A (scripts/msa_unit.py's rig), so the web library's
next version (tools/patcher/web/test_msm_unit.mjs) runs against the unit's code. sma_bridge.py's lines, and:

  X <slot>                for a multi-sample slot (65..84): its entry, the +Drive and the DSP equal, its sum, whether the
                          unit read its header
  N <key> <vel> <mult>    a note on a voice of the MULTI machine: the store's frame hook chooses the zone, the DSP plays
                          it for 12 blocks  -> N <json: the zone, the extent's pool offset, the play mode, whether the
                          engine started a note, the address it reads from (as a pool offset), its last frame, its
                          loop point, the loudest sample it gave before the track's filter>

The DSP here has the pool's last 256 KB as one piece of memory, since the page puts a multi-sample at the pool's top.

  cd vendor/digikit
  DT2_SYX=../../out/SM2/SM2.syx DT2_SECTIONS=../../out/SM2/emu/sections uv run python ../../scripts/msa_bridge.py
"""
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
real_out = sys.stdout
sys.stdout = sys.stderr                     # the rig prints; the protocol has stdout to itself
import msa_unit as A  # noqa: E402
import sma_bridge as SB  # noqa: E402

B, U, S, V4, POOL = A.B, A.U, A.S, A.V4, A.POOL
TOP = A.POOLB - 0x40000
SB.A = A                                    # sma_bridge's Unit, on this rig


def dsp_new():
    dsp = U.DSP()
    S.map_big(dsp.d.vm, [POOL + TOP], size=0x40000)
    return dsp


class Unit(SB.Unit):
    def __init__(self, card=None):
        self.rig = A.Rig(card=card, dsp=dsp_new())
        self.pipe, self.lpon = [None, None], 0
        self.rig.cf.call('smps_card_ready', 0)

    def look(self, slot):
        if slot <= 64:
            return super().look(slot)
        r = self.rig
        e = r.ask(16, bytes([slot, 1]))[1]
        used, off, frames = e[3] & 1, struct.unpack('>I', e[4:8])[0], struct.unpack('>I', e[8:12])[0]
        n = A.ext(frames) if used else 0
        card = b''.join(r.cf.card.get(A.sector_of(off) + i, bytes(512)) for i in range(n // 512)) if used else b''
        dsp = r.dsp.d.vm.read(POOL + off, n) if used else b''
        sm = sum(struct.unpack('<%dH' % (len(card) // 2), card)) & 0xffffffff if used else 0
        stb = struct.unpack('>16I', bytes(r.uc.mem_read(A.STB, 64)))
        bit = 1 << (slot - 65)
        return dict(used=used, offset=off, frames=frames, name=e[20:36].rstrip(b'\0').decode('latin1'), zones=struct.unpack('>I', e[36:40])[0],
                    data_equal=card == dsp, sum_ok=sm == struct.unpack('>I', e[16:20])[0], loaded=bool(stb[15] & bit),
                    failed=bool(stb[14] & bit), readable=bool(stb[7] & bit), magic=r.dsp_dir()[0] == 0x32535744)

    def note(self, key, vel, mult):
        r, d = self.rig, self.rig.dsp.d
        sym = {k: int(v, 16) for k, v in r.dsp.info['symbols'].items()}
        row = A.voice_note(r, 5, key, vel, mult=mult)
        frame0 = bytes(d.frame)
        n0 = d.vm.rd32(V4.ENG_AT + 8)
        taps = []
        for b in range(12):                 # the engine's own output, before the track's filter and envelope
            V4.set_voice(d.frame, 13, key << 8, dict(enumerate(row)), b == 0, typ=6)
            S.block_probed(d, [(sym['smp_resume'], lambda: taps.append(d.vm.rdf(S.BUF0 + 0x80 * 13, 32)))])
        e = struct.unpack('<8I', d.vm.read(V4.ENG_AT + V4.EV0 + V4.EV * 13, 32))
        started = d.vm.rd32(V4.ENG_AT + 8) - n0
        d.frame[:] = frame0
        return dict(zone=row[3], offset=(row[2] | row[5] << 16) << 2, mode=row[1] >> 8, started=started,
                    data=e[4] - POOL if started else 0, hi=e[6] if started else 0, loop=e[7] if started else 0,
                    peak=max(abs(x) for t in taps for x in t))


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
        elif a[0] == 'N':
            print('N ' + json.dumps(u.note(int(a[1]), int(a[2]), int(a[3]))), file=real_out, flush=True)
        elif a[0] == 'BOOT':
            u = Unit(card=dict(u.rig.cf.card))
            print('B', file=real_out, flush=True)
        elif a[0] == 'FAIL':
            u.rig.cf.card_fail = a[1] == '1'
            print('F', file=real_out, flush=True)


if __name__ == '__main__':
    main()
