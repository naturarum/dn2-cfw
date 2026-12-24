#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""SM3 (notes/SMP1-sample-machine-plan.md, step 5): the Samples page's bytes against the unit's code and the DSP.

  node tools/patcher/web/test_samples.mjs                  first: out/SM3/wav/*.wav and out/SM3/page.json
  cd vendor/digikit
  DT2_SYX=../../out/SM2/SM2.syx DT2_SECTIONS=../../out/SM2/emu/sections uv run python ../../scripts/sm3_check.py

  image    the page's image (smpimage.js, from three WAVs: 16-bit mono 48 kHz, 24-bit stereo 44.1 kHz, 32-bit float
           mono 24 kHz) against the pool this script builds from the same files with Python's own WAV reading and
           tools/dspsplice/verify_smp1.py's pool_bytes: byte for byte;
  usb      the page's messages, as the page would send them, given one by one to sample-store's smps_sysex in the
           ColdFire emulator (scripts/sm2_unit.py's stand-ins): every answer ok, the image in RAM the page's words,
           on the card with its header;
  dsp      the feed into the real SM1B image in sharcvm: the DSP's pool the page's image; each of the three samples
           then played by the SAMPLE voice, bit for bit the float32 model, at the step its rate asks for.
"""
import json
import math
import os
import struct
import sys
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import sm2_unit as U  # noqa: E402

S, S2 = U.S, U.S2
OUT = os.path.join(ROOT, 'out/SM3')


def rnd(x):
    return int(math.floor(x + 0.5))


def read_wav(path):
    raw = open(path, 'rb').read()
    fmt = struct.unpack_from('<H', raw, 20)[0]
    ch, rate = struct.unpack_from('<HI', raw, 22)
    bits = struct.unpack_from('<H', raw, 34)[0]
    data = raw[44:]
    bp = bits // 8
    n = len(data) // (bp * ch)
    out = []
    for i in range(n):
        s = 0.0
        for c in range(ch):
            at = (i * ch + c) * bp
            if fmt == 3:
                s += max(-1.0, min(1.0, struct.unpack_from('<f', data, at)[0])) * 32767
            elif bits == 16:
                s += struct.unpack_from('<h', data, at)[0]
            elif bits == 24:
                s += int.from_bytes(data[at:at + 3], 'little', signed=True) / 256
        out.append(max(-32768, min(32767, rnd(s / ch))))
    return out, rate


def main():
    page = json.load(open(os.path.join(OUT, 'page.json')))
    words = page['words']
    res = {}
    samples = [read_wav(os.path.join(OUT, 'wav', f)) for f in page['files']]
    # the 16-bit file through Python's wave module too
    w = wave.open(os.path.join(OUT, 'wav', page['files'][0]))
    assert list(struct.unpack('<%dh' % w.getnframes(), w.readframes(w.getnframes()))) == samples[0][0]
    pool = S.pool_bytes([(fr, rate / 48000) for fr, rate in samples])
    page_bytes = struct.pack('<%dH' % len(words), *words)
    res['image'] = dict(bytes=len(page_bytes), equal=page_bytes == pool,
                        first_diff=next((i for i in range(min(len(pool), len(page_bytes))) if pool[i] != page_bytes[i]), None))
    print('image', res['image'], flush=True)

    cf = U.CF()
    answers = []
    for hx in [page['hello']] + page['messages']:
        msg = bytes.fromhex(hx)
        cf.uc.mem_write(U.SCR, msg)
        cf.sent.clear()
        cf.call('smps_sysex', U.SCR, len(msg), 2)
        raw = cf.sent[-1][0] if cf.sent else b''
        answers.append((raw[5] & 0x3f, raw[6]) if len(raw) > 6 else None)
    img = bytes(cf.uc.mem_read(cf.mp['img'], 2 * len(words)))
    hdr = cf.card.get(U.SECTOR0, b'')
    st = cf.sysex(5)
    res['usb'] = dict(messages=len(page['messages']), all_ok=all(a and a[1] == 0 for a in answers),
                      commands_echoed=[a[0] for a in answers[:2]] + [answers[-1][0]],
                      image_in_ram=img == struct.pack('>%dH' % len(words), *words),
                      card_header_ok=hdr[:4] == b'DWS1' and struct.unpack('>3I', hdr[4:16]) == (1, len(words), page['sum']),
                      state=st)
    print('usb', res['usb'], flush=True)

    dsp = U.DSP()
    n, end, sent = U.pump(cf, dsp, 2)
    d, info = dsp.d, dsp.info
    sym = {k: int(v, 16) for k, v in info['symbols'].items()}
    res['dsp'] = dict(frames_pumped=n, end=end, pool_equal=d.vm.read(S.POOL, len(pool)) == page_bytes, play={})
    S2.set_tail(d, bytes(60))
    for sel, (fr, rate) in enumerate(samples):
        m = S.Model(page_bytes)
        bad, taps, peak = 0, {}, 0.0
        for b in range(60):
            S.set_voice(d.frame, 13, note=60, sel=sel, trig=b == 0)
            S.block_probed(d, [(sym['smp_resume'], lambda: taps.update(x=d.vm.rdf(S.BUF0 + 0x80 * 13, 32)))])
            if b == 0:
                m.start(sel, 60.0)
            bad += S.bits(taps['x']) != S.bits(m.render())
            peak = max(peak, max(abs(x) for x in taps['x']))
        res['dsp']['play'][page['files'][sel]] = dict(mismatches=bad, step=d.vm.rd32(S.SLOT_AT + 16 + 24 * 13 + 12),
                                                      want_step=int(S.f32(S.f32(rate / 48000) * 65536.0)), peak=round(peak, 4))
    print('dsp', res['dsp'], flush=True)

    ok = (res['image']['equal'] and res['usb']['all_ok'] and res['usb']['image_in_ram'] and res['usb']['card_header_ok']
          and res['dsp']['end'] == 'DONE' and res['dsp']['pool_equal']
          and all(p['mismatches'] == 0 and p['step'] == p['want_step'] and p['peak'] > 0.1 for p in res['dsp']['play'].values()))
    res['verdict'] = 'PASS' if ok else 'FAIL'
    print(res['verdict'])
    json.dump(res, open(os.path.join(OUT, 'sm3_check.json'), 'w'), indent=1, default=str)


if __name__ == '__main__':
    main()
