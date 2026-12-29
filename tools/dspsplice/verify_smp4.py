#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""SMP6: check SM4A (the SM04 build's DSP: the link with peek, call and arm, the pool in the upper DDR, a probe
routine in six code places and the SAMPLE engine, src/smp/smp_eng.c, in three of them) in sharcvm, against DW01's
DSP (SFGC). The 13-note chord of verify_sfp1.py plays throughout.

  code      DW01's code blocks unchanged; every routine where the recipe puts it;
  identity  not armed, no link frame: outputs bit for bit DW01's, no memory word differs but ours, the machine
            lookup's entry 5 is 0, also with a SAMPLE slot triggered (it sounds as FM Tone, as in DW01);
  peek/call a peek adds the words at its address to the sum; a call runs each place's probe routine (the model of
            verify_smp3.py);
  pool      a 'DWS2' pool of three samples sent through the link to 0x84000000, word for word there;
  arm       an arm frame for each engine copy: the lookup's entry 5 becomes 5, the copy runs from the next block;
  play      for each copy: a slot of type 5 triggered, its buffer where the stub hands back bit for bit a float32
            model of smp_eng.c, block by block: forward, forward loop, reverse, reverse loop, with STRT, LEN and LOOP,
            TUNE, LEV moving during the note, three slots at once, a second trigger, SAMP off; the chord's 13 slots'
            buffers DW01's in every block;
  disarm    an arm frame with address 0: entry 5 back to 0; a trigger on a SAMPLE slot then starts no note of ours
            and the chord's slots stay DW01's;
  cost      instructions a block with 0, 1 and 3 SAMPLE voices against DW01;
  guard     the stub turns the branch predictor off and on again, as SM1C's.

usage: verify_smp4.py [SM4A] [--quick]
"""
import argparse
import json
import math
import os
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
import build as B  # noqa: E402

P = S2.P
M = 0xffffffff
f32 = S.f32
POOL, POOL_BYTES, MAGIC, MAXS, ENT = 0x84000000, 0x1000000, 0x32535744, 64, 8
DIR1K = os.environ.get("SMP_DIR1K") == "1"      # RC7A's directory (0.6.1): 'DWS3', 1,024 entries of four words by n
if DIR1K:
    MAGIC, MAXS, ENT = 0x33535744, 1152 if os.environ.get("SMP_MULTI") == "1" else 1024, 4       # MS2A: and the multi-samples
DIR = 2 + ENT * MAXS
CYCLE = os.environ.get("SMP_CYCLE") == "1"      # RC8A's loops (notes/SMP16 section 13): whole, and never fewer than 32 frames
LEAST = 32
ENG_AT = int(os.environ.get("SMP_ENG_AT", "0x2e5a00"), 0)      # SmpEng; 0x2e5ac0 in the 0.6 build (recipe RC6A)
ARMED, LOOKUP5 = 0x41524d31, 0x25d75c
EV, EV0 = 40, 16                      # SmpEv bytes, the first one's offset in SmpEng
REPLY4 = 0xD5A4


def pool_bytes(samples):
    """samples: [(int16 list, rate / 48000, name)] -> the 'DWS2' pool's bytes (smp_eng.h)"""
    head = [MAGIC, MAXS, 0, 0, 0, 0] if DIR1K else [MAGIC, len(samples)]
    off = 4 * DIR
    body = b""
    for frames, rate, name in samples:
        nm = name.encode()[:16].ljust(16, b"\0")
        head += [off + len(body), len(frames), struct.unpack("<I", struct.pack("<f", rate))[0], 0,
                 *(() if DIR1K else struct.unpack("<4I", nm))]
        body += struct.pack(f"<{len(frames)}h", *frames)
        body += b"\0" * (-len(body) % 4)
    head += [0] * (DIR - len(head))
    return struct.pack(f"<{len(head)}I", *head) + body


def test_samples():
    a = [int(round(26000 * math.sin(2 * math.pi * 440 * i / 48000))) for i in range(2400)]
    b = [int(round(20000 * math.exp(-i / 300) * math.sin(2 * math.pi * 1000 * i / 24000))) for i in range(900)]
    c = [((i * 7919) % 40001) - 20000 for i in range(1201)]        # a ramp-like pattern: any wrong frame shows
    return [(a, 1.0, "SINE440"), (b, 0.5, "DECAY"), (c, 1.0, "PATTERN")]


