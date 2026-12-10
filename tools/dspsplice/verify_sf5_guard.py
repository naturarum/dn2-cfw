# SPDX-License-Identifier: GPL-2.0-or-later
"""SF5C (T003): sf_post writes a voice's plane B only if Elektron's split ran for it this block and only into that
voice's own plane B (SF_POST_GUARD). T002 (SF4C, no guard) stopped the DSP on a project change on the unit; T001 (no
filter) did not. Here: the chord with SPRD 32, then voice 3's plane-B destination in the split's table (0x258ee8 + 8 v,
second word) pointed elsewhere for 20 blocks: the guard must skip that voice (SfSlot.post_skip counts it) and keep the
other voices stereo; then the table put back: voice 3 written again.

usage: verify_sf5_guard.py [SF5C]
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
import verify_sfp1 as P  # noqa: E402
import verify_sf1 as S  # noqa: E402

SPLIT_DEST = 0x258ee8
OFF_POST_SKIP = 0x50          # SF5's head: ... late_voice 0x44, late_unknown 0x48, gate_bits 0x4c, post_skip 0x50


def main():
    name = sys.argv[1] if len(sys.argv) > 1 else "SF5C"
    d, info = S.make(name, 48, 64, 32)
    slot = P.slot_of(info)
    vm = d.vm
    P.run(d, 5)
    own = vm.rd32(SPLIT_DEST + 8 * 3 + 4)
    s0, k0 = vm.rd32(slot + P.OFF_N_STEREO), vm.rd32(slot + OFF_POST_SKIP)
    res = {"name": name, "voice3_plane_b": hex(own)}
    for phase, dst in (("pointed elsewhere", 0x2e6000), ("put back", own)):
        n0, q0 = vm.rd32(slot + P.OFF_N_STEREO), vm.rd32(slot + OFF_POST_SKIP)
        for _ in range(20):
            vm.wr32(SPLIT_DEST + 8 * 3 + 4, dst)
            P.run(d, 1)
        res[phase] = dict(stereo_voice_blocks=vm.rd32(slot + P.OFF_N_STEREO) - n0,
                          skipped=vm.rd32(slot + OFF_POST_SKIP) - q0)
        print(phase, res[phase], flush=True)
    a, b = res["pointed elsewhere"], res["put back"]
    res["verdict"] = "PASS" if (a["skipped"] == 20 and a["stereo_voice_blocks"] == 15 * 20
                                and b["skipped"] == 0 and b["stereo_voice_blocks"] == 16 * 20) else "FAIL"
    print(res["verdict"])
    (ROOT / f"out/{name}/verify-sf5-guard.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
