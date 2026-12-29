#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""MRB 2 (fx/mrb2.c with tools/dspsplice/src/mrb2_loops.s) in the SHARC interpreter against the Mac build, bit for bit,
and what it costs (notes/MR04-new-mrb.md).

    python3 tools/sharcvm/tests/mrb2check.py [--seconds 1] [--only NAME] [--c-loops] [--out FILE]
"""
import argparse
import ctypes as C
import json
import math
import random
import struct
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent))
sys.dont_write_bytecode = True
from vm import VM  # noqa: E402
import memguard  # noqa: E402

OUT = ROOT / "out/morph/mrb2check"
SEL = ROOT / "vendor/selache/target/release"
SRC, LOOPS = ROOT / "fx/mrb2.c", ROOT / "tools/dspsplice/src/mrb2_loops.s"
STATE, CTX, BUF = 0x200b0000, 0x200a0000, 0x200a1000
MEM = 0x80000040                                        # the rings, as on the unit: at DDR's very start
NAMES = ["PRE", "DEC", "CHAR", "SIZE", "HPF", "TONE"]
PATTERN = 0xA5A5A5A5


class NativeCtx(C.Structure):
    _fields_ = [("cmd", C.c_int32), ("state", C.c_void_p), ("inL", C.c_void_p), ("inR", C.c_void_p), ("outL", C.c_void_p),
                ("outR", C.c_void_p), ("n", C.c_int32), ("param", C.c_int32), ("value", C.c_float)]


def build(c_loops=False):
    OUT.mkdir(parents=True, exist_ok=True)
    inc = [f"-I{ROOT / 'fx'}", f"-I{ROOT / 'vendor/selache/libsel/include'}"]
    flags = ["-proc", "ADSP-21569", "-char-size-8", "-O1", *inc] + ([] if c_loops else ["-DMB2_ASM"])
    objs = []
    for name, path, extra in (("mrb2drv", HERE.parent / "harness/mrb2drv.c", ["-D__SHARC_HARNESS__"]), ("mrb2", SRC, [])):
        subprocess.check_call([str(SEL / "selcc"), *flags, *extra, "-S", "-o", str(OUT / f"{name}.s"), str(path)])
        objs.append(name)
    if not c_loops:
        (OUT / "mrb2_loops.s").write_text(LOOPS.read_text())
        objs.append("mrb2_loops")
    for name in objs:
        subprocess.check_call([str(SEL / "selas"), "-proc", "ADSP-21569", "-o", str(OUT / f"{name}.doj"), str(OUT / f"{name}.s")])
    subprocess.check_call([str(SEL / "seld"), "-proc", "ADSP-21569", "-T", str(ROOT / "vendor/selache/libsel/link.ldf"), "-o",
                           str(OUT / "mrb2drv.dxe"), *[str(OUT / f"{o}.doj") for o in objs], str(ROOT / "out/T3.6/libsel/libsel.dlb")])
    subprocess.check_call(["clang", "-O2", "-ffp-contract=off", "-fno-strict-aliasing", "-shared", "-fPIC", f"-I{ROOT / 'fx'}", "-o",
                           str(OUT / "libmrb2native.dylib"), str(HERE.parent / "harness/mrb2drv.c"), str(SRC)])


def code_size():
    import elf as E
    sys.path.insert(0, str(ROOT / "tools/dspsplice"))
    import sc01_funcmap as FM
    srcs = [OUT / "mrb2.s"] + ([OUT / "mrb2_loops.s"] if (OUT / "mrb2_loops.s").exists() else [])
    rows, sec = FM.funcmap(OUT / "funcmap", 0x2c0000, srcs)
    return {"code_bytes": len(sec.data), "functions": sorted(((n, 2 * (b - a)) for n, f, a, b in rows), key=lambda r: -r[1])}


class Native:
    def __init__(self):
        self.lib = C.CDLL(str(OUT / "libmrb2native.dylib"))
        self.lib.mrb2_ftz()
        self.state = (C.c_uint8 * (1 << 19))()
        self.b = [(C.c_float * 32)() for _ in range(4)]
        self.mem = (C.c_float * 131072)()

    def cmd(self, cmd, param=0, value=0.0):
        a = [C.addressof(x) for x in self.b]
        c = NativeCtx(cmd, C.addressof(self.state), C.addressof(self.mem) if cmd == 0 else a[0], a[1], a[2], a[3], 32, param, value)
        self.lib.mrb2drv(C.byref(c))

    def block(self, L, R):
        self.b[0][:] = L
        self.b[1][:] = R
        self.cmd(3)
        return list(self.b[2]), list(self.b[3])


class Sharc:
    def __init__(self):
        self.vm = VM()
        e = self.vm.load_elf(OUT / "mrb2drv.dxe")
        self.entry = e.symbols["mrb2drv."]
        base, n = e.symbols["ldf_stack_space"], e.symbols["ldf_stack_length"]
        self.top = base + n
        self.vm.c_runtime_state(stack_base=base, stack_top=self.top, l7=n, mode1=0x01010800)
        self.vm.write(self.top - 8192, struct.pack("<I", PATTERN) * 2048)
        self.per_block = []

    def cmd(self, cmd, param=0, value=0.0):
        self.vm.write(CTX, struct.pack("<iIIIIIiif", cmd, STATE, MEM if cmd == 0 else BUF, BUF + 0x200, BUF + 0x400, BUF + 0x600, 32, param, value))
        n0 = self.vm.icount
        self.vm.call(self.entry, R4=CTX)
        if cmd == 3:
            self.per_block.append(self.vm.icount - n0)

    def block(self, L, R):
        self.vm.wrf(BUF, L)
        self.vm.wrf(BUF + 0x200, R)
        self.cmd(3)
        return self.vm.rdf(BUF + 0x400, 32), self.vm.rdf(BUF + 0x600, 32)

    def stack_used(self):
        w = struct.unpack("<2048I", self.vm.read(self.top - 8192, 8192))
        return next((8192 - 4 * i for i, x in enumerate(w) if x != PATTERN), 0)


def signal(seconds):
    """bursts of noise and low tones with gaps, both sides different"""
    r = random.Random(5)
    L, R = [], []
    for i in range(int(seconds * 1500) * 32):
        g = 0.4 if (i // 32) % 260 < 40 else 0.0
        L.append(g * r.uniform(-1, 1) + 0.1 * g * math.sin(i * 0.013))
        R.append(g * r.uniform(-1, 1))
    return L, R


def run_case(case):
    L, R = signal(case["seconds"])
    outs, sh = [], None
    for impl in (Native(), Sharc()):
        impl.cmd(0)
        for p, v in case["knobs"].items():
            impl.cmd(1, int(p), float(v))
        impl.cmd(2)
        ev = {int(b): e for b, e in case.get("events", {}).items()}
        oL, oR = [], []
        for b in range(len(L) // 32):
            for p, v in ev.get(b, []):
                impl.cmd(1, p, v)
            x, y = impl.block(L[32 * b:32 * b + 32], R[32 * b:32 * b + 32])
            oL += x
            oR += y
        outs.append(oL + oR)
        sh = impl
    memguard.check()
    pk = struct.pack
    a, b = outs
    same = sum(1 for p, q in zip(a, b) if pk("<f", p) == pk("<f", q))
    pb = sh.per_block
    first = next((i for i, (p, q) in enumerate(zip(a, b)) if pk("<f", p) != pk("<f", q)), None)
    return {"name": case["name"], "samples": len(a), "identical": same, "first_difference": first, "peak": max(map(abs, a)),
            "largest_difference": max(abs(p - q) for p, q in zip(a, b)), "nonfinite": sum(not math.isfinite(v) for v in b),
            "insns_mean": sum(pb) / len(pb), "insns_first": pb[0], "insns_max": max(pb[1:]), "stack_bytes": sh.stack_used()}


def cases(sec):
    out = []
    for ch, cn in ((0, "room"), (64, "hall"), (127, "spring")):
        out.append({"name": f"{cn}: default", "knobs": {2: ch}})
        for p in (0, 1, 3, 4, 5):
            for v in (0, 127):
                out.append({"name": f"{cn}: {NAMES[p]} {v}", "knobs": {2: ch, p: v}})
        nb = int(sec * 1500)
        out.append({"name": f"{cn}: every knob but CHAR moving", "knobs": {2: ch},
                    "events": {b: [(p, float((b * (3 + 2 * p)) % 128)) for p in (0, 1, 3, 4, 5)] for b in range(1, nb)}})
        r = random.Random(ch)
        out.append({"name": f"{cn}: every knob but CHAR jumping", "knobs": {2: ch},
                    "events": {b: [(p, r.choice([0.0, 127.0, r.random() * 127])) for p in (0, 1, 3, 4, 5)] for b in range(7, nb, 7)}})
    nb = int(sec * 1500)
    out.append({"name": "switch: room, spring, hall, room, back at once", "knobs": {2: 0},
                "events": {nb // 6: [(2, 127.0)], nb // 3: [(2, 64.0)], nb // 2: [(2, 0.0)], nb // 2 + 4: [(2, 64.0)],
                           nb * 2 // 3: [(2, 127.0), (3, 20.0)], nb * 5 // 6: [(2, 100.0), (2, 50.0)]}})
    for c in out:
        c["seconds"] = sec
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=float, default=1.0)
    ap.add_argument("--only")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--c-loops", action="store_true", help="selcc's own loops instead of mrb2_loops.s")
    ap.add_argument("--out", default=str(ROOT / "out/morph/mrb2check.json"))
    a = ap.parse_args()
    t0 = time.time()
    if a.c_loops and (OUT / "mrb2_loops.s").exists():
        (OUT / "mrb2_loops.s").unlink()
    build(a.c_loops)
    cs = [c for c in cases(a.seconds) if not a.only or a.only in c["name"]]
    res, bad = [], 0
    with ProcessPoolExecutor(min(4, a.workers), max_tasks_per_child=memguard.TASKS_PER_CHILD) as ex:
        for r in memguard.pmap(ex, run_case, cs, chunksize=1):
            res.append(r)
            ok = r["identical"] == r["samples"] and not r["nonfinite"]
            bad += not ok
            print(f"  {'same   ' if ok else 'DIFFERS'} {r['name']:44s} {r['insns_mean']:8.0f} a block, at most {r['insns_max']}, peak {r['peak']:.2f}"
                  + ("" if ok else f"  first at {r['first_difference']}, largest {r['largest_difference']:.3g}, {r['nonfinite']} not finite"), flush=True)
    size = code_size()
    Path(a.out).write_text(json.dumps({"cases": res, "code": size, "c_loops": a.c_loops}, indent=1))
    print(f"{len(res) - bad} of {len(res)} cases bit for bit the same; code {size['code_bytes']} bytes; stack at most "
          f"{max(r['stack_bytes'] for r in res)} bytes; {time.time() - t0:.0f} s")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
