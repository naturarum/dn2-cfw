#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""MULTI in the sample engine (recipe MS2A: src/smp/smp_eng.c with SMP_MULTI, src/smp/multi.c; notes/MSM1-multi-sample-study.md
section 11) in sharcvm, against the engine it is built on (REF) and a float32 model:

  code      the engine it is built on, unchanged but for the sample engine's place and code5's one address; entry 6 is 5;
  identity  no voice of type 6: outputs bit for bit REF's, no memory word differs but ours;
  silent    a voice of type 6 with nothing to play gives zeros (not FM Tone), the chord's slots as REF's;
  play      a zone played bit for bit the model: once, round its loop, reversed, STRT, a level, the pitch following the key fully, half
            and not at all, TUNE and LEV moving, a retrigger on another zone, 288 MB into the pool, beside a SAMPLER voice;
  end       STRT at a zone's end, and past it: its last 32 frames, or all of a shorter one, in every play mode;
  gone      the directory entry emptied or naming another place: the voice fades, never louder, and ends; the others go on;
  refuse    everything that makes no sense: no note, silence, one more "refused" each;
  heads     the playheads' report names the zone's own sector and position;
  ddr       in a note's start only the hand-written copy loop reads outer memory (notes/MR04 section 12);
  cost      instructions a block with 16 MULTI voices against 16 SAMPLER voices, and what a start costs.

    venv/bin/python tools/dspsplice/verify_join.py MS2A multi       (and multi2: end, gone, ddr; or: verify_multi.py [NAME])

The cases are verify_msm1.py's (MULTI's first form, 24 Dec 2026), with the multi-sample named by its directory entry and the loops as
RC8A has them."""
import os
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "tools/sharcvm")]
for k, x in (("SMP_ENG_AT", "0x2e5ac0"), ("SMP_DIR1K", "1"), ("SMP_CYCLE", "1"), ("SMP_MULTI", "1")):
    os.environ.setdefault(k, x)
import verify_msm1 as V  # noqa: E402
import verify_smp1 as S  # noqa: E402
import verify_smp4 as V4  # noqa: E402
import verify_smp8 as V8  # noqa: E402

f32, POOL, N = V.f32, V.POOL, 1152
REG = {}                                    # a piece's place in the pool -> its directory entry


def K(base, zone=0, tune=64.0, play=3, strt=0.0, lev=100.0):
    """a type-6 voice's knob row as the main processor writes it (multi.h)"""
    n = REG.setdefault(base, 1024 + len(REG))
    return {0: int(tune * 256), 1: play << 8, 2: zone, 3: n, 4: int(strt * 256), 5: 0, 6: 0, 7: int(lev * 256)}


class Model(V.Model):
    """V.Model with the entry in word 3, STRT to the nearest frame, and a loop's last frame read with its first"""

    def start(self, k):
        base = next((b for b, n in REG.items() if n == k[3]), 0)
        self.on = 0
        if not self.magic_ok or not 0x4808 <= base <= V.SPAN - 4 * (V.HEAD + V.ZW):
            return 0
        h = self.rd(base, 4)
        size, i = h[3], k[2]
        if h[0] != V.MAGIC or size > V.SPAN - base or 4 * (V.HEAD + V.ZW + V.ZW * i) > size or i >= h[2]:
            return 0
        z = self.rd(base + 4 * (V.HEAD + V.ZW * i), 8)
        x, frames = z[1] & ~3, z[2]
        rate, gain, track = (struct.unpack("<f", struct.pack("<I", z[j]))[0] for j in (3, 5, 7))
        a = min(int(f32(f32(f32(float(k[4])) * f32(f32(float(frames)) * f32(0.000032552083))) + 0.5)), max(0, frames - 32))
        if not (x < size and frames <= (size - x) >> 1 and a + 2 <= frames and 0.0 < rate <= 65536.0 and 0.0 <= gain <= 16.0
                and -16.0 <= track <= 16.0):
            return 0
        self.mode = min((k[1] + 128) >> 8, 3)
        for at, bb in self.mem.items():
            if at <= base + x and base + x + 2 * frames <= at + len(bb):
                self.data = struct.unpack_from(f"<{frames}h", bb, base + x - at)
        self.lo, self.hi, self.loop = a, frames - 2, min(z[6], frames - 2)
        self.rate, self.track, self.gain = rate, track, gain
        self.lev = f32(f32(float(k[7])) * f32(0.0000390625))
        self.pos, self.frac = (a, 0) if self.mode >= 2 else (self.hi, 0 if self.mode == 1 else 0xffff)
        self.on = 1
        return 1

    def block(self, note, k, trig, gone=False):
        if trig:
            self.start(k)
        step = 0
        if self.on:
            step = self.step(note, k)
            t = 0.0 if gone else f32(f32(float(k[7])) * f32(0.0000390625))
            if gone and self.lev < f32(0.001):
                self.on = 0
            self.lev = f32(self.lev + f32(f32(t - self.lev) * f32(0.25)))
        gain = f32(f32(self.lev * f32(0.0000152587890625)) * self.gain)
        si, sf = step >> 16, step & 0xffff
        ring = self.mode in (1, 2)
        low = self.loop if self.mode == 1 else self.lo
        size = self.hi - self.loop + 1 if self.on else 0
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
                            self.pos -= size
                            if self.pos > self.hi:
                                self.pos -= size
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
                            self.pos += size
                            if self.pos < low:
                                self.pos += size
                            if self.pos < low or self.pos > self.hi:
                                self.pos = self.hi
                        else:
                            self.pos, self.on = low, 0
            out.append(o)
        return out


