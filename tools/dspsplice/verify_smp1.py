# SPDX-License-Identifier: GPL-2.0-or-later
"""SMP1 step 1: check SM1A (the SAMPLE machine's voice on DW01's DSP, src/smp/smp_voice.c) in sharcvm, with the stock
13-note chord of verify_sfp1.py playing beside it (the DSP state dumped by the coupled emulator, its frame replayed).

  identity  no voice slot of type 5: every output sample bit for bit SFGC's (DW01's DSP), every memory word outside
            our ranges equal after the run, smp_block called once a block, no note started;
  play      a free voice slot set to type 5, a note triggered in the first block, the pool filled with two test
            samples: the slot's buffer as our voice leaves it (read where the stub hands back to the stock code)
            bit for bit a float32 model of smp_voice.c, block by block, to the sample's end and the zeros after it;
            every register there as it was when the stub was entered, but I12 (scratch: the stock code calls a
            routine before it reads I12 again; the identity run fills it with a pattern at the same place); every
            other slot's buffer at the block's end equal to SFGC's with the same frame; the tone in the main output;
  pitch     note 72: the step exactly twice note 60's; note 48: half;
  select    the row's word 2 picks sample 1 (its rate 0.5);
  chord     three slots of type 5 triggered in one block, each exact;
  retrig    a second trigger while the sample plays starts it again;
  empty     no pool (no magic): the trigger is refused, the buffer zeros;
  load      instructions a block against SFGC, with 0, 1 and 3 SAMPLE voices;
  predictor (SM1C) the stub's text sets SHBTB_CFG's DIS after saving R0 and R1 and clears it before the register
            loads; in every block one core-register write between the stub's entry and smp_block and one between
            smp_block and the hand-back (none in a build without the guard). sharcvm models no predictor.
usage: verify_smp1.py [SM1A] [--blocks NB]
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
sys.path.insert(0, str(ROOT / "tools/sharcvm"))
import verify_sfp1 as P  # noqa: E402
import vmrun  # noqa: E402
import emudump  # noqa: E402
from vm import STOP_PC, ST_STOP, VMError  # noqa: E402

REF = "SFGC"
ENTRY_SW = 0x1c9448
POOL, POOL_BYTES, MAGIC, SMP_MAX = 0x80020000, 0x38000, 0x31535744, 8
BIG = ("SM2A",)            # recipes built with -DSMP_BIG (smp_voice.h)
SLOT_AT = 0x2e5e00
BUF0, NOTES = 0x804acf90, 0x254b14
KEEP = [(0x80000018, 0x8005912c), (0x80058000, 0x80059000)]      # MRB's state and constants (and the pool) kept


def mmr_writes(vm):
    return vm.stats()[33]                    # sharcvm.c vm_stats: 32 MMR reads, 33 MMR writes


def stub_guard(name):
    """the stub as assembled: DIS set after the saves of R0 and R1, cleared before the loads -> True; no guard -> False"""
    t = (ROOT / f"out/{name}/{name}-dsp/build/stubs5.s").read_text().split("\n")
    w = [i for i, ln in enumerate(t) if ln.strip() == "DM (0x31400) = R0;"]
    if not w:
        return False
    ok = (len(w) == 2 and t[w[0] - 1].strip() == "R0 = R0 OR R1;" and t[w[0] - 4].strip().endswith("= R1;")
          and all(ln.strip().startswith("DM (0x2E68") for ln in t[w[0] + 1:w[0] + 13])
          and t[w[1] - 1].strip() == "R0 = R0 AND R1;" and t[w[1] - 2].strip() == "R1 = -0x2;"
          and all("= DM (0x2E68" in ln for ln in t[w[1] + 1:w[1] + 13]))
    if not ok:
        raise SystemExit("the stub's predictor guard is not where it should be")
    return True

REGS = ([f"R{i}" for i in range(16)] + [f"I{i}" for i in range(16)] + [f"M{i}" for i in range(16)]
        + [f"B{i}" for i in range(16)] + [f"L{i}" for i in range(16)] + ["MODE1"])


def f32(x):
    return struct.unpack("<f", struct.pack("<f", x))[0]


def map_big(vm, addrs, size=0x4000, dead_bit=None):
    """SMP2: map pieces of the upper DDR (the VM maps 32 MB of DDR, not 512): size bytes at each address. dead_bit:
    an address bit the memory does not decode, so two addresses that differ only in it are one place (one buffer)"""
    import ctypes as C
    bufs = {}
    for a in addrs:
        key = a & ~(1 << dead_bit) if dead_bit is not None else a
        if key not in bufs:
            bufs[key] = (C.c_uint8 * size)()
        vm.mem[f"big_{a:#x}"] = (a, size, bufs[key])
        vm.lib.vm_map(vm.h, a, size, C.addressof(bufs[key]))


def make(name):
    stream, info = P.load(name)
    vm = vmrun.candidate_vm(stream)
    if POOL == 0x84000000:          # a BIG build under test: the reference gets the same (empty) piece, so the
        map_big(vm, [POOL], size=0x40000)       # identity's memory comparison covers it
    d, _, _ = emudump.from_dump(P.DUMP, vm=vm, keep=KEEP)
    vm.lib.vm_set_align_strict(vm.h, 0)
    return d, info


def pool_bytes(samples):
    """samples: [(int16 list, rate / 48000)] -> the pool's bytes (smp_voice.h)"""
    head = [MAGIC, len(samples)]
    off = 4 * (2 + 3 * SMP_MAX)
    body = b""
    for frames, rate in samples:
        head += [off + len(body), len(frames), struct.unpack("<I", struct.pack("<f", rate))[0]]
        body += struct.pack(f"<{len(frames)}h", *frames)
        body += b"\0" * (-len(body) % 4)
    head += [0] * (2 + 3 * SMP_MAX - len(head))
    out = struct.pack(f"<{len(head)}I", *head) + body
    assert len(out) <= POOL_BYTES
    return out


