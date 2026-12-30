#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""BM1: write vendor/elekloader/examples/boot-mark-dn2/bm_art.h and mod.json, boot-mark-dn2 0.8 (0.7 with build-name's texts; 0.7: 0.5 with release 0.7.1's number; the sites checked
against the stock image): Digiwerk's own start-up animation, "scan and wave" (the owner's pick, 2026-12-03, vault
code/Digitone2/Boot screen/): a bar sweeps down and draws DIGI over WERK and a version line, a sine wave (an FM
operator's, its modulation deepening) runs under it, then a wipe clears the screen. 175 frames (the tunnel's), drawn in code by bm.c.

    venv/bin/python scripts/bm1_make_boot.py [--release 0.7.1] [--render OUT]   (--render: the frames as bm.c draws them,
                                                                               a Python model, for the mockup check)

The OS 1.12 main OS has five start-up animations (a table of {function, frames} lists at 0x4028c694, c6a4, c6b4, c6c4,
c6d4); the chooser 0x400d3eea picks the first list (the tunnel, 0x400d39ea, 175 frames) unless the stock random
generator's first draw is above 32,735, and since nothing seeds the generator (its seed function 0x4015099a has no
caller) it is the tunnel on every boot. 0.3 points that list's entry at bm_intro (its count stays 175); the step
0x400d3dc8 calls it as the tunnel: (frame, frames, the panel Bitmap). bm_intro calls the stock tunnel first, every
frame, and draws over its picture: so the boot keeps the stock timeline (the tunnel's first frame builds its table for
hundreds of millions of instructions at priority 7, during which the UI task does not start; a first draft that
replaced the tunnel freed the CPU at once, the UI task started earlier than on any stock boot, and the brick
checker's emulated boot refused it: notes/BM01 section 5). 0.2's site (the tunnel's logo blit, 0x400d3ac4) is gone:
the tunnel draws Elektron's logo into its own source again, unseen. The version line: BM_RELEASE, then the build's
4-character name from the main OS's header cache (0x4463fc2c, valid when 0x4463fc28 is 1; os-version's notes),
read, never fetched.
"""
import argparse
import json
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
sys.dont_write_bytecode = True
import ba02_bootmark as BM  # noqa: E402   (our pixel letters, 9 rows, 2-pixel strokes)

IMAGE = os.path.join(ROOT, 'ele3_out', '02_type3.unpacked.bin')
MODDIR = os.path.join(ROOT, 'vendor', 'elekloader', 'examples', 'boot-mark-dn2')
LOAD = 0x40000400
W, H = 128, 64
FRAMES = 175                                            # the tunnel's (the list's count, unchanged)
# the picture, rows from the top (bm.c draws row r at y = 63 - r: the panel's rows run up)
DIGI_ROW, WERK_ROW, LINE_ROW, WAVE_ROW, WAVE_AMP = 3, 24, 45, 56, 3
WAVE_X0, WAVE_X1 = 8, 120
SCAN_RATE, WAVE_START, WIPE_START, WIPE_RATE = 2, 34, 153, 6
# our own 3 x 5 font, rows from the top
FONT = {
    ' ': '...,...,...,...,...', '-': '...,...,###,...,...', '.': '...,...,...,...,.#.',
    '0': '###,#.#,#.#,#.#,###', '1': '.#.,##.,.#.,.#.,###', '2': '##.,..#,.#.,#..,###', '3': '##.,..#,.#.,..#,##.',
    '4': '#.#,#.#,###,..#,..#', '5': '###,#..,##.,..#,##.', '6': '.##,#..,###,#.#,###', '7': '###,..#,.#.,.#.,.#.',
    '8': '###,#.#,###,#.#,###', '9': '###,#.#,###,..#,##.',
    'A': '.#.,#.#,###,#.#,#.#', 'B': '##.,#.#,##.,#.#,##.', 'C': '.##,#..,#..,#..,.##', 'D': '##.,#.#,#.#,#.#,##.',
    'E': '###,#..,##.,#..,###', 'F': '###,#..,##.,#..,#..', 'G': '.##,#..,#.#,#.#,.##', 'H': '#.#,#.#,###,#.#,#.#',
    'I': '###,.#.,.#.,.#.,###', 'J': '..#,..#,..#,#.#,.#.', 'K': '#.#,#.#,##.,#.#,#.#', 'L': '#..,#..,#..,#..,###',
    'M': '#.#,###,###,#.#,#.#', 'N': '##.,#.#,#.#,#.#,#.#', 'O': '###,#.#,#.#,#.#,###', 'P': '##.,#.#,##.,#..,#..',
    'Q': '###,#.#,#.#,###,..#', 'R': '##.,#.#,##.,#.#,#.#', 'S': '.##,#..,.#.,..#,##.', 'T': '###,.#.,.#.,.#.,.#.',
    'U': '#.#,#.#,#.#,#.#,###', 'V': '#.#,#.#,#.#,#.#,.#.', 'W': '#.#,#.#,###,###,#.#', 'X': '#.#,#.#,.#.,#.#,#.#',
    'Y': '#.#,#.#,.#.,.#.,.#.', 'Z': '###,..#,.#.,#..,###',
}
FONT_CHARS = ''.join(sorted(FONT))
img = open(IMAGE, 'rb').read()


def need(addr, hexbytes, what):
    got = img[addr - LOAD:addr - LOAD + len(hexbytes) // 2].hex()
    if got != hexbytes:
        raise SystemExit('0x%08x: %s, expected %s (%s)' % (addr, got, hexbytes, what))


def mark():
    c = BM.blank()
    BM.centred(c, BM.word_bits('DIGI', 2), DIGI_ROW)
    BM.centred(c, BM.word_bits('WERK', 2), WERK_ROW)
    return c


def glyph(ch):
    bits = 0
    for row in FONT[ch].split(','):
        for v in row:
            bits = (bits << 1) | (v == '#')
    return bits


SIN = [int(round(127 * math.sin(2 * math.pi * i / 256))) for i in range(256)]


def cdiv(a, b):
    """C's division (toward zero)"""
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b > 0) else -q


