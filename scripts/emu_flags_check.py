#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Places in a build where the ColdFire emulator (digikit's patched Unicorn 2.1.4) works out a wrong flag. The chip does not.

QEMU ends a piece of translated code where the next instruction would start in the last 32 bytes of a 4 KB page. Under an
instruction limit (the slices of scripts/sme_rig.py) the flags of a BTST, BCHG, BCLR or BSET that is the last instruction before
that place get lost: the branch behind it goes by the flags of the instruction before (measured 29 Dec 2026: page offsets 0xfdc and
0xfde only, 5,120 runs). mu_unit.py's `listen` failed so in a build whose lacks() had its `btst d1,d2` there.

    cd vendor/digikit; uv run python ../../scripts/emu_flags_check.py SMJT       (one build a call)

names the functions of our mods with such a place. A FAIL in one of them counts only when it stays after the code has moved.
"""
import bisect
import os
import re
import subprocess
import sys
import tempfile



def places(r):
    """-> [(address, instruction, function)] of a rig's build"""
    LO = next(w for w in (0x47700000, 0x47E00000) if any(':' in n and w <= a < w + 0x100000 for n, a in r.cf.mp.items()))      # the mods' window: low (FB1) or top
    sym = {a: n for n, a in r.cf.mp.items() if ':' in n and LO <= a < LO + 0x100000}
    code = sorted(sym)
    end = (code[-1] | 0xFFF) + 1
    out = []
    with tempfile.NamedTemporaryFile(suffix='.bin') as f:
        f.write(bytes(r.cf.uc.mem_read(LO, end - LO)))
        f.flush()
        for page in range(LO, end, 0x1000):
            edge, hit = page + 0xFE0, {}
            i = bisect.bisect_right(code, edge)
            # from the functions before it: linear disassembly falls into step within some instructions
            for a in [x for x in code[max(0, i - 3):i] if edge - x < 0x3000] or [edge - 0x60]:
                p = subprocess.run(['m68k-elf-objdump', '-D', '-z', '-b', 'binary', '-m', 'm68k:isa-c:emac', '--adjust-vma=%#x' % LO, '--start-address=%#x' % a,
                                    '--stop-address=%#x' % (edge + 10), f.name], capture_output=True, text=True)
                if p.returncode or p.stderr:
                    raise RuntimeError(p.stderr)
                s = p.stdout
                rows = [(int(m[1], 16), m[2]) for m in re.finditer(r'^ *([0-9a-f]+):\t[0-9a-f ]+\t(.*)$', s, re.M)]
                if len(rows) < 2:
                    raise RuntimeError('nothing disassembled at %#x' % a)
                for (x, ins), (nx, _) in zip(rows, rows[1:]):
                    if x < edge <= nx and re.match(r'b(tst|chg|clr|set)', ins):
                        hit[x] = re.sub(r'\s+', ' ', ins)
            for x, ins in hit.items():
                j = bisect.bisect_right(code, x) - 1
                out.append((x, ins, sym[code[j]] if j >= 0 else '?'))
    return out


if __name__ == '__main__':
    os.environ['SM_UNIT_BUILD'] = sys.argv[1]
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import sme_rig as R
    p = places(R.Rig(card={}, dsp=R.FastDsp()))
    print('%s: %s' % (sys.argv[1], 'no such place' if not p else '; '.join('%#x %s in %s' % x for x in p)))
