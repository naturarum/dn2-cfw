#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""SM10 in the emulator with samples in its library and voices playing: the --poke list for scripts/t19_live.py (the
emulated +Drive is empty and no DSP runs), then a script through scripts/pack-emu.sh, or, with --on NAME, on NAME's
warm machine with SM10's code patched in (quick; rows' step settings stay NAME's).

    python3 scripts/sm10_walk.py SCRIPT [--on SM09 [--trace ADDR,...]] [--build SM10]
"""
import json
import math
import os
import struct
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
a = sys.argv[1:]


def opt(k, dflt):
    return a.pop(a.index(k) + 1) if k in a else dflt


on, name, trace = opt('--on', None), opt('--build', 'SM10'), opt('--trace', None)
script = os.path.abspath([x for x in a if not x.startswith('--')][0])
m = json.load(open(os.path.join(ROOT, 'out', name, 'build', name + '-main.syx.map.json')))
lib = int(m['lib'], 16)
NAMES = ['KICK 808ISH', 'SNARE TIGHT', 'HAT CLOSED', 'HAT OPEN', 'BASS SAW A', '', 'PAD AMAJ', 'MAMMOTH KICK', 'CHIRP', '', 'VOX OOH', 'RIM']
pokes = [(0x46800000, struct.pack('>4H', 0x5744, 0x3253, 64, 0))]
bits = 0
for i, nm in enumerate(NAMES):
    if not nm:
        continue
    bits |= 1 << i
    nb = nm.encode().ljust(16, b'\0')
    wave = bytearray()
    for c in range(128):
        v = int(127 * math.exp(-c / (20 + 9 * i)) * (0.6 + 0.4 * abs(math.sin(c / (3 + i)))))
        wave += struct.pack('bb', -v, v)
    entry = (struct.pack('>4I', 1, 0x10000 + 0x20000 * i, 48000, 0x3f800000) + bytes(4) + nb + struct.pack('>I', 48000)).ljust(48, b'\0')
    pokes += [(0x46800000 + 4 * (2 + 8 * i + 4), b''.join(bytes([nb[j + 1], nb[j]]) for j in range(0, 16, 2))),
              (0x46802040 + 48 * i, entry), (0x46803000 + 256 * i, bytes(wave))]


def head(v, frame, sector):
    w = v << 28 | 0x8000000 | frame >> 1
    return struct.pack('>II', w, v << 28 | ((w ^ w >> 8 ^ w >> 16 ^ w >> 24) & 0xff) << 20 | sector)


pokes += [(lib + 20, struct.pack('>I', bits)),
          (0x46801000, struct.pack('>16I', 0x44575354, 5, *[0] * 10, bits, 0, 0, 0)),
          # voices 0 and 3 on track 1 at a quarter and at 60 % of slot 1; voice 5 plays it on track 2: not shown
          (0x46801080, head(0, 12000, 0x80)), (0x46801080 + 24, head(3, 28800, 0x80)), (0x46801080 + 40, head(5, 40000, 0x80)),
          (0x40288305, b'\0'), (0x40288305 + 0x14 * 3, b'\0'), (0x40288305 + 0x14 * 5, b'\1')]
if on and 'smp_rows' in m:
    # a quick walk puts new code on a machine that booted with older code: param-grow copied SAMPLER's rows into its table
    # (0x47d00000, 60 bytes a row) at that start, with the older code's addresses in them. The new build's rows instead
    lay = json.load(open(os.path.join(ROOT, 'out', name, 'build', name + '-main.syx.json')))['link']['layout']
    img = open(os.path.join(ROOT, 'out', name, name + '.main.bin'), 'rb').read()
    at = lay['run_load'] - 0x40000400 + int(m['smp_rows'], 16) - lay['ddr'][0]
    for i in range(7):
        row = struct.unpack('>I', img[at + 84 * i:at + 84 * i + 4])[0]
        assert row == 0x156 + i, hex(row)
        pokes.append((0x47d00000 + 60 * row, img[at + 84 * i + 4:at + 84 * i + 64]))
arg = ','.join('%#x=%s' % (x, b.hex()) for x, b in pokes)
env = dict(os.environ, DIGIKIT_UNBLOCK_EXCEPT=m['ld_sem'])
if not on:
    sys.exit(subprocess.call([os.path.join(ROOT, 'scripts', 'pack-emu.sh'), name, 'run', 't19_live', script, '--poke', arg]
                             + (['--trace', trace] if trace else []), env=env))
sub = os.path.join(ROOT, 'out', name, 'emu-quick', os.path.basename(script).replace('.script', ''))
os.makedirs(sub, exist_ok=True)
base = os.path.join(ROOT, 'out', on)
env['DT2_SECTIONS'] = os.path.join(base, 'emu', 'sections')
env['DIGIKIT_UNBLOCK_EXCEPT'] = json.load(open(os.path.join(base, 'build', on + '-main.syx.map.json')))['ld_sem']
sys.exit(subprocess.call(['uv', 'run', 'python', os.path.join(ROOT, 'scripts', 't19_live.py'), os.path.join(base, 'emu', 'warm800M.snap'),
                          '--syx', os.path.join(base, on + '.syx'), '--identify-as',
                          os.path.join(ROOT, 'elektron-firmware', 'Digitone_II_OS1_12.syx'), '--hotpatch',
                          os.path.join(ROOT, 'out', name, 'build', name + '-main.syx'), '--speed', '1', '--script', script, '--out', sub,
                          '--poke', arg] + (['--trace', trace] if trace else []), cwd=os.path.join(ROOT, 'vendor', 'digikit'), env=env))
