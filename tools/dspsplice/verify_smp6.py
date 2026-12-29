#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""SMP8: check SM6A (the SM06 build's DSP: SM5A with the link's LP on, LP off and verify done by the engine in place C,
the DM cache written back and invalidated round the page link's DMA) in sharcvm, against DW01's DSP (SFGC).

  boot      armed with place C's copy from the first block, entry 5 = 5; with no SAMPLE slot, outputs bit for bit
            DW01's and no memory word differs but ours;
  pool      a 'DWS2' pool through the link, word for word; a SAMPLE note plays as verify_smp4's model, forward and
            reverse loop;
  lp        LP on: answered 'LPON' one frame later, the cache configuration written (write-back invalidation) and the
            port's registers; out of bounds: 0 added; LP off: its value; no call or arm frame does anything;
  verify    the sum of the pool's 16-bit halves over 3 ranges (one under a block's step, one over, the whole pool),
            counted only when done, a block a step; out of bounds counted at once with 0; a reset in the middle ends it
            and nothing is counted after;
  guard     the stub turns the branch predictor off and on again.

usage: verify_smp6.py [SM6A]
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
import verify_smp3 as S3  # noqa: E402
import verify_smp4 as V4  # noqa: E402
import verify_smp5 as V5  # noqa: E402
import build as B  # noqa: E402

P = S2.P
M = 0xffffffff
POOL, ENG_AT, ARMED, LOOKUP5, REPLY4 = V4.POOL, V4.ENG_AT, V4.ARMED, V4.LOOKUP5, V4.REPLY4
LP_ON, LP_OFF = V5.LP_ON, V5.LP_OFF
STEP = 4096


