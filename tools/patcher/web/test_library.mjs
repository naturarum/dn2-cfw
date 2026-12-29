// SPDX-License-Identifier: GPL-2.0-or-later
// test_library.mjs - the sample library's layer (smplib.js) against the stand-in unit (fakeunit.js), in Node:
//   node tools/patcher/web/test_library.mjs
// The state and entries both ways, the audio preparation, the room planner, every change end to end with the data
// checked in the stand-in's pool, the pacing of the pieces, and each fault the stand-in can inject.
import * as L from './smplib.js';
import { FakeUnit, demoUnit, demoSamples } from './fakeunit.js';

let failed = 0, passed = 0;
const check = (ok, what) => { console.log((ok ? 'PASS  ' : 'FAIL  ') + what); if (ok) passed++; else failed++; };
const rejects = async (p, code) => { try { await p; return false; } catch (e) { return code ? e.code === code : true; } };
const same = (a, b) => a.length === b.length && a.every((x, i) => x === b[i]);

// a unit, its link, and the page's options on the unit's clock
function setup(opt = {}) {
    const unit = new FakeUnit(opt);
    const link = unit.link();
    const o = { now: link.now, sleep: link.sleep, wait: 3000, poll: 100 };
    return { unit, link, o };
}

function tone(n, hz = 48000, f = 440, amp = 0.5) {
    const x = new Float32Array(n);
    for (let i = 0; i < n; i++) x[i] = amp * Math.sin(2 * Math.PI * f * i / hz);
    return x;
}
const prep = (n, name = 'TONE', hz = 48000, f = 440) => L.prepareAudio({ channels: [tone(n, hz, f)], rate: hz }, { name });

// ---- the state and the entries ----
{
    const s = { version: 8, flags: L.FLAG.PUT | L.FLAG.WRITING | L.FLAG.MOVING, step: L.STEP.MOVING, drive: -5,
                poolBytes: L.POOL_DATA, seq: 0x01020304, received: 123456, done: 77, total: 99, failed: [1, 7, 32, 33, 64] };
    const p = L.parseState(L.buildState(s));
    check(p.version === 8 && p.putOpen && p.writing && p.moving && !p.busy && !p.held && p.step === 8 && p.drive === -5 &&
          p.poolBytes === 419364864 && p.seq === 0x01020304 && p.received === 123456 && p.done === 77 && p.total === 99 &&
          same(p.failed, [1, 7, 32, 33, 64]), 'state: 32 bytes there and back, signed +Drive result, failed slots by bit');
    const b = L.buildState(s);
    check(b.length === 32 && b[0] === 8 && b[3] === 0xFB && b[24] === 0x80 && b[27] === 0x41 && b[28] === 0x80 && b[31] === 1,
          'state: big-endian, slot 1 is bit 0 of byte 24..27, slot 33 bit 0 of 28..31');
    check(L.parseState(Uint8Array.from([7, 0, 0])).short === true && L.parseState(Uint8Array.from([7, 0, 0])).version === 7,
          'state: an older build\'s short answer gives its version only');
    const e = { offset: 0x10200, frames: 48001, hz: 44100, sum: 0xDEADBEEF, name: 'KICK 1' };
    const eb = L.buildEntry(e), pe = L.parseEntry(eb, 5);
    check(eb.length === 48 && pe.used && pe.slot === 5 && pe.offset === 0x10200 && pe.frames === 48001 && pe.hz === 44100 &&
          pe.sum === 0xDEADBEEF && pe.name === 'KICK 1' && Math.abs(pe.rate - 44100 / 48000) < 1e-7 && pe.bytes === 96256,
          'entry: 48 bytes there and back, the rate as a float\'s bits, the extent rounded up to 512');
    check(eb[4] === 0 && eb[5] === 1 && eb[6] === 2 && eb[7] === 0 && eb[20] === 75 && eb[26] === 0 && eb[35] === 0 &&
          L.bitsRate(L.rateBits(48000)) === 1 && L.rateBits(48000) === 0x3F800000, 'entry: offsets and fields as the note\'s table');
    const msg = L.message(L.CMD.PUT, [1, ...eb]), back = L.parseMessage(msg);
    check(back.cmd === L.CMD.PUT && same([...back.body], [1, ...eb]) && msg.every((x, i) => i === 0 || i === msg.length - 1 || x < 128),
          'messages: 7-bit packed there and back');
    const a = L.parseAnswer(L.answer(L.CMD.STATUS, 5, L.buildState({ step: 2 })));
    check(a.cmd === 5 && a.status === 5 && a.state.step === 2 && L.parseAnswer(L.answer(L.CMD.DIR, 0, new Uint8Array(48))).state === undefined,
          'answers: the state parsed, except for DIR and OUTLINE');
}

