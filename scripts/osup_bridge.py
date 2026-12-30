#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Elektron's own OS update code (the running main OS: ping, version, OsUpgradeStart, Write, End, its screens and its YES) in digikit's
emulator, behind a line protocol, so the web patcher's sender can be run against it instead of its stand-in (notes/FT01, 29 Dec 2026).

  M <hex>     a SysEx message from USB, then run until the OS answers    -> R <hex of the answer> <emulated ms>, or R - <ms>
  F <hex>     the same bytes without waiting for anything                 -> F
  W <s>       s emulated seconds                                          -> W
  K <key> ..  press keys, one after the other: yes, no, play, or a panel code; key+key: the second while the first is held   -> K
  P <name>    the panel as OUT/name.png (and .txt)                        -> P <path>
  N           the panel's keys                                            -> N <json: code: name>
  X           what the OS's update state holds                            -> X <json: state, got, total, blocks, auto, error, decoder>
  I           what it has written to its flash since YES                  -> I <json: erased, lowest, bytes, restarts, path of the image>
  E <s>       how long an erase takes, before the YES (a Digitone II needs about 25 s for eight and the writing)    -> E
  Q           quit

    cd vendor/digikit && uv run python ../../scripts/osup_bridge.py stock|NAME OUT        NAME: a build with out/NAME/emu/warm800M.snap