def entries(vm):
    for base, n in REG.items():
        vm.write(POOL + 8 + 16 * n, struct.pack("<IIfI", base, 4, 1.0, 0))


def directory(samples):
    head = [V4.MAGIC, N, 0, 0, 0, 0]
    for off, frames, rate, _ in samples:
        head += [off, frames, V.fbits(rate), 0]
    head += [0] * (2 + 4 * N - len(head))
    return struct.pack("<%dI" % len(head), *head)


_put, _play = V.put, V.play


def put(vm, off, data):
    _put(vm, off, data)
    if off == 0 and len(data) > 16:         # the directory written anew: the multi-samples' entries with it
        entries(vm)


def play(d, r, sym, voices, nb, moves=None, retrig=None):
    entries(d.vm)
    return _play(d, r, sym, voices, nb, moves, retrig)


V.K, V.Model, V.put, V.play, V8.directory = K, Model, put, play, directory
V.END_PLAYS = True
V.MSM_AT = S.SLOT_AT + 16


def end(name):
    """STRT at its end: something is always left to play"""
    d, r, info, _ = V.boot(name)
    sym = {k: int(v, 16) for k, v in info["symbols"].items()}
    ramp = [((i * 7919) % 40001) - 20000 for i in range(1201)]
    zs = V.test_zones()[:3] + [dict(lo=0, hi=127, frames=ramp[:n]) for n in (2, 3, 20, 32, 33, 34, 35)]
    ext, base, rows = V.extent(zs), 0x10000, {}
    put(d.vm, 0, directory([]))
    put(d.vm, base, ext)
    entries(d.vm)
    n0, f0 = d.vm.rd32(V4.ENG_AT + 8), d.vm.rd32(V4.ENG_AT + 12)
    plays = [(z, m, s) for z in range(len(zs)) for m in range(4) for s in (119.9, 120.0, 127.99)]
    for i in range(0, len(plays), 3):
        voices = {13 + j: (6, 60 << 8, K(base, z, play=m, strt=s), Model({base: ext})) for j, (z, m, s) in enumerate(plays[i:i + 3])}
        row = play(d, r, sym, voices, 6)
        if row["mismatches"] or row["other_slots_differ"] or not row["peak"] > 0.0:
            rows[str(plays[i:i + 3])] = {k: v for k, v in row.items() if k != "insns"}
    ok = not rows and d.vm.rd32(V4.ENG_AT + 8) - n0 == len(plays) and d.vm.rd32(V4.ENG_AT + 12) == f0
    print(("ok   " if ok else "FAIL ") + "end", dict(plays=len(plays), wrong=dict(list(rows.items())[:2])), flush=True)
    return ok


