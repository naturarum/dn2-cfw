#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""remote-dn2 in the whole running system: a build's cold-booted snapshot in digikit's emulator, real keys on its panel, SysEx through the OS's own
USB MIDI parser (0x4011f3c0) and its MIDI task. Answers are read where the OS packs them for USB (0x40004734), as scripts/osup_bridge.py does it.

    cd vendor/digikit && uv run python ../../scripts/sme_boot.py NAME -                      once: the cold boot, out/NAME/emu/warm800M.snap
    cd vendor/digikit && uv run python ../../scripts/remote_unit.py NAME OUT [case ...]      slot_kept and flash_kept only by name, one a run

HOT=NAME2: the build out/NAME2 on NAME's boot (scripts/sme_hot.py).

The emulator has no USB. What the OS and the mod read of it stands here: up, the endpoint on, a list of free transfers. What goes to the OS's sender is noted and not packed.
"""
import json
import os
import random
import struct
import sys
import time
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
sys.path.insert(0, os.getcwd())                      # vendor/digikit
sys.path.insert(0, os.path.join(ROOT, 'vendor/elekloader/examples/multitone-dn2/multitone/conformance'))
sys.dont_write_bytecode = True
name, OUT = sys.argv[1], os.path.abspath(sys.argv[2])
os.makedirs(OUT, exist_ok=True)
E = os.path.join(ROOT, 'out', name, 'emu')
STOCK = os.path.join(ROOT, 'elektron-firmware', 'Digitone_II_OS1_12.syx')
os.environ['DT2_SECTIONS'] = os.path.join(E, 'sections')
HOT = os.environ.get('HOT')
if HOT and HOT != name:
    os.environ['HOTBASE'] = name
mp = json.load(open(os.path.join(E, 'base', name + '-main.syx.map.json')))
now_mp = json.load(open(os.path.join(ROOT, 'out', HOT, 'build', HOT + '-main.syx.map.json'))) if HOT else mp      # of the build under test
os.environ['DIGIKIT_UNBLOCK_EXCEPT'] = ','.join(mp[k] for k in ('ld_sem', 'dq_sem') if k in mp)
import emu_card  # noqa: E402
emu_card.patch()
emu_card.load(os.path.join(E, 'warm800M.snap.card'))
from emu import live  # noqa: E402
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE  # noqa: E402
from unicorn.m68k_const import UC_M68K_REG_A7, UC_M68K_REG_PC  # noqa: E402

RX_CALLBACK, USB_PARSER, USB_PUT, PANEL_KEYS, PANEL_KNOB = 0x4058e5b8, 0x4011f3c0, 0x40004734, 0x4011fc8c, 0x4011ff0c
USB_UP, USB_QUEUED, USB_FREE, USB_ENDPOINT = 0x4058f220, 0x4058f224, 0x4058f364, 0xfc0b01c4
FRONT, BACK, PANEL_LAST, SETTING, MIDI_OUT_ON = 0x402a10c8, 0x402a10cc, 0x445a2e30, 0x405ce940, 0x446488d0
JOBS = 0x44648930                                    # the OS's queue of jobs, a pointer: the front at +44, the end at +60
SET_WRITE, KIT, START_MENU = 0x400bb67e, 0x800052a0, 0x40287a60
STUB = 0x46ff0000
CODE = bytes.fromhex('4e560000' '48780001' '486e000b' '4eb9') + struct.pack('>I', USB_PARSER) + bytes.fromhex('4e5e' '4e75')
HEAD = bytes.fromhex('f000203c7d01')
INFO, STATE, SCREEN, ARM, KEY = 33, 38, 40, 41, 42
OK, ARGS, UNARMED, REFUSED, BUSY, OFF = 0, 2, 3, 4, 5, 7
YES, NO, UP, DOWN, LEFT, RIGHT, SETTINGS, FUNC, SRC, FLTR, AMP, TRIG1 = 10, 12, 11, 14, 13, 15, 8, 17, 2, 3, 4, 25
FRAMES = 0x4058f8d4
FUNC_MAY = {1, 2, 3, 4, 5, 6, 11, 13, 14, 15, 20, 21, 22, *range(41, 49)}
WIRE = {**{c: (c - 1 >> 3, c - 1 & 7) for c in range(1, 49)}, **{49 + i: (6, b) for i, b in enumerate((1, 0, 4, 5, 6, 7))}}
answers, part, pieces, panel, knobs, resets, written = [], bytearray(), [], [], [], [], []
seen = {}
steps_at = []                                          # (where, the tick counter) of a turn
clock = {}                                            # what the mod's tick counter is held to
groups = {}
bad = 0

identify = live.devices.identify
live.devices.identify = lambda path, dirpath=None: identify(STOCK, dirpath)          # a build's panel is stock's
resolve, FRAME = live.symbols.resolve, 0x40131fd2 - 0x40000400


def resolved(img, *args, **kw):
    """digikit finds the OS's frame to the panel by its first bytes, and remote-dn2 has a hook there: with the OS's own eight bytes put back"""
    return resolve(img[:FRAME] + bytes.fromhex('4fefffd848d71c7c') + img[FRAME + 8:], *args, **kw)


live.symbols.resolve = resolved


def stack(uc_, n):
    return struct.unpack('>%dI' % n, bytes(uc_.mem_read(uc_.reg_read(UC_M68K_REG_A7) + 4, 4 * n)))


class Emu(live.LiveEmulator):
    def _setup(self):
        r = super()._setup()
        m = r[0]
        uc = m.uc
        emu_card.attach(uc)
        if HOT:
            import sme_hot
            r = (r[0], r[1], sme_hot.install(uc, HOT, r[2], r[1]['unblock_skip'])) + r[3:]
        m.ensure(STUB)
        uc.mem_write(STUB, CODE)
        uc.mem_write(RX_CALLBACK, struct.pack('>I', STUB))
        uc.mem_write(USB_PUT, b'\x4e\x75')
        uc.mem_write(USB_UP, struct.pack('>I', 1))
        uc.mem_write(USB_QUEUED, bytes(4))
        for i in range(32):
            uc.mem_write(0x80000200 + 64 * i + 52, struct.pack('>I', 0x80000200 + 64 * (i + 1) if i < 31 else 0))
        uc.mem_write(USB_FREE, struct.pack('>I', 0x80000200))

        def put(uc_, addr, size, user):
            n, p = stack(uc_, 2)
            b = bytes(uc_.mem_read(p, min(n, 0x1000)))
            if b[:1] == b'\xf0':
                part.clear()
                pieces.append([])
            if pieces:
                pieces[-1].append(n)
            part.extend(b)
            if b[-1:] == b'\xf7':
                answers.append(bytes(part))
                part.clear()
        uc.hook_add(UC_HOOK_CODE, put, begin=USB_PUT, end=USB_PUT)
        uc.hook_add(UC_HOOK_CODE, lambda u, a, s, d: panel.append((stack(u, 3)[0], stack(u, 3)[1] & 0xff)), begin=PANEL_KEYS, end=PANEL_KEYS)
        uc.hook_add(UC_HOOK_CODE, lambda u, a, s, d: knobs.append(struct.unpack('>Ii', struct.pack('>2I', *stack(u, 2)))), begin=PANEL_KNOB, end=PANEL_KNOB)

        uc.hook_add(UC_HOOK_CODE, lambda u, a, s, d: written.append((stack(u, 3)[0], stack(u, 3)[2])) if stack(u, 1)[0] == SETTING else None, begin=SET_WRITE, end=SET_WRITE)
        uc.hook_add(UC_HOOK_MEM_WRITE, lambda *a: resets.append(1), begin=0xec090000, end=0xec090000)

        tick = int(now_mp.get('rm_tick', '0x40000000'), 16)                       # rm_tick begins with now++: addql #1,now
        code = bytes(uc.mem_read(tick, 64)) if 'rm_tick' in now_mp else b''
        at = code.find(b'\x52\xb9')
        now = struct.unpack('>I', code[at + 2:at + 6])[0] if at >= 0 else 0
        if 'rm_glass_os' in now_mp:
            sender = int(now_mp['rm_glass_os'], 16)              # eight columns of one page (column, page, bytes) on the way to the panel, inverted or not
            uc.hook_add(UC_HOOK_CODE, lambda u, a, s, d: groups.update({stack(u, 2): bytes(u.mem_read(stack(u, 3)[2], 8))}), begin=sender, end=sender)

        def ticks(uc_, addr, size, user):
            if 'stall' in clock:                                 # the UI task's turn without us: back to the caller at once
                sp = uc_.reg_read(UC_M68K_REG_A7)
                uc_.reg_write(UC_M68K_REG_A7, sp + 4)
                uc_.reg_write(UC_M68K_REG_PC, struct.unpack('>I', bytes(uc_.mem_read(sp, 4)))[0])
                return
            t = struct.unpack('>I', bytes(uc_.mem_read(now, 4)))[0]
            if 'still' in clock:                                 # it stands, at an even or an odd number
                clock.setdefault('at', t + 2 & ~1 | clock['still'])
                uc_.mem_write(now, struct.pack('>I', clock['at'] - 1))
            elif 'parity' in clock and (t + 1 ^ clock['parity']) & 1:      # it runs, over the even or the odd numbers
                uc_.mem_write(now, struct.pack('>I', t + 1))
        if now:
            uc.hook_add(UC_HOOK_CODE, ticks, begin=tick, end=tick)
        seen['now'] = now

        def turned(uc_, addr, size, user):
            steps_at.append((user, struct.unpack('>I', bytes(uc_.mem_read(now, 4)))[0]))
        if now and 'rm_knob' in now_mp:
            uc.hook_add(UC_HOOK_CODE, turned, 'panel', begin=PANEL_KNOB, end=PANEL_KNOB)
            uc.hook_add(UC_HOOK_CODE, turned, 'handled', begin=int(now_mp['rm_knob'], 16), end=int(now_mp['rm_knob'], 16))

        uc.hook_add(UC_HOOK_MEM_READ, lambda u, t, a, s, v, d: u.mem_write(USB_ENDPOINT, struct.pack('>I', 0x00c800c8)), begin=USB_ENDPOINT, end=USB_ENDPOINT + 3)
        return r


emu = Emu(os.path.join(E, 'warm800M.snap'), syx=os.path.join(E, 'base', name + '.syx'), speed=0)
emu.start()
emu.ready.wait()
if emu.error:
    raise SystemExit('remote_unit: ' + emu.error)


def check(what, ok, more=''):
    global bad
    bad += not ok
    print('%s %s %s' % ('ok  ' if ok else 'FAIL', what, more if not ok else ''), flush=True)
    return ok


def until(done, secs, wall=180.0):
    t0, w0 = emu.stats['emu_s'], time.monotonic()
    while not done() and emu.stats['emu_s'] - t0 < secs:
        if emu.error or not emu.is_alive():
            raise SystemExit('FAIL the emulator stopped: %s' % (emu.error or emu.stats['status']))
        if time.monotonic() - w0 > wall:
            raise SystemExit('FAIL %g emulated seconds took more than %g' % (secs, wall))
        time.sleep(0.0005)
    return done()


def wait(s):
    until(lambda: False, s)


def rd(a, n):
    return bytes(emu._m.uc.mem_read(a, n))


def u32(a):
    return struct.unpack('>I', rd(a, 4))[0]


def pack7(b):
    out = bytearray()
    for i in range(0, len(b), 7):
        g = b[i:i + 7]
        out.append(sum(0x40 >> j for j, x in enumerate(g) if x & 0x80))
        out += bytes(x & 0x7f for x in g)
    return bytes(out)


def unpack7(b):
    out = bytearray()
    for i in range(0, len(b), 8):
        out += bytes(x | b[i] << k + 1 & 0x80 for k, x in enumerate(b[i + 1:i + 8]))
    return bytes(out)


number = 0


def say(raw, secs=1.0):
    """a message as it is -> the first answer, or None"""
    answers.clear()
    emu.post_midi(raw)
    until(lambda: answers, secs)
    return answers[0] if answers else None


def ask(cmd, args=b'', secs=1.0):
    """-> (status, data), or (None, b'') without an answer"""
    global number
    number = number + 1 & 0xffff
    a = say(HEAD + pack7(struct.pack('>HB', number, cmd) + args) + b'\xf7', secs)
    if a is None:
        return None, b''
    x = unpack7(a[6:-1])
    if a[:6] != HEAD or a[-1] != 0xf7 or x[:3] != struct.pack('>HB', number, cmd | 0x80):
        return None, a
    return x[3], x[4:]


def keys(*events):
    """(kind, code, at ms, value) ..."""
    return ask(KEY, bytes([len(events)]) + b''.join(struct.pack('>BBHH', k, c, at, v & 0xffff) for k, c, at, v in events))[0]


def finger(*codes: int, hold: float = 0.12):
    for c in codes:
        emu.post('press', c)
        wait(hold)
    for c in codes[::-1]:
        emu.post('release', c)
        wait(0.12)
    wait(0.3)


def is_down(code):
    g, b = WIRE[code]
    return rd(PANEL_LAST + g, 1)[0] >> b & 1


def glass():
    """the 1,024 bytes the panel was sent, in the order of emu.raw. That one is the OS's own buffer, which is never inverted"""
    return bytes(groups.get((x & ~7, page), bytes(8))[x & 7] for x in range(128) for page in range(8))


