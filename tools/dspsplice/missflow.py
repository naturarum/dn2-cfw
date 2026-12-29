#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""What the reverb does in external memory (DDR), instruction by instruction, in sharcvm (28 Dec 2026, notes/MR04-new-mrb.md sections 12, 13).

    python3 tools/dspsplice/missflow.py RC9E [CHAR ...]        CHAR 0 room, 1 hall, 2 spring; all three by default

On the unit the DSP raised false illegal-opcode alarms and lost its way at accesses to the reverb's working data in DDR, the first of them a
write that misses the 16 KB DM cache with a jump right behind it. No emulator models that. So the rule, checked here on what runs:
  1  only the hand-written loops (mvk_*, msk_*) touch DDR, no compiled code;
  2  at least NEAR instructions lie between an access to DDR and the next flush of the pipeline: a jump, call or return that is taken, or
     the end of a loop of type 0.
Also printed: how many accesses miss in a 16 KB, two-way cache with 64-byte lines. Exit 1 if a rule is broken."""
import bisect
import collections
import json
import re
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.dont_write_bytecode = True
sys.path[:0] = [str(HERE), str(ROOT / "tools/sharcvm")]
NEAR = 6
ACC = re.compile(r"(?:DM|PM)\((I\d+)(?:, (M\d+)\)(?: u=(\d))?|\s*([+-])\s*(0x[0-9a-f]+|\d+)\))|(?:DM|PM)\((0x[0-9a-f]+)\)")
FLOW = ("8a", "9a", "9b", "10a", "11a", "11c", "25a")


def decode(name):
    """{pc: (parcels, form, function, [(index register, modifier, u, offset, address, write)])}, {end of a loop of type 0}"""
    import audit as A
    odir = ROOT / f"out/{name}/{name}-dsp"
    info = json.loads((odir / "build.json").read_text())
    lab = sorted({(int(v, 16), k) for k, v in info["symbols"].items()} | {(int(f["sw"], 16), f["function"]) for f in info["functions"]})
    keys = [a for a, _ in lab]
    out, slow = {}, set()
    for s, _ in A.our_code(odir):
        for pc, d in A.decode_section(s):
            try:
                mn = A.sharcfn.render_instruction(pc, d, A._NoMem(), set(), collections.Counter(), [])[0]
            except Exception:  # noqa: BLE001
                mn = ""
            acc = [(m.group(1), m.group(2), m.group(3), int(m.group(5), 0) * (-1 if m.group(4) == "-" else 1) if m.group(5) else 0,
                    int(m.group(6), 16) if m.group(6) else None, bool(re.match(r"\s*= ", mn[m.end():]))) for m in ACC.finditer(mn)]
            f = d.type_name.split("_")[0]
            if f == "12a" and not d.raw & 0x800000:
                rel = (d.fields.get("reladdr[22:16]", 0) << 16) | d.fields.get("reladdr[15:0]", 0)
                slow.add(pc + rel)
            out[pc] = (d.length_bytes // 2, f, lab[max(0, bisect.bisect_right(keys, pc) - 1)][1], acc)
    return out, slow


def trace(name, knobs, blocks, events=None):
    """run the reverb from power-on; -> [(pc, [(address, write)])] of its call in each of the blocks asked for"""
    import verify_mrb2 as M
    from vm import ST_DECODE
    E = M.E
    M.use(name, name)
    E.setup()
    ins, slow = decode(name)
    run = E.Run("EEEM", E.base_words(knobs))
    run.prime_image()
    src, FB, res = E.source("mixed", max(blocks), 3), E.FB, {}
    s32 = lambda v: v - (1 << 32) if v & 0x80000000 else v      # noqa: E731

    def step(out):
        vm = run.vm
        vm.lib.vm_set_stop(vm.h, E.REV_RET)
        while vm.pc != E.REV_RET:
            pc, a = vm.pc, []
            for ir, mr, u, off, ab, wr in ins[pc][3] if pc in ins else ():
                if ab is None:
                    iv = vm.reg(ir)
                    ab = iv if mr and u != "0" else iv + 4 * (s32(vm.reg(mr)) if mr else off)
                if ab & 0xffffffff >= 0x80000000:
                    a.append((ab & 0xffffffff, wr))
            out.append((pc, a))
            st = vm.lib.vm_run(vm.h, 1)
            while st == ST_DECODE:
                vm.decode_into(vm.pc)
                st = vm.lib.vm_run(vm.h, 1)
    for b in range(max(blocks)):
        for w, v in (events or {}).get(b + 1, {}).items():
            struct.pack_into("<H", run.r.d.frame, FB.FRAME_WORDS[w], v << 8)
        if b + 1 not in blocks:
            run.block(*src[b], b)
            continue
        vm, d, (L, R) = run.vm, run.r.d, src[b]
        struct.pack_into("<30H", d.frame, E.G["V2"].TAIL, *E.G["V2"].tail_words(1 + b, run.tail))
        vm.write(FB.RX_BASE + 0x1000 * vm.rd32(FB.SPI_HALF), bytes(d.frame))
        vm.write(FB.CODEC_IN + 0x100 * vm.rd32(FB.DMA_HALF), b"".join(FB.q31(x).to_bytes(4, "little") for p in zip(L, R) for x in p))
        out = res[b + 1] = []
        run.r._call_probed([(E.REV_CALL, lambda: step(out))])
    return ins, slow, res


def judge(name, char, blocks=(1, 2, 35, 36, 37, 38, 39, 40, 41, 44, 45, 52), knobs=None):
    ins, slow, res = trace(name, knobs or dict(PRE=20, DEC=100, CHAR=char, SIZE=40, HPF=0, TONE=127), set(blocks))
    foreign, near, n = collections.Counter(), collections.Counter(), collections.Counter()
    cache = [[] for _ in range(128)]
    least = 99
    for b, t in sorted(res.items()):
        flush = [i for i in range(len(t) - 1) if t[i][0] in ins and t[i + 1][0] != t[i][0] + ins[t[i][0]][0]
                 and (ins[t[i][0]][1] in FLOW or ins[t[i][0]][1] in ("25c", "21c") or t[i][0] in slow)]
        # a delayed branch flushes from its own place, two instructions before the flow changes
        flush = sorted({i - 2 if ins[t[i][0]][1] in ("25c", "21c", "16a") else i for i in flush})
        for i, (pc, acc) in enumerate(t):
            for a, wr in acc:
                n["accesses"] += 1
                s = cache[(a >> 6) & 127]
                hit = a >> 6 in s
                if hit:
                    s.remove(a >> 6)
                s.append(a >> 6)
                del s[:-2]
                n["writes that miss" if wr else "reads that miss"] += not hit
                fn = ins[pc][2]
                if not fn.startswith(("mvk_", "msk_")):
                    foreign[f"{fn} at {pc:#x} -> {a:#x}"] += 1
                k = bisect.bisect_left(flush, i)
                dist = flush[k] - i if k < len(flush) else 99
                least = min(least, dist)
                if dist < NEAR:
                    near[f"{fn} at {pc:#x} -> {a:#x}: {dist} before the flow changes"] += 1
    return dict(ok=not foreign and not near, blocks=len(res), **n, least_distance=least,
                compiled_code_in_ddr=len(foreign), examples=list(foreign)[:3], too_near=len(near), examples_near=list(near)[:3])


def main():
    name, chars = sys.argv[1], [float(x) for x in sys.argv[2:]] or [0.0, 1.0, 2.0]
    bad = 0
    for c in chars:
        r = judge(name, c)
        bad += not r["ok"]
        print("PASS" if r["ok"] else "FAIL", f"{name} CHAR {c:g}", json.dumps({k: v for k, v in r.items() if k != "ok"}))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