// ---- the audio ----
{
    const l = new Float32Array([0.5, -0.5, 1, 0.25]), r = new Float32Array([0.5, 0.5, 1, -0.25]);
    const m = L.toMono([l, r]);
    check(same([...m], [0.5, 0, 1, 0]), 'audio: stereo mixed to mono (the mean)');
    const q = L.quantise(new Float64Array([0, 1, -1, 1.5, -1.5, 0.5 / 32767, -0.5 / 32767, 1.4 / 32767]));
    check(same([...q.frames], [0, 32767, -32767, 32767, -32768, 1, -1, 1]) && q.clipped === 2,
          'audio: 16-bit by x * 32767 rounded half away from zero, two frames limited');
    const f = Int16Array.from([1, -1, 32767, -32768]);
    check(L.sumOf(f) === (1 + 0xFFFF + 0x7FFF + 0x8000) >>> 0, 'audio: the sum of the frames as unsigned 16-bit words');
    const big = new Int16Array(70000).fill(-1);
    check(L.sumOf(big) === (70000 * 0xFFFF) % 0x100000000, 'audio: the sum wraps at 2^32');
    const o = L.outlineOf(Int16Array.from({ length: 1280 }, (_, i) => i < 640 ? 32767 : -32768));
    const cols = L.outlineColumns(o);
    check(o.length === 256 && cols[0][0] === 127 && cols[0][1] === 127 && cols[127][0] === -127 && cols[127][1] === -127,
          'outline: 128 columns of (min, max), -127..127');
    const short = L.outlineColumns(L.outlineOf(Int16Array.from([16384, -16384, 0])));
    check(short.every((c, i) => c[0] <= c[1] && (!i || (c[0] <= short[i - 1][1] && c[1] >= short[i - 1][0]))) && short[0][1] === 64 && short[64][0] === -64 && short[127][1] === 0,
          'outline: a 3-frame sample fills 128 columns, with a line from frame to frame');
    const sweep = L.outlineColumns(L.outlineOf(Int16Array.from({ length: 12800 }, (_, i) => Math.round(32767 * Math.sin(i / 3)))));
    check(sweep.every(c => c[0] <= c[1] && c[0] < -120 && c[1] > 120), 'outline: each column spans its frames\' min and max');
    const p = L.prepareAudio({ channels: [tone(4800, 48000, 440, 0.1), tone(4800, 48000, 440, 0.1)], rate: 44100, sourceChannels: 2 },
        { name: 'my kick.wav', normalise: true });
    const peak = Math.max(...[...p.frames].map(Math.abs));
    check(Math.abs(peak - Math.round(32767 * Math.pow(10, -0.3 / 20))) <= 1 && Math.abs(p.notes.gainDb - 19.7) < 0.1 &&
          p.notes.stereo && p.hz === 44100 && p.rateBits === L.rateBits(44100), 'audio: normalised to -0.3 dBFS, stereo noted, the file\'s own rate kept');
    check(p.sum === L.sumOf(p.frames) && same([...p.outline], [...L.outlineOf(p.frames)]) && p.bytes === 9728,
          'audio: the prepared sample carries its sum, outline and extent');
    const quiet = new Float32Array(1000);
    quiet.set(tone(200, 48000, 1000, 0.5), 300);
    const t = L.prepareAudio({ channels: [quiet], rate: 48000 }, { trim: true });
    check(t.frames.length <= 200 && t.frames.length >= 190 && t.notes.trimmed[0] >= 300 && t.notes.trimmed[1] >= 500,
          'audio: silence trimmed from both ends');
    check(await rejects(Promise.resolve().then(() => L.prepareAudio({ channels: [new Float32Array(100)], rate: 48000 }))),
          'audio: a silent file is refused');
    const loud = L.prepareAudio({ channels: [new Float32Array([0.5, 1.2, -1.3, 0])], rate: 48000 });
    const long = L.prepareAudio({ channels: [tone(8000 * 61, 8000)], rate: 8000 });
    check(loud.notes.clipped === 2 && L.notable(loud) && long.notes.long && !L.notable(prep(100)), 'audio: clipping and length noted');
    // a WAV through smpimage.js's parser
    const wav = (() => {
        const n = 1000, h = new Uint8Array(44 + n * 4), v = new DataView(h.buffer);
        h.set([...'RIFF'].map(c => c.charCodeAt(0)), 0); v.setUint32(4, 36 + n * 4, true);
        h.set([...'WAVEfmt '].map(c => c.charCodeAt(0)), 8); v.setUint32(16, 16, true); v.setUint16(20, 1, true);
        v.setUint16(22, 2, true); v.setUint32(24, 22050, true); v.setUint32(28, 22050 * 4, true); v.setUint16(32, 4, true);
        v.setUint16(34, 16, true); h.set([...'data'].map(c => c.charCodeAt(0)), 36); v.setUint32(40, n * 4, true);
        for (let i = 0; i < n; i++) { v.setInt16(44 + 4 * i, 1000, true); v.setInt16(46 + 4 * i, 3000, true); }
        return h;
    })();
    const w = L.prepareAudio(L.fromWav(L.parseWav(wav)), { name: 'x' });
    check(w.hz === 22050 && w.frames.length === 1000 && w.frames.every(x => x === 2000) && w.notes.stereo && L.sniffRate(wav) === 22050,
          'audio: a 16-bit stereo WAV at 22,050 Hz: mixed exactly, its rate kept and sniffed');
    // AIFF
    const aiff = (() => {
        const n = 4, data = [0x40, 0x00, 0xC0, 0x00, 0x20, 0x00, 0x00, 0x00];
        const comm = [0, 1, 0, 0, 0, n, 0, 16, 0x40, 0x0E, 0xAC, 0x44, 0, 0, 0, 0, 0, 0];  // 44100 as an extended
        const ssnd = [0, 0, 0, 0, 0, 0, 0, 0, ...data];
        const chunk = (id, b) => [...id].map(c => c.charCodeAt(0)).concat([0, 0, 0, b.length], b);
        const body = [...'AIFF'].map(c => c.charCodeAt(0)).concat(chunk('COMM', comm), chunk('SSND', ssnd));
        return Uint8Array.from([...'FORM'].map(c => c.charCodeAt(0)).concat([0, 0, 0, body.length], body));
    })();
    const ai = L.parseAiff(aiff);
    check(ai.rate === 44100 && same([...ai.channels[0]], [0.5, -0.5, 0.25, 0]) && L.sniffRate(aiff) === 44100, 'audio: AIFF read, its rate an 80-bit extended');
    const flac = new Uint8Array(42); flac.set([0x66, 0x4C, 0x61, 0x43], 0); flac[18] = 0x0B; flac[19] = 0xB8; flac[20] = 0x00;
    const mp3 = Uint8Array.from([0xFF, 0xFB, 0x90, 0x64, 0, 0, 0, 0, 0, 0, 0, 0, 0]);
    check(L.sniffRate(flac) === 48000 && L.sniffRate(mp3) === 44100 && L.sniffRate(new Uint8Array(20)) === null,
          'audio: the rate read from FLAC and MP3 headers; none from noise');
    // names
    check(L.nameFrom('/x/My Kick (hard)_01.wav') === 'MY KICK HARD_01' && L.nameFrom('808 Snare.final.aif') === '808 SNARE FINAL' &&
          L.nameFrom('ééé.wav') === 'SAMPLE' && L.nameFrom('a very long file name indeed.wav').length === 16,
          'names: capitals, digits, space and + - _ #, at most 16 kept');
    check(L.uniqueName('KICK', ['KICK', 'KICK 2']) === 'KICK 3' && L.uniqueName('LONG NAME HERE X', ['LONG NAME HERE Y']) === 'LONG NAME 2' &&
          L.uniqueName('SNARE', ['KICK']) === 'SNARE', 'names: unique in the 12 characters the Digitone shows');
}

