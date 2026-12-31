#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""bc_known.py on real builds: the known word passes, and nothing near it does.

    known_test.py BUILD.main.bin ...      unpacked main OS images of builds that hold one of the known words

Each build as it is must leave check 7 nothing to refuse. Then one thing at a time is changed in it, and check 7 must refuse.
"""
import os
import struct
import sys

import bc_known as K
import bc_static
import bc_syx

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BASE = K.BASE
REFUSED = ('flash_refs', 'pushr', 'dspi0', 'magic', 'computed_flash')
bad = 0


def check7(stock, cand):
    """-> (what check 7 refuses, what it lets pass, why not)"""
    res, taken, stay = K.sort_out(cand, bc_static.scan_new(stock, cand, bc_static.changed_ranges(stock, cand)), stock)
    return [h for k in REFUSED for h in res[k]], taken, stay


def put(img, at, b):
    return img[:at] + b + img[at + len(b):]


def cases(img, e):
    """(what, the changed image)"""
    s = img.find(e['data'])
    m = K.moved_by(img)
    run, rd, end = s + BASE + m[2], e['reader'], len(img) + len(img) % 2
    img = img.ljust(end, b'\0')
    w = struct.pack('>I', e['word'])
    b = min(K.words_into(img, [(run, run + len(e['data']))])) - min(rd['refs'])
    yield 'the word once more, at the end', img + w
    yield 'the word once more, at an odd address', img + b'\0' + w
    yield 'the whole data once more', img + e['data']
    for i in (i for i in range(len(e['data'])) if not e['at'] <= i < e['at'] + 4):
        yield 'its byte %d changed' % i, put(img, s + i, bytes((img[s + i] ^ 1,)))
    for a, what in ((0x40134A28, 'the first of the flash driver'), (0x401354D6, 'page program'), (0x401357CE, 'block erase'),
                    (0x40139104, 'the upgrade writer'), (0xFC05C034, 'PUSHR'), (0xB0B0DADA, 'the reboot word')):
        for i in {0, 8, e['at']}:
            yield '%s inside it, at %d' % (what, i), put(img, s + i, struct.pack('>I', a))
    for op, what in (('4eb9', 'jsr'), ('4ef9', 'jmp'), ('41f9', 'lea'), ('203c', 'move.l to d0'), ('4879', 'pea')):
        yield '%s 0x401353ae' % what, img + bytes.fromhex(op + '401353ae')
    yield '0x04020002 at an even address', img + bytes.fromhex('04020002')
    for a, what in ((run, 'where it runs'), (run + 4, 'its second entry'), (s + BASE, 'where it is stored'), (run + K.MIRROR, 'where it runs, uncached')):
        yield 'another reference to it: %s' % what, img + struct.pack('>I', a)
    for a, what in ((run, 'where it runs'), (s + BASE + 1, 'where it is stored')):
        for i in (0x100000, 0x100001, K.LOADER - BASE - 4):
            yield 'a reference to it in the OS\'s own part, at %#x: %s' % (i + BASE, what), put(img, i, struct.pack('>I', a))
    yield 'a long branch to it', img + b'\x61\xff' + struct.pack('>i', s + BASE - (end + BASE + 2))
    yield 'a long branch from the OS to where it runs', put(img, 0x100000, b'\x61\xff' + struct.pack('>i', run - (0x100000 + BASE + 2)))
    at = s + len(e['data']) + 0x40 & ~1
    yield 'a pc-relative lea of it', put(img, at, b'\x41\xfa' + struct.pack('>h', s - at - 2))
    yield 'a bsr to it', put(img, at, b'\x61\x00' + struct.pack('>h', s - at - 2))
    o = min(rd['refs'])
    yield 'its reader takes the entry after it', put(img, b + o, struct.pack('>I', run + 4))
    for i in (0, rd['size'] // 2 & ~1, rd['size'] - 2):
        yield 'its reader, the byte at %#x changed' % i, put(img, b + i, bytes((img[b + i] ^ 1,)))
    for c in rd['calls']:
        f = b + K.moved_words(img[b:b + rd['size']], rd['pcrel'])[1][c['from'][0]]
        yield '%s, which it calls, changed' % c['name'], put(img, f + 4, bytes((img[f + 4] ^ 1,)))
        yield 'one call of %s goes elsewhere' % c['name'], put(img, b + c['from'][0], struct.pack('>h', struct.unpack_from('>h', img, b + c['from'][0])[0] + 2))
    yield 'another loader', put(img, K.LOADER - BASE + 18, b'\x4e\x71')
    yield 'the loader puts it elsewhere', put(img, K.LOADER - BASE + 8, struct.pack('>I', m[0] + m[2] + 4))


def main():
    global bad
    sys.path.insert(0, os.path.join(ROOT, 'vendor', 'digikit'))
    from dt2 import elz
    stock = elz.depack_section(bc_syx.Syx.load(os.path.join(ROOT, 'elektron-firmware', 'Digitone_II_OS1_12.syx')).stored[3])
    for path in sys.argv[1:]:
        with open(path, 'rb') as fh:
            img = fh.read()
        left, taken, stay = check7(stock, img)
        known = [e for e in K.KNOWN if e['data'] in img]
        ok = not left and len(taken) == len(known) > 0
        bad += not ok
        print('%s %s: %s' % ('ok  ' if ok else 'FAIL', path, '; '.join(taken) or stay or 'none of the known words'))
        for e in known:
            for what, other in cases(img, e):
                left, _, stay = check7(stock, other)
                bad += not left
                print('%s refused: %s (%s)' % ('ok  ' if left else 'FAIL', what, '; '.join(x.split(': ', 1)[1] for x in stay) or '%d more words' % len(left)))
    print('FAILED %d' % bad if bad else 'all pass')
    return bad != 0 or len(sys.argv) < 2


if __name__ == '__main__':
    sys.exit(main())
