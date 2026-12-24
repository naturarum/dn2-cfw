#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""SM6 (notes/SMP6-sample-page-and-one-build.md): sample-store 0.4's real code (digikit's emulator, as
scripts/sm2_unit.py runs it) against the real SM4A DSP image in sharcvm.

  cd vendor/digikit
  DT2_SYX=../../out/SM2/SM2.syx DT2_SECTIONS=../../out/SM2/emu/sections uv run python ../../scripts/sm6_unit.py

  usb      HELLO answers version 4 and 16 MB; a 'DWS2' pool of three named samples sent: every answer OK, the image
           in the mod's region (0x46800000), the header 'DWS2' and the image on the card;
  feed     pumped: DONE, the DSP's pool at 0x84000000 word for word the pool;
  knobs    a voice slot of type 5 in the frame: its eight knob words are the raw row's after smps_frame, whatever
           the smoothed frame held; a slot of another type is left as it was;
  unarmed  the machine lookup's entry 5 is 0 and no engine runs;
  arm      a place's probe through X (seven places), then X's arm for each engine copy: DONE, the DSP's answer
           'ARM1', entry 5 is 5; a note then plays bit for bit the model of verify_smp4.py (forward, and a
           reverse loop with STRT, LEN and LOOP);
  disarm   arm with address 0: entry 5 is 0;
  boot     a fresh machine and DSP with the card as left: the image loads and feeds by itself; nothing is armed;
  old card a card with SM01's 'DWS1' header: not read, no feed, the names' directory cleared;
  memory   the memory check passes on good memory (reading back with peeks), after which the image is fed again (one
           of its areas lies inside the pool), and fails with an address bit dead.
"""
import json
import os
import struct
import sys

os.environ.setdefault('SM_UNIT_BUILD', 'SM6')
os.environ.setdefault('SM_UNIT_DSP', 'SM4A')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import sm2_unit as U  # noqa: E402
import sm4_unit as U4  # noqa: E402
import sm5_unit as U5  # noqa: E402
import verify_smp3 as S3  # noqa: E402
import verify_smp4 as V4  # noqa: E402
import build as B  # noqa: E402

S, S2, ROOT = U.S, U.S2, U.ROOT
S.POOL = V4.POOL                    # S.make maps a piece of the upper DDR
IMG, CAP = 0x46800000, 0x800000
ARM = 4
M = 0xffffffff


def fresh(card=None):
    """a machine whose region page exists for the card stand-in's own write (the emulator maps a page of the free DDR
    at the code's first access, and the stand-in writes from outside the code)"""
    cf = U.CF(card=card)
    try:
        cf.uc.mem_write(IMG, bytes(4))
    except Exception:
        cf.uc.mem_map(IMG, 0x100000)
    return cf


def dsp_new(dead_bit=None):
    dsp = U.DSP()
    S.map_big(dsp.d.vm, U4.AREAS, size=4 * U4.WORDS, dead_bit=dead_bit)
    return dsp


