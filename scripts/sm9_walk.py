#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""SM09 in the emulator with a sample in its library: works out the --poke list for scripts/t19_live.py and runs a
script through scripts/pack-emu.sh. The emulated +Drive is empty and no DSP runs, so slot 1's entry, name, outline and
"loaded" bit are written into sample-store's memory after the snapshot loads (notes/SMP10 2 has the formats). 

    python3 scripts/sm9_walk.py [NAME] [SCRIPT] [--audio]      default SM09 scripts/sm9-page.script

--audio runs the audio frames: sample-store itself then publishes the library's state to the page, but the emulator
drops most key presses and knob turns. Without it the frame interrupt does not run and that state is written here.
"""
import json
import math
import os
import struct
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
audio = '--audio' in sys.argv
sys.argv = [a for a in sys.argv if a != '--audio']
name = sys.argv[1] if len(sys.argv) > 1 else 'SM09'
script = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, 'scripts', 'sm9-page.script')
m = json.load(open(os.path.join(ROOT, 'out', name, 'build', name + '-main.syx.map.json')))
lib, sem = int(m['lib'], 16), m['ld_sem']
smp = b'KICK 808ISH'.ljust(16, b'\0')
wave = bytearray()
for c in range(128):
    a = int(127 * math.exp(-c / 30) * (0.6 + 0.4 * abs(math.sin(c / 3))))
    wave += struct.pack('bb', -a, a)
entry = (struct.pack('>4I', 1, 0x10000, 48000, 0x3f800000) + bytes(4) + smp + struct.pack('>I', 48000)).ljust(48, b'\0')
pokes = [(0x46800000, struct.pack('>4H', 0x5744, 0x3253, 64, 0)),                      # the DSP directory's copy
         (0x46800000 + 4 * 6, b''.join(bytes([smp[i + 1], smp[i]]) for i in range(0, 16, 2))),
         (0x46802040, entry), (0x46803000, bytes(wave)), (lib + 20, struct.pack('>I', 1))]
if not audio:                               # the status block, as smps_frame writes it for a library that has loaded
    pokes.append((0x46801000, struct.pack('>16I', 0x44575354, 5, *[0] * 10, 1, 0, 0, 0)))
arg = ','.join('%#x=%s' % (a, b.hex()) for a, b in pokes)
sys.exit(subprocess.call([os.path.join(ROOT, 'scripts', 'pack-emu.sh'), name, 'run', 't19_live', script, '--poke', arg]
                         + (['--ssi0-hz', '--ips', '150e6'] if audio else []),
                         env=dict(os.environ, DIGIKIT_UNBLOCK_EXCEPT=sem)))
