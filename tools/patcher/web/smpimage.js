// SPDX-License-Identifier: GPL-2.0-or-later
// smpimage.js - the SAMPLE machine's sample image and its USB messages (dn2-cfw notes/SMP1-sample-machine-plan.md,
// steps 4 and 5), with no DOM in it: the Samples page (samples.js) and the Node test (test_samples.mjs) use the same
// code. The unit's side is vendor/elekloader/examples/sample-store-dn2/store.c; the DSP's tools/dspsplice/src/smp/.
//
// The image: the DSP's sample pool as 16-bit words, the DSP's 32-bit word k being words 2k (its low half) and 2k + 1.
//   32-bit words 0..25, the directory: 'DWS1', the count (1..8), then per sample its data's byte offset from the
//     pool's start (a multiple of 4), its length in frames, its rate / 48000 as a float32; unused entries 0;
//   then each sample's frames, 16-bit signed mono, padded to a whole 32-bit word.
// At most 114,688 words: about 2.4 s of sound at 48 kHz in all.

export const CAP_WORDS = 114688, DIR_WORDS = 52, MAX_SAMPLES = 8, MAGIC = 0x31535744;
// SMP6 (the build SM04, sample-store 0.4, HELLO's version 4): the engine's image, 'DWS2': a directory of 514 32-bit
// words: 'DWS2', the count (1..64), then eight words a sample: offset, frames, rate, 0, and its name (16 characters,
// the first in the lowest byte). At most 16 MB. An image is built for one of the two formats.
export const FORMAT = {
    1: { id: 1, capWords: CAP_WORDS, dirWords: DIR_WORDS, max: MAX_SAMPLES, magic: MAGIC, entry: 12, names: false },
    2: { id: 2, capWords: 0x800000, dirWords: 1028, max: 64, magic: 0x32535744, entry: 32, names: true },
    // SMP8 (SM06, sample-store 0.6, version 6): the same image, kept on the +Drive and loaded over the page link: 400 MB
    3: { id: 3, capWords: 0x0C800000, dirWords: 1028, max: 64, magic: 0x32535744, entry: 32, names: true },
};
export const formatFor = version => FORMAT[version >= 6 ? 3 : version >= 4 ? 2 : 1];
// a file's name as the Digitone shows it: no extension, capitals, plain characters, 12 at most
export const sampleName = name => name.replace(/\.[^.]*$/, '').toUpperCase().replace(/[^A-Z0-9 +\-_#]/g, '').trim().slice(0, 12) || 'SAMPLE';
export const HEADER = [0xF0, 0x7D, 0x44, 0x57, 0x53];
export const CMD = { HELLO: 1, BEGIN: 2, WRITE: 3, END: 4, STATUS: 5, CLEAR: 6, PROBE: 7, X: 8, SINK: 9, CFPEEK: 10, CARD: 11, LP: 12, LOAD: 13, PROF: 14 };
export const STATUS_TEXT = ['ok', 'the Digitone did not understand the message', 'a piece arrived out of order',
                            'the check sum did not match', 'the +Drive refused the write',
                            'the Digitone is busy with a transfer'];
// SMP2 (the probe build SM02, sample-store 0.2): the memory check's states
export const PROBE_TEXT = ['not run', 'waiting for the DSP', 'writing', 'reading back', 'passed', 'failed',
                           'the DSP did not answer'];
export const FEED_TEXT = ['idle', 'waiting for the DSP', 'starting', 'loading into the DSP', 'checking', 'loaded',
                          'the DSP did not take it', 'held: the last load did not finish (press Load)'];
export const PIECE_WORDS = 96;              // words a WRITE message: 235 bytes on the wire

export class ImageError extends Error {}

const ascii = (b, at, n) => String.fromCharCode(...b.subarray(at, at + n));

// A WAV file's bytes -> { rate, channels, bits, frames: Int16Array (mono, the channels averaged) }.
// PCM of 8, 16, 24 or 32 bits and 32-bit float, plain or WAVE_FORMAT_EXTENSIBLE.
export function parseWav(bytes) {
    const b = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes);
    const v = new DataView(b.buffer, b.byteOffset, b.byteLength);
    if (b.length < 12 || ascii(b, 0, 4) !== 'RIFF' || ascii(b, 8, 4) !== 'WAVE')
        throw new ImageError('not a WAV file');
    let fmt = null, data = null;
    for (let at = 12; at + 8 <= b.length;) {
        const id = ascii(b, at, 4), n = v.getUint32(at + 4, true);
        if (id === 'fmt ')
            fmt = { at: at + 8, n };
        else if (id === 'data')
            data = { at: at + 8, n: Math.min(n, b.length - at - 8) };
        at += 8 + n + (n & 1);
    }
    if (!fmt || !data || fmt.n < 16)
        throw new ImageError('a WAV file without a format or without sound data');
    let tag = v.getUint16(fmt.at, true);
    const channels = v.getUint16(fmt.at + 2, true), rate = v.getUint32(fmt.at + 4, true);
    const bits = v.getUint16(fmt.at + 14, true);
    if (tag === 0xFFFE && fmt.n >= 26)
        tag = v.getUint16(fmt.at + 24, true);       // the sub-format's first two bytes: 1 PCM, 3 float
    const bytesPer = bits >> 3;
    if (!(tag === 1 && [8, 16, 24, 32].includes(bits)) && !(tag === 3 && bits === 32))
        throw new ImageError(`a WAV format this page does not read (format ${tag}, ${bits} bits)`);
    if (channels < 1 || channels > 8 || rate < 1000 || rate > 192000)
        throw new ImageError(`a WAV file with ${channels} channels at ${rate} Hz`);
    const n = Math.floor(data.n / (bytesPer * channels));
    const frames = new Int16Array(n);
    for (let i = 0, at = data.at; i < n; i++) {
        let sum = 0;
        for (let c = 0; c < channels; c++, at += bytesPer) {
            if (tag === 3)
                sum += Math.max(-1, Math.min(1, v.getFloat32(at, true))) * 32767;
            else if (bits === 8)
                sum += (b[at] - 128) * 256;
            else if (bits === 16)
                sum += v.getInt16(at, true);
            else if (bits === 24)
                sum += (v.getInt16(at + 1, true) * 256 + b[at]) / 256;
            else
                sum += v.getInt32(at, true) / 65536;
        }
        frames[i] = Math.max(-32768, Math.min(32767, Math.round(sum / channels)));
    }
    return { rate, channels, bits, frames };
}

// every factor-th frame, each the mean of the factor frames it stands for (a plain box filter: it keeps a sample
// short, it is not a good resampler)
export function decimate(frames, factor) {
    if (factor <= 1)
        return frames;
    const out = new Int16Array(Math.floor(frames.length / factor));
    for (let i = 0; i < out.length; i++) {
        let s = 0;
        for (let j = 0; j < factor; j++)
            s += frames[i * factor + j];
        out[i] = Math.round(s / factor);
    }
    return out;
}

export const wordsOf = (frames, fmt = FORMAT[1]) => fmt.dirWords + [...frames].reduce((a, n) => a + ((n + 1) & ~1), 0);

// samples: [{ frames: Int16Array, rate, name }] -> the image, a Uint16Array (fmt: FORMAT[1], or FORMAT[2] with names)
export function buildImage(samples, fmt = FORMAT[1]) {
    if (samples.length < 1 || samples.length > fmt.max)
        throw new ImageError(`an image holds 1 to ${fmt.max} samples`);
    for (const s of samples)
        if (s.frames.length < (fmt.names ? 4 : 2))
            throw new ImageError('a sample with no sound in it');
    const total = wordsOf(samples.map(s => s.frames.length), fmt);
    if (total > fmt.capWords)
        throw new ImageError(`${total - fmt.capWords} frames too long for the Digitone's sample memory`);
    const bytes = new Uint8Array(total * 2), v = new DataView(bytes.buffer);
    v.setUint32(0, fmt.magic, true);
    v.setUint32(4, samples.length, true);
    let off = fmt.dirWords * 2;
    samples.forEach((s, k) => {
        v.setUint32(8 + fmt.entry * k, off, true);
        v.setUint32(12 + fmt.entry * k, s.frames.length, true);
        v.setFloat32(16 + fmt.entry * k, s.rate / 48000, true);
        if (fmt.names)
            [...sampleName(s.name || `S${k + 1}`)].forEach((c, i) => v.setUint8(24 + fmt.entry * k + i, c.charCodeAt(0)));
        for (let i = 0; i < s.frames.length; i++)
            v.setInt16(off + 2 * i, s.frames[i], true);
        off += 2 * ((s.frames.length + 1) & ~1);
    });
    const words = new Uint16Array(total);
    for (let i = 0; i < total; i++)
        words[i] = v.getUint16(2 * i, true);
    return words;
}

export function sumWords(words) {
    let s = 0;
    for (const w of words)
        s = (s + w) >>> 0;
    return s;
}

// 7 bytes in 8: a byte of the seven high bits (the first byte's at bit 6), then the seven low parts
export function pack7(bytes) {
    const out = [];
    for (let i = 0; i < bytes.length; i += 7) {
        const g = bytes.subarray(i, i + 7);
        out.push(g.reduce((hi, x, j) => hi | (x & 0x80 ? 0x40 >> j : 0), 0));
        for (const x of g)
            out.push(x & 0x7F);
    }
    return Uint8Array.from(out);
}

export function unpack7(p) {
    const out = [];
    for (let i = 0; i < p.length; i += 8)
        for (let j = 1; j < 8 && i + j < p.length; j++)
            out.push(p[i + j] | (p[i] & (0x40 >> (j - 1)) ? 0x80 : 0));
    return Uint8Array.from(out);
}

const be32 = x => [(x >>> 24) & 255, (x >>> 16) & 255, (x >>> 8) & 255, x & 255];

export function message(cmd, body = []) {
    return Uint8Array.from([...HEADER, cmd, ...pack7(Uint8Array.from(body)), 0xF7]);
}

// the image as the messages that send it, in order: BEGIN, the WRITEs, END
export function messagesFor(words, piece = PIECE_WORDS) {
    const out = [message(CMD.BEGIN, be32(words.length))];
    for (let off = 0; off < words.length; off += piece) {
        const body = be32(off);
        for (const w of words.subarray(off, off + piece))
            body.push(w >> 8, w & 255);
        out.push(message(CMD.WRITE, body));
    }
    out.push(message(CMD.END, be32(sumWords(words))));
    return out;
}

// one message, sent until it is answered (three times at most) -> the answer, or throws
export async function ask(link, msg, what, opt = {}) {
    const wait = opt.wait || 3000, tries = opt.tries || 3, now = opt.now || (() => Date.now());
    const parse = opt.parse || parseReply;
    // the unit drops an answer while it sends a SysEx dump of its own (sample-store 1.0): a wait in which a foreign SysEx
    // message came in does not count as a try, for up to foreignMs in all
    const patience = now() + (opt.foreignMs === undefined ? 300000 : opt.foreignMs);
    for (let t = 0; t < tries;) {
        link.send(msg);
        const end = now() + wait;
        let foreign = false;
        for (;;) {
            const left = end - now();
            if (left <= 0)
                break;
            const m = await link.receive(left) || [];
            const r = parse(m);
            if (r && r.cmd === msg[5])
                return r;
            if (!r && m.length && m[0] === 0xF0)
                foreign = true;
        }
        if (!foreign || now() > patience)
            t++;
    }
    throw new ImageError(`the Digitone did not answer (${what})`);
}

// the unit's answer -> { cmd, status, version, receiving, writing, feed, card, capWords, imageWords, received,
// confirmed, imageSum }, or null when the bytes are not an answer of ours. SMP9 (version 7): writing, a piece is being
// written to the +Drive by the unit's loader task (the second byte's bit 1)
export function parseReply(bytes) {
    const b = bytes instanceof Uint8Array ? bytes : Uint8Array.from(bytes);
    if (b.length < 8 || b[b.length - 1] !== 0xF7 || HEADER.some((x, i) => b[i] !== x) || !(b[5] & 0x40))
        return null;
    const r = { cmd: b[5] & 0x3F, status: b[6] };
    const s = unpack7(b.subarray(7, b.length - 1));
    if (s.length >= 24) {
        const v = new DataView(s.buffer, s.byteOffset, s.byteLength);
        Object.assign(r, { version: s[0], receiving: s[1] & 1, writing: (s[1] >> 1) & 1, feed: s[2], card: s[3], capWords: v.getUint32(4),
                           imageWords: v.getUint32(8), received: v.getUint32(12), confirmed: v.getUint32(16),
                           imageSum: v.getUint32(20) });
    }
    return r;
}

// SMP2: PROBE's answer -> { cmd, status, state, area, reading, areas, done, total, addr, want, got } (the fields after
// status only from a unit that knows the command), or null
export function parseProbe(bytes) {
    const b = bytes instanceof Uint8Array ? bytes : Uint8Array.from(bytes);
    if (b.length < 8 || b[b.length - 1] !== 0xF7 || HEADER.some((x, i) => b[i] !== x) || !(b[5] & 0x40))
        return null;
    const r = { cmd: b[5] & 0x3F, status: b[6] };
    const s = unpack7(b.subarray(7, b.length - 1));
    if (s.length >= 24) {
        const v = new DataView(s.buffer, s.byteOffset, s.byteLength);
        Object.assign(r, { state: s[0], area: s[1], reading: s[2], areas: s[3], done: v.getUint32(4), total: v.getUint32(8),
                           addr: v.getUint32(12), want: v.getUint32(16), got: v.getUint32(20) });
    }
    return r;
}

// SMP2: run the unit's memory check and wait for its end. progress(answer) while it runs. -> the last answer (state
// 4 passed, 5 failed at addr, 6 the DSP did not answer), with ms; throws when the unit does not know the command, is
// busy, or stops answering
export async function checkMemory(link, progress = () => {}, opt = {}) {
    const wait = opt.wait || 3000, tries = opt.tries || 3, poll = opt.poll || 300, timeout = opt.timeout || 600000;
    const now = opt.now || (() => Date.now()), sleep = opt.sleep || (ms => new Promise(r => setTimeout(r, ms)));
    const say = body => ask(link, message(CMD.PROBE, body), 'memory check', { wait, tries, now, parse: parseProbe });
    const t0 = now();
    let r = await say([1]);
    if (r.state === undefined)
        throw new ImageError('this build has no memory check');
    if (r.status !== 0 && !(r.status === 5 && r.state >= 1 && r.state <= 3))    // busy with the check itself: a start sent twice
        throw new ImageError(STATUS_TEXT[r.status] || `status ${r.status}`);
    while (now() - t0 < timeout) {
        r = await say([]);
        progress(r);
        if (r.state >= 4 || r.state === 0)
            return { ...r, ms: now() - t0 };
        await sleep(poll);
    }
    throw new ImageError('the memory check did not end');
}

// --- SMP2 8: the code-place probe (the probe build SM03, sample-store 0.3) ---
export const X_OP = { PEEK: 1, CALL: 2, SCAN: 3, ARM: 4, LPON: 5, LPOFF: 6 };
export const ARMED = 0x41524d31;            // what an arm frame adds to the DSP's sum (smp_eng.h)
export const X_TEXT = ['idle', 'waiting for the DSP', 'running', 'done', 'found', 'refused by the DSP', 'the DSP stopped answering'];

// X's answer -> { cmd, status, state, op, n, done, addr, value, left, fn }, or null
export function parseX(bytes) {
    const b = bytes instanceof Uint8Array ? bytes : Uint8Array.from(bytes);
    if (b.length < 8 || b[b.length - 1] !== 0xF7 || HEADER.some((x, i) => b[i] !== x) || !(b[5] & 0x40))
        return null;
    const r = { cmd: b[5] & 0x3F, status: b[6] };
    const s = unpack7(b.subarray(7, b.length - 1));
    if (s.length >= 24) {
        const v = new DataView(s.buffer, s.byteOffset, s.byteLength);
        Object.assign(r, { state: s[0], op: s[1], n: s[2], done: v.getUint32(4), addr: v.getUint32(8), value: v.getUint32(12),
                           left: v.getUint32(16), fn: v.getUint32(20) });
    }
    return r;
}

// one X: start it and wait for its end. -> the last answer (state 3 done, 4 found, 5 refused, 6 silent); throws when
// the unit does not know the command, is busy, or stops answering over USB
export async function xdo(link, op, a, b = 0, c = 0, opt = {}) {
    const wait = opt.wait || 3000, tries = opt.tries || 3, poll = opt.poll === undefined ? 4 : opt.poll, timeout = opt.timeout || 120000;
    const now = opt.now || (() => Date.now()), sleep = opt.sleep || (ms => new Promise(r => setTimeout(r, ms)));
    const say = body => ask(link, message(CMD.X, body), 'the probe', { wait, tries, now, parse: parseX });
    const t0 = now();
    let r = await say([op, ...be32(a >>> 0), ...be32(b >>> 0), ...be32(c >>> 0)]);
    if (r.state === undefined)
        throw new ImageError('this build has no code-place probe');
    if (r.status !== 0 && !(r.status === 5 && (r.state === 1 || r.state === 2) && r.op === op))
        throw new ImageError(STATUS_TEXT[r.status] || `status ${r.status}`);
    while (now() - t0 < timeout) {
        if (r.state >= 3)
            return r;
        if (poll)
            await sleep(poll);
        r = await say([]);
        if (opt.progress)
            opt.progress(r);
    }
    throw new ImageError('the probe did not end');
}

// smp_place.c's result for the argument x (dn2-cfw tools/dspsplice/src/smp/smp_place.c)
export function placeValue(x) {
    const mix = a => (Math.imul(a ^ (a >>> 15), 0x2C1B3C6D) + 0x1234567) >>> 0;
    let a = (x ^ 0x9E3779B9) >>> 0;
    for (let i = 0; i < 256; i++) {
        a = (Math.imul(a, 1664525) + 1013904223) >>> 0;
        if (((a >>> 13) & 15) === 0)
            a = mix(a);
    }
    return (a + ((a & 0xffff) * 0.5 > 16383 ? 1 : 0)) >>> 0;
}

// one place (an entry of sm03-places.json): its code read back and compared, then its routine called `calls` times.
// -> { id, intact, changedAt, calls, wrong: [{ x, want, got }], stopped }: stopped names the step at which the DSP
// stopped answering or refused
export async function checkPlace(link, place, calls = 16, opt = {}) {
    const out = { id: place.id, intact: true, changedAt: null, calls: 0, wrong: [], stopped: null };
    for (const [addr, n, sum] of place.sums) {
        const r = await xdo(link, X_OP.PEEK, addr, n, 0, opt);
        if (r.state !== 3) { out.stopped = `reading its code (${X_TEXT[r.state]})`; return out; }
        if (r.value !== sum) { out.intact = false; out.changedAt = addr; return out; }
    }
    for (let k = 0; k < calls; k++) {
        const x = k === 0 ? 0 : k === 1 ? 0xffffffff : (Math.imul(k, 0x9E3779B1) ^ place.fn) >>> 0;
        const r = await xdo(link, X_OP.CALL, x, 0, place.fn, opt);
        if (r.state !== 3) { out.stopped = `call ${k + 1} (${X_TEXT[r.state]})`; return out; }
        out.calls++;
        if (r.value !== placeValue(x))
            out.wrong.push({ x, want: placeValue(x), got: r.value });
        if (opt.onCall)
            opt.onCall(out);
    }
    return out;
}

// the marks (memory zeroed at boot) read back. -> [{ lo, words, clean, hits: [{ addr, value }], stopped }]: a hit is
// 12 words that do not sum to zero, value their sum; at most `most` hits a mark
export async function scanMarks(link, marks, opt = {}, most = 8) {
    const out = [];
    for (const m of marks) {
        const row = { lo: m.lo, words: m.words, what: m.what, clean: true, hits: [], stopped: null };
        let at = m.lo, left = m.words;
        while (left > 0 && row.hits.length < most) {
            const r = await xdo(link, X_OP.SCAN, at, left, 0, opt);
            if (r.state === 3)
                break;
            if (r.state !== 4) { row.stopped = X_TEXT[r.state]; break; }
            row.clean = false;
            row.hits.push({ addr: r.addr, value: r.value });
            const next = r.addr + 48;
            left -= (next - at) / 4;
            at = next;
        }
        out.push(row);
        if (opt.onMark)
            opt.onMark(out);
        if (row.stopped)
            break;
    }
    return out;
}

// --- SMP2 8: read-only diagnostics of the probe build SM03 (sample-store 0.3) ---
// any answer of ours -> { cmd, status, body: Uint8Array (unpacked) }, or null
export function parseBody(bytes) {
    const b = bytes instanceof Uint8Array ? bytes : Uint8Array.from(bytes);
    if (b.length < 8 || b[b.length - 1] !== 0xF7 || HEADER.some((x, i) => b[i] !== x) || !(b[5] & 0x40))
        return null;
    return { cmd: b[5] & 0x3F, status: b[6], body: unpack7(b.subarray(7, b.length - 1)) };
}
const u32at = (b, o) => ((b[o] << 24) | (b[o + 1] << 16) | (b[o + 2] << 8) | b[o + 3]) >>> 0;

// words of the DSP's memory, one peek each. -> [value], or throws naming the step that stopped
export async function dspRead(link, addr, n = 1, opt = {}) {
    const out = [];
    for (let i = 0; i < n; i++) {
        const r = await xdo(link, X_OP.PEEK, addr + 4 * i, 1, 0, opt);
        if (r.state !== 3)
            throw new ImageError(`${X_TEXT[r.state]} at ${(addr + 4 * i).toString(16)}`);
        out.push(r.value);
    }
    return out;
}

// the ColdFire's memory: n reads of width bytes (1, 2 or 4) from addr, at most 48 bytes. -> [value]
export async function cfRead(link, addr, n = 1, width = 4, opt = {}) {
    const r = await ask(link, message(CMD.CFPEEK, [...be32(addr >>> 0), width, n]), 'the read', { ...opt, parse: parseBody });
    if (r.status !== 0 || r.body.length < n * width)
        throw new ImageError(STATUS_TEXT[r.status] || 'the Digitone did not understand the message');
    const out = [];
    for (let i = 0; i < n; i++)
        out.push(width === 1 ? r.body[i] : width === 2 ? (r.body[2 * i] << 8) | r.body[2 * i + 1] : u32at(r.body, 4 * i));
    return out;
}

// one +Drive sector: -> { result, sum, bytes: Uint8Array(count) } (count bytes from its start, at most 512)
export async function cardRead(link, sector, count = 64, opt = {}) {
    const bytes = new Uint8Array(count);
    let result = 0, sum = 0;
    for (let off = 0; off < count; off += 40) {
        const at = Math.min(off, 472);
        const r = await ask(link, message(CMD.CARD, [...be32(sector >>> 0), at >> 8, at & 255]), 'the +Drive read', { ...opt, parse: parseBody });
        if (r.body.length < 48)
            throw new ImageError(STATUS_TEXT[r.status] || 'the Digitone did not understand the message');
        result = u32at(r.body, 0) | 0;
        sum = u32at(r.body, 4);
        if (r.status !== 0)
            return { result, sum, bytes: bytes.subarray(0, 0) };
        for (let i = 0; i < 40 && at + i < count; i++)
            bytes[at + i] = r.body[8 + i];
    }
    return { result, sum, bytes };
}

// How long a message the Digitone takes and how fast. -> { sizes: [{ size, ok, ms }], best, single: { bytes, ms },
// burst: { bytes, ms, lost } }: single sends one message and waits for its answer, burst sends eight and then waits
export async function usbSpeed(link, opt = {}) {
    const now = opt.now || (() => performance.now()), wait = opt.wait || 1500, rounds = opt.rounds || 40;
    const sink = size => Uint8Array.from([...HEADER, CMD.SINK, ...new Array(size - 7).fill(0x55), 0xF7]);
    const answer = async (size, ms) => {
        for (const end = now() + ms; now() < end;) {
            const r = parseBody(await link.receive(Math.max(1, end - now())) || []);
            if (r && r.cmd === CMD.SINK && r.body.length >= 8)
                return u32at(r.body, 0) === size;
        }
        return null;
    };
    const out = { sizes: [], best: 0, single: null, burst: null };
    for (const size of opt.sizes || [32, 64, 128, 235, 256, 512, 1024, 2048, 4096, 8192, 16384]) {
        const t = now();
        link.send(sink(size));
        const ok = await answer(size, wait);
        out.sizes.push({ size, ok: ok === true, ms: now() - t });
        if (ok !== true)
            break;
        out.best = size;
    }
    if (!out.best)
        return out;
    await ask(link, message(CMD.HELLO), 'hello', { wait, tries: 3 });      // in step again after a message that was too long
    let t = now();
    for (let i = 0; i < rounds; i++) {
        link.send(sink(out.best));
        if (await answer(out.best, wait) !== true)
            break;
        out.single = { bytes: (i + 1) * out.best, ms: now() - t };
    }
    t = now();
    let got = 0;
    const bursts = Math.max(1, rounds >> 3);
    for (let i = 0; i < bursts; i++) {
        for (let k = 0; k < 8; k++)
            link.send(sink(out.best));
        for (let k = 0; k < 8; k++)
            if (await answer(out.best, wait) === true)
                got++;
    }
    out.burst = { bytes: got * out.best, ms: now() - t, lost: 8 * bursts - got };
    return out;
}

// Send an image through a link and see it into the DSP. link: { send(bytes), receive(ms) -> Promise of the next
// answer's bytes, or null after ms }. progress({ phase: 'send' | 'load', done, total, state }). Each message is sent
// until it is answered (three times at most); the unit takes a repeated piece once. -> the last state, with stored,
// and the times (SMP2 part A): bytes sent, sendMs (BEGIN to END's answer), loadMs (from there until the feed ends).
export async function sendImage(link, words, progress = () => {}, opt = {}) {
    const wait = opt.wait || 3000, tries = opt.tries || 3, poll = opt.poll || 400, loadTimeout = opt.loadTimeout || 600000;
    const now = opt.now || (() => Date.now()), sleep = opt.sleep || (ms => new Promise(r => setTimeout(r, ms)));
    const dirWords = opt.dirWords || DIR_WORDS;
    let window = opt.window || 1;           // SMP6: WRITEs sent before their answers are waited for
    const say = (msg, what) => ask(link, msg, what, { wait, tries, now });
    const hello = await say(message(CMD.HELLO), 'hello');
    if (hello.capWords !== undefined && words.length > hello.capWords)
        throw new ImageError('the image is longer than this build\'s sample memory');
    // SMP9 (version 7): the unit writes each piece on its lowest-priority task and says so; the next piece goes when
    // the write is done, so a send gives way to everything the Digitone does. PROF says where its time went.
    const paced = (hello.version || 0) >= 7;
    if (paced)
        window = 1;
    // no timer between the questions by default: a browser slows a hidden tab's timers to one a second or less, and
    // the question's own round trip (about a millisecond) paces the asking
    const writePoll = opt.writePoll || 0, writeWait = opt.writeWait || 30000;
    const prof = paced ? await profRead(link, true, { wait, now }).catch(() => null) : null;
    const piece = opt.piece || PIECE_WORDS; // SMP7: version 5 takes pieces of 7,000 words
    const msgs = messagesFor(words, piece);
    const bad = r => { throw new ImageError(STATUS_TEXT[r.status] || `status ${r.status}`); };
    let last = hello, resent = 0;
    const t0 = now();
    last = await say(msgs[0], 'begin');
    if (last.status !== 0)
        bad(last);
    progress({ phase: 'send', done: 1, total: msgs.length, state: last });
    // the pieces: `window` of them sent, then their answers taken; the unit takes pieces in order only and says in
    // every answer how many words it has, so after a round the next piece is the one after those. A round that
    // brought nothing new is sent again one piece at a time (three times at most).
    const end1 = msgs.length - 1;
    let i = 1, stuck = 0;
    while (i < end1) {
        const n = Math.min(window, end1 - i);
        if (n === 1) {
            last = await say(msgs[i], `piece ${i}`);
            if (paced) {                    // writing: ask until it is done; busy with no piece of ours: send it again
                const t = now();
                while ((last.writing || last.status === 5) && now() - t < writeWait) {
                    if (writePoll)
                        await sleep(writePoll);
                    const again = last.status === 5 && !last.writing;
                    last = await say(again ? msgs[i] : message(CMD.STATUS), again ? `piece ${i}` : 'status');
                }
                if (last.writing || last.status === 5)
                    throw new ImageError(`the Digitone did not finish writing piece ${i}`);
            }
            if (last.status !== 0 && last.status !== 2)     // 2, out of order: the unit says where it is, go on from there
                bad(last);
            if (opt.pause)
                await sleep(opt.pause);
        } else {
            for (let k = 0; k < n; k++)
                link.send(msgs[i + k]);
            for (let k = 0; k < n; k++) {       // one answer a piece; the round ends when one does not come
                const got = await link.receive(wait);
                if (!got)
                    break;
                const r = parseReply(got);
                if (r && r.cmd === CMD.WRITE && r.received !== undefined)
                    last = r;
            }
        }
        const next = 1 + Math.ceil((last.received || 0) / piece);
        if (last.received === words.length || next > i) {
            stuck = 0;
        } else if (++stuck > tries) {
            throw new ImageError(`the Digitone did not take piece ${i}`);
        } else {
            window = 1;
            resent++;
        }
        i = Math.max(1, Math.min(next, end1));
        progress({ phase: 'send', done: i, total: msgs.length, state: last });
    }
    const sendProf = prof ? await profRead(link, true, { wait, now }).catch(() => null) : null;
    // END is answered only when the image is on the +Drive: for a large one that takes a while, and a second END
    // would be answered "out of order" (the review of 2026-12-16). One END, a long wait.
    last = await ask(link, msgs[end1], 'end', { wait: Math.max(wait, opt.endWait || 20000 + words.length / 80), tries: opt.window ? 1 : tries, now });
    if (last.status !== 0 && last.status !== 4)
        bad(last);
    progress({ phase: 'send', done: msgs.length, total: msgs.length, state: last });
    const stored = last.status === 0, t1 = now();
    const pieces = opt.loadTotal || Math.ceil((words.length - dirWords) / 24) + Math.ceil(dirWords / 24);
    const end = now() + loadTimeout;
    while (now() < end) {
        last = await say(message(CMD.STATUS), 'status');
        progress({ phase: 'load', done: Math.min(last.confirmed || 0, pieces), total: pieces, state: last });
        if (last.feed >= 5 || last.feed === 0)
            break;
        await sleep(poll);
    }
    const loadMs = now() - t1;
    const loadProf = sendProf ? await profRead(link, false, { wait, now }).catch(() => null) : null;
    return { ...last, stored, bytes: 2 * words.length, sendMs: t1 - t0, loadMs, resent, sendProf, loadProf };
}

// --- SMP9: PROF (sample-store 0.7): where the ColdFire's time goes ---
// PROF's answer -> { frames, prio[16], held, wait[16], hold[16] }: frames counted by the priority of the task the frame
// interrupt stopped (15: not known), frames with the +Drive lock held, by who waited for it first and by who held it
export function parseProf(bytes) {
    const r = parseBody(bytes);
    if (!r || r.body.length < 136)
        return r;
    const b = r.body, u16 = k => (b[k] << 8) | b[k + 1];
    const range = (n, f) => Array.from({ length: n }, (_, i) => f(i));
    return { cmd: r.cmd, status: r.status, frames: u32at(b, 0), prio: range(16, i => u32at(b, 4 + 4 * i)), held: u32at(b, 68),
             wait: range(16, i => u16(72 + 2 * i)), hold: range(16, i => u16(104 + 2 * i)) };
}

// PROF, from zero again if reset (the counts as they stood are answered first)
export async function profRead(link, reset = false, opt = {}) {
    const got = await ask(link, message(CMD.PROF, reset ? [1] : []), 'prof', { wait: opt.wait || 3000, tries: 2, now: opt.now, parse: parseProf });
    return got && got.frames !== undefined ? got : null;
}

// the stock tasks by priority (notes/SMP8 5): what a share of the processor is called
export const PRIO_NAME = { 0: 'idle', 1: 'idle', 2: 'the loader and the background worker', 3: 'the sample loader worker',
    4: 'queue workers', 5: 'queue workers', 6: 'the screen and keys', 7: 'MIDI and USB', 8: 'the sequencer\'s MIDI out',
    9: 'deferred calls', 10: 'the 120 Hz tasks', 15: 'not known' };

// a profile in words: the largest shares first, then the +Drive's lock
export function profText(p) {
    if (!p || !p.frames)
        return '';
    const pct = x => Math.round(100 * x / p.frames);
    const by = {};
    p.prio.forEach((n, i) => { if (n) { const k = PRIO_NAME[i] || `priority ${i}`; by[k] = (by[k] || 0) + n; } });
    const parts = Object.entries(by).sort((a, b) => b[1] - a[1]).filter(([, n]) => pct(n) >= 1).map(([k, n]) => `${k} ${pct(n)} %`);
    const waits = p.wait.map((n, i) => [i, n]).filter(([, n]) => n).map(([i, n]) => `${PRIO_NAME[i] || 'priority ' + i} ${pct(n)} %`);
    return `the main processor ran ${parts.join(', ')}; the +Drive busy ${pct(p.held)} % of the time` +
           (waits.length ? `, waited for by ${waits.join(', ')}` : ', nobody waiting for it');
}

// SMP6: arm the engine copy whose block routine is at the code address fn (0: none). -> { armed, state }
export async function armEngine(link, fn, opt = {}) {
    const r = await xdo(link, X_OP.ARM, 0, 0, fn, opt);
    return { armed: r.state === 3 && r.value === ARMED, state: r.state };
}

// --- SMP7: the Digitakt's page link (SM05: sample-store 0.5, SM5A) ---
export const LONG_PIECE = 7000;             // words a WRITE for version 5 (about 16 KB on the wire)
export const LP_ON = 0x4E4F504C, LP_OFF = 0x46504C00;
export const LP_TEXT = ['idle', 'sending', 'done', 'stalled: the DSP never said it was ready', 'stopped'];
// the pattern the Digitone sends: word i of a test with seed s (sample-store's lp_word)
export const lpWord = (seed, i) => ((Math.imul((seed + i) >>> 0, 0x9E3779B1) >>> 0) ^ 0xA5A5A5A5) >>> 0;

// LP's answer -> { cmd, status, state, rgpio, count, sent, frames, waited, seed }, or null
export function parseLP(bytes) {
    const r = parseBody(bytes);
    if (!r || r.body.length < 24)
        return r;
    const top = u32at(r.body, 0);
    return { cmd: r.cmd, status: r.status, state: top >>> 24, rgpio: top & 0xffff, count: u32at(r.body, 4),
             sent: u32at(r.body, 8), frames: u32at(r.body, 12), waited: u32at(r.body, 16), seed: u32at(r.body, 20) };
}

// the whole test, reading only what it needs: the ready line, the DSP's port turned on as a receiver into a 1 MB
// scratch area of its memory, a known pattern sent, how long it took, what arrived, the port off again.
// -> { readyBefore, on, readyAfter, regsBefore, state, sent, ms, waited, regsAfter, checks, off, at, seed, words }
export async function fastLinkTest(link, opt = {}) {
    const words = opt.words || 0x40000, now = opt.now || (() => Date.now());
    const sleep = opt.sleep || (ms => new Promise(r => setTimeout(r, ms)));
    const slot = opt.slot !== undefined ? opt.slot : Math.floor(Math.random() * 112);  // a fresh area each run: the
    const at = 0x88000000 + slot * 0x100000;    // DSP's cache cannot hold an old run's words for it
    const seed = opt.seed !== undefined ? opt.seed >>> 0 : (Math.random() * 0x100000000) >>> 0;
    const lp = (body, what) => ask(link, message(CMD.LP, body), what, { ...opt, parse: parseLP });
    const regs = async () => {
        const [lpStat] = await dspRead(link, 0x30FFE004, 1, opt), [dmaStat] = await dspRead(link, 0x30FFF030, 1, opt);
        const [left] = await dspRead(link, 0x30FFF034, 1, opt), [addr] = await dspRead(link, 0x30FFF02C, 1, opt);
        return { lpStat, dmaStat, left, addr };
    };
    const out = { at, seed, words };
    out.readyBefore = (await cfRead(link, 0x8c000002, 1, 2, opt))[0] & 1;
    const on = await xdo(link, X_OP.LPON, (at - 0x84000000) >>> 2, 0, words, opt);
    out.on = on.state === 3 && on.value === LP_ON;
    if (!out.on)
        return out;
    out.readyAfter = (await cfRead(link, 0x8c000002, 1, 2, opt))[0] & 1;
    out.regsBefore = await regs();
    const t0 = now();
    let r = await lp([1, ...be32(words), ...be32(seed)], 'the link test');
    if (r.status !== 0)
        throw new ImageError(STATUS_TEXT[r.status] || `status ${r.status}`);
    while (r.state === 1 && now() - t0 < (opt.timeout || 60000)) {
        await sleep(opt.poll === undefined ? 20 : opt.poll);
        r = await lp([], 'the link test');
    }
    out.ms = now() - t0;
    if (r.state === 1)
        r = await lp([2], 'the link test');
    Object.assign(out, { state: r.state, sent: r.sent, waited: r.waited, frames: r.frames });
    out.regsAfter = await regs();
    out.checks = [];
    for (const i of [0, 1, 2, 3, words >>> 1, words - 1])
        if (i < r.sent) {
            const [got] = await dspRead(link, at + 4 * i, 1, opt);
            out.checks.push({ i, got, want: lpWord(seed, i) });
        }
    const off = await xdo(link, X_OP.LPOFF, 0, 0, 0, opt);
    out.off = off.state === 3 && off.value === LP_OFF;
    return out;
}

// --- SMP8: SM06 (sample-store 0.6): the image on the +Drive, loaded over the page link ---
export const SECTOR_PIECE = 6144;           // words a WRITE for version 6: 24 whole sectors, about 14 KB on the wire
export const FRAMES_A_SECOND = 1500;        // the loader's clock: the engine's frames
export const LD_STEP = ['idle', 'waiting for the DSP', 'resetting the DSP', 'turning the link on', 'sending',
                        'finishing the transfer', 'turning the link off', 'writing the directory', 'checking', 'done',
                        'failed', 'held', 'clearing'];

// LOAD's answer -> { cmd, status, state, step (the state's text), why (the step it failed in), feed, bytes, sent, cardF,
// sendF, totalF, vsum, err }, or null
export function parseLoad(bytes) {
    const r = parseBody(bytes);
    if (!r || r.body.length < 32)
        return r;
    const b = r.body, i32 = o => u32at(b, o) | 0;
    return { cmd: r.cmd, status: r.status, state: b[0], step: LD_STEP[b[0]] || b[0], why: LD_STEP[b[1]] || b[1], feed: b[2],
             bytes: u32at(b, 4), sent: u32at(b, 8), cardF: u32at(b, 12), sendF: u32at(b, 16), totalF: u32at(b, 20),
             vsum: u32at(b, 24), err: i32(28) };
}

export const loadStatus = (link, opt = {}) => ask(link, message(CMD.LOAD), 'the load', { ...opt, parse: parseLoad });
export const loadStart = (link, opt = {}) => ask(link, message(CMD.LOAD, [1]), 'the load', { ...opt, parse: parseLoad });

// the load's figures in seconds and MB/s (from the loader's frame counts)
export function loadRates(r) {
    const s = f => f / FRAMES_A_SECOND, mb = r.bytes / 1e6;
    return { seconds: s(r.totalF), cardMBs: r.cardF ? mb / s(r.cardF) : null, linkMBs: r.sendF ? mb / s(r.sendF) : null };
}

// wait for a load to end: progress(answer) as it goes. -> the last answer (state 9 done, 10 failed, 11 held)
export async function loadWait(link, progress = () => {}, opt = {}) {
    const now = opt.now || (() => Date.now()), sleep = opt.sleep || (ms => new Promise(r => setTimeout(r, ms)));
    const end = now() + (opt.timeout || 900000);
    let r = await loadStatus(link, opt);
    while (r.state < 9 && r.state !== 0 && now() < end) {
        progress(r);
        await sleep(opt.poll === undefined ? 300 : opt.poll);
        r = await loadStatus(link, opt);
    }
    progress(r);
    return r;
}
