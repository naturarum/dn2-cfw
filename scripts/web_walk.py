#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The walks for the web patcher's tour (tools/patcher/web/tour.js, 0.7) on a machine booted with scripts/web_card.py's +Drive: scripts/sm61_watch.py, with the
sound engine's part played here. The emulator has none, so nothing ever counts as loaded there; here what sample-machine's page asks sample-store for is
answered as on a unit that has loaded its sounds: a used slot is loaded, a multi-sample's table is the one its pack has, and track 1's voices play the notes
of SCENES, another scene for every picture. Everything else is the build's own code: the pages, the lists, the names, the waveforms from the +Drive.

    WALKER=web_walk scripts/hot_walk.sh NAME SCRIPT
"""
import json
import os
import pickle
import struct
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sm61_watch as W  # noqa: E402

LOADED, LIST, HEADS, MVOICE, TRACK, OURS = 3, 0x46840000, 0x46801080, 0x46801100, 0x40288305, 0x5f000000
STRINGS, KIT = 11, 12                        # their numbers in web_card.py's library
ZONES = {STRINGS: [(0 if k == 24 else k - 1, 127 if k == 96 else k + 1, a, b) for k in range(24, 97, 3) for a, b in ((0, 49), (50, 99), (100, 127))],
         KIT: [(36 + i, 36 + i, 0, 127) for i in range(8)]}
# the keys that sound, with their velocity layer (0 soft, 1, 2 hard); and where SAMPLER's playheads are, of 1
SCENES = [([], [0.10]), ([(45, 1), (57, 1), (60, 0)], [0.18]), ([(45, 1), (57, 1), (60, 0), (64, 0)], [0.27, 0.08]), ([(41, 2), (57, 1), (60, 1), (65, 0)], [0.38, 0.16]),
          ([(48, 1), (55, 1), (60, 1), (67, 2)], [0.50, 0.28]), ([(43, 2), (59, 1), (62, 0), (67, 1), (74, 2)], [0.62, 0.40])]
picture = [0]
MAP = sys.argv[sys.argv.index('--map') + 1] if '--map' in sys.argv else ''       # (the runner takes it out of the arguments)


def install(uc, orig=W.install):
    orig(uc)
    from unicorn import UC_HOOK_CODE
    from unicorn.m68k_const import UC_M68K_REG_A7, UC_M68K_REG_D0, UC_M68K_REG_PC
    m = json.load(open(MAP))
    uc.mem_map(OURS, 0x10000)
    table = {}
    for i, (num, zones) in enumerate(ZONES.items()):
        table[num] = OURS + 0x4000 * i
        uc.mem_write(table[num], struct.pack('<4I', 0x314D5744, 0, len(zones), 0) + bytes(48) + b''.join(bytes(z) + bytes(28) for z in zones))
    u16 = lambda a: struct.unpack('>H', bytes(uc.mem_read(a, 2)))[0]

    def args(n):
        sp = uc.reg_read(UC_M68K_REG_A7)
        return struct.unpack('>%dI' % (n + 1), bytes(uc.mem_read(sp, 4 * n + 4)))

    def answer(name, f):                     # the function's answer, in its place
        def h(uc_, addr, size, user):
            ret, a = args(1)
            uc.reg_write(UC_M68K_REG_D0, f(a) & 0xffffffff)
            uc.reg_write(UC_M68K_REG_A7, uc.reg_read(UC_M68K_REG_A7) + 4)
            uc.reg_write(UC_M68K_REG_PC, ret)
        uc.hook_add(UC_HOOK_CODE, h, begin=int(m[name], 16), end=int(m[name], 16))
    place = lambda num: 0x10000 + (num << 20)
    answer('sms_state', lambda n: LOADED if u16(LIST + 32 * n) else 0)
    answer('sms_num_state', lambda num: LOADED)
    answer('sms_place', place)
    answer('sms_zones', lambda num: table.get(num, 0))
    shapes = {}                              # a sample's outline: read by the loader when it has nothing to load, so never here
    for num, b in pickle.load(open(os.path.join(os.path.dirname(os.path.dirname(MAP)), 'emu', 'card.pickle.outlines'), 'rb')).items():
        shapes[num] = OURS + 0x8000 + 256 * num
        uc.mem_write(shapes[num], b)
    answer('sms_outline', lambda num: shapes.get(num, 0))

    def voices(uc_, addr, size, user):       # before the page looks at what the voices play
        _, track, num = args(2)
        keys, heads = SCENES[picture[0] % len(SCENES)]
        z = ZONES.get(num)
        play = [(1000 + 7 * v, 0, next((i for i, q in enumerate(z) if q[0] <= k <= q[1] and (len(z) < 20 or i % 3 == layer)), 0), k) for v, (k, layer) in enumerate(keys)] if z else []
        frames = struct.unpack('>I', bytes(uc.mem_read(0x46900000 + ENT * num + FRAMES, 4)))[0] if num and not z else 0
        w = [0] * 32
        for v, (pos, _, zone, k) in enumerate(play):
            w[2 * v] = 0x8000000 | pos >> 1
            uc.mem_write(MVOICE + 8 * v, struct.pack('>II', num | k << 16, zone))
            uc.mem_write(TRACK + 0x14 * v, bytes([track & 255]))
        if frames:
            for v, x in enumerate(heads):
                w[2 * v], w[2 * v + 1] = 0x8000000 | int(x * frames) >> 1, place(num) >> 9
                uc.mem_write(TRACK + 0x14 * v, bytes([track & 255]))
        uc.mem_write(HEADS, struct.pack('>32I', *w))
    for name in ('msm_lit', 'smp_heads'):
        uc.hook_add(UC_HOOK_CODE, voices, begin=int(m[name], 16), end=int(m[name], 16))


def entry():
    """the size of an entry of SMS_INDEX and where its frames lie, from store.h"""
    import re
    t = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'vendor/elekloader/examples/sample-store-dn2/store.h')).read()
    body = re.sub(r'/\*.*?\*/', '', re.search(r'struct sms_ent \{(.*?)\n\};', t, re.S).group(1), flags=re.S)
    at, frames = 0, None
    for typ, names in re.findall(r'(\w+)\s+([^;]+);', body):
        s = {'u32': 4, 'u16': 2, 'u8': 1, 'char': 1, 's32': 4, 's8': 1}[typ]
        for n in names.split(','):
            n = n.strip()
            k = re.match(r'(\w+)(?:\[(\w+)\])?', n)
            at = at + s - 1 & -s
            if k.group(1) == 'frames':
                frames = at
            at += s * (int(k.group(2), 0) if k.group(2) else 1)
    return at + 3 & -4, frames


ENT, FRAMES = entry()

if __name__ == '__main__':
    from emu import live
    save = live.save_png

    def save_png(emu, path):                 # each picture is a scene of its own from here on
        r = save(emu, path)
        picture[0] += 1
        return r
    live.save_png = save_png
    W.install = install
    sys.exit(W.main())
