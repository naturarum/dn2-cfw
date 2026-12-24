#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""SM03's places for the Samples page (notes/SMP2-large-pool-probe.md 8): from SM3A's build record and its image in
sharcvm, tools/patcher/web/sm03-places.json: each place's name, where it is, its routine's code address (for the call
frame), its code as 12-word sums (for the page's check that the code is still there before it calls it), and the
marks (memory zeroed at boot, for the scan).

    python3 scripts/sm03_places.py
"""
import json
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools/dspsplice"))
sys.dont_write_bytecode = True
import verify_smp1 as S  # noqa: E402
import build as B  # noqa: E402

NAME = "SM3A"
WHAT = {"p5": "the reference: where our sample code already ran (SM01)",
        "pa": "fast memory, block 1, just above our proven range (0x2E7000)",
        "pb": "fast memory, block 2's tail (0x315F90), where code stopped the DSP in October",
        "pc": "large memory, just above Elektron's image (0x20088400)",
        "pd": "large memory, upper part, its start (0x200C2000)",
        "pe": "large memory, upper part, its middle (0x200E4000)",
        "pf": "large memory, upper part, its end (0x200F7C00)"}


def main():
    d, info = S.make(NAME)
    rec = B.RECIPES[NAME]
    sym = {k: int(v, 16) for k, v in info["symbols"].items()}
    rows = {r["what"].split()[0]: r for r in info["layout_check"]["rows"]}
    places = []
    for n in ["p5"] + sorted(rec["spots"]):
        p = dict(id=n, label="REF" if n == "p5" else n[1].upper(), what=WHAT[n], fn=sym[f"smp_place_{n}"], sums=[])
        if n != "p5":
            lo, hi = (int(x, 16) for x in rows["t38_" + n]["core"].split("-"))
            hi = lo + (hi - lo + 3) // 4 * 4
            p.update(core=lo, bytes=hi - lo)
            for a in range(lo, hi, 48):
                k = min(12, (hi - a) // 4)
                p["sums"].append([a, k, sum(struct.unpack(f"<{k}I", d.vm.read(a, 4 * k))) & 0xffffffff])
        places.append(p)
    marks = [dict(lo=int(b["core"], 16), words=b["bytes"] // 4, what=b["why"][6:])
             for b in info["added_blocks"] if b["why"].startswith("mark:")]
    out = dict(build="SM03", dsp=NAME, section7_sha256=info["section7"]["sha256"], places=places, marks=marks)
    path = ROOT / "tools/patcher/web/sm03-places.json"
    path.write_text(json.dumps(out, indent=1) + "\n")
    print(f"{path.relative_to(ROOT)}: {len(places)} places, {len(marks)} marks, {sum(m['words'] for m in marks) * 4} bytes marked")


if __name__ == "__main__":
    main()
