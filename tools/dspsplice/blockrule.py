#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The chip's rule that cost us the new reverb for a day (notes/MR04-new-mrb.md section 16): "Code segments should not be placed in block1
and block2 when data caches are enabled in those blocks" (PRM 8-2). The DM cache lies at the end of L1 block 1, the PM cache at the end of
block 2; a miss in the one is looked up in the other (PRM 8-8) and collides with the fetch of code that lies there. On our unit an instruction two to
seven places behind such a miss was lost, now and then, or taken for an illegal one.

Our code regions c1 to c5 lie in those two blocks, and most of what is in them works on L1 data alone, which is harmless. So the rule, as
checked here in sharcvm over whole blocks of the engine: **no instruction in L1 block 1 or 2 misses the cache** on L2 or DDR (what always hits is
listed, and should go some day: sf_copy32 and one read each in the drive's two shapes take what Elektron's code has just written).

    python3 tools/dspsplice/blockrule.py NAME [NAME ...]        exit 1 if any does; what it finds is listed by routine

Scenes: sixteen SAMPLER voices, the drive on FOLD, every effect on, from the engine's first block; the reverb's three characters, its
start and its clearing; every reverb knob moved. Misses: of the 16 KB DM cache as Elektron sets it up, two ways, 64-byte lines, in a simple
model that sees every access of the engine to L2 and DDR."""
import collections
import ctypes as C
import json
import struct
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.dont_write_bytecode = True
sys.path[:0] = [str(HERE), str(ROOT / "tools/sharcvm")]
BLOCKS = 150


def rule(vm, on=None):
    if on is not None:
        vm.lib.vm_set_block_rule(vm.h, on)
        return None
    a = [(C.c_uint32 * 1024)() for _ in range(5)]
    n = vm.lib.vm_get_block_rule(vm.h, *a)
    return [tuple(x[i] for x in a) for i in range(n)]


def scene(j):
    name, char = j
    import os
    import build as B
    import cycles as CY
    rec = B.RECIPES.get(name, {})
    f = [f for f in rec.get("fills_sym", []) if f[1] == "smp_eng_bytes"]
    if f:
        os.environ["SMP_ENG_AT"] = hex(f[0][0][0])
    for k in ("SMP_DIR1K", "SMP_CYCLE", "SMP_MULTI"):
        if k in rec.get("cdefs", []):
            os.environ[k] = "1"
    import verify_sfp1 as P
    import verify_smp1 as S1
    import verify_smp4 as V4
    S1.POOL = V4.POOL
    d, info = S1.make(name)
    d.vm.write(V4.POOL, V4.pool_bytes(V4.test_samples()))
    if "MB2_PROBE" in rec.get("cdefs", []):
        d.vm.map_zero_page(0x9cf00000, 0x100000)
    for r in range(16):
        for at, x in ((CY.SPRD_W, 32 << 8), (CY.OVER_W, 100 << 8), (CY.ODRT_W, 0x100)):
            struct.pack_into("<H", d.frame, at + 0x92 * r, x)
    struct.pack_into("<H", d.frame, CY.CHAR_W, char << 8)
    import verify_eeem as E
    w = E.FB.FRAME_WORDS
    k = V4.K(play=3, samp=1, loop=20.0)
    rule(d.vm, 1)
    for b in range(BLOCKS):
        for v in range(16):
            V4.set_voice(d.frame, v, 60 << 8, k, b == 0)
        if b >= 90:                                 # every reverb knob on its way; for a test build's twin PRE at 127 from the start
            for i, x in enumerate(("REV_DEC", "REV_GAIN", "REV_HPF", "REV_LPF")):
                struct.pack_into("<H", d.frame, w[x], ((40 + 7 * i + b) % 127) << 8)
        struct.pack_into("<H", d.frame, w["REV_PRE"], (127 if "MB2_PROBE" in rec.get("cdefs", []) else 20 if b < 90 else b % 100) << 8)
        P.run(d, 1)
    return char, rule(d.vm), info


def main():
    bad = 0
    for name in sys.argv[1:]:
        hits, miss, info = collections.Counter(), collections.Counter(), None
        where = {}
        with ProcessPoolExecutor(3) as ex:
            for char, rows, info in ex.map(scene, [(name, c) for c in (0, 1, 2)]):
                for pc, a, n, wr, ms in rows:
                    hits[pc, wr] += n
                    miss[pc, wr] += ms
                    where[pc, wr] = a
        lab = sorted({(int(v, 16), k) for k, v in info["symbols"].items() if int(v, 16) > 0x100000} | {(int(f["sw"], 16), f["function"]) for f in info["functions"]})
        by = collections.defaultdict(lambda: [0, set(), set(), 0])
        for (pc, wr), n in hits.items():
            k = max((x for x in lab if x[0] <= pc), default=(0, "Elektron's"))
            r = by[k[1] if pc - k[0] < 0x4000 else "Elektron's"]
            r[0] += n
            r[3] += miss[pc, wr]
            r[1].add(pc)
            r[2].add(("write" if wr else "read") + (" DDR" if where[pc, wr] >= 0x80000000 else " L2"))
        ours = sum(r[0] for r in by.values())
        lost = sum(r[3] for r in by.values()) / 3 / BLOCKS
        print(f"{name}: " + ("ok, no code in L1 blocks 1 and 2 touches cached memory" if not by else f"ok, but {ours / 3 / BLOCKS:.0f} accesses a block from L1 blocks 1 and 2; all of them hit the cache"
                             if not lost else f"BROKEN, {ours / 3 / BLOCKS:.0f} accesses a block from L1 blocks 1 and 2, {lost:.1f} of them misses"))
        for k, r in sorted(by.items(), key=lambda x: -x[1][0]):
            print(f"   {k:20s} at block {'1' if min(r[1]) * 2 < 0x2f0000 else '2'}: {len(r[1])} instruction(s), {r[0] / 3 / BLOCKS:.1f} a block, {r[3] / 3 / BLOCKS:.2f} of them misses: {', '.join(sorted(r[2]))}")
        bad += lost > 0
    return bad


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
