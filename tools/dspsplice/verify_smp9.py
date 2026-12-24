#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""SM9A (notes/SMP12-digitakt-parity.md) in sharcvm: the voices' positions in the SPI reply's last 16 bytes. SM8A's own
suite is run on it separately (verify_smp6.py SM9A; the pool's bound, verify_smp8.py's cases, is the same code).

  idle      no voice plays: every pair says so, its voice number and check byte right, all 16 voices in 8 blocks,
            the same in both reply pages; the link's own answer (the 16 bytes before) as SM8A's;
  playing   voices 2 and 13 play two samples, one of them 288 MB into the pool, forward and in a reverse loop: at each
            block's end every pair equals the engine's own state (position / 2, the sample's sector); it stops
            saying "plays" when the sample has ended;
  sound     the notes are bit for bit SM8A's (verify_smp4's model).

    venv/bin/python tools/dspsplice/verify_smp9.py
"""
import json
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "tools/sharcvm"))
import verify_smp1 as S  # noqa: E402
import verify_smp2 as S2  # noqa: E402
import verify_smp4 as V4  # noqa: E402
import verify_smp8 as V8  # noqa: E402

P = S2.P
POOL, FAR = V4.POOL, 0x12000000


def pairs(vm):
    a, b = (struct.unpack("<4I", vm.read(x + 16, 16)) for x in S2.REPLY)
    return a, a == b


def check_byte(w):
    return (w ^ w >> 8 ^ w >> 16 ^ w >> 24) & 0xff


def engine(vm, v):
    e = struct.unpack("<8I", vm.read(V4.ENG_AT + V4.EV0 + V4.EV * v, 32))
    return dict(on=e[0], pos=e[2], data=e[4])


def main(name="SM9A"):
    """name: SM9A, or a recipe joined from it (verify_join.py)"""
    res, ok = {}, True

    def check(name, cond, row):
        nonlocal ok
        ok = ok and bool(cond)
        res[name] = dict(row, ok=bool(cond))
        print(("ok   " if cond else "FAIL ") + name, json.dumps(row)[:400], flush=True)

    d, r, sym = V8.boot(name)
    seen, bad = set(), []
    for b in range(16):
        P.run(d, 1)
        w, same = pairs(d.vm)
        for i in (0, 2):
            v = w[i] >> 28
            seen.add(v)
            if not same or w[i] != v << 28 or w[i + 1] != (v << 28 | check_byte(w[i]) << 20):
                bad.append((b, [hex(x) for x in w]))
    ref8, _, _ = V8.boot("SM8A")
    link = [d.vm.read(x, 16) for x in S2.REPLY] == [ref8.vm.read(x, 16) for x in S2.REPLY]
    check("idle", len(seen) == 16 and not bad and link, dict(voices=len(seen), bad=bad[:2], link_answer_as_SM8A=link))

    near, far = V4.test_samples()[0][0], V4.test_samples()[2][0]
    S.map_big(d.vm, [POOL + FAR], size=0x10000)
    d.vm.write(POOL + FAR, struct.pack(f"<{len(far)}h", *far))
    near_at = 0x10000                                   # the library's first offset (a multiple of 512)
    d.vm.write(POOL + near_at, struct.pack(f"<{len(near)}h", *near))
    d.vm.write(POOL, V8.directory([(near_at, len(near), 1.0, "NEAR"), (FAR, len(far), 0.5, "FAR")]))
    frame0 = bytes(d.frame)
    wrong, playing, ended = [], 0, set()
    kn = {2: V4.K(samp=1), 13: V4.K(samp=2, play=1, strt=10.0, length=80.0, loop=30.0)}
    for b in range(120):
        for v, k in kn.items():
            V4.set_voice(d.frame, v, 60 << 8, k, b == 0)
        P.run(d, 1)
        w, same = pairs(d.vm)
        for i in (0, 2):
            v = w[i] >> 28
            e = engine(d.vm, v)
            want = v << 28
            c = v << 28
            if e["on"]:
                want |= 0x8000000 | e["pos"] >> 1
                c |= (e["data"] - POOL) >> 9
                playing += 1
            elif v == 2 and b > 20:
                ended.add(v)
            c |= check_byte(want) << 20
            if not same or (w[i], w[i + 1]) != (want, c):
                wrong.append((b, v, hex(w[i]), hex(want), hex(w[i + 1]), hex(c)))
    d.frame[:] = frame0
    check("playing", not wrong and playing >= 20 and 2 in ended, dict(pairs_playing=playing, wrong=wrong[:3], voice_2_ended=2 in ended))

    snd = V8.far_case(name, FAR, far, 1.0, V4.K(samp=1))
    check("sound", snd["mismatches"] == 0 and snd["peak"] > 0.1 and snd["notes"] == 1, snd)
    res["verdict"] = "PASS" if ok else "FAIL"
    print(res["verdict"])
    json.dump(res, open(ROOT / f"out/{name}/verify_smp9.json", "w"), indent=1)
    return ok


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