def pool_frames(pool, seq0):
    longs = list(struct.unpack(f"<{len(pool) // 4}I", pool))
    seq = seq0
    out = [S2.reset_frame(seq)]
    total = 0
    for i in list(range(DIR, len(longs), 12)) + list(range(0, DIR, 12)):
        hi = min(i + 12, DIR if i < DIR else len(longs))
        seq += 1
        out.append(S2.link_frame(seq, i, longs[i:hi]))
        total = (total + i + sum(longs[i:hi])) & M
    return out, total, seq


def arm_frame(seq, fn):
    return S2.tail([S2.LK_MAGIC, seq & 0xffff, 0, 0, 3, 0, fn & 0xffff, fn >> 16])


def set_voice(frame, v, note, knobs, trig, typ=5):
    """knobs: {index: 8.8 value}"""
    struct.pack_into("<H", frame, 0x94 + 2 * v, typ)
    struct.pack_into("<H", frame, 0x02 + 2 * v, note)
    struct.pack_into("<H", frame, 0x34 + 2 * v, 100 << 8)
    for i, x in knobs.items():
        struct.pack_into("<H", frame, 0xda + 0x92 * v + 2 * i, x)
    m = struct.unpack_from("<H", frame, 0x22)[0]
    m = (m | (1 << v)) if trig else (m & ~(1 << v))
    struct.pack_into("<H", frame, 0x22, m)


def K(tune=64.0, play=3, samp=1, strt=0.0, length=120.0, loop=0.0, lev=100.0):
    return {0: int(tune * 256), 1: play << 8, 3: samp << 8, 4: int(strt * 256), 5: int(length * 256),
            6: int(loop * 256), 7: int(lev * 256)}


class Model:
    """smp_eng.c for one slot, in float32"""

    def __init__(self, pool):
        self.pool = pool
        self.on = 0
        self.lev = 0.0
        self.mode = 0

    def step(self, note, k):
        n = f32(f32(float(note)) * f32(0.00390625))
        n = f32(f32(n + f32(f32(float(k[0])) * f32(0.00390625))) - f32(64.0))
        n = min(max(n, 0.0), 180.0)
        kk = int(n)
        f = f32(n - kk)
        kk -= 60
        r = self.rate
        while kk >= 12:
            r = f32(r + r)
            kk -= 12
        while kk < 0:
            r = f32(r * f32(0.5))
            kk += 12
        while kk > 0:
            r = f32(r * f32(1.0594631))
            kk -= 1
        r = f32(r * f32(f32(1.0) + f32(f * f32(0.0577623))))
        r = min(r, 64.0)
        return int(f32(r * 65536.0))

    def start(self, k):
        w = struct.unpack_from(f"<{DIR}I", self.pool, 0)
        self.on = 0
        if w[0] != MAGIC or w[1] > MAXS:
            return 0
        if DIR1K:
            n = (k[3] & 7) << 7 | k[3] >> 8 & 0x7f
            e = 2 + ENT * n
        else:
            n = (k[3] + 128) >> 8
            if n == 0 or n > w[1]:
                return 0
            e = 2 + ENT * (n - 1)
        off, frames = w[e], w[e + 1]
        r = struct.unpack_from("<f", self.pool, 4 * (e + 2))[0]
        if frames < 4 or off & 3 or off < 4 * DIR or off >= POOL_BYTES or frames > (POOL_BYTES - off) >> 1 or not r > 0:
            return 0
        fr = f32(f32(float(frames)) * f32(0.000032552083))
        near = (lambda x: int(f32(x + 0.5))) if CYCLE else int
        a = near(f32(f32(float(k[4])) * fr))
        b = a + near(f32(f32(float(k[5])) * fr))
        lp = near(f32(f32(float(k[6])) * fr))
        if CYCLE and k[4] + k[5] >= 30720:
            b = frames
        b = min(b, frames)
        self.mode = min((k[1] + 128) >> 8, 3)
        if CYCLE:
            m = min(LEAST, frames)
            if b < a + m:
                b = min(a + m, frames)
                a = b - m
            lp = min(max(lp, a), b - m)
            b -= 1 if self.mode in (1, 2) else 2
        else:
            if a + 2 > b:
                return 0
            b -= 2
            lp = min(max(lp, a), b)
        self.data = struct.unpack_from(f"<{frames}h", self.pool, off)
        self.lo, self.hi, self.loop, self.rate = a, b, lp, r
        self.lev = f32(f32(float(k[7])) * f32(0.0000390625))
        self.pos, self.frac = (a, 0) if self.mode >= 2 else (b, 0 if CYCLE and self.mode == 1 else 0xffff)
        self.on = 1
        return 1

    def block(self, note, k, trig):
        if trig:
            self.start(k)
        step = 0
        if self.on:
            step = self.step(note, k)
            t = f32(f32(float(k[7])) * f32(0.0000390625))
            self.lev = f32(self.lev + f32(f32(t - self.lev) * f32(0.25)))
        gain = f32(self.lev * f32(0.0000152587890625))
        si, sf = step >> 16, step & 0xffff
        low = self.loop if self.mode == 1 else getattr(self, "lo", 0)
        ring = CYCLE and self.mode in (1, 2)
        out = []
        for _ in range(32):
            o = 0.0
            if self.on:
                fa = f32(float(self.data[self.pos]))
                fb = f32(float(self.data[self.loop if ring and self.pos == self.hi else self.pos + 1]))
                t = f32(f32(float(self.frac)) * f32(0.0000152587890625))
                o = f32(f32(fa + f32(f32(fb - fa) * t)) * gain)
                if self.mode >= 2:
                    self.frac += sf
                    self.pos += si + (self.frac >> 16)
                    self.frac &= 0xffff
                    if self.pos > self.hi:
                        if self.mode == 2:
                            self.pos = self.loop + (self.pos - self.hi - 1)
                            if CYCLE and self.pos > self.hi:
                                self.pos -= self.hi - self.loop + 1
                            if self.pos > self.hi:
                                self.pos = self.loop
                        else:
                            self.pos, self.on = self.hi, 0
                else:
                    if self.frac < sf:
                        self.frac += 0x10000
                        self.pos -= 1
                    self.frac -= sf
                    self.pos -= si
                    if self.pos < low:
                        if self.mode == 1:
                            self.pos = self.hi - (low - self.pos - 1)
                            if CYCLE and self.pos < low:
                                self.pos += self.hi - low + 1
                            if self.pos < low or self.pos > self.hi:
                                self.pos = self.hi
                        else:
                            self.pos, self.on = low, 0
            out.append(o)
        return out