def png(what):
    live.save_png(emu, os.path.join(OUT, what + '.png'))


def screen(flags=2):
    """the whole screen by its eight chunks -> (whole, the 1,024 bytes)"""
    got, head = b'', None
    for k in range(8):
        s, d = ask(SCREEN, bytes((flags if k == 0 else flags & 1, k)))
        if s != OK or len(d) != 140 or d[0] != k:
            return False, b''
        head = head or d[4:12]
        if d[4:12] != head or not d[3]:
            return False, b''
        got += d[12:]
    h = 0x811c9dc5
    for x in got:
        h = (h ^ x) * 0x01000193 & 0xffffffff
    return h == struct.unpack('>I', head[4:])[0], got


def setting(on):
    emu._m.uc.mem_write(SETTING, b'DW\x01' + bytes([on << 1 | 1]))


def confirm(every=0):
    """ARM's two steps; EVERY: SETTINGS, and with FUNC every key, too"""
    s, d = ask(ARM, b'\0')
    if s != OK or len(d) < 4:
        return s, d
    return ask(ARM, b'\x01ARM!' + d[:4] + bytes([every]))


def armed():
    return ask(STATE)[1][12:13] == b'\1'


def allow(every=0):
    setting(1)
    confirm(every)
    wait(0.1)
    return armed()


