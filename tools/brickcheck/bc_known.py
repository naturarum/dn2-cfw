#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check 7's list of words that were looked at and found harmless.

Check 7 looks at bytes, not at code, so data can hold a word it refuses. An entry here lets ONE such word pass, and only while everything that made
it harmless is still there. There is no rule for "data", no tolerance and no switch. For a hit to be accepted, all of this has to hold:

  - it is the entry's word, and the whole piece of data around it is, byte for byte, the entry's; that data occurs once in the image, at an even address
  - the build has elekloader's loader as expected, so it is known where the data lies when the unit runs
  - the addresses of that data (where it runs, where it is stored, and both in the uncached mirror) occur only in the reader, at the known places, once each;
    no pc-relative instruction points into it either. Bytes of the OS's own part that are as in the stock OS do not count: the OS knows nothing of this data,
    and its tables hold words that look like such an address (0x403189C9 in two of them)
  - the reader is the code that was read by a person: its SHA-256, and that of the functions it calls while it holds the data's address, are the
    entry's. Only addresses that a new link moves are left out of the sum; which of them are equal to one another is part of it

Anything else is refused as before: the word at another place, the data with one byte changed, a second reference, another compiler, a newer kit. An
address that is computed in another way is not seen, as everywhere in check 7. The gate for the flash is checks 6, 8 and 12, and they are not touched.

    bc_known.py STOCK.bin MAIN_OS.bin ...     what each entry says about an unpacked main OS, beside stock's (for a new entry: the sums to look at, after
                                              reading the code)
"""
import hashlib
import struct
import sys

BASE = 0x40000400
LOADER = 0x4030C980                         # elekloader's: lea SRC,a0; lea DST,a1; move.l #WORDS,d0; move.l (a0)+,(a1)+; subq.l #1,d0; bne
RUN = (0x47700000, 0x47800000)              # where the added code and data run
MIRROR = 0x08000000                         # the same memory, uncached

FGSITES = bytes.fromhex('401353ae060108004012681c060206084002ed560603280e400004e807010a364012c3ae07020c404012c48c07030c4c'
                        '4012d484070410584002eb40070506684002ebb20706066e')
# what the kit's compiler puts right before it: the registry's names, the message head, the 1.11 table. As instructions some of it would point into the table
FGSITES_BEFORE = (b'Multitone'.ljust(16, b'\0') + b'De-Pattern'.ljust(16, b'\0') + b'dn2mk2'.ljust(16, b'\0') + b'w0ts'.ljust(16, b'\0') + b'Wishes'.ljust(16, b'\0')
                  + bytes.fromhex('f000203c7d030c990d7612dd13c81ad11ba4287529203e753f2042b64ab650b66c0c6dcd720973f7'))
XF_OURS = bytes.fromhex('0904020002ff0000000705020200020007058202000200')

KNOWN = (
    {'name': "the table mt_fg_sites of Multitone's receiver",
     'why': 'an address of the OS whose bytes are compared when a firmware is offered for a slot; mt_rx turns it into an offset and compares, and never calls it',
     'source': 'w0ts/multitone cb613ab, kit/csrc/multitone/fgsites.h and guestrx.c (ck_start, ck_sector)',
     'kind': 'flash_refs', 'word': 0x401353AE, 'at': 0, 'data': FGSITES,
     'before': FGSITES_BEFORE,
     'reader': {'name': 'mt_rx', 'size': 6028, 'sha256': '99e59d02258c5b7310176a5738974150cbebc9941064983142e95bcb234e4cf9', 'refs': {0x782: 0, 0x990: 0},
                'pcrel': (196, 370, 436, 498, 550, 570, 584, 676, 746, 806, 830, 944, 984, 1246, 1354, 1362, 1652, 1914, 1928, 2066, 2110, 2154, 2238, 2332, 2386,
                          2404, 2576, 2600, 2776, 2824, 3004, 3416, 3700, 4050, 4064, 4108, 4122, 4174, 4284, 4292, 4308, 4340, 4362, 4406, 4432, 4604, 4838, 4856,
                          4950, 4970, 5082, 5112, 5174, 5272, 5390, 5410, 5446, 5526, 5584, 5588, 5954),
                'calls': ({'name': 'ck_fail', 'from': (0x77A, 0x788, 0x812, 0x83E, 0x8BE, 0xBBC), 'size': 20, 'sha256': '64da86a648633c3f9c428f160d1de575865dabe5cdb5d84f10ba9ecfea69cc5e'},)}},
    {'name': 'the USB interface descriptor of fast-usb-dn2',
     'why': 'four bytes in the middle of a descriptor for the computer; xf_ready copies it byte by byte into the USB configuration',
     'source': 'w0ts/multitone, usbxfer.c (OURS, xf_ready), as in examples/fast-usb-dn2/kit',
     'kind': 'pushr', 'word': 0x04020002, 'at': 1, 'data': XF_OURS,
     'before': b'',
     'reader': {'name': 'xf_ready', 'size': 126, 'sha256': '08c4283db3a7ea0bfbd6a027a45d254513cd917719cc8e548b6a33c9f9036886', 'refs': {0x54: 0}, 'pcrel': (), 'calls': ()}},
)


def u32(b, o):
    return struct.unpack_from('>I', b, o)[0]


def moved_by(cand):
    """-> (first stored address, one past the last, how far they move), as elekloader's loader does it, or None"""
    o = LOADER - BASE
    h = cand[o:o + 24]
    if len(h) != 24 or h[0:2] != b'\x41\xf9' or h[6:8] != b'\x43\xf9' or h[12:14] != b'\x20\x3c' or h[18:24] != bytes.fromhex('22d8538066fa'):
        return None
    src, dst, words = u32(h, 2), u32(h, 8), u32(h, 14)
    if not (LOADER < src < src + 4 * words <= BASE + len(cand) + 3 and RUN[0] <= dst < dst + 4 * words <= RUN[1]):
        return None
    return src, src + 4 * words, dst - src


