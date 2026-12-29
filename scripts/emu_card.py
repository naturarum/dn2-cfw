#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""A +Drive of the real size for digikit's emulator, by patching its card model from outside (digikit itself is not changed).

digikit's EXT_CSD gives SEC_COUNT in the wrong byte order, so OS 1.12 takes the card for 0x7600 sectors and refuses every
project (notes/T6.5 4.9); and its overlay holds the card a byte at a time, too heavy for a project's 12.9 MB. Here: the OS's
capacity word is set right once the machine runs, sectors are kept whole, TRIM (CMD 35, 36, 38) erases, and the card lies in
a file beside the snapshot (SNAP.card), read at the start and written at the end.

    import emu_card; emu_card.patch()          before the machine is made
    emu_card.attach(uc)                        once it runs
    emu_card.load(path), emu_card.save(path)   {sector: 512 bytes}
"""
import os
import pickle
import struct

SECTORS = 0x2e1a000                                  # 48,340,992, as the owner's kind of unit reports it (notes/SMP3 6)
CAPACITY_AT = 0x4461c6b0
ZERO = bytes(512)
store = {}
log = []                                             # (kind, sector, sectors) in order
hooks = []                                           # called as f(kind, sector, data) before a write counts; True: the write is lost


def patch():
    from emu import esdhc
    C = [c for c in vars(esdhc).values() if isinstance(c, type) and hasattr(c, 'write_data')][0]
    old_cmd, trim = C.command, {}

    def command(self, idx, arg):
        if idx in (35, 36):
            trim[idx] = arg
        elif idx == 38 and 35 in trim and 36 in trim:
            a, b = trim[35], trim[36]
            log.append(('trim', a, b - a + 1))
            for s in [s for s in store if a <= s <= b]:
                del store[s]
        return old_cmd(self, idx, arg)

    def data_for(self, idx, arg=0, length=None):
        if idx == 8:
            return self.ext_csd
        if idx != 18:
            return None
        n = (length or 0) + 511 >> 9
        log.append(('read', arg, n))
        out = bytearray()
        for s in range(arg, arg + n):
            b = store.get(s)
            if b is None:
                b = bytes(self.overlay.get(s * 512 + i, 0) for i in range(512)) if self.overlay else ZERO
            out += b
        return bytes(out[:length])

    def write_data(self, idx, arg, payload):
        if idx != 25:
            return
        log.append(('write', arg, len(payload) + 511 >> 9))
        for h in hooks:
            if h('write', arg, payload):
                return
        for i in range(0, len(payload), 512):
            b = bytes(payload[i:i + 512]).ljust(512, b'\0')
            store[arg + (i >> 9)] = ZERO if b == ZERO else b
    C.command, C.data_for, C.write_data = command, data_for, write_data
    # a cold boot: the OS's capacity word is set once its driver is through with the card (0x400cf0f2, where the init task keeps
    # the card's status). A right SEC_COUNT in the EXT_CSD instead stops the OS's card start in digikit, 0.6's too
    from emu import dspboot, longrun

    def through(uc, at, n, d):
        attach(uc)
        if os.environ.get('CARD_OK'):                # digikit's card makes the OS store status 7, not 0 as on the unit; the sample store starts on 0 only
            from unicorn.m68k_const import UC_M68K_REG_D0
            uc.reg_write(UC_M68K_REG_D0, 0)

    def hook(m):
        from unicorn import UC_HOOK_CODE
        m.uc.hook_add(UC_HOOK_CODE, through, begin=0x400cf0f2, end=0x400cf0f2)
    build, run = longrun.build, dspboot.run          # the later stages, and the first one

    def built(*a, **k):
        r = build(*a, **k)
        hook(r[0])
        return r

    def ran(*a, **k):
        first = k.get('pre_start')

        def pre_start(m, *more):
            hook(m)
            return first(m, *more) if first else None
        return run(*a, **{**k, 'pre_start': pre_start})
    longrun.build = built
    if os.environ.get('CARD_OK'):                    # in the first stage the right size alone stops every build in the OS's own first read, as status 0 does
        dspboot.run = ran


def attach(uc):
    uc.mem_write(CAPACITY_AT, struct.pack('>I', SECTORS))


def load(path):
    if os.path.exists(path):
        store.clear()
        store.update(pickle.load(open(path, 'rb')))


def save(path):
    pickle.dump(store, open(path, 'wb'))


def read(sector, n):
    return b''.join(store.get(sector + i, ZERO) for i in range(n))
