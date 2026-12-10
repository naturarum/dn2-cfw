# SPDX-License-Identifier: GPL-2.0-or-later
"""SF01 stage 3: check SF1E / SF1M (the stereo Multimode filter with its SPRD knob, src/sf_glue.c) in sharcvm with
notes playing (verify_sfp1.py's set-up: the stock 13-note chord dumped by the coupled emulator, replayed).

Checks (each against the reference: stock for SF1E, EEEM for SF1M), every voice row's FREQ set to --cut (default 48)
and RESO to --res (default 64):
  zero    SPRD 0 in every voice row (as every stock sound): every output sample bit for bit the reference's, and every
          memory word outside our ranges after the run;
  spread  SPRD S (default 32) in every voice row from the second block: the left output against the reference at FREQ + S/2, the right against
          the reference at FREQ - S/2 (largest difference over the second half of the run: the coefficient smoothers
          glide from the dump's cutoff in both, the sums are rounded differently); the two sides differ; n_bad 0;
  load    instructions a block against the reference, worst and mean.
usage: verify_sf1.py [SF1E|SF1M|SF1F|SF2F|SF3C|SF4C] [--blocks NB] [--cut C] [--res R] [--sprd S]
"""
import argparse
import json
import math
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
import verify_sfp1 as P  # noqa: E402

REF = {"SF1E": "EEEE", "SF1M": "EEEM", "SF1F": "EFEM", "SF2F": "EFEM", "SF3C": "CFEM", "SF4C": "CFEM", "SF5C": "CFEM", "SF6C": "CFEM"}    # SF1F 12-03; SF2F DW03; SF3C DW04
SPRD_W = 0xda + 2 * 55           # every voice row's k 80 word: SPRD


def make(name, cut, res, sprd):
    d, info = P.make(name, cut=cut, res=res)
    for r in range(16):
        struct.pack_into("<H", d.frame, SPRD_W + 0x92 * r, sprd << 8)
    return d, info


def make_ref(ref, cut, res):
    # P.make keeps MRB's ranges for "EEEM" and "SFPM" only
    return P.make(ref, cut=cut, res=res)


def maxdiff(a, b):
    return max(abs(x - y) for x, y in zip(a, b))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name", nargs="?", default="SF1E")
    ap.add_argument("--blocks", type=int, default=150)
    ap.add_argument("--cut", type=int, default=48)
    ap.add_argument("--res", type=int, default=64)
    ap.add_argument("--sprd", type=int, default=32)
    a = ap.parse_args()
    ref = REF[a.name]
    half = a.sprd // 2
    res = {"name": a.name, "ref": ref, "blocks": a.blocks, "cut": a.cut, "res": a.res, "sprd": a.sprd}

    dr, _ = make_ref(ref, a.cut, a.res)
    ro, ri = P.run(dr, a.blocks)
    dz, info = make(a.name, a.cut, a.res, 0)
    zo, zi = P.run(dz, a.blocks)
    out_eq = all(P.bits(x[0]) == P.bits(y[0]) and P.bits(x[1]) == P.bits(y[1]) for x, y in zip(zo, ro))
    first = next((i for i, (x, y) in enumerate(zip(zo, ro)) if P.bits(x[0] + x[1]) != P.bits(y[0] + y[1])), None)
    sp = dz.vm._dm(dz.vm.reg("I7"))
    skip = P.ours(info) + [P.STACK, (sp - 0x20000, sp), (0x2c49d0, 0x2c49d4), (0x2c59d0, 0x2c59d4)]
    if ref != "EEEE":
        skip += P.ours(P.load(ref)[1])
    md = P.mem_diff(dz.vm, dr.vm, skip)
    res["zero"] = dict(outputs_bit_exact=out_eq, first_diff_block=first, mem_words_differ=len(md),
                       mem_first=[hex(x) for x in md[:12]], n_stereo=dz.vm.rd32(P.slot_of(info) + P.OFF_N_STEREO),
                       n_bad=dz.vm.rd32(P.slot_of(info) + P.OFF_N_BAD))
    print("zero:", res["zero"], flush=True)
    del dr, dz

    du, _ = make_ref(ref, a.cut + half, a.res)
    uo, _ = P.run(du, a.blocks)
    del du
    dd, _ = make_ref(ref, a.cut - half, a.res)
    do, _ = P.run(dd, a.blocks)
    del dd
    # SPRD from the second block: the stock filter takes FREQ and RESO from the frame a block late (the dump's values in
    # the first block), while sf_glue.c reads SPRD from the frame image as it is (a step lands one block earlier)
    ds, _ = make(a.name, a.cut, a.res, 0)
    so, si = P.run(ds, 1)
    for r in range(16):
        struct.pack_into("<H", ds.frame, SPRD_W + 0x92 * r, a.sprd << 8)
    so2, si2 = P.run(ds, a.blocks - 1)
    so, si = so + so2, si + si2
    h = a.blocks // 2
    sl = [v for L, _ in so[h:] for v in L]
    sr = [v for _, R in so[h:] for v in R]
    ul = [v for L, _ in uo[h:] for v in L]
    dr_ = [v for _, R in do[h:] for v in R]
    allv = [v for L, R in so for v in L + R]
    res["spread"] = dict(left_vs_ref_up=maxdiff(sl, ul), right_vs_ref_down=maxdiff(sr, dr_),
                         left_vs_right=maxdiff(sl, sr), rms_left=P.rms(sl), rms_right=P.rms(sr),
                         ref_up_rms=P.rms(ul), ref_down_rms=P.rms(dr_),
                         finite=all(math.isfinite(v) for v in allv), peak=max(abs(v) for v in allv),
                         n_stereo=ds.vm.rd32(P.slot_of(info) + P.OFF_N_STEREO), n_bad=ds.vm.rd32(P.slot_of(info) + P.OFF_N_BAD))
    print("spread:", res["spread"], flush=True)
    res["load"] = dict(ref_worst=max(ri), worst=max(si), mean=sum(si) / len(si), worst_pct=100 * max(si) / 666667,
                       ref_worst_pct=100 * max(ri) / 666667, zero_worst=max(zi))
    print("load:", res["load"], flush=True)
    s = res["spread"]
    tol = 1e-3 * max(s["ref_up_rms"], s["ref_down_rms"], 1e-6) * 10     # 1 % of the RMS
    ok = (out_eq and not md and res["zero"]["n_bad"] == 0 and s["finite"] and s["peak"] < 1.0 and s["n_bad"] == 0
          and s["left_vs_ref_up"] < tol and s["right_vs_ref_down"] < tol and s["left_vs_right"] > 10 * tol)
    res["tolerance"] = tol
    res["verdict"] = "PASS" if ok else "FAIL"
    print(res["verdict"])
    outp = ROOT / f"out/{a.name}/verify-sf1-cut{a.cut}-res{a.res}-sprd{a.sprd}.json"
    outp.write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
