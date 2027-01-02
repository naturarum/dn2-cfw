#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""multitone-dn2 with remote-dn2: no form of a message restarts while REMOTE CONTROL is off, and every other message goes on as it came. The linked code in the rig of sme_rig.py,
the kit's mt_rx itself as the measure: each message goes to mt_rx alone first (does it take it for a RESTART?), then the way the OS's SysEx router goes, with the setting off and on.

    SM_UNIT_BUILD=RMMT venv/bin/python scripts/restart_unit.py
"""
import os
import random
import struct
import sys

os.environ.setdefault('SM_UNIT_BUILD', 'RMMT')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import shared_unit as SU  # noqa: E402
import sme_rig as R  # noqa: E402
from permit import Permit  # noqa: E402
from unicorn import UC_HOOK_CODE  # noqa: E402

READY, SECTORS, TIMER, ROUTER, MSG = 0x4461c68c, 0x4461c6b0, 0xfc07000c, 0x4012194e, 0x47ec0000
HEAD, RESTART, LONGEST = bytes.fromhex('f000203c7d03'), 10, 601
bad = 0


def check(what, ok, more=''):
    global bad
    bad += not ok
    print('%s %s %s' % ('ok  ' if ok else 'FAIL', what, more if not ok else ''), flush=True)


def pack7(b):
    out = bytearray()
    for i in range(0, len(b), 7):
        g = b[i:i + 7]
        out.append(sum((x >> 7) << (6 - k) for k, x in enumerate(g)))
        out += bytes(x & 127 for x in g)
    return bytes(out)


def message(body):
    return HEAD + pack7(body) + b'\xf7'


SU.R = R
r = SU.on(R.Rig(dsp=R.FastDsp()))                              # the sample store is up, so its part of the router has something to stand on
cf, uc = r.cf, r.cf.uc
if not any(a <= TIMER <= b for a, b, _ in uc.mem_regions()):
    uc.mem_map(TIMER & ~0xfff, 0x1000)


def u32(a):
    return struct.unpack('>I', uc.mem_read(a, 4))[0]


def w32(a, v):
    uc.mem_write(a, struct.pack('>I', v))


w32(READY, 1)
w32(SECTORS, 0x3a00000)
w32(TIMER, 0)
cf.mp['_router'] = ROUTER
permit = Permit(cf)
THERE = permit.there                                            # without remote-dn2 nothing is asked
tick = bytes(uc.mem_read(cf.mp['mt_tick'], 32))                 # mt_tick begins with a look at the request: tst.l or move.l of its address
ASKED = next(struct.unpack_from('>I', tick, k + 2)[0] for k in range(0, 24, 2) if tick[k:k + 2] in (b'\x4a\xb9', b'\x20\x39'))
came = []
uc.hook_add(UC_HOOK_CODE, lambda u, *_: came.append(struct.unpack('>3I', u.mem_read(u.reg_read(R.U.A7) + 4, 12))), begin=cf.mp['mt_rx'], end=cf.mp['mt_rx'])


def give(way, m, source, on):
    """-> (a restart was asked for, mt_rx saw the message as it is, the answer)"""
    uc.mem_write(MSG, m + bytes(16))
    w32(ASKED, 0)
    permit.on = on
    came.clear()
    n = len(cf.sent)
    cf.call(way, MSG, len(m), source)
    return u32(ASKED) != 0, came == [(MSG, len(m), source & 0xffffffff)], bytes(cf.sent[-1][0]) if len(cf.sent) > n else None


def look(what, messages, way=None, some=None):
    """every message by the three ways; SOME: how many of them mt_rx must take for a RESTART, so that the test says something"""
    way = way or ('mt_ask' if 'mt_ask' in cf.mp else 'mt_rx')
    restarts, wrong, n = 0, [], 0
    for m, source in messages:
        n += 1
        takes, _, _ = give('mt_rx', m, source, 0)
        held = THERE and takes
        restarts += takes
        no, yes = give(way, m, source, 0), give(way, m, source, 1)
        said = HEAD + bytes((m[6] & 0x60 | 0x10, m[7] & 127, m[8] & 127, m[9], 1, 0xf7)) if held else None      # the number as it came
        if no[0] != (takes and not THERE) or no[1] == bool(held) or held and no[2] != said or yes[0] != takes or not yes[1]:
            wrong.append((m[:24].hex(), len(m), source, takes, no, yes))
    check('%s: %d messages, %d of them a RESTART: %s, the others untouched' % (what, n, restarts, 'none while it is off' if THERE else 'all taken, as there is no remote-dn2'),
          not wrong and (restarts > 0 if some is None else restarts == some), (len(wrong), wrong[:2]))


good = message(bytes((0, 1, RESTART)))
rnd = random.Random(7)
look('the plain one, by the OS\'s router', [(good, 2)], '_router', 1)
look('its number, 0 to 255 twice', [(message(bytes((a, b, RESTART))), 2) for a in range(256) for b in (0, 127, 128, 255)], some=1024)
look('every length with zeros behind it', [(good[:-1] + bytes(n) + b'\xf7', 2) for n in range(620)], some=LONGEST - 10)
look('cut short anywhere, with and without an end', [(good[:n] + e, 2) for n in range(len(good)) for e in (b'', b'\xf7')], some=1)
look('every first byte with every command byte', [(HEAD + bytes((t, 0, 1, c)) + b'\xf7', 2) for t in range(256) for c in range(256)], some=128)
look('data bytes over 127', [(HEAD + bytes((t, a, b, c)) + b'\xf7', 2) for t in (0, 0x70, 0xff, 0x8f) for a in (0, 0x80, 0xff) for b in (0, 0x80, 0xff)
                             for c in (10, 0x8a)], some=18)
look('one byte of the head or the end changed', [(good[:k] + bytes((v,)) + good[k + 1:], 2) for k in (0, 1, 2, 3, 4, 5, 10) for v in range(256) if v != good[k]], some=0)
look('other ports', [(good, s) for s in (0, 1, 3, 4, 0x102, 0x20000, 0xffffffff)], some=0)
look('in two parts', [(p, 2) for k in range(1, len(good)) for p in (good[:k], good[k:])], some=0)
look('in two parts, one from another port', [x for k in range(1, len(good)) for a, b in ((2, 1), (1, 2)) for x in ((good[:k], a), (good[k:], b))], some=0)
look('in two parts, by the router', [(p, 2) for k in range(6, len(good)) for p in (good[:k], good[k:])], '_router', 0)
info = message(bytes((0, 1, 1)))
look('two in one', [(good + good, 2), (good + info, 2), (info + good, 2), (good[:-1] + good, 2), (b'\xf0' + good, 2), (good + b'\0', 2)], some=3)
mixed = []
for _ in range(6000):
    m = bytearray(message(bytes((0, 1, rnd.choice((RESTART, RESTART, 1, 9, 13, 138)))) + rnd.randbytes(rnd.choice((0, 0, 4, 12, rnd.randrange(560))))))
    for _ in range(rnd.choice((0, 1, 1, 2, 3))):
        k, how = rnd.randrange(len(m)), rnd.randrange(3)
        m[k:k + (how != 1)] = b'' if how == 2 else bytes((rnd.randrange(256),))
        m = m or bytearray(b'\xf7')
    mixed.append((bytes(m), rnd.choice((2, 2, 2, 2, 2, 1, 0))))
look('6,000 with random changes', mixed)


# ---- everything else of Multitone's does not look at the setting, as in Wishes
def others(what, bodies):
    wrong = []
    for body in bodies:
        m = message(body)
        for on in (0, 1):
            got = give('_router', m, 2, on)
            if got[0] or not got[1]:
                wrong.append((body[:20].hex(), on, got))
    check('%s: %d messages, each goes on as it came with the setting off and on' % (what, len(bodies)), not wrong, (len(wrong), wrong[:2]))


def args(c, n):
    return bytes((rnd.randrange(256), rnd.randrange(256), c)) + rnd.randbytes(n)


others('every other command, with no and with 4, 16, 40 and 150 bytes', [args(c, n) for c in range(256) if c != RESTART for n in (0, 4, 16, 40, 150)])
print('restart_unit: ' + ('FAIL %d' % bad if bad else 'all ok'))
raise SystemExit(bad > 0)
