#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""SM04's places for the Samples page (notes/SMP6-sample-page-and-one-build.md): from SM4A's build record and its
image in sharcvm, tools/patcher/web/sm04-places.json, as scripts/sm03_places.py writes SM03's: each place's name,
where it is, its probe routine's code address, its code as 12-word sums, and, for the three places that carry the
SAMPLE engine, the engine's block routine (what the arm frame names); and the marks.

    venv/bin/python scripts/sm04_places.py
"""
import json
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools/dspsplice"))
sys.path.insert(0, str(ROOT / "scripts"))
sys.dont_write_bytecode = True
import verify_smp1 as S  # noqa: E402
import build as B  # noqa: E402
import sm03_places as P3  # noqa: E402

NAME = "SM4A"


def main():
    d, info = S.make(NAME)
    rec = B.RECIPES[NAME]
    sym = {k: int(v, 16) for k, v in info["symbols"].items()}
    rows = {r["what"].split()[0]: r for r in info["layout_check"]["rows"]}
    places = []
    for n in ["p5"] + sorted(rec["spots"]):
        p = dict(id=n, label="REF" if n == "p5" else n[1].upper(), what=P3.WHAT[n], fn=sym[f"smp_place_{n}"], sums=[])
        if n in B.SM4_ENGINE:
            p["engine"] = sym[f"smp_eng_{n}"]
            p["what"] += "; holds the SAMPLE engine"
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
    out = dict(build="SM04", dsp=NAME, section7_sha256=info["section7"]["sha256"], places=places, marks=marks)
    path = ROOT / "tools/patcher/web/sm04-places.json"
    path.write_text(json.dumps(out, indent=1) + "\n")
    print(f"{path.relative_to(ROOT)}: {len(places)} places ({sum('engine' in p for p in places)} with the engine), "
          f"{len(marks)} marks, {sum(m['words'] for m in marks) * 4} bytes marked")


if __name__ == "__main__":
    main()
