#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""RC8A's loops (notes/SMP16-library-format-and-design.md 13) in sharcvm, against verify_smp4's model:

  whole     looped single cycles of 2,048 to 32 frames, forward and in reverse, at three pitches: bit for bit the model, and the loop
            comes round after exactly its frames (read in the voice's own state)
  row       a row of n cycles in one sample, STRT at a multiple of 120 / n and LEN at 120 / n: exactly that cycle, every one of them
  least     LEN 0, STRT at the end, LOOP at the end, each PLAY: 32 frames play, never nothing
  short     samples of 4 to 31 frames, and steps longer than the loop: bit for bit the model, never outside the sample
  once      without a loop: RC7A's sound bit for bit where STRT + LEN is under 120
  load      sixteen voices looping 32 frames at the highest step: instructions a block, beside RC7A's

    venv/bin/python tools/dspsplice/verify_join.py RC8A cycle
"""
import json
import math
import struct
import sys

import verify_smp1 as S
import verify_smp4 as V4
import verify_smp8 as V8

POOL, N = V4.POOL, 60 << 8


def wave(n):
    return [int(round(26000 * math.sin(2 * math.pi * i / n) + 4000 * math.sin(6 * math.pi * i / n + 1))) for i in range(n)]


def main(name="RC8A", ref="RC7A"):
    ok = True

    def check(key, cond, row):
        nonlocal ok
        ok = ok and bool(cond)
        print(("ok   " if cond else "FAIL ") + key, json.dumps(row)[:600], flush=True)

    d, _, sym = V8.boot(name)
    r, _, rsym = V8.boot(ref)
    sizes = [2048, 600, 337, 256, 168, 100, 64, 33, 32] + [31, 17, 9, 5, 4]
    where, at = {}, 0x10000
    for vm in (d.vm, r.vm):
        S.map_big(vm, [POOL], size=0x40000)
        vm.write(POOL, struct.pack("<II", V4.MAGIC, 1024) + bytes(16 * 1024))
    for i, n in enumerate(sizes + [6000]):
        x = wave(n) if n != 6000 else [((k * 7919) % 40001) - 20000 for k in range(n)]
        for vm in (d.vm, r.vm):
            vm.write(POOL + at - 64, struct.pack("<32h", *[32767] * 32))            # what lies beside a sample: full level, so that
            vm.write(POOL + at, struct.pack(f"<{n}h", *x) + struct.pack("<32h", *[32767] * 32))     # a frame outside it is heard
            vm.write(POOL + 8 + 16 * (i + 1), struct.pack("<IIfI", at, n, 1.0, 0))
        where[n] = (i + 1, x)
        at += 0x2000 if n != 6000 else 0x4000

    def run(dd, s, voices, nb):
        """voices {v: (note, knobs)} -> per block {v: 32 samples}, the voices' positions, instructions"""
        out, pos, ins = [], [], []
        for b in range(nb):
            for v in range(16):
                if v in voices:
                    V4.set_voice(dd.frame, v, voices[v][0], voices[v][1], b == 0)
                else:
                    V4.set_voice(dd.frame, v, N, V4.K(samp=0), False, typ=0)
            got = {}

            def tap():
                for v in voices:
                    got[v] = dd.vm.rdf(S.BUF0 + 0x80 * v, 32)
            ins.append(S.block_probed(dd, [(s["smp_resume"], tap)])[2])
            out.append(got)
            pos.append({v: [dd.vm.rd32(V4.ENG_AT + V4.EV0 + V4.EV * v + 4 * i) for i in (0, 2, 3, 5, 6, 7)] for v in voices})
        return out, pos, ins

    def model(n):
        return V4.Model(V4.pool_bytes([(where[n][1], 1.0, "X")]))

    def against(cases, nb):
        """cases [(frames, note, knobs)], sixteen at a time -> the ones that differ from the model, the quietest peak, positions"""
        bad, peaks, spots = [], [], []
        for i in range(0, len(cases), 16):
            part = cases[i:i + 16]
            v = {k: (note, {**kn, 3: where[n][0] << 8}) for k, (n, note, kn) in enumerate(part)}
            out, pos, _ = run(d, sym, v, nb)
            for k, (n, note, kn) in enumerate(part):
                m = model(n)
                same = all(S.bits(out[b][k]) == S.bits(m.block(note, {**kn, 3: 1 << 8}, b == 0)) for b in range(nb))
                if not same:
                    bad.append((n, note / 256, kn[1] >> 8, kn[4], kn[5], kn[6]))
                peaks.append(max(max(map(abs, out[b][k])) for b in range(nb)))
                spots.append([p[k] for p in pos])
        return bad, peaks, spots

    cases = [(n, note << 8, V4.K(play=p)) for n in sizes[:9] for p in (2, 1) for note in (48, 60, 79)]
    bad, peaks, spots = against(cases, 40)
    turns = []                                  # at note 60 a voice moves 32 frames a block: after k blocks it is 32 k round the loop
    for (n, note, k), sp in zip(cases, spots):
        if note == N:
            fwd = k[1] >> 8 == 2
            turns.append(all(x[0] == 1 and x[2] == 0 and x[1] == ((32 * (b + 1)) % n if fwd else (n - 1 - 32 * (b + 1)) % n) for b, x in enumerate(sp)))
    check("whole", not bad and min(peaks) > 0.1 and all(turns), dict(cases=len(cases), differ=bad[:5], quietest=round(min(peaks), 3), whole_turns=f"{sum(turns)} of {len(turns)}"))

    f32 = V4.f32                                # rows: each cycle is a wave of its own height, so a neighbour's frame shows
    rows, bad, spots = [(n, m) for n, m in ((4, 64), (8, 100), (16, 256), (30, 168), (64, 128), (5, 337))], [], []
    for n, m in rows:
        x = [int(round((8000 + 18000 * c / n) * math.sin(2 * math.pi * i / m))) for c in range(n) for i in range(m)]
        d.vm.write(POOL + at, struct.pack(f"<{n * m}h", *x) + struct.pack("<32h", *[32767] * 32))
        d.vm.write(POOL + 8 + 16 * 40, struct.pack("<IIfI", at, n * m, 1.0, 0))
        where[n, m] = (40, x)
        pick = sorted({0, 1, n // 3, n // 2, n - 2, n - 1})
        w, p, q = against([((n, m), N, {**V4.K(play=pl), 4: 30720 // n * c, 5: 30720 // n, 6: 0}) for c in pick for pl in (2, 1)], 8)
        bad += w
        spots += [(n, m, c, sp[0][3], sp[0][4]) for c, sp in zip([c for c in pick for _ in (2, 1)], q) if (sp[0][3], sp[0][5], sp[0][4]) != (m * c, m * c, m * c + m - 1)]
    check("row", not bad and not spots, dict(rows=rows, differ=bad[:4], misplaced=spots[:4]))

    cases = [(n, N, V4.K(play=p, **kn)) for n in (6000, 337, 32) for p in range(4) for kn in
             (dict(length=0.0), dict(strt=120.0), dict(strt=60.0, length=0.0), dict(loop=120.0), dict(strt=120.0, length=0.0, loop=120.0))]
    bad, peaks, spots = against(cases, 6)
    part = {(sp[0][4] - sp[0][3] + (1 if k[1] >> 8 in (1, 2) else 2)) for (n, _, k), sp in zip(cases, spots) if k[5] == 0 or k[4] == 30720}
    loops = {sp[0][4] - sp[0][5] + 1 for (n, _, k), sp in zip(cases, spots) if k[1] >> 8 in (1, 2)}
    check("least", not bad and min(peaks) > 0.01 and part == {32} and min(loops) == 32, dict(cases=len(cases), differ=bad[:5], quietest=round(min(peaks), 4), parts=sorted(part), shortest_loop=min(loops)))

    cases = [(n, note << 8, V4.K(play=p, loop=lp)) for n in sizes[8:] for p in range(4) for note, lp in ((60, 0.0), (96, 60.0), (127, 0.0))]
    cases += [(n, 127 << 8, V4.K(play=p, tune=124.0, loop=100.0)) for n in (2048, 64, 33, 32, 17, 4) for p in (1, 2)]
    bad, peaks, _ = against(cases, 12)
    check("short", not bad and max(peaks) <= 0.5, dict(cases=len(cases), differ=bad[:5], loudest=round(max(peaks), 4)))

    v = {k: ((55 + 3 * k) << 8, {**V4.K(play=3 * (k & 1), strt=7.0 * (k >> 1), length=11.0 + 6 * k), 3: where[6000][0] << 8}) for k in range(8)}
    for w in v.values():                        # places that are whole frames, which both round alike
        for i in (4, 5):
            f = f32(f32(6000.0) * f32(0.000032552083))
            w[1][i] = next(k for k in range(w[1][i], 30720) if int(f32(f32(float(k)) * f)) == int(f32(f32(f32(float(k)) * f) + 0.5)))
    a, b = run(d, sym, v, 60)[0], run(r, rsym, v, 60)[0]
    heard = [any(any(x[k]) for x in a) for k in v]
    check("once", all(S.bits(x[k]) == S.bits(y[k]) for x, y in zip(a, b) for k in v) and all(heard), dict(voices=len(v), blocks=60))

    row = {}
    for what, n, kn in (("loop of 32, 64 frames a step", 32, V4.K(play=2, tune=124.0)), ("reverse", 32, V4.K(play=1, tune=124.0)),
                        ("a plain loop", 6000, V4.K(play=2)), ("forward", 6000, V4.K(play=3))):
        v = {k: ((127 if n == 32 else 60) << 8, {**kn, 3: where[n][0] << 8}) for k in range(16)}
        x, y = run(d, sym, v, 5)[2], run(r, rsym, v, 5)[2]
        row[what] = (round(sum(x[1:]) / 4), round(sum(y[1:]) / 4))
    check("load", all(x < 1.06 * y for x, y in row.values()), {"instructions a block, RC8A and RC7A": row})
    print("PASS" if ok else "FAIL")
    return ok


if __name__ == "__main__":
    sys.exit(0 if main(*sys.argv[1:]) else 1)
