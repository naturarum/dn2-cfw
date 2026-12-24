#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""SM5 (notes/SMP2-large-pool-probe.md 8): sample-store 0.3's X (peek, call, scan) against the real SM3A DSP image,
with scripts/sm2_unit.py's stand-ins (SM2's warm snapshot with SM5's code).

  cd vendor/digikit
  DT2_SYX=../../out/SM2/SM2.syx DT2_SECTIONS=../../out/SM2/emu/sections uv run python ../../scripts/sm5_unit.py

  peek     words at L1, L2 and DDR addresses: the value is their sum in the DSP's memory;
  call     the routine in each of the seven places, several arguments: the value is place_value(x) (verify_smp3.py);
  scan     every mark of the recipe: DONE, every frame answered; then one word planted in a mark: FOUND at the
           address of its 12 words, the value the word; a scan from after it ends DONE;
  refused  a peek of 13 words is refused by the mod; an odd address is; a call to address 0 is not sent... (the
           mod does not judge addresses: only the page's list names them);
  busy     X while a feed runs, and while another X runs: refused;
  silent   a DSP that never answers: nothing is written to the tail, X ends SILENT;
  feed     an image sent and fed after all that: DONE, the pool exact (SM3A has no voice; nothing is played).
"""
import json
import os
import struct
import sys

os.environ.setdefault('SM_UNIT_BUILD', 'SM5')
os.environ.setdefault('SM_UNIT_DSP', 'SM3A')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import sm2_unit as U  # noqa: E402
import verify_smp3 as S3  # noqa: E402

S, S2, ROOT = U.S, U.S2, U.ROOT
XS = ('IDLE', 'WAITDSP', 'RUN', 'DONE', 'FOUND', 'REFUSED', 'SILENT')
PEEK, CALL, SCAN = 1, 2, 3
M = 0xffffffff


def xs(cf):
    v = struct.unpack('>13I', bytes(cf.uc.mem_read(cf.mp['xs'], 52)))
    return dict(zip(('state', 'op', 'addr', 'n', 'fn', 'left', 'frames', 'sum', 'seen', 'same', 'value', 'done', 'ticks'), v))


def x(cf, op=None, a=0, b=0, c=0):
    """X's answer; op None asks how it stands"""
    body = b'' if op is None else bytes([op]) + struct.pack('>3I', a & M, b & M, c & M)
    msg = bytes([0xF0, 0x7D, 0x44, 0x57, 0x53, 8]) + U.pack7(body) + b'\xF7'
    cf.uc.mem_write(U.SCR, msg)
    cf.sent.clear()
    cf.call('smps_sysex', U.SCR, len(msg), 2)
    raw, port = cf.sent[-1]
    bd = U.unpack7(raw[7:-1])
    return dict(cmd=raw[5], status=raw[6], state=XS[bd[0]], op=bd[1], n=bd[2], done=struct.unpack('>I', bd[4:8])[0],
                addr=struct.unpack('>I', bd[8:12])[0], value=struct.unpack('>I', bd[12:16])[0],
                left=struct.unpack('>I', bd[16:20])[0], fn=struct.unpack('>I', bd[20:24])[0])


def raw(cf, msg):
    """a whole message in, the last answer out: (command, status, body)"""
    cf.uc.mem_write(U.SCR, msg)
    cf.sent.clear()
    cf.call('smps_sysex', U.SCR, len(msg), 2)
    if not cf.sent:
        return None
    r = cf.sent[-1][0]
    return r[5], r[6], U.unpack7(r[7:-1])


def ours(cmd, body=b''):
    return bytes([0xF0, 0x7D, 0x44, 0x57, 0x53, cmd]) + U.pack7(body) + b'\xF7'


def pump(cf, dsp, delay, limit=60000, mute=False):
    """frames until X ends. -> (frames pumped, link frames sent)"""
    pipe = [None] * delay
    sent = 0
    for f in range(limit):
        cf.call('smps_frame', 0xa80, U.TX_BUF)
        t = cf.tail()
        is_link = t[0] == 0xD5A1
        sent += is_link
        ans = dsp.block(t)
        if mute:
            ans = [0, 0, 0, 0]
        pipe.append(ans)
        cf.set_reply(pipe.pop(0) or [0, 0, 0, 0])
        if is_link:
            for i in range(30):
                cf.uc.mem_write(U.TAIL0 + 4 * i, b'\0\0')
        if xs(cf)['state'] >= 3:
            return f + 1, sent
    return limit, sent


def do(cf, dsp, delay, op, a=0, b=0, c=0):
    st = x(cf, op, a, b, c)
    if st['status'] != 0:
        return st
    n, sent = pump(cf, dsp, delay)
    r = x(cf)
    r.update(frames_pumped=n)
    return r


def main():
    import build as B
    res = {}
    rec = B.RECIPES[U.DSPNAME]
    cf = U.CF()
    dsp = U.DSP()
    vm = dsp.d.vm
    sym = {k: int(v, 16) for k, v in dsp.info['symbols'].items()}
    hello = cf.sysex(1)

    peeks, p_ok = {}, True
    for k, (name, addr, n) in enumerate((('l1', 0x2e4f48, 12), ('l1_one', 0x2e4f50, 1), ('l2', 0x20000100, 12),
                                         ('place_d', 0x200c2000, 5), ('ddr', 0x80058000, 7))):
        r = do(cf, dsp, k % 4, PEEK, addr, n)
        want = sum(struct.unpack('<%dI' % n, vm.read(addr, 4 * n))) & M
        peeks[name] = dict(addr=hex(addr), n=n, state=r['state'], want=want, got=r['value'], frames=r['frames_pumped'])
        p_ok = p_ok and r['state'] == 'DONE' and r['value'] == want
    res['peek'] = peeks
    print('peek', peeks, flush=True)

    calls, c_ok = {}, True
    for k, n in enumerate(['p5'] + sorted(rec['spots'])):
        fn = sym['smp_place_' + n]
        rows = []
        for arg in (0, 0x12345678 + k, 0xffffffff):
            r = do(cf, dsp, (k + len(rows)) % 4, CALL, arg, 0, fn)
            rows.append(dict(x=hex(arg), state=r['state'], want=S3.place_value(arg), got=r['value']))
            c_ok = c_ok and r['state'] == 'DONE' and r['value'] == S3.place_value(arg)
        calls[n] = rows
    res['call'] = calls
    print('call', {k: [(r['x'], r['state'], r['want'] == r['got']) for r in v] for k, v in calls.items()}, flush=True)

    marks = [(int(b['core'], 16), b['bytes']) for b in dsp.info['added_blocks'] if b['why'].startswith('mark:')]
    scans, s_ok = [], True
    for k, (lo, nbytes) in enumerate(marks):
        r = do(cf, dsp, k % 4, SCAN, lo, nbytes // 4)
        scans.append(dict(lo=hex(lo), words=nbytes // 4, state=r['state'], done=r['done'], want_frames=(nbytes // 4 + 11) // 12,
                          frames_pumped=r['frames_pumped']))
        s_ok = s_ok and r['state'] == 'DONE' and r['done'] == (nbytes // 4 + 11) // 12
    lo, nbytes = marks[2]
    spot = lo + 4 * 1234
    vm.wr32(spot, 0x00C0FFEE)
    r = do(cf, dsp, 2, SCAN, lo, nbytes // 4)
    chunk = lo + 48 * ((spot - lo) // 48)
    after = do(cf, dsp, 1, SCAN, chunk + 48, (lo + nbytes - chunk - 48) // 4)
    vm.wr32(spot, 0)
    res['scan'] = dict(marks=scans, planted=dict(at=hex(spot), state=r['state'], addr=hex(r['addr']), value=hex(r['value']),
                                                 want_addr=hex(chunk)), after=after['state'])
    print('scan', res['scan'], flush=True)
    s_ok = s_ok and r['state'] == 'FOUND' and r['addr'] == chunk and r['value'] == 0x00C0FFEE and after['state'] == 'DONE'

    bad = dict(thirteen=x(cf, PEEK, 0x2e4f48, 13)['status'], odd=x(cf, PEEK, 0x2e4f49, 4)['status'],
               op9=x(cf, 9, 0x2e4f48, 4)['status'], short=None)
    res['refused'] = bad
    r_ok = bad['thirteen'] == 1 and bad['odd'] == 1 and bad['op9'] == 1 and xs(cf)['state'] == 3

    pool = S.pool_bytes(S.test_samples())
    words = U.words_of(pool)
    U.send_image(cf, words)
    busy1 = x(cf, PEEK, 0x2e4f48, 4)
    n, endf, _ = U.pump(cf, dsp, 2)
    first = x(cf, SCAN, marks[3][0], marks[3][1] // 4)
    busy2 = x(cf, PEEK, 0x2e4f48, 4)
    pump(cf, dsp, 2)
    res['busy'] = dict(during_feed=busy1['status'], feed_end=endf, pool_equal=vm.read(S.POOL, len(pool)) == pool,
                       during_x=busy2['status'], x_end=x(cf)['state'])
    print('busy', res['busy'], flush=True)
    b_ok = (busy1['status'] == 5 and endf == 'DONE' and res['busy']['pool_equal'] and first['status'] == 0
            and busy2['status'] == 5 and res['busy']['x_end'] == 'DONE')

    # the three readers: SINK, CFPEEK, CARD (the image's header is on the card since the feed above)
    big = bytes([0xF0, 0x7D, 0x44, 0x57, 0x53, 9]) + b'\x55' * 593 + b'\xF7'
    sk = raw(cf, big)
    p1 = raw(cf, ours(10, struct.pack('>IBB', 0x40207f9e, 1, 4)))
    p4 = raw(cf, ours(10, struct.pack('>IBB', 0x40207f9c, 4, 2)))
    pbad = raw(cf, ours(10, struct.pack('>IBB', 0x40207f9d, 4, 1)))
    pmany = raw(cf, ours(10, struct.pack('>IBB', 0x40207f9c, 4, 13)))
    cd = raw(cf, ours(11, struct.pack('>IH', U.SECTOR0, 0)))
    cd2 = raw(cf, ours(11, struct.pack('>IH', U.SECTOR0, 472)))
    writes_before = len(cf.card_writes)
    ce = raw(cf, ours(11, struct.pack('>IH', 5, 0)))
    res['readers'] = dict(sink=(sk[1], struct.unpack('>2I', sk[2][:8])), want_sink=(len(big), sum(big)),
                          cf_bytes=p1[2][:4].hex(), cf_longs=p4[2][:8].hex(), cf_odd=pbad[1], cf_too_many=pmany[1],
                          card=dict(status=cd[1], result=struct.unpack('>i', cd[2][:4])[0], head=cd[2][8:24].hex(),
                                    sum_ok=struct.unpack('>I', cd[2][4:8])[0] == sum(cf.card[U.SECTOR0]),
                                    tail_ok=cd2[2][8:48] == cf.card[U.SECTOR0][472:512]),
                          card_empty=dict(status=ce[1], sum=struct.unpack('>I', ce[2][4:8])[0]),
                          card_writes_by_reading=len(cf.card_writes) - writes_before)
    print('readers', res['readers'], flush=True)
    rd = res['readers']
    d_ok = (rd['sink'] == (0, rd['want_sink']) and rd['cf_bytes'] == 'f000203c' and rd['cf_longs'][4:12] == 'f000203c'
            and rd['cf_odd'] == 1 and rd['cf_too_many'] == 1 and rd['card']['status'] == 0 and rd['card']['result'] == 0
            and rd['card']['head'][:8] == '44575331' and rd['card']['sum_ok'] and rd['card']['tail_ok']
            and rd['card_empty'] == dict(status=0, sum=0) and rd['card_writes_by_reading'] == 0)

    c2 = U.CF()
    x(c2, CALL, 1, 0, sym['smp_place_pa'])
    n, sent = pump(c2, dsp, 2, limit=1200, mute=True)
    res['silent'] = dict(end=x(c2)['state'], frames_pumped=n, link_frames=sent)
    print('silent', res['silent'], flush=True)
    q_ok = res['silent']['end'] == 'SILENT' and sent == 0

    ok = hello['version'] == 3 and p_ok and c_ok and s_ok and r_ok and b_ok and q_ok and d_ok
    res['parts'] = dict(hello=hello['version'], peek=p_ok, call=c_ok, scan=s_ok, refused=r_ok, busy=b_ok, silent=q_ok, readers=d_ok)
    res['verdict'] = 'PASS' if ok else 'FAIL'
    print(res['parts'])
    print(res['verdict'])
    json.dump(res, open(os.path.join(ROOT, 'out/SM5/sm5_unit.json'), 'w'), indent=1, default=str)


if __name__ == '__main__':
    main()