def stop():
    ask(ARM, b'\x02')
    wait(0.2)


def later(s, clocks='both'):
    """the time S seconds on: by the mod's ticks, by the OS's count of audio frames, or by both"""
    for a, hz, which in ((seen['now'], 30, 'ticks'), (FRAMES, 1500, 'frames')):
        if clocks in ('both', which):
            emu._m.uc.mem_write(a, struct.pack('>I', u32(a) + s * hz & 0xffffffff))


# ---- the cases ----

def off():
    """as it comes: nothing is shown and nothing can be pressed"""
    check('the setting is OFF in a new build', rd(SETTING, 2) != b'DW' or not rd(SETTING + 3, 1)[0] & 2, rd(SETTING, 4).hex())
    s, d = ask(INFO)
    check('INFO answers and says OFF', s == OK and d[:8] == bytes.fromhex('4454423100010112') and d[16:31] == b'digiwerk-remote' and d[36] == 0, (s, d.hex()))
    check('SCREEN is refused', ask(SCREEN, b'\x02\0')[0] == OFF)
    check('ARM is refused, its confirming too', ask(ARM, b'\0')[0] == OFF and ask(ARM, b'\x01ARM!' + bytes(5))[0] == OFF)
    check('KEY is refused', keys((1, FLTR, 0, 80)) == OFF)
    check('and every command that is not here', [ask(c, bytes(8))[0] for c in (32, 34, 35, 39, 43, 80)] == [OFF] * 6)
    check('ARM\'s stop and status are answered: they allow nothing', ask(ARM, b'\x02')[0] == OK and ask(ARM, b'\x03')[0] == OK and not armed())
    check('nothing was pressed', not panel, panel)
    emu.post('press', FLTR)
    wait(0.2)
    d = ask(STATE)[1]
    check('STATE tells which key the user holds, as in Wishes', len(d) == 89 and d[13 + 12:32] == b'\x04' + bytes(6), d.hex())
    check('and the tracks\' machines', d[32:48] == bytes(rd(u32(KIT) + 52 + 1163 * t + 222, 1)[0] for t in range(16)), d[32:48].hex())
    emu.post('release', FLTR)
    wait(0.2)


def to_row():
    finger(SETTINGS)
    wait(0.5)
    for _ in range(12):                                          # to the last row, SYSTEM; USB CONFIG is its first one (scripts/um03-usb.script)
        finger(DOWN)
    finger(YES)
    wait(0.5)
    finger(YES)
    wait(0.5)
    png('menu-top')
    for _ in range(8):                                           # ours is the last row
        finger(DOWN)


