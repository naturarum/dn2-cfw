#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""MRB 2 with the illegal-opcode alarm switched off (recipes RC9F, RC9G, MS4A, MS5A) and, in a test build, its twin (MS4P, MS5P), in the whole DSP image in
sharcvm (notes/MR04-new-mrb.md section 15). The simulator raises no alarm by itself, so it is raised by hand: the latch and the chip's record
are set at an instruction inside the reverb.

    python3 tools/dspsplice/verify_mask.py MS4P [--only mask,record,twin,flip,off]

(mask)    bit 4 of IMASK is 0 from the reverb's first instruction on, in every block, though it was 1; no other bit of IMASK or IRPTL changes
(record)  an alarm inside: counted once, its place kept, the record wiped, the latch left alone; every sample as without it
(twin)    PRE 127, each of the three reverbs: both start anew, every block compared, none differs, though they lie in different memory
(flip)    one low bit of one sample changed in the twin's ring: found when it is heard, with the sample and both values
(off)     PRE 126: no twin, and the reverb as MS4A's
"""
import ctypes as C
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
import verify_mrb2 as M  # noqa: E402

E = M.E
LOG, ILLOP, MASK0 = 0x2e5d50, 0x300ec, 0xc0008d9b
AT = 0x0118a5ba


def rig(name, knobs, nb, seed=11):
    M.use(name, name)
    E.setup()
    run = E.Run("EEEM", E.base_words(knobs))
    run.prime_image()
    if name.endswith("P"):
        run.vm.map_zero_page(0x9cf00000, 0x100000)         # the last MB of the sample memory
    info = json.loads((ROOT / f"out/{name}/{name}-dsp/build.json").read_text())
    return run, {k: int(v, 16) for k, v in info["symbols"].items()}, E.source("mixed", nb, seed)


def hook(run, pcs):
    """extra stops in the block handler, in the order they are passed"""
    old = run.r._call_probed

    def call(probes):
        head = [p for p in probes if p[0] != E.REV_RET]
        i = next(k for k, p in enumerate(probes) if p[0] == E.REV_RET)
        return old(head[:i] + pcs() + probes[i:])
    run.r._call_probed = call


def record(vm, v=None):
    """the chip's record register, a core register in the simulator"""
    if v is None:
        vm.lib.vm_mmr_get.restype = C.c_uint32
        return vm.lib.vm_mmr_get(vm.h, C.c_uint32(ILLOP))
    vm.lib.vm_mmr_set(vm.h, C.c_uint32(ILLOP), C.c_uint32(v))


def log(run):
    return [run.vm.rd32(LOG + 4 * i) for i in range(32)]


def t_mask(name):
    run, sym, src = rig(name, dict(E.INIT, CHAR=1), 60)
    vm, seen = run.vm, []
    vm.set_reg("IMASK", MASK0)
    vm.set_reg("IRPTL", 0x20)
    hook(run, lambda: [(sym["mrb2_glue_run"], lambda: seen.append((vm.reg("IMASK"), vm.reg("IRPTL")))),
                       (sym["mrb2_process"], lambda: seen.append((vm.reg("IMASK"), vm.reg("IRPTL"))))])
    for b in range(60):
        run.block(*src[b], b)
        if b % 7 == 3:                              # somebody sets it again: off in the next block all the same
            vm.set_reg("IMASK", vm.reg("IMASK") | 0x10)
    ok = all(m == MASK0 & ~0x10 and i == 0x20 for m, i in seen) and len(seen) == 120
    return ok, dict(calls=len(seen), imask=sorted({hex(m) for m, _ in seen}), irptl=sorted({hex(i) for _, i in seen}))


