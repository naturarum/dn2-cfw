#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The screensaver mod's sine table and its rounds, written to vendor/elekloader/examples/screensaver-dn2/ss_art.h from
the numbers of notes/SCR1-screensaver-study.md section 4 (the preview the owner chose, out/SCR1/wavefold.js).

    python3 scripts/ss1_art.py
"""
import math
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ONE = 4096
# a round each: the most gain (1/16), the bias at that gain (1/16; 0: even), waves on the screen (1/16)
ROUNDS = [(72, 0, 24), (60, 14, 24), (84, 0, 16), (60, -14, 24), (52, 8, 40), (96, 0, 24), (68, -20, 16)]


def sine():
    return [int(math.floor(ONE * math.sin(2 * math.pi * i / 256) + 0.5)) for i in range(256)]     # JavaScript's Math.round


def main():
    h = ['/* written by dn2-cfw\'s scripts/ss1_art.py */', '#define SS_ONE %d' % ONE, '#define SS_ROUNDS %d' % len(ROUNDS),
         'static const s8 ss_round[SS_ROUNDS][3] = {%s};' % ', '.join('{%d, %d, %d}' % r for r in ROUNDS),
         'static const s16 ss_sin[256] = {']
    s = sine()
    h += ['    ' + ' '.join('%d,' % v for v in s[i:i + 12]) for i in range(0, 256, 12)] + ['};', '']
    open(os.path.join(ROOT, 'vendor/elekloader/examples/screensaver-dn2/ss_art.h'), 'w').write('\n'.join(h))


if __name__ == '__main__':
    main()
