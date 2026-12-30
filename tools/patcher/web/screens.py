#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""screens.py: the web patcher's screens (tools/patcher/web, 0.4): the Digitone's panel as the emulator drew it, for the
page's feature tour, and the start-up animation with the build's name.

    python3 tools/patcher/web/screens.py [--from BUILD] [--demo BUILDW]      -> out/patcher/web-screens/screens.json

The build is release.json's ("build"). Its screens come from emulator runs of the key scripts (scripts/RUN.script) on a
build whose main OS is the release build's byte for byte; the emulator runs no DSP, so only the main OS matters:
  --from   (the build itself) out/NAME/emu/RUN/, each made by `CLOCK= scripts/hot_walk.sh NAME RUN` on a machine that
           scripts/sme_boot.py booted; os-update, the screens of an update, by test_osupdate_unit.mjs NAME --screens;
  --demo   (the build's name and a W) the runs that show samples and multi-samples: the same build booted with
           scripts/web_card.py's +Drive, walked with WALKER=web_walk, which answers for the sound engine what a unit
           with those sounds loaded would.
It refuses when the main OS images differ (out/NAME/NAME.main.bin). Each PNG (768 x 384, 6 x 6 per panel pixel, as
emu.panel decodes the panel) becomes 128 x 64 bits, rows from the top, the left pixel the high bit, base64; with it the
header text last drawn before the capture (t63b.json's drawn texts: it can lag the picture by a knob step, so the page
reads only which page or knob it is). Two things are drawn from their models, which their checks compare with the built
code picture for picture: the start-up animation (scripts/bm1_make_boot.py, notes/BM01 section 6) with release.json's
version and the build's name, and the screensaver (scripts/ss1_art.py; scripts/ss2_check.py).
"""
import argparse
import base64
import hashlib
import json
import os
import sys

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
sys.dont_write_bytecode = True
import bm1_make_boot as BOOT  # noqa: E402
import ss1_art as SAVER  # noqa: E402

RUNS = ['web-reverb', 'web-comp', 'web-flanger', 'web-wow', 'sf2-glyph', 'web-arp', 'pt1-ui', 'ba05-midi', 'dj01-lfo',
        'um03-usb', 'vt1-ui', 'vt1-ui2', 'vt1-ui3', 'web-drive', 'os-update']
DEMO = ['web-multi', 'web-sampler7']
# the screensaver's frames, 30 a second: it opens, folds for eleven seconds, rests for five and a half
FILM = {'opening': 18, 'sine': 62, 'fold1': 96, 'fold2': 122, 'fold3': 148, 'fold4': 176, 'fold5': 206, 'calm': 352, 'name': 420}
W, H, CELL = 128, 64, 6


def sha(path):
    return hashlib.sha256(open(path, 'rb').read()).hexdigest()


def bits(rows):
    """rows of 0/1 from the top -> base64 of 1024 bytes, the left pixel the high bit"""
    out = bytearray()
    for r in rows:
        for i in range(0, W, 8):
            out.append(int(''.join('1' if v else '0' for v in r[i:i + 8]), 2))
    return base64.b64encode(bytes(out)).decode()


def panel(png):
    im = Image.open(png).convert('L')
    if im.size != (W * CELL, H * CELL):
        raise SystemExit('%s: %s, not %dx%d' % (png, im.size, W * CELL, H * CELL))
    px = im.load()
    return [[1 if px[x * CELL + CELL // 2, y * CELL + CELL // 2] > 127 else 0 for x in range(W)] for y in range(H)]


def header(texts):
    """the screen's top line: the last text drawn in it right of the pattern box (the page name, or NAME=VALUE)"""
    top = [t[3] for t in texts if t[2] >= 50 and 14 <= t[1] <= 30]
    return top[-1] if top else ''


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--from', dest='src')
    ap.add_argument('--demo')
    ap.add_argument('--out', default=os.path.join(ROOT, 'out', 'patcher', 'web-screens', 'screens.json'))
    a = ap.parse_args()
    rel = json.load(open(os.path.join(HERE, 'release.json')))
    build, version = rel['build'], rel['version']
    a.src, a.demo = a.src or build, a.demo or build + 'W'
    mine = os.path.join(ROOT, 'out', build, build + '.main.bin')
    for n in (a.src, a.demo):
        if sha(mine) != sha(os.path.join(ROOT, 'out', n, n + '.main.bin')):
            raise SystemExit('%s\'s main OS is not %s\'s: run the key scripts on %s' % (build, n, build))
    screens = {'saver/' + n: {'b': bits(SAVER.picture(f)), 't': ''} for n, f in FILM.items()}
    for run in RUNS + DEMO:
        d = os.path.join(ROOT, 'out', a.demo if run in DEMO else a.src, 'emu', run)
        tf = os.path.join(d, 't63b.json')
        texts = json.load(open(tf)) if os.path.exists(tf) else {}
        names = sorted(f[:-4] for f in os.listdir(d) if f.endswith('.png') and not f.endswith('.leds.png'))
        if not names:
            raise SystemExit('%s: no screens' % d)
        for n in names:
            screens['%s/%s' % (run, n)] = {'b': bits(panel(os.path.join(d, n + '.png'))),
                                           't': header((texts.get(n) or {}).get('texts', []))}
    release = version[:-2] if version.endswith('.0') else version       # the line shows "0.7" or "0.7.1", as BM_RELEASE
    frames = BOOT.model(release, build)
    doc = {'build': build, 'version': version, 'source': a.src, 'main_sha256': sha(mine),
           'screens': screens, 'boot': {'release': release, 'name': build, 'frames': [bits(f) for f in frames]}}
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, 'w') as f:
        json.dump(doc, f, separators=(',', ':'))
    print('%s: %d screens from %s (%d runs, main OS %s... = %s\'s), the start-up animation (%d frames, "%s  %s")'
          % (os.path.relpath(a.out, ROOT), len(screens), a.src, len(RUNS + DEMO), doc['main_sha256'][:12], build,
             len(frames), release, build))


if __name__ == '__main__':
    main()
