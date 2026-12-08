# SPDX-License-Identifier: GPL-2.0-or-later
"""SF3C (DW04): the stereo filter's code in code2 moved MRB's code2 functions (same sizes, new addresses); the
compressor's, the flanger's and the stubs' stay where CFEM has them. With verify_sfp1.py's chord sent to the chorus,
delay and reverb (every voice row's CHR k 88, DEL k 86, REV k 87 at 96) and SPRD 0, SF3C's output must be CFEM's bit for
bit (the effects running on the moved code), and differ from the same run with no sends (the effects audible).

usage: verify_sf3_fx.py [SF3C|SF4C] [--blocks NB]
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

SENDS = [0xda + 2 * (k - 25) for k in (86, 87, 88)]      # DEL, REV, CHR send words of a voice row


def with_sends(d, level):
    for r in range(16):
        for w in SENDS:
            struct.pack_into("<H", d.frame, w + 0x92 * r, level << 8)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name", nargs="?", default="SF3C")
    ap.add_argument("--blocks", type=int, default=200)
    a = ap.parse_args()
    dr, _ = S.make_ref("CFEM", 48, 64)
    with_sends(dr, 96)
    ro, _ = P.run(dr, a.blocks)
    del dr
    ds, info = S.make(a.name, 48, 64, 0)
    with_sends(ds, 96)
    so, _ = P.run(ds, a.blocks)
    del ds
    dn, _ = S.make(a.name, 48, 64, 0)
    no, _ = P.run(dn, a.blocks)
    del dn
    eq = all(P.bits(x[0]) == P.bits(y[0]) and P.bits(x[1]) == P.bits(y[1]) for x, y in zip(so, ro))
    fx_diff = max(abs(p - q) for (L, R), (L2, R2) in zip(so, no) for p, q in zip(L + R, L2 + R2))
    res = dict(blocks=a.blocks, sf3c_equals_cfem_with_sends=eq, largest_change_from_the_sends=fx_diff,
               rms_with_sends=P.rms([v for L, R in so for v in L + R]), rms_without=P.rms([v for L, R in no for v in L + R]))
    res["verdict"] = "PASS" if eq and fx_diff > 1e-3 else "FAIL"
    print(res)
    (ROOT / f"out/{a.name}/verify-sf3-fx.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
