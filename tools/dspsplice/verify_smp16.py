#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""RC7A's directory (notes/SMP16-library-format-and-design.md 6) in sharcvm, against verify_smp4's model:

  banks     one sample at A1, one at C5, one at H127, one as a guest (bank 3, slot 0): each word plays its own, bit for bit;
  empty     OFF, an empty slot, a guest with nothing in it, a word with stray bits: no note, no sound;
  gone      a voice whose entry is emptied, or names other data, fades: never louder than it was, silent for good within
            40 blocks (27 ms), and counts as ended; a voice on another sample goes on bit for bit;
  magic     the magic taken away: every voice fades the same way; written again: new notes play;
  same      the entry rewritten with the same data (as the unit does when a slot moves): the voice goes on bit for bit.

    venv/bin/python tools/dspsplice/verify_join.py RC7A dir
"""
import json
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
import verify_smp1 as S  # noqa: E402
import verify_smp2 as S2  # noqa: E402
import verify_smp4 as V4  # noqa: E402
import verify_smp8 as V8  # noqa: E402

P, POOL = S2.P, V4.POOL
AT = 0x10000


def word(bank, slot):
    return slot << 8 | bank


def entry(vm, w, off, frames, rate):
    n = (w & 7) << 7 | w >> 8 & 0x7f
    vm.write(POOL + 8 + 16 * n, struct.pack("<IIfI", off, frames, rate, 0))


def main(name="RC7A"):
    res, ok = {}, True

    def check(key, cond, row):
        nonlocal ok
        ok = ok and bool(cond)
        res[key] = dict(row, ok=bool(cond))
        print(("ok   " if cond else "FAIL ") + key, json.dumps(row)[:400], flush=True)

    d, r, sym = V8.boot(name)
    smp = V4.test_samples()
    S.map_big(d.vm, [POOL], size=0x40000)
    d.vm.write(POOL, struct.pack("<II", V4.MAGIC, 1024) + bytes(16 * 1024))
    where = {}
    for i, w in enumerate((word(0, 1), word(2, 5), word(7, 127), word(3, 0))):
        frames, rate, _ = smp[i % 3]
        if i == 3:
            frames = [-x for x in smp[2][0]]
        off = AT + 0x4000 * i
        d.vm.write(POOL + off, struct.pack(f"<{len(frames)}h", *frames))
        entry(d.vm, w, off, len(frames), rate)
        where[w] = (off, frames, rate)

    def model(w):
        _, frames, rate = where[w]
        return V4.Model(V4.pool_bytes([(frames, rate, "X")]))

    def blocks(voices, nb, trig0=True, at=None, mods=None):
        """voices {v: (word, knobs, model or None)} -> buffers per voice per block at the engine's end"""
        out = {v: [] for v in voices}
        for b in range(nb):
            if at and b in at:
                at[b]()
            for v, (w, k, _) in voices.items():
                V4.set_voice(d.frame, v, 60 << 8, {**k, 3: w}, trig0 and b == 0)

            def tap():
                for v in voices:
                    out[v].append(d.vm.rdf(S.BUF0 + 0x80 * v, 32))
            S.block_probed(d, [(sym["smp_resume"], tap)])
        return out

    def eq(got, m, k, nb, trig0=True):
        return sum(S.bits(got[b]) != S.bits(m.block(60 << 8, {**k, 3: 1 << 8}, trig0 and b == 0)) for b in range(nb))

    eng = lambda f: d.vm.rd32(V4.ENG_AT + f)
    on = lambda v: d.vm.rd32(V4.ENG_AT + V4.EV0 + V4.EV * v)
    k = V4.K(play=2, loop=20.0)
    n0 = eng(8)
    vs = {v: (w, k, model(w)) for v, w in zip((1, 6, 11, 15), where)}
    got = blocks(vs, 30)
    bad = {hex(w): eq(got[v], m, k, 30) for v, (w, _, m) in vs.items()}
    check("banks", not any(bad.values()) and eng(8) - n0 == 4 and all(max(map(abs, sum(got[v], []))) > 0.1 for v in vs), dict(blocks_differ=bad, notes=eng(8) - n0))

    n0, r0 = eng(8), eng(12)
    vs = {v: (w, k, None) for v, w in zip((1, 6, 11, 15), (0, word(0, 2), word(5, 0), 0x01ff & ~7 | 4))}
    got = blocks(vs, 4)
    check("empty", eng(8) == n0 and eng(12) - r0 == 4 and not any(any(x != 0.0 for x in b) for g in got.values() for b in g),
          dict(notes=eng(8) - n0, refused=eng(12) - r0))

    def fades(g, start):
        pk = [max(map(abs, b)) for b in g]
        return dict(before=round(max(pk[:start]), 4), first_after=round(pk[start], 4), silent_from=next((i - start for i in range(start, len(pk)) if not any(pk[i:])), None),
                    louder=max(pk[start:]) > max(pk[:start]) * 1.001)

    a, c, h = word(0, 1), word(2, 5), word(7, 127)
    vs = {1: (a, k, None), 6: (c, k, None), 11: (h, k, model(h))}
    got = blocks(vs, 60, at={10: lambda: entry(d.vm, a, 0, 0, 0.0), 12: lambda: entry(d.vm, c, AT + 0x20000, 900, 1.0)})
    f1, f6 = fades(got[1], 10), fades(got[6], 12)
    good = lambda f: f["silent_from"] is not None and f["silent_from"] <= 40 and not f["louder"]
    keep = eq(got[11], vs[11][2], k, 60)
    check("gone", good(f1) and good(f6) and on(1) == 0 and on(6) == 0 and on(11) == 1 and keep == 0, dict(emptied=f1, other_data=f6, third_voice_differs=keep))

    for w in (a, c):
        entry(d.vm, w, where[w][0], len(where[w][1]), where[w][2])
    vs = {1: (a, k, None), 6: (c, k, None)}
    got = blocks(vs, 60, at={10: lambda: d.vm.write(POOL, bytes(4))})
    f1, f6 = fades(got[1], 10), fades(got[6], 10)
    d.vm.write(POOL, struct.pack("<I", V4.MAGIC))
    again = {1: (a, k, model(a))}
    g2 = blocks(again, 10)
    check("magic", good(f1) and good(f6) and eq(g2[1], again[1][2], k, 10) == 0, dict(v1=f1, v6=f6))

    vs = {6: (c, k, model(c))}
    got = blocks(vs, 30, at={8: lambda: entry(d.vm, c, where[c][0], len(where[c][1]), where[c][2])})
    check("same", eq(got[6], vs[6][2], k, 30) == 0, {})
    print("PASS" if ok else "FAIL")
    return ok
