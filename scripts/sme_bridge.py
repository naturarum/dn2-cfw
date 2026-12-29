#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""sample-store 1.1's real code (scripts/sme_rig.py) behind a line protocol, so the web library's own code can be run against the unit's
instead of its stand-in. A line in, a line out:

  M <hex>     a SysEx message from USB, then a few frames       -> R <hex of the answer> or R -
  T <n>       n frames                                          -> T
  X           look inside                                       -> X <json: library, folders, slots, and for every loaded slot whether the DSP
                                                                   holds what the +Drive does>
  BOOT        power off and on (the +Drive kept, a fresh DSP)   -> B
  FAIL <0|1>  the +Drive refuses                                -> F
  NEW         the OS makes a new project                        -> N
  SAVE, LOAD  the OS saves the project; loads the saved one     -> S, L
  Q           quit

    cd vendor/digikit && uv run python ../../scripts/sme_bridge.py [06]        06: the +Drive has a library of 0.6 with three samples
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
real_out, sys.stdout = sys.stdout, sys.stderr       # the rig prints; the protocol has stdout to itself
import sme_rig as R  # noqa: E402
import sme_unit as T  # noqa: E402

T.R = R


def main():
    card = {}
    if '06' in sys.argv:
        A, B = R.pattern(9000, 1), R.pattern(5001, 2)
        card = R.cat06({1: (A, 0x10000, 1.0, 'KICK'), 3: (B, 0x10000 + R.ext(len(A)), 0.5, 'SNARE'), 64: (R.pattern(7000, 3), 0x18000000, 1.0, 'FAR')})
    r = R.Rig(card=card, dsp=R.FastDsp())
    r.boot()
    r.up()
    p, saved = T.Proj(r), None
    for line in sys.stdin:
        w = line.split()
        if not w:
            continue
        a = '?'
        if w[0] == 'M':
            m = bytes.fromhex(w[1])
            r.uc.mem_write(R.U.SCR, m)
            r.cf.sent.clear()
            r.cf.call('smps_sysex', R.U.SCR, len(m), 2)
            a = 'R ' + (r.cf.sent[-1][0].hex() if r.cf.sent else '-')
            r.run(6)
        elif w[0] == 'T':
            r.run(int(w[1]))
            a = 'T'
        elif w[0] == 'X':
            lib, folders, slots = r.tables()
            held = {}
            for n, (num, st) in slots.items():
                if st == 'loaded':
                    off, fr, _ = r.dir(n)
                    held[n] = fr == lib[num]['frames'] and r.dsp.read(off, 2 * fr) == R.on_card(r.cf.card, lib[num]['sector'], R.ext(fr) // 512)[:2 * fr]
            a = 'X ' + json.dumps(dict(library=lib, folders=folders, slots=slots, held=held, state=r.state()))
        elif w[0] == 'BOOT':
            r.dsp = R.FastDsp()
            r.boot()
            r.up()
            a = 'B'
        elif w[0] == 'FAIL':
            r.cf.card_fail = w[1] == '1'
            a = 'F'
        elif w[0] == 'NEW':
            r.cf.call('smps_project_new')
            r.project(-1, b'NEW PROJECT')
            r.settle()
            a = 'N'
        elif w[0] == 'SAVE':
            p.load(T.make_stored({(0, 0): (5, 0x0100)}))
            saved = p.save()
            r.project(2, b'SAVED ONE')
            a = 'S'
        elif w[0] == 'LOAD':
            p.load(saved)
            p.unpack()
            r.project(2, b'SAVED ONE')
            r.settle()
            a = 'L'
        elif w[0] == 'Q':
            break
        print(a, file=real_out, flush=True)


if __name__ == '__main__':
    main()