// ---- the room ----
{
    const K = 512, lo = L.POOL_START, hi = lo + 100 * K;
    const ex = [{ slot: 1, offset: lo, bytes: 10 * K }, { slot: 2, offset: lo + 15 * K, bytes: 10 * K },
                { slot: 3, offset: lo + 28 * K, bytes: 10 * K }, { slot: 4, offset: lo + 40 * K, bytes: 50 * K }];
    // gaps: 5 at 10, 3 at 25, 2 at 38, 10 at 90
    let p = L.planPlace(ex, 3 * K, lo, hi);
    check(p.ok && p.offset === lo + 25 * K && !p.moves.length, 'room: the smallest gap that fits (best fit)');
    p = L.planPlace(ex, 10 * K, lo, hi);
    check(p.ok && p.offset === lo + 90 * K && !p.moves.length, 'room: the end of the pool when only it fits');
    p = L.planPlace(ex, 12 * K, lo, hi);
    check(p.ok && p.moves.length > 0 && !L.checkPlan(ex, p, 12 * K, lo, hi), `room: fragmented: a plan of ${p.moves.length} moves, ${p.movedBytes / K} sectors moved, checked`);
    const total = L.usedBytes(ex), free = 100 * K - total;
    p = L.planPlace(ex, free, lo, hi);
    check(p.ok && !L.checkPlan(ex, p, free, lo, hi) && p.offset + free === hi, 'room: all of the free room in one piece by compaction');
    p = L.planPlace(ex, free + K, lo, hi);
    check(!p.ok && p.short === K, 'room: refused when the total room is short, by how much');
    // fewest bytes: a big sample low, small ones above: compaction starts above the big one
    const ex2 = [{ slot: 1, offset: lo + K, bytes: 60 * K }, { slot: 2, offset: lo + 62 * K, bytes: 2 * K },
                 { slot: 3, offset: lo + 66 * K, bytes: 2 * K }];
    p = L.planPlace(ex2, 33 * K, lo, hi);
    check(p.ok && p.moves.length === 1 && p.moves[0].slot === 3 && p.movedBytes === 2 * K && !L.checkPlan(ex2, p, 33 * K, lo, hi),
          'room: the start chosen that moves the fewest bytes (the big sample stays)');
    // a move onto its own old place, downward only
    const own = [{ slot: 1, offset: lo + 4 * K, bytes: 10 * K }, { slot: 2, offset: lo + 14 * K, bytes: 80 * K }];
    p = L.planPlace(own, 10 * K, lo, hi);
    check(p.ok && p.moves.some(m => m.slot === 1 && m.to === lo) && !L.checkPlan(own, p, 10 * K, lo, hi), 'room: a move down over its own old place is allowed');
    check(L.checkPlan(own, { offset: lo + 90 * K, moves: [{ slot: 1, to: lo + 6 * K }] }, K, lo, hi) !== null &&
          L.checkPlan(own, { offset: lo, moves: [{ slot: 1, to: lo + 15 * K }] }, K, lo, hi) !== null,
          'room: the check refuses a move up over itself and one over another sample');
    // random layouts: every plan valid
    let bad = 0, plans = 0;
    for (let k = 0; k < 300; k++) {
        let at = lo, rnd = (k * 7919 + 13) >>> 0;
        const r = () => (rnd = (Math.imul(rnd, 1103515245) + 12345) >>> 0) >>> 16;
        const exs = [];
        for (let s = 1; s <= 12; s++) {
            at += (r() % 4) * K;
            const b = (1 + r() % 8) * K;
            if (at + b > hi) break;
            exs.push({ slot: s, offset: at, bytes: b });
            at += b;
        }
        const need = (1 + r() % 20) * K, q = L.planPlace(exs, need, lo, hi);
        if (q.ok) { plans++; if (L.checkPlan(exs, q, need, lo, hi)) bad++; } else if (need <= 100 * K - L.usedBytes(exs)) bad++;
    }
    check(bad === 0 && plans > 200, `room: ${plans} random plans, every one valid and none refused with room enough`);
}