def wave_row(x, t):
    """the wave's row at column x, frame t after WAVE_START: as bm.c computes it"""
    ph = 10 * t
    depth = 102 * min(t, 60) // 60
    m = cdiv(depth * SIN[(16 * x + 2 * ph) & 255], 127)
    c = SIN[(8 * x + ph + m) & 255]
    return WAVE_ROW + cdiv(WAVE_AMP * c + (63 if c >= 0 else -63), 127)


def model(release, name):
    """the frames bm.c draws, rows from the top (the Python model of bm_intro)"""
    m = mark()
    text = release + ('  ' + name if name else '')
    frames = []
    for k in range(FRAMES):
        c = BM.blank()
        bar = SCAN_RATE * k
        cut = (k - WIPE_START) * WIPE_RATE if k >= WIPE_START else 0
        for r in range(min(bar, H)):
            for x in range(cut, W):
                c[r][x] = m[r][x]
        x0 = (W - (4 * len(text) - 1)) // 2
        for i, ch in enumerate(text):
            g = glyph(ch)
            for r in range(5):
                for j in range(3):
                    x = x0 + 4 * i + j
                    if (g >> (14 - 3 * r - j)) & 1 and LINE_ROW + r < bar and x >= cut:
                        c[LINE_ROW + r][x] = 1
        if bar < H:
            for x in range(cut, W):
                c[bar][x] = 1
        if k >= WAVE_START:
            for x in range(max(WAVE_X0, cut), WAVE_X1):
                c[wave_row(x, k - WAVE_START)][x] = 1
        frames.append(c)
    return frames


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--release', default='0.7.1')
    ap.add_argument('--render', help='write OUT.frames (the model\'s frames, name BMEM) and stop')
    a = ap.parse_args()
    if not all(ch in FONT for ch in a.release) or len(a.release) > 8:
        raise SystemExit('--release: at most 8 of %r' % FONT_CHARS)
    if a.render:
        open(a.render + '.frames', 'wb').write(bytes(1024) + b''.join(BM.pack(f) for f in model(a.release, 'BMEM')))
        print('%s.frames: %d frames' % (a.render, FRAMES))
        return
    # the sites, checked against the stock image
    need(0x4028c694, '400d39ea000000af0000000000000000', 'the first animation list: {the tunnel, 175 frames}, {0}')
    need(0x400d3efc, '0c8000007fdf6f52', 'the chooser: cmpi.l #32735,d0; ble -> the first list')
    need(0x400d3f56, '48794028c694', 'the chooser: pea 0x4028c694 (the first list)')
    need(0x400d3e58, '487942c4c6ac5288', 'the step: pea the panel Bitmap 0x42c4c6ac; the frame counter + 1')
    need(0x400d3e60, '2f0123c842c4cad02f004e91', 'the step: frames, the counter, jsr (a1): (frame, frames, panel)')
    need(0x40113e70, '2f032f02206f000c222f0010', 'setPixel (bitmap, x, y, value): its entry')
    need(0x40115074, '4fefffe048d70cfc2c2f0028', 'the fill (bitmap, value, mask): its entry')
    need(0x40134850, '20394463fc28', 'the header cache getter: move.l 0x4463fc28,d0 (the valid flag)')
    need(0x40134862, '028044 63fc2c'.replace(' ', ''), 'the getter: and.l #0x4463fc2c (the cache)')
    need(0x400d39ea, '4fefffc448d77cfc', 'the tunnel 0x400d39ea (frame, frames, panel): its entry, bm_intro calls it')
    sites = [
        {'addr': '0x4028c694', 'stock': '400d39ea', 'op': 'ptr', 'target': 'bm_intro',
         'note': 'the first start-up animation list (the one the chooser 0x400d3eea always picks): the tunnel '
                 '0x400d39ea -> bm_intro'},
    ]
    m = mark()
    rows = [bytes(int(''.join(str(v) for v in m[y][8 * i:8 * i + 8]), 2) for i in range(16)) for y in range(H)]
    h = ['/* written by dn2-cfw\'s scripts/bm1_make_boot.py: boot-mark\'s picture, font and sine */',
         '#define BM_FRAMES %d' % FRAMES,
         '#define BM_RELEASE "%s"' % a.release]
    for k, v in (('DIGI_ROW', DIGI_ROW), ('WERK_ROW', WERK_ROW), ('LINE_ROW', LINE_ROW), ('WAVE_ROW', WAVE_ROW),
                 ('WAVE_AMP', WAVE_AMP), ('WAVE_X0', WAVE_X0), ('WAVE_X1', WAVE_X1), ('SCAN_RATE', SCAN_RATE),
                 ('WAVE_START', WAVE_START), ('WIPE_START', WIPE_START), ('WIPE_RATE', WIPE_RATE)):
        h.append('#define BM_%s %d' % (k, v))
    h.append('/* DIGI over WERK in our pixel letters at scale 2: 64 rows of 128 pixels from the top, one bit each, '
             'the left one the high bit */')
    h.append('static const u8 bm_mark[1024] __attribute__((aligned(4))) = {')
    for r in rows:
        h.append('    ' + ', '.join('0x%02x' % b for b in r) + ',')
    h.append('};')
    h.append('/* our 3 x 5 font: 15 bits a glyph, the top row first, its left pixel the high bit */')
    h.append('static const char bm_font_chars[] = "%s";' % FONT_CHARS)
    h.append('static const u16 bm_font[%d] = {' % len(FONT_CHARS))
    for i in range(0, len(FONT_CHARS), 12):
        h.append('    ' + ', '.join('0x%04x' % glyph(ch) for ch in FONT_CHARS[i:i + 12]) + ',')
    h.append('};')
    h.append('/* 127 sin(2 pi i / 256) */')
    h.append('static const s8 bm_sin[256] = {')
    for i in range(0, 256, 16):
        h.append('    ' + ', '.join('%d' % v for v in SIN[i:i + 16]) + ',')
    h.append('};')
    open(os.path.join(MODDIR, 'bm_art.h'), 'w').write('\n'.join(h) + '\n')
    old = os.path.join(MODDIR, 'bm_mark.h')
    if os.path.exists(old):
        os.remove(old)                                   # 0.2's (in the fork's git history)
    mod = {
        'id': 'boot-mark',
        'version': '0.8',
        'title': 'Digiwerk\'s own start-up animation: scan and wave',
        'category': 'Examples',
        'license': 'GPL-2.0-or-later',
        'author': 'naturarum',
        'description': 'EXPERIMENT: emulator-tested only. The start-up animation is Digiwerk\'s own, drawn in code: a '
                       'bar sweeps down and draws DIGI over WERK and a version line (the release and the build\'s '
                       '4-character name), a sine wave runs under it, its FM modulation deepening, then a wipe '
                       'clears the screen; %d frames, the tunnel\'s, at the stock pace: the stock tunnel still runs '
                       'each frame, unseen, so the boot keeps its stock timeline. The power-on '
                       'screen before it is the bootloader\'s and untouched. Our own pixel letters. 0.2 put the '
                       'DIGIWERK mark into the tunnel. For dn2-cfw.' % FRAMES,
        'device': 'digitone-mk2',
        'os': '1.12',
        'sources': ['bm.c'],
        'sites': sites,
        'resources': {'names': ['intro']},
        'weak': ['dw_build', 'dw_release'],        # build-name's
        'requires': ['core'],
    }
    with open(os.path.join(MODDIR, 'mod.json'), 'w') as f:
        json.dump(mod, f, indent=1)
        f.write('\n')
    print('%d sites, %d frames, release %s, mark %d pixels -> %s (boot-mark %s)' % (
        len(sites), FRAMES, a.release, sum(map(sum, m)), os.path.relpath(MODDIR, ROOT), mod['version']))


if __name__ == '__main__':
    main()
