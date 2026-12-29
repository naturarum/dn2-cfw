#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The 0.6 build's DSP (recipe RC6A and its public version; notes/JN1-one-build-study.md) in sharcvm: the sampler's
own checks and the drive's on the joined image, and SAMPLE through the drive. SmpEng's address comes from the recipe.

  smp     verify_smp6 with DRFM (DW06's DSP) as the reference: boot, pool, play, link, verify
  far     verify_smp8's samples 288 MB into the pool and at its end
  heads   verify_smp9: the voices' positions in the SPI reply
  a b c d the drive against SFGC (DW01's DSP): OVER 0 bit for bit; TUBE; FOLD on one row; FOLD on all, every call equal
          to its reference (out/DRV9/verify_drv9.py, the drive's work folder)
  dir     RC7A's directory (verify_smp16.py): banks, samples without a slot, voices that end when their entry goes; passes at
          once for a DSP without it
  cycle   RC8A's loops (verify_cycle.py): whole, so that a single cycle is in tune, and a shortest part; the same
  multi multi2   MULTI, the multi-sample machine (verify_multi.py; MS2A, its reference the engine it is built on); the same
  s1 s2 s3 SAMPLE through TUBE and FOLD, one voice and sixteen: the voices bit for bit the model as the engine leaves
          them, then every drive call equal to its reference

    venv/bin/python tools/dspsplice/verify_join.py NAME              every part, four at a time (about 2 minutes)
    venv/bin/python tools/dspsplice/verify_join.py NAME PART [BLOCKS]
"""
import json
import os
import struct
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PARTS = ("smp", "far", "heads", "a", "b", "d", "c", "s1", "s2", "s3", "dir", "cycle", "multi", "multi2")
ALL = list(range(16))


def run_all(name):
    t0 = time.time()
    out = ROOT / "out" / name / "verify"
    out.mkdir(parents=True, exist_ok=True)

    def one(p):
        with open(out / f"{p}.log", "w") as f:
            return p, subprocess.run([sys.executable, __file__, name, p], stdout=f, stderr=subprocess.STDOUT).returncode
    with ThreadPoolExecutor(4) as ex:           # four at most, each under memguard: the machine's rule
        res = dict(ex.map(one, PARTS))
    for p in PARTS:
        print("%-6s %s" % (p, "PASS" if res[p] == 0 else "FAIL (%s)" % (out / f"{p}.log").relative_to(ROOT)))
    ok = not any(res.values())
    s7 = json.load(open(ROOT / "out" / name / f"{name}-dsp" / "build.json"))["section7"]["sha256"]
    (out / "summary.json").write_text(json.dumps(dict(name=name, section7=s7, ok=ok, parts=res), indent=1))
    print("%s %s, section 7 %s..., %.0f s" % (name, "PASS" if ok else "FAIL", s7[:16], time.time() - t0))
    return ok


def sampler(name, part):                        # smp, far, heads, dir, cycle, multi
    import verify_smp2 as S2
    import verify_smp4 as V4
    S2.REF = "DRFM"
    if part == "smp":
        import verify_smp6 as V6
        sys.argv = ["verify_smp6.py", name]
        return V6.main() is True         # until 28 Dec 2026 every answer counted as a pass here, FAIL too
    import verify_smp8 as V8
    if part == "dir":
        import verify_smp16 as V16
        return not V4.DIR1K or V16.main(name)
    if part == "cycle":
        import verify_cycle as VC
        return not V4.CYCLE or VC.main(name)
    if part in ("multi", "multi2"):
        if os.environ.get("SMP_MULTI") != "1":
            return True
        import verify_multi as VM
        return VM.main(name, 1 if part == "multi" else 2)
    if part == "heads":
        import verify_smp9 as V9
        return V9.main(name)
    smp = V4.test_samples()[2][0]
    end = V8.SPAN - ((2 * len(smp) + 3) & ~3)
    a = V8.far_case(name, V8.FAR, smp, 0.5, V4.K(samp=1, play=1, strt=10.0, length=60.0, loop=30.0))
    b = V8.far_case(name, end, smp, 1.0, V4.K(samp=1))
    print("reverse loop, 288 MB in:", a, "\nat the pool's end:", b)
    return all(x["mismatches"] == 0 and x["peak"] > 0.1 and x["notes"] == 1 and x["refused"] == 0 for x in (a, b))


def drive(name, part, nb):
    sys.path.insert(1, str(ROOT / "out/DRV9"))
    import verify_drv9 as D
    import memguard
    stock, ok = D.R9.Stock(), True

    def good(j):
        return (j["max_err"] == {"tube": 0.0, "fold": 0.0} and j["state_as_reference"]
                and j["s4_is_the_previous_last_input"] and j["route_follows_the_flag"] and j["one_buffer"])

    def case(key, over, rows, calls):
        nonlocal ok
        s, o = D.run("SFGC", name, over, [], nb), D.run(name, name, over, rows, nb)
        j = D.judge(o["taps"], stock)
        g = good(j) and s["counters"] == o["counters"] and (s["outs"] == o["outs"] if over == 0 else j["calls"] == calls)
        ok = ok and g
        print("ok  " if g else "FAIL", key, dict(calls=j["calls"], max_err=j["max_err"], insns_dw01=round(s["insns"]),
                                                  insns_ours=round(o["insns"])), flush=True)
        return o

    if part == "a":
        case("OVER 0, TUBE", 0, [], None)
        case("OVER 0, FOLD", 0, ALL, None)
    elif part == "b":
        case("OVER 64 TUBE", 64, [], dict(tube=16 * nb, fold=0))
        case("OVER 127 TUBE", 127, [], dict(tube=16 * nb, fold=0))
    elif part == "c":
        case("OVER 100, FOLD on row 0", 100, [0], dict(tube=15 * nb + 1, fold=nb - 1))
    elif part == "d":
        o = case("OVER 127 FOLD on all", 127, ALL, dict(tube=16, fold=16 * (nb - 1)))
        m4 = D.run(name, name, 127, ALL, nb, restore_m4=True)["outs"] == o["outs"]
        ok = ok and m4
        print("the same with M4 put back after the fold:", m4)
    else:
        ok = sample_through_drive(name, part, nb, D, stock, good)
    memguard.check()
    return ok


def sample_through_drive(name, part, nb, D, stock, good):
    import verify_smp1 as S
    import verify_smp4 as V4
    S.POOL = V4.POOL
    pool, ok = V4.pool_bytes(V4.test_samples()), True
    cases = {"s1": (("slot 13, TUBE", [13], 100, 0), ("slot 13, FOLD", [13], 100, 1)),
             "s2": (("16 voices, OVER 0", ALL, 0, 0), ("16 voices, TUBE", ALL, 127, 0)),
             "s3": (("16 voices, FOLD", ALL, 127, 1),)}[part]
    for key, slots, over, fold in cases:
        d, info = S.make(name)
        d.vm.write(V4.POOL, pool)
        for r in ALL:
            for at, x in ((D.V.SPRD_W, 32 << 8), (D.V.OVER_W, over << 8), (D.V.ODRT_W, 0x100 * fold)):
                struct.pack_into("<H", d.frame, at + 0x92 * r, x)
        tap, resume = (int(info["symbols"][x], 16) for x in ("drv_pre", "smp_resume"))
        k, model = V4.K(play=3, samp=1, loop=20.0), {v: V4.Model(pool) for v in slots}
        d.taps, ins, bad, peak, gains = [], [], 0, 0.0, []
        vm_run = type(d.vm).run
        for b in range(nb):
            for v in slots:
                V4.set_voice(d.frame, v, 60 << 8, k, b == 0)
            n0, left = len(d.taps), {}

            def run(self, n, stop=None, **kw):          # the engine's buffers as it leaves them, before the filter
                if stop == D.V.PRE_SECTION:
                    assert vm_run(self, 10**9, stop=resume) == D.ST_STOP
                    left.update({v: self.rdf(S.BUF0 + 0x80 * v, 32) for v in slots})
                return vm_run(self, n, stop=stop, **kw)
            type(d.vm).run = run
            try:
                ins.append(D.block(d, tap)[2])
            finally:
                type(d.vm).run = vm_run
            for v in slots:
                want = model[v].block(60 << 8, k, b == 0)
                bad += S.bits(left[v]) != S.bits(want)
                peak = max(peak, max(abs(x) for x in left[v]))
                gains += [y / x for x, y in zip(want, d.taps[n0 + v]["xs"]) if abs(x) > 1e-3]
        j = D.judge(d.taps, stock)
        g = good(j) and bad == 0 and peak > 0.1 and max(gains) - min(gains) < 1e-3
        ok = ok and g
        print("ok  " if g else "FAIL", key, dict(
            sample_blocks_differ=bad, peak=round(peak, 3), calls=j["calls"], max_err=j["max_err"],
            notes=d.vm.rd32(V4.ENG_AT + 8), gain_to_the_drive=round(max(gains), 4),
            insns_mean=round(sum(ins[2:]) / (nb - 2)), insns_worst=max(ins[2:])), flush=True)
    return ok


def main():
    name, part = sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None
    if part is None:
        return run_all(name)
    sys.dont_write_bytecode = True
    sys.path[:0] = [str(HERE), str(ROOT / "tools/sharcvm")]
    import build as B
    os.environ["SMP_ENG_AT"] = next(hex(f[0][0]) for f in B.RECIPES[name]["fills_sym"] if f[1] == "smp_eng_bytes")
    if "SMP_DIR1K" in B.RECIPES[name]["cdefs"]:
        os.environ["SMP_DIR1K"] = "1"
    if "SMP_CYCLE" in B.RECIPES[name]["cdefs"]:
        os.environ["SMP_CYCLE"] = "1"
    if "SMP_MULTI" in B.RECIPES[name]["cdefs"]:
        os.environ["SMP_MULTI"] = "1"
    t0, nb = time.time(), int(sys.argv[3]) if len(sys.argv) > 3 else 10
    ok = sampler(name, part) if part in ("smp", "far", "heads", "dir", "cycle", "multi", "multi2") else drive(name, part, nb)
    print(name, part, "PASS" if ok else "FAIL", "%.0f s" % (time.time() - t0))
    return ok


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
