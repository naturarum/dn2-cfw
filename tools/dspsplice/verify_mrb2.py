#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""MRB 2, the multi-reverb, in the whole DSP image (recipe RC9B; notes/MR04-new-mrb.md), in sharcvm. The machinery is
verify_eeem.py's: the boot stream over the stock baseline, the effect init, the block handler with a ColdFire frame.

    python3 tools/dspsplice/verify_mrb2.py RC9B [RC8A] [--quick] [--only pins,ddr,moving,lock,stores,silence,kill]

(pins)   everything but the reverb is RC8A's, byte for byte at the same address (28 Dec 2026: an engine whose flanger and
         compressor had moved along with the new reverb stopped at start-up; see also startcode.py).
(ddr)    only the hand-written loops touch external memory, and no jump follows an access closely (missflow.py; since RC9E).
(moving) the glue and MRB 2 = their Mac build, the parameter struct and the reverb's input captured at every call of the
         image fed to it: static settings, every knob ramping, CHAR swept and jumping (the switch), random jumps, hands:
         every output sample bit for bit.
(lock)   the build before (RC8A, today's MRB) and this one in lockstep, the reverb's VOL 0, everything else moving: the
         mix, the chorus's and the delay's outputs bit for bit; and what a block costs in both.
(stores) the reverb call stores only into its slot, the stack, the stub save area, its outputs and its marks; so does its init.
(silence, kill) sound with every knob walking, then silence, or the FX-kill state of a menu and a double STOP: no fault,
         every output finite.
Results: out/<name>/verify/mrb2.json
"""
import argparse
import ctypes as C
import json
import random
import struct
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
import verify_eeem as E  # noqa: E402

SW = (0.0, 64.0, 127.0)
# the marks of -DMB2_CRUMB (fx/mrb2.c): words +4, +8, +12 of both reply pages, which nobody else writes or reads
MARKS = {p + o for p in (0x2c49d0, 0x2c59d0) for o in (4, 8, 12)} | set(range(0x2e5d50, 0x2e5e00, 4))    # and mrb2_irq.s's log
MARKS |= set(range(0x2e8a00, 0x2e8d00, 4))                                  # and the tables' copy, made in the first block (RC9E)


def use(name, ref):
    E.DIRS = {"EEEM": ROOT / f"out/{name}/{name}-dsp", "REF": ROOT / f"out/{ref}/{ref}-dsp"}
    E.OUT = ROOT / f"out/{name}/verify"
    E.OUT.mkdir(parents=True, exist_ok=True)
    import soak_cmp4 as SC
    if SC.OUTD.name != "soak-tmp":                 # each worker compiles its offsets in a folder of its own
        SC.OUTD = Path(tempfile.mkdtemp()) / "soak-tmp"
        SC.OUTD.mkdir()


def build_lib():
    subprocess.check_call(["clang", "-O2", "-ffp-contract=off", "-fno-strict-aliasing", "-shared", "-fPIC", "-DMRB_NATIVE",
                           f"-I{ROOT / 'fx'}", f"-I{ROOT / 'tools/dspsplice/src'}", "-o", str(E.OUT / "libmrb2.dylib"),
                           str(ROOT / "tools/dspsplice/src/mrb2_glue.c"), str(ROOT / "fx/mrb2.c")])


def places(info):
    """-> (slot, its bytes, rings, their bytes): since RC9E the working data in L1 and the rings alone in DDR; before, all in one DDR slot"""
    r = next((r for r in info["layout_check"]["rows"] if "MRB 2's working data" in r["what"]), None)
    lo, hi = (int(x, 16) for x in info["ddr_slot"]["core"].split("-"))
    if r is None:
        return lo, hi - lo, lo, hi - lo
    return int(r["core"].split("-")[0], 16), r["bytes"], lo, hi - lo


class Lib:
    """what verify_eeem asks of its library"""
    def __init__(self, info):
        E.SLOT, self.n, _, _ = places(info)

    def mrb_slot_size(self):
        return self.n


def job_moving(a):
    name, ref, kind, nb = a
    use(name, ref)
    E.setup()
    lib = C.CDLL(str(E.OUT / "libmrb2.dylib"))
    static = kind if isinstance(kind, dict) else None
    run = E.Run("EEEM", E.base_words(static or E.INIT))
    run.prime_image()
    r = random.Random(str(kind))
    st = {"t": [E.INIT[n] for n in E.NAMES], "s": [256.0 * E.INIT[n] for n in E.NAMES]}
    if kind == "hands":
        import soak_sc01 as SK
        st["hands"] = [SK.Hand(r, E.INIT[n], 0, 127, "walk", period=(0.1, 1.5), jump=0.5) for n in E.NAMES]
    src = E.source("mixed", nb, 23)
    lib.mrb2_ftz()
    lib.mrb_glue_init()
    bl, io = E.bufs()
    pbuf = (C.c_float * 6)()
    same, first, rn = 0, None, []
    for b in range(nb):
        if not static:
            ws = E.moves(kind, b, r, st)
            for k, w in zip(E.WORDS_REV, ws):
                struct.pack_into("<H", run.r.d.frame, E.FB.FRAME_WORDS[k], w)
        c = run.block(*src[b], b)
        C.memmove(pbuf, c["p"], 24)
        C.memmove(bl[0], c["in"][:0x80], 0x80)
        C.memmove(bl[1], c["in"][0x80:], 0x80)
        lib.mrb_glue_process(pbuf, C.byref(io))
        k = E.same_count(bytes(bl[2]) + bytes(bl[3]), c["out"])
        same += k
        if k != 64 and first is None:
            first = b
        rn.append(c["rev_n"])
    label = "static " + " ".join("%s %g" % x for x in static.items()) if static else kind
    return label, {"ok": same == 64 * nb, "blocks": nb, "identical": same, "of": 64 * nb, "first_block_differing": first,
                   "rev_call_mean": round(sum(rn[1:]) / (nb - 1)), "rev_call_max": max(rn[1:])}


def job_lock(a):
    name, ref, ch, vol, nb = a
    use(name, ref)
    E.setup()
    SC = E.G["SC"]
    ctl = SC.Control(dict(SC.recipes(1.0)["R1"]))
    words = dict(ctl.words, REV_VOL=vol, REV_FREQ=ch)
    runs = {n: E.Run(n, words) for n in ("REF", "EEEM")}
    for x in runs.values():
        x.prime_image()
    src = E.source("mixed", nb, 31)
    fr = runs["REF"].r.d.frame
    same = dict(mix=0, chr=0)
    same["del"] = 0
    n = {k: [] for k in runs}
    rv = {k: [] for k in runs}
    for b in range(nb):
        ctl.step(b, fr)
        struct.pack_into("<H", fr, E.FB.FRAME_WORDS["REV_VOL"], vol << 8)
        struct.pack_into("<H", fr, E.FB.FRAME_WORDS["REV_FREQ"], int(ch) << 8)
        runs["EEEM"].r.d.frame[:] = fr
        c = {k: x.block(*src[b], b) for k, x in runs.items()}
        for k in same:
            same[k] += c["REF"][k] == c["EEEM"][k]
        for k in runs:
            n[k].append(c[k]["n"])
            rv[k].append(c[k]["rev_n"])
        if b % 1500 == 1499:
            E.memguard.check(3072)
    out = {"ok": vol != 0 or all(v == nb for v in same.values()), "blocks": nb, "same": same}
    for k in runs:
        out[k] = {"block_mean": round(sum(n[k][1:]) / (nb - 1)), "block_max": max(n[k][1:]),
                  "rev_mean": round(sum(rv[k][1:]) / (nb - 1)), "rev_max": max(rv[k][1:])}
    return f"CHAR {ch:g}, VOL {vol}", out


def job_pins(a):
    """everything but the reverb is the reference's, byte for byte at the same address: the final memory images compared"""
    name, ref = a
    import build as B
    info, img, first = {}, {}, {}
    for n in (name, ref):
        d = ROOT / f"out/{n}/{n}-dsp"
        info[n] = json.loads((d / "build.json").read_text())
        i = B.final_image((d / "section7.bin").read_bytes())
        img[n] = {x: (e, bytes(b), o) for (x, e), b, o in zip(i.regions, i.data, i.owner)}
        for f in info[n]["functions"]:
            first[f["region"]] = min(first.get(f["region"], 1 << 32), int(f["core"], 16))
    rec = B.RECIPES[name]
    end = {n: hi for n, _, _, hi in rec["fit"]}
    end.update(c2=rec["pins"]["mrb_glue_guarded"], c1=0x2e1c40)
    own = [(first[n], end[n], n) for n in first] + [(*rec["dmda_ddr"], "constants")]
    sym = {k: 2 * int(v, 16) for k, v in info[name]["symbols"].items()}
    calls = [(sym[k], sym[k] + 0xd4) for k in ("fxh_reverb_init", "mrb_glue_guarded")]
    if rec.get("ilopi"):
        own.append((0x20016ac0, 0x20016ac8, "the alarm's handler"))        # RC9D
    if rec.get("ilopi") or "MB2_MASK" in rec["cdefs"]:                     # RC9F: masked, no handler
        own.append((0x2e5d50, 0x2e5e00, "the alarm's log"))
    if any("mrb2_loops" in x for v in rec.get("spots_asm", {}).values() for x in v):
        own.append((0x200c2000, 0x200c4000, "the loops in place D"))       # RC9G
    slot, n, rings, _ = places(info[name])
    if slot != rings:
        own.append((slot, slot + n + 3 & ~3, "the working data (zeroed)"))         # RC9E
    core = lambda x: x - 0x28000000 if 0x28000000 <= x < 0x28400000 else x      # noqa: E731
    inside, other = {}, []

    def flat(im):
        """{page: [(byte, loaded) or None] * 256}: by address, however the boot stream cuts its blocks"""
        out = {}
        for x, (e, b, o) in im.items():
            for k in range(0, len(b), 256):
                a = core(x) + k
                for q in range(a // 256, (a + min(256, len(b) - k) - 1) // 256 + 1):
                    pg = out.setdefault(q, [None] * 256)
                    for z in range(max(a, q * 256), min(a + 256, a + len(b) - k, q * 256 + 256)):
                        pg[z & 255] = (b[z - core(x)], o[z - core(x)] >= 0)
        return out
    small = lambda im: {x: v for x, v in im.items() if len(v[1]) < 0x100000}       # noqa: E731   the big DDR fill apart
    big = lambda im: {core(x): v[1] for x, v in im.items() if len(v[1]) >= 0x100000}    # noqa: E731
    new, old = flat(small(img[name])), flat(small(img[ref]))
    b1, b0 = big(img[name]), big(img[ref])
    ok = {x: len(b) for x, b in b1.items()} == {x: len(b) for x, b in b0.items()}
    for x in b1 if ok else ():
        for k in range(0, len(b1[x]), 4096):
            if b1[x][k:k + 4096] != b0[x][k:k + 4096]:
                d = [x + k + z for z in range(min(4096, len(b1[x]) - k)) if b1[x][k + z] != b0[x][k + z]]
                tables = [(B.RECIPES[n].get("ddata_load", B.RECIPES[n]["dmda_ddr"][0]), 0x80059000) for n in (name, ref)]
                ok = ok and all(any(lo <= z < hi for lo, hi in tables) for z in d)
                inside["constants"] = inside.get("constants", 0) + len(d)
    for q in sorted(set(new) | set(old)):
        n1, n0 = new.get(q) or [None] * 256, old.get(q) or [None] * 256
        if n1 == n0:
            continue
        for z in range(256):
            if n1[z] == n0[z]:
                continue
            at = q * 256 + z
            w = next((n for lo, hi, n in own if lo <= at < hi), None)
            if w:
                inside[w] = inside.get(w, 0) + 1
            elif other and at - other[-1][1] < 4:
                other[-1][1] = at + 1
            else:
                other.append([at, at + 1])
    # what is left may only be the two calls' targets: the init stub's and the guard's
    ok = ok and len(other) <= 2 and all(b - a <= 4 and any(lo <= a < hi for lo, hi in calls) for a, b in other)
    return "pins", {"ok": ok, "bytes_differing_in_the_reverbs_places": inside,
                    "elsewhere": ["%#x-%#x" % tuple(x) for x in other]}


def job_ddr(a):
    """only the hand-written loops touch external memory, and they keep their distance from the next jump (missflow.py)"""
    import missflow
    name, char = a
    r = missflow.judge(name, char)
    return f"CHAR {char:g}", r


def job_other(a):
    name, ref, kind, arg = a
    use(name, ref)
    info = json.loads((E.DIRS["EEEM"] / "build.json").read_text())
    E.open_lib = lambda: Lib(info)
    if kind == "stores":
        E.setup()                       # the guard round the reverb writes the predictor's register (btb_guard.s)
        _w = E.Run.block

        def block(self, L, R, b, watch=None):
            c = _w(self, L, R, b, watch)
            _, _, lo, n = places(info)
            if watch is not None:
                watch[:] = [x for x in watch if x[1] != 0x31400 and x[1] not in MARKS and not lo <= x[1] < lo + n]
            return c
        E.Run.block = block
        _, r = E.job_stores(arg)
        r["ok"] = r["outside"] == 0 and r["... not from our code"] == 0
        return kind, r
    import verify_packs as VP
    VP.OUT = Path(tempfile.mkdtemp())               # its offsets too: two of these run at the same time
    _, r = E.job_quiet((kind, *arg))
    r["ok"] = not r["faults"] and not r["out_bad_total"] and not r["rev_bad_total"] and r["slot_magic"] == "0x4d524232"
    r.pop("windows")
    return kind, r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("ref", nargs="?", default="RC8A")
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--only", default="pins,ddr,moving,lock,stores,silence,kill")
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    use(a.name, a.ref)
    build_lib()
    E.setup()
    for n in E.DIRS:
        stream, info, cache = E.load(n)
        E.VR.candidate_vm(stream, cache=cache)
    q, jobs, o = a.quick, [], a.only.split(",")
    I = E.INIT
    if "pins" in o:
        jobs.append((job_pins, (a.name, a.ref)))
    if "ddr" in o:
        jobs += [(job_ddr, (a.name, c)) for c in (0.0, 1.0, 2.0)]
    if "silence" in o:
        jobs.append((job_other, (a.name, a.ref, "silence", (3.0, 6.0) if q else (4.0, 14.0))))
    if "kill" in o:
        jobs.append((job_other, (a.name, a.ref, "kill", (3.0, 6.0) if q else (4.0, 12.0))))
    if "moving" in o:
        for k in ["ramp", "char", "jumps", "hands"] + [dict(I, CHAR=c, **x) for c in (0, 1, 2) for x in ({}, dict(DEC=127, SIZE=127, PRE=127), dict(DEC=0, SIZE=0, HPF=127, TONE=0))]:
            jobs.append((job_moving, (a.name, a.ref, k, 300 if q else 1200)))
    if "lock" in o:
        for ch, vol in ((1, 0), (127, 0), (0, 110), (64, 110), (2, 110)):
            jobs.append((job_lock, (a.name, a.ref, ch, vol, 300 if q else 1000)))
    if "stores" in o:
        jobs.append((job_other, (a.name, a.ref, "stores", 60 if q else 150)))
    t0, res, bad = time.time(), {}, 0
    with ProcessPoolExecutor(min(4, a.workers), max_tasks_per_child=1) as ex:
        futs = {ex.submit(fn, arg): fn.__name__ for fn, arg in jobs}
        for f in as_completed(futs):
            try:
                n, r = f.result()
            except Exception as e:  # noqa: BLE001
                n, r = "?", {"ok": False, "error": repr(e)[:600]}
            res.setdefault(futs[f], {})[n] = r
            bad += not r["ok"]
            print("PASS" if r["ok"] else "FAIL", futs[f][4:], n, json.dumps({k: v for k, v in r.items() if k != "ok"})[:330], flush=True)
    info = json.loads((E.DIRS["EEEM"] / "build.json").read_text())
    res.update(section7=info["section7"]["sha256"], ok=not bad)
    (E.OUT / "mrb2.json").write_text(json.dumps(res, indent=1))
    print("%s %s, %d checks, %.0f s" % (a.name, "PASS" if not bad else "FAIL (%d)" % bad, len(jobs), time.time() - t0))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