def halves(b):
    w = struct.unpack(f"<{len(b) // 4}I", b)
    return sum((x & 0xffff) + (x >> 16) for x in w) & M


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name", nargs="?", default="SM6A")
    a = ap.parse_args()
    S.POOL = POOL
    res = {"name": a.name}
    d, info = S.make(a.name)
    r, rinfo = S.make(S2.REF)
    sym = {k: int(v, 16) for k, v in info["symbols"].items()}
    zero = bytes(60)
    ok = True

    do, ro = [], []
    for b in range(30):
        do += P.run(d, 1)[0]
        ro += P.run(r, 1)[0]
    out_eq = all(S.bits(x[0]) == S.bits(y[0]) and S.bits(x[1]) == S.bits(y[1]) for x, y in zip(do, ro))
    sp = d.vm._dm(d.vm.reg("I7"))
    rec = B.RECIPES[a.name]
    skip = (P.ours(info) + [P.STACK, (sp - 0x20000, sp), (0x2c49d0, 0x2c49d4), (0x2c59d0, 0x2c59d4)] + P.ours(rinfo)
            + [(x, x + (32 if "SMP_HEADS" in rec["cdefs"] else 16)) for x in S2.REPLY] + [(B.E.sw_to_byte(lo), B.E.sw_to_byte(hi)) for lo, hi in rec["spots"].values()]
            + [(LOOKUP5, LOOKUP5 + 4)])
    if info["ddr_slot"]["bytes"] != rinfo["ddr_slot"]["bytes"]:
        # another reverb than the reference's (MRB 2, 0.6.1): its own state holds other things, and it leaves marks in three
        # words of both reply pages (verify_mrb2.py); every other word must still be the reference's
        import verify_mrb2 as V2M
        skip += [tuple(int(x, 16) for x in i["ddr_slot"]["core"].split("-")) for i in (info, rinfo)]
        skip += [(x, x + 4) for x in V2M.MARKS]
        slot, n, _, _ = V2M.places(info)
        skip.append((slot, slot + n + 3 & ~3))                 # RC9E: its working data in L1
        if rec.get("ddata_load"):                              # and its constant tables where they are loaded (linked for L1)
            skip.append((rec["ddata_load"], rec["ddata_load"] + rec["dmda_ddr"][1] - rec["dmda_ddr"][0]))
        print("boot: the reverb is not the reference's: its state is left out")
        if rec.get("ilopi"):
            skip.append((0x20016ac0, 0x20016ac8))           # RC9D: the JUMP on the illegal-opcode handler
    md = P.mem_diff(d.vm, r.vm, skip)
    if md:
        print("boot: words that differ, first", [hex(x) for x in md[:6]], "last", hex(md[-1]))
    res["boot"] = dict(armed=d.vm.rd32(ENG_AT) == ARMED, entry_pc=d.vm.rd32(ENG_AT + 4) == sym["smp_eng_pc"],
                       lookup5=d.vm.rd32(LOOKUP5), outputs_bit_exact=out_eq, mem_words_differ=len(md))
    ok = ok and res["boot"] == dict(armed=True, entry_pc=True, lookup5=5, outputs_bit_exact=True, mem_words_differ=0)
    print("boot:", res["boot"], flush=True)

    seq = 1

    def frame(f, blocks=1):
        nonlocal seq
        st0 = S2.link_state(d.vm)
        w0 = S.mmr_writes(d.vm)
        S2.set_tail(d, f)
        P.run(d, 1)
        P.run(r, 1)
        S2.set_tail(d, zero)
        for _ in range(blocks - 1):
            P.run(d, 1)
            P.run(r, 1)
        return st0, S2.link_state(d.vm), S.mmr_writes(d.vm) - w0

    pool = V4.pool_bytes(V4.test_samples())
    frames, want_sum, seq = V4.pool_frames(pool, seq + 1)
    for f in frames:
        S2.set_tail(d, f)
        P.run(d, 1)
        P.run(r, 1)
    S2.set_tail(d, zero)
    st = S2.link_state(d.vm)
    res["pool"] = dict(pool_equal=d.vm.read(POOL, len(pool)) == pool, sum_ok=st["sum"] == want_sum)
    N = 60 << 8
    p1 = V4.play(d, r, sym, pool, {13: (N, V4.K())}, 60)
    p2 = V4.play(d, r, sym, pool, {13: (N, V4.K(play=1, samp=3, strt=5.0, length=80.0, loop=50.0))}, 50)
    res["play"] = dict(forward=p1["mismatches"], reverse_loop=p2["mismatches"], other=p1["other_slots_differ"] + p2["other_slots_differ"],
                       peaks=[p1["peak"], p2["peak"]])
    ok = ok and all(res["pool"].values()) and res["play"]["forward"] == 0 and res["play"]["reverse_loop"] == 0 \
        and res["play"]["other"] == 0 and min(res["play"]["peaks"]) > 0.1
    print("pool:", res["pool"], "play:", res["play"], flush=True)

    _, _, base = frame(zero)
    lp = {"writes_a_block": base}
    dst = (0x88000000 - POOL) >> 2
    seq += 1
    st0, st1, w = frame(V5.cmd_frame(seq, 4, dst, 0x4000), blocks=2)
    lp["on"] = dict(added=hex((st1["sum"] - st0["sum"]) & M), frames=st1["frames"] - st0["frames"], mmr_writes=w - 2 * base,
                    cache_cfg=V5.mmr(d.vm, 0x3E000))
    good = (st1["sum"] - st0["sum"]) & M == LP_ON and st1["frames"] == st0["frames"] + 1
    for name, idx, n in (("zero_words", dst, 0), ("past_span", (0x9D000000 - POOL) // 4 - 0x100, 0x200), ("wrapping", 0xfffffff0, 0x100)):
        seq += 1
        st0, st1, w = frame(V5.cmd_frame(seq, 4, idx, n), blocks=2)
        lp[name] = dict(added=(st1["sum"] - st0["sum"]) & M, frames=st1["frames"] - st0["frames"])
        good = good and lp[name] == dict(added=0, frames=1)
    seq += 1
    st0, st1, w = frame(V5.cmd_frame(seq, 5), blocks=2)
    lp["off"] = dict(added=hex((st1["sum"] - st0["sum"]) & M), frames=st1["frames"] - st0["frames"])
    good = good and (st1["sum"] - st0["sum"]) & M == LP_OFF and st1["frames"] == st0["frames"] + 1
    for name, f in (("call", lambda s_: S3.call_frame(s_, sym["smp_place_pc"], 7)), ("arm", lambda s_: V4.arm_frame(s_, 0))):
        seq += 1
        st0, st1, _ = frame(f(seq), blocks=2)
        lp[name + "_ignored"] = st1["frames"] == st0["frames"] and st1["sum"] == st0["sum"] and d.vm.rd32(LOOKUP5) == 5
        good = good and lp[name + "_ignored"]
    res["lp"] = lp
    ok = ok and good
    print("lp:", lp, flush=True)

    vf = {}
    for name, idx, n in (("under_a_step", 0, 1000), ("over_a_step", 7, STEP + 1234), ("whole_pool", 0, len(pool) // 4)):
        seq += 1
        want = halves(d.vm.read(POOL + 4 * idx, 4 * n))
        st0 = S2.link_state(d.vm)
        S2.set_tail(d, V5.cmd_frame(seq, 6, idx, n))
        blocks, done_at = 0, None
        for blk in range(12):
            P.run(d, 1)
            P.run(r, 1)
            if blk == 0:
                S2.set_tail(d, zero)
            st = S2.link_state(d.vm)
            if done_at is None and st["frames"] == st0["frames"] + 1:
                done_at = blk + 1
        st1 = S2.link_state(d.vm)
        vf[name] = dict(words=n, sum_ok=(st1["sum"] - st0["sum"]) & M == want, frames=st1["frames"] - st0["frames"],
                        done_after_blocks=done_at, want_blocks=(n + STEP - 1) // STEP)
        ok = ok and vf[name]["sum_ok"] and vf[name]["frames"] == 1 and done_at == vf[name]["want_blocks"]
    seq += 1
    st0, st1, _ = frame(V5.cmd_frame(seq, 6, 0xfffffff0, 0x100), blocks=2)
    vf["out_of_bounds"] = dict(added=(st1["sum"] - st0["sum"]) & M, frames=st1["frames"] - st0["frames"])
    ok = ok and vf["out_of_bounds"] == dict(added=0, frames=1)
    # a reset in the middle of a long verify ends it: nothing counted later
    seq += 1
    S2.set_tail(d, V5.cmd_frame(seq, 6, 0, 3 * STEP))
    P.run(d, 1)
    seq += 1
    S2.set_tail(d, S2.reset_frame(seq))
    P.run(d, 1)
    S2.set_tail(d, zero)
    P.run(d, 6)
    st = S2.link_state(d.vm)
    vf["reset_ends_it"] = dict(frames=st["frames"], sum=st["sum"])
    ok = ok and st["frames"] == 0 and st["sum"] == 0
    res["verify"] = vf
    print("verify:", vf, flush=True)

    res["predictor_guard_in_stub"] = S.stub_guard(a.name)
    ok = ok and res["predictor_guard_in_stub"]
    res["verdict"] = "PASS" if ok else "FAIL"
    print(res["verdict"])
    (ROOT / f"out/{a.name}/verify-smp6.json").write_text(json.dumps(res, indent=1, default=str))
    return ok


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