def test_samples():
    a = [int(round(26000 * math.sin(2 * math.pi * 440 * i / 48000))) for i in range(2400)]          # 50 ms, 440 Hz
    b = [int(round(20000 * math.exp(-i / 300) * math.sin(2 * math.pi * 1000 * i / 24000))) for i in range(900)]
    return [(a, 1.0), (b, 0.5)]


def set_voice(frame, v, note=None, typ=5, sel=0, trig=False):
    struct.pack_into("<H", frame, 0x94 + 2 * v, typ)
    if note is not None:
        struct.pack_into("<H", frame, 0x02 + 2 * v, note << 8)
        struct.pack_into("<H", frame, 0x34 + 2 * v, 100 << 8)
    struct.pack_into("<H", frame, 0xde + 0x92 * v, sel << 7)
    m = struct.unpack_from("<H", frame, 0x22)[0]
    m = (m | (1 << v)) if trig else (m & ~(1 << v))
    struct.pack_into("<H", frame, 0x22, m)


def block_probed(d, probes):
    """one block through the handler with stops at SW addresses, in order: probes = [(pc, fn), ...]"""
    vm = d.vm
    spi = vm.rd32(vmrun.fullblock.SPI_HALF)
    vm.write(vmrun.fullblock.RX_BASE + 0x1000 * spi, bytes(d.frame))
    h = vm.rd32(vmrun.fullblock.DMA_HALF)
    vm.write(vmrun.fullblock.CODEC_IN + 0x100 * h, b"\0" * 256)
    i6, i7 = vm.reg("I6"), vm.reg("I7")
    vm.set_reg("R2", i6)
    vm.set_reg("I6", i7)
    vm.wr32(i7, i6)
    vm.wr32(i7 - 4, STOP_PC - 1)
    vm.set_reg("I7", i7 - 8)
    vm.pc = vmrun.HANDLER
    n0 = vm.icount
    for p, f in list(probes) + [(STOP_PC, None)]:
        st = vm.run(10**8, stop=p)
        if st != ST_STOP:
            raise VMError(f"block handler: did not reach {p:#x} (status {st}, PC {vm.pc:#x})")
        if f:
            f()
    if vm.reg("I7") != i7 or vm.reg("I6") != i6:
        raise VMError("block handler: stack not restored")
    return vm.rdf(vmrun.fullblock.OUT_FLOATS, 32), vm.rdf(vmrun.fullblock.OUT_FLOATS + 0x80, 32), vm.icount - n0


