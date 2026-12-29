#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Which start-up code of a DSP is new, or has moved, against one that starts on the unit (28 Dec 2026, notes/MR04 section 9).

    python3 tools/dspsplice/startcode.py RC9B RC8A

The effect init (0x1c1445) runs once at power-on, before audio is opened. If the core stops in there, nothing can be seen from
outside: no sound, no fault tone, an empty reply. So this lists every instruction of the init that the reference does not execute
at the same address with the same bytes. It runs both inits in sharcvm (about 20 s each) and counts what was executed.
Exit 1 with --expect N if there are more than N such instructions.
"""
import argparse
import bisect
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.dont_write_bytecode = True
sys.path[:0] = [str(HERE), str(ROOT / "tools/sharcvm")]


def section7(name):
    p = Path(name)
    return p if p.exists() else ROOT / f"out/{name}/{name}-dsp/section7.bin"


def executed(name):
    """-> {sw address: (bytes, times)} of the effect init"""
    import vmrun as VR
    from decode import sw_to_byte
    from vm import STOP_PC, ST_STOP, VM
    vm = VM()
    vm.load_dn2()
    VR.load_stream(vm, section7(name).read_bytes())
    i6, i7 = vm.reg("I6"), vm.reg("I7")
    vm.set_reg("R2", i6)
    vm.set_reg("I6", i7)
    vm.wr32(i7, i6)
    vm.wr32(i7 - 4, STOP_PC - 1)
    vm.set_reg("I7", i7 - 8)
    vm.pc = VR.FXINIT
    vm.lib.vm_set_profile(vm.h, 1)
    assert vm.run(2 * 10**9, stop=STOP_PC) == ST_STOP, f"{name}: the effect init did not come back"
    vm.lib.vm_set_profile(vm.h, 0)
    out = {}
    for pc, (d, _) in vm.decoded.items():
        hits = vm.pages[pc >> 12][pc & 0xfff].hits
        if hits:
            out[pc] = (vm.read(sw_to_byte(pc), 2 * d.parcels), hits)
    return out, vm.icount


def names(name):
    p = section7(name).parent / "build.json"
    if not p.exists():
        return [], []
    d = json.loads(p.read_text())
    rows = sorted({(int(v, 16), k) for k, v in d["symbols"].items() if 0x100000 < int(v, 16) < 0x20000000}
                  | {(int(f["core"], 16) // 2, f["function"]) for f in d.get("functions", [])})
    return [a for a, _ in rows], [k for _, k in rows]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("ref")
    ap.add_argument("--expect", type=int)
    a = ap.parse_args()
    with ProcessPoolExecutor(2) as ex:
        (cand, nc), (ref, nr) = ex.map(executed, [a.name, a.ref])
    new = {pc: x for pc, x in cand.items() if pc not in ref or ref[pc][0] != x[0]}
    at, nm = names(a.name)
    by = {}
    for pc in new:
        i = bisect.bisect_right(at, pc) - 1
        k = nm[i] if i >= 0 and pc - at[i] < 0x1000 else "?"
        by.setdefault(k, []).append(pc)
    print(f"{a.name}: the effect init runs {len(cand)} different instructions ({nc} steps); {a.ref}: {len(ref)} ({nr} steps)")
    print(f"not at the same address with the same bytes in {a.ref}: {len(new)}")
    from decode import sw_to_byte
    for k, v in sorted(by.items(), key=lambda kv: min(kv[1])):
        print(f"  {k:26} {len(v):4} instructions, {sw_to_byte(min(v)):#x}..{sw_to_byte(max(v)):#x}, run up to {max(cand[p][1] for p in v)} times")
    return 1 if a.expect is not None and len(new) > a.expect else 0


if __name__ == "__main__":
    sys.exit(main())