def menu():
    """SETTINGS > SYSTEM > USB CONFIG > REMOTE CONTROL by hand, and what the setting's byte becomes"""
    emu._m.uc.mem_write(SETTING, b'DW\x01\x01')                  # ARP OFS IN SCALE is ON
    written.clear()
    to_row()
    png('menu-off')
    before = emu.raw
    finger(YES)
    png('menu-on')
    check('YES switches it on, and the arp\'s bit stays', rd(SETTING, 4) == b'DW\x01\x03', rd(SETTING, 4).hex())
    check('the box shows it', emu.raw != before)
    check('the OS\'s settings writer wrote the four bytes, so a power-off keeps them', written == [(SETTING, 4)], written)
    check('SCREEN and INFO say so', ask(SCREEN, b'\x02\0')[0] == OK and ask(INFO)[1][36] == 1)
    finger(YES)
    check('YES again switches it off, and the screen is the first one', rd(SETTING, 4) == b'DW\x01\x01' and emu.raw == before)
    n = len(written)
    for key, want, what in ((RIGHT, 3, 'right: on'), (RIGHT, 3, 'right again: on'), (LEFT, 1, 'left: off'), (LEFT, 1, 'left again: off')):
        finger(key)
        check(what, rd(SETTING + 3, 1)[0] == want, rd(SETTING, 4).hex())
    check('written only when it changed', len(written) == n + 2, written[n:])
    finger(UP)
    png('menu-above')
    finger(DOWN)
    check('the cursor goes up and back', emu.raw == before)
    for _ in range(4):
        finger(NO)


def first_tick():
    """the address of the flag that rm_tick has run"""
    code = rd(int(now_mp['rm_tick'], 16), 96)
    at = code.find(b'\x4a\x39')                                  # tst.b begun
    return struct.unpack('>I', code[at + 2:at + 6])[0] if check('the flag of the first tick was found', at >= 0) else 0


def factory():
    """a FACTORY RESET from the start-up menu switches it off, once; EMPTY RESET and a plain start do not"""
    begun = first_tick()
    if not begun:
        return
    kept = u32(START_MENU)
    for chosen, want, what in ((0, 3, 'a plain start'), (1, 3, 'bit 0'), (4, 3, 'bit 2'), (2, 1, 'FACTORY RESET')):
        emu._m.uc.mem_write(SETTING, b'DW\x01\x03')
        emu._m.uc.mem_write(START_MENU, struct.pack('>I', chosen))
        emu._m.uc.mem_write(begun, b'\0')
        wait(0.2)
        check('%s: %s' % (what, 'stays on' if want == 3 else 'off, the arp\'s bit stays'), rd(SETTING, 4) == b'DW\x01' + bytes([want]), rd(SETTING, 4).hex())
    setting(1)
    wait(0.2)
    check('switched on by hand after it, it stays on', rd(SETTING + 3, 1)[0] == 3)
    emu._m.uc.mem_write(START_MENU, struct.pack('>I', kept))


def look():
    """the screen, bit by bit"""
    setting(1)
    pictures = set()
    for key in (FLTR, AMP, 5, 2):
        finger(key)
        wait(0.5)
        calls = len(panel)
        whole, got = screen()
        mem = rd(u32(BACK), 1024)
        diff = sum(bin(a ^ b).count('1') for a, b in zip(got, mem)) if len(got) == 1024 else 8192
        check('page %d: 8,192 pixels, %d differ from the frame on the glass, %d lit' % (key, diff, sum(bin(b).count('1') for b in got)), whole and diff == 0 and any(got))
        check('page %d: and from what the panel was sent' % key, got == bytes(emu.raw or b''))
        check('page %d: reading pressed nothing' % key, len(panel) == calls)
        pictures.add(got)
    check('four different screens', len(pictures) == 4, len(pictures))
    check('the frame being drawn can be read too', screen(3)[0])
    s, d = ask(SCREEN, b'\x02\xff')
    check('only the hash', s == OK and len(d) == 12)
    check('chunk 8, flags 4, no chunk: refused', [ask(SCREEN, x)[0] for x in (b'\0\x08', b'\x04\0', b'\0', b'')] == [ARGS] * 4)


def arm():
    """ask, confirm, stop, status, and the inverted screen"""
    setting(1)
    stop()
    finger(SRC)
    finger(FLTR)
    wait(0.5)
    plain = bytes(emu.raw)
    check('KEY without it: refused', keys((1, FLTR, 0, 80)) == UNARMED)
    s, d = ask(ARM, b'\0')
    check('asked: a number, nothing allowed yet, 120 s', s == OK and len(d) == 10 and any(d[:4]) and d[4:] == struct.pack('>BBI', 0, 0, 120), d.hex())
    check('a wrong number: refused', ask(ARM, b'\x01ARM!' + bytes(x ^ 1 for x in d[:4]) + b'\0')[0] == REFUSED)
    check('the right one after a wrong one: refused, it was good for one try', ask(ARM, b'\x01ARM!' + d[:4] + b'\0')[0] == REFUSED)
    d = ask(ARM, b'\0')[1]
    later(12)
    check('12 s later it is too old', ask(ARM, b'\x01ARM!' + d[:4] + b'\0')[0] == REFUSED and not armed())
    check('another sub-command, or none: refused', ask(ARM, b'\x04')[0] == ARGS and ask(ARM)[0] == ARGS)
    wait(0.3)
    check('the screen is as it was', bytes(emu.raw) == plain)
    s, d = confirm()
    check('confirmed: at once, without a question', s == OK and d == struct.pack('>BBI', 1, 0, 120) and armed(), (s, d.hex()))
    wait(0.5)
    png('inverted')
    check('the whole glass is inverted', glass() == bytes(x ^ 0xff for x in plain), sum(a ^ b != 0xff for a, b in zip(glass(), plain)))
    check('STATE says so', ask(STATE)[1][88] == 1)
    check('the picture over USB is not', screen() == (True, plain))
    finger(AMP)
    wait(0.5)
    whole, got = screen()
    check('a new page comes inverted too', whole and got != plain and glass() == bytes(x ^ 0xff for x in got))
    finger(FLTR)
    wait(0.5)
    stop()
    wait(0.3)
    check('stopped: every pixel as before', bytes(emu.raw) == plain == glass() and not armed() and ask(STATE)[1][88] == 0)
    for how in (0, 1):
        s, d = confirm(how)
        check('ARM\'s last byte %d comes back in its answers' % how, d[1] == how and ask(ARM, b'\x03')[1][:2] == bytes((1, how)) and ask(STATE)[1][12:14] == bytes((1, how)), d.hex())
    stop()


