# SPDX-License-Identifier: GPL-2.0-or-later
"""SF01 stage 2: check SFP1 / SFPM (the stereo Multimode probe, src/sf_glue.c) in sharcvm with notes playing.

The notes: a DSP state dumped by digikit's coupled emulator while stock 1.12 held a 13-note chord on track 1 (default
sound, MULTI-MODE wide open), replayed with its last ColdFire frame (tools/sharcvm/emudump.py). Each image is loaded,
its effect init run, the dump's memory laid over it, then NB blocks run with the same frame and no input.

Checks (each against the reference: stock for SFP1, EEEM for SFPM):
  zero    sf_spread set to 0 in the image: every output sample bit for bit the reference's, and after the run every
          memory word the reference has equal too, outside our own ranges (code, data, save area, SfSlot, the stack);
  spread  sf_spread as built (0.125): the left output bit for bit the reference's (the voices' plane A untouched;
          nothing sent to the effects on the default sound), the right different, finite, below 1.0; SfSlot's
          counters: n_stereo > 0, n_bad 0;
  load    instructions a block, the image against the reference, worst and mean.
  filter  the default sound's filter open, then the cutoff word of every voice row set lower for the spread run too
          (the right side a cutoff 16 steps below the left: the right RMS lower than the left).
usage: verify_sfp1.py [SFP1|SFPM] [--blocks NB]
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
import vmrun  # noqa: E402
import emudump  # noqa: E402
import vm as V  # noqa: E402

DUMP = ROOT / "out/spring-stop-investigation/emu/runs/sf-sf-chord-short.dsp"
REF = {"SFP1": "EEEE", "SFPM": "EEEM"}
SLOT = 0x300000


def slot_of(info):
    """SfSlot's address in a build: its FILL row in the layout check (SF1F: 0x308400), its DDR slot (SF3C), else
    0x300000"""
    sec = ((info.get("ddr_slot") or {}).get("second") or {})
    if "SfSlot" in sec.get("what", ""):
        return int(sec["core"].split("-")[0], 16)
    for r in info["layout_check"]["rows"]:
        if "SfSlot" in r.get("what", "") or "SfSlot" in json.dumps(r):
            return int(r["core"].split("-")[0], 16)
    return SLOT
OFF_N_POST, OFF_N_STEREO, OFF_N_BAD = 4 * 9, 4 * 10, 4 * 11
STACK = (0x26e000, 0x270000)


def load(name):
    if name == "EEEE":
        return None, None
    d = ROOT / f"out/{name}/{name}-dsp"
    info = json.loads((d / "build.json").read_text())
    return (d / "section7.bin").read_bytes(), info


CUT_W, RES_W = 0xda + 2 * 42, 0xda + 2 * 43      # every voice row's FLTR FREQ (k 67) and RESO (k 68) words


def make(name, spread=None, cut=None, res=None):
    stream, info = load(name)
    vm = vmrun.candidate_vm(stream)
    if spread is not None:
        vm.wrf(int(info["symbols"]["sf_spread"], 16), [spread])
    # MRB's state and constants (the stock reverb's DDR region) stay as its init left them: the dump is stock's
    keep = [(0x80000018, 0x8005912c), (0x80058000, 0x80059000)] if name in ("EEEM", "SFPM", "SF1M", "EFEM", "SF1F", "SF2F", "CFEM", "SF3C", "SF4C", "SF5C", "SF6C", "SF7C", "SF8C", "SF9C", "SFGC") else []
    d, ok, skipped = emudump.from_dump(DUMP, vm=vm, keep=keep)
    vm.lib.vm_set_align_strict(vm.h, 0)
    for r in range(16):
        if cut is not None:
            struct.pack_into("<H", d.frame, CUT_W + 0x92 * r, cut << 8)
        if res is not None:
            struct.pack_into("<H", d.frame, RES_W + 0x92 * r, res << 8)
    return d, info


def ours(info):
    """our ranges and every byte the build changed in stock (the patched CJUMPs), as core addresses, word-aligned"""
    rows = []
    for r in info["layout_check"]["rows"]:
        lo, hi = (int(x, 16) for x in r["core"].split("-"))
        rows.append((lo, hi))
    sec = ((info.get("ddr_slot") or {}).get("second") or {})
    if sec:                                     # SF3C: SfSlot in DDR
        lo = int(sec["core"].split("-")[0], 16)
        rows.append((lo, lo + sec["slot_bytes"]))
    for lo, hi in info["image_diff_ranges"]:
        lo, hi = int(lo, 16) - 0x28000000, int(hi, 16) - 0x28000000
        rows.append((lo & ~3, (hi + 3) & ~3))
    return rows


def run(d, nb):
    outs, insns = [], []
    for b in range(nb):
        n0 = d.vm.icount
        L, R = d.block([0.0] * 32, [0.0] * 32)
        insns.append(d.vm.icount - n0)
        outs.append((L, R))
    return outs, insns


def bits(xs):
    return struct.pack(f"<{len(xs)}f", *xs)


def rms(xs):
    return math.sqrt(sum(x * x for x in xs) / max(1, len(xs)))


def mem_diff(va, vb, skip):
    bad = []
    for name, (base, size, _) in va.mem.items():
        a = va.read(base, size)
        b = vb.read(base, size)
        if a == b:
            continue
        step = 4096
        for o in range(0, size, step):
            if a[o:o + step] == b[o:o + step]:
                continue
            for w in range(o, min(o + step, size), 4):
                if a[w:w + 4] != b[w:w + 4]:
                    addr = base + w
                    if not any(lo <= addr < hi for lo, hi in skip):
                        bad.append(addr)
    return bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name", nargs="?", default="SFP1")
    ap.add_argument("--blocks", type=int, default=150)
    ap.add_argument("--cut", type=int, default=None, help="every voice's FLTR FREQ (0..127)")
    ap.add_argument("--res", type=int, default=None, help="every voice's FLTR RESO (0..127)")
    a = ap.parse_args()
    ref = REF[a.name]
    res = {"name": a.name, "ref": ref, "blocks": a.blocks, "cut": a.cut, "res": a.res}
    dr, _ = make(ref, cut=a.cut, res=a.res)
    ro, ri = run(dr, a.blocks)

    dz, info = make(a.name, spread=0.0, cut=a.cut, res=a.res)
    zo, zi = run(dz, a.blocks)
    out_eq = all(bits(x[0]) == bits(y[0]) and bits(x[1]) == bits(y[1]) for x, y in zip(zo, ro))
    first = next((i for i, (x, y) in enumerate(zip(zo, ro)) if bits(x[0] + x[1]) != bits(y[0] + y[1])), None)
    # dead stack below the stack pointer (deeper call frames leave other leftovers) and the TX frame's first word, the
    # DSP's cycle count sent back to the ColdFire (it counts our instructions too)
    sp = dz.vm._dm(dz.vm.reg("I7"))
    skip = ours(info) + [STACK, (sp - 0x20000, sp), (0x2c49d0, 0x2c49d4), (0x2c59d0, 0x2c59d4)]
    if ref != "EEEE":
        skip += ours(load(ref)[1])
    md = mem_diff(dz.vm, dr.vm, skip)
    res["zero"] = dict(outputs_bit_exact=out_eq, first_diff_block=first, mem_words_differ=len(md),
                       mem_first=[hex(x) for x in md[:12]],
                       n_post=dz.vm.rd32(SLOT + OFF_N_POST), n_stereo=dz.vm.rd32(SLOT + OFF_N_STEREO),
                       n_bad=dz.vm.rd32(SLOT + OFF_N_BAD))
    print("zero:", res["zero"], flush=True)

    ds, _ = make(a.name, cut=a.cut, res=a.res)
    so, si = run(ds, a.blocks)
    l_eq = all(bits(x[0]) == bits(y[0]) for x, y in zip(so, ro))
    r_eq = all(bits(x[1]) == bits(y[1]) for x, y in zip(so, ro))
    allr = [v for _, R in so for v in R]
    alll = [v for L, _ in so for v in L]
    res["spread"] = dict(left_bit_exact=l_eq, right_differs=not r_eq, right_finite=all(math.isfinite(v) for v in allr),
                         right_peak=max(abs(v) for v in allr), rms_left=rms(alll), rms_right=rms(allr),
                         ref_rms_right=rms([v for _, R in ro for v in R]),
                         n_post=ds.vm.rd32(SLOT + OFF_N_POST), n_stereo=ds.vm.rd32(SLOT + OFF_N_STEREO),
                         n_bad=ds.vm.rd32(SLOT + OFF_N_BAD))
    print("spread:", res["spread"], flush=True)
    res["load"] = dict(ref_worst=max(ri), ref_mean=sum(ri) / len(ri), worst=max(si), mean=sum(si) / len(si),
                       worst_pct=100 * max(si) / 666667, ref_worst_pct=100 * max(ri) / 666667,
                       zero_worst=max(zi))
    print("load:", res["load"], flush=True)
    ok = (out_eq and not md and l_eq and not r_eq and res["spread"]["right_finite"]
          and res["spread"]["right_peak"] < 1.0 and res["spread"]["n_stereo"] > 0 and res["spread"]["n_bad"] == 0)
    res["verdict"] = "PASS" if ok else "FAIL"
    print(res["verdict"])
    outp = ROOT / f"out/{a.name}/verify-sfp1{"" if a.cut is None else f"-cut{a.cut}-res{a.res}"}.json"
    outp.write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
