#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Digiwerk's pixel identity: one icon per effect, a mark and a wordmark, in the
Digitone II screen's style (white pixels on black, 1-pixel strokes, big pixels).

Our own drawings and our own 5x7 letters (not Elektron's font). Writes, next to
this script: <name>.svg (crisp at any size, for GitHub and the patcher),
<name>.png (8x, with the small gaps between pixels of an OLED) and sheet.png.

Usage: python3 docs/identity/make_icons.py
"""
import math
import pathlib

from PIL import Image, ImageDraw

HERE = pathlib.Path(__file__).resolve().parent
FG, BG = (242, 242, 242), (0, 0, 0)
W, H = 24, 16                      # an effect icon, about a knob icon on the screen

FONT = {
    'D': ['####.', '#...#', '#...#', '#...#', '#...#', '#...#', '####.'],
    'I': ['###', '.#.', '.#.', '.#.', '.#.', '.#.', '###'],
    'G': ['.###.', '#...#', '#....', '#.###', '#...#', '#...#', '.###.'],
    'W': ['#...#', '#...#', '#...#', '#.#.#', '#.#.#', '##.##', '#...#'],
    'E': ['#####', '#....', '#....', '####.', '#....', '#....', '#####'],
    'R': ['####.', '#...#', '#...#', '####.', '#.#..', '#..#.', '#...#'],
    'K': ['#...#', '#..#.', '#.#..', '##...', '#.#..', '#..#.', '#...#'],
    'T': ['#####', '..#..', '..#..', '..#..', '..#..', '..#..', '..#..'],
    'O': ['.###.', '#...#', '#...#', '#...#', '#...#', '#...#', '.###.'],
    'F': ['#####', '#....', '#....', '####.', '#....', '#....', '#....'],
    'L': ['#....', '#....', '#....', '#....', '#....', '#....', '#####'],
    'U': ['#...#', '#...#', '#...#', '#...#', '#...#', '#...#', '.###.'],
    'X': ['#...#', '#...#', '.#.#.', '..#..', '.#.#.', '#...#', '#...#'],
    'C': ['.###.', '#...#', '#....', '#....', '#....', '#...#', '.###.'],
    'M': ['#...#', '##.##', '#.#.#', '#.#.#', '#...#', '#...#', '#...#'],
    'P': ['####.', '#...#', '#...#', '####.', '#....', '#....', '#....'],
    'A': ['.###.', '#...#', '#...#', '#####', '#...#', '#...#', '#...#'],
    'N': ['#...#', '##..#', '#.#.#', '#.#.#', '#..##', '#...#', '#...#'],
    'S': ['.####', '#....', '#....', '.###.', '....#', '....#', '####.'],
    '3': ['####.', '....#', '....#', '.###.', '....#', '....#', '####.'],
    'J': ['..###', '...#.', '...#.', '...#.', '...#.', '#..#.', '.##..'],
    'V': ['#...#', '#...#', '#...#', '#...#', '#...#', '.#.#.', '..#..'],
    ' ': ['...', '...', '...', '...', '...', '...', '...'],
}


def blank(w, h):
    return [[0] * w for _ in range(h)]


def line(g, x0, y0, x1, y1):
    """Bresenham, both ends included."""
    dx, dy = abs(x1 - x0), -abs(y1 - y0)
    sx, sy = (1 if x0 < x1 else -1), (1 if y0 < y1 else -1)
    err = dx + dy
    while True:
        if 0 <= y0 < len(g) and 0 <= x0 < len(g[0]):
            g[y0][x0] = 1
        if (x0, y0) == (x1, y1):
            return
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x0 += sx
        if e2 <= dx:
            err += dx
            y0 += sy


def rect(g, x0, y0, x1, y1, fill=False):
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            if fill or y in (y0, y1) or x in (x0, x1):
                g[y][x] = 1


def text(s):
    rows = ['' for _ in range(7)]
    for i, ch in enumerate(s):
        for r in range(7):
            rows[r] += FONT[ch][r] + ('.' if i < len(s) - 1 else '')
    return [[1 if c == '#' else 0 for c in row] for row in rows]


# --- the effects ------------------------------------------------------------

def cmp3():
    """The 3-band compressor: three gain-reduction meters hanging from the top,
    each band squeezed by a different amount."""
    g = blank(W, H)
    for x0, depth in ((1, 6), (9, 9), (17, 3)):     # LOW, MID, HIGH
        rect(g, x0, 1, x0 + 5, 14)
        rect(g, x0 + 2, 3, x0 + 3, 2 + depth, fill=True)
    return g


def flng():
    """The flanger's TIME knob: one wave whose period grows from left to right,
    phaser-like at the short end, chorus at the long end."""
    g = blank(W, H)
    p0, p1 = 5.0, 22.0

    def y_at(x):                                   # x continuous; the phase integrates 1/period
        k = math.log(p1 / p0) / (W - 1)
        ph = 2 * math.pi * (1 - math.exp(-k * x)) / (k * p0)
        return 7.5 - 6.0 * math.sin(ph)

    for x in range(W):
        a, b = y_at(max(x - 0.5, 0)), y_at(min(x + 0.5, W - 1))
        for y in range(int(round(min(a, b))), int(round(max(a, b))) + 1):
            g[y][x] = 1
    return g


def tape():
    """The tape echo: a sound and its repeats, each one quieter."""
    g = blank(W, H)
    for x0, h in ((1, 13), (6, 10), (11, 7), (16, 5), (21, 3)):
        rect(g, x0, 14 - h + 1, x0 + 1, 14, fill=True)
    line(g, 0, 15, W - 1, 15)
    return g


def spng():
    """The spring reverb: a spring held between two posts."""
    g = blank(W, H)
    rect(g, 0, 3, 1, 12, fill=True)
    rect(g, 22, 3, 23, 12, fill=True)
    pts = [(2, 8), (3, 5)] + [(x, 11 if i % 2 == 0 else 5) for i, x in enumerate(range(6, 20, 3))] + [(20, 8), (21, 8)]
    for (xa, ya), (xb, yb) in zip(pts, pts[1:]):
        line(g, xa, ya, xb, yb)
    return g


def djvu():
    """The Deja vu LFO: a stepped random pattern, then the same pattern again (a loop that remembers);
    the ticks above and below mark the loop point."""
    g = blank(W, H)
    steps = (11, 4, 13, 7)                          # the four held values (rows from the top)
    prev = None
    for copy in (0, 1):
        for i, y in enumerate(steps):
            x0 = copy * 12 + i * 3
            line(g, x0, y, x0 + 2, y)
            if prev is not None:
                line(g, x0, prev, x0, y)
            prev = y
    for y in (0, 1, 14, 15):
        g[y][12] = 1
    return g


def mrb():
    """MRB, the morphing reverb: one tail whose character morphs from left to right, square (room) to sine
    (hall) to zigzag (spring), dying away."""
    g = blank(W, H)

    def y_at(x):
        a = 6.5 * math.exp(-x / 26.0)
        ph = (x % 8) / 8.0
        if x < 8:
            v = 1.0 if ph < 0.5 else -1.0
        elif x < 16:
            v = math.sin(2 * math.pi * ph)
        else:
            v = 1 - 4 * abs(ph - 0.25) if ph < 0.75 else 4 * (ph - 0.75) - 1
        return int(round(7.5 - a * v))

    prev = None
    for x in range(W):
        y = y_at(x)
        if prev is not None:
            line(g, x, prev, x, y)
        g[y][x] = 1
        prev = y
    return g


def sprd():
    """The stereo filter's SPRD: two filter peaks, left and right, drifting apart (as its knob draws them)."""
    g = blank(W, H)
    for p in (8.5, 14.5):
        prev = None
        for x in range(W):
            y = int(round(14 - 12 * math.exp(-((x - p) / 2.4) ** 2)))
            if prev is not None:
                line(g, x - 1, prev, x, y)
            prev = y
    return g


def wow():
    """WOW on Elektron's delay: repeats, each quieter, under a slow wobble of pitch."""
    g = blank(W, H)
    prev = None
    for x in range(W):
        y = int(round(3 - 2.4 * math.sin(2 * math.pi * x / 16.0)))
        if prev is not None:
            line(g, x - 1, prev, x, y)
        prev = y
    for x0, h in ((1, 7), (7, 5), (13, 4), (19, 2)):
        rect(g, x0, 15 - h, x0 + 3, 15, fill=True)
    return g


def arp():
    """The arp's new modes: a run of notes going up, then the same notes shuffled."""
    g = blank(W, H)
    for i, y in enumerate((13, 10, 7, 4, 10, 4, 13, 7)):
        line(g, i * 3, y, i * 3 + 1, y)
        line(g, i * 3, y + 1, i * 3 + 1, y + 1)
    return g


def usb():
    """Multitrack USB audio: the tracks as lanes, each with its own regions, as a recording shows them."""
    g = blank(W, H)
    lanes = ((0, (0, 9), (12, 23)), (3, (2, 17),), (6, (0, 5), (8, 13), (16, 21)), (9, (4, 23),),
             (12, (0, 11), (14, 19)), (15, (6, 23),))
    for lane in lanes:
        y = lane[0]
        for x0, x1 in lane[1:]:
            line(g, x0, y, x1, y)
            if y + 1 < H:
                line(g, x0, y + 1, x1, y + 1)
    return g


def smpl():
    """SAMPLER's page: a waveform about its centre line, between the start and the end."""
    g = blank(W, H)
    env = [7, 6, 7, 5, 6, 4, 5, 3, 4, 3, 2, 3, 2, 1, 2, 1, 1, 0]
    for i, e in enumerate(env):
        line(g, 3 + i, 8 - e, 3 + i, 8 + min(e, 7))
    for x in (0, W - 1):
        for y in range(1, H, 2):
            g[y][x] = 1
    line(g, 21, 8, W - 1, 8)
    return g


def mult():
    """MULTI: recordings over the keys, soft and hard; two of them sound."""
    g = blank(W, H)
    for c in range(4):
        for r in range(2):
            x, y, on = 6 * c, 5 * r, (c, r) in ((1, 0), (2, 1))
            for i in range(5):
                for j in range(4):
                    if on or i in (0, 4) or j in (0, 3):
                        g[y + j][x + i] = 1
    for k in range(8):
        for y in range(11, 16):
            g[y][3 * k] = g[y][3 * k + 1] = 1
    return g


def odrv():
    """FOLD: one round of a sine whose tops fold back."""
    g = blank(W, H)
    pts = [(0, 8), (3, 1), (6, 6), (9, 1), (12, 8), (15, 14), (18, 9), (21, 14), (23, 9)]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        line(g, x0, y0, x1, y1)
    return g


def mark():
    """Digiwerk's mark: a cog ("werk") with a pixel in its hub."""
    n, g = 16, blank(16, 16)
    c = (n - 1) / 2
    for y in range(n):
        for x in range(n):
            r, a = math.hypot(x - c, y - c), math.atan2(y - c, x - c)
            outer = 7.6 if math.cos(8 * a) > 0.25 else 5.9
            if 2.9 < r <= outer:
                g[y][x] = 1
    g[7][7] = g[7][8] = g[8][7] = g[8][8] = 1
    return g


ICONS = {'cmp3': cmp3, 'flng': flng, 'tape': tape, 'spng': spng, 'djvu': djvu, 'mark': mark,
         'mrb': mrb, 'sprd': sprd, 'wow': wow, 'arp': arp, 'usb': usb, 'smpl': smpl, 'odrv': odrv, 'mult': mult}
LABELS = {'cmp3': '3-band compressor', 'flng': 'flanger: phaser to chorus', 'tape': 'tape echo',
          'spng': 'spring reverb', 'djvu': 'Deja vu LFO', 'mark': 'Digiwerk', 'mrb': 'MRB, the multi-reverb',
          'sprd': 'the stereo filter\'s SPRD', 'wow': 'WOW on the delay', 'arp': 'arp modes', 'usb': 'multitrack USB',
          'smpl': 'SAMPLER', 'odrv': 'the track overdrive: TUBE and FOLD',
          'mult': 'MULTI'}


# --- output -----------------------------------------------------------------

def svg(g, px=1):
    h, w = len(g), len(g[0])
    rects = ''.join('<rect x="%d" y="%d" width="1" height="1"/>' % (x, y)
                    for y in range(h) for x in range(w) if g[y][x])
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="-1 -1 %d %d" width="%d" height="%d" '
            'shape-rendering="crispEdges"><rect x="-1" y="-1" width="%d" height="%d" fill="#000"/>'
            '<g fill="#f2f2f2">%s</g></svg>\n') % (w + 2, h + 2, (w + 2) * 8, (h + 2) * 8, w + 2, h + 2, rects)


