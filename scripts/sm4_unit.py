#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""SM4 (notes/SMP2-large-pool-probe.md): sample-store 0.2 against the real SM2A DSP image, as scripts/sm2_unit.py
does it for 0.1 and SM1B (the same stand-ins, SM2's warm snapshot with SM4's code).

  cd vendor/digikit
  DT2_SYX=../../out/SM2/SM2.syx DT2_SECTIONS=../../out/SM2/emu/sections uv run python ../../scripts/sm4_unit.py

  all of sm2_unit.py's cases, with the pool at 0x84000000 (CLEAR now starts the DSP's reset);
  check     an image fed, then PROBE: the memory check ends PASS, every frame answered; the eleven areas hold their
            words in the DSP's memory; the pool is as fed and the voice plays it exactly; a feed after it ends DONE;
  dead bit  the DSP's memory with one address bit not decoded (two areas one place), for bits 20, 24, 26, 28: the
            check ends FAIL and names an address in the reference area; an image sent after it is not fed;
  lost      every third frame lost: PASS;
  busy      PROBE while a feed runs: refused, the feed goes on;
  silent    a DSP that never answers: nothing is written to the tail, the check ends SILENT;
  forget    CLEAR after a feed: the DSP's pool loses its magic, the voice plays nothing.
"""
import json
import os
import struct
import sys

os.environ.setdefault('SM_UNIT_BUILD', 'SM4')
os.environ.setdefault('SM_UNIT_DSP', 'SM2A')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import sm2_unit as U  # noqa: E402

S, S2, ROOT = U.S, U.S2, U.ROOT
PB = ('IDLE', 'WAITDSP', 'WRITE', 'READ', 'PASS', 'FAIL', 'SILENT')
REF, WORDS, LK_MAX = 0x8C080000, 4096, 12
AREAS = [REF] + [REF ^ (1 << b) for b in range(20, 29)] + [0x9D000000 - 4 * WORDS]
TOTAL = 2 * len(AREAS) * ((WORDS + LK_MAX - 1) // LK_MAX)


def word(a, i):
    return ((((a + 1) * 0x01000193 + i) & 0xffffffff) * 0x9E3779B1 & 0xffffffff) ^ 0x5A5AA5A5


def pb(cf):
    v = struct.unpack('>11I', bytes(cf.uc.mem_read(cf.mp['pb'], 44)))
    return dict(zip(('state', 'area', 'off', 'n', 'frames', 'sum', 'done', 'ticks', 'timeouts', 'got', 'bad'), v))


def probe(cf, start=True):
    """PROBE's answer"""
    msg = bytes([0xF0, 0x7D, 0x44, 0x57, 0x53, 7]) + U.pack7(b'\x01' if start else b'') + b'\xF7'
    cf.uc.mem_write(U.SCR, msg)
    cf.sent.clear()
    cf.call('smps_sysex', U.SCR, len(msg), 2)
    raw, port = cf.sent[-1]
    b = U.unpack7(raw[7:-1])
    return dict(cmd=raw[5], status=raw[6], state=PB[b[0]], area=b[1], reading=b[2], areas=b[3],
                done=struct.unpack('>I', b[4:8])[0], total=struct.unpack('>I', b[8:12])[0],
                addr=hex(struct.unpack('>I', b[12:16])[0]), want=struct.unpack('>I', b[16:20])[0],
                got=struct.unpack('>I', b[20:24])[0])


def pump(cf, dsp, delay, limit=40000, lose_every=0, mute=False, until=None):
    """as sm2_unit.pump, until the memory check ends (or until() says so). -> (frames pumped, link frames sent)"""
    pipe = [None] * delay
    sent = 0
    for f in range(limit):
        cf.call('smps_frame', 0xa80, U.TX_BUF)
        t = cf.tail()
        is_link = t[0] == 0xD5A1
        sent += is_link
        if lose_every and f % lose_every == lose_every - 1:
            t = [0] * 30
        ans = dsp.block(t)
        if mute:
            ans = [0, 0, 0, 0]
        pipe.append(ans)
        cf.set_reply(pipe.pop(0) or [0, 0, 0, 0])
        if is_link:
            for i in range(30):
                cf.uc.mem_write(U.TAIL0 + 4 * i, b'\0\0')
        if until() if until else pb(cf)['state'] >= 4:
            return f + 1, sent
    return limit, sent


def big_dsp(dead_bit=None):
    dsp = U.DSP()
    S.map_big(dsp.d.vm, AREAS, size=4 * WORDS, dead_bit=dead_bit)
    return dsp


def fed(pool, words, delay=2, dead_bit=None):
    """a machine and a DSP with the image sent and fed"""
    cf = U.CF()
    U.send_image(cf, words)
    dsp = big_dsp(dead_bit)
    n, end, _ = U.pump(cf, dsp, delay)
    assert end == 'DONE', end
    return cf, dsp


