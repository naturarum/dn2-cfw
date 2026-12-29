#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The public sample store (out/SMH, built without SMP_TEST) on the emulated unit of scripts/sme_rig.py: it refuses the test messages (CFPEEK 10,
CARD 11, PROF 14, X 8) as it refuses a command that does not exist, with no bytes at all, and does the ordinary things. The rest of its code is SMHT's,
which scripts/mu_unit.py and scripts/sme_unit.py test.

    cd vendor/digikit && SM_UNIT_BUILD=SMH DT2_SYX=../../out/SM2/SM2.syx DT2_SECTIONS=../../out/SM2/emu/sections uv run python ../../scripts/mu_public.py
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
os.environ.setdefault('SM_UNIT_BUILD', 'SMH')
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), 'tools/dspsplice')]
sys.dont_write_bytecode = True
import sme_rig as R  # noqa: E402

TESTS = {'CFPEEK': (10, struct.pack('>IBB', 0x40000400, 4, 4)), 'CARD': (11, struct.pack('>IBB', 0x7c0000, 0, 0)), 'PROF': (14, b''), 'X': (8, b'\x01' + struct.pack('>III', 0x2e5ac8, 1, 0))}
r = R.Rig(dsp=R.FastDsp())
r.boot()
r.up()
hello = r.ask(1)
none = r.ask(63)
got = {k: r.ask(c, b) for k, (c, b) in TESTS.items()}
ok = none == (1, b'') and all(v == none for v in got.values()) and hello[0] == 0 and len(hello[1]) > 40
print('PASS' if ok else 'FAIL', os.environ['SM_UNIT_BUILD'], dict(unknown_command=none, **{k: (v[0], len(v[1])) for k, v in got.items()}, hello=(hello[0], len(hello[1]))))
sys.exit(0 if ok else 1)