class Model:
    """smp_voice.c for one slot, in float32"""

    def __init__(self, pool):
        self.pool = pool
        self.on = 0

    def start(self, sel, note):
        w = struct.unpack_from(f"<{2 + 3 * SMP_MAX}I", self.pool, 0)
        self.on = 0
        if w[0] != MAGIC or not 0 < w[1] <= SMP_MAX:
            return 0
        n = sel if sel < w[1] else 0
        off, frames = w[2 + 3 * n], w[3 + 3 * n]
        r = struct.unpack_from("<f", self.pool, 4 * (4 + 3 * n))[0]
        if frames < 2 or off & 3 or off < 4 * (2 + 3 * SMP_MAX) or off >= POOL_BYTES or frames > (POOL_BYTES - off) >> 1:
            return 0
        if not r > 0:
            return 0
        note = f32(min(max(note, 0.0), 127.0))
        k = int(note)
        f = f32(note - k)
        k -= 60
        while k >= 12:
            r = f32(r + r)
            k -= 12
        while k < 0:
            r = f32(r * f32(0.5))
            k += 12
        while k > 0:
            r = f32(r * f32(1.0594631))
            k -= 1
        r = f32(r * f32(f32(1.0) + f32(f * f32(0.0577623))))
        r = min(r, 16.0)
        self.step = int(f32(r * 65536.0))
        self.data = struct.unpack_from(f"<{frames}h", self.pool, off)
        self.frames, self.pos, self.frac, self.on = frames, 0, 0, 1
        return 1

    def render(self):
        out = []
        for _ in range(32):
            o = 0.0
            if self.on:
                if self.pos >= self.frames - 1:
                    self.on = 0
                else:
                    fa = f32(float(self.data[self.pos]))
                    fb = f32(float(self.data[self.pos + 1]))
                    t = f32(f32(float(self.frac)) * f32(0.0000152587890625))
                    o = f32(f32(fa + f32(f32(fb - fa) * t)) * f32(0.0000152587890625))
                    self.frac += self.step & 0xffff
                    self.pos += (self.step >> 16) + (self.frac >> 16)
                    self.frac &= 0xffff
            out.append(o)
        return out


def bits(xs):
    return struct.pack(f"<{len(xs)}f", *xs)