def paint(img, g, ox, oy, s, gap):
    d = ImageDraw.Draw(img)
    for y, row in enumerate(g):
        for x, on in enumerate(row):
            if on:
                d.rectangle([ox + x * s, oy + y * s, ox + x * s + s - 1 - gap, oy + y * s + s - 1 - gap], fill=FG)


def png(g, s=8, gap=1, pad=1):
    h, w = len(g), len(g[0])
    img = Image.new('RGB', ((w + 2 * pad) * s, (h + 2 * pad) * s), BG)
    paint(img, g, pad * s, pad * s, s, gap)
    return img


def sheet(grids):
    s, gap, cell_w, cell_h = 8, 1, 34 * 8, 32 * 8
    names = ['cmp3', 'flng', 'tape', 'spng', 'djvu']
    img = Image.new('RGB', (len(names) * cell_w, cell_h + 26 * 8), BG)
    word = text('DIGIWERK')
    paint(img, grids['mark'], 4 * s, 4 * s, s, gap)
    paint(img, word, 24 * s, 8 * s, s, gap)
    for i, n in enumerate(names):
        ox = i * cell_w + (cell_w - W * s) // 2
        paint(img, grids[n], ox, 26 * s, s, gap)
        lab = text(n.upper())
        paint(img, lab, i * cell_w + (cell_w - len(lab[0]) * 4) // 2, 46 * s, 4, 0)
    return img


def main():
    grids = {n: f() for n, f in ICONS.items()}
    for n, g in grids.items():
        (HERE / (n + '.svg')).write_text(svg(g))
        png(g).save(HERE / (n + '.png'))
    (HERE / 'wordmark.svg').write_text(svg(text('DIGIWERK')))
    png(text('DIGIWERK')).save(HERE / 'wordmark.png')
    sheet(grids).save(HERE / 'sheet.png')
    for n, g in grids.items():
        print(n, LABELS[n])
        print('\n'.join(''.join('#' if v else '.' for v in row) for row in g))


if __name__ == '__main__':
    main()