// ---- the operations end to end ----
const o0 = { };
{
    const { unit, link, o } = setup();
    const st = await L.hello(link, o);
    check(st.version === 8 && st.seq === 0 && st.poolBytes === L.POOL_DATA, 'hello: version 8, an empty library');
    const a = prep(20000, 'A TONE'), b = prep(6144 * 3, 'B EXACT'), c = prep(3, 'C TINY');
    const progress = [];
    let r = await L.putSample(link, 1, { ...a, offset: L.POOL_START }, p => progress.push(p), o);
    check(r.entry.used && r.entry.frames === 20000 && r.entry.name === 'A TONE' && same([...unit.framesOf(1)], [...a.frames]),
          'put: the sample on the stand-in\'s +Drive, exactly');
    check(progress.some(p => p.phase === 'send' && p.done === 40000) && progress.some(p => p.phase === 'load'),
          'put: progress while sending and while the unit loads');
    r = await L.putSample(link, 2, { ...b, offset: L.POOL_START + a.bytes }, () => {}, o);
    await L.putSample(link, 3, { ...c, offset: L.POOL_START + a.bytes + b.bytes }, () => {}, o);
    check(same([...unit.framesOf(2)], [...b.frames]) && same([...unit.framesOf(3)], [...c.frames]),
          'put: a sample of whole pieces and one of 3 frames');
    const cat = await L.readCatalog(link, () => {}, o);
    check(cat.entries.length === 64 && cat.entries.filter(e => e.used).length === 3 && same([...cat.outlines[1]], [...a.outline]),
          'readCatalog: 64 entries, three used, the outlines as sent');
    // replace slot 1 with a longer sample: the plan uses its own old place
    const a2 = prep(30000, 'A NEW', 24000, 200);
    r = await L.placeSample(link, cat.entries, 1, a2, () => {}, o);
    check(same([...unit.framesOf(1)], [...a2.frames]) && unit.entries[1].hz === 24000 && same([...unit.framesOf(2)], [...b.frames]),
          'replace: slot 1 holds the new sample, slot 2 untouched');
    await L.rename(link, 2, 'b renamed!', o);
    check(unit.entries[2].name === 'B RENAMED', 'rename: the name cleaned and kept');
    await L.swap(link, 1, 2, o);
    check(unit.entries[1].name === 'B RENAMED' && same([...unit.framesOf(1)], [...b.frames]) && same([...unit.framesOf(2)], [...a2.frames]),
          'swap: slots 1 and 2 exchanged');
    await L.swap(link, 3, 40, o);
    check(!unit.entries[3] && unit.entries[40] && same([...unit.framesOf(40)], [...c.frames]), 'swap: with an empty slot');
    const to = L.POOL_START + 100 * 1024 * 1024, mp = [];
    await L.move(link, 40, to, p => mp.push(p), o);
    check(unit.entries[40].offset === to && same([...unit.framesOf(40)], [...c.frames]) && mp.some(p => p.total > 0),
          'move: the data at the new offset, progress while it runs');
    await L.remove(link, 2, o);
    check(!unit.entries[2] && unit.entries[1] && unit.entries[40], 'remove: slot 2 empty, the others kept');
    check(await rejects(L.remove(link, 2, o)) === false, 'remove: an empty slot is already removed');
    const seq = unit.seq;
    await L.clearAll(link, o);
    check(unit.entries.every(e => !e) && unit.seq > seq, 'clear: an empty library, committed');
    const ld = [];
    const s2 = await L.loadNow(link, p => ld.push(p), o);
    check(s2.step === L.STEP.DONE && !s2.busy && ld.length > 0, 'load: the full load runs to done');
}

