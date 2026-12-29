#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""scripts/smd_rows.py for a build with MULTI beside SAMPLER (notes/MSM1 6; the check of notes/SMP13 6 again): the OS's
own routines asked exhaustively in the build's booted machine and compared with a booted build without either machine.

  slots     0x400dc18e(slot, type, filter): the five stock machines as without the sampler; SAMPLER its seven rows,
            MULTI its five, neither any other SYN row, their other slots WaveTone's
  has       SoundParameterSet::vslot21: no stock machine has a row of either; each has its own and none of the other's
  reload    the type the loop behind Reload Page gives every row: SAMPLER's rows 5, MULTI's 6, every other as before

  cd vendor/digikit
  uv run python ../../scripts/msa_rows.py MS01 [REF]
"""
import os
import pickle
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import smd_rows as R  # noqa: E402

SAMPLER, MULTI = range(0x156, 0x15d), range(0x15d, 0x162)


def main():
    if sys.argv[1] == '--answers':
        return R.main()
    new = sys.argv[1]
    ref = sys.argv[2] if len(sys.argv) > 2 else 'DW04'
    # one emulator at a time (a longer check may be running beside this)
    n, r = (pickle.loads(R.ask(*x).communicate()[0].split(b'ANSWERS', 1)[1]) for x in ((new, new, range(7)), (ref, ref, range(5))))
    ok = True

    def check(name, cond, row=''):
        nonlocal ok
        ok = ok and bool(cond)
        print(('ok   ' if cond else 'FAIL ') + name, row, flush=True)

    a, b = n['slots'], r['slots']
    diff = {k: (hex(b[k]), hex(a[k])) for k in b if a[k] != b[k]}
    check('slots: %d answers for the five stock machines, as without the sample machines' % len(b), not diff,
          'differ (type, slot): %s' % sorted({(t, s) for s, t, f in diff}) if diff else '')
    for name, t, slots, rows in (('SAMPLER', 5, (25, 26, 28, 29, 30, 31, 32), SAMPLER), ('MULTI', 6, (25, 26, 28, 29, 32), MULTI)):
        syn = {s: a[(s, t, 0)] for s in range(25, 65) if a[(s, t, 0)]}
        check('slots: %s has its %d rows and no other SYN row' % (name, len(rows)), syn == dict(zip(slots, rows)), {k: hex(v) for k, v in syn.items()})
        check('slots: %s\'s other slots are WaveTone\'s' % name,
              all(a[(s, t, f)] == b[(s, 1, f)] for s in range(101) if not 25 <= s <= 64 for f in range(6)))
        check('slots: %s\'s SYN rows are the same with every filter' % name, all(a[(s, t, f)] == a[(s, t, 0)] for s in range(25, 65) for f in range(6)))
    a, b = n['has'], r['has']
    ours = set(SAMPLER) | set(MULTI)
    bad = {t: sorted(hex(x) for x in (a[t] ^ b[t]) & ours) for t in b}
    other = {t: sorted(hex(x) for x in (a[t] ^ b[t]) - ours) for t in b if (a[t] ^ b[t]) - ours}
    check('has: no stock machine has a row of SAMPLER\'s or MULTI\'s', not any(bad.values()), bad if any(bad.values()) else 'other differences: %s' % other)
    check('has: SAMPLER has all of its rows and none of MULTI\'s', set(SAMPLER) <= a[5] and not set(MULTI) & a[5], sorted(hex(x) for x in a[5] & ours))
    check('has: MULTI has all of its rows and none of SAMPLER\'s', set(MULTI) <= a[6] and not set(SAMPLER) & a[6], sorted(hex(x) for x in a[6] & ours))
    check('has: beyond their own rows SAMPLER and MULTI have the same (WaveTone\'s)', a[5] - ours == a[6] - ours == b[1] | (a[1] - b[1]) - ours,
          sorted(hex(x) for x in (a[5] ^ a[6]) - ours))
    a, b = n['reload'], r['reload']
    d = {hex(k): (b[k], a[k]) for k in b if a[k] != b[k] and k not in ours}
    check('reload: SAMPLER\'s rows 5, MULTI\'s 6, every other row as without them', not d and all(a[k] == 5 for k in SAMPLER) and all(a[k] == 6 for k in MULTI),
          (d, {hex(k): a[k] for k in ours}))
    print('PASS' if ok else 'FAIL', new)
    return ok


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
