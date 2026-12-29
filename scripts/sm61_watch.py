#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Which of the OS's routines run while a script walks the screens (notes/SMP15): t63b_live with a log of every call of the
addresses in WATCH: the emulated time, the first arguments and the return addresses on the stack.

    cd vendor/digikit && DT2_SECTIONS=... uv run python ../../scripts/sm61_watch.py SNAP ... (scripts/pack-emu.sh NAME run sm61_watch SCRIPT)
    WATCH=addr[=name],... in the environment replaces the list; a name beginning with $ logs the registers instead
    WATCHW=addr:bytes=name,...: writes to memory
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.getcwd())
import emu_card                                      # noqa: E402
import t63b_live                                     # noqa: E402

LIST = {0x4012e194: 'preset read', 0x4012ef0c: 'preset write', 0x40130be2: 'kit read', 0x40130ff2: 'kit write',
        0x4012e6dc: 'preset delete?', 0x40042e6e: 'PROJECT LOAD', 0x40042ed2: 'project load ok', 0x400402d8: 'PROJECT SAVE',
        0x400428c0: 'PROJECT NEW', 0x40040190: 'project slot write', 0x400f6b2c: 'project cache write', 0x4012ec16: 'project delete',
        0x400f6cc4: 'project copy', 0x400f6e6a: 'project paste', 0x400f6d7a: 'project clear', 0x400f68b2: 'project init',
        0x4012f114: 'fs project write', 0x4003eb62: 'set active slot', 0x400f6bf8: 'project read', 0x4012c87a: None,
        0x400d9932: 'stop?', 0x40027c60: 'kill notes?'}
if os.environ.get('WATCH'):
    LIST = {}
    for w in os.environ['WATCH'].split(','):
        a, _, n = w.partition('=')
        LIST[int(a, 16)] = n or a
LIST = {a: n for a, n in LIST.items() if n}
LO, HI = 0x40000400, 0x401d0000


def install(uc):
    from unicorn import UC_HOOK_CODE
    from unicorn import m68k_const as K
    from unicorn.m68k_const import UC_M68K_REG_A7

    def isret(uc_, r):
        """r follows a call: jsr abs, jsr (pc), jsr (an), bsr"""
        if not LO <= r < HI or r & 1:
            return False
        b = bytes(uc_.mem_read(r - 6, 6))
        return b[0:2] == b'\x4e\xb9' or b[2:4] == b'\x4e\xba' or (b[4] == 0x4e and 0x90 <= b[5] <= 0x97) \
            or b[2:4] == b'\x61\x00' or b[4] == 0x61 or (b[2] == 0x4e and 0xa8 <= b[3] <= 0xaf)

    def h(uc_, addr, size, user):
        sp = uc_.reg_read(UC_M68K_REG_A7)
        w = struct.unpack('>120I', bytes(uc_.mem_read(sp, 480)))
        chain = [w[0]] + [x for x in w[1:] if isret(uc_, x)]
        if LIST[addr].startswith('$'):
            print('[w] %s D %s A %s' % (LIST[addr], *(' '.join('%x' % uc_.reg_read(getattr(K, 'UC_M68K_REG_%s%d' % (c, i)))
                                                                 for i in range(8)) for c in 'DA')), flush=True)
            return
        print('[w] %-20s args %s  <- %s' % (LIST[addr], ' '.join('%x' % x for x in w[1:5]), ' '.join('%x' % x for x in chain[:9])),
              flush=True)
    for a in LIST:
        uc.hook_add(UC_HOOK_CODE, h, begin=a, end=a)
    # WATCHW=addr:bytes=name,...: every write there, with the value before and after, who wrote and in which task
    from unicorn import UC_HOOK_MEM_WRITE
    for w in filter(None, os.environ.get('WATCHW', '').split(',')):
        at, _, n = w.partition('=')
        at, _, size = at.partition(':')
        at, size = int(at, 16), int(size)

        def wrote(uc_, access, addr, n_, value, name, at=at, size=size):
            print('[w] WRITE %-12s %x := %x (was %s) pc %x task %x' % (name, addr, value & (1 << 8 * n_) - 1, bytes(uc_.mem_read(at, size)).hex(), uc_.reg_read(K.UC_M68K_REG_PC),
                                                                       struct.unpack('>I', bytes(uc_.mem_read(0x4664bcdc, 4)))[0]), flush=True)
        uc.hook_add(UC_HOOK_MEM_WRITE, wrote, user_data=n, begin=at, end=at + size - 1)


def main():
    snap = sys.argv[1]
    end = sys.argv[sys.argv.index('--save') + 1] if '--save' in sys.argv else None
    emu_card.patch()
    emu_card.load(snap + '.card')
    orig = t63b_live.install_more

    def more(m, args):
        orig(m, args)
        emu_card.attach(m.uc)
        install(m.uc)
    t63b_live.install_more = more
    from emu import live
    if os.environ.get('HOT') or os.environ.get('SKIP'):          # SKIP: semaphores never woken by force, on a snapshot that went on from a HOT one
        import sme_hot
        build = live.build

        def built(*a, **k):
            m, ev, st, pc, *more_ = build(*a, **k)
            if not os.environ.get('HOT'):
                ev['unblock_skip'].update(int(x, 16) for x in os.environ['SKIP'].split(','))
                return (m, ev, st, pc, *more_)
            return (m, ev, st, sme_hot.install(m.uc, os.environ['HOT'], pc, ev['unblock_skip']), *more_)
        live.build = built
    png = live.save_png

    def save_png(emu, path):
        print('[w] ---- ' + os.path.basename(path), flush=True)
        return png(emu, path)
    live.save_png = save_png
    try:
        return t63b_live.main()
    finally:
        if end:
            emu_card.save(end + '.card')
        w = [x for x in emu_card.log if x[0] != 'read']
        print('[w] card: %d reads, %d writes and trims, %d sectors held' % (len(emu_card.log) - len(w), len(w), len(emu_card.store)))


if __name__ == '__main__':
    sys.exit(main())
