#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""SM9 (notes/SMP9-send-and-lfo.md): sample-store 0.7's real code (digikit's emulator) against the real SM6A DSP in
sharcvm, with scripts/sm8_unit.py's stand-ins (the kernel calls, the +Drive, the link port). The loader task's body
is run by the harness whenever the mod gave it work: after a WRITE as well as for a load.

  cd vendor/digikit
  DT2_SYX=../../out/SM2/SM2.syx DT2_SECTIONS=../../out/SM2/emu/sections uv run python ../../scripts/sm9_unit.py

  usb       HELLO answers version 7; every WRITE is answered at once with the writing flag and the words received
            unchanged, and nothing is on the card yet; a WRITE or an END while it is being written is answered busy
            and changes nothing; the task then writes the piece, and STATUS shows it received and the flag clear;
            at the end the card holds the pool in its byte order, the header 'DWS3', the directory in RAM;
  error     a piece the card refuses: the task leaves it not taken (received unchanged, the +Drive's error in the
            answer), the same piece sent again is taken;
  load      SM8's: after END the load over the link, DONE, the pool word for word, a SAMPLE note bit for bit;
  boot, guard, verify, stall   SM8's, on the card this send left (the loader task's loop changed in 0.7);
  prof      PROF counts the frames by the priority of the current task (TCB+8 its ready list), the +Drive lock's
            holder and first waiter by priority; PROF 1 starts again from zero;
  knobs     a SAMPLE voice's frame words are the raw knob plus what the modulation added to the smoothed word (the
            rounded 16.16 state), clipped to 0..0x7fff; a voice of another machine is left as it was.