def play_case(name, voices, nb, pool, retrig_at=None, ref_bufs=True):
    """voices: {slot: (note, sel)}. -> dict of results. The candidate against the model at the tap; the other slots'
    buffers at the block's end against REF's with the same frame."""
    d, info = make(name)
    sym = {k: int(v, 16) for k, v in info["symbols"].items()}
    if pool:
        d.vm.write(POOL, pool)
    r, _ = make(REF)
    models = {v: Model(pool or b"\0" * 128) for v in voices}
    tap_bad, other_bad, reg_bad, steps, peak = [], [], [], {}, 0.0
    btb, mark = [], {}
    outs, insns, rinsns = [], [], []
    regs_ref = {}
    for b in range(nb):
        trig = b == 0 or (retrig_at is not None and b == retrig_at)
        for dd in (d, r):
            for v, (note, sel) in voices.items():
                set_voice(dd.frame, v, note=note, sel=sel, trig=trig)
        taps = {}

        def at_entry():
            regs_ref.update({n: d.vm.reg(n) for n in REGS})
            mark["e"] = mmr_writes(d.vm)

        def at_voice():
            mark["v"] = mmr_writes(d.vm)

        def at_tap():
            for v in voices:
                taps[v] = d.vm.rdf(BUF0 + 0x80 * v, 32)
            taps["regs"] = {n: d.vm.reg(n) for n in REGS}
            btb.append((mark["v"] - mark["e"], mmr_writes(d.vm) - mark["v"]))

        L, R, n = block_probed(d, [(sym["smph_entry"], at_entry), (sym["smp_block"], at_voice), (sym["smp_resume"], at_tap)])
        _, _, rn = block_probed(r, [])
        insns.append(n)
        rinsns.append(rn)
        outs.append((L, R))
        for v, (note, sel) in voices.items():
            m = models[v]
            if trig:
                m.start(sel, float(note))
                steps[v] = d.vm.rd32(SLOT_AT + 16 + 24 * v + 12)
                if m.on and steps[v] != m.step:
                    tap_bad.append((b, v, "step", steps[v], m.step))
            want = m.render()
            if bits(taps[v]) != bits(want):
                tap_bad.append((b, v, "buffer"))
            peak = max(peak, max(abs(x) for x in taps[v]))
        diff = [n for n in REGS if n != "I12" and taps["regs"][n] != regs_ref[n]]
        if diff:
            reg_bad.append((b, diff))
        if ref_bufs:
            for v in range(16):
                if v not in voices and d.vm.read(BUF0 + 0x80 * v, 128) != r.vm.read(BUF0 + 0x80 * v, 128):
                    other_bad.append((b, v))
    st = d.vm.rd32
    return dict(voices={str(v): list(x) for v, x in voices.items()}, blocks=nb, tap_mismatches=len(tap_bad),
                tap_first=[str(x) for x in tap_bad[:4]], other_slots_differ=len(other_bad), other_first=other_bad[:4],
                registers_differ=len(reg_bad), registers_first=[str(x) for x in reg_bad[:2]],
                steps={str(v): s for v, s in steps.items()}, tap_peak=peak,
                predictor_writes=sorted(set(btb)),
                calls=st(SLOT_AT), notes=st(SLOT_AT + 4), refused=st(SLOT_AT + 8),
                on_at_end={str(v): st(SLOT_AT + 16 + 24 * v) for v in voices},
                insns_worst=max(insns), insns_mean=sum(insns) / len(insns), ref_insns_mean=sum(rinsns) / len(rinsns),
                outs=outs)


