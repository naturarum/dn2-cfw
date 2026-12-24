// SPDX-License-Identifier: GPL-2.0-or-later
// test_samples.mjs - smpimage.js in Node (dn2-cfw notes/SMP1, step 5):  node tools/patcher/web/test_samples.mjs
// Writes three test WAVs (16-bit mono 48 kHz, 24-bit stereo 44.1 kHz, 32-bit float mono 24 kHz) to out/SM3/wav/,
// reads them back with parseWav, builds the image and its messages, and writes out/SM3/page.json (the words and the
// messages as hex) for scripts/sm3_check.py, which gives exactly these bytes to the unit's code in the emulator and
// builds the same image from the same WAVs in Python. Here: the parser on each format, the image's layout, the 7-bit
// packing both ways, the answer parser, and sendImage against a small model of the unit that loses answers.
import { writeFileSync, mkdirSync, readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import * as core from './smpimage.js';

const HERE = dirname(fileURLToPath(import.meta.url)), ROOT = join(HERE, '..', '..', '..');
const OUT = join(ROOT, 'out', 'SM3');
mkdirSync(join(OUT, 'wav'), { recursive: true });
let failed = 0;
const check = (ok, what) => { console.log((ok ? 'PASS  ' : 'FAIL  ') + what); if (!ok) failed++; };

function wav(rate, channels, bits, float, n, f) {
    const bytesPer = bits / 8, data = new Uint8Array(n * channels * bytesPer), v = new DataView(data.buffer);
    for (let i = 0; i < n; i++)
        for (let c = 0; c < channels; c++) {
            const x = f(i, c), at = (i * channels + c) * bytesPer;
            if (float)
                v.setFloat32(at, x, true);
            else if (bits === 16)
                v.setInt16(at, Math.round(x * 32767), true);
            else if (bits === 24) {
                const y = Math.round(x * 8388607);
                data[at] = y & 255; data[at + 1] = (y >> 8) & 255; data[at + 2] = (y >> 16) & 255;
            }
        }
    const h = new Uint8Array(44), hv = new DataView(h.buffer);
    h.set([...'RIFF'].map(c => c.charCodeAt(0)), 0);
    hv.setUint32(4, 36 + data.length, true);
    h.set([...'WAVEfmt '].map(c => c.charCodeAt(0)), 8);
    hv.setUint32(16, 16, true);
    hv.setUint16(20, float ? 3 : 1, true);
    hv.setUint16(22, channels, true);
    hv.setUint32(24, rate, true);
    hv.setUint32(28, rate * channels * bytesPer, true);
    hv.setUint16(32, channels * bytesPer, true);
    hv.setUint16(34, bits, true);
    h.set([...'data'].map(c => c.charCodeAt(0)), 36);
    hv.setUint32(40, data.length, true);
    return Uint8Array.from([...h, ...data]);
}

const files = {
    'kick-16-mono-48k.wav': wav(48000, 1, 16, false, 9600, i => 0.9 * Math.exp(-i / 2400) * Math.sin(2 * Math.PI * (40 + 200 * Math.exp(-i / 600)) * i / 48000)),
    'tone-24-stereo-44k.wav': wav(44100, 2, 24, false, 4411, (i, c) => 0.5 * Math.sin(2 * Math.PI * (c ? 660 : 440) * i / 44100)),
    'blip-f32-mono-24k.wav': wav(24000, 1, 32, true, 1201, i => 0.7 * Math.exp(-i / 300) * Math.sin(2 * Math.PI * 1000 * i / 24000)),
};
for (const [name, b] of Object.entries(files))
    writeFileSync(join(OUT, 'wav', name), b);

const parsed = Object.entries(files).map(([name, b]) => ({ name, ...core.parseWav(b) }));
check(parsed[0].frames.length === 9600 && parsed[0].rate === 48000 && parsed[0].channels === 1, 'parseWav: 16-bit mono');
check(parsed[1].frames.length === 4411 && parsed[1].rate === 44100 && parsed[1].channels === 2, 'parseWav: 24-bit stereo, mixed to mono');
check(parsed[2].frames.length === 1201 && parsed[2].rate === 24000 && Math.abs(parsed[2].frames[6] - Math.round(0.7 * Math.exp(-6 / 300) * 32767)) <= 1,
      'parseWav: 32-bit float');
let threw = false;
try { core.parseWav(Uint8Array.from([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12])); } catch (e) { threw = e instanceof core.ImageError; }
check(threw, 'parseWav: a file that is not a WAV is refused');

const words = core.buildImage(parsed.map(p => ({ frames: p.frames, rate: p.rate })));
const v = new DataView(new Uint8Array(new Uint16Array(words).buffer).buffer);
const dir = k => [v.getUint32(8 + 12 * k, true), v.getUint32(12 + 12 * k, true), v.getFloat32(16 + 12 * k, true)];
check(v.getUint32(0, true) === core.MAGIC && v.getUint32(4, true) === 3, 'image: magic and count');
check(dir(0)[0] === 104 && dir(0)[1] === 9600 && dir(0)[2] === 1, 'image: sample 1 at byte 104, 9,600 frames, rate 1');
check(dir(1)[0] === 104 + 19200 && dir(1)[1] === 4411 && Math.abs(dir(1)[2] - 0.91875) < 1e-6, 'image: sample 2 follows, rate 44.1 / 48');
check(dir(2)[0] === 104 + 19200 + 8824 && dir(2)[2] === 0.5 && dir(3).every(x => x === 0), 'image: sample 3 on a 4-byte boundary, the rest of the directory 0');
check(words.length === core.wordsOf(parsed.map(p => p.frames.length)) && words.length % 2 === 0, 'image: its length');
threw = false;
try { core.buildImage([{ frames: new Int16Array(core.CAP_WORDS), rate: 48000 }]); } catch (e) { threw = e instanceof core.ImageError; }
check(threw, 'image: one that is too long is refused');
check(core.decimate(Int16Array.from([10, 20, 30, 50, 7]), 2).join() === '15,40', 'decimate: pairs averaged, the odd frame dropped');

const rnd = Uint8Array.from({ length: 1000 }, (_, i) => (i * 197 + 13) & 255);
check(core.unpack7(core.pack7(rnd)).join() === rnd.join() && core.pack7(rnd).every(x => x < 128), 'pack7 and unpack7: there and back, 7 bits');
const msgs = core.messagesFor(words);
check(msgs.every(m => m[0] === 0xF0 && m[m.length - 1] === 0xF7 && m.subarray(1, -1).every(x => x < 128)) && Math.max(...msgs.map(m => m.length)) <= 235,
      `messages: ${msgs.length}, each a SysEx of 7-bit bytes, the longest ${Math.max(...msgs.map(m => m.length))} bytes`);

// a model of the unit for sendImage: answers as store.c does, and can lose every nth answer
function unit(loseEvery = 0, opts = {}) {
    const st = { on: 0, total: 0, have: 0, img: [], words: 0, feed: 0, confirmed: 0, n: 0, sent: 0 };
    const queue = [];
    const answer = (cmd, status) => {
        const b = [1, st.on, st.feed, 0, ...[core.CAP_WORDS, st.words, st.have, st.confirmed, 0].flatMap(x => [(x >>> 24) & 255, (x >>> 16) & 255, (x >>> 8) & 255, x & 255])];
        return Uint8Array.from([...core.HEADER, cmd | 0x40, status, ...core.pack7(Uint8Array.from(b)), 0xF7]);
    };
    return {
        st,
        send(m) {
            st.sent++;
            const cmd = m[5], body = core.unpack7(m.subarray(6, -1)), bv = new DataView(body.buffer);
            let status = 0;
            if (cmd === 2) {
                st.total = bv.getUint32(0); st.have = 0; st.on = 1; st.words = 0; st.feed = 0; st.img = [];
            } else if (cmd === 3) {
                const off = bv.getUint32(0), n = (body.length - 4) >> 1;
                if (off + n === st.have && n <= st.have)
                    ;
                else if (off !== st.have)
                    status = 2;
                else {
                    for (let i = 0; i < n; i++)
                        st.img[off + i] = bv.getUint16(4 + 2 * i);
                    st.have += n;
                }
            } else if (cmd === 4) {
                if (st.have !== st.total)
                    status = 2;
                else if (core.sumWords(st.img) !== bv.getUint32(0))
                    status = 3;
                else { st.on = 0; st.words = st.total; st.feed = opts.feedFails ? 6 : 3; }
            } else if (cmd === 6) {
                st.words = 0; st.on = 0; st.feed = 0; st.img = [];
            } else if (cmd === 5 && st.feed === 3) {
                st.confirmed += 40;
                if (st.confirmed >= 100)
                    st.feed = 5;
            }
            if (!(loseEvery && ++st.n % loseEvery === 0))
                queue.push(answer(cmd, status));
        },
        receive(ms) { return Promise.resolve(queue.shift() || null); },
    };
}
let clock = 0;
const fast = { wait: 5, poll: 1, now: () => clock++, sleep: () => Promise.resolve() };
let u = unit();
let r = await core.sendImage(u, words, () => {}, fast);
check(r.feed === 5 && r.stored && u.st.img.length === words.length && u.st.img.every((w, i) => w === words[i]), 'sendImage: the model unit holds the image, loaded');
check(r.bytes === 2 * words.length && r.sendMs >= 0 && r.loadMs >= 0, 'sendImage: the times are reported (bytes, sendMs, loadMs)');
u = unit(4);
r = await core.sendImage(u, words, () => {}, fast);
check(r.feed === 5 && u.st.img.every((w, i) => w === words[i]) && u.st.sent > msgs.length + 3, 'sendImage: every fourth answer lost: pieces sent again, the image exact');
u = unit(0, { feedFails: true });
r = await core.sendImage(u, words, () => {}, fast);
check(r.feed === 6, 'sendImage: a DSP that does not take it is reported');
threw = false;
try { await core.sendImage({ send() {}, receive: () => Promise.resolve(null) }, words, () => {}, fast); } catch (e) { threw = e instanceof core.ImageError; }
check(threw, 'sendImage: a silent device is reported, nothing more sent');

u = unit();
await core.sendImage(u, words, () => {}, fast);
r = await core.ask(u, core.message(core.CMD.CLEAR), 'remove', fast);
check(r.cmd === 6 && r.status === 0 && r.imageWords === 0 && core.message(core.CMD.CLEAR).join() === '240,125,68,87,83,6,247',
      'CLEAR: F0 7D 44 57 53 06 F7, answered, the model unit holds nothing');

// SMP2: the memory check against a model of sample-store 0.2's PROBE (as store.c answers it)
function prober(endState, opts = {}) {
    const st = { state: 0, done: 0, total: 7524, starts: 0 };
    const queue = [];
    const be = x => [(x >>> 24) & 255, (x >>> 16) & 255, (x >>> 8) & 255, x & 255];
    return {
        st,
        send(m) {
            const body = core.unpack7(m.subarray(6, -1));
            let status = 0;
            if (m[5] !== 7 || opts.old) { queue.push(Uint8Array.from([...core.HEADER, m[5] | 0x40, 1, 0xF7])); return; }
            if (body[0] === 1) {
                st.starts++;
                if (opts.busy || (st.state >= 1 && st.state <= 3)) status = 5;
                else { st.state = 2; st.done = 0; }
            } else if (st.state === 2 || st.state === 3) {
                st.done += 2000;
                if (st.done >= st.total / 2) st.state = 3;
                if (st.done >= st.total || (endState === 5 && st.state === 3)) { st.done = Math.min(st.done, st.total); st.state = endState; }
            }
            const b = [st.state, endState === 5 ? 0 : 10, st.state === 3 ? 1 : 0, 11, ...be(st.done), ...be(st.total), ...be(0x8C080010), ...be(0x1234), ...be(endState === 5 ? 0x4321 : 0)];
            if (!(opts.loseFirst && st.starts === 1 && body[0] === 1))
                queue.push(Uint8Array.from([...core.HEADER, 7 | 0x40, status, ...core.pack7(Uint8Array.from(b)), 0xF7]));
        },
        receive() { return Promise.resolve(queue.shift() || null); },
    };
}
let seen = [];
let pr = await core.checkMemory(prober(4), p => seen.push(p.state), fast);
check(pr.state === 4 && pr.done === 7524 && pr.total === 7524 && pr.areas === 11 && seen.includes(2) && seen.includes(3) && pr.ms >= 0,
      'checkMemory: a unit whose check passes: written, read back, passed, every frame counted');
pr = await core.checkMemory(prober(5), () => {}, fast);
check(pr.state === 5 && pr.addr === 0x8C080010 && pr.want === 0x1234 && pr.got === 0x4321 && pr.area === 0,
      'checkMemory: a failed check gives the address and both sums');
pr = await core.checkMemory(prober(4, { loseFirst: true }), () => {}, fast);
check(pr.state === 4, 'checkMemory: the start\'s answer lost: the start sent again finds the check running, and waits for it');
threw = false;
try { await core.checkMemory(prober(4, { old: true }), () => {}, fast); } catch (e) { threw = /no memory check/.test(e.message); }
check(threw, 'checkMemory: a unit without the command (SM01) is reported');
threw = false;
try { await core.checkMemory(prober(4, { busy: true }), () => {}, fast); } catch (e) { threw = /busy/.test(e.message); }
check(threw, 'checkMemory: a unit busy with a transfer is reported');
check(core.message(core.CMD.PROBE, [1]).join() === '240,125,68,87,83,7,0,1,247' && core.message(core.CMD.PROBE).join() === '240,125,68,87,83,7,247',
      'PROBE: F0 7D 44 57 53 07 00 01 F7 starts, F0 7D 44 57 53 07 F7 asks');

// SMP2 8: the code-place probe against a model of sample-store 0.3's X and of the DSP's memory
check([[0,1327810474],[1,450079277],[305419896,1459765706],[4294967295,3627931096],[2147483652,3504272872],[3735928559,2096960155]].every(([x, v]) => core.placeValue(x) === v),
      'placeValue: the same values as the Python model that sharcvm confirmed (six arguments)');
function xunit(mem, opts = {}) {
    // mem: Map of address -> 32-bit word; a call of fn returns placeValue(x), or opts.callWrong, or the DSP dies
    const st = { state: 0, op: 0, n: 0, done: 0, addr: 0, value: 0, left: 0, fn: 0, dead: false, polls: 0 };
    const queue = [];
    const be = x => [(x >>> 24) & 255, (x >>> 16) & 255, (x >>> 8) & 255, x & 255];
    const word = a => mem.get(a) || 0;
    const step = () => {
        if (st.dead) { if (++st.polls > 3) st.state = 6; return; }
        if (st.op === 1) { let s = 0; for (let i = 0; i < st.n; i++) s = (s + word(st.addr + 4 * i)) >>> 0; st.value = s; st.done = 1; st.state = 3; }
        else if (st.op === 2) {
            if (opts.dieOn === st.fn) { st.dead = true; return; }
            st.value = opts.callWrong === st.fn ? 1234 : core.placeValue(st.addr); st.done = 1; st.state = 3;
        } else {
            for (;;) {
                let s = 0; for (let i = 0; i < st.n; i++) s = (s + word(st.addr + 4 * i)) >>> 0;
                st.done++; st.value = s;
                if (s) { st.state = 4; return; }
                if (!st.left) { st.state = 3; return; }
                st.addr += 4 * st.n; st.n = Math.min(12, st.left); st.left -= st.n;
            }
        }
    };
    return {
        st,
        send(m) {
            const body = core.unpack7(m.subarray(6, -1)), v = new DataView(body.buffer);
            let status = 0;
            if (m[5] !== 8 || opts.old) { queue.push(Uint8Array.from([...core.HEADER, m[5] | 0x40, 1, 0xF7])); return; }
            if (body.length >= 13) {
                if (st.state === 1 || st.state === 2) status = 5;
                else {
                    Object.assign(st, { op: body[0], addr: v.getUint32(1), fn: v.getUint32(9), done: 0, value: 0, polls: 0, state: 2 });
                    const n = v.getUint32(5);
                    st.n = st.op === 2 ? 0 : Math.min(12, n); st.left = st.op === 3 ? n - st.n : 0;
                }
            } else if (st.state === 2)
                step();
            const b = [st.state, st.op, st.n, 0, ...be(st.done), ...be(st.addr), ...be(st.value), ...be(st.left), ...be(st.fn)];
            queue.push(Uint8Array.from([...core.HEADER, 8 | 0x40, status, ...core.pack7(Uint8Array.from(b)), 0xF7]));
        },
        receive() { return Promise.resolve(queue.shift() || null); },
    };
}
const xfast = { ...fast, poll: 0 };
const mem = new Map([[0x2e7000, 5], [0x2e7004, 7], [0x2e7030, 100]]);
const place = { id: 'pa', label: 'A', fn: 0x173817, sums: [[0x2e7000, 12, 12], [0x2e7030, 4, 100]] };
let xr = await core.xdo(xunit(mem), core.X_OP.PEEK, 0x2e7000, 12, 0, xfast);
check(xr.state === 3 && xr.value === 12, 'xdo: a peek gives the sum of the words');
let cp = await core.checkPlace(xunit(mem), place, 16, xfast);
check(cp.intact && cp.calls === 16 && !cp.wrong.length && !cp.stopped, 'checkPlace: code intact, 16 calls, every answer right');
cp = await core.checkPlace(xunit(new Map([[0x2e7000, 6], [0x2e7004, 7], [0x2e7030, 100]])), place, 16, xfast);
check(!cp.intact && cp.changedAt === 0x2e7000 && cp.calls === 0, 'checkPlace: changed code is found and the routine is not called');
cp = await core.checkPlace(xunit(mem, { callWrong: 0x173817 }), place, 4, xfast);
check(cp.intact && cp.calls === 4 && cp.wrong.length === 4 && cp.wrong[0].got === 1234, 'checkPlace: wrong answers are counted and shown');
cp = await core.checkPlace(xunit(mem, { dieOn: 0x173817 }), place, 4, xfast);
check(cp.intact && cp.calls === 0 && /call 1/.test(cp.stopped) && /stopped answering/.test(cp.stopped), 'checkPlace: a DSP that stops on the call is reported with the step');
let sm = await core.scanMarks(xunit(new Map()), [{ lo: 0x200c2124, words: 1000, what: 'a' }, { lo: 0x2e7124, words: 951, what: 'b' }], xfast);
check(sm.length === 2 && sm.every(r => r.clean && !r.hits.length), 'scanMarks: clean ranges are clean');
sm = await core.scanMarks(xunit(new Map([[0x200c2124 + 4 * 100, 9], [0x200c2124 + 4 * 500, 3]])), [{ lo: 0x200c2124, words: 1000, what: 'a' }], xfast);
check(!sm[0].clean && sm[0].hits.length === 2 && sm[0].hits[0].addr === 0x200c2124 + 48 * 8 && sm[0].hits[0].value === 9
      && sm[0].hits[1].addr === 0x200c2124 + 48 * 41 && sm[0].hits[1].value === 3, 'scanMarks: two written places found, each with its address, the scan going on after each');
threw = false;
try { await core.xdo(xunit(mem, { old: true }), core.X_OP.PEEK, 0x2e7000, 12, 0, xfast); } catch (e) { threw = /no code-place probe/.test(e.message); }
check(threw, 'xdo: a unit without the command (SM01, SM02) is reported');
check(core.message(core.CMD.X, [1, 0, 0x2e, 0x70, 0, 0, 0, 0, 12, 0, 0, 0, 0]).length === 6 + 15 + 1 && core.message(core.CMD.X).join() === '240,125,68,87,83,8,247',
      'X: 13 body bytes (the operation and three numbers) start one, F0 7D 44 57 53 08 F7 asks');

// SMP6 (SM04, sample-store 0.4): the 'DWS2' image, sending eight pieces at a time, arming
const F2 = core.FORMAT[2];
const named = parsed.map(p => ({ frames: p.frames, rate: p.rate, name: p.name }));
const w2 = core.buildImage(named, F2), b2 = new DataView(Uint16Array.from(w2).buffer);
const name2 = k => String.fromCharCode(...new Uint8Array(b2.buffer, 24 + 32 * k, 16)).replace(/\0+$/, '');
check(core.formatFor(4) === F2 && core.formatFor(3) === core.FORMAT[1] && F2.dirWords === 1028 && F2.max === 64 && F2.capWords === 0x800000,
      'formatFor: version 4 takes the DWS2 image (64 samples, 16 MB), older builds the first one');
check(b2.getUint32(0, true) === 0x32535744 && b2.getUint32(4, true) === 3 && b2.getUint32(8, true) === 2056 && b2.getUint32(12, true) === 9600
      && b2.getFloat32(16, true) === 1 && b2.getUint32(20, true) === 0 && b2.getUint32(8 + 32, true) === 2056 + 2 * 9600
      && Math.abs(b2.getFloat32(16 + 32, true) - 44100 / 48000) < 1e-6 && w2.length === core.wordsOf(parsed.map(p => p.frames.length), F2),
      'buildImage (DWS2): the magic, the count, eight words a sample, the frames after 514 directory words');
check(name2(0) === 'KICK-16-MONO' && name2(1) === 'TONE-24-STER' && name2(2) === 'BLIP-F32-MON' && b2.getInt16(2056, true) === parsed[0].frames[0]
      && b2.getInt16(2056 + 2 * 9599, true) === parsed[0].frames[9599], 'buildImage (DWS2): the names (12 characters, capitals) and the frames');
check(core.sampleName('My Kick #3 (final).WAV') === 'MY KICK #3 F' && core.sampleName('été.wav') === 'T' && core.sampleName('.wav') === 'SAMPLE',
      'sampleName: no extension, capitals, plain characters, 12 at most, never empty');
threw = false;
try { core.buildImage(Array.from({ length: 65 }, () => named[2]), F2); } catch (e) { threw = e instanceof core.ImageError; }
check(threw, 'buildImage (DWS2): 65 samples are refused');
u = unit();
r = await core.sendImage(u, w2, () => {}, { ...fast, dirWords: F2.dirWords, window: 8 });
check(r.feed === 5 && u.st.img.length === w2.length && u.st.img.every((w, i) => w === w2[i]) && r.resent === 0,
      'sendImage, eight at a time: the model unit holds the image, nothing sent again');
u = unit(5);
r = await core.sendImage(u, w2, () => {}, { ...fast, dirWords: F2.dirWords, window: 8 });
check(r.feed === 5 && u.st.img.length === w2.length && u.st.img.every((w, i) => w === w2[i]),
      'sendImage, eight at a time, every fifth answer lost: the image exact');
{
    // a unit that drops every second WRITE it is sent back to back (it answers the next one "out of order")
    const inner = unit();
    let burst = 0;
    const flaky = { st: inner.st, receive: ms => inner.receive(ms),
                    send(m) { if (m[5] === 3 && ++burst % 2 === 0) return; inner.send(m); } };
    r = await core.sendImage(flaky, w2, () => {}, { ...fast, dirWords: F2.dirWords, window: 8 });
    check(r.feed === 5 && inner.st.img.length === w2.length && inner.st.img.every((w, i) => w === w2[i]),
          'sendImage, eight at a time, a unit that loses every second piece: the image exact');
}
{
    const be = x => [(x >>> 24) & 255, (x >>> 16) & 255, (x >>> 8) & 255, x & 255];
    const armer = value => { const q = []; let fn = 0; return { get fn() { return fn; },
        send(m) { const b = core.unpack7(m.subarray(6, -1)); if (b.length >= 13) fn = new DataView(b.buffer).getUint32(9);
                  q.push(Uint8Array.from([...core.HEADER, 8 | 0x40, 0, ...core.pack7(Uint8Array.from([3, 4, 0, 0, ...be(1), ...be(0), ...be(value), ...be(0), ...be(fn)])), 0xF7])); },
        receive: () => Promise.resolve(q.shift() || null) }; };
    let a1 = armer(core.ARMED), ar = await core.armEngine(a1, 0x18b05a, xfast);
    check(ar.armed && a1.fn === 0x18b05a, 'armEngine: X operation 4 with the engine\'s address; the DSP\'s answer ARM1 means armed');
    ar = await core.armEngine(armer(7), 0x18b05a, xfast);
    check(!ar.armed, 'armEngine: any other answer is not armed');
}

// SMP7 (SM05, sample-store 0.5): long pieces and the fast-link test
check(core.lpWord(0x1234, 0) === 0xac768c51 && core.lpWord(0x1234, 1) === 0x0daf0600 && core.lpWord(0x1234, 2999) === 0x201067de
      && core.lpWord(0xffffffff, 5) === 0xdd784361, 'lpWord: the pattern sample-store\'s lp_word sends (values from its C arithmetic)');
u = unit();
{
    let writes = 0;
    const counted = { st: u.st, receive: ms => u.receive(ms), send(m) { writes += m[5] === 3; u.send(m); } };
    r = await core.sendImage(counted, w2, () => {}, { ...fast, dirWords: F2.dirWords, piece: core.LONG_PIECE });
    u.writes = writes;
}
check(r.feed === 5 && u.st.img.length === w2.length && u.st.img.every((w, i) => w === w2[i])
      && u.writes === Math.ceil(w2.length / core.LONG_PIECE),
      `sendImage, pieces of ${core.LONG_PIECE} words: the image exact in ${Math.ceil(w2.length / core.LONG_PIECE)} WRITEs`);
check(core.message(core.CMD.WRITE, new Uint8Array(4 + 2 * core.LONG_PIECE)).length <= 16384,
      'a WRITE of the long piece fits the 16 KB the OS delivers');
function lpunit(opts = {}) {
    // the unit for the fast-link test: X (peek, LP on, LP off), CFPEEK of the ready line, LP; opts.wired: the link
    // carries the pattern into DSP memory; opts.refuse: the DSP refuses LP on
    const be = x => [(x >>> 24) & 255, (x >>> 16) & 255, (x >>> 8) & 255, x & 255];
    const st = { port: false, at: 0, count: 0, ls: 0, sent: 0, seed: 0, polls: 0, mem: new Map(), x: null };
    const q = [];
    const reply = (cmd, status, b) => q.push(Uint8Array.from([...core.HEADER, cmd | 0x40, status, ...core.pack7(Uint8Array.from(b)), 0xF7]));
    return { st,
        send(m) {
            const cmd = m[5], body = core.unpack7(m.subarray(6, -1)), v = new DataView(body.buffer);
            if (cmd === 10) {
                const ready = st.port && opts.wired ? 1 : 0;
                reply(10, 0, [0, ready]);
            } else if (cmd === 8) {
                if (body.length >= 13) {
                    const op = body[0], a = v.getUint32(1), c = v.getUint32(9);
                    let value = 0;
                    if (op === 1) value = st.mem.get(a) || (a >= 0x30000000 ? 0x1000 + (a & 0xff) : 0);
                    else if (op === 5 && !opts.refuse) { st.port = true; st.at = 0x84000000 + 4 * a; st.count = c; value = core.LP_ON; }
                    else if (op === 6) { st.port = false; value = core.LP_OFF; }
                    st.x = [3, op, 0, 0, ...be(1), ...be(a), ...be(value), ...be(0), ...be(c)];
                    reply(8, 0, [2, op, 0, 0, ...be(0), ...be(a), ...be(0), ...be(0), ...be(c)]);
                } else reply(8, 0, st.x);
            } else if (cmd === 12) {
                if (body.length >= 9 && body[0] === 1) { st.ls = 1; st.sent = 0; st.seed = v.getUint32(5); st.count = v.getUint32(1); }
                else if (body[0] === 2 && st.ls === 1) st.ls = 4;
                else if (st.ls === 1) {
                    if (!(st.port && opts.wired)) { if (++st.polls > 3) st.ls = 3; }
                    else {
                        const n = Math.min(st.count - st.sent, 100000);
                        for (let i = st.sent; i < st.sent + n; i++)
                            if (i < 4 || i === st.count >>> 1 || i === st.count - 1)
                                st.mem.set(st.at + 4 * i, opts.garble && i === 2 ? 0 : core.lpWord(st.seed, i));
                        st.sent += n;
                        if (st.sent >= st.count) st.ls = 2;
                    }
                }
                reply(12, 0, [st.ls, 0, 0, 1, ...be(st.count), ...be(st.sent), ...be(9), ...be(0), ...be(st.seed)]);
            } else reply(cmd, 1, []);
        },
        receive() { return Promise.resolve(q.shift() || null); } };
}
{
    let lu = lpunit({ wired: true }), lr = await core.fastLinkTest(lu, { ...xfast, slot: 3, seed: 0x1234 });
    check(lr.on && lr.readyBefore === 0 && lr.readyAfter === 1 && lr.state === 2 && lr.sent === 0x40000 && lr.at === 0x88300000
          && lu.st.at === 0x88300000 && lr.checks.length === 6 && lr.checks.every(c => c.got === c.want) && lr.off && !lu.st.port,
          'fastLinkTest, a wired link: the port on at the slot\'s area, ready after, 1 MB sent, six words right, the port off');
    lu = lpunit({ wired: false });
    lr = await core.fastLinkTest(lu, { ...xfast, slot: 0, seed: 7 });
    check(lr.on && lr.readyAfter === 0 && lr.state === 3 && lr.sent === 0 && lr.checks.length === 0 && lr.off,
          'fastLinkTest, lines not connected: no ready, the Digitone gives up (stalled), nothing to check, the port off');
    lr = await core.fastLinkTest(lpunit({ refuse: true }), { ...xfast, slot: 0, seed: 7 });
    check(!lr.on && lr.readyAfter === undefined, 'fastLinkTest: a DSP that does not turn the port on ends the test there');
    lr = await core.fastLinkTest(lpunit({ wired: true, garble: true }), { ...xfast, slot: 1, seed: 9 });
    check(lr.state === 2 && lr.checks.filter(c => c.got !== c.want).length === 1 && lr.checks.find(c => c.got !== c.want).i === 2,
          'fastLinkTest: a word that arrives wrong is shown with its index');
}

// SMP8 (SM06, sample-store 0.6): 400 MB, sector pieces, the load over the page link
check(core.formatFor(6) === core.FORMAT[3] && core.formatFor(5) === core.FORMAT[2] && core.FORMAT[3].capWords === 0x0C800000
      && core.FORMAT[3].dirWords === 1028, 'formatFor: version 6 takes 400 MB with the same directory');
check(core.message(core.CMD.WRITE, new Uint8Array(4 + 2 * core.SECTOR_PIECE)).length <= 16384 && core.SECTOR_PIECE % 256 === 0,
      'a WRITE of 6,144 words is whole sectors and fits the 16 KB the OS delivers');
u = unit();
{
    let writes = 0, aligned = true;
    const counted = { st: u.st, receive: ms => u.receive(ms), send(m) {
        if (m[5] === 3) { writes++; const b = core.unpack7(m.subarray(6, -1)); if (new DataView(b.buffer).getUint32(0) % 256) aligned = false; }
        u.send(m); } };
    r = await core.sendImage(counted, w2, () => {}, { ...fast, dirWords: F2.dirWords, piece: core.SECTOR_PIECE, loadTotal: w2.length * 2 });
    check(r.feed === 5 && u.st.img.every((w, i) => w === w2[i]) && writes === Math.ceil(w2.length / core.SECTOR_PIECE) && aligned,
          'sendImage, 6,144-word pieces: every piece starts on a sector, the image exact');
}
{
    const be = x => [(x >>> 24) & 255, (x >>> 16) & 255, (x >>> 8) & 255, x & 255];
    // a unit whose load moves on one step an answer, and ends as told
    const loader = (endState, why = 0) => { const q = []; let st = 1, sent = 0; const bytes = 6400000;
        return { send(m) { if (m[5] !== 13) return;
            const body = core.unpack7(m.subarray(6, -1));
            if (body[0] === 1) { st = 1; sent = 0; }
            else if (st < endState) { st = Math.min(st + 1, endState); if (st === 9 && endState === 10) st = 10; sent = st >= 5 ? bytes : sent; }
            const done = st >= 9;
            q.push(Uint8Array.from([...core.HEADER, 13 | 0x40, 0, ...core.pack7(Uint8Array.from([st, st === 10 ? why : 0, 0, 6,
                ...be(bytes), ...be(st === 10 ? 1000000 : sent), ...be(1500), ...be(3300), ...be(done ? 3400 : 100), ...be(0x1234), ...be(0)])), 0xF7])); },
          receive: () => Promise.resolve(q.shift() || null) }; };
    let lu = loader(9), seen = [];
    let lr = await core.loadStart(lu, xfast);
    lr = await core.loadWait(lu, x => seen.push(x.state), { ...xfast, poll: 0 });
    const f = core.loadRates(lr);
    check(lr.state === 9 && lr.step === 'done' && seen.length >= 3 && Math.abs(f.seconds - 3400 / 1500) < 1e-9
          && Math.abs(f.cardMBs - 6.4 / (1500 / 1500)) < 1e-9 && Math.abs(f.linkMBs - 6.4 / (3300 / 1500)) < 1e-9,
          'loadStart and loadWait: the load followed to "done"; the +Drive and link rates from the frame counts');
    lu = loader(10, 4);
    await core.loadStart(lu, xfast);
    lr = await core.loadWait(lu, () => {}, { ...xfast, poll: 0 });
    check(lr.state === 10 && lr.why === 'sending' && lr.sent === 1000000, 'loadWait: a failed load names its step ("sending")');
}

// SMP9 (SM07, sample-store 0.7): each piece written by the unit's loader task, the writing flag, PROF
{
    const be = x => [(x >>> 24) & 255, (x >>> 16) & 255, (x >>> 8) & 255, x & 255];
    // a version-7 unit: a WRITE is answered at once with the writing flag; the piece is taken after `polls` STATUS
    // questions (the task got the processor); a WRITE or END meanwhile is answered busy; PROF answers fixed counts
    const unit7 = (o = {}) => {
        const st = { on: 0, total: 0, have: 0, img: [], words: 0, feed: 0, confirmed: 0, pend: null, asked: 0, card: 0,
                     writes: 0, busy: 0, status: 0, resets: 0, profs: 0, fails: o.failOnce ? 1 : 0 };
        const q = [];
        const answer = (cmd, status) => Uint8Array.from([...core.HEADER, cmd | 0x40, status, ...core.pack7(Uint8Array.from(
            [7, st.on | (st.pend ? 2 : 0), st.feed, st.card, ...[core.FORMAT[3].capWords, st.words, st.have, st.confirmed, 0].flatMap(be)])), 0xF7]);
        const prof = () => { const b = new Uint8Array(136), v = new DataView(b.buffer);
            v.setUint32(0, 1000); v.setUint32(4 + 4 * 7, 500); v.setUint32(4 + 4 * 6, 100); v.setUint32(4 + 4 * 1, 300);
            v.setUint32(4 + 4 * 2, 100); v.setUint32(68, 250); v.setUint16(72 + 2 * 6, 20); v.setUint16(104 + 2 * 2, 250); return b; };
        return { st, send(m) {
            const cmd = m[5], body = core.unpack7(m.subarray(6, -1)), bv = new DataView(body.buffer);
            let status = 0;
            if (cmd === 14) {
                st.profs++;
                if (body[0] === 1) st.resets++;
                q.push(Uint8Array.from([...core.HEADER, 14 | 0x40, 0, ...core.pack7(prof()), 0xF7]));
                return;
            }
            if (cmd === 2) { st.total = bv.getUint32(0); st.have = 0; st.on = 1; st.words = 0; st.feed = 0; st.img = []; }
            else if (cmd === 3) {
                st.writes++;
                const off = bv.getUint32(0), n = (body.length - 4) >> 1;
                if (st.pend) { status = 5; st.busy++; }
                else if (off + n === st.have && n <= st.have) ;
                else if (off !== st.have) status = 2;
                else { st.pend = { off, n, w: Array.from({ length: n }, (_, i) => bv.getUint16(4 + 2 * i)) }; st.asked = 0; }
            } else if (cmd === 4) {
                if (st.pend) status = 5;
                else if (st.have !== st.total) status = 2;
                else if (core.sumWords(st.img) !== bv.getUint32(0)) status = 3;
                else { st.on = 0; st.words = st.total; st.feed = 3; }
            } else if (cmd === 5) {
                if (st.pend && ++st.asked >= (o.polls || 2) && !o.never) {
                    if (st.fails) { st.fails--; st.card = 255; }
                    else { st.pend.w.forEach((x, i) => { st.img[st.pend.off + i] = x; }); st.have += st.pend.n; st.card = 0; }
                    st.pend = null;
                }
                if (st.feed === 3) { st.confirmed += 40; if (st.confirmed >= 100) st.feed = 5; }
            }
            q.push(answer(cmd, status));
        }, receive: () => Promise.resolve(q.shift() || null) };
    };
    const w3 = core.buildImage(named, core.FORMAT[3]);
    const pieces = Math.ceil((w3.length) / core.SECTOR_PIECE);
    let u7 = unit7(), sleeps = [];
    let r7 = await core.sendImage(u7, w3, () => {}, { ...fast, sleep: ms => { sleeps.push(ms); return Promise.resolve(); },
        dirWords: 1028, piece: core.SECTOR_PIECE, loadTotal: w3.length * 2, pause: 7 });
    check(r7.feed === 5 && u7.st.img.length === w3.length && u7.st.img.every((x, i) => x === w3[i]) && u7.st.writes === pieces
          && u7.st.busy === 0 && sleeps.filter(x => x === 7).length === pieces,
          'sendImage, version 7: one WRITE a piece, the next only once the writing flag clears; the pause between pieces');
    check(sleeps.filter(x => x !== 7 && x !== fast.poll).length === 0,
          'sendImage, version 7: no timer between the questions while a piece is written (a hidden tab\'s timers are slowed)');
    check(r7.sendProf && r7.sendProf.frames === 1000 && r7.sendProf.prio[7] === 500 && r7.sendProf.wait[6] === 20 && r7.loadProf
          && u7.st.resets === 2 && u7.st.profs === 3,
          'sendImage, version 7: PROF from zero before the send, read and started again before END, read after the load');
    const txt = core.profText(r7.sendProf);
    check(txt.includes('MIDI and USB 50 %') && txt.includes('idle 30 %') && txt.includes('the screen and keys 10 %')
          && txt.includes('+Drive busy 25 %') && txt.includes('waited for by the screen and keys 2 %'),
          `profText: "${txt}"`);
    u7 = unit7({ failOnce: true });
    r7 = await core.sendImage(u7, w3, () => {}, { ...fast, dirWords: 1028, piece: core.SECTOR_PIECE, loadTotal: w3.length * 2 });
    check(r7.feed === 5 && u7.st.img.every((x, i) => x === w3[i]) && u7.st.writes === pieces + 1 && r7.resent === 1,
          'sendImage, version 7: a piece the +Drive refused is sent again, the image exact');
    u7 = unit7({ never: true });
    let err = '';
    try { await core.sendImage(u7, w3, () => {}, { ...fast, dirWords: 1028, piece: core.SECTOR_PIECE, writeWait: 50 }); }
    catch (e) { err = e.message; }
    check(/did not finish writing piece 1/.test(err), 'sendImage, version 7: a write that never ends stops the send with its piece');
    const rep = core.parseReply(Uint8Array.from([...core.HEADER, 5 | 0x40, 0, ...core.pack7(Uint8Array.from([7, 3, 0, 0, ...new Array(20).fill(0)])), 0xF7]));
    check(rep.receiving === 1 && rep.writing === 1, 'parseReply: receiving and writing from the second byte');
    const u6 = unit();
    const r6 = await core.sendImage(u6, w2, () => {}, { ...fast, dirWords: F2.dirWords });
    check(r6.feed === 5 && r6.sendProf === null && r6.loadProf === null, 'sendImage, earlier versions: no PROF asked');
}

writeFileSync(join(OUT, 'page.json'), JSON.stringify({
    files: Object.keys(files), words: [...words], sum: core.sumWords(words),
    messages: msgs.map(m => Buffer.from(m).toString('hex')),
    hello: Buffer.from(core.message(core.CMD.HELLO)).toString('hex'),
    status: Buffer.from(core.message(core.CMD.STATUS)).toString('hex'),
    clear: Buffer.from(core.message(core.CMD.CLEAR)).toString('hex') }));
console.log(failed ? `${failed} FAILED` : `all passed; out/SM3/page.json written (${words.length} words, ${msgs.length} messages)`);
process.exit(failed ? 1 : 0);
