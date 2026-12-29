#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""tidy_out.py - clear what the tools can make again out of out/, after a release or when the folder has grown.

    python3 scripts/tidy_out.py                      # only lists it
    python3 scripts/tidy_out.py --trash              # moves it to the Trash (macOS), as one folder laid out like the project
    python3 scripts/tidy_out.py --to DIR             # moves it to DIR instead
    ... --keep SM12,TT01                             # more folders of out/ to leave alone

It takes four kinds of file: the emulators' saved states and disk images, the sound-engine simulator's start states,
unpacked copies of builds, and compiled files or downloaded libraries. It never takes a build (.syx), a note, a log, a
picture or a sound: sounds can be recordings, so they are only counted. Left alone as well: the folders named in
out/tidy-keep.txt (one a line, git-ignored like all of out/), everything changed in the last --days days, and
folders that are write-protected. A build taken here needs its boot in the emulator again (scripts/pack-emu.sh NAME
ladder) before its screens can be walked. Afterwards, build the current names again and compare their sha256.
"""
import argparse
import collections
import os
import re
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ALWAYS = {'T1.1', 'T2.4a', 'device-tests', 'backup', 'release', 'firmware', 'patcher'}     # stock's states, hand-overs
CACHES = ('target', '.venv', 'node_modules')
KINDS = {'state': 'emulator states and disk images', 'start': "the simulator's start states",
         'copy': 'unpacked copies of builds', 'cache': 'compiled files and libraries'}


def kind(p):
    d = p.split('/')
    f = d[-1]
    if any(x in CACHES for x in d[2:-1]):
        return 'cache'
    if d[1:3] == ['T3.6', 'state']:
        return None if f.startswith('dn2-fxinit.') else 'start'
    if f.endswith(('.snap', '.snap.dsp', '.snap.card')) or f in ('sectors.bin', 'cold-idle.dsp') \
            or re.match(r'digi-audio-.*-image\.bin$', f):
        return 'state'
    if re.match(r'section_\d+_.*\.bin$', f) and ('emu' in d or 'sections' in d):
        return 'copy'
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--trash', action='store_true')
    ap.add_argument('--to')
    ap.add_argument('--keep', default='')
    ap.add_argument('--days', type=float, default=7)
    ap.add_argument('--root', default=ROOT, help='the project folder (for trying it out)')
    a = ap.parse_args()
    os.chdir(a.root)
    keep = ALWAYS | {x for x in a.keep.split(',') if x}
    if os.path.exists('out/tidy-keep.txt'):
        with open('out/tidy-keep.txt') as f:
            keep |= {x.split('#')[0].strip() for x in f} - {''}
    old = time.time() - a.days * 86400
    take, size, by, sounds = [], collections.Counter(), collections.defaultdict(collections.Counter), 0
    for dp, dn, fn in os.walk('out'):
        if dp == 'out':
            dn[:] = [x for x in dn if x not in keep]
        for f in fn:
            p = os.path.join(dp, f)
            if os.path.islink(p):
                continue
            st = os.stat(p)
            if f.endswith(('.wav', '.f32', '.aiff')):
                sounds += st.st_blocks * 512
                continue
            k = kind(p)
            if not k or st.st_mtime > old or not os.access(dp, os.W_OK):
                continue
            take.append(p)
            size[k] += st.st_blocks * 512
            by[k][p.split('/')[1]] += st.st_blocks * 512
    for k, s in size.most_common():
        print('%6.0f MB  %s: %s' % (s / 1e6, KINDS[k], ', '.join('%s %.0f' % (t, v / 1e6) for t, v in by[k].most_common(8))))
    print('%6.0f MB  in all, %d files. Sounds, never taken here: %.0f MB' % (sum(size.values()) / 1e6, len(take), sounds / 1e6))
    if not take or not (a.trash or a.to):
        return 0
    name = 'Digiwerk-tidied-' + time.strftime('%Y-%m-%d-%H%M%S')
    dst = os.path.join(os.path.abspath(a.to) if a.to else os.path.dirname(os.getcwd()), name)
    os.makedirs(dst)
    if os.stat(dst).st_dev != os.stat('out').st_dev:
        os.rmdir(dst)
        sys.exit('that folder is on another disk: nothing moved')
    for p in take:
        t = os.path.join(dst, p)
        os.makedirs(os.path.dirname(t), exist_ok=True)
        os.rename(p, t)
    if a.trash and not a.to:
        subprocess.run(['/usr/bin/trash', dst], check=True)
        print('moved to the Trash as', name)
    else:
        print('moved to', dst)
    return 0


if __name__ == '__main__':
    sys.exit(main())