def press():
    """a key from the computer does what the finger does"""
    setting(1)
    stop()
    finger(SRC)
    finger(FLTR)
    wait(0.5)
    want = emu.raw
    finger(SRC)
    wait(0.5)
    if not check('allowed', allow()):
        return
    wait(0.3)
    check('FLTR is taken', keys((1, FLTR, 0, 80)) == OK)
    wait(0.3)
    check('it is down and up again', not is_down(FLTR) and [p for p in panel if p[0] == 0][-2:] == [(0, 4), (0, 0)], panel[-4:])
    stop()
    wait(0.5)
    check('the screen is the one the finger gets', emu.raw == want)
    allow()
    wait(4)                                                       # the OS's rest for the knob is full
    n = len(knobs)
    check('a turn is taken', keys((2, 0, 0, 5)) == OK)
    wait(0.6)
    check('it reached the panel\'s routine as it was sent', knobs[n:] == [(0, 5)], knobs[n:])
    a = screen()[1]
    wait(4)
    keys((2, 0, 0, 5))
    wait(0.6)
    png('turned')
    check('five steps after a pause move the value: the screen after the first five and after five more', screen()[1] != a)
    keys((1, TRIG1, 0, 10000))
    wait(0.3)
    d = ask(STATE)[1]
    check('a long press is held, and STATE says which', is_down(TRIG1) and struct.unpack('>2I', d[16:24]) == (1 << TRIG1 - 1, 0), d[16:24].hex())
    emu.post('press', TRIG1 + 1)
    wait(0.2)
    check('a key of the user\'s beside it goes down', is_down(TRIG1 + 1))
    emu.post('release', TRIG1 + 1)
    wait(0.2)
    stop()
    check('stopped by the computer: the key is up', not is_down(TRIG1) and not armed())


def by_keys():
    """with 1 in ARM's last byte the computer reaches its own row by keys, and ends its control there"""
    setting(1)
    if not check('allowed', allow(1)):
        return
    row = [SETTINGS, *[DOWN] * 12, YES, YES, *[DOWN] * 8]
    for c in row:
        if keys((1, c, 0, 80)) != OK:
            return check('key %d is taken' % c, False)
        wait(0.35)
    png('by-keys')
    check('YES on REMOTE CONTROL', keys((1, YES, 0, 80)) == OK)
    wait(0.5)
    check('it is off, and so is the control', rd(SETTING + 3, 1)[0] == 1 and not armed() and keys((1, FLTR, 0, 80)) == OFF)
    check('YES is up again', not is_down(YES))
    for _ in range(4):
        finger(NO)
    setting(1)
    check('switched on again the control does not come back by itself', not armed())


def longest():
    """a key goes up at its time, 10 s at most, counted from the last press that was sent"""
    if not check('allowed', allow()):
        return
    keys((1, TRIG1, 0, 10000))
    wait(9)
    check('held after 9 s', is_down(TRIG1))
    wait(2)
    check('up after 11', not is_down(TRIG1))
    keys((1, TRIG1, 0, 400))
    wait(0.2)
    check('pressed again', is_down(TRIG1))
    wait(0.5)
    check('and up after its 400 ms', not is_down(TRIG1))
    keys((1, TRIG1, 0, 5000), (3, TRIG1, 500, 0))
    wait(0.3)
    a = is_down(TRIG1)
    wait(0.5)
    check('let go by the computer', a and not is_down(TRIG1))
    stop()


def turns():
    """the first turn after a pause, by itself, at an even and at an odd number of the tick counter"""
    def title():
        """the top line from the pattern on: the project's name, or for a moment the value that was turned"""
        return screen()[1][7:1024:8][17:92]
    if not check('allowed', allow()):
        return
    finger(FLTR)
    for how in ('still', 'parity'):
        for n, what in ((0, 'even'), (1, 'odd')):
            wait(4)                                              # the OS's rest for the knob is full, and the page shows no value any more
            before = title()
            clock[how] = n
            wait(0.1)
            steps_at.clear()
            keys((2, 0, 0, 20))
            wait(0.6)
            clock.clear()
            after = title()
            check('%s, the counter %s: one message, and the value is shown and moved' % (what, 'stands' if how == 'still' else 'runs'), after != before, steps_at)
            print('     sent to the panel and handled at %s' % steps_at)
    stop()


def ends():
    """what ends it, each with a key held down and one waiting"""
    def held():
        ok = allow() and keys((1, TRIG1, 0, 10000), (1, TRIG1 + 3, 5000, 100)) == OK
        wait(0.3)
        return check('allowed, a key held, one waiting', ok and is_down(TRIG1))
    for what, do in (('REMOTE CONTROL switched off', lambda: setting(0)), ('the computer\'s stop', lambda: ask(ARM, b'\x02')), ('121 s of silence', lambda: later(121))):
        if not held():
            return
        n = len(panel)
        do()
        wait(0.5)
        check(what + ': over, the key is up', not armed() and not is_down(TRIG1), panel[n:])
        setting(1)
        check(what + ': KEY is refused after it', keys((1, FLTR, 0, 80)) == UNARMED)
        wait(5)
        check(what + ': the waiting key never came, the screen is not inverted',
              not [p for p in panel[n:] if p[0] == WIRE[TRIG1][0] and p[1]] and screen()[1] == bytes(emu.raw))
    if held():
        finger(SETTINGS)
        check('the user\'s SETTINGS key opens its menu and ends nothing, as in Wishes', armed())
        finger(NO)
        stop()


def lasts():
    """a KEY and ARM's status make it last, STATE and SCREEN do not"""
    for what, do, more in (('a press', lambda: keys((1, FLTR, 0, 80)), True), ('a turn', lambda: keys((2, 0, 0, 1)), True), ('ARM\'s status', lambda: ask(ARM, b'\x03')[0], True),
                           ('STATE', lambda: ask(STATE)[0], False), ('SCREEN', lambda: ask(SCREEN, b'\x02\0')[0], False)):
        if not check('allowed', allow()):
            return
        later(100)
        check('100 s later %s is answered' % what, do() == OK)
        later(30)
        wait(0.3)
        check('%s: 30 s after it %s' % (what, 'still allowed' if more else 'it is over'), armed() == more)
        stop()


