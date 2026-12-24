#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""SMP7: check SM5A (the SM05 build's DSP: SM4A with the engine's copy in place C running from the first block, no
call or arm frames, and the page-link test commands) in sharcvm, against DW01's DSP (SFGC). The 13-note chord of
verify_sfp1.py plays throughout.

  code      DW01's code blocks unchanged; every routine where the recipe puts it;
  boot      after the first block: the engine armed with place C's copy, the machine lookup's entry 5 = 5; with no
            slot of type 5, outputs bit for bit DW01's and no memory word differs but ours;
  peek      a peek adds the words at its address to the sum;
  no call   a call frame and an arm frame change nothing: no frame counted, the sum, entry 5 and the engine as they were;
  pool      a 'DWS2' pool sent through the link, word for word; a wrapped index refused;
  play      place C's copy against verify_smp4's float32 model of smp_eng.c, every case of SM04's check, the chord's
            slots DW01's in every block;
  lp        LP on: nine register writes, answered with 'LPON'; out of bounds (0 words, more than 1 MB, past the span):
            refused with no register written and 0 added; LP off: two writes; the registers' values where sharcvm
            keeps them;
  reset     a reset frame stops the voices and clears the pool's magic;
  guard     the stub turns the branch predictor off and on again, as SM1C's.

usage: verify_smp5.py [SM5A]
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
import build as B  # noqa: E402

P = S2.P
M = 0xffffffff
POOL, ENG_AT, ARMED, LOOKUP5, EV, EV0, REPLY4 = V4.POOL, V4.ENG_AT, V4.ARMED, V4.LOOKUP5, V4.EV, V4.EV0, V4.REPLY4
LP_ON, LP_OFF, LP_MAX = 0x4E4F504C, 0x46504C00, 0x40000
SPAN = (0x9D000000 - POOL) >> 2
LP_REGS = {0x30FFE000: "LP0_CTL", 0x30FFE004: "LP0_STAT", 0x30FFF004: "DMA30_ADDRSTART", 0x30FFF008: "DMA30_CFG",
           0x30FFF00C: "DMA30_XCNT", 0x30FFF010: "DMA30_XMOD", 0x30FFF030: "DMA30_STAT"}


def mmr(vm, a):
    x = vm.read(a, 4)
    return hex(struct.unpack("<I", x)[0]) if x else "not kept by sharcvm"


