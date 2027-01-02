#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Another project loads while the sampler saves the list of the one before (commit in sample-store-dn2/store.c). commit() puts the project's name and the changed parts of
its list into one transaction; when the new project's list came in between, it went in under the old name. After a power cut the old project then had slots of the new one.

mu_unit.py samename cuts the power at every write, but loads the project at one moment only; whether that one meets the fault depends on the build's timing. Here the
moment varies: the loader is stopped every STEP instructions from the start of the save until its transaction is in the journal, and the project loads there. Then the power goes after each transaction.

    cd vendor/digikit; uv run python ../../scripts/project_change_unit.py
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import mu_unit as MU  # noqa: E402
import sme_unit as SU  # noqa: E402
import sme_rig as R  # noqa: E402
import verify_msm1 as VS  # noqa: E402

MU.R, MU.SU, MU.VS, SU.R = R, SU, VS, R
STEP = 400
A, B, BIG = b'PROJ A', b'PROJ B', MU.MULTI + 1
WAS, WILL = {1}, {1, 9}                 # A's slots on the +Drive, and with the change that is being saved
fails = []


def check(what, ok, got=None):
    print(('ok   ' if ok else 'FAIL ') + what + ('' if ok or got is None else '  %s' % (got,)), flush=True)
    if not ok:
        fails.append(what)


def prepare():
    """A in project 1 with one slot, B in project 2 with slot 2 and a multi-sample's, A active -> rig, B's stored project, a sample for A's change"""
    r = MU.fresh()
    a, b, c = [r.put(R.pattern(3000 + 500 * k, k), 'S%d' % k) for k in range(3)]
    m = MU.put(r, MU.one(40000, 5, 'BIG'), 'BIG')
    P, stored = SU.Proj(r), None
    for slot, name, pairs in ((2, B, ((2, b), (BIG, m))), (1, A, ((1, a),))):
        r.project(slot, name)
        r.cf.call('smps_project_new')
        r.settle()
        r.assign(*pairs)
        r.settle()
        st = bytearray(SU.make_stored({(0, 0): (5, 0x0100)}))
        st[8:24] = name.ljust(16, b'\0')
        P.load(bytes(st))
        f = P.save()
        for i in range(0xc3e000 // 512):              # the project's own file has its list too: what A comes back with once B is the active one
            r.cf.card[((slot + 11) << 15) + i] = f[512 * i:512 * i + 512]
        stored = stored or f
    r.settle(first=2100)                # until the store knows A's place
    return r, P, stored, c


def journal(log):
    """the numbers of the writes that put a transaction into the journal"""
    return [i for i, (_, d) in enumerate(log) if d[:4] == b'DWSJ']


def change(r, P, stored, c, start, at):
    """A's slot 9 is set, and B loads AT slices into the save -> the writes, or None: the transaction was in the journal before"""
    r.cf.card = dict(start)
    r.project(1, A)
    MU.again(r)
    P.load(stored)
    r.wlog, r.slice = [], STEP
    r.assign((9, c))
    for _ in range(3000):
        if r.state()['step'] == 'saving':
            break
        r.run()
    else:
        raise RuntimeError('the save does not begin: %s' % r.state())
    r.run(at)
    if journal(r.wlog):
        r.slice = 0
        return None
    P.unpack()
    r.uc.mem_write(R.OS_NAME, B.ljust(16, b'\0'))
    r.uc.mem_write(R.OS_SLOT, struct.pack('b', 2))
    r.slice = 0
    r.run(5)
    r.settle()
    log, r.wlog = r.wlog, None
    return log


def after_cut(r, start, log, k):
    """the power goes after write K, and A is the OS's project -> A's slots"""
    card = dict(start)
    for sec, d in log[:k + 1]:
        for q in range(len(d) // 512):
            card[sec + q] = d[512 * q:512 * q + 512]
    r.cf.card = card
    r.project(1, A)
    MU.again(r)
    return set(r.slots())


def main():
    if not R.MULTI:                     # B's slot 1,025 is what shows the fault
        print('FAIL: the rig knows the slots of multi-samples only in a build named SMH.., SMJ.. or FB1.. (SM_UNIT_BUILD)')
        return 1
    r, P, stored, c = prepare()
    start, seen, bad, at = dict(r.cf.card), {}, [], 0
    while True:
        log = change(r, P, stored, c, start, at)
        if log is None:
            break
        for k in journal(log):
            what = tuple(log[:k + 1])
            if what not in seen:
                seen[what] = after_cut(r, start, log, k)
            if seen[what] not in (WAS, WILL):
                bad.append((at, k, sorted(seen[what])))
        at += 1
    check('the project changes at each of %d moments of a save: after a power cut project A has its own slots' % at, not bad and at >= 10 and seen, [at, len(seen), bad[:6]])
    print('PASS' if not fails else 'FAIL: ' + ', '.join(fails))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