The emulator has no USB. The OS takes update messages only from its USB MIDI port (0x40120c0c: interface 2 or 4), so the bytes come in by
the DIN port's interrupt and a stub hands each one to the OS's own USB MIDI parser (0x4011f3c0). Its answers are read where the OS
packs them for USB (0x40004734). Everything between the two is the OS's code. digikit has no flash chip: an erase here takes
0.3 s, and what the OS writes is noted page by page, so that a test can compare it with the file.
"""
import json
import os
import struct
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
sys.path.insert(0, os.getcwd())                      # vendor/digikit
sys.dont_write_bytecode = True
name, OUT = sys.argv[1], os.path.abspath(sys.argv[2])
os.makedirs(OUT, exist_ok=True)
STOCK = os.path.join(ROOT, 'elektron-firmware', 'Digitone_II_OS1_12.syx')
if name == 'stock':
    SNAP, SYX = os.path.join(ROOT, 'out/T2.4a/warm/warm800M.snap'), STOCK
    os.environ['DT2_SECTIONS'] = 'out/sections/dn2-1.12'
else:
    E = os.path.join(ROOT, 'out', name, 'emu')
    SNAP, SYX = os.path.join(E, 'warm800M.snap'), os.path.join(E, 'base', name + '.syx')
    os.environ['DT2_SECTIONS'] = os.path.join(E, 'sections')
    mp = json.load(open(os.path.join(E, 'base', name + '-main.syx.map.json')))
    os.environ['DIGIKIT_UNBLOCK_EXCEPT'] = ','.join(mp[k] for k in ('ld_sem', 'dq_sem') if k in mp)
real_out, sys.stdout = sys.stdout, sys.stderr       # the emulator prints; the protocol has stdout to itself
import emu_card  # noqa: E402

if name != 'stock':
    emu_card.patch()
    emu_card.load(SNAP + '.card')
from emu import live  # noqa: E402
from unicorn import UC_HOOK_CODE  # noqa: E402
from unicorn.m68k_const import UC_M68K_REG_A7  # noqa: E402

RX_CALLBACK, USB_PARSER, USB_PUT = 0x4058E5B8, 0x4011F3C0, 0x40004734
DISPATCHER, DECODER = 0x445FB5CC, 0x4038BEC0         # MidiRpcDispatcher (its +4: OsUpgradeState), the update file's decoder
DELAY, DELAY_PEND, DELAY_SEM, DELAY_VECTOR = 0x4013492C, 0x401349B8, 0x4463FC4C, 97      # wait n microseconds: DTIM1 and its interrupt, which digikit has not
VIEW_UP_WAIT = 0x40129DB8                            # OsUpgradeStart waits here until its screen is up (2.5 s at most)
FLASH_ERASE, FLASH_WRITE = 0x401357CE, 0x401360A6    # one block, one page (T1.4)
FLASH_BLOCK, FLASH_PAGE = 0x4013620A, 0x401361F6     # how large the chip's are
RESTART = 0x400023F6                                 # after SUCCESS! REBOOTING and its three seconds
STUB = 0x46FF0000
#            link a6,#0;  pea (1).w;  pea (11,a6): the byte;  jsr USB_PARSER;  unlk a6;  rts
CODE = bytes.fromhex('4e560000' '48780001' '486e000b' '4eb9') + struct.pack('>I', USB_PARSER) + bytes.fromhex('4e5e' '4e75')
answers, part = [], bytearray()
flash = dict(erased=[], pages={}, restarts=0)

identify = live.devices.identify


def known(path, dirpath=None):                       # a build's panel is stock's
    try:
        return identify(path, dirpath)
    except BaseException:
        return identify(STOCK, dirpath)


live.devices.identify = known


class Emu(live.LiveEmulator):
    def _setup(self):
        r = super()._setup()
        m = r[0]
        uc = m.uc
        if name != 'stock':
            emu_card.attach(uc)
        m.ensure(STUB)
        uc.mem_write(STUB, CODE)
        uc.mem_write(RX_CALLBACK, struct.pack('>I', STUB))

        def wrote(uc_, addr, size, user):
            sp = uc_.reg_read(UC_M68K_REG_A7)
            _, n, p = struct.unpack('>3I', bytes(uc_.mem_read(sp, 12)))
            if not 0 < n < 0x10000:
                return
            b = bytes(uc_.mem_read(p, n))
            if b[:1] == b'\xF0':
                part.clear()
            part.extend(b)
            if b[-1:] == b'\xF7':
                answers.append(bytes(part))
                part.clear()
        uc.hook_add(UC_HOOK_CODE, wrote, begin=USB_PUT, end=USB_PUT)

        # erase: the OS's own wait, 0.3 s; write: rts, the page is noted
        uc.mem_write(FLASH_ERASE, bytes.fromhex('2f3c') + struct.pack('>I', 300000) + bytes.fromhex('4eb9') + struct.pack('>I', DELAY) + bytes.fromhex('588f' '4e75'))
        uc.mem_write(FLASH_WRITE, bytes.fromhex('4e75'))

        def longs(uc_, n):
            return struct.unpack('>%dI' % n, bytes(uc_.mem_read(uc_.reg_read(UC_M68K_REG_A7) + 4, 4 * n)))

        def erased(uc_, addr, size, user):
            flash['erased'].append(longs(uc_, 1)[0])

        def written(uc_, addr, size, user):
            at, n, p = longs(uc_, 3)
            flash['pages'][at] = bytes(uc_.mem_read(p, n))

        def restarts(uc_, addr, size, user):
            flash['restarts'] += 1
        for a, f in (FLASH_ERASE, erased), (FLASH_WRITE, written), (RESTART, restarts):
            uc.hook_add(UC_HOOK_CODE, f, begin=a, end=a)
        for a, n in (FLASH_BLOCK, 0x40000), (FLASH_PAGE, 0x200):                 # move.l #n,d0; rts
            uc.mem_write(a, bytes.fromhex('203c') + struct.pack('>I', n) + bytes.fromhex('4e75'))

        # digikit wakes every task that waits. Not these two: the wait for the update screen, and the timed one it is made of
        r[1]['unblock_skip_callers'].add(VIEW_UP_WAIT)
        r[1]['unblock_skip'].add(DELAY_SEM)
        due = []

        def delay(uc_, addr, size, user):
            us = struct.unpack('>I', bytes(uc_.mem_read(uc_.reg_read(UC_M68K_REG_A7) + 4, 4)))[0]
            due[:] = [self.emu_time() + us / 1e6]
        uc.hook_add(UC_HOOK_CODE, delay, begin=DELAY, end=DELAY)
        uc.hook_add(UC_HOOK_CODE, lambda uc_, a, n, u: uc_.mem_write(DELAY_SEM, bytes(4)), begin=DELAY_PEND, end=DELAY_PEND)    # digikit has just posted it
        deliver = self.midi.deliver

        def service(done):
            if due and self.emu_time() >= due[0] and self.midi._try(DELAY_VECTOR):
                due.clear()
            deliver()
        self.midi.taken[DELAY_VECTOR] = 0
        self.midi.service = service
        return r


emu = Emu(SNAP, syx=SYX, speed=0)
emu.start()
emu.ready.wait()
if emu.error:
    raise SystemExit('osup_bridge: ' + emu.error)


def alive():
    if emu.error or not emu.is_alive():
        raise SystemExit('osup_bridge: the emulator stopped: %s' % (emu.error or emu.stats['status']))


def until(done, secs, wall=120.0):
    """run until done() or secs of emulated time -> the emulated seconds it took"""
    t0, w0 = emu.stats['emu_s'], time.monotonic()
    while not done() and emu.stats['emu_s'] - t0 < secs:
        alive()
        if time.monotonic() - w0 > wall:
            break
        time.sleep(0.0005)
    return emu.stats['emu_s'] - t0


def rd(a, n):
    return bytes(emu._m.uc.mem_read(a, n))


def u32(a):
    return struct.unpack('>I', rd(a, 4))[0]


def state():
    s = u32(DISPATCHER + 4)
    if not 0x44000000 <= s < 0x48000000:
        return dict(state=None)
    p = u32(s + 0x24)
    text = rd(p, 64).split(b'\0')[0].decode('latin-1') if 0x40000000 <= p < 0x48000000 else ''
    return dict(state=u32(s + 4), got=u32(s + 0x14), total=u32(s + 0x18), blocks=u32(s + 0x1c), auto=rd(s + 0x20, 1)[0], error=text,
                decoder=dict(step=rd(DECODER, 1)[0], messages=u32(DECODER + 8), index=u32(DECODER + 0xc)))


KEYS = dict(yes=10, no=12, up=11, down=14, left=13, right=15)
KEYS.update((v.lower(), k) for k, v in emu.button_names.items())
until(lambda: emu.raw is not None and emu.stats['emu_s'] > 1.0, 20.0)
for line in sys.stdin:
    w = line.split()
    if not w:
        continue
    a = '?'
    if w[0] == 'M':
        answers.clear()
        emu.post_midi(bytes.fromhex(w[1]))
        t = until(lambda: answers, 40.0)
        a = 'R %s %d' % (answers.pop(0).hex() if answers else '-', 1000 * t)
    elif w[0] == 'F':
        emu.post_midi(bytes.fromhex(w[1]))
        a = 'F'
    elif w[0] == 'W':
        until(lambda: False, float(w[1]))
        a = 'W'
    elif w[0] == 'K':
        for chord in w[1:]:
            codes = [KEYS[k] if k in KEYS else int(k) for k in chord.split('+')]
            for kind, order in (('press', codes), ('release', codes[::-1])):
                for c in order:
                    emu.post(kind, c)
                    until(lambda: False, 0.12)
            until(lambda: False, 0.4)
        a = 'K'
    elif w[0] == 'P':
        path = os.path.join(OUT, w[1] + '.png')
        live.save_png(emu, path)
        a = 'P ' + path
    elif w[0] == 'X':
        a = 'X ' + json.dumps(state())
    elif w[0] == 'I':
        at = sorted(flash['pages'])
        path = os.path.join(OUT, 'flash.bin')
        with open(path, 'wb') as fh:
            fh.write(b''.join(flash['pages'][k] for k in at))
        a = 'I ' + json.dumps(dict(erased=len(flash['erased']), lowest=min(flash['erased'] + at[:1], default=None),
                                   bytes=sum(len(flash['pages'][k]) for k in at), restarts=flash['restarts'], path=path))
    elif w[0] == 'E':
        emu._m.uc.mem_write(FLASH_ERASE + 2, struct.pack('>I', int(1e6 * float(w[1]))))
        a = 'E'
    elif w[0] == 'N':
        a = 'N ' + json.dumps(emu.button_names)
    elif w[0] == 'Q':
        break
    print(a, file=real_out, flush=True)
emu.stop()
emu.join(10)
