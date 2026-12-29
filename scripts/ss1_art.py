#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The screensaver mod's sine table, its rounds and the wordmark, written to vendor/elekloader/examples/screensaver-dn2/ss_art.h: the
numbers of notes/SCR1-screensaver-study.md section 4 (the preview the owner chose, out/SCR1/wavefold.js), and since 0.2 DIGIWERK from
docs/identity/wordmark.svg (section 6; the film the owner chose, out/SCR1/brand_model.py, b).

    python3 scripts/ss1_art.py
"""
import math
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ONE = 4096
# a round each: the most gain (1/16), the bias at that gain (1/16; 0: even), waves on the screen (1/16)
ROUNDS = [(72, 0, 24), (60, 14, 24), (84, 0, 16), (60, -14, 24), (52, 8, 40), (96, 0, 24), (68, -20, 16)]


def sine():
    return [int(math.floor(ONE * math.sin(2 * math.pi * i / 256) + 0.5)) for i in range(256)]     # JavaScript's Math.round


# the calm of each round: where the wordmark stands, from the middle (x) and from its row (y); above and below the wave by turns
PLACES = [(0, 0), (-13, 2), (11, -2), (-7, 1), (15, -1), (-16, 3), (6, -3)]


def word():
    """DIGIWERK as 43 columns of 7 bits, bit 0 the top row, from the pixels of docs/identity/wordmark.svg"""
    svg = open(os.path.join(ROOT, 'docs/identity/wordmark.svg')).read()
    cells = [(int(x), int(y)) for x, y in re.findall(r'<rect x="(\d+)" y="(\d+)" width="1" height="1"/>', svg)]
    cols = [0] * (max(x for x, _ in cells) + 1)
    for x, y in cells:
        cols[x] |= 1 << y
    return cols


FRAMES, FOLDING, REST = 81000, 330, 170             # 45 minutes; a round folds, then rests
LEN = FOLDING + REST


def picture(f, SIN=sine(), WORD=word()):
    """frame f of the 45 minutes (30 a second), as the Digitone draws it (scripts/ss2_check.py compares them): 64 rows of 128, row 0 on top"""
    def cos1(p):
        return (ONE - SIN[(p + 64) & 255]) >> 1

    def soft(n, a, z):
        return 0 if n <= a else ONE if n >= z else cos1((n - a) * 128 // (z - a))
    b = [[0] * 128 for _ in range(64)]
    if f >= FRAMES:
        return b
    k, n = divmod(f, LEN)
    a, c = ROUNDS[k % len(ROUNDS)], ROUNDS[(k + 1) % len(ROUNDS)]
    env = cos1(n * 256 // FOLDING) if n < FOLDING else 0
    gain, bias, step, calm = ONE + ((a[0] - 16) * env >> 4), a[1] * env >> 4, a[2] * 256, 0
    q = n - FOLDING
    if q >= 0:
        calm = min(soft(q, 0, 36), ONE - soft(q, REST - 36, REST))
        step += (c[2] - a[2]) * 256 * soft(q, 0, REST) >> 12
    amp = min(26 * 256, f * 128, (FRAMES - 1 - f) * 128)
    if amp > 9 * 256:
        amp -= (amp - 9 * 256) * calm >> 12
    mid, last = 32 * 256, -1
    mid += ((17 if k & 1 else 46) * 256 - mid) * calm >> 12
    mid += SIN[(f >> 4) & 255] * 3 >> 4
    for i in range(256):
        v = (gain * SIN[(((i - 128) * step >> 12) + f) & 255] >> 12) + bias
        t = (v + ONE) % (4 * ONE)
        y = (4 * ONE - t if t > 2 * ONE else t) - ONE
        row = max(0, min(63, (mid - (amp * y >> 12)) >> 8))
        lo = min(row, last + 1 if last < row else row) if last >= 0 else row
        hi = max(row, last - 1 if last > row else row) if last >= 0 else row
        for r in range(lo, hi + 1):
            b[r][i >> 1] = 1
        last = row
    if q >= 0:
        much = min(soft(q, 30, 58), ONE - soft(q, REST - 46, REST - 18)) * 128 >> 12
        dx, dy = PLACES[k % len(ROUNDS)]
        for y in range(14):
            for x in range(86):
                if WORD[x >> 1] >> (y >> 1) & 1 and (x * 113 + y * 59 + x * y * 7) * 37 & 127 < much:
                    b[(39 if k & 1 else 11) + dy + y][21 + dx + x] = 1
    return b


def main():
    h = ['/* written by dn2-cfw\'s scripts/ss1_art.py */', '#define SS_ONE %d' % ONE, '#define SS_ROUNDS %d' % len(ROUNDS),
         'static const s8 ss_round[SS_ROUNDS][3] = {%s};' % ', '.join('{%d, %d, %d}' % r for r in ROUNDS),
         'static const s16 ss_sin[256] = {']
    w = word()
    h[3:3] = ['#define SS_WORD %d' % len(w)]
    h[5:5] = ['static const s8 ss_place[SS_ROUNDS][2] = {%s};' % ', '.join('{%d, %d}' % r for r in PLACES),
              'static const unsigned char ss_word[SS_WORD] = {%s};' % ', '.join('%d' % v for v in w)]
    s = sine()
    h += ['    ' + ' '.join('%d,' % v for v in s[i:i + 12]) for i in range(0, 256, 12)] + ['};', '']
    open(os.path.join(ROOT, 'vendor/elekloader/examples/screensaver-dn2/ss_art.h'), 'w').write('\n'.join(h))


if __name__ == '__main__':
    main()