def moved_words(code, pcrel):
    """CODE with every address a new link moves replaced by the order in which it first appears; PCREL: the places of 16-bit distances to other functions
    -> (the bytes to sum, {place: address, or for a distance the target counted from the code's start})"""
    out, order, at, o = bytearray(), {}, {}, 0
    while o < len(code):
        v = u32(code, o) if o + 4 <= len(code) else 0
        if RUN[0] <= v < RUN[1]:
            at[o] = v
            out += b'ADDR' + struct.pack('>H', order.setdefault(v, len(order)))
            o += 4
        elif o in pcrel:
            t = at[o] = o + struct.unpack_from('>h', code, o)[0]
            out += b'FAR ' + struct.pack('>H', order.setdefault(('far', t), len(order)))
            o += 2
        else:
            out += code[o:o + 2]
            o += 2
    return bytes(out), at


def total(code, pcrel=()):
    return hashlib.sha256(moved_words(code, pcrel)[0]).hexdigest()


def as_stock(cand, stock, o, n):
    """the N bytes at offset O are the OS's own, unchanged"""
    return o + n <= min(LOADER - BASE, len(stock)) and cand[o:o + n] == stock[o:o + n]


def words_into(cand, spans, stock=b''):
    """every place, at any byte, whose 32-bit word lies in one of SPANS and is not STOCK's own -> {offset in the image: word}"""
    out = {}
    for lo, hi in spans:
        head = sorted({struct.pack('>I', a)[:3] for a in (lo, hi - 1)} | {struct.pack('>I', a)[:3] for a in range(lo, hi, 256)})
        for h in head:
            i = cand.find(h)
            while i >= 0:
                if i + 4 <= len(cand) and lo <= u32(cand, i) < hi and not as_stock(cand, stock, i, 4):
                    out[i] = u32(cand, i)
                i = cand.find(h, i + 1)
    return out


def pcrel_into(cand, lo, hi, moved, stock):
    """instructions that reach lo..hi from the pc, all addresses as stored; from the OS's own part also the place MOVED further, where it runs -> their
    addresses. Every even place is taken for an instruction, so data can look like one: then the word is not accepted"""
    out, last = [], BASE + len(cand)
    for a in range(max(LOADER, lo - 0x8004), min(last, hi + 0x8004) - 3, 2):
        o = a - BASE
        op, d = struct.unpack_from('>Hh', cand, o)
        src = op & 0x3F
        if lo <= a + 2 + d < hi and (src == 0x3A or (op & 0xF000 == 0x6000 and op & 0xFF == 0)):
            out.append(a)
        if src == 0x3B and lo <= a + 2 + struct.unpack('b', bytes((d & 0xFF,)))[0] < hi:
            out.append(a)
        if op & 0xF000 == 0x6000 and op & 0xFF not in (0, 0xFF) and lo <= a + 2 + struct.unpack('b', bytes((op & 0xFF,)))[0] < hi:
            out.append(a)
    for a in range(BASE, last - 5, 2):
        if cand[a - BASE] & 0xF0 == 0x60 and cand[a - BASE + 1] == 0xFF:
            to = a + 2 + struct.unpack_from('>i', cand, a - BASE + 2)[0]
            if (lo <= to < hi or (a < LOADER and lo <= to - moved < hi)) and not as_stock(cand, stock, a - BASE, 6):
                out.append(a)
    return out


