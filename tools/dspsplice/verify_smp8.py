#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""SM8A (notes/SMP10-sampler-library-design.md) in sharcvm: SM6A with the engine's pool bound lifted to the link's
span. Everything verify_smp6.py shows for SM6A must hold for SM8A (run as it is, on SM8A), and:

  far       a sample whose data lie 288 MB into the pool (its directory entry at the pool's start, as the unit's
            loader writes it): a note plays bit for bit verify_smp4's model, forward and reverse loop; the same on
            the last sample the pool can hold (its end at the pool's end);
  bound     an entry reaching one frame past the pool's end starts no note;
  control   the same far sample on SM6A starts no note (the bound SM8A lifts).

    venv/bin/python tools/dspsplice/verify_smp8.py
"""
import json
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools/sharcvm"))
import verify_smp1 as S  # noqa: E402
import verify_smp2 as S2  # noqa: E402
import verify_smp4 as V4  # noqa: E402

P = S2.P
POOL, SPAN = V4.POOL, 0x19000000
FAR = 0x12000000


def directory(entries):
    """entries: [(byte offset, frames, rate, name)] -> the pool's first DIR words as bytes"""
    head = [V4.MAGIC, V4.MAXS, 0, 0, 0, 0] if V4.DIR1K else [V4.MAGIC, len(entries)]
    for off, frames, rate, name in entries:
        nm = name.encode()[:16].ljust(16, b"\0")
        head += [off, frames, struct.unpack("<I", struct.pack("<f", rate))[0], 0, *(() if V4.DIR1K else struct.unpack("<4I", nm))]
    head += [0] * (V4.DIR - len(head))
    return struct.pack(f"<{len(head)}I", *head)


def boot(name):
    S.POOL = POOL
    d, info = S.make(name)
    r, _ = S.make(S2.REF)
    for _ in range(30):
        P.run(d, 1)
        P.run(r, 1)
    return d, r, {k: int(v, 16) for k, v in info["symbols"].items()}


def far_case(name, off, frames, rate, knobs, blocks=60):
    """one sample at pool offset off; the model plays the same frames from a small pool of its own"""
    d, r, sym = boot(name)
    data = struct.pack(f"<{len(frames)}h", *frames)
    data += bytes(-len(data) % 4)
    S.map_big(d.vm, [POOL + (off & ~0xfff)], size=((off & 0xfff) + len(data) + 0xfff) & ~0xfff)
    d.vm.write(POOL + off, data)
    d.vm.write(POOL, directory([(off, len(frames), rate, "FAR")]))
    model = V4.pool_bytes([(frames, rate, "FAR")])
    notes0 = d.vm.rd32(V4.ENG_AT + 8)
    refused0 = d.vm.rd32(V4.ENG_AT + 12)
    p = V4.play(d, r, sym, model, {13: (60 << 8, knobs)}, blocks)
    return dict(mismatches=p["mismatches"], peak=p["peak"], heard=p["blocks_heard"],
                notes=d.vm.rd32(V4.ENG_AT + 8) - notes0, refused=d.vm.rd32(V4.ENG_AT + 12) - refused0)


def main():
    res, ok = {}, True

    def check(name, cond, row):
        nonlocal ok
        ok = ok and bool(cond)
        res[name] = dict(row, ok=bool(cond))
        print(("ok   " if cond else "FAIL ") + name, json.dumps(row)[:400], flush=True)

    run = subprocess.run([sys.executable, str(HERE / "verify_smp6.py"), "SM8A"], capture_output=True, text=True)
    tail = [x for x in run.stdout.strip().splitlines() if x][-1:] or [""]
    check("verify_smp6 on SM8A", run.returncode == 0 and "PASS" in tail[0], dict(exit=run.returncode, last_line=tail[0][:120]))

    smp = V4.test_samples()[2][0]                 # the ramp-like pattern: any wrong frame shows
    fwd = far_case("SM8A", FAR, smp, 1.0, V4.K(samp=1))
    rev = far_case("SM8A", FAR, smp, 0.5, V4.K(samp=1, play=1, strt=10.0, length=60.0, loop=30.0))
    end = SPAN - ((2 * len(smp) + 3) & ~3)
    last = far_case("SM8A", end, smp, 1.0, V4.K(samp=1))
    good = lambda x: x["mismatches"] == 0 and x["peak"] > 0.1 and x["notes"] == 1 and x["refused"] == 0
    check("far", good(fwd) and good(rev) and good(last),
          dict(at=hex(FAR), forward=fwd, reverse_loop=rev, at_the_end=dict(offset=hex(end), **last)))

    # one frame too many for the pool: refused, silent (the model plays, so every block it sounds in differs)
    d, r, sym = boot("SM8A")
    off = SPAN - 4096
    S.map_big(d.vm, [POOL + off], size=4096)
    d.vm.write(POOL, directory([(off, 2048 + 1, 1.0, "OVER")]))
    n0, f0 = d.vm.rd32(V4.ENG_AT + 8), d.vm.rd32(V4.ENG_AT + 12)
    V4.play(d, r, sym, V4.pool_bytes([([1000] * 2049, 1.0, "OVER")]), {13: (60 << 8, V4.K(samp=1))}, 4)
    over = dict(notes=d.vm.rd32(V4.ENG_AT + 8) - n0, refused=d.vm.rd32(V4.ENG_AT + 12) - f0)
    check("bound", over == dict(notes=0, refused=1), over)

    ctl = far_case("SM6A", FAR, smp, 1.0, V4.K(samp=1), blocks=6)
    check("control", ctl["notes"] == 0 and ctl["refused"] == 1 and ctl["peak"] == 0.0,
          dict(sm6a=ctl))

    res["verdict"] = "PASS" if ok else "FAIL"
    print(res["verdict"])
    out = ROOT / "out/SM8A"
    out.mkdir(parents=True, exist_ok=True)
    json.dump(res, open(out / "verify_smp8.json", "w"), indent=1)
    return ok


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