def clock_or_ticks():
    """the time passes by either clock: with a UI task that gets no turn, and with a sound engine that has stopped"""
    for which in ('frames', 'ticks'):
        if not check('allowed', allow()):
            return
        later(118, which)
        check('118 s by the %s: still allowed' % which, armed())
        later(3, which)
        wait(0.2)
        check('121 s by the %s: over' % which, not armed() and keys((1, FLTR, 0, 80)) == UNARMED)
    allow()
    keys((1, TRIG1, 0, 10000))
    wait(0.2)
    clock['stall'] = 1
    wait(0.2)
    n, t = len(panel), u32(seen['now'])
    check('our tick gets no turn, and it is still allowed', armed() and u32(seen['now']) == t)
    later(121, 'frames')
    check('121 s later a key is refused, before the first tick', not armed() and keys((1, FLTR, 0, 80)) == UNARMED and u32(seen['now']) == t)
    clock.clear()
    wait(0.3)
    check('with the first one the held key is let go and nothing else comes', not is_down(TRIG1) and not any(p[1] for p in panel[n:]), panel[n:])


def chords():
    """what needs the 1 in ARM's last byte: SETTINGS, and with FUNC what saves, copies, clears or pastes"""
    def with_func():
        came, funced = set(), 0
        for c in WIRE:
            if c in (FUNC, SETTINGS):
                continue
            n = len(panel)
            keys((1, FUNC, 0, 400), (1, c, 100, 100))
            wait(0.7)
            g, b = WIRE[c]
            funced += any(p[0] == 2 and p[1] & 1 for p in panel[n:])
            if any(p[0] == g and p[1] >> b & 1 for p in panel[n:]):
                came.add(c)
            if c in FUNC_MAY:
                keys((1, NO, 0, 80))                             # out of the page it opened
                wait(0.4)
        check('FUNC went down each time', funced == len(WIRE) - 2, funced)
        return came
    if not check('allowed', allow()):
        return
    n = len(panel)
    check('SETTINGS is refused', keys((1, SETTINGS, 0, 80)) == REFUSED and keys((1, FLTR, 0, 80), (1, SETTINGS, 100, 80)) == REFUSED)
    wait(0.3)
    check('and nothing beside it was pressed', len(panel) == n, panel[n:])
    came = with_func()
    check('with FUNC only the page keys, the arrows, PLAY, STOP, PAGE and the knobs\' push', came == FUNC_MAY, sorted(came ^ FUNC_MAY))
    n = len(panel)
    keys((1, YES, 0, 500), (1, FUNC, 200, 100))
    wait(0.8)
    check('FUNC over a held YES does not go down', not any(p[0] == 2 and p[1] & 1 for p in panel[n:]))
    emu.post('press', FUNC)
    wait(0.2)
    n = len(panel)
    keys((1, YES, 0, 100))
    wait(0.4)
    check('nor YES while the user holds FUNC', not any(p[0] == 1 and p[1] >> 1 & 1 for p in panel[n:]))
    emu.post('release', FUNC)
    wait(0.3)
    # the panel sends its keys by eights, each time the whole byte: any key of the user's in the same eight lets go of the computer's
    keys((1, FLTR, 0, 5000))
    wait(0.3)
    first = is_down(FLTR)
    emu.post('press', TRIG1)
    wait(0.2)
    check('a key of the user\'s in another eight leaves the computer\'s down', first and is_down(FLTR))
    emu.post('release', TRIG1)
    emu.post('press', AMP)
    wait(0.2)
    check('one in the same eight lets it go', not is_down(FLTR) and is_down(AMP))
    emu.post('release', AMP)
    wait(0.3)
    stop()
    if not check('allowed with the 1', allow(1)):
        return
    n = len(panel)
    check('SETTINGS is taken', keys((1, SETTINGS, 0, 80)) == OK)
    wait(0.5)
    check('and pressed', any(p[0] == 0 and p[1] & 0x80 for p in panel[n:]), panel[n:])
    keys((1, NO, 0, 80))
    wait(0.5)
    for c in (YES, NO):                                          # FUNC + YES and FUNC + NO on the main screen; the rest of them is the same path
        n = len(panel)
        keys((1, FUNC, 0, 400), (1, c, 100, 100))
        wait(0.7)
        g, b = WIRE[c]
        check('FUNC with key %d is pressed' % c, any(p[0] == g and p[1] >> b & 1 for p in panel[n:]))
    for _ in range(3):
        finger(NO)
    stop()


