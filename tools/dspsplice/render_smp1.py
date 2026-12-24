# SPDX-License-Identifier: GPL-2.0-or-later
"""SMP1 step 1: a WAV of the SAMPLE machine in sharcvm (SM1A), and what a voice costs.

The chord dump of verify_sfp1.py with its 13 FM voices' levels set to 0, voice slots 13-15 set to type 5, a pool with
one generated sample (a plucked tone, 0.5 s), and a short phrase triggered through the frame. The main output goes to
out/SM1A/sample-voice-demo.wav (48 kHz, 24-bit, not normalised). The cost: instructions between the stub's entry and
its hand-back, a block, with 0, 1 and 3 voices playing.
usage: render_smp1.py [SM1A]
"""
import math
import struct
import sys
import wave
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
import verify_smp1 as S  # noqa: E402


def pluck():
    out = []
    for i in range(24000):
        t = i / 48000
        x = sum(math.sin(2 * math.pi * 261.63 * h * t) * math.exp(-t * (4 + 3 * h)) / h for h in (1, 2, 3, 4, 5))
        out.append(int(round(max(-1.0, min(1.0, 0.45 * x)) * 30000)))
    return out


def main():
    name = sys.argv[1] if len(sys.argv) > 1 else "SM1A"
    d, info = S.make(name)
    sym = {k: int(v, 16) for k, v in info["symbols"].items()}
    d.vm.write(S.POOL, S.pool_bytes([(pluck(), 1.0)]))
    for v in range(13):
        struct.pack_into("<H", d.frame, 0x74 + 2 * v, 0)
    # (block, slot, note): 1,500 blocks a second
    phrase = [(0, 13, 60), (300, 14, 64), (600, 15, 67), (900, 13, 72), (1200, 13, 60), (1200, 14, 64), (1200, 15, 67)]
    nb = 2400
    L, R, cost = [], [], {}
    mark = {}
    for b in range(nb):
        now = [(v, n) for bb, v, n in phrase if bb == b]
        for v in (13, 14, 15):
            hit = [n for vv, n in now if vv == v]
            S.set_voice(d.frame, v, note=hit[0] if hit else None, trig=bool(hit))
        l, r, _ = S.block_probed(d, [(sym["smph_entry"], lambda: mark.update(a=d.vm.icount)),
                                     (sym["smp_resume"], lambda: mark.update(b=d.vm.icount))])
        playing = sum(d.vm.rd32(S.SLOT_AT + 16 + 24 * v) for v in (13, 14, 15))
        cost.setdefault(playing, []).append(mark["b"] - mark["a"])
        L += l
        R += r
    out = ROOT / f"out/{name}/sample-voice-demo.wav"
    with wave.open(str(out), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(3)
        w.setframerate(48000)
        fr = bytearray()
        for a, b in zip(L, R):
            for x in (a, b):
                fr += int(max(-1.0, min(1.0, x)) * 8388607).to_bytes(3, "little", signed=True)
        w.writeframes(bytes(fr))
    peak = max(max(abs(x) for x in L), max(abs(x) for x in R))
    print(f"{out}: {len(L) / 48000:.2f} s, peak {peak:.4f}, rms {S.P.rms(L):.4f}")
    for k in sorted(cost):
        c = cost[k]
        print(f"  {k} voices playing at the block's end: {len(c)} blocks, instructions in our code mean {sum(c) / len(c):.0f}, worst {max(c)}")


if __name__ == "__main__":
    main()
