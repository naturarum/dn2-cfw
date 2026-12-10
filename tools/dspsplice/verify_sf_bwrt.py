# SPDX-License-Identifier: GPL-2.0-or-later
"""SF01, DW03: BW.RT (FLTR 2 knob G, sound slot k 78, frame row word 53) on POST places the base-width filter after the
filter, a "late" stage the right channel does not get. SF1 kept the whole block mono when any voice ran one (so one
track on POST made every track mono: the owner's report on DWK1, 2026-12-08); SF2 (SF_LATE_PER_VOICE) keeps only
that voice mono. verify_sfp1.py's chord with SPRD set, BW.RT PRE everywhere / POST on voice row 0 only / POST on
every row; for each: the voice-blocks written in stereo, the largest left/right difference (second half), and on SF2
the post-filter stages seen with and without their voice found.

usage: verify_sf_bwrt.py [SF1F|SF2F|SF3C|SF4C] [--blocks NB]
"""
import argparse
import json
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
import verify_sfp1 as P  # noqa: E402
import verify_sf1 as S  # noqa: E402

BWRT = 0xda + 2 * 53                 # every voice row's k 78 word: BW.RT, 0 PRE, 0x100 POST
OFF_LATE_VOICE, OFF_LATE_UNKNOWN = 6416, 6420     # SF2's SfSlot counters, after scratch
SCATTER = ("SF4C", "SF5C", "SF6C")                                 # SF4: the head alone, the counters right after largs
OFF_SCATTER = (0x44, 0x48)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name", nargs="?", default="SF2F")
    ap.add_argument("--blocks", type=int, default=60)
    a = ap.parse_args()
    res = {"name": a.name, "cases": []}
    for label, rows in (("PRE everywhere", []), ("POST on voice row 0", [0]), ("POST on every row", list(range(16)))):
        d, info = S.make(a.name, 48, 64, 32)
        slot = P.slot_of(info)
        for r in rows:
            struct.pack_into("<H", d.frame, BWRT + 0x92 * r, 0x100)
        n0 = d.vm.rd32(slot + P.OFF_N_STEREO)
        outs, _ = P.run(d, a.blocks)
        h = a.blocks // 2
        c = dict(case=label, stereo_voice_blocks=d.vm.rd32(slot + P.OFF_N_STEREO) - n0,
                 max_left_vs_right=max(abs(x - y) for L, R in outs[h:] for x, y in zip(L, R)),
                 n_bad=d.vm.rd32(slot + P.OFF_N_BAD))
        if a.name in ("SF2F", "SF3C", "SF4C", "SF5C", "SF6C"):
            ov, ou = OFF_SCATTER if a.name in SCATTER else (OFF_LATE_VOICE, OFF_LATE_UNKNOWN)
            c.update(late_voice=d.vm.rd32(slot + ov), late_unknown=d.vm.rd32(slot + ou))
        res["cases"].append(c)
        print(c, flush=True)
        del d
    pre, one, every = res["cases"]
    if a.name in ("SF2F", "SF3C", "SF4C", "SF5C", "SF6C"):
        ok = (one["stereo_voice_blocks"] > 0.9 * pre["stereo_voice_blocks"] and one["max_left_vs_right"] > 1e-3
              and one["late_voice"] > 0 and one["late_unknown"] == 0 and every["late_unknown"] == 0
              and all(c["n_bad"] == 0 for c in res["cases"]))
    else:
        ok = one["max_left_vs_right"] == 0.0           # SF1: one voice on POST makes everything mono (the old behaviour)
    res["verdict"] = "PASS" if ok else "FAIL"
    print(res["verdict"])
    (ROOT / f"out/{a.name}/verify-sf-bwrt.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
