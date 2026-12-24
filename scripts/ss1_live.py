#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The live screensaver walk (scripts/ss1-saver.script on NAME's booted machine): each picture against the model, i.e. which
frame of the 45 minutes it is, if any (scripts/ss1_check.py's model; the frames of a walk must go up, 30 a second).

The walk itself:  scripts/pack-emu.sh NAME run t19_live scripts/ss1-saver.script --poke COUNT=0000693c,STATE=00000001
with COUNT = the Brain object + 0xe4 and STATE = + 0xe8; the object's address is at 0x44648900 (DW07: 0x446715f0).

    python3 scripts/ss1_live.py [NAME]
"""
import glob
import os
import sys

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
sys.dont_write_bytecode = True
import ss1_art as A  # noqa: E402

src = open(os.path.join(ROOT, 'scripts', 'ss1_check.py')).read()
ns = dict(A=A)
exec('ONE, SIN, ROUNDS = A.ONE, A.sine(), A.ROUNDS\nFRAMES, FOLDING, REST = 81000, 330, 60\nLEN = FOLDING + REST\n'
     + src[src.index('def cos1'):src.index('def main')], ns)


def px(p):
    im = Image.open(p).convert('L')
    k = im.size[0] // 128
    return [[int(im.getpixel((x * k + k // 2, y * k + k // 2)) > 127) for x in range(128)] for y in range(64)]


def main():
    name = sys.argv[1] if len(sys.argv) > 1 else 'DW07'
    frames = [ns['model'](f) for f in range(0, 900)]
    last, ok, seen = 0, True, 0
    for p in sorted(glob.glob(os.path.join(ROOT, 'out', name, 'emu', 'ss1-saver', '*.png'))):
        if '.leds.' in p:
            continue
        seen += 1
        g = px(p)
        lit = sum(map(sum, g))
        f = [i for i in range(max(1, last), 900) if frames[i] == g]
        saver = any(s in p for s in ('01-', '02-', '03-', '04-', '05-', '06-'))
        good = bool(f) if saver else not f and lit > 300
        ok = ok and good
        last = f[0] if f else last
        print('%s %-16s lit %4d  %s' % ('ok  ' if good else 'FAIL', os.path.basename(p)[:-4], lit,
                                        'the saver\'s frame %d' % f[0] if f else 'not a saver picture'))
    ok = ok and seen == 9                                # the script takes nine
    print('%s: %d pictures' % ('PASS' if ok else 'FAIL', seen))
    return ok


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
