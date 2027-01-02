#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""scripts/sme_bridge.py with a USB host (for a build with fast-usb-dn2: scripts/fu_build.py's FU1T): the same line protocol, and

  U           the switch that was asked for is made and the host has found the Digitone again   -> U <1: with the fast channel, 0: without>
  O <hex>     a transfer to the fast channel                                                     -> O <1: taken, 0: refused>
  H           the host clears the channel's halt                                                 -> H
  P           the cable is pulled and put back                                                   -> P

for tools/patcher/web/test_drivefast_unit.mjs.

    cd vendor/digikit && uv run python ../../scripts/fast_bridge.py [06]
"""
import fast_unit as F       # first: it names the build
import sme_bridge as B      # from here on print() goes to stderr


def main():
    F.R = B.R
    base, rigs = F.machine(), []

    class Rig(base):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            rigs.append(self)

    def lines(source):
        for line in source:
            w = line.split()
            r = rigs[0]
            if w and w[0] == 'U':
                r.pulled = False
                r.tick(302)
                r.enumerate()
                a = 'U %d' % (r.cf.rd32(F.ENTRY) == r.cf.mp['xf_entry'])
            elif w and w[0] == 'O':
                d = bytes.fromhex(w[1])
                a = 'O 1'
                for i in range(0, len(d), F.PIECE):
                    for _ in range(400):
                        if r.stalled or r.deliver(d[i:i + F.PIECE]):
                            break
                        r.run()
                    else:
                        a = 'O 0'
                    if r.stalled:
                        a = 'O 0'
                r.run()
            elif w and w[0] == 'H':
                r.clear_halt()
                a = 'H'
            elif w and w[0] == 'P':
                r.unplug()
                r.pulled = False
                r.tick(302)
                r.enumerate()
                a = 'P'
            else:
                yield line
                continue
            print(a, file=B.real_out, flush=True)

    B.R.Rig = Rig
    B.sys.stdin = lines(B.sys.stdin)
    B.main()


if __name__ == '__main__':
    main()
