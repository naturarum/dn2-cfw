#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""SM5 (notes/SMP2-large-pool-probe.md 8): sample-store 0.3 (0.2 with X: peek, call and scan through the link, for
the code-place probe) with sample-machine 0.1, built and linked as scripts/sm2_build.py builds SM2, into out/SM5.
For scripts/sm5_unit.py, and as the link record that pins the two mods for the unit build SM03
(scripts/pack_build.py). Stock DSP: never a firmware to flash.

    venv/bin/python scripts/sm5_build.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import sm2_build  # noqa: E402

if __name__ == '__main__':
    sm2_build.main('SM5', '0.3')