def main():
    res, ok = {}, True
    pool = V4.pool_bytes(V4.test_samples())
    words = U.words_of(pool)
    sym = None

    def check(name, cond, row):
        nonlocal ok
        ok = ok and bool(cond)
        res[name] = dict(row, ok=bool(cond))
        print(('ok   ' if cond else 'FAIL ') + name, json.dumps(row, default=str)[:420], flush=True)

    # usb and card
    cf = U.CF()
    hello = cf.sysex(1)
    log = U.send_image(cf, words)
    ram = bytes(cf.uc.mem_read(IMG, 2 * len(words)))
    hdr = cf.card.get(U.SECTOR0, b'')
    on_card = b''.join(cf.card.get(U.SECTOR0 + 1 + i, bytes(512)) for i in range((2 * len(words) + 511) // 512))[:2 * len(words)]
    want = struct.pack('>%dH' % len(words), *words)
    check('usb', hello['version'] == 4 and hello['cap'] == CAP and all(x and x['status'] == 0 for x in log) and ram == want,
          dict(version=hello['version'], cap=hello['cap'], messages=len(log), image_words=len(words), ram_equal=ram == want))
    check('card', hdr[:4] == b'DWS2' and struct.unpack('>3I', hdr[4:16]) == (2, len(words), sum(words) & M) and on_card == want,
          dict(header=hdr[:16].hex(), image_equal=on_card == want, writes=len(cf.card_writes)))

    # feed
    dsp = dsp_new()
    sym = {k: int(v, 16) for k, v in dsp.info['symbols'].items()}
    n, end, sent = U.pump(cf, dsp, 2, limit=40000)
    vm = dsp.d.vm
    check('feed', end == 'DONE' and vm.read(V4.POOL, len(pool)) == pool,
          dict(frames=n, end=end, link_frames=sent, pool_equal=vm.read(V4.POOL, len(pool)) == pool))

    # knobs: slot 13 of type 5, slot 12 of type 1; the frame's words differ from the raw rows before the call
    uc = cf.uc
    raw13 = [67 << 8, 1 << 8, 0x1234, 3 << 8, 5 << 8, 116 << 8, 7 << 8, 106 << 8]
    for v, typ in ((13, 5), (12, 1)):
        uc.mem_write(U.TX_BUF + 0x94 + 2 * v, struct.pack('>H', typ))
        uc.mem_write(0x80003b12 + 0xca * v + 50, struct.pack('>8H', *raw13))
        uc.mem_write(U.TX_BUF + 0xda + 0x92 * v, struct.pack('>8H', *[0x1111 * (i + 1) for i in range(8)]))
    before12 = bytes(uc.mem_read(U.TX_BUF + 0xda + 0x92 * 12 - 2, 20))
    edge = (bytes(uc.mem_read(U.TX_BUF + 0xda + 0x92 * 13 - 2, 2)), bytes(uc.mem_read(U.TX_BUF + 0xda + 0x92 * 13 + 16, 2)))
    cf.call('smps_frame', 0xa80, U.TX_BUF)
    got13 = list(struct.unpack('>8H', bytes(uc.mem_read(U.TX_BUF + 0xda + 0x92 * 13, 16))))
    edge2 = (bytes(uc.mem_read(U.TX_BUF + 0xda + 0x92 * 13 - 2, 2)), bytes(uc.mem_read(U.TX_BUF + 0xda + 0x92 * 13 + 16, 2)))
    same12 = bytes(uc.mem_read(U.TX_BUF + 0xda + 0x92 * 12 - 2, 20)) == before12
    uc.mem_write(U.TX_BUF + 0xda + 0x92 * 13, bytes(16))
    cf.call('smps_frame', 0x100, U.TX_BUF)                 # not the engine's frame: nothing rewritten
    other = bytes(uc.mem_read(U.TX_BUF + 0xda + 0x92 * 13, 16)) == bytes(16)
    for v in (12, 13):
        uc.mem_write(U.TX_BUF + 0x94 + 2 * v, struct.pack('>H', 0))
    check('knobs', got13 == raw13 and same12 and edge == edge2 and other,
          dict(frame13=got13, raw13=raw13, slot12_untouched=same12, neighbours_untouched=edge == edge2, other_frame_left=other))

    check('unarmed', vm.rd32(V4.LOOKUP5) == 0 and vm.rd32(V4.ENG_AT) == 0, dict(lookup5=vm.rd32(V4.LOOKUP5), armed=vm.rd32(V4.ENG_AT)))

    # every place's probe, then arm each engine copy and play
    calls = {}
    for nme in ['p5'] + sorted(B.RECIPES['SM4A']['spots']):
        r = U5.do(cf, dsp, 2, U5.CALL, 0x12345678, 0, sym['smp_place_' + nme])
        calls[nme] = r['state'] == 'DONE' and r['value'] == S3.place_value(0x12345678)
    check('probe', all(calls.values()), calls)
    ref, _ = S.make(S2.REF)
    N = 60 << 8
    for nme in B.SM4_ENGINE:
        r = U5.do(cf, dsp, 2, ARM, 0, 0, sym['smp_eng_' + nme])
        armed = r['state'] == 'DONE' and r['value'] == V4.ARMED and vm.rd32(V4.LOOKUP5) == 5 and vm.rd32(V4.ENG_AT + 4) == sym['smp_eng_' + nme]
        S2.set_tail(dsp.d, bytes(60))
        p1 = V4.play(dsp.d, ref, sym, pool, {13: (N, V4.K())}, 60)
        p2 = V4.play(dsp.d, ref, sym, pool, {13: (N, V4.K(play=1, samp=3, strt=5.0, length=80.0, loop=50.0))}, 50)
        check('arm_' + nme, armed and p1['mismatches'] == 0 and p2['mismatches'] == 0 and p1['peak'] > 0.1 and p2['peak'] > 0.1,
              dict(x=r['state'], value=hex(r['value']), lookup5=vm.rd32(V4.LOOKUP5), forward_mismatches=p1['mismatches'],
                   reverse_loop_mismatches=p2['mismatches'], peaks=[p1['peak'], p2['peak']]))
    r = U5.do(cf, dsp, 2, ARM, 0, 0, 0)
    check('disarm', r['state'] == 'DONE' and vm.rd32(V4.LOOKUP5) == 0 and vm.rd32(V4.ENG_AT) == 0,
          dict(x=r['state'], lookup5=vm.rd32(V4.LOOKUP5), armed=vm.rd32(V4.ENG_AT)))

    # boot: a fresh machine and DSP, the card as left
    card = dict(cf.card)
    cf2 = fresh(card=dict(card))
    cf2.call('smps_card_ready', 0)
    dsp2 = dsp_new()
    n, end, _ = U.pump(cf2, dsp2, 1, limit=40000)
    st = cf2.sysex(5)
    check('boot', end == 'DONE' and dsp2.d.vm.read(V4.POOL, len(pool)) == pool and dsp2.d.vm.rd32(V4.ENG_AT) == 0
          and bytes(cf2.uc.mem_read(IMG, 2 * len(words))) == want,
          dict(end=end, frames=n, img_words=st['img_words'], pool_equal=dsp2.d.vm.read(V4.POOL, len(pool)) == pool,
               armed=dsp2.d.vm.rd32(V4.ENG_AT)))

    # a card of SM01's kind
    old = {U.SECTOR0: (b'DWS1' + struct.pack('>3I', 1, 52, 0)).ljust(512, b'\0')}
    cf3 = fresh(card=old)
    cf3.uc.mem_write(IMG, struct.pack('>4H', 0x5744, 0x3253, 3, 0))     # a directory left in the region from before
    cf3.call('smps_card_ready', 0)
    st = cf3.sysex(5)
    check('old_card', st['img_words'] == 0 and st['fd'] == 'IDLE' and bytes(cf3.uc.mem_read(IMG, 4)) == bytes(4),
          dict(img_words=st['img_words'], feed=st['fd'], card=st['card'], directory_cleared=bytes(cf3.uc.mem_read(IMG, 4)) == bytes(4)))

    # the memory check, good memory and a dead address bit
    pr = U4.probe(cf)
    n, sent = U4.pump(cf, dsp, 2, limit=60000)
    pr = U4.probe(cf, start=False)
    # one of the check's areas lies inside the pool: after a pass the image is fed again by itself
    area_in_pool = [hex(a) for a in U4.AREAS if V4.POOL <= a < V4.POOL + V4.POOL_BYTES]
    n2, end2, _ = U.pump(cf, dsp, 2, limit=40000)
    check('memory_good', pr['state'] == 'PASS' and pr['done'] == U4.TOTAL and end2 == 'DONE' and vm.read(V4.POOL, len(pool)) == pool,
          dict(state=pr['state'], done=pr['done'], total=pr['total'], frames=n, areas_in_pool=area_in_pool, fed_again=end2,
               feed_frames=n2, pool_equal=vm.read(V4.POOL, len(pool)) == pool))
    cf4 = U.CF()
    dsp4 = dsp_new(dead_bit=24)
    cf4.call('smps_frame', 0xa80, U.TX_BUF)
    U4.probe(cf4)
    n, sent = U4.pump(cf4, dsp4, 2, limit=60000)
    pr = U4.probe(cf4, start=False)
    check('memory_dead_bit', pr['state'] == 'FAIL' and pr['reading'] == 1, dict(state=pr['state'], addr=pr['addr'], reading=pr['reading'], done=pr['done']))

    res['verdict'] = 'PASS' if ok else 'FAIL'
    print(res['verdict'])
    json.dump(res, open(os.path.join(ROOT, 'out', U.BUILD, 'sm6_unit.json'), 'w'), indent=1, default=str)
    return ok


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