def garbage():
    """messages that are too long, cut, or nonsense"""
    if not check('allowed', allow()):
        return
    n, k = len(panel), len(knobs)
    one = struct.pack('>BBHH', 1, FLTR, 0, 80)
    for what, args in (('no count', b''), ('count 0', b'\0' + one), ('count 17', b'\x11' + one * 16), ('count 2, one event', b'\x02' + one),
                       ('a cut event', b'\x01' + one[:-1]), ('kind 0', b'\x01\0' + one[1:]), ('kind 4', b'\x01\x04' + one[1:]),
                       ('key 0', struct.pack('>BBBHH', 1, 1, 0, 0, 80)), ('key 55', struct.pack('>BBBHH', 1, 1, 55, 0, 80)),
                       ('key 255', struct.pack('>BBBHH', 1, 1, 255, 0, 80)), ('let go key 55', struct.pack('>BBBHH', 1, 3, 55, 0, 0)),
                       ('0 ms', struct.pack('>BBBHH', 1, 1, 3, 0, 0)), ('10,001 ms', struct.pack('>BBBHH', 1, 1, 3, 0, 10001)),
                       ('in 10,001 ms', struct.pack('>BBBHH', 1, 1, 3, 10001, 80)), ('knob 9', struct.pack('>BBBHh', 1, 2, 9, 0, 1)),
                       ('31 steps', struct.pack('>BBBHh', 1, 2, 0, 0, 31)), ('no steps', struct.pack('>BBBHh', 1, 2, 0, 0, 0)),
                       ('a good one and a bad one', b'\x02' + one + struct.pack('>BBHH', 1, 55, 0, 80))):
        s = ask(KEY, args)[0]
        check('KEY, %s: refused' % what, s == ARGS, s)
    for size in (101, 200, 1000, 5000):
        check('%d bytes too long: no answer' % size, ask(KEY, b'\x01' + one + bytes(size), 0.5)[0] is None)
    check('commands of the full test channel are unknown here', [ask(c, bytes(8))[0] for c in (32, 34, 35, 36, 37, 39, 43, 80)] == [ARGS] * 8)
    check('no command at all: no answer', say(HEAD + b'\0\0\xf7', 0.3) is None)
    rnd = random.Random(7)
    for i in range(250):
        body = bytes(rnd.randrange(128) for _ in range(rnd.choice((0, 1, 3, 4, 8, 12, 30, 120, 121, 122, 128, 160, 300))))
        if len(body) > 4 and i % 2:                              # a known command in front, but never a key
            body = pack7(struct.pack('>HB', i, rnd.choice((INFO, STATE, SCREEN)))) + body[4:]
        elif len(body) > 3 and (body[3] | body[0] << 3 & 0x80) in (ARM, KEY):
            continue
        emu.post_midi(HEAD + body + b'\xf7')
        if i % 10 == 9:
            wait(0.1)
    wait(0.5)
    check('nothing was pressed or turned by any of it', len(panel) == n and len(knobs) == k, (panel[n:], knobs[k:]))
    check('the queue is still empty and the channel answers', ask(STATE)[1][24:25] == b'\0')
    check('16 events fit, a 17th does not', keys(*[(3, 1, 5000, 0)] * 16) == OK and keys((3, 1, 0, 0)) == BUSY)
    stop()


def wire():
    """the answers on USB: short pieces, never a wait, and everybody else's messages as before"""
    setting(1)
    pieces.clear()
    screen()
    most = max((max(p) for p in pieces), default=999)
    check('no piece over 45 bytes (60 on USB)', pieces and most <= 45, most)
    uc = emu._m.uc
    uc.mem_write(USB_QUEUED, struct.pack('>I', 0x900))
    check('a computer that does not read: the answer is left out', ask(INFO, secs=0.5)[0] is None)
    uc.mem_write(USB_QUEUED, bytes(4))
    uc.mem_write(USB_FREE, bytes(4))
    check('no free transfer: left out too', ask(INFO, secs=0.5)[0] is None)
    uc.mem_write(USB_FREE, struct.pack('>I', 0x80000200))
    check('and then it answers again', ask(INFO)[0] == OK)
    a = say(bytes.fromhex('f07e7f0601f7'))
    check('a standard message gets the OS\'s answer, the one it gets without this mod', a == bytes.fromhex('f07e007c00f7'), a and a.hex())
    a = say(bytes.fromhex('f07d445753') + pack7(b'\x01') + b'\xf7')
    check('Digiwerk\'s own page is still answered', a is not None and a[:5] == bytes.fromhex('f07d445753'), a and a.hex())


def please(body=b'\x0a'):
    """a message to multitone, its RESTART -> its answer: 0 taken, 1 refused"""
    a = say(bytes.fromhex('f000203c7d03') + pack7(b'\0\1' + body) + b'\xf7')
    return a and unpack7(a[6:-1])[3]


def no_jobs():
    q = u32(JOBS)
    return q and u32(q + 44) == u32(q + 60)


def shared():
    """with multitone in the build, started from a slot: the row changes the one setting of all firmwares in the slots, a sector on the +Drive. Digiwerk's own stays.
    How it is read at power-on: scripts/multitone_unit.py"""
    if 'mt_shared' not in now_mp:
        return print('no multitone in this build: there is no shared setting')
    from mtkit import remote as RC
    uc, kernel, begun = emu._m.uc, 0x47f00000, first_tick()
    writes = lambda: [e for e in emu_card.log if e[0] == 'write' and e[1] == RC.SECTOR]
    sector = lambda: RC.parse(emu_card.store.get(RC.SECTOR, bytes(512)))
    on = lambda: ask(INFO)[1][36]
    emu._m.ensure(kernel)
    uc.mem_write(kernel, struct.pack('>4I', 0x4d544b54, 1, kernel + 0x100, 0) + bytes(0xf0) + struct.pack('>I', 1))      # Multitone's kernel has started this firmware
    setting(0)
    written.clear()
    to_row()
    check('never set: its own, off, and no sector written', on() == 0 and not writes())
    finger(LEFT)
    check('left while it shows off already: off for all, stored', sector() == (1, RC.OFF) and len(writes()) == 1, (sector(), writes()))
    finger(LEFT)
    check('left again: nothing more is written', len(writes()) == 1, writes())
    finger(YES)
    check('YES: on for all', on() == 1 and sector() == (1, RC.ON) and ask(SCREEN, b'\x02\0')[0] == OK, (on(), sector()))
    png('menu-shared-on')
    later_use = struct.pack('>I', 0x1234) + bytes(488) + b'next'
    body = RC.make(RC.ON)[:12] + later_use
    emu_card.store[RC.SECTOR] = body + struct.pack('>I', zlib.crc32(body))
    finger(LEFT)
    check('left: off for all, what else the sector holds is kept', on() == 0 and sector() == (1, RC.OFF) and emu_card.store[RC.SECTOR][12:508] == later_use, sector())
    check('Digiwerk\'s own setting was never written', not written and rd(SETTING + 3, 1)[0] & 2 == 0, written)
    finger(RIGHT)
    setting(1)
    kept = u32(START_MENU)
    uc.mem_write(START_MENU, struct.pack('>I', 2))
    uc.mem_write(begun, b'\0')
    wait(0.5)
    uc.mem_write(START_MENU, struct.pack('>I', kept))
    check('a FACTORY RESET: never set again, and its own is off', sector() == (1, RC.NEVER) and on() == 0 and not rd(SETTING + 3, 1)[0] & 2, (sector(), on()))
    newer = emu_card.store[RC.SECTOR] = RC.make(RC.OFF, version=2)
    n = len(writes())
    finger(RIGHT)
    check('a sector of a later version is not written over: its own is on', on() == 1 and rd(SETTING + 3, 1)[0] & 2 and emu_card.store[RC.SECTOR] == newer and len(writes()) == n)
    emu_card.store[RC.SECTOR] = RC.make(RC.ON)
    uc.mem_write(kernel, bytes(16))                              # flashed as the OS
    finger(LEFT)
    check('not started from a slot: its own, the sector stays', on() == 0 and not rd(SETTING + 3, 1)[0] & 2 and sector() == (1, RC.ON) and len(writes()) == n)
    for _ in range(4):
        finger(NO)


