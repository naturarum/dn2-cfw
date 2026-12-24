#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""SMP2 8: check SM3A (the code-place probe: the link's peek and call frames, src/smp/smp_place.c in six places and
in code5) in sharcvm, against DW01's DSP (SFGC).

  code      DW01's code blocks unchanged; the seven copies of the routine where the recipe puts them;
  identity  with no link frame: outputs bit for bit DW01's, no memory word differs but ours (the marks are zero);
  peek      a peek frame adds the words at its address to the sum (L1, L2 and DDR addresses; one word; twelve);
            thirteen is not taken; nothing is written;
  call      a call frame runs the routine at its address: each of the seven copies returns place_value(x) for
            several x (the Python model below, which the Samples page repeats in JavaScript); the outputs of those
            blocks are still DW01's;
  pool      the pool still loads through the link (SM01's frames);
  guard     the stub's text turns the branch predictor off and on again, as SM1C's.

usage: verify_smp3.py [SM3A]
"""
import argparse
import json
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True

import verify_smp1 as S  # noqa: E402
import verify_smp2 as S2  # noqa: E402
import build as B  # noqa: E402

P = S2.P
M = 0xffffffff


def place_value(x):
    """smp_place.c's result for the argument x"""
    def mix(a):
        a ^= a >> 15
        return (a * 0x2C1B3C6D + 0x1234567) & M
    a = (x ^ 0x9E3779B9) & M
    for _ in range(256):
        a = (a * 1664525 + 1013904223) & M
        if (a >> 13) & 15 == 0:
            a = mix(a)
    return (a + (1 if (a & 0xffff) * 0.5 > 16383.0 else 0)) & M


def call_frame(seq, fn, arg):
    return S2.tail([S2.LK_MAGIC, seq & 0xffff, arg & 0xffff, 0, 2, 0, fn & 0xffff, fn >> 16] + [0] * 20 + [arg >> 16])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name", nargs="?", default="SM3A")
    a = ap.parse_args()
    res = {"name": a.name, "ref": S2.REF}
    rec = B.RECIPES[a.name]
    d, info = S.make(a.name)
    r, rinfo = S.make(S2.REF)
    sym = {k: int(v, 16) for k, v in info["symbols"].items()}
    zero = bytes(60)

    same = {}
    for row in rinfo["layout_check"]["rows"]:
        if "(sw_code)" in row["what"]:
            lo, hi = (int(x, 16) for x in row["core"].split("-"))
            same[row["what"]] = d.vm.read(lo, hi - lo) == r.vm.read(lo, hi - lo)
    spots = {"p5": None, **rec["spots"]}
    where = {}
    for n in spots:
        fn = sym[f"smp_place_{n}"]
        core = B.E.sw_to_byte(fn)
        where[n] = dict(fn="%#x" % fn, core="%#x" % core,
                        in_place=n == "p5" or B.E.sw_to_byte(spots[n][0]) <= core < B.E.sw_to_byte(spots[n][1]))
    res["code"] = dict(dw01_blocks_same=same, places=where)
    print("code:", res["code"], flush=True)

    nb = 60
    do, _ = P.run(d, nb)
    ro, _ = P.run(r, nb)
    out_eq = all(S.bits(x[0]) == S.bits(y[0]) and S.bits(x[1]) == S.bits(y[1]) for x, y in zip(do, ro))
    sp = d.vm._dm(d.vm.reg("I7"))
    marks = [(lo, hi) for lo, hi, _ in rec["marks"]]
    skip = (P.ours(info) + [P.STACK, (sp - 0x20000, sp), (0x2c49d0, 0x2c49d4), (0x2c59d0, 0x2c59d4)] + P.ours(rinfo)
            + [(x, x + 16) for x in S2.REPLY] + [(B.E.sw_to_byte(lo), B.E.sw_to_byte(hi)) for lo, hi in rec["spots"].values()])
    md = P.mem_diff(d.vm, r.vm, skip)
    marks_zero = all(not any(d.vm.read(lo, hi - lo)[292 if lo in (0x2e7000, 0x315f90, 0x20088400, 0x200c2000) else 0:][:64])
                     for lo, hi in marks)
    res["identity"] = dict(outputs_bit_exact=out_eq, mem_words_differ=len(md), mem_first=[hex(x) for x in md[:8]],
                           link=S2.link_state(d.vm), marks_start_zero=marks_zero)
    print("identity:", res["identity"], flush=True)

    # peek
    seq = 1
    peeks = {}
    p_ok = True
    for name, addr, n in (("l1_code5", 0x2e4f48, 12), ("l1_one", 0x2e4f48, 1), ("l2_stock", 0x20000100, 12),
                          ("l2_place_d", 0x200c2000, 12), ("ddr", 0x80058000, 7), ("mark", 0x200c2200, 12)):
        before = d.vm.read(addr, 4 * n)
        st0 = S2.link_state(d.vm)
        seq += 1
        S2.set_tail(d, S2.link_frame(seq, addr, [], read=n))
        P.run(d, 1)
        st1 = S2.link_state(d.vm)
        want = sum(struct.unpack(f"<{n}I", before)) & M
        got = (st1["sum"] - st0["sum"]) & M
        peeks[name] = dict(addr=hex(addr), n=n, want=want, got=got, frames=st1["frames"] - st0["frames"],
                           unchanged=d.vm.read(addr, 4 * n) == before)
        p_ok = p_ok and want == got and st1["frames"] == st0["frames"] + 1 and peeks[name]["unchanged"]
    st0 = S2.link_state(d.vm)
    seq += 1
    S2.set_tail(d, S2.link_frame(seq, 0x2e4f48, [], read=13))
    P.run(d, 1)
    st1 = S2.link_state(d.vm)
    peeks["thirteen"] = dict(frames=st1["frames"] - st0["frames"], sum_moved=st1["sum"] != st0["sum"], seq_taken=st1["seq"] == seq)
    p_ok = p_ok and peeks["thirteen"] == dict(frames=0, sum_moved=False, seq_taken=True)
    res["peek"] = peeks
    print("peek:", peeks, flush=True)

    # call: every copy, several arguments; the reference runs the same number of blocks
    calls = {}
    c_ok = True
    outs = []
    for n in spots:
        fn = sym[f"smp_place_{n}"]
        rows = []
        for x in (0, 1, 0x12345678, 0xffffffff, 0x80000000 + len(rows)):
            st0 = S2.link_state(d.vm)
            seq += 1
            S2.set_tail(d, call_frame(seq, fn, x))
            o, ins = P.run(d, 1)
            outs += o
            st1 = S2.link_state(d.vm)
            got = (st1["sum"] - st0["sum"]) & M
            rows.append(dict(x=hex(x), want=place_value(x), got=got, frames=st1["frames"] - st0["frames"], insns=ins[0]))
            c_ok = c_ok and got == place_value(x) and st1["frames"] == st0["frames"] + 1
        calls[n] = rows
    S2.set_tail(d, zero)
    P.run(r, len(peeks))                                  # the blocks the peeks took
    ro2, rins = P.run(r, len(outs))
    call_out_eq = all(S.bits(x[0]) == S.bits(y[0]) and S.bits(x[1]) == S.bits(y[1]) for x, y in zip(outs, ro2))
    res["call"] = dict(places=calls, outputs_bit_exact=call_out_eq, ref_insns_mean=sum(rins) / len(rins),
                       insns_mean=sum(row["insns"] for rows in calls.values() for row in rows) / len(outs))
    print("call:", {k: [(row["x"], row["want"] == row["got"]) for row in v] for k, v in calls.items()},
          dict(outputs_bit_exact=call_out_eq, insns_mean=res["call"]["insns_mean"], ref_insns_mean=res["call"]["ref_insns_mean"]), flush=True)

    # the pool through the link, as SM01
    pool = S.pool_bytes(S.test_samples())
    frames, want_sum, last = S2.pool_frames(pool, seq + 1)
    for f in frames:
        S2.set_tail(d, f)
        P.run(d, 1)
    S2.set_tail(d, zero)
    st = S2.link_state(d.vm)
    res["pool"] = dict(pool_equal=d.vm.read(S.POOL, len(pool)) == pool, frames=st["frames"], want_frames=len(frames) - 1,
                       sum_ok=st["sum"] == want_sum)
    print("pool:", res["pool"], flush=True)

    res["predictor_guard_in_stub"] = S.stub_guard(a.name)
    ok = (all(same.values()) and all(w["in_place"] for w in where.values()) and out_eq and not md and marks_zero
          and res["identity"]["link"]["frames"] == 0 and p_ok and c_ok and call_out_eq
          and res["pool"]["pool_equal"] and res["pool"]["frames"] == res["pool"]["want_frames"] and res["pool"]["sum_ok"]
          and res["predictor_guard_in_stub"])
    res["verdict"] = "PASS" if ok else "FAIL"
    print(res["verdict"])
    (ROOT / f"out/{a.name}/verify-smp3.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