def main():
    res = {}
    base_ok = U.main()
    res['sm2_unit_cases'] = 'PASS' if base_ok else 'FAIL'
    pool = S.pool_bytes(S.test_samples())
    words = U.words_of(pool)

    # check: a good memory
    cf, dsp = fed(pool, words)
    hello = cf.sysex(1)
    ask = probe(cf, start=False)
    start = probe(cf)
    n, sent = pump(cf, dsp, 2)
    end = probe(cf, start=False)
    vm = dsp.d.vm
    held = all(list(struct.unpack('<%dI' % WORDS, vm.read(a, 4 * WORDS))) == [word(k, i) for i in range(WORDS)]
               for k, a in enumerate(AREAS))
    ls = S2.link_state(vm)
    res['check'] = dict(hello_version=hello['version'], before=ask, start=start, frames_pumped=n, link_frames=sent, end=end,
                        areas=[hex(a) for a in AREAS], areas_hold_their_words=held, dsp_refused=ls['refused'],
                        pool_equal=vm.read(S.POOL, len(pool)) == pool, play_mismatches=U.play_ok(dsp, pool))
    cf.call('smps_card_ready', 0)
    n2, end2, _ = U.pump(cf, dsp, 2)
    res['check']['feed_after'] = dict(end=end2, pool_equal=vm.read(S.POOL, len(pool)) == pool)
    print('check', res['check'], flush=True)
    c_ok = (hello['version'] >= 2 and ask['state'] == 'IDLE' and start['status'] == 0 and start['state'] == 'WAITDSP'
            and end['state'] == 'PASS' and end['done'] == TOTAL == end['total'] and held and ls['refused'] == 0
            and res['check']['pool_equal'] and res['check']['play_mismatches'] == 0
            and end2 == 'DONE' and res['check']['feed_after']['pool_equal'])
    del cf, dsp

    # dead address bits
    res['dead_bit'] = {}
    d_ok = True
    for bit, delay in ((28, 2), (24, 0), (20, 3), (26, 1)):
        cf, dsp = fed(pool, words, delay, dead_bit=bit)
        probe(cf)
        n, sent = pump(cf, dsp, delay)
        end = probe(cf, start=False)
        log = U.send_image(cf, words)[-1]
        r = dict(end=end, frames_pumped=n, image_after=dict(status=log['status'], fd=log['fd']))
        res['dead_bit'][str(bit)] = r
        print('dead bit', bit, r, flush=True)
        d_ok = (d_ok and end['state'] == 'FAIL' and end['area'] == 0 and end['reading'] == 1 and end['want'] != end['got']
                and REF <= int(end['addr'], 16) < REF + 4 * WORDS and log['fd'] == 'IDLE')
        del cf, dsp

    # every third frame lost
    cf, dsp = fed(pool, words, 1)
    probe(cf)
    n, sent = pump(cf, dsp, 1, lose_every=3)
    res['lost'] = dict(end=probe(cf, start=False), frames_pumped=n, timeouts=pb(cf)['timeouts'])
    print('lost', res['lost'], flush=True)
    l_ok = res['lost']['end']['state'] == 'PASS'
    del cf, dsp

    # busy: a feed is running
    cf = U.CF()
    U.send_image(cf, words)
    b = probe(cf)
    dsp = big_dsp()
    n, endf, _ = U.pump(cf, dsp, 2)
    res['busy'] = dict(answer=b, feed_end=endf)
    print('busy', res['busy'], flush=True)
    b_ok = b['status'] == 5 and b['state'] == 'IDLE' and endf == 'DONE'

    # forget: CLEAR after the feed
    on = S.SLOT_AT + 16 + 24 * 13
    before = vm_magic = dsp.d.vm.rd32(S.POOL)
    st = cf.sysex(6)
    nf, _ = pump(cf, dsp, 2, limit=400, until=lambda: cf.fd()['state'] == 0)
    S2.set_tail(dsp.d, bytes(60))
    S.set_voice(dsp.d.frame, 13, note=60, sel=0, trig=True)
    S2.P.run(dsp.d, 1)
    S.set_voice(dsp.d.frame, 13, note=60, sel=0, trig=False)
    res['forget'] = dict(magic_before=hex(before), answer=st, frames_pumped=nf, fd_after=U.FD[cf.fd()['state']],
                         magic_after=hex(dsp.d.vm.rd32(S.POOL)), voice_on_after_trigger=dsp.d.vm.rd32(on))
    print('forget', res['forget'], flush=True)
    f_ok = (before == S.MAGIC and st['status'] == 0 and st['img_words'] == 0 and res['forget']['fd_after'] == 'IDLE'
            and dsp.d.vm.rd32(S.POOL) == 0 and res['forget']['voice_on_after_trigger'] == 0)
    del cf, dsp

    # silent: the DSP never answers
    cf = U.CF()
    dsp = big_dsp()
    probe(cf)
    n, sent = pump(cf, dsp, 2, limit=1200, mute=True)
    res['silent'] = dict(end=probe(cf, start=False), frames_pumped=n, link_frames=sent)
    print('silent', res['silent'], flush=True)
    s_ok = res['silent']['end']['state'] == 'SILENT' and sent == 0

    ok = base_ok and c_ok and d_ok and l_ok and b_ok and f_ok and s_ok
    res['parts'] = dict(sm2_unit=base_ok, check=c_ok, dead_bit=d_ok, lost=l_ok, busy=b_ok, forget=f_ok, silent=s_ok)
    res['verdict'] = 'PASS' if ok else 'FAIL'
    print(res['parts'])
    print(res['verdict'])
    json.dump(res, open(os.path.join(ROOT, 'out/%s/sm4_unit.json' % U.BUILD), 'w'), indent=1, default=str)


if __name__ == '__main__':
    main()
