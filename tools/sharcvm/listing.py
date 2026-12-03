# SPDX-License-Identifier: GPL-2.0-or-later
"""Disassemble the stock DN2 DSP image from sharcvm's own memory, with sharcvm's decoder for instruction lengths (so
mixed 16/32/48-bit code stays in step) and digikit's renderer for the text. usage: listing.py START_SW END_SW"""
import collections
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
for p in (ROOT / "vendor/digikit/tools", ROOT / "tools/sharcvm", ROOT / "tools/dspsplice"):
    sys.path.insert(0, str(p))
import sharc_disasm  # noqa: E402
import sharcfn  # noqa: E402
import decode as D  # noqa: E402
from audit import _NoMem  # noqa: E402
from vm import VM  # noqa: E402


def lines(vm, lo, hi):
    pc = lo
    while pc < hi:
        d = D.decode_at(vm.read, pc)
        n = max(1, d.parcels)
        w = vm.read(D.sw_to_byte(pc), 2 * n)
        ins = next(sharc_disasm.disassemble(w, count=1))
        if d.form != ins.type_name:
            ins = type(ins)(offset=0, length_bytes=2 * n, type_name=d.form, fields=d.fields, raw=d.raw,
                            kind=d.kind, note=d.note)
        mn, _, _ = sharcfn.render_instruction(pc, ins, _NoMem(), set(), collections.Counter(), [])
        yield pc, w.hex(), mn
        pc += n


if __name__ == "__main__":
    vm = VM()
    vm.load_dn2()
    for pc, h, mn in lines(vm, int(sys.argv[1], 0), int(sys.argv[2], 0)):
        print(f"{pc:08x}  {h:12s}  {mn}")