def gone(name):
    """the entry of a sounding voice goes, or names another place"""
    d, r, info, _ = V.boot(name)
    sym = {k: int(v, 16) for k, v in info["symbols"].items()}
    ext = V.extent(V.test_zones())
    base, other, third = 0x10000, 0x20000, 0x30000
    put(d.vm, 0, directory([]))
    for at in (base, other, third):
        put(d.vm, at, ext)
    mem = {base: ext, other: ext, third: ext}
    voices = {13: (K(base, 2, play=2), Model(mem)), 14: (K(other, 2, play=2), Model(mem)), 15: (K(third, 2, play=2), Model(mem))}
    entries(d.vm)
    bad, level, ends = [], {}, {}
    for b in range(80):
        if b == 20:
            d.vm.write(POOL + 8 + 16 * REG[base], bytes(16))                                        # emptied
            d.vm.write(POOL + 8 + 16 * REG[other], struct.pack("<IIfI", third, 4, 1.0, 0))          # another one's place
        for v, (k, _) in voices.items():
            V4.set_voice(d.frame, v, 60 << 8, k, b == 0, typ=6)
        taps = {}

        def tap():
            for v in voices:
                taps[v] = d.vm.rdf(S.BUF0 + 0x80 * v, 32)
        S.block_probed(d, [(sym["smp_resume"], tap)])
        for v, (k, m) in voices.items():
            want = m.block(60 << 8, k, b == 0, gone=b >= 20 and v != 15)
            if S.bits(taps[v]) != S.bits(want):
                bad.append((b, v))
            level.setdefault(v, []).append(max(abs(x) for x in taps[v]))
    for v in voices:
        last = max(i for i, x in enumerate(level[v]) if x)
        ends[v] = last + 1 - 20 if last < 79 else None
    ok = not bad and ends[13] and ends[13] < 40 and ends[14] and ends[14] < 40 and ends[15] is None \
        and all(max(level[v][20:]) <= max(level[v][:20]) for v in (13, 14))
    print(("ok   " if ok else "FAIL ") + "gone", dict(blocks_wrong=bad[:4], silent_after_blocks=ends), flush=True)
    return ok


def ddr(name):
    """a note's start, instruction by instruction: only mvk_fill touches outer memory, and nothing jumps right behind it"""
    import missflow as MF
    from vm import ST_DECODE
    d, r, info, _ = V.boot(name)
    ins, slow = MF.decode(name)
    sym = {k: int(v, 16) for k, v in info["symbols"].items()}
    ext = V.extent(V.test_zones())
    put(d.vm, 0, directory([]))
    put(d.vm, 0x10000, ext)
    k = K(0x10000, 2, play=2)
    entries(d.vm)
    V4.set_voice(d.frame, 13, 60 << 8, k, True, typ=6)
    at, out = sym["multi_start_pd"], []
    s32 = lambda v: v - (1 << 32) if v & 0x80000000 else v      # noqa: E731

    def step():
        vm = d.vm
        ret = (vm.rd32(vm.reg("I7") + 4) + 1) & 0xffffff        # the caller's CJUMP pushed the place before it goes on
        vm.lib.vm_set_stop(vm.h, ret)
        while vm.pc != ret and len(out) < 4000:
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
    S.block_probed(d, [(at, step)])
    flush = sorted({i - 2 if ins[out[i][0]][1] in ("25c", "21c", "16a") else i for i in range(len(out) - 1)
                    if out[i][0] in ins and out[i + 1][0] != out[i][0] + ins[out[i][0]][0]
                    and (ins[out[i][0]][1] in MF.FLOW or ins[out[i][0]][1] in ("25c", "21c") or out[i][0] in slow)})
    foreign, near, n = set(), 99, 0
    for i, (pc, acc) in enumerate(out):
        for a, wr in acc:
            n += 1
            if ins[pc][2] != "mvk_fill":
                foreign.add("%s at %#x -> %#x" % (ins[pc][2], pc, a))
            near = min([near] + [f - i for f in flush if f >= i][:1])
    ok = not foreign and near >= MF.NEAR and n == 15 and len(out) < 4000
    print(("ok   " if ok else "FAIL ") + "ddr", dict(instructions=len(out), reads=n, by_compiled_code=sorted(foreign)[:3], least_distance=near), flush=True)
    return ok


def main(name="MS2A", half=0, ref=None):
    """half 1: the cases of verify_msm1.py; 2: end, gone and ddr; 0: both"""
    ref = ref or {"MS3A": "RC8A", "MS4A": "RC9F", "MS5A": "RC9G"}.get(name, "RC9E")         # the engine it is built on
    V.REF = ref
    ok = V.main(name) if half != 2 else True
    if half != 1:
        REG.clear()
        ok = end(name) and ok
        REG.clear()
        ok = gone(name) and ok
        REG.clear()
        ok = ddr(name) and ok
    print("PASS" if ok else "FAIL")
    return ok


if __name__ == "__main__":
    sys.exit(0 if main(*sys.argv[1:2]) else 1)
