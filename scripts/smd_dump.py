#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The SysEx clash (notes/SMP13-sampler-release.md): sample-store's answers beside a SysEx dump of the OS's own, through the OS's
real USB MIDI output code (0x40004734 and its lock, digikit's emulator). Only the last step, the endpoint's transfer
0x400045d6, is a stand-in: it keeps the packets, which are then read as a computer reads them.

  cd vendor/digikit
  SM_UNIT_BUILD=SMD DT2_SYX=../../out/SM2/SM2.syx DT2_SECTIONS=../../out/SM2/emu/sections uv run python ../../scripts/smd_dump.py

With SM_UNIT_BUILD=SMC (sample-store 0.9, SM10) it shows the fault: exit 1.
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import sma_unit as A  # noqa: E402
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_READ  # noqa: E402

A.FAKE_USB = False
U = A.U
CHUNK, EP, MUTEX, STATE, QUEUED, AT = 0x40123484, 0x400045d6, 0x4664bde4, 0x4058f210, 0x4058f224, 0x4058f228
LEN = {4: 3, 5: 1, 6: 2, 7: 3, 0xf: 1, 2: 2, 3: 3}


def main():
    ok = True

    def check(name, cond, row=''):
        nonlocal ok
        ok = ok and bool(cond)
        print(('ok   ' if cond else 'FAIL ') + name, row, flush=True)

    rig = A.Rig()
    cf, uc = rig.cf, rig.cf.uc
    img = open(os.path.join(A.B.ROOT, 'out/%s/%s.main.bin' % (U.BUILD, U.BUILD)), 'rb').read()
    uc.mem_write(U.SYSEX_SEND, img[U.SYSEX_SEND - 0x40000400:][:2])         # the OS's sender itself (sm2_unit fakes it)
    pk, held = bytearray(), []

    def ep(u, addr, size, data):
        n, ptr, _ = cf._args(3)
        pk.extend(u.mem_read(ptr, n))
        held.append(cf.rd32(MUTEX) != 0)
    uc.mem_write(EP, b'\x4e\x75')
    uc.hook_add(UC_HOOK_CODE, ep, begin=EP, end=EP)
    try:
        uc.mem_read(0xfc0b01c4, 4)
    except Exception:
        uc.mem_map(0xfc0b0000, 0x1000)
    uc.hook_add(UC_HOOK_MEM_READ, lambda u, t, a, s, v, d: u.mem_write(0xfc0b01c4, struct.pack('>I', 1)),
                begin=0xfc0b01c4, end=0xfc0b01c7)
    w32 = lambda a, v: uc.mem_write(a, struct.pack('>I', v))
    w32(0x4058f220, 1)
    w32(AT, 0)
    w32(MUTEX, 0)
    if cf.rd32(0x4664bcdc) == 0:                                            # the running task, which takes the lock
        w32(0x4664bcdc, 0x46834000)
    cf.mp['chunk'] = CHUNK
    scr = 0x47ed0000

    def os_sends(b):
        """the OS's dump task: one piece of at most 144 bytes, its lock taken and given back"""
        uc.mem_write(scr, bytes(b))
        cf.call('chunk', len(b), scr, 2)

    def ask(cmd, body=b''):
        m = A.U5.ours(cmd, body)
        uc.mem_write(U.SCR, m)
        cf.sent.clear()
        cf.call('smps_sysex', U.SCR, len(m), 2)

    def heard():
        """what came out since the last look, as the computer takes it: whole SysEx messages"""
        msgs, cur = [], None
        for i in range(0, len(pk), 4):
            b = pk[i + 1:i + 1 + LEN.get(pk[i] & 15, 0)]
            for x in b:
                if x == 0xF0:
                    if cur is not None:
                        msgs.append(('BROKEN', bytes(cur)))
                    cur = bytearray()
                if cur is None:
                    msgs.append(('STRAY', bytes([x])))
                    continue
                cur.append(x)
                if x == 0xF7:
                    msgs.append(('ok', bytes(cur)))
                    cur = None
        if cur is not None:
            msgs.append(('OPEN', bytes(cur)))
        pk.clear()
        return msgs

    def frames(n):
        for _ in range(n):
            cf.call('smps_frame', 0xa80, U.TX_BUF)

    is_ours = lambda m, cmd: m[0] == 'ok' and m[1][:6] == bytes([0xF0, 0x7D, 0x44, 0x57, 0x53, cmd | 0x40])
    dump = bytes([0xF0, 0x00, 0x20, 0x3C, 0x15, 0x00]) + bytes((7 * i + 3) & 0x7f for i in range(2000)) + b'\xF7'

    cf.call('smps_card_ready', 0)                                           # an empty library, so that DIR has its 384 bytes
    rig.settle(200)
    w32(MUTEX, 0)
    pk.clear()
    ask(1)
    h = heard()
    check('quiet: a state answer comes out whole', len(h) == 1 and is_ours(h[0], 1), [(a, len(b)) for a, b in h])
    held.clear()
    ask(16, bytes([1, 8]))
    h = heard()
    check('quiet: the longest answer too', len(h) == 1 and is_ours(h[0], 16) and len(h[0][1]) == 447 and len(held) >= 4 and all(held), [(a, len(b)) for a, b in h])

    at = list(range(0, len(dump), 144))
    for i in at:                                                            # asked after every piece of the dump
        os_sends(dump[i:i + 144])
        if i != at[-1]:
            ask(1)
    h = heard()
    check('a dump of %d bytes, asked in every gap: the dump whole, no answer in it' % len(dump), h == [('ok', dump)],
          [(a, len(b)) for a, b in h][:6])
    ask(5)
    h = heard()
    check('the dump over: answered again', len(h) == 1 and is_ours(h[0], 5), [(a, len(b)) for a, b in h])

    os_sends(dump[:144])                                                    # broken off: no F7 ever
    ask(5)
    frames(1500)
    ask(5)
    a = len(heard())
    frames(3100)
    ask(5)
    h = heard()
    check('a dump broken off: silent at first, answering after two seconds', a == 1 and len(h) == 1 and is_ours(h[0], 5),
          [(x, len(b)) for x, b in h])
    w32(QUEUED, 0x900)
    ask(5)
    h1 = heard()
    w32(QUEUED, 0)
    ask(5)
    h2 = heard()
    check('nothing reads the port (a long queue): dropped, not waited for', h1 == [] and len(h2) == 1 and is_ours(h2[0], 5))
    check('the lock is free at the end', cf.rd32(MUTEX) == 0)
    print('PASS' if ok else 'FAIL', U.BUILD)
    return ok


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
