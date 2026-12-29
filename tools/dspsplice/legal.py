#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Silicon rules the assembler and our simulators accept but the SHARC+ chip does not, checked on our code in a DSP
build (out/NAME/NAME-dsp: build.json and the .dxe). The rules are digikit's (m-dwyer/digikit, patchkit
build/sharc_legal.rs; findings 49 section 10 and 91), each from the SHARC+ Core Programming Reference, but the loop type, which is ours:

  loop end   the last 11 instructions of a hardware loop body (all of a shorter body) are 48-bit (PRM 4-42)
  loop type  a short counter loop (at most 10 instructions) without a change of flow is of type 1 (bit 23 of the DO, F1-active),
             as Elektron's assembler writes all of its own (PRM 4-33, 4-37). selas writes type 0 always. Our unit stopped with an
             illegal instruction right after a type-0 loop of 4 instructions (RV03, 28 Dec 2026; notes/MR04 section 10); type-0 loops
             of 3 and 8 instructions have run there (SLOW_RAN). build.py's key fast_loops sets the type
  DAG store  no DM store of a DAG1 register (I0-I7, M0-M7, L0-L7, B0-B7) through an index register, no PM store of a
             DAG2 register (Types 3a, 3b, 3d, 15a, 15b)
  DAG load   no post-modify load (Types 3a, 3b, 3d, u = 1) of a register of the index register's DAG

    python3 tools/dspsplice/legal.py NAME [NAME ...]      exit 1 if any rule is broken
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/dspsplice"))
import audit as A  # noqa: E402

LOOP_END = 11
SLOW_RAN = (3, 8)
FLOW = ("8a", "9a", "9b", "10a", "11a", "11c", "22a", "22c", "25a", "25c", "13a")
IDX, MOD = ("3a", "3b", "3d", "15a", "15b"), ("3a", "3b", "3d")


def dag_register(u):
    if u is None or not 0x10 <= u <= 0x4F:
        return None
    return f"{'IMLB'[(u >> 4) - 1]}{u & 0xF}", 1 if (u & 0xF) < 8 else 2


def problems(name):
    odir = ROOT / f"out/{name}/{name}-dsp"
    info = json.loads((odir / "build.json").read_text())
    labels = sorted((int(v, 16), k) for k, v in info["symbols"].items())

    def where(pc):
        return f"{pc:#x} ({max((l for l in labels if l[0] <= pc), default=(0, '?'))[1]})"
    out, loops, accesses = [], 0, 0
    for s, _ in A.our_code(odir):
        ins = list(A.decode_section(s))
        at = {pc: i for i, (pc, _) in enumerate(ins)}
        for i, (pc, d) in enumerate(ins):
            t, f = d.type_name.split("_")[0], d.fields
            if t in ("12a", "13a"):
                loops += 1
                rel = (f.get("reladdr[22:16]", 0) << 16) | f.get("reladdr[15:0]", 0)
                end = pc + (rel - 0x800000 if rel & 0x400000 else rel)
                if end not in at:
                    continue                      # as digikit: an end that is not an instruction start is not judged
                short = [p for p, x in ins[i + 1:at[end] + 1][-LOOP_END:] if x.length_bytes != 6]
                if short:
                    out.append(f"{where(pc)}: loop ending {end:#x} has {len(short)} VISA instruction(s) in its last "
                               f"{LOOP_END}, first at {short[0]:#x}")
                body = ins[i + 1:at[end] + 1]
                if t == "12a" and len(body) <= 10 and not d.raw & 0x800000 and len(body) not in SLOW_RAN and not any(
                        x.type_name.split("_")[0] in FLOW for _, x in body):
                    out.append(f"{where(pc)}: loop of {len(body)} instructions of type 0 (E2-active) without a change of flow")
            if t in IDX:
                accesses += 1
                r = dag_register(f.get("ureg"))
                if r is None or f.get("g") is None or r[1] != (1 if f["g"] == 0 else 2):
                    continue
                if f.get("d") == 1:
                    out.append(f"{where(pc)}: {'DM' if r[1] == 1 else 'PM'} store of {r[0]} through its own DAG")
                elif t in MOD and f.get("u") == 1:
                    out.append(f"{where(pc)}: post-modify load of {r[0]} through its own DAG")
    return out, loops, accesses


def main():
    bad = 0
    for name in sys.argv[1:]:
        p, loops, acc = problems(name)
        print(f"{name}: {loops} loops, {acc} indexed accesses: {'ok' if not p else f'{len(p)} problem(s)'}")
        for x in p:
            print("   " + x)
        bad += len(p)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
