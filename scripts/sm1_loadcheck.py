#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""SM1 (notes/SMP1-sample-machine-plan.md, step 3): does a stored sound of machine type 5 load as type 5?

    cd vendor/digikit && uv run python ../../scripts/sm1_loadcheck.py SNAP [SNAP ...]

The emulator's +Drive is empty, so a project cannot be saved and loaded through the menus (notes/T6.5), and the OS's
sound loader FUN_400dd34e(live sound, stored sound) cannot be host-called whole (its name copy reaches the heap and
faults outside a task). This runs the loader's own instructions for the machine type instead, 0x400dd3e6 to
0x400dd42a in each snapshot's image (the bound `moveq #6,d2` at 0x400dd3ea, the stored type at stored + 0xf4, the
test, the store to live sound + 0xde), with a2 the live sound, a3 the stored one and a0 the table the code has in a0
there (0x401fd4c0), on scratch records, for the stored types 0..7 and 0xff. Stock keeps 0..4 (type + 1 < 6) and
turns the rest into 0; sample-machine 0.1 sets the bound to 7. Nothing is written to a snapshot file.
"""
import json
import os
import struct
import sys

DIGIKIT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'vendor', 'digikit')
sys.path.insert(0, DIGIKIT)

LOAD, BOUND_AT = 0x400dd34e, 0x400dd3ea
STORED, LIVE = 0x10100000, 0x10102000


def main():
    from emu import snapshot, harness
    out = {}
    for snap in sys.argv[1:]:
        m, extra, regs = snapshot.restore(snap)
        uc = m.uc
        m.ensure(STORED)
        m.ensure(LIVE)
        bound = bytes(uc.mem_read(BOUND_AT, 2)).hex()
        res = {}
        from unicorn import m68k_const as mc
        for t in list(range(8)) + [0xff]:
            rec = bytearray(0x400)
            struct.pack_into('>I', rec, 4, 3)
            rec[0xf4] = t
            uc.mem_write(STORED, bytes(rec))
            uc.mem_write(LIVE, b'\0' * 0x48b)
            uc.reg_write(mc.UC_M68K_REG_A0, 0x401fd4c0)
            uc.reg_write(mc.UC_M68K_REG_A2, LIVE)
            uc.reg_write(mc.UC_M68K_REG_A3, STORED)
            uc.emu_start(0x400dd3e6, 0x400dd42a, count=200)
            res[t] = (1, uc.mem_read(LIVE + 0xde, 1)[0])
        out[snap] = {'bound_bytes': bound, 'stored_type -> (ok, live type)': {str(k): v for k, v in res.items()}}
        print(os.path.basename(os.path.dirname(os.path.dirname(snap))), 'bound', bound, {k: v[1] for k, v in res.items()},
              'ok' if all(v[0] == 1 for v in res.values()) else 'a load failed')
    if '--json' in sys.argv:
        pass
    json.dump(out, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'out', 'SM1', 'loadcheck.json'), 'w'), indent=1)


if __name__ == '__main__':
    main()
