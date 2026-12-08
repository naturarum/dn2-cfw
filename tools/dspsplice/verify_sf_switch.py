# SPDX-License-Identifier: GPL-2.0-or-later
"""SF01, the owner's report on DWK1 (2026-12-08): a track switched from MULTI-MODE to another filter and back has lost
its stereo for good. Replays verify_sfp1.py's chord in sharcvm with SPRD set, and switches every voice's filter machine
word (frame 0xb4 + 2v) away from MULTI-MODE (0) and back, phase by phase; for each phase the largest left/right
difference over its second half, and SfSlot's stereo voice-blocks counted in it.

usage: verify_sf_switch.py [SF1F] [--sprd S] [--machine M] [--blocks NB]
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

MACH_W = 0xb4                       # voice v's filter machine word: 0xb4 + 2v (0 MULTI-MODE, 1 LOWPASS 4, ... 5 COMB+)


def set_machine(d, m):
    for v in range(16):
        struct.pack_into("<H", d.frame, MACH_W + 2 * v, m)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name", nargs="?", default="SF1F")
    ap.add_argument("--sprd", type=int, default=32)
    ap.add_argument("--machine", type=int, default=1)
    ap.add_argument("--blocks", type=int, default=60)
    a = ap.parse_args()
    d, info = S.make(a.name, 48, 64, a.sprd)
    slot = P.slot_of(info)
    res = {"name": a.name, "sprd": a.sprd, "machine": a.machine, "phases": []}
    for label, m in (("multimode", 0), ("other", a.machine), ("multimode again", 0), ("later", 0)):
        set_machine(d, m)
        n0 = d.vm.rd32(slot + P.OFF_N_STEREO)
        outs, _ = P.run(d, a.blocks)
        h = a.blocks // 2
        lr = max(abs(x - y) for L, R in outs[h:] for x, y in zip(L, R))
        ph = dict(phase=label, machine=m, left_vs_right=lr, rms_left=P.rms([v for L, _ in outs[h:] for v in L]),
                  stereo_voice_blocks=d.vm.rd32(slot + P.OFF_N_STEREO) - n0,
                  n_bad=d.vm.rd32(slot + P.OFF_N_BAD),
                  inited=hex(d.vm.rd32(slot + 4 * 4)), pending=hex(d.vm.rd32(slot + 4 * 5)),
                  late=d.vm.rd32(slot + 4 * 7), gate=d.vm.rd32(slot + 4 * 8))
        res["phases"].append(ph)
        print(ph, flush=True)
    back = res["phases"][2]
    res["verdict"] = "PASS" if back["stereo_voice_blocks"] > 0 and back["left_vs_right"] > 1e-4 else "FAIL"
    print(res["verdict"])
    (ROOT / f"out/{a.name}/verify-sf-switch-m{a.machine}.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
