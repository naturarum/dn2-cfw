#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""SM6 (notes/SMP6): put a 'DWS2' directory with three named samples into the image region (0x46800000) of SM6's
warm emulator snapshot, so that scripts/sm6-page.script shows SAMP's names (the live emulator takes no USB SysEx).
The snapshot as booted is kept beside it as warm800M.snap.orig. Run from vendor/digikit:

    uv run python ../../scripts/sm6_names_snap.py
"""
import os
import pickle
import shutil
import struct
import sys
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools/dspsplice'))
sys.dont_write_bytecode = True
SNAP = os.path.join(ROOT, 'out/SM6/emu/warm800M.snap')
IMG = 0x46800000
NAMES = ['KICK-16-MONO', 'TONE', 'BLIP-F32-MON']


def main():
    if not os.path.exists(SNAP + '.orig'):
        shutil.copyfile(SNAP, SNAP + '.orig')
    blob = pickle.load(open(SNAP + '.orig', 'rb'))
    ps = len(zlib.decompress(next(iter(blob['pages'].values()))))
    longs = [0x32535744, len(NAMES)]
    for n in NAMES:
        longs += [4 * 514, 4800, struct.unpack('<I', struct.pack('<f', 1.0))[0], 0, *struct.unpack('<4I', n.encode().ljust(16, b'\0'))]
    longs += [0] * (514 - len(longs))
    pool = struct.pack('<%dI' % len(longs), *longs)
    words = struct.unpack('<%dH' % (len(pool) // 2), pool)
    page = bytearray(zlib.decompress(blob['pages'][IMG]) if IMG in blob['pages'] else bytes(ps))
    page[:2 * len(words)] = struct.pack('>%dH' % len(words), *words)
    blob['pages'][IMG] = zlib.compress(bytes(page))
    pickle.dump(blob, open(SNAP, 'wb'), protocol=pickle.HIGHEST_PROTOCOL)
    print('page size %#x; directory with %s at %#x of %s' % (ps, NAMES, IMG, os.path.relpath(SNAP, ROOT)))


if __name__ == '__main__':
    main()