def t_record(name):
    outs, info = [], {}
    for raised in (False, True):
        run, sym, src = rig(name, dict(E.INIT, CHAR=1), 90)
        vm, out, hits = run.vm, [], [0]
        vm.set_reg("IMASK", MASK0)

        def fire():
            if raised and blk[0] in (50, 51, 77):
                vm.set_reg("IRPTL", vm.reg("IRPTL") | 0x10)
                record(vm, AT + blk[0])
                hits[0] += 1
        blk = [0]
        hook(run, lambda: [(sym["mvk_line"], fire)] if blk[0] >= 45 else [])
        for b in range(90):
            blk[0] = b
            out.append(run.block(*src[b], b)["out"])
        outs.append(out)
        lg = log(run)
        info[raised] = dict(count=lg[0], last=hex(lg[1]), record=record(vm), latch=vm.reg("IRPTL") >> 4 & 1, hits=hits[0], reply=hex(vm.rd32(0x2c49d8)))
        if name.endswith("P"):
            info[raised].update(first=hex(lg[2]), places=[(hex(lg[i]), lg[i + 1]) for i in range(16, 32, 2) if lg[i]])
    a, b = info[False], info[True]
    ok = outs[0] == outs[1] and a["count"] == 0 and b["count"] == 3 and b["last"] == hex(AT + 77) and b["record"] == 0 and b["latch"] == 1 and b["reply"] == hex(AT + 77)
    if name.endswith("P"):
        ok = ok and b["first"] == hex(AT + 50) and b["places"] == [(hex(AT + k), 1) for k in (50, 51, 77)]
    return ok, dict(samples_equal=outs[0] == outs[1], **{"raised" if k else "quiet": v for k, v in info.items()})


def twin(name, char, nb, flip=None):
    run, sym, src = rig(name, dict(E.INIT, PRE=127, CHAR=char, DEC=80), nb)
    info = json.loads((ROOT / f"out/{name}/{name}-dsp/build.json").read_text())
    slot, n, rings, m = M.places(info)
    ring = 0x9cf00018 + n if name == "MS4P" else 0x9cf00040       # the twin's first ring
    nz, last = 0, None
    for b in range(nb):
        if flip == b:                               # the lowest bit but eight of one sample that the twin wrote in the block before
            now = run.vm.read(ring, 4 * 3680)       # its first line's ring
            k = next(i for i in range(0, len(now), 4) if now[i:i + 4] != was[i:i + 4] and any(now[i:i + 4]))
            a = ring + k
            run.vm.wr32(a, run.vm.rd32(a) ^ 0x100)
        if flip == b + 1:
            was = run.vm.read(ring, 4 * 3680)
        c = run.block(*src[b], b)
        nz += any(c["out"])
        last = c
    lg = log(run)
    return dict(on=lg[4], compared=lg[8], differ=lg[9], first=lg[10], sample=lg[11], a=hex(lg[12]), b=hex(lg[13]), blocks_with_sound=nz, instructions=last["rev_n"])


def t_twin(a):
    name, char = a
    r = twin(name, char, 640)
    return r["on"] == 1 and r["compared"] == 639 and r["differ"] == 0 and r["blocks_with_sound"] > 150, r


def t_flip(name):
    r = twin(name, 1, 760, flip=600)
    return r["differ"] > 0 and r["first"] >= 598 and r["a"] != r["b"], r


def t_off(name):
    outs = []
    for n in (name, name[:-1] + "A"):
        run, sym, src = rig(n, dict(E.INIT, PRE=126, CHAR=1), 120)
        outs.append([run.block(*src[b], b)["out"] for b in range(120)])
        if n == name:
            lg = log(run)
    return outs[0] == outs[1] and lg[4] == 0 and lg[8] == 0, dict(samples_equal=outs[0] == outs[1], blocks=120, twin=lg[4])


def job(j):
    f, a = j
    return f, a, *globals()[f](a)


def main():
    name = sys.argv[1]
    only = sys.argv[sys.argv.index("--only") + 1].split(",") if "--only" in sys.argv else None
    jobs = [("t_mask", name), ("t_record", name)]
    if name.endswith("P"):
        jobs += [("t_twin", (name, c)) for c in (0, 1, 2)] + [("t_flip", name), ("t_off", name)]
    if only:
        jobs = [j for j in jobs if j[0][2:] in only]
    good, res = True, {}
    with ProcessPoolExecutor(4) as ex:
        for f, a, ok, row in ex.map(job, jobs):
            good = good and ok
            res[f"{f[2:]} {a if f == 't_twin' else ''}"] = dict(ok=ok, **row)
            print("ok  " if ok else "FAIL", f[2:], a[1] if f == "t_twin" else "", json.dumps(row), flush=True)
    p = ROOT / f"out/{name}/verify/mask.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(res, indent=1))
    print("PASS" if good else "FAIL")
    return good


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
