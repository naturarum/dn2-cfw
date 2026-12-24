#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Talk to a Digitone II that runs the SM04 test build, over USB MIDI, from the Mac (the Samples page's messages,
tools/patcher/web/smpimage.js, in Python). For the owner's own unit only.

  uv run --no-project --with python-rtmidi python scripts/sm04_usb.py ports
  ... sm04_usb.py hello
  ... sm04_usb.py dsp ADDR [N]        N words of the DSP's memory (byte address, 4 a word), one peek each
  ... sm04_usb.py cf ADDR N WIDTH     the ColdFire's memory (at most 48 bytes)
  ... sm04_usb.py state               the engine's state, the machine table's entry 5, Elektron's fault record
  ... sm04_usb.py arm ADDR            arm the engine copy at ADDR (0: none)
  ... sm04_usb.py call ADDR ARG       call the place probe at ADDR

Reads (hello, dsp, cf, state) change nothing on the unit. arm and call run DSP code at the address given.
"""
import struct, sys, time
import rtmidi

HEADER = [0xF0, 0x7D, 0x44, 0x57, 0x53]
HELLO, STATUS, X, CFPEEK = 1, 5, 8, 10
PEEK, CALL, SCAN, ARM = 1, 2, 3, 4
X_TEXT = ['idle', 'waiting for the DSP', 'running', 'done', 'found', 'refused by the DSP', 'the DSP stopped answering']
ENG_AT, LOOKUP5, FAULT_AT = 0x2e5a00, 0x25d75c, 0x26ef88


def pack7(b):
    out = []
    for i in range(0, len(b), 7):
        g = b[i:i + 7]
        out.append(sum(0x40 >> j for j, x in enumerate(g) if x & 0x80))
        out += [x & 0x7F for x in g]
    return out


def unpack7(p):
    out = []
    for i in range(0, len(p), 8):
        for j in range(1, 8):
            if i + j < len(p):
                out.append(p[i + j] | (0x80 if p[i] & (0x40 >> (j - 1)) else 0))
    return bytes(out)


def message(cmd, body=()):
    return HEADER + [cmd] + pack7(list(body)) + [0xF7]


class Link:
    def __init__(self, want='Digitone'):
        self.out, self.inp = rtmidi.MidiOut(), rtmidi.MidiIn()
        self.inp.ignore_types(sysex=False, timing=True, active_sense=True)
        o = [i for i, n in enumerate(self.out.get_ports()) if want in n]
        i = [i for i, n in enumerate(self.inp.get_ports()) if want in n]
        if not o or not i:
            raise SystemExit('no %s port: out %r, in %r' % (want, self.out.get_ports(), self.inp.get_ports()))
        self.name = self.out.get_ports()[o[0]]
        self.out.open_port(o[0]); self.inp.open_port(i[0])

    def ask(self, cmd, body=(), wait=3.0, tries=3):
        msg = message(cmd, body)
        for _ in range(tries):
            while self.inp.get_message():
                pass
            self.out.send_message(msg)
            end = time.monotonic() + wait
            while time.monotonic() < end:
                m = self.inp.get_message()
                if not m:
                    time.sleep(0.001)
                    continue
                b = m[0]
                if len(b) >= 8 and b[:5] == HEADER and b[-1] == 0xF7 and b[5] & 0x40 and b[5] & 0x3F == cmd:
                    return b[6], unpack7(b[7:-1])
        raise SystemExit('the Digitone did not answer (command %d)' % cmd)

    def x(self, op, a, b=0, c=0, timeout=20.0):
        st, s = self.ask(X, [op] + list(struct.pack('>III', a, b, c)))
        t0 = time.monotonic()
        while True:
            r = dict(status=st, state=s[0], op=s[1], n=s[2])
            r['done'], r['addr'], r['value'], r['left'], r['fn'] = struct.unpack('>IIIII', s[4:24])
            if r['state'] >= 3 or time.monotonic() - t0 > timeout:
                return r
            time.sleep(0.004)
            st, s = self.ask(X)

    def dsp(self, addr, n=1):
        out = []
        for i in range(n):
            r = self.x(PEEK, addr + 4 * i, 1)
            if r['state'] != 3:
                raise SystemExit('DSP read at %#x: %s' % (addr + 4 * i, X_TEXT[r['state']] if r['state'] < 7 else r['state']))
            out.append(r['value'])
        return out

    def cf(self, addr, n=1, width=4):
        st, s = self.ask(CFPEEK, list(struct.pack('>I', addr)) + [width, n])
        if st != 0 or len(s) < n * width:
            raise SystemExit('ColdFire read at %#x: status %d' % (addr, st))
        return [int.from_bytes(s[width * i:width * i + width], 'big') for i in range(n)]

    def hello(self, cmd=HELLO):
        st, s = self.ask(cmd)
        v = struct.unpack('>IIIII', s[4:24])
        return dict(status=st, version=s[0], receiving=s[1], feed=s[2], card=s[3], cap_words=v[0], image_words=v[1],
                    received=v[2], confirmed=v[3], image_sum=v[4])


def hexes(v):
    return ' '.join('%08x' % x for x in v)


def main(a):
    if a[0] == 'ports':
        print('out', rtmidi.MidiOut().get_ports()); print('in ', rtmidi.MidiIn().get_ports()); return
    k = Link()
    print('port:', k.name)
    if a[0] == 'hello':
        print(k.hello())
    elif a[0] == 'dsp':
        at, n = int(a[1], 0), int(a[2], 0) if len(a) > 2 else 1
        v = k.dsp(at, n)
        for i in range(0, n, 8):
            print('%08x: %s' % (at + 4 * i, hexes(v[i:i + 8])))
    elif a[0] == 'cf':
        at, n, w = int(a[1], 0), int(a[2], 0), int(a[3], 0)
        print('%08x: %s' % (at, ' '.join('%0*x' % (2 * w, x) for x in k.cf(at, n, w))))
    elif a[0] == 'state':
        print('hello  ', k.hello())
        e = k.dsp(ENG_AT, 4)
        print('engine  armed %08x entry %08x notes %d refused %d' % tuple(e))
        print('lookup5 %08x' % k.dsp(LOOKUP5)[0])
        print('fault   %s' % hexes(k.dsp(FAULT_AT, 4)))
        for v in range(16):
            w = k.dsp(ENG_AT + 16 + 40 * v, 10)
            if w[0] or w[4]:
                print('voice %2d on %d mode %d pos %d frac %#x data %08x lo %d hi %d loop %d rate %08x lev %08x' % (v, *w))
    elif a[0] == 'arm':
        r = k.x(ARM, 0, 0, int(a[1], 0))
        print(X_TEXT[r['state']], r)
    elif a[0] == 'call':
        r = k.x(CALL, int(a[2], 0) if len(a) > 2 else 0, 0, int(a[1], 0))
        print(X_TEXT[r['state']], r)
    else:
        raise SystemExit(__doc__)


if __name__ == '__main__':
    main(sys.argv[1:])