def play(d, r, sym, pool, voices, nb, moves=None, retrig_at=None):
    frame0 = bytes(d.frame)
    """voices: {slot: (note 8.8, knobs)}; moves: {block: {slot: knobs}}. The candidate's buffers at the tap against
    the model; the other slots' buffers at the block's end against the reference's with the same frame."""
    models = {v: Model(pool) for v in voices}
    cur = {v: dict(k) for v, (_, k) in voices.items()}
    bad, other, insns, rinsns, peak, heard = [], [], [], [], 0.0, 0
    for b in range(nb):
        trig = b == 0 or b == retrig_at
        for v, k in (moves or {}).get(b, {}).items():
            cur[v].update(k)
        for v, (note, _) in voices.items():      # the reference's frame keeps these slots as the chord left them:
            set_voice(d.frame, v, note, cur[v], trig)    # as type 5 it would play FM Tone on them, and ring on
        taps = {}

        def at_tap():
            for v in voices:
                taps[v] = d.vm.rdf(S.BUF0 + 0x80 * v, 32)

        _, _, n = S.block_probed(d, [(sym["smp_resume"], at_tap)])
        _, _, rn = S.block_probed(r, [])
        insns.append(n)
        rinsns.append(rn)
        for v, (note, _) in voices.items():
            want = models[v].block(note, cur[v], trig)
            if S.bits(taps[v]) != S.bits(want):
                bad.append((b, v))
            peak = max(peak, max(abs(x) for x in taps[v]))
            heard += any(x != 0.0 for x in taps[v])
        for v in range(13):                      # the chord's slots
            if d.vm.read(S.BUF0 + 0x80 * v, 128) != r.vm.read(S.BUF0 + 0x80 * v, 128):
                other.append((b, v))
    d.frame[:] = frame0                           # the slots as the chord had them
    return dict(blocks=nb, mismatches=len(bad), first=bad[:4], other_slots_differ=len(other), other_first=other[:4],
                peak=peak, blocks_heard=heard, on_at_end={str(v): models[v].on for v in voices},
                insns_mean=sum(insns) / nb, insns_worst=max(insns), ref_insns_mean=sum(rinsns) / nb)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name", nargs="?", default="SM4A")
    ap.add_argument("--quick", action="store_true", help="the play cases on the first copy only")
    a = ap.parse_args()
    S.POOL = POOL                      # make() maps a piece of the upper DDR in both machines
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

    # identity, not armed; the last 20 blocks with a SAMPLE slot triggered (FM Tone in both)
    do, ro = [], []
    for b in range(60):
        if b == 40:
            for dd in (d, r):
                set_voice(dd.frame, 13, 60 << 8, K(), True)
        if b == 41:
            for dd in (d, r):
                set_voice(dd.frame, 13, 60 << 8, K(), False)
        do += P.run(d, 1)[0]
        ro += P.run(r, 1)[0]
    for dd in (d, r):
        set_voice(dd.frame, 13, 60 << 8, K(samp=0), False, typ=0)
    out_eq = all(S.bits(x[0]) == S.bits(y[0]) and S.bits(x[1]) == S.bits(y[1]) for x, y in zip(do, ro))
    sp = d.vm._dm(d.vm.reg("I7"))
    skip = (P.ours(info) + [P.STACK, (sp - 0x20000, sp), (0x2c49d0, 0x2c49d4), (0x2c59d0, 0x2c59d4)] + P.ours(rinfo)
            + [(x, x + 16) for x in S2.REPLY] + [(B.E.sw_to_byte(lo), B.E.sw_to_byte(hi)) for lo, hi in rec["spots"].values()])
    md = P.mem_diff(d.vm, r.vm, skip)
    reply = [x[0] & 0xffff for x in S2.replies(d.vm)]
    res["identity"] = dict(outputs_bit_exact=out_eq, mem_words_differ=len(md), mem_first=[hex(x) for x in md[:8]],
                           lookup5=d.vm.rd32(LOOKUP5), armed=d.vm.rd32(ENG_AT), link=S2.link_state(d.vm), reply_magic=reply)
    ok = ok and out_eq and not md and d.vm.rd32(LOOKUP5) == 0 and d.vm.rd32(ENG_AT) == 0 and reply == [REPLY4, REPLY4]
    print("identity:", res["identity"], flush=True)

    # peek and call
    seq = 1
    pk = {}
    for name, addr, n in (("l1", 0x2e4f48, 12), ("l2", 0x200c2000, 12), ("ddr", 0x80058000, 7), ("upper", POOL + 0x100, 5)):
        before = d.vm.read(addr, 4 * n)
        st0 = S2.link_state(d.vm)
        seq += 1
        S2.set_tail(d, S2.link_frame(seq, addr, [], read=n))
        P.run(d, 1)
        P.run(r, 1)
        st1 = S2.link_state(d.vm)
        pk[name] = ((st1["sum"] - st0["sum"]) & M == sum(struct.unpack(f"<{n}I", before)) & M
                    and st1["frames"] == st0["frames"] + 1 and d.vm.read(addr, 4 * n) == before)
    calls = {}
    for n in ["p5"] + sorted(rec["spots"]):
        fn = sym[f"smp_place_{n}"]
        good = True
        for x in (0, 0x12345678, 0xffffffff):
            st0 = S2.link_state(d.vm)
            seq += 1
            S2.set_tail(d, S3.call_frame(seq, fn, x))
            P.run(d, 1)
            P.run(r, 1)
            st1 = S2.link_state(d.vm)
            good = good and (st1["sum"] - st0["sum"]) & M == S3.place_value(x) and st1["frames"] == st0["frames"] + 1
        calls[n] = good
    res["peek"], res["call"] = pk, calls
    ok = ok and all(pk.values()) and all(calls.values())
    print("peek:", pk, "call:", calls, flush=True)

    # the pool through the link
    pool = pool_bytes(test_samples())
    frames, want_sum, seq = pool_frames(pool, seq + 1)
    for f in frames:
        S2.set_tail(d, f)
        P.run(d, 1)
        P.run(r, 1)
    S2.set_tail(d, zero)
    st = S2.link_state(d.vm)
    res["pool"] = dict(bytes=len(pool), pool_equal=d.vm.read(POOL, len(pool)) == pool, frames=st["frames"],
                       want_frames=len(frames) - 1, sum_ok=st["sum"] == want_sum, refused=st["refused"])
    ok = ok and res["pool"]["pool_equal"] and st["frames"] == len(frames) - 1 and st["sum"] == want_sum
    # an index near 2^32, whose sum with the count wraps: refused, nothing written below the pool
    st0 = S2.link_state(d.vm)
    seq += 1
    S2.set_tail(d, S2.link_frame(seq, 0xfffffff8, [0x11111111] * 12))
    P.run(d, 1)
    P.run(r, 1)
    S2.set_tail(d, zero)
    st1 = S2.link_state(d.vm)
    res["wrap"] = dict(refused=st1["refused"] - st0["refused"], frames=st1["frames"] - st0["frames"],
                       pool_still_equal=d.vm.read(POOL, len(pool)) == pool)
    ok = ok and res["wrap"] == dict(refused=1, frames=0, pool_still_equal=True)
    print("pool:", res["pool"], "wrap:", res["wrap"], flush=True)

    def arm(fn):
        nonlocal seq
        st0 = S2.link_state(d.vm)
        seq += 1
        S2.set_tail(d, arm_frame(seq, fn))
        P.run(d, 1)
        P.run(r, 1)
        S2.set_tail(d, zero)
        st1 = S2.link_state(d.vm)
        return ((st1["sum"] - st0["sum"]) & M == ARMED and st1["frames"] == st0["frames"] + 1
                and d.vm.rd32(ENG_AT + 4) == fn and d.vm.rd32(ENG_AT) == (ARMED if fn else 0)
                and d.vm.rd32(LOOKUP5) == (5 if fn else 0))

    N = 60 << 8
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
    res["arm"], res["play"] = {}, {}
    for i, n in enumerate(B.SM4_ENGINE):
        res["arm"][n] = arm(sym[f"smp_eng_{n}"])
        ok = ok and res["arm"][n]
        rows = {}
        for name, voices, nb, moves, retrig in (cases if i == 0 or not a.quick else cases[:1] + cases[4:5]):
            if i and not a.quick and name not in ("forward", "reverse_loop", "three_slots"):
                continue
            row = play(d, r, sym, pool, voices, nb, moves, retrig)
            rows[name] = row
            silent = name in ("samp_off", "samp_past_count", "empty_part")
            good = row["mismatches"] == 0 and row["other_slots_differ"] == 0 and (row["peak"] == 0.0) == silent
            ok = ok and good
            print(f"play {n} {name}:", "ok" if good else "BAD", {k: row[k] for k in ("blocks", "mismatches", "other_slots_differ",
                                                                                   "peak", "blocks_heard", "insns_mean", "ref_insns_mean")}, flush=True)
        res["play"][n] = rows
    eng = dict(notes=d.vm.rd32(ENG_AT + 8), refused=d.vm.rd32(ENG_AT + 12))
    res["engine_counters"] = eng

    # a reset stops the voices; disarm
    frame0 = bytes(d.frame)
    set_voice(d.frame, 13, N, K(play=2), True)
    P.run(d, 1)
    set_voice(d.frame, 13, N, K(play=2), False)
    P.run(d, 3)
    on_before = d.vm.rd32(ENG_AT + EV0 + EV * 13)
    seq += 1
    S2.set_tail(d, S2.reset_frame(seq))
    P.run(d, 1)
    S2.set_tail(d, zero)
    on_after = d.vm.rd32(ENG_AT + EV0 + EV * 13)
    magic_after = d.vm.rd32(POOL)
    P.run(r, 5)
    res["reset"] = dict(on_before=on_before, on_after=on_after, pool_magic_after=magic_after)
    res["disarm"] = arm(0)
    notes0 = d.vm.rd32(ENG_AT + 8) + d.vm.rd32(ENG_AT + 12)
    set_voice(d.frame, 13, N, K(), True)
    chord_same = True
    for b in range(10):
        P.run(d, 1)
        P.run(r, 1)
        set_voice(d.frame, 13, N, K(), False)
        chord_same = chord_same and all(d.vm.read(S.BUF0 + 0x80 * v, 128) == r.vm.read(S.BUF0 + 0x80 * v, 128) for v in range(13))
    d.frame[:] = frame0
    res["after_disarm"] = dict(engine_not_called=d.vm.rd32(ENG_AT + 8) + d.vm.rd32(ENG_AT + 12) == notes0, chord_slots_same=chord_same)
    ok = (ok and on_before == 1 and on_after == 0 and magic_after == 0 and res["disarm"]
          and res["after_disarm"]["engine_not_called"] and chord_same)
    print("reset:", res["reset"], "disarm:", res["disarm"], res["after_disarm"], flush=True)

    res["predictor_guard_in_stub"] = S.stub_guard(a.name)
    ok = ok and res["predictor_guard_in_stub"]
    res["verdict"] = "PASS" if ok else "FAIL"
    print(res["verdict"])
    (ROOT / f"out/{a.name}/verify-smp4.json").write_text(json.dumps(res, indent=1, default=str))


if __name__ == "__main__":
    main()
