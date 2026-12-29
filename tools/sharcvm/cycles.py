#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Where the time of an audio block goes: the simulator with a cycle model (cycles.h), by module or by function (28 Dec 2026,
its table of costs below).

    python3 tools/sharcvm/cycles.py RC9E fm13 [char=2] [over=127 fold=1] [--functions]

engine  a recipe of tools/dspsplice/build.py that has been built, or EEEE: Elektron's own
scene   fm13   the 13-voice FM chord of the emulator's dump, all effects on
        smpN   16 SAMPLER tracks, N of them sounding (engines with the sampler)
char, over, fold   the new reverb's CHAR (0 room, 1 hall, 2 spring), the drive on every track

Points are per cent of a block (666,667 cycles). Memory misses are counted apart: their price is not known. The model is within about three
points of the unit where both are known (cycles.h). sharcvm.c itself stays as it is: the hooks go into a copy (out/cycles/)."""
import bisect
import collections
import ctypes as C
import glob
import json
import os
import re
import sqlite3
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = ROOT / "out/cycles"
sys.dont_write_bytecode = True
sys.path[:0] = [str(ROOT / "tools/dspsplice"), str(HERE)]

WAITS = ["compute", "address", "frame", "branch", "loop", "bank"]
EVENTS = ["code miss", "code miss next", "ddr read miss", "ddr read next", "ddr write miss", "ddr write next", "l2 read miss", "l2 read next",
          "l2 write miss", "l2 write next", "written back", "other cache", "uncached", "accesses outside l1"]
COLS = ["instructions"] + WAITS + EVENTS
CORE = 1 + len(WAITS)
DATA = [COLS.index(e) for e in EVENTS[2:10]]
CODE = [COLS.index(e) for e in EVENTS[:2]]
LO1, HI1, LO2, HI2 = 0x120000, 0x1d0000, 0xb80000, 0xc00000
SPRD_W, OVER_W, ODRT_W, CHAR_W = 0x148, 0x168, 0x16a, 0xa1e         # words of the frame (the first three every 0x92 bytes, a track)

HOOKS = [   # (text of sharcvm.c, what takes its place); each must be there exactly once
    ("static int rd_bytes(vm_t *vm, uint32_t b, uint32_t n, uint64_t *out) {\n",
     "static inline void cy_note(uint32_t b, uint32_t n, int w);\nstatic int rd_bytes(vm_t *vm, uint32_t b, uint32_t n, uint64_t *out) {\n    cy_note(b, n, 0);\n"),
    ("static int wr_bytes(vm_t *vm, uint32_t b, uint32_t n, uint64_t v) {\n",
     "static int wr_bytes(vm_t *vm, uint32_t b, uint32_t n, uint64_t v) {\n    cy_note(b, n, 1);\n"),
    ("static inline int is_mul(int op) { return op >= OP_MUL && op <= OP_R2MR; }\n",
     "static inline int is_mul(int op) { return op >= OP_MUL && op <= OP_R2MR; }\n#include \"cycles.h\"\n"),
    ("int *iupd_idx, int sim) {\n", "int *iupd_idx, int sim) {\n    cy_bus = m->ireg >= 8 && m->mode != AM_ABS;\n"),
    ("if (!sim && c == 31 && !vm->no_fast &&", "if (!cy_on && !sim && c == 31 && !vm->no_fast &&"),
    ("        if (!counted) l->term = (uint8_t)in->c;\n        return; }\n",
     "        if (!counted) l->term = (uint8_t)in->c;\n        { uint32_t b = in->pc < 0xb80000u ? in->pc * 2 : 0x20000000u + (in->pc - 0xb80000u) * 2; uint8_t *p = mptr(vm, b + 2, 2);\n"
     "          l->fast = p ? (p[0] >> 7) & 1 : 0; l->ins0 = cy_ins; }\n        return; }\n"),
    ("        xfer_t x = {0, 0, 0, 0, 0};\n        exec_insn(vm, in, &x);\n",
     "        xfer_t x = {0, 0, 0, 0, 0};\n        cy_nacc = 0;\n        exec_insn(vm, in, &x);\n"),
    ("            if (in->kind == K_IDLE) return ST_IDLE;\n            continue;\n        }\n        /* loop end */\n",
     "            if (cy_on) cy_step(vm, in, pc, 1, x.delayed, x.target, 0, 0);\n            if (in->kind == K_IDLE) return ST_IDLE;\n"
     "            continue;\n        }\n        int cy_done = 0, cy_fast = 0;\n        /* loop end */\n"),
    ("            if (done) { vm->lsp--; uint32_t t;", "            if (done) { cy_done = 1; cy_fast = l->counted && l->fast && cy_ins - l->ins0 >= 10; vm->lsp--; uint32_t t;"),
    ("        vm->pc = next;\n        if (UNLIKELY(in->kind == K_IDLE)) return ST_IDLE;\n",
     "        vm->pc = next;\n        if (cy_on) cy_step(vm, in, pc, 0, 0, 0, cy_done, cy_fast);\n        if (UNLIKELY(in->kind == K_IDLE)) return ST_IDLE;\n"),
]
TAIL = """
void cy_start(int on) { cy_on = on; if (!cy_cnt) cy_cnt = calloc(NPC, sizeof *cy_cnt); }
void cy_clear(void) { if (cy_cnt) memset(cy_cnt, 0, NPC * sizeof *cy_cnt); cy_now = cy_ins = 0; memset(cy_rdyI, 0, sizeof cy_rdyI); memset(cy_rdyM, 0, sizeof cy_rdyM); cy_nfp[0] = cy_nfp[1] = 0; }
uint64_t cy_cycles(void) { return cy_now; }
uint32_t cy_npc(void) { return NPC; }
uint32_t *cy_table(void) { return (uint32_t *)cy_cnt; }
"""


def library():
    """the simulator with the model, and vm.py turned to it"""
    import vm as V
    lib, src = OUT / "libcycles.dylib", [HERE / f for f in ("sharcvm.c", "sharcvm.h", "cycles.h", "cycles.py")]
    if not lib.exists() or lib.stat().st_mtime < max(f.stat().st_mtime for f in src):
        OUT.mkdir(parents=True, exist_ok=True)
        c, h = src[0].read_text(), src[1].read_text()
        for a, b in HOOKS:
            assert c.count(a) == 1, ("sharcvm.c has changed under the model's hooks", c.count(a), a[:70])
            c = c.replace(a, b)
        a = "uint8_t term, counted, pad[2];\n} loop_t;"
        assert h.count(a) == 1
        (OUT / "sharcvm.c").write_text(c + TAIL)
        (OUT / "sharcvm.h").write_text(h.replace(a, "uint8_t term, counted, fast, pad; uint64_t ins0;\n} loop_t;"))
        (OUT / "cycles.h").write_text(src[2].read_text())
        tmp = OUT / f"lib{os.getpid()}.dylib"
        subprocess.check_call(["cc", "-O2", "-Wno-unused-function", "-Wno-unused-parameter", "-Wno-unused-variable", "-ffp-contract=off", "-shared",
                               "-fPIC", "-o", str(tmp), str(OUT / "sharcvm.c")])
        tmp.replace(lib)
    V.LIB, V.build_lib = lib, lambda force=False: None


def pc_of(i):
    return LO1 + i if i < HI1 - LO1 else LO2 + i - (HI1 - LO1)


def scene(name, what, over=0, fold=0, char=None, warm=60):
    """an engine that has played the scene for warm blocks -> (the machine, its build record, run(machine, blocks))"""
    import build as B
    import verify_sfp1 as P
    n = int(re.sub(r"\D", "", what) or 0)
    rec = B.RECIPES.get(name, {})
    f = [f for f in rec.get("fills_sym", []) if f[1] == "smp_eng_bytes"]
    if f:
        os.environ["SMP_ENG_AT"] = hex(f[0][0][0])
    for k in ("SMP_DIR1K", "SMP_CYCLE"):
        if k in rec.get("cdefs", []):
            os.environ[k] = "1"
    import verify_smp1 as S1
    import verify_smp4 as V4
    S1.POOL = V4.POOL
    d, info = S1.make(name)
    d.vm.write(V4.POOL, V4.pool_bytes(V4.test_samples()))
    for r in range(16 if name != "EEEE" else 0):
        for at, x in ((SPRD_W, 32 << 8), (OVER_W, over << 8), (ODRT_W, 0x100 * fold)):
            struct.pack_into("<H", d.frame, at + 0x92 * r, x)
    if char is not None:
        struct.pack_into("<H", d.frame, CHAR_W, char << 8)
    k = V4.K(play=3, samp=1, loop=20.0)
    voices = (lambda b: [V4.set_voice(d.frame, v, 60 << 8, k, b == 0 and v < n) for v in range(16)]) if what.startswith("smp") else (lambda b: None)
    for b in range(warm):
        voices(b)
        P.run(d, 1)
    return d, info, P.run


def ours(name, info):
    """our functions in a build: sorted (address, name, file)"""
    import elf
    lab, out = re.compile(r"^\s*([A-Za-z_][A-Za-z_0-9]*)\.:"), {}
    for d in glob.glob(f"{ROOT}/out/{name}/{name}-dsp/build/funcmap-t38_*"):
        if d.endswith("-src"):
            continue
        e = elf.read_elf(d + "/f.dxe")
        for s in glob.glob(d + "/*.s"):
            for m in map(lab.match, open(s) if not s.endswith("/ext.s") else ()):
                if m and m.group(1) + "." in e.symbols:
                    out[e.symbols[m.group(1) + "."]] = (m.group(1), s.split("/")[-1])
    for k, v in info["symbols"].items():
        out.setdefault(int(v, 16), (k, "?"))
    return sorted((a, *x) for a, x in out.items() if LO1 < a < HI1 or LO2 <= a < HI2)


def measure(name, what, blocks=20, **kw):
    """-> (cycles a block, {module: counts}, {function: counts}); counts by COLS, a block"""
    library()
    d, info, run = scene(name, what, **kw)
    lib = d.vm.lib
    lib.cy_cycles.restype, lib.cy_table.restype, lib.cy_npc.restype = C.c_uint64, C.POINTER(C.c_uint32), C.c_uint32
    lib.cy_start(0)
    lib.cy_clear()
    lib.cy_start(1)
    run(d, blocks)
    lib.cy_start(0)
    n, w = lib.cy_npc(), len(COLS)
    t = memoryview((C.c_uint32 * (n * w)).from_address(C.addressof(lib.cy_table().contents))).cast("B").cast("I")
    mine = ours(name, info) if info else []
    keys = [a for a, _, _ in mine]
    sw = lambda x: x // 2 if x < 0x400000 else LO2 + (x - 0x20000000) // 2      # noqa: E731
    regions = [tuple(sw(int(x, 16)) for x in r["core"].split("-")) for r in (info or {"layout_check": {"rows": []}})["layout_check"]["rows"] if "sw_code" in r["what"]]
    db = sqlite3.connect(f"file:{ROOT}/vendor/digikit/out/sharcdb/dn2-1.12.sqlite?mode=ro", uri=True)
    ent = sorted(e for e, in db.execute("select entry_sw from functions where image like 'dn2-1.12%'"))
    mods, fns = collections.defaultdict(lambda: [0.0] * w), collections.defaultdict(lambda: [0.0] * w)
    for i in range(n):
        if not t[i * w]:
            continue
        pc = pc_of(i)
        if any(a <= pc < b for a, b in regions):
            _, fn, f = mine[max(0, bisect.bisect_right(keys, pc) - 1)]
            m = re.sub(r"(@c\d)?\.s$", "", f)
        else:
            m, fn = "Elektron", "%#x" % ent[max(0, bisect.bisect_right(ent, pc) - 1)]
        for r in (mods[m], fns[f"{m}: {fn}"]):
            for k in range(w):
                r[k] += t[i * w + k] / blocks
    return lib.cy_cycles() / blocks, mods, fns


def main():
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    cyc, mods, fns = measure(a[0], a[1], **{k: int(v) for k, v in (x.split("=") for x in a[2:])})
    tot = [sum(r[k] for r in mods.values()) for k in range(len(COLS))]
    print(f"{' '.join(a)}: {cyc:.0f} cycles a block = {cyc / 6666.67:.1f} points, of them {tot[0]:.0f} instructions, waits "
          + ", ".join(f"{k} {tot[1 + i]:.0f}" for i, k in enumerate(WAITS)))
    print(f"besides: {sum(tot[k] for k in DATA):.0f} data lines and {sum(tot[k] for k in CODE):.0f} code lines fetched from outer memory, "
          f"{tot[COLS.index('written back')]:.0f} written back; 1 point for every {6666.67:.0f} cycles that costs")
    for title, t, top in (("module", mods, 40), ("function", fns, 40 if "--functions" in sys.argv else 0)):
        for k, r in sorted(t.items(), key=lambda x: -sum(x[1][:CORE]))[:top]:
            print(f"  {k[:46]:46s} {sum(r[:CORE]) / 6666.67:6.2f} points {sum(r[:CORE]):8.0f} cycles {r[0]:8.0f} instructions {sum(r[k] for k in DATA):5.0f} data {sum(r[k] for k in CODE):4.0f} code lines")


if __name__ == "__main__":
    main()