def restart():
    """with multitone in the build: its RESTART (7D 03, command 10) is taken only while REMOTE CONTROL is on"""
    if 'mt_tick' not in now_mp:
        return print('no multitone in this build: there is no restart')
    # with a job in the queue the kit answers 0, waits 5 seconds and drops the restart: without this no reset would prove nothing
    setting(0)
    check('the OS\'s queue of jobs is empty', until(no_jobs, 60), u32(JOBS))
    check('RESTART while it is off: refused', please() == 1)
    check('a request to take an erase back: taken, as everything else of Multitone\'s', please(b'\x0c' + bytes(12) + b'STOP') == 0)
    wait(7)
    check('nothing restarted in 7 s, the queue empty', not resets and no_jobs())
    setting(1)
    check('while it is on: taken, nobody has to have the keys', not armed() and please() == 0)
    until(lambda: resets, 20)
    check('and it restarts', bool(resets))


def forms():
    """RESTART in other shapes through the OS's USB parser while it is off. Many more, against the kit's receiver itself: scripts/restart_unit.py"""
    if 'mt_tick' not in now_mp:
        return print('no multitone in this build: there is no restart')
    good = bytes.fromhex('f000203c7d03') + pack7(b'\0\1\x0a') + b'\xf7'
    setting(0)
    check('off, the queue empty', until(no_jobs, 60))
    for what, parts in (('in two parts, half a second apart', (good[:8], good[8:])), ('byte by byte', [good[k:k + 1] for k in range(len(good))]),
                        ('a MIDI clock inside', (good[:9] + b'\xf8' + good[9:],)), ('begun twice', (good[:5] + good,)), ('cut short, then whole', (good[:9], good)),
                        ('without an end, then a note', (good[:-1], bytes((0x90, 60, 100)))), ('twice in one', (good + good,)),
                        ('500 bytes behind it', (good[:-1] + bytes(500) + b'\xf7',)), ('700 bytes behind it', (good[:-1] + bytes(700) + b'\xf7',)),
                        ('between two other questions', (HEAD + pack7(b'\0\7\x21') + b'\xf7' + good + HEAD + pack7(b'\0\x08\x21') + b'\xf7',))):
        answers.clear()
        for p in parts:
            emu.post_midi(p)
            wait(0.5 if len(parts) == 2 else 0.05)
        wait(0.5)
        said = [unpack7(a[6:-1])[3] for a in answers if a[:6] == good[:6]]
        check(what + ': never taken', 0 not in said and not resets, said)
    wait(7)
    check('nothing restarted in 7 s more, the queue empty', not resets and no_jobs())
    check('the plain one is still refused', please() == 1)


def pending(slot, ends):
    """a RESTART that was taken and has to wait, on a build started from a slot (guest-ok has not reported) or a flashed one (the OS has a job);
    then REMOTE CONTROL is switched off, or not; then what it waited for is over"""
    def case():
        if 'mt_tick' not in now_mp:
            return print('no multitone in this build: there is no restart')
        setting(1)
        check('on, the queue empty', until(no_jobs, 60))
        at = int(now_mp['gok_waits'], 16) if slot else u32(JOBS) + 44
        free = u32(at)
        emu._m.uc.mem_write(at, struct.pack('>I', 1 if slot else free + 4))
        check('RESTART: taken', please() == 0)
        wait(1.0)
        check('it waits', not resets)
        if ends:
            setting(0)
            wait(0.3)
        emu._m.uc.mem_write(at, struct.pack('>I', free))
        until(lambda: resets, 7)
        if ends:
            check('switched off: the RESTART that waited does not come', not resets)
            setting(1)
            wait(1)
            check('nor when it is on again', not resets)
        else:
            check('left on: it restarts', bool(resets))
    case.__name__ = ('slot_' if slot else 'flash_') + ('off' if ends else 'kept')
    case.__doc__ = 'a RESTART waits, %s, and REMOTE CONTROL is %s' % ('started from a slot' if slot else 'flashed', 'switched off' if ends else 'left on')
    return case


# the last two restart, and nothing runs after that: they come only by name, each in a run of its own
WAITING = [pending(slot, ends) for ends in (True, False) for slot in (True, False)]

CASES = [off, menu, factory, look, arm, press, by_keys, longest, turns, ends, lasts, clock_or_ticks, chords, garbage, wire, forms, shared, *WAITING, restart]
until(lambda: emu.raw is not None and emu.stats['emu_s'] > 1.0, 20.0)
if not u32(MIDI_OUT_ON):
    emu._m.uc.mem_write(MIDI_OUT_ON, struct.pack('>I', 1))
for f in CASES:
    if f.__name__ in sys.argv[3:] or len(sys.argv) < 4 and f not in WAITING[-2:]:
        t = time.monotonic()
        print('---- %s: %s' % (f.__name__, f.__doc__), flush=True)
        f()
        print('     %.0f s' % (time.monotonic() - t), flush=True)
emu.stop()
emu.join(10)
print('%s: %s' % (name, 'FAIL %d' % bad if bad else 'all ok'))
raise SystemExit(bad > 0)