// ---- pacing ----
{
    const { unit, link, o } = setup({ writePolls: 3 });
    await L.hello(link, o);
    const p = prep(6144 * 5 + 100, 'PACE');
    let sleepsAtEnd = -1, writes = 0, between = 0, waiting = false, maxBetween = 0;
    unit.onMessage = cmd => {
        if (cmd === L.CMD.WRITE) { writes++; waiting = true; between = 0; }
        else if (cmd === L.CMD.STATUS && waiting) maxBetween = Math.max(maxBetween, ++between);
        if (cmd === L.CMD.END) { waiting = false; if (sleepsAtEnd < 0) sleepsAtEnd = unit.sleeps; }
    };
    const sleeps0 = unit.sleeps;
    await L.putSample(link, 7, { ...p, offset: L.POOL_START }, () => {}, o);
    check(writes === 6, `pacing: exactly one WRITE per piece (${writes} for 6 pieces)`);
    check(sleepsAtEnd === sleeps0, 'pacing: no timer sleep while waiting for a write (STATUS asked straight away)');
    check(maxBetween === 3, 'pacing: STATUS asked until the writing flag clears, and no more');
    const pieces = unit.received.filter(m => m.cmd === L.CMD.WRITE).map(m => (m.body.length - 4) / 2);
    check(pieces.slice(0, 5).every(n => n === 6144) && pieces[5] === 100, 'pacing: pieces of 6,144 words, the last shorter');
}