def goertzel(xs, f, fs=48000.0):
    w = 2 * math.pi * f / fs
    c = 2 * math.cos(w)
    s1 = s2 = 0.0
    for x in xs:
        s1, s2 = x + c * s1 - s2, s1
    return math.sqrt(max(0.0, s1 * s1 + s2 * s2 - c * s1 * s2)) / max(1, len(xs))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name", nargs="?", default="SM1A")
    ap.add_argument("--blocks", type=int, default=90)
    a = ap.parse_args()
    global POOL
    big = a.name in BIG          # SMP2: the pool in the upper DDR, the voice's three counters not kept
    if big:
        POOL = 0x84000000
    res = {"name": a.name, "ref": REF, "pool": hex(POOL)}
    guarded = res["predictor_guard_in_stub"] = stub_guard(a.name)
    pool = pool_bytes(test_samples())

    # the resume code: the two stock instructions as selas assembled them
    d, info = make(a.name)
    sym = {k: int(v, 16) for k, v in info["symbols"].items()}
    res["resume_bytes"] = d.vm.read(2 * sym["smp_resume"], 8).hex()
    res["resume_is_stock"] = res["resume_bytes"] == "089ce80a089c5e05"

    # identity (I12 filled with a pattern where the stub hands back)
    r, _ = make(REF)
    do, di = [], []
    for _ in range(a.blocks):
        L, R, n = block_probed(d, [(sym["smp_resume"], lambda: d.vm.set_reg("I12", 0x5A5AA5A5))])
        do.append((L, R))
        di.append(n)
    ro, ri = P.run(r, a.blocks)
    out_eq = all(bits(x[0]) == bits(y[0]) and bits(x[1]) == bits(y[1]) for x, y in zip(do, ro))
    sp = d.vm._dm(d.vm.reg("I7"))
    # SM1B: the link's answer, 16 bytes at +0xa9c of both reply pages, written every block (verify_smp2.py reads it)
    skip = (P.ours(info) + [P.STACK, (sp - 0x20000, sp), (0x2c49d0, 0x2c49d4), (0x2c59d0, 0x2c59d4)]
            + P.ours(P.load(REF)[1]) + [(0x2c49d0 + 0xa9c, 0x2c49d0 + 0xaac), (0x2c59d0 + 0xa9c, 0x2c59d0 + 0xaac)])
    md = P.mem_diff(d.vm, r.vm, skip)
    res["identity"] = dict(outputs_bit_exact=out_eq, mem_words_differ=len(md), mem_first=[hex(x) for x in md[:8]],
                           calls=d.vm.rd32(SLOT_AT), notes=d.vm.rd32(SLOT_AT + 4), blocks=a.blocks,
                           insns_mean=sum(di) / len(di), ref_insns_mean=sum(ri) / len(ri),
                           insns_worst=max(di), ref_insns_worst=max(ri))
    print("identity:", res["identity"], flush=True)
    base_out = do
    del d, r

    free = 13                                    # the chord uses slots 0-12
    c = play_case(a.name, {free: (60, 0)}, a.blocks, pool)
    outs = c.pop("outs")
    dl = [x - y for (L, _), (BL, _) in zip(outs, base_out) for x, y in zip(L, BL)]
    c["main_out_added_rms"] = P.rms(dl[:2400])
    c["main_out_440"] = goertzel(dl[:2400], 440.0)
    c["main_out_660"] = goertzel(dl[:2400], 660.0)
    res["play"] = c
    print("play:", c, flush=True)

    p72 = play_case(a.name, {free: (72, 0)}, 40, pool, ref_bufs=False)
    p72.pop("outs")
    p48 = play_case(a.name, {free: (48, 0)}, 40, pool, ref_bufs=False)
    p48.pop("outs")
    s60, s72, s48 = c["steps"][str(free)], p72["steps"][str(free)], p48["steps"][str(free)]
    res["pitch"] = dict(step60=s60, step72=s72, step48=s48, n72=p72["tap_mismatches"], n48=p48["tap_mismatches"])
    print("pitch:", res["pitch"], flush=True)

    s = play_case(a.name, {free: (60, 1)}, 80, pool, ref_bufs=False)
    s.pop("outs")
    res["select"] = s
    print("select:", s, flush=True)

    ch = play_case(a.name, {13: (60, 0), 14: (64, 0), 15: (67, 1)}, 80, pool)
    ch.pop("outs")
    res["chord"] = ch
    print("chord:", ch, flush=True)

    rt = play_case(a.name, {free: (60, 0)}, 40, pool, retrig_at=20, ref_bufs=False)
    rt.pop("outs")
    res["retrig"] = rt
    print("retrig:", rt, flush=True)

    e = play_case(a.name, {free: (60, 0)}, 20, None, ref_bufs=False)
    e.pop("outs")
    res["empty"] = e
    print("empty:", e, flush=True)

    counters = big or (res["identity"]["notes"] == 0 and res["identity"]["calls"] == a.blocks and c["notes"] == 1
                       and ch["notes"] == 3 and rt["notes"] == 2 and e["notes"] == 0 and e["refused"] == 1)
    ok = (res["resume_is_stock"] and out_eq and not md and counters
          and all(x["tap_mismatches"] == 0 and x["registers_differ"] == 0 and x["other_slots_differ"] == 0
                  for x in (c, s, ch, rt, e, p72, p48))
          and c["tap_peak"] > 0.3 and c["on_at_end"][str(free)] == 0
          and c["main_out_440"] > 4 * c["main_out_660"] and c["main_out_added_rms"] > 1e-4
          and s72 == 2 * s60 and s60 == 2 * s48 and s60 == 65536 and s["steps"][str(free)] == 32768
          and e["tap_peak"] == 0.0
          and all(x["predictor_writes"] == ([(1, 1)] if guarded else [(0, 0)]) for x in (c, s, ch, rt, e)))
    res["verdict"] = "PASS" if ok else "FAIL"
    print(res["verdict"])
    (ROOT / f"out/{a.name}/verify-smp1.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
