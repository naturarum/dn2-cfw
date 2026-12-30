#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""A changed sample-machine or sample-store on an already booted machine (a cold boot takes 25 minutes): scripts/sm61_watch.py from out/NAME/emu/warm800M.snap,
which was booted with the files in out/NAME/emu/base/, with the bytes of the present out/NAME build where the two differ, the mods'
RAM image, and every other mod's variables moved to their new addresses by their names. sample-store starts as at power-on.

    HOT=NAME in the environment of scripts/sm61_watch.py, which calls install() right after the snapshot is read; HOTBASE=NAME2 when the
    snapshot is another build's (its files in out/NAME2, as pack_build.py leaves them)
"""
import json
import os
import re
import struct

from unicorn import m68k_const as K

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def install(uc, name, pc, skip=None):
    """pc: where the machine goes on; -> where it does now. skip: digikit's set of semaphores it never wakes by force; the new build's are added (the environment has the booted one's)"""
    booted = os.environ.get('HOTBASE', name)
    new, old = os.path.join(ROOT, 'out', name), os.path.join(ROOT, 'out', booted, *(('emu', 'base') if booted == name else ()))
    rd = lambda p: open(p, 'rb').read()
    a, b = rd(os.path.join(old, booted + '.main.bin')), rd(os.path.join(new, name + '.main.bin'))
    def k(d, who, e):
        p = os.path.join(d, 'build', who + '-main.syx' + e)
        return json.load(open(p if os.path.exists(p) else os.path.join(d, who + '-main.syx' + e)))
    mo, mn = (dict((k, int(v, 16)) for k, v in m.items() if isinstance(v, str) and v.startswith('0x')) for m in (k(old, booted, '.map.json'), k(new, name, '.map.json')))
    if skip is not None:
        skip.update(mn[k] for k in ('ld_sem', 'dq_sem'))
    lo, ln = k(old, booted, '.json')['link']['layout'], k(new, name, '.json')['link']['layout']
    if lo['ddr'][0] != ln['ddr'][0]:
        raise SystemExit('%s was booted with the mods at %#x, the build has them at %#x: it needs a cold start of its own' % (booted, lo['ddr'][0], ln['ddr'][0]))
    L = 0x40000400
    end = min(lo['run_load'], ln['run_load']) - L
    n = 0
    i = 0
    while i < end:                                       # the OS's own part: only what the two builds do not share
        if a[i:i + 4096] != b[i:i + 4096]:
            for k in range(i, min(i + 4096, end)):
                if a[k] != b[k]:
                    uc.mem_write(L + k, b[k:k + 1])
                    n += 1
        i += 4096
    names = sorted((v, k) for k, v in mo.items() if lo['bss'][0] <= v < lo['bss'][1])
    keep = []
    for i, (v, k) in enumerate(names):
        nxt = next((w for w, _ in names[i + 1:] if w > v), lo['bss'][1])
        if ':' in k and not k.startswith('sample-store:') and k in mn:
            keep.append((mn[k], bytes(uc.mem_read(v, nxt - v)), k))
    run = b[ln['run_load'] - L:ln['run_load'] - L + ln['ddr'][1] - ln['ddr'][0]]
    uc.mem_write(ln['ddr'][0], run)
    uc.mem_write(ln['bss'][0], bytes(ln['bss'][1] - ln['bss'][0]))
    for v, x, _ in keep:
        uc.mem_write(v, x)
    # param-grow's table took SAMPLER's rows (and, from 1.3 on, MULTI's) at power-on, with the addresses of that build in them
    if 'smp_rows' in mn:
        at = ln['run_load'] - L + mn['smp_rows'] - ln['ddr'][0]
        q = 0
        while struct.unpack('>I', b[at + 0x54 * q:at + 0x54 * q + 4])[0] == 0x156 + q:
            row = b[at + 0x54 * q:at + 0x54 * q + 0x54]
            uc.mem_write(mn['pg_desc'] + 0x3c * (0x156 + q), row[4:0x40])
            q += 1
        assert q in (7, 12), q
    # what the OS built at power-on may hold addresses of the mods' functions, and they have moved: SETTINGS > SYSTEM > USB CONFIG's row has usb-multi's four
    # (found 29 Dec 2026: YES on it ran into other code). Every such word outside the mods' own memory gets the new address
    moved = {v: mn[k] for k, v in mo.items() if ':' in k and k in mn and mn[k] != v and lo['ddr'][0] <= v < lo['bss'][0]}
    held = 0
    for first, last, _ in uc.mem_regions():
        for q in range(max(first, 0x40400000), min(last + 1, 0x46800000), 0x400000):
            d = bytes(uc.mem_read(q, min(0x400000, min(last + 1, 0x46800000) - q)))
            for x in re.finditer(rb'\x47[\xe0-\xef]' if ln['ddr'][0] == 0x47E00000 else rb'\x47[\x70-\x7f]', d):       # the top window or the low one
                if not x.start() & 3 and len(d) - x.start() >= 4:
                    w = moved.get(struct.unpack_from('>I', d, x.start())[0])
                    if w:
                        uc.mem_write(q + x.start(), struct.pack('>I', w))
                        held += 1
    # sample-store starts as at power-on: its task made anew and its library read from the +Drive. The old task slept on a semaphore
    # that is gone with the old variables, so nothing in the kernel names it any more. The machine goes on in a few instructions of
    # ours that call smps_card_ready(0) and return to where it was, every register and flag as they were
    uc.mem_write(0x46830000, bytes(0x2060))
    stub = (ln['bss'][1] + 0xfff) & ~0xfff
    uc.mem_write(stub, bytes.fromhex('4fefffc4' '48d77fff' '40c0' '2f00' '42a7' '4eb9') + struct.pack('>I', mn['smps_card_ready'])
                 + bytes.fromhex('588f' '201f' '46c0' '4cd77fff' '4fef003c' '4ef9') + struct.pack('>I', pc))
    uc.reg_write(K.UC_M68K_REG_PC, stub)
    print('[hot] %d bytes of the OS, %d variables kept, %d addresses of functions moved, the store starts anew' % (n, len(keep), held), flush=True)
    return stub