// ---- faults ----
{
    // lost answers: every 3rd answer lost; the put still ends with exact data, and nothing done twice
    const { unit, link, o } = setup({ faults: { loseAnswers: 3 } });
    await L.hello(link, o);
    const p = prep(6144 * 4 + 7, 'LOSSY');
    await L.putSample(link, 4, { ...p, offset: L.POOL_START + 1024 * 512 }, () => {}, o);
    check(same([...unit.framesOf(4)], [...p.frames]), 'lost answers: a put still lands exactly');
    const q = prep(1000, 'OTHER');
    await L.putSample(link, 5, { ...q, offset: L.POOL_START }, () => {}, o);
    for (let k = 0; k < 6; k++) await L.swap(link, 4, 5, o);
    check(same([...unit.framesOf(4)], [...p.frames]) && same([...unit.framesOf(5)], [...q.frames]), 'lost answers: six swaps, each done once');
    await L.rename(link, 4, 'RENAMED', o);
    await L.remove(link, 5, o);
    check(unit.entries[4].name === 'RENAMED' && !unit.entries[5], 'lost answers: rename and remove done');
    const cat = await L.readCatalog(link, () => {}, o);
    check(cat.entries.filter(e => e.used).length === 1, 'lost answers: the catalog read in full');
}
{
    // lost requests: the message never arrives
    const { unit, link, o } = setup({ faults: { loseRequests: 4 } });
    await L.hello(link, o);
    const p = prep(6144 * 3, 'DROPS');
    await L.putSample(link, 9, { ...p, offset: L.POOL_START }, () => {}, o);
    await L.move(link, 9, L.POOL_START + 512 * 1000, () => {}, o);
    check(same([...unit.framesOf(9)], [...p.frames]) && unit.entries[9].offset === L.POOL_START + 512000, 'lost messages: put and move still land');
}
{
    // a +Drive write error once: the piece is sent again
    const { unit, link, o } = setup({ faults: { driveErrorOnce: true } });
    await L.hello(link, o);
    const p = prep(6144 * 2 + 5, 'DRIVE');
    await L.putSample(link, 1, { ...p, offset: L.POOL_START }, () => {}, o);
    const writes = unit.received.filter(m => m.cmd === L.CMD.WRITE).length;
    check(same([...unit.framesOf(1)], [...p.frames]) && writes === 4, 'a +Drive write error: that piece sent again, the sample exact');
}
{
    // a damaged piece: END says the sum is wrong; the put is cancelled and sent once more
    const { unit, link, o } = setup({ faults: { corruptOnce: true } });
    await L.hello(link, o);
    const p = prep(5000, 'DAMAGED');
    await L.putSample(link, 2, { ...p, offset: L.POOL_START }, () => {}, o);
    const cmds = unit.received.map(m => m.cmd);
    check(same([...unit.framesOf(2)], [...p.frames]) && cmds.filter(c => c === L.CMD.PUT).length === 2 && cmds.includes(L.CMD.ABORT),
          'wrong sum: aborted and sent again, the sample exact');
    unit.faults.corruptOnce = true;
    const sends = [];
    const u2 = setup();
    u2.unit.onMessage = (cmd, body) => { if (cmd === L.CMD.WRITE) u2.unit.faults.corruptOnce = true; };
    await L.hello(u2.link, u2.o);
    check(await rejects(L.putSample(u2.link, 3, { ...p, offset: L.POOL_START }, () => {}, u2.o), 'damaged') && !u2.unit.entries[3] && !u2.unit.put,
          'wrong sum twice: an error that says so, the slot empty, no put left open');
}
{
    // busy: the next changes answered busy; asked again
    const { unit, link, o } = setup({ faults: { busyChanges: 3 } });
    await L.hello(link, o);
    const p = prep(3000, 'BUSY');
    await L.putSample(link, 6, { ...p, offset: L.POOL_START }, () => {}, o);
    check(same([...unit.framesOf(6)], [...p.frames]) && unit.faults.busyChanges === 0 && unit.sleeps > 0, 'busy: asked again after a pause, then done');
    unit.faults.busyChanges = 1e9;
    check(await rejects(L.rename(link, 6, 'NEVER', { ...o, busyWait: 5000 }), 'status'), 'busy for ever: an error after the bounded wait');
    unit.faults.busyChanges = 0;
    // a change while the loader runs is answered busy by the unit itself
    await L.loadNow(link, () => {}, o);
    unit.fullLoad();
    await L.rename(link, 6, 'AFTER LOAD', o);
    check(unit.entries[6].name === 'AFTER LOAD', 'busy loader: the rename waits for the load, then is done');
}
{
    // held at power-on: the state says so; LOAD 1 loads
    const { unit, link, o } = setup({ held: true });
    unit.install(1, { name: 'HELD', frames: prep(2000).frames, hz: 48000, offset: L.POOL_START });
    const st = await L.hello(link, o);
    check(st.held && st.step === L.STEP.HELD, 'held: the state says held');
    const s = await L.loadNow(link, () => {}, o);
    check(!s.held && s.step === L.STEP.DONE && !unit.held, 'held: Load runs the full load, the hold cleared');
}
{
    // a slot that fails its check at load: reported in the state
    const { unit, link, o } = setup({ faults: { failAtLoad: new Set([2]) } });
    const f = prep(2000).frames;
    unit.install(1, { name: 'OK', frames: f, hz: 48000, offset: L.POOL_START });
    unit.install(2, { name: 'BAD', frames: f, hz: 48000, offset: L.POOL_START + 8192 });
    unit.powerOn();
    await L.hello(link, o);
    const s = await L.settle(link, () => {}, o);
    check(s.step === L.STEP.DONE && same(s.failed, [2]), 'a failed slot: the load ends, slot 2 marked failed');
    // sent again: the check passes; the mark goes
    unit.faults.failAtLoad.clear();
    const cat = await L.readCatalog(link, () => {}, o);
    await L.placeSample(link, cat.entries, 2, prep(2000, 'BAD AGAIN'), () => {}, o);
    const s2 = await L.status(link, o);
    check(!s2.failed.includes(2) && unit.entries[2].name === 'BAD AGAIN', 'a failed slot sent again: the mark is gone');
    // a put whose check fails: an error with code failed
    unit.faults.failAtLoad.add(3);
    check(await rejects(L.putSample(link, 3, { ...prep(100), offset: L.POOL_START + 65536 }, () => {}, o), 'failed'),
          'a put that fails its check: an error that says to send it again');
}
{
    // an old build answers version 7
    const { link, o } = setup({ version: 7 });
    let e = null;
    try { await L.hello(link, o); } catch (x) { e = x; }
    check(e && e.code === 'old' && /older/.test(e.message) && e.version === 7, 'an old build: "needs a newer build"');
    const n = setup({ version: 9 });
    check(await rejects(L.hello(n.link, n.o), 'newer'), 'a newer build: said so');
    // nothing answers at all
    const quiet = { send() {}, receive: ms => { quiet.t += ms; return Promise.resolve(null); }, t: 0 };
    check(await rejects(L.hello(quiet, { now: () => quiet.t, wait: 100 }), 'silent'), 'no answer: an error that says to check the cable and Transfer');
}
{
    // cancel in the middle of a put: ABORT, the slot empty, the rest intact
    const { unit, link, o } = setup();
    await L.hello(link, o);
    const keep = prep(4000, 'KEEP'), big = prep(6144 * 6, 'BIG');
    await L.putSample(link, 1, { ...keep, offset: L.POOL_START }, () => {}, o);
    await L.putSample(link, 2, { ...keep, name: 'OLD 2', offset: L.POOL_START + 65536 }, () => {}, o);
    const ac = new AbortController();
    let pieces = 0;
    unit.onMessage = cmd => { if (cmd === L.CMD.WRITE && ++pieces === 3) ac.abort(); };
    let e = null;
    try { await L.putSample(link, 2, { ...big, offset: L.POOL_START + 65536 }, () => {}, { ...o, signal: ac.signal }); } catch (x) { e = x; }
    check(e && e.code === 'cancel' && !unit.entries[2] && !unit.put && same([...unit.framesOf(1)], [...keep.frames]),
          'cancel during a put: ABORT sent, the slot empty, slot 1 intact');
    const s = await L.status(link, o);
    check(!s.putOpen && !s.busy, 'cancel: nothing left open');
    // a put left open by a page that went away is closed before the next
    unit.onMessage = null;
    unit.put = { slot: 9, entry: { offset: L.POOL_START + 1e6, frames: 10, sum: 0 }, outline: new Uint8Array(256), received: 0, pending: null, polls: 0 };
    await L.putSample(link, 3, { ...keep, offset: L.POOL_START + 131072 }, () => {}, o);
    check(unit.entries[3] && !unit.entries[9], 'a stale open put: closed first, the new put done');
}
{
    // refusals: overlap and alignment
    const { unit, link, o } = setup();
    await L.hello(link, o);
    await L.putSample(link, 1, { ...prep(4000), offset: L.POOL_START }, () => {}, o);
    check(await rejects(L.putSample(link, 2, { ...prep(4000), offset: L.POOL_START + 512 }, () => {}, o), 'room'), 'refused: a put over another sample');
    check(await rejects(L.putSample(link, 2, { ...prep(4000), offset: L.POOL_START + 100000 + 3 }, () => {}, o), 'room'), 'refused: a put off a sector boundary');
    check(await rejects(L.move(link, 1, L.POOL_END - 512, () => {}, o), 'status'), 'refused: a move out of the pool');
    check(!unit.entries[2] && !unit.put, 'refused: nothing changed, nothing open');
}
{
    // making room: a nearly full, fragmented pool; the new sample fits only after moves
    const unit = demoUnit({ full: true });
    const link = unit.link(), o = { now: link.now, sleep: link.sleep, poll: 100 };
    await L.hello(link, o);
    const cat = await L.readCatalog(link, () => {}, o);
    const ex = L.extentsOf(cat.entries), gaps = L.gapsOf(ex), free = L.POOL_DATA - L.usedBytes(ex);
    const biggest = Math.max(...gaps.map(g => g.bytes));
    const need = biggest + 5 * 1024 * 1024;
    // a sample of `need` bytes, made without a large Float32 buffer
    const frames = new Int16Array(need / 2);
    for (let i = 0; i < frames.length; i++) frames[i] = (i * 37) & 0x3FFF;
    const p = { name: 'BIG ONE', frames, hz: 48000, rateBits: L.rateBits(48000), sum: L.sumOf(frames), outline: L.outlineOf(frames), bytes: L.extentOf(frames.length) };
    const before = {};
    for (const e of cat.entries) if (e.used) before[e.slot] = L.sumOf(unit.framesOf(e.slot));
    const moves = [];
    const r = await L.placeSample(link, cat.entries, 63, p, x => { if (x.phase === 'move') moves.push(x); }, o);
    const after = L.extentsOf((await L.readCatalog(link, () => {}, o)).entries);
    const overlap = after.some((a, i) => after.some((b, j) => i !== j && a.offset < b.offset + b.bytes && b.offset < a.offset + a.bytes));
    check(need < free && r.moved > 0 && moves.length > 0, `making room: ${r.moved} samples moved to fit ${L.mb(need)} MB (largest gap ${L.mb(biggest)} MB)`);
    check(!overlap && Object.entries(before).every(([s, sum]) => L.sumOf(unit.framesOf(+s)) === sum) &&
          L.sumOf(unit.framesOf(63)) === p.sum, 'making room: no overlaps afterwards, every sample\'s data unchanged');
    check(await rejects(L.placeSample(link, (await L.readCatalog(link, () => {}, o)).entries, 64,
        { ...p, bytes: L.POOL_DATA }, () => {}, o), 'room'), 'making room: refused when the total room is short');
}
{
    // the Digitone sends a SysEx dump of its own and drops our answers meanwhile (sample-store 1.0): the page waits
    const run = async (foreignFor, opt = {}) => {
        let t = 0, sent = 0, answer = null;
        const link = {
            send(b) { sent++; answer = t >= foreignFor ? Uint8Array.from([0xF0, 0x7D, 0x44, 0x57, 0x53, 0x45, 0, ...pack(state()), 0xF7]) : null; },
            receive(ms) {
                if (answer) { const a = answer; answer = null; return Promise.resolve(a); }
                t += Math.min(ms, 400);
                return Promise.resolve(t < foreignFor || opt.always ? Uint8Array.from([0xF0, 0x00, 0x20, 0x3C, 0x15, 1, 2, 0xF7]) : null);
            },
        };
        const s = await L.status(link, { now: () => t, wait: 1000, tries: 3, ...opt });
        return { s, sent, t };
    };
    const state = () => { const b = new Uint8Array(32); b[0] = 8; return b; };
    const pack = b => { const o = []; for (let i = 0; i < b.length; i += 7) { const g = [...b.slice(i, i + 7)]; o.push(g.reduce((h, x, j) => h | (x & 0x80 ? 0x40 >> j : 0), 0), ...g.map(x => x & 0x7F)); } return o; };
    const a = await run(20000);
    check(a.s.version === 8 && a.sent > 10 && a.t >= 20000, `a SysEx dump of 20 s in the way: asked ${a.sent} times, then answered`);
    check(await rejects(run(1e9, { foreignMs: 5000 }), 'silent'), 'other SysEx without end: given up after its limit');
    let t = 0, n = 0;
    check(await rejects(L.status({ send() { n++; }, receive(ms) { t += ms; return Promise.resolve(null); } }, { now: () => t }), 'silent') && n === 3,
        'no answer and nothing else heard: three tries, as before');
}
{
    // the demo unit: samples, an old build, held
    const u = demoUnit({});
    check(demoSamples().every(s => u.entries[s.slot] && L.sumOf(u.framesOf(s.slot)) === L.sumOf(s.frames)), 'demo: its samples installed');
    check(demoUnit({ old: true }).version === 7 && demoUnit({ held: true }).held, 'demo: old build and held switches');
}

console.log(`\n${passed} passed, ${failed} failed`);
process.exit(failed ? 1 : 0);
