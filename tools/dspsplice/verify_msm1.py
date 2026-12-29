#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""MS1A (notes/MSM1-multi-sample-study.md) in sharcvm: the multi-sample machine, type 6, in the sample engine
(src/msm/smp_eng.c), against RC6A (0.6's DSP) and a float32 model of the new code. SAMPLER's own suites are run on MS1A
by verify_join.py MS1A, unchanged.

  code      RC6A's code blocks unchanged but the engine's place and code5's one address; the lookup's entry 6 is 5;
  identity  no voice of type 6: outputs bit for bit RC6A's, no memory word differs but ours;
  silent    a voice of type 6 with nothing to play gives zeros (not FM Tone), the chord's slots as RC6A's;
  play      a zone played bit for bit the model: once, round its loop, reversed, STRT, a level, the pitch following
            the key fully, half and not at all, TUNE and LEV moving, a retrigger on another zone, an extent 288 MB into
            the pool, three multi-sample voices beside a SAMPLER voice;
  refuse    an extent outside the pool, a wrong magic, a zone number at or past the pack's count, frames past the
            extent, a zone of no frames, a rate, level or tracking outside its range or not a number, the sample
            directory's magic cleared: no note, silence, one more "refused" each;
  heads     the playheads' report names the zone's own sector and position;
  cost      instructions a block with 16 multi-sample voices against 16 SAMPLER voices, and in the block the notes start.

    venv/bin/python tools/dspsplice/verify_msm1.py [MS1A]
"""
import json
import math
import os
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools/sharcvm"))
sys.dont_write_bytecode = True
os.environ.setdefault("SMP_ENG_AT", "0x2e5ac0")

import verify_smp1 as S  # noqa: E402
import verify_smp2 as S2  # noqa: E402
import verify_smp4 as V4  # noqa: E402
import verify_smp8 as V8  # noqa: E402
import verify_smp9 as V9  # noqa: E402
import build as B  # noqa: E402
import memguard  # noqa: E402

P = S2.P
f32 = S.f32
REF = "RC6A"
POOL, SPAN = V4.POOL, 0x19000000
MAGIC, HEAD, ZW = 0x314D5744, 16, 8
MSM_AT = S.SLOT_AT + 16                     # MsmEng: track[16], gain[16]
LOOKUP6 = V4.LOOKUP5 + 4
FAR = 0x12000000


def fbits(x):
    return struct.unpack("<I", struct.pack("<f", x))[0]


def extent(zones, name="TEST"):
    """zones: [dict(lo, hi, vlo, vhi, loop, frames, rate, gain, loop_at, track, rr)] -> the extent's bytes (msm_eng.h)"""
    table = HEAD + ZW * len(zones)
    at = (4 * table + 511) & ~511
    body, ent = b"", []
    for z in zones:
        data = struct.pack(f"<{len(z['frames'])}h", *z["frames"])
        w0 = z.get("lo", 0) | z.get("hi", 127) << 8 | z.get("vlo", 0) << 16 | z.get("vhi", 127) << 24
        if z.get("loop"):
            w0 |= 0x8000
        ent += [w0, at + len(body), len(z["frames"]), fbits(z.get("rate", 1.0)), z.get("rr", 0),
                fbits(z.get("gain", 1.0)), z.get("loop_at", 0), fbits(z.get("track", 1.0))]
        body += data + bytes(-len(data) % 512)
    total = at + len(body)
    nm = name.encode()[:16].ljust(16, b"\0")
    head = [MAGIC, 0, len(zones), total, *struct.unpack("<4I", nm)] + [0] * 8
    out = struct.pack(f"<{len(head) + len(ent)}I", *head, *ent)
    return out + bytes(at - len(out)) + body


END_PLAYS = False                           # MULTI of 0.7 (verify_multi.py) plays the shortest part of a zone when STRT is at its end

def K(base, zone=0, tune=64.0, play=3, strt=0.0, lev=100.0):
    """a type-6 voice's knob row as the main processor writes it; base: the extent's pool byte offset"""
    return {0: int(tune * 256), 1: play << 8, 2: (base >> 2) & 0xffff, 3: zone, 4: int(strt * 256),
            5: (base >> 2) >> 16, 6: 0, 7: int(lev * 256)}


class Model:
    """msm_eng.c's part for one slot of type 6, in float32. mem: {pool byte offset: bytes}, the pool as loaded"""

    def __init__(self, mem, magic_ok=True):
        self.mem, self.magic_ok = mem, magic_ok
        self.on, self.lev, self.mode, self.lo = 0, 0.0, 0, 0
        self.track, self.gain = 1.0, 1.0

    def rd(self, off, n=1):
        for base, b in self.mem.items():
            if base <= off and off + 4 * n <= base + len(b):
                return struct.unpack_from(f"<{n}I", b, off - base)
        return (0,) * n

    def start(self, k):
        self.on = 0
        idx = k[2] | k[5] << 16
        if not self.magic_ok or idx > (SPAN >> 2) - (HEAD + ZW):
            return 0
        off = idx << 2
        h = self.rd(off, 4)
        size, i = h[3], k[3]
        if h[0] != MAGIC or size > SPAN - off or 4 * (HEAD + ZW + ZW * i) > size or i >= h[2]:
            return 0
        z = self.rd(off + 4 * (HEAD + ZW * i), 8)
        x, frames = z[1] & ~3, z[2]
        rate, gain, track = (struct.unpack("<f", struct.pack("<I", z[j]))[0] for j in (3, 5, 7))
        a = int(f32(f32(float(k[4])) * f32(f32(float(frames)) * f32(0.000032552083))))
        if not (x < size and frames <= (size - x) >> 1 and a + 2 <= frames and 0.0 < rate <= 65536.0 and 0.0 <= gain <= 16.0
                and -16.0 <= track <= 16.0):
            return 0
        b = frames - 2
        lp = min(z[6], b)
        self.mode = min((k[1] + 128) >> 8, 3)
        for base, bb in self.mem.items():
            if base <= off + x and off + x + 2 * frames <= base + len(bb):
                self.data = struct.unpack_from(f"<{frames}h", bb, off + x - base)
        self.lo, self.hi, self.loop = a, b, lp
        self.rate = struct.unpack("<f", struct.pack("<I", z[3]))[0]
        self.lev = f32(f32(float(k[7])) * f32(0.0000390625))
        self.track = struct.unpack("<f", struct.pack("<I", z[7]))[0]
        self.gain = struct.unpack("<f", struct.pack("<I", z[5]))[0]
        self.pos, self.frac = (a, 0) if self.mode >= 2 else (b, 0xffff)
        self.sector = (off + x) >> 9
        self.on = 1
        return 1

    def step(self, note, k):
        n = f32(f32(float(note)) * f32(0.00390625))
        n = f32(f32(f32(n - f32(60.0)) * self.track) + f32(60.0))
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

    def block(self, note, k, trig):
        if trig:
            self.start(k)
        step = 0
        if self.on:
            step = self.step(note, k)
            t = f32(f32(float(k[7])) * f32(0.0000390625))
            self.lev = f32(self.lev + f32(f32(t - self.lev) * f32(0.25)))
        gain = f32(f32(self.lev * f32(0.0000152587890625)) * self.gain)
        si, sf = step >> 16, step & 0xffff
        low = self.loop if self.mode == 1 else self.lo
        out = []
        for _ in range(32):
            o = 0.0
            if self.on:
                fa = f32(float(self.data[self.pos]))
                fb = f32(float(self.data[self.pos + 1]))
                t = f32(f32(float(self.frac)) * f32(0.0000152587890625))
                o = f32(f32(fa + f32(f32(fb - fa) * t)) * gain)
                if self.mode >= 2:
                    self.frac += sf
                    self.pos += si + (self.frac >> 16)
                    self.frac &= 0xffff
                    if self.pos > self.hi:
                        if self.mode == 2:
                            self.pos = self.loop + (self.pos - self.hi - 1)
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
                            if self.pos < low or self.pos > self.hi:
                                self.pos = self.hi
                        else:
                            self.pos, self.on = low, 0
            out.append(o)
        return out


def boot(name):
    S.POOL = POOL
    d, info = S.make(name)
    r, rinfo = S.make(REF)
    for _ in range(30):
        P.run(d, 1)
        P.run(r, 1)
    return d, r, info, rinfo


def put(vm, off, data):
    """bytes into the pool at a byte offset (a far place gets its own piece of memory)"""
    if off + len(data) > 0x40000:
        S.map_big(vm, [POOL + (off & ~0xfff)], size=((off & 0xfff) + len(data) + 0xfff) & ~0xfff)
    vm.write(POOL + off, data)


def play(d, r, sym, voices, nb, moves=None, retrig=None):
    """voices: {slot: (type, note 8.8, knobs, model)}; moves: {block: {slot: knobs}}; retrig: {block: {slot: knobs}}.
    Each voice's buffer at the stub's hand-back against its model, the chord's 13 slots against the reference's"""
    frame0 = bytes(d.frame)
    cur = {v: dict(k) for v, (_, _, k, _) in voices.items()}
    bad, other, ins, peak, heard = [], [], [], 0.0, 0
    for b in range(nb):
        for v, k in (moves or {}).get(b, {}).items():
            cur[v].update(k)
        again = (retrig or {}).get(b, {})
        for v, k in again.items():
            cur[v].update(k)
        for v, (typ, note, _, _) in voices.items():
            V4.set_voice(d.frame, v, note, cur[v], b == 0 or v in again, typ=typ)
        taps = {}

        def at_tap():
            for v in voices:
                taps[v] = d.vm.rdf(S.BUF0 + 0x80 * v, 32)

        _, _, n = S.block_probed(d, [(sym["smp_resume"], at_tap)])
        S.block_probed(r, [])
        ins.append(n)
        for v, (typ, note, _, m) in voices.items():
            want = m.block(note, cur[v], b == 0 or v in again)
            if S.bits(taps[v]) != S.bits(want):
                bad.append((b, v))
            peak = max(peak, max(abs(x) for x in taps[v]))
            heard += any(x != 0.0 for x in taps[v])
        for v in range(13):
            if v not in voices and d.vm.read(S.BUF0 + 0x80 * v, 128) != r.vm.read(S.BUF0 + 0x80 * v, 128):
                other.append((b, v))
    d.frame[:] = frame0
    memguard.check()
    return dict(blocks=nb, mismatches=len(bad), first=bad[:4], other_slots_differ=len(other), peak=round(peak, 4),
                blocks_heard=heard, on_at_end={str(v): voices[v][3].on for v in voices},
                insns_first=ins[0], insns_mean=round(sum(ins[1:]) / max(1, nb - 1)), insns=ins)


def test_zones():
    sine = [int(round(26000 * math.sin(2 * math.pi * 440 * i / 48000))) for i in range(2400)]
    ramp = [((i * 7919) % 40001) - 20000 for i in range(1201)]
    # a loop of 100 frames from frame 300: the zone ends at the loop's last frame and one copy of the loop's first
    cyc = [int(round(15000 * math.sin(2 * math.pi * (i - 300) / 100))) if i >= 300 else i * 40 for i in range(400)]
    cyc.append(cyc[300])
    decay = [int(round(20000 * math.exp(-i / 300) * math.sin(2 * math.pi * 1000 * i / 24000))) for i in range(900)]
    return [dict(lo=0, hi=47, frames=sine),
            dict(lo=48, hi=59, frames=ramp, rate=0.5, gain=0.5),
            dict(lo=60, hi=71, frames=cyc, loop=True, loop_at=300, rate=f32(44100 / 48000)),
            dict(lo=72, hi=72, frames=decay, track=0.0, rate=f32(0.5 * 2 ** (-12 / 12))),
            dict(lo=73, hi=127, frames=sine, track=0.5, gain=f32(1.4125))]


def main(name="MS1A"):
    res, ok = {"name": name, "ref": REF}, True

    def check(key, cond, row):
        nonlocal ok
        ok = ok and bool(cond)
        res[key] = dict(row, ok=bool(cond))
        print(("ok   " if cond else "FAIL ") + key, json.dumps(row)[:600], flush=True)

    d, r, info, rinfo = boot(name)
    sym = {k: int(v, 16) for k, v in info["symbols"].items()}
    rec = B.RECIPES[name]
    pc = tuple(B.E.sw_to_byte(x) for x in rec["spots"]["pc"])

    # code
    same, c5 = {}, None
    for row in rinfo["layout_check"]["rows"]:
        if "(sw_code)" in row["what"]:
            lo, hi = (int(x, 16) for x in row["core"].split("-"))
            a, b = d.vm.read(lo, hi - lo), r.vm.read(lo, hi - lo)
            if "t38_pc" in row["what"]:
                continue
            if "code5" in row["what"]:
                c5 = [i for i in range(0, hi - lo) if a[i] != b[i]]
                continue
            same[row["what"]] = a == b
    check("code", all(same.values()) and c5 is not None and len(c5) <= 4 and d.vm.rd32(LOOKUP6) == 5
          and r.vm.rd32(LOOKUP6) == 0 and d.vm.rd32(V4.LOOKUP5) == 5 and pc[0] <= B.E.sw_to_byte(sym["smp_eng_pc"]) < pc[1],
          dict(rc6a_blocks_same=same, code5_bytes_differ=len(c5 or []), lookup6=d.vm.rd32(LOOKUP6), ref_lookup6=r.vm.rd32(LOOKUP6)))

    # identity: no voice of ours
    do, ro = [], []
    for _ in range(40):
        do += P.run(d, 1)[0]
        ro += P.run(r, 1)[0]
    out_eq = all(S.bits(x[0]) == S.bits(y[0]) and S.bits(x[1]) == S.bits(y[1]) for x, y in zip(do, ro))
    sp = d.vm._dm(d.vm.reg("I7"))
    skip = (P.ours(info) + P.ours(rinfo) + [P.STACK, (sp - 0x20000, sp), pc, (LOOKUP6, LOOKUP6 + 4), (V4.ENG_AT + 4, V4.ENG_AT + 8),
                                            (0x2c49d0, 0x2c49d4), (0x2c59d0, 0x2c59d4)] + [(x, x + 32) for x in S2.REPLY])
    md = P.mem_diff(d.vm, r.vm, skip)
    check("identity", out_eq and not md, dict(outputs_bit_exact=out_eq, mem_words_differ=len(md), first=[hex(x) for x in md[:6]]))

    # the pool: a small 'DWS2' directory with one sample (SAMPLER's), and the multi-sample's extent at 0x10000
    smp = V4.test_samples()
    zones = test_zones()
    ext = extent(zones)
    base = 0x10000
    dws = V8.directory([(base + len(ext), len(smp[0][0]), 1.0, "SINE440")])
    sdata = struct.pack(f"<{len(smp[0][0])}h", *smp[0][0])
    for vm in (d.vm,):
        put(vm, 0, dws)
        put(vm, base, ext)
        put(vm, base + len(ext), sdata + bytes(-len(sdata) % 4))
    mem = {base: ext}
    smodel_pool = V4.pool_bytes([(smp[0][0], 1.0, "SINE440")])

    def mv(zone=0, note=60 << 8, **kw):
        return (6, note, K(base, zone, **kw), Model(mem))

    n0, f0 = d.vm.rd32(V4.ENG_AT + 8), d.vm.rd32(V4.ENG_AT + 12)

    # a voice of type 6 with nothing to play
    sil = play(d, r, sym, {13: (6, 60 << 8, K(0), Model(mem))}, 6)
    sil.pop("insns")
    check("silent", sil["mismatches"] == 0 and sil["peak"] == 0.0 and sil["other_slots_differ"] == 0
          and d.vm.rd32(V4.ENG_AT + 12) == f0 + 1, dict(sil, refused=d.vm.rd32(V4.ENG_AT + 12) - f0))

    cases = [
        ("once", {13: mv(0)}, 90, None, None),
        ("level_and_rate", {13: mv(1)}, 90, None, None),
        ("loop", {13: mv(2, play=2)}, 80, None, None),
        ("loop_pitched", {13: mv(2, note=(67 << 8) + 40, play=2)}, 60, None, None),
        ("reverse", {13: mv(1, play=0)}, 90, None, None),
        ("reverse_loop", {13: mv(2, play=1)}, 60, None, None),
        ("start_at_half", {13: mv(0, strt=60.0)}, 50, None, None),
        ("fixed_pitch", {13: mv(3, note=84 << 8)}, 60, None, None),
        ("half_tracking", {13: mv(4, note=84 << 8)}, 60, None, None),
        ("tune_and_lev_move", {13: mv(2, play=2)}, 60,
         {10: {13: {0: int(71.5 * 256)}}, 20: {13: {7: 30 << 8}}, 40: {13: {0: 52 << 8, 7: 127 << 8}}}, None),
        ("retrigger_other_zone", {13: mv(0)}, 40, None, {17: {13: K(base, 1)}}),
        ("three_voices", {13: mv(0), 14: mv(2, note=72 << 8, play=2), 15: mv(1, note=48 << 8, play=1)}, 50, None, None),
        ("two_and_a_sampler", {13: mv(4, note=79 << 8), 14: mv(2, note=55 << 8, play=2),      # slots 0 to 12 are the chord's
                               15: (5, 60 << 8, V4.K(samp=1), V4.Model(smodel_pool))}, 50, None, None),
    ]
    rows, good = {}, True
    for key, voices, nb, moves, retrig in cases:
        row = play(d, r, sym, voices, nb, moves, retrig)
        rows[key] = row
        g = row["mismatches"] == 0 and row["peak"] > 0.05 and row["blocks_heard"] >= 10 and row["other_slots_differ"] == 0
        good = good and g
        row.pop("insns")
        print(("ok   " if g else "FAIL ") + "play " + key, json.dumps(row)[:300], flush=True)
    res["play"] = rows
    ok = ok and good
    notes = d.vm.rd32(V4.ENG_AT + 8) - n0
    check("notes counted", notes == 18, dict(notes=notes))

    # far into the pool, and at its very end
    far_ext = extent(zones[1:2])
    end = (SPAN - len(far_ext)) & ~511
    put(d.vm, FAR, far_ext)
    put(d.vm, end, far_ext)
    fm = {FAR: far_ext, end: far_ext}
    a = play(d, r, sym, {13: (6, 60 << 8, K(FAR, 0), Model(fm))}, 60)
    b = play(d, r, sym, {13: (6, 60 << 8, K(end, 0, play=1), Model(fm))}, 60)
    a.pop("insns")
    b.pop("insns")
    check("far", all(x["mismatches"] == 0 and x["peak"] > 0.05 for x in (a, b)),
          dict(at=hex(FAR), once=a, at_the_end=dict(offset=hex(end), **b)))

    # refusals: each silent, each one more "refused"
    bad_magic = bytearray(ext)
    bad_magic[0] ^= 1
    short = bytearray(extent(zones[:1]))
    struct.pack_into("<I", short, 12, 4 * (HEAD + ZW) + 100)            # the extent says it ends inside its first zone
    longz = bytearray(extent(zones[:1]))
    struct.pack_into("<I", longz, 4 * (HEAD + 2), len(zones[0]["frames"]) + 4000)   # more frames than the extent holds
    nofr = bytearray(extent(zones[:1]))
    struct.pack_into("<I", nofr, 4 * (HEAD + 2), 1)
    over = bytearray(extent(zones[:1]))
    struct.pack_into("<I", over, 12, SPAN)                              # an extent longer than the pool's rest
    put(d.vm, 0x30000, bytes(bad_magic))
    put(d.vm, 0x34000, bytes(short))
    put(d.vm, 0x38000, bytes(longz))
    put(d.vm, 0x3c000, bytes(nofr))
    put(d.vm, 0x2c000, bytes(over))
    # a zone's rate, level and tracking outside their ranges, or no numbers at all: each its own extent at 0x44000 on
    floats = {}
    for j, (key, word, value) in enumerate((("rate 0", 3, 0.0), ("rate below 0", 3, -1.0), ("rate not a number", 3, float("nan")), ("rate 70000", 3, 70000.0),
                                             ("level below 0", 5, -0.5), ("level 17", 5, 17.0), ("level infinite", 5, float("inf")),
                                             ("level not a number", 5, float("nan")), ("tracking 17", 7, 17.0),
                                             ("tracking -17", 7, -17.0), ("tracking not a number", 7, float("nan")))):
        e = bytearray(extent(zones[:1]))
        struct.pack_into("<f", e, 4 * (HEAD + word), value)
        put(d.vm, 0x44000 + 0x4000 * j, bytes(e))
        floats[key] = 0x44000 + 0x4000 * j
    edge = bytearray(extent(zones[:1]))                                 # the ranges' own ends play
    struct.pack_into("<f", edge, 4 * (HEAD + 5), 16.0)
    struct.pack_into("<f", edge, 4 * (HEAD + 7), -16.0)
    put(d.vm, 0x40000, bytes(edge))
    ends = play(d, r, sym, {13: (6, 60 << 8, K(0x40000), Model({0x40000: bytes(edge)}))}, 12)
    ends.pop("insns")
    ref_rows = {"the ranges' ends play": ends["mismatches"] == 0 and ends["peak"] > 0.5}
    for key, k in (("outside the pool", K(SPAN - 32)), ("far outside", {**K(0), 2: 0xffff, 5: 0xffff}),
                   ("wrong magic", K(0x30000)), ("zone past the extent", K(base, len(zones))),
                   ("zone far past", K(base, 0xffff)), ("extent ends in the zone", K(0x34000)),
                   ("frames past the extent", K(0x38000)), ("one frame", K(0x3c000)), ("extent past the pool", K(0x2c000)),
                   *(() if END_PLAYS else (("start at the end", K(base, 0, strt=120.0)),)), *((key, K(at)) for key, at in floats.items())):
        f1 = d.vm.rd32(V4.ENG_AT + 12)
        row = play(d, r, sym, {13: (6, 60 << 8, k, Model({}, magic_ok=False))}, 3)
        ref_rows[key] = row["peak"] == 0.0 and row["mismatches"] == 0 and d.vm.rd32(V4.ENG_AT + 12) == f1 + 1
    put(d.vm, 0, bytes(4))                                              # the sample directory's magic cleared
    f1 = d.vm.rd32(V4.ENG_AT + 12)
    row = play(d, r, sym, {13: (6, 60 << 8, K(base), Model(mem, magic_ok=False))}, 3)
    ref_rows["directory magic cleared"] = row["peak"] == 0.0 and d.vm.rd32(V4.ENG_AT + 12) == f1 + 1
    put(d.vm, 0, dws)
    check("refuse", all(ref_rows.values()), ref_rows)

    # the playheads
    wrong, playing = [], 0
    kn = {2: K(base, 0), 9: K(base, 2, play=2)}
    frame0 = bytes(d.frame)
    for b in range(40):
        for v, k in kn.items():
            V4.set_voice(d.frame, v, 60 << 8, k, b == 0, typ=6)
        P.run(d, 1)
        w, same2 = V9.pairs(d.vm)
        for i in (0, 2):
            v = w[i] >> 28
            e = V9.engine(d.vm, v)
            want, c = v << 28, v << 28
            if e["on"]:
                want |= 0x8000000 | e["pos"] >> 1
                c |= (e["data"] - POOL) >> 9
                playing += v in kn
                zi = 0 if v == 2 else 2
                zoff = struct.unpack_from("<I", ext, 4 * (HEAD + ZW * zi + 1))[0]
                if v in kn and (e["data"] - POOL) != base + zoff:
                    wrong.append(("data", b, v))
            c |= V9.check_byte(want) << 20
            if not same2 or (w[i], w[i + 1]) != (want, c):
                wrong.append((b, v, hex(w[i]), hex(want)))
    d.frame[:] = frame0
    check("heads", not wrong and playing >= 8, dict(pairs_playing=playing, wrong=wrong[:3]))

    # cost: 16 voices of each machine, the same frames (a long loop so nothing ends)
    lz = [dict(lo=0, hi=127, frames=test_zones()[0]["frames"] + [test_zones()[0]["frames"][0]], loop=True, loop_at=0)]
    lext = extent(lz)
    put(d.vm, 0x20000, lext)
    lm = {0x20000: lext}
    # every voice is started again in block 6: that block against its neighbours is what sixteen starts cost. The blocks
    # after it are averaged over 112, since a block in which a voice goes round its loop costs a few instructions more
    again = {6: {v: {} for v in range(16)}}
    multi = play(d, r, sym, {v: (6, (48 + 2 * v) << 8, K(0x20000, 0, play=2), Model(lm)) for v in range(16)}, 120, None, again)
    samp = play(d, r, sym, {v: (5, (48 + 2 * v) << 8, V4.K(samp=1, play=2), V4.Model(smodel_pool)) for v in range(16)}, 120,
                None, again)
    per = {}
    for key, row in (("multi", multi), ("sampler", samp)):
        ins = row.pop("insns")
        per[key + "_block"] = round(sum(ins[8:]) / len(ins[8:]))
        per[key + "_a_start_more"] = round((ins[6] - (ins[5] + ins[7]) / 2) / 16)
    per["a_multi_voice_more_than_a_sampler_voice"] = round((per["multi_block"] - per["sampler_block"]) / 16, 1)
    check("cost", multi["mismatches"] == 0 and samp["mismatches"] == 0
          and abs(per["a_multi_voice_more_than_a_sampler_voice"]) <= 40 and per["multi_a_start_more"] < 1000, per)

    res["verdict"] = "PASS" if ok else "FAIL"
    print(res["verdict"])
    out = ROOT / f"out/{name}"
    out.mkdir(parents=True, exist_ok=True)
    json.dump(res, open(out / "verify_msm1.json", "w"), indent=1)
    return ok


if __name__ == "__main__":
    sys.exit(0 if main(*sys.argv[1:2]) else 1)