"""
import json
import os
import struct
import sys

os.environ['SM_UNIT_BUILD'] = os.environ.get('SM_UNIT_BUILD', 'SM9')
os.environ.setdefault('SM_UNIT_DSP', 'SM6A')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import sm8_unit as B  # noqa: E402

U, U5, V4, S = B.U, B.U5, B.V4, B.S
SECTOR0, IMG, M, PIECE = B.SECTOR0, B.IMG, B.M, B.PIECE
CUR, RL0, LOCK = 0x4664bcdc, 0x4664bc9c, 0x4667bd00
FAKE_TCB = 0x46834000                       # three fake control blocks above the loader's own


def main():
    res, ok = {}, True

    def check(name, cond, row):
        nonlocal ok
        ok = ok and bool(cond)
        res[name] = dict(row, ok=bool(cond))
        print(('ok   ' if cond else 'FAIL ') + name, json.dumps(row, default=str)[:480], flush=True)

    samples = V4.test_samples() + [([((i * 31337) % 50001) - 25000 for i in range(9000)], 1.0, "BIG")]
    pool = V4.pool_bytes(samples)
    pool += bytes(-len(pool) % 4)
    words = U.words_of(pool)
    dsp = B.dsp_new()
    rig = B.Rig(dsp=dsp)
    cf = rig.cf

    # --- usb: each piece answered at once, written by the task ---
    hello = cf.sysex(1)
    begin = cf.sysex(2, struct.pack('>I', len(words)))
    rows, good = [], True
    pieces = list(range(0, len(words), PIECE))
    for n, off in enumerate(pieces):
        w = words[off:off + PIECE]
        msg = struct.pack('>I', off) + struct.pack('>%dH' % len(w), *w)
        writes0 = len(cf.card_writes)
        a = cf.sysex(3, msg)
        row = dict(off=off, status=a['status'], flags=a['rx_on'], received=a['rx_have'],
                   card_writes_before_task=len(cf.card_writes) - writes0)
        if n == 1:                          # while it is being written: the same piece again, and END
            again = cf.sysex(3, msg)
            end_early = cf.sysex(4, struct.pack('>I', sum(words) & M))
            row.update(again=again['status'], again_flags=again['rx_on'], end_early=end_early['status'],
                       writes_meanwhile=len(cf.card_writes) - writes0)
            good = good and again['status'] == 5 and end_early['status'] == 5 and row['writes_meanwhile'] == 0
        rig.run_task()
        st = cf.sysex(5)
        row.update(after_status=st['status'], after_flags=st['rx_on'], after_received=st['rx_have'])
        good = good and (a['status'] == 0 and a['rx_on'] == 3 and a['rx_have'] == off and row['card_writes_before_task'] == 0
                         and st['rx_on'] == 1 and st['rx_have'] == off + len(w))
        rows.append(row)
    end = cf.sysex(4, struct.pack('>I', sum(words) & M))
    hdr = cf.card.get(SECTOR0, b'')
    on_card = B.card_image(cf.card, len(pool))
    ram = bytes(cf.uc.mem_read(IMG, 2 * 1028))
    want_dir = struct.pack('>1028H', *words[:1028])
    check('usb', hello['version'] == 7 and begin['status'] == 0 and good and end['status'] == 0
          and hdr[:4] == b'DWS3' and struct.unpack('>4I', hdr[4:20]) == (3, len(words), sum(words) & M, 0)
          and on_card == pool and ram == want_dir,
          dict(version=hello['version'], pieces=len(pieces), first=rows[0], second=rows[1], last=rows[-1], end=end['status'],
               header=hdr[:20].hex(), card_equal=on_card == pool, directory_in_ram=ram == want_dir))

    # --- error: the card refuses one piece (a fresh machine) ---
    dE = B.dsp_new()
    rE = B.Rig(dsp=dE)
    cE = rE.cf
    cE.sysex(2, struct.pack('>I', len(words)))
    w0 = words[:PIECE]
    m0 = struct.pack('>I', 0) + struct.pack('>%dH' % len(w0), *w0)
    cE.sysex(3, m0)
    cE.card_fail = True
    rE.run_task()
    cE.card_fail = False
    s1 = cE.sysex(5)
    a2 = cE.sysex(3, m0)
    rE.run_task()
    s2 = cE.sysex(5)
    check('error', s1['rx_have'] == 0 and s1['rx_on'] == 1 and s1['card'] != 0 and a2['status'] == 0
          and s2['rx_have'] == len(w0) and s2['card'] == 0
          and B.card_image(cE.card, 2 * len(w0)) == pool[:2 * len(w0)],
          dict(after_refused=dict(received=s1['rx_have'], flags=s1['rx_on'], card=s1['card']), again=a2['status'],
               after_again=dict(received=s2['rx_have'], card=s2['card'])))

    # --- load: as SM8's, from the send above ---
    n, st = rig.pump()
    sym = {k: int(v, 16) for k, v in dsp.info['symbols'].items()}
    ref, _ = S.make(B.S2.REF)
    pool_ok = dsp.d.vm.read(V4.POOL, len(pool)) == pool
    p1 = V4.play(dsp.d, ref, sym, pool, {13: (60 << 8, V4.K(samp=4))}, 60)
    flag_after = struct.unpack('>I', cf.card.get(SECTOR0, bytes(512))[16:20])[0]
    check('load', st['state'] == 'DONE' and st['sent'] == len(pool) and st['vsum'] == sum(words) & M and pool_ok
          and flag_after == 0 and p1['mismatches'] == 0 and p1['peak'] > 0.1,
          dict(frames=n, state=st['state'], sent=st['sent'], pool_equal=pool_ok, mark_after=flag_after,
               play_mismatches=p1['mismatches'], peak=p1['peak']))

    # --- boot, guard, verify, stall: SM8's, on the card this send left ---
    card = dict(cf.card)
    d2 = B.dsp_new()
    r2 = B.Rig(card=dict(card), dsp=d2)
    r2.cf.call('smps_card_ready', 0)
    st0 = r2.ld()
    n2, st2 = r2.pump()
    check('boot', r2.calls.count('create') == 1 and st0['state'] == 'WAITDSP' and st2['state'] == 'DONE'
          and bytes(r2.uc.mem_read(IMG, 2 * 1028)) == want_dir and d2.d.vm.read(V4.POOL, len(pool)) == pool,
          dict(created=r2.calls.count('create'), first_state=st0['state'], state=st2['state'], frames=n2))
    c3 = dict(card)
    h = bytearray(c3[SECTOR0])
    h[16:20] = struct.pack('>I', 1)
    c3[SECTOR0] = bytes(h)
    d3 = B.dsp_new()
    r3 = B.Rig(card=c3, dsp=d3)
    r3.cf.call('smps_card_ready', 0)
    held = r3.ld()['state']
    for _ in range(30):
        r3.cf.call('smps_frame', 0xa80, U.TX_BUF)
    still, sent_held = r3.ld()['state'], len(r3.bytes)
    ld1 = U5.raw(r3.cf, U5.ours(13, b'\x01'))
    n3, st3 = r3.pump()
    check('guard', held == 'HELD' and still == 'HELD' and sent_held == 0 and ld1[1] == 0 and st3['state'] == 'DONE'
          and d3.d.vm.read(V4.POOL, len(pool)) == pool,
          dict(at_power_on=held, after_30_frames=still, sent_while_held=sent_held, load_status=ld1[1], state=st3['state']))
    c4 = dict(card)
    sec = SECTOR0 + 1 + 3
    bb = bytearray(c4[sec])
    bb[100] ^= 0x5A
    c4[sec] = bytes(bb)
    r4 = B.Rig(card=c4, dsp=B.dsp_new())
    r4.cf.call('smps_card_ready', 0)
    n4, st4 = r4.pump()
    mark4 = struct.unpack('>I', r4.cf.card.get(SECTOR0, bytes(512))[16:20])[0]
    check('verify', st4['state'] == 'FAILED' and B.LD[st4['why']] == 'VERIFY' and mark4 == 1,
          dict(state=st4['state'], step=B.LD[st4['why']], mark=mark4))
    r5 = B.Rig(card=dict(card), dsp=B.dsp_new())
    code = bytes(r5.uc.mem_read(r5.task, 0x400))
    i5 = code.find(b'\x4e\x40')                 # trap #0 (the yield): a NOP, no scheduler in the harness
    r5.uc.mem_write(r5.task + i5, b'\x4e\x71')
    r5.ready = False
    r5.cf.call('smps_card_ready', 0)
    n5, st5 = r5.pump(limit=4000)
    check('stall', i5 >= 0 and st5['state'] == 'FAILED' and B.LD[st5['why']] == 'STREAM' and st5['sent'] == 0,
          dict(state=st5['state'], step=B.LD[st5['why']], sent=st5['sent'], frames=n5))

    # --- prof ---
    uc = cf.uc
    tcb = {p: FAKE_TCB + 0x100 * i for i, p in enumerate((6, 2, 7))}
    for p, t in tcb.items():
        uc.mem_write(t + 8, struct.pack('>I', RL0 + 4 * p))
    U5.raw(cf, U5.ours(14, b'\x01'))
    uc.mem_write(CUR, struct.pack('>I', tcb[6]))
    uc.mem_write(LOCK, struct.pack('>III', tcb[2], tcb[7], tcb[7]))
    for _ in range(40):
        cf.call('smps_frame', 0xa80, U.TX_BUF)
    uc.mem_write(CUR, struct.pack('>I', tcb[7]))
    uc.mem_write(LOCK, struct.pack('>III', 0, 0, 0))
    for _ in range(10):
        cf.call('smps_frame', 0xa80, U.TX_BUF)
    uc.mem_write(CUR, struct.pack('>I', 0x12345678))      # not a task the harness knows: "not known"
    for _ in range(5):
        cf.call('smps_frame', 0xa80, U.TX_BUF)
    pr = U5.raw(cf, U5.ours(14))
    b = bytes(pr[2])
    frames = struct.unpack('>I', b[:4])[0]
    prio = struct.unpack('>16I', b[4:68])
    held = struct.unpack('>I', b[68:72])[0]
    wait = struct.unpack('>16H', b[72:104])
    hold = struct.unpack('>16H', b[104:136])
    reset = U5.raw(cf, U5.ours(14, b'\x01'))
    rb = bytes(reset[2])
    check('prof', pr[1] == 0 and len(b) == 136 and frames == 55 and prio[6] == 40 and prio[7] == 10 and prio[15] == 5
          and sum(prio) == 55 and held == 40 and hold[2] == 40 and wait[7] == 40 and sum(wait) == 40
          and struct.unpack('>I', rb[:4])[0] == 0 and sum(struct.unpack('>16I', rb[4:68])) == 0,
          dict(frames=frames, by_priority={i: v for i, v in enumerate(prio) if v}, held=held,
               held_by={i: v for i, v in enumerate(hold) if v}, waited_by={i: v for i, v in enumerate(wait) if v},
               after_reset=struct.unpack('>I', rb[:4])[0]))
    uc.mem_write(CUR, struct.pack('>I', 0))

    # --- knobs ---
    F = U.TX_BUF
    def put16(a, v):
        uc.mem_write(a, struct.pack('>H', v & 0xffff))
    def get16(a):
        return struct.unpack('>H', bytes(uc.mem_read(a, 2)))[0]
    cases = [  # raw, smoothed (16.16 state), modulated word -> want
        (17376, 17376 << 16, 17376, 17376),            # no modulation: the raw knob
        (17376, 15000 << 16, 15000 + 1000, 18376),     # gliding, an LFO adding 1000: raw + 1000
        (17376, 17376 << 16, 0, 0),                    # stock clipped at 0: raw - smoothed = 0
        (1000, 1000 << 16, 0, 0),                      # an LFO taking 5000 off, saturated at 0 by stock: 0
        (30000, 30000 << 16, 0x7fff, 0x7fff),          # up to stock's ceiling
        (32000, 20000 << 16, 0x7fff, 0x7fff),          # raw + share above the ceiling: clipped
        (100, (100 << 16) + 0x8000, 101, 100),         # the state rounds up: no share
        (100, (100 << 16) + 0x7fff, 100, 100),         # the state rounds down: no share
    ]
    v, other = 3, 4
    put16(F + 0x94 + 2 * v, 5)
    put16(F + 0x94 + 2 * other, 1)
    for k, (raw, smo, mod, _) in enumerate(cases):
        put16(0x80003b12 + 0xca * v + 2 * (25 + k), raw)
        i = 42 + 101 * v + k
        uc.mem_write(0x8000de60 + 4 * i, struct.pack('>I', smo))
        put16(0x800068e4 + 2 * i, mod)
        put16(F + 0xda + 0x92 * other + 2 * k, 1234 + k)
        put16(0x80003b12 + 0xca * other + 2 * (25 + k), 9999)
    cf.call('smps_frame', 0xa80, U.TX_BUF)
    got = [get16(F + 0xda + 0x92 * v + 2 * k) for k in range(8)]
    got_other = [get16(F + 0xda + 0x92 * other + 2 * k) for k in range(8)]
    want = [c[3] for c in cases]
    check('knobs', got == want and got_other == [1234 + k for k in range(8)],
          dict(sample_voice=got, want=want, other_machine=got_other))

    res['verdict'] = 'PASS' if ok else 'FAIL'
    print(res['verdict'])
    json.dump(res, open(os.path.join(B.ROOT, 'out', U.BUILD, 'sm9_unit.json'), 'w'), indent=1, default=str)
    return ok


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