def cmd_frame(seq, cmd, idx=0, w67=0):
    return S2.tail([S2.LK_MAGIC, seq & 0xffff, idx & 0xffff, 0, cmd, 0, w67 & 0xffff, w67 >> 16] + [0] * 20 + [idx >> 16])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name", nargs="?", default="SM5A")
    a = ap.parse_args()
    S.POOL = POOL
    res = {"name": a.name, "ref": S2.REF}
    rec = B.RECIPES[a.name]
    d, info = S.make(a.name)
    r, rinfo = S.make(S2.REF)
    sym = {k: int(v, 16) for k, v in info["symbols"].items()}
    zero = bytes(60)
    ok = True

    same = {}
    for row in rinfo["layout_check"]["rows"]:
        if "(sw_code)" in row["what"]:
            lo, hi = (int(x, 16) for x in row["core"].split("-"))
            same[row["what"]] = d.vm.read(lo, hi - lo) == r.vm.read(lo, hi - lo)
    where = {}
    for n, (lo, hi) in rec["spots"].items():
        fns = [f"smp_place_{n}"] + ([f"smp_eng_{n}"] if n in B.SM4_ENGINE else [])
        where[n] = all(B.E.sw_to_byte(lo) <= B.E.sw_to_byte(sym[f]) < B.E.sw_to_byte(hi) for f in fns)
    res["code"] = dict(dw01_blocks_same=same, places=where)
    ok = ok and all(same.values()) and all(where.values())
    print("code:", res["code"], flush=True)

    # boot: armed from the first block; identity with no SAMPLE slot
    do, ro = [], []
    for b in range(40):
        do += P.run(d, 1)[0]
        ro += P.run(r, 1)[0]
        if b == 0:
            res["boot"] = dict(armed=hex(d.vm.rd32(ENG_AT)), entry=hex(d.vm.rd32(ENG_AT + 4)), want=hex(sym["smp_eng_pc"]),
                               lookup5=d.vm.rd32(LOOKUP5))
    out_eq = all(S.bits(x[0]) == S.bits(y[0]) and S.bits(x[1]) == S.bits(y[1]) for x, y in zip(do, ro))
    sp = d.vm._dm(d.vm.reg("I7"))
    skip = (P.ours(info) + [P.STACK, (sp - 0x20000, sp), (0x2c49d0, 0x2c49d4), (0x2c59d0, 0x2c59d4)] + P.ours(rinfo)
            + [(x, x + 16) for x in S2.REPLY] + [(B.E.sw_to_byte(lo), B.E.sw_to_byte(hi)) for lo, hi in rec["spots"].values()]
            + [(LOOKUP5, LOOKUP5 + 4)])
    md = P.mem_diff(d.vm, r.vm, skip)
    reply = [x[0] & 0xffff for x in S2.replies(d.vm)]
    res["boot"].update(outputs_bit_exact=out_eq, mem_words_differ=len(md), mem_first=[hex(x) for x in md[:8]],
                       reply_magic=reply)
    ok = (ok and res["boot"]["armed"] == hex(ARMED) and res["boot"]["entry"] == res["boot"]["want"]
          and res["boot"]["lookup5"] == 5 and out_eq and not md and reply == [REPLY4, REPLY4])
    print("boot:", res["boot"], flush=True)

    seq = 1

    def frame(f):
        nonlocal seq
        st0 = S2.link_state(d.vm)
        w0 = S.mmr_writes(d.vm)
        S2.set_tail(d, f)
        P.run(d, 1)
        P.run(r, 1)
        S2.set_tail(d, zero)
        st1 = S2.link_state(d.vm)
        return st0, st1, S.mmr_writes(d.vm) - w0

    pk = {}
    for name, addr, n in (("l1", 0x2e4f48, 12), ("l2", 0x200c2000, 12), ("ddr", 0x80058000, 7), ("upper", POOL + 0x100, 5)):
        before = d.vm.read(addr, 4 * n)
        seq += 1
        st0, st1, _ = frame(S2.link_frame(seq, addr, [], read=n))
        pk[name] = ((st1["sum"] - st0["sum"]) & M == sum(struct.unpack(f"<{n}I", before)) & M
                    and st1["frames"] == st0["frames"] + 1 and d.vm.read(addr, 4 * n) == before)
    res["peek"] = pk
    ok = ok and all(pk.values())

    nc = {}
    for name, f in (("call", lambda s: S3.call_frame(s, sym["smp_place_pc"], 7)),
                    ("arm", lambda s: V4.arm_frame(s, sym["smp_eng_pb"])), ("disarm", lambda s: V4.arm_frame(s, 0))):
        seq += 1
        st0, st1, _ = frame(f(seq))
        nc[name] = (st1["frames"] == st0["frames"] and st1["sum"] == st0["sum"] and st1["seq"] == seq & 0xffff
                    and d.vm.rd32(LOOKUP5) == 5 and d.vm.rd32(ENG_AT + 4) == sym["smp_eng_pc"])
    res["no_call_or_arm"] = nc
    ok = ok and all(nc.values())
    print("peek:", pk, "no call/arm:", nc, flush=True)

    pool = V4.pool_bytes(V4.test_samples())
    frames, want_sum, seq = V4.pool_frames(pool, seq + 1)
    for f in frames:
        S2.set_tail(d, f)
        P.run(d, 1)
        P.run(r, 1)
    S2.set_tail(d, zero)
    st = S2.link_state(d.vm)
    res["pool"] = dict(bytes=len(pool), pool_equal=d.vm.read(POOL, len(pool)) == pool, frames=st["frames"],
                       want_frames=len(frames) - 1, sum_ok=st["sum"] == want_sum)
    seq += 1
    st0, st1, _ = frame(S2.link_frame(seq, 0xfffffff8, [0x11111111] * 12))
    res["wrap"] = dict(refused=st1["refused"] - st0["refused"], frames=st1["frames"] - st0["frames"],
                       pool_still_equal=d.vm.read(POOL, len(pool)) == pool)
    ok = (ok and res["pool"]["pool_equal"] and res["pool"]["frames"] == res["pool"]["want_frames"] and res["pool"]["sum_ok"]
          and res["wrap"] == dict(refused=1, frames=0, pool_still_equal=True))
    print("pool:", res["pool"], "wrap:", res["wrap"], flush=True)

    N = 60 << 8
    K = V4.K
    cases = [
        ("forward", {13: (N, K())}, 90, None, None),
        ("forward_part", {13: (N, K(strt=30.0, length=45.0))}, 50, None, None),
        ("forward_loop", {13: (N, K(play=2, samp=3, strt=10.0, length=50.0, loop=40.0))}, 70, None, None),
        ("reverse", {13: (N, K(play=0, samp=3, strt=20.0, length=60.0))}, 40, None, None),
        ("reverse_loop", {13: (N, K(play=1, samp=3, strt=0.0, length=80.0, loop=50.0))}, 70, None, None),
        ("pitch_up_7", {13: ((67 << 8) + 77, K(samp=2))}, 40, None, None),
        ("tune_and_lev_move", {13: (N, K(play=2, loop=0.0))}, 60,
         {10: {13: {0: int(71.5 * 256)}}, 20: {13: {7: 30 << 8}}, 40: {13: {0: 52 << 8, 7: 127 << 8}}}, None),
        ("three_slots", {13: (N, K()), 14: (72 << 8, K(samp=2)), 15: (48 << 8, K(play=1, samp=3, loop=30.0))}, 40, None, None),
        ("retrigger", {13: (N, K())}, 40, None, 17),
        ("samp_off", {13: (N, K(samp=0))}, 6, None, None),
        ("samp_past_count", {13: (N, K(samp=4))}, 6, None, None),
        ("empty_part", {13: (N, K(strt=120.0))}, 6, None, None),
    ]
    rows = {}
    for name, voices, nb, moves, retrig in cases:
        row = V4.play(d, r, sym, pool, voices, nb, moves, retrig)
        rows[name] = row
        silent = name in ("samp_off", "samp_past_count", "empty_part")
        good = row["mismatches"] == 0 and row["other_slots_differ"] == 0 and (row["peak"] == 0.0) == silent
        ok = ok and good
        print(f"play pc {name}:", "ok" if good else "BAD", {k: row[k] for k in ("blocks", "mismatches", "other_slots_differ",
                                                                              "peak", "blocks_heard", "insns_mean", "ref_insns_mean")}, flush=True)
    res["play"] = rows

    # the page-link test commands
    lp = {}
    dst = (0x88000000 - POOL) >> 2
    _, _, base = frame(zero)            # every block's own MMR writes (the stub's predictor guard)
    lp["writes_a_block"] = base
    seq += 1
    st0, st1, w = frame(cmd_frame(seq, 4, dst, 0x4000))
    regs = {LP_REGS[k]: mmr(d.vm, k) for k in LP_REGS}
    lp["on"] = dict(added=hex((st1["sum"] - st0["sum"]) & M), frames=st1["frames"] - st0["frames"], mmr_writes=w - base, regs=regs)
    good_on = (st1["sum"] - st0["sum"]) & M == LP_ON and st1["frames"] == st0["frames"] + 1 and w - base == 9
    for name, idx, n in (("zero_words", dst, 0), ("over_1mb", dst, LP_MAX + 1), ("past_span", SPAN - 0x100, 0x200),
                         ("wrapping", 0xfffffff0, 0x100)):
        seq += 1
        st0, st1, w = frame(cmd_frame(seq, 4, idx, n))
        lp[name] = dict(added=(st1["sum"] - st0["sum"]) & M, frames=st1["frames"] - st0["frames"], mmr_writes=w - base)
        good_on = good_on and lp[name] == dict(added=0, frames=1, mmr_writes=0)
    seq += 1
    st0, st1, w = frame(cmd_frame(seq, 5))
    lp["off"] = dict(added=hex((st1["sum"] - st0["sum"]) & M), frames=st1["frames"] - st0["frames"], mmr_writes=w - base,
                     regs={LP_REGS[k]: mmr(d.vm, k) for k in (0x30FFE000, 0x30FFF008)})
    good_off = (st1["sum"] - st0["sum"]) & M == LP_OFF and st1["frames"] == st0["frames"] + 1 and w - base == 2
    res["lp"] = lp
    ok = ok and good_on and good_off
    print("lp:", lp, flush=True)

    frame0 = bytes(d.frame)
    V4.set_voice(d.frame, 13, N, K(play=2), True)
    P.run(d, 1)
    V4.set_voice(d.frame, 13, N, K(play=2), False)
    P.run(d, 3)
    on_before = d.vm.rd32(ENG_AT + EV0 + EV * 13)
    seq += 1
    S2.set_tail(d, S2.reset_frame(seq))
    P.run(d, 1)
    S2.set_tail(d, zero)
    d.frame[:] = frame0
    res["reset"] = dict(on_before=on_before, on_after=d.vm.rd32(ENG_AT + EV0 + EV * 13), pool_magic_after=d.vm.rd32(POOL),
                        still_armed=d.vm.rd32(ENG_AT) == ARMED)
    ok = ok and res["reset"] == dict(on_before=1, on_after=0, pool_magic_after=0, still_armed=True)
    print("reset:", res["reset"], flush=True)

    res["predictor_guard_in_stub"] = S.stub_guard(a.name)
    ok = ok and res["predictor_guard_in_stub"]
    res["verdict"] = "PASS" if ok else "FAIL"
    print(res["verdict"])
    (ROOT / f"out/{a.name}/verify-smp5.json").write_text(json.dumps(res, indent=1, default=str))


if __name__ == "__main__":
    main()