def refused_because(cand, e, site, stock=b''):
    """the word at SITE against entry E -> None when all of it holds, else the first thing that does not"""
    data, rd, s = e['data'], e['reader'], site - e['at']
    if u32(cand, site - BASE) != e['word'] or cand[s - BASE:s - BASE + len(data)] != data:
        return 'the bytes around it are not %s' % e['name']
    if s % 2 or cand.count(data) != 1:
        return '%s is there more than once, or at an odd address' % e['name']
    m = moved_by(cand)
    if m is None or not m[0] <= s < s + len(data) <= m[1]:
        return 'it is not known where it lies when the unit runs'
    t, n = s + m[2], len(data)
    refs = words_into(cand, [(a + k, a + k + n) for a in (s, t) for k in (0, MIRROR)], stock)
    if not refs or len(refs) != len(rd['refs']):
        return '%d references to it, %d are known' % (len(refs), len(rd['refs']))
    b = min(refs) - min(rd['refs'])
    if refs != {b + o: t + v for o, v in rd['refs'].items()}:
        return 'the references to it are not the known ones'
    code = cand[b:b + rd['size']]
    if not m[0] <= b + BASE < b + BASE + rd['size'] <= m[1] or total(code, rd['pcrel']) != rd['sha256']:
        return '%s, which reads it, is not the known code' % rd['name']
    at = moved_words(code, rd['pcrel'])[1]
    for c in rd['calls']:
        a = {at.get(o) for o in c['from']}
        f = b + a.pop() if len(a) == 1 and None not in a else -1
        if f < 0 or total(cand[f:f + c['size']]) != c['sha256']:
            return '%s, which it calls, is not the known code' % c['name']
    known = e['before'] + data
    if cand[s - len(e['before']) - BASE:s + n - BASE] != known:
        return 'what lies before %s is not the known text' % e['name']
    p = [a for a in pcrel_into(cand, s, s + n, m[2], stock) if not s - len(e['before']) <= a <= s + n - 4]
    if p:
        return 'pc-relative instructions seem to reach it, at %s' % ', '.join('%#010x' % x for x in p[:4])
    return None


def sort_out(cand, res, stock):
    """scan_new's RES -> (RES without the accepted hits, the accepted ones as text, why the others of a known word stay)"""
    left, taken, stay = dict(res), [], []
    for kind in sorted({e['kind'] for e in KNOWN}):
        left[kind] = []
        for hit in res[kind]:
            site, ok = int(hit['site'], 16), False
            for e in KNOWN:
                if e['kind'] != kind or u32(cand, site - BASE) != e['word']:
                    continue
                why = refused_because(cand, e, site, stock)
                if why is None:
                    ok = True
                    taken.append('%#010x at %#010x accepted: %s. %s [%s]' % (e['word'], site, e['name'], e['why'], e['source']))
                else:
                    stay.append('%#010x at %#010x not accepted: %s' % (e['word'], site, why))
            if not ok:
                left[kind].append(hit)
    return left, taken, stay


def main():
    with open(sys.argv[1], 'rb') as fh:
        stock = fh.read()
    for path in sys.argv[2:]:
        with open(path, 'rb') as fh:
            cand = fh.read()
        for e in KNOWN:
            i = cand.find(e['data'])
            if i < 0:
                print('%s: not there: %s' % (path, e['name']))
                continue
            m, rd = moved_by(cand), e['reader']
            print('%s: %s at %#010x: %s' % (path, e['name'], i + BASE, refused_because(cand, e, i + BASE + e['at'], stock) or 'accepted'))
            if m:
                refs = words_into(cand, [(i + BASE + m[2], i + BASE + m[2] + len(e['data']))], stock)
                print('  references', {'%#010x' % (o + BASE): '+%d' % (v - m[2] - BASE - i) for o, v in refs.items()})
                if refs and rd['refs']:
                    b = min(refs) - min(rd['refs'])
                    code = cand[b:b + rd['size']]
                    print('  %s at %#010x sums to %s' % (rd['name'], b + BASE, total(code, rd['pcrel'])))
                    at = moved_words(code, rd['pcrel'])[1]
                    for c in rd['calls']:
                        f = b + at.get(c['from'][0], 0)
                        print('  %s at %#010x sums to %s' % (c['name'], f + BASE, total(cand[f:f + c['size']]) if f > 0 else '-'))


if __name__ == '__main__':
    main()
