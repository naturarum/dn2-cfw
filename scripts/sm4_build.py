#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""SM4 (notes/SMP2-large-pool-probe.md): sample-store 0.2 (0.1 with the memory check of the DSP's upper DDR and the
DSP made to forget its pool on CLEAR) with sample-machine 0.1, built and linked as scripts/sm2_build.py builds SM2,
into out/SM4. For the ColdFire emulator and scripts/sm4_unit.py, and as the link record that pins the two mods for
the unit build SM02 (scripts/pack_build.py). Stock DSP: never a firmware to flash.

    venv/bin/python scripts/sm4_build.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import sm2_build  # noqa: E402

if __name__ == '__main__':
    sm2_build.main('SM4', '0.2')
