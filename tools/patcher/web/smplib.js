// SPDX-License-Identifier: GPL-2.0-or-later
// smplib.js - the sample library's protocol and format layer (dn2-cfw notes/SMP10, sections 2 and 4), with no DOM in
// it: the library page (library.js), its stand-in unit (fakeunit.js) and the Node test (test_library.mjs) use it.
//
// The unit keeps 64 slots on its +Drive ('DWS4'); this page reads them with DIR and OUTLINE and changes them one at a
// time with PUT/WRITE/END, REMOVE, RENAME, SWAP, MOVE, CLEAR and LOAD (USB SysEx, version 8). Every number on the
// wire is big-endian; bodies are 7-bit packed (smpimage.js's pack7). The catalog's CRC is the unit's business.
import { pack7, unpack7, ask, parseWav, HEADER } from './smpimage.js';

export { pack7, unpack7, parseWav, HEADER };

export const VERSION = 8;
export const CMD = { HELLO: 1, WRITE: 3, STATUS: 5, CLEAR: 6, LOAD: 13, DIR: 16, OUTLINE: 17, PUT: 18, END: 19,
                     ABORT: 20, REMOVE: 21, RENAME: 22, SWAP: 23, MOVE: 24 };
export const ST = { OK: 0, BAD: 1, ORDER: 2, SUM: 3, DRIVE: 4, BUSY: 5, ROOM: 6, NONE: 7 };
export const STEP = { IDLE: 0, WAIT_DSP: 1, LOADING: 2, CHECKING: 3, DIRECTORY: 4, DONE: 5, FAILED: 6, HELD: 7,
                      MOVING: 8, SAVING: 9 };
export const FLAG = { PUT: 1, WRITING: 2, BUSY: 4, HELD: 8, LOAD_FAILED: 16, MOVING: 32 };
export const SLOTS = 64, ENTRY_BYTES = 48, STATE_BYTES = 32, OUTLINE_BYTES = 256, OUTLINE_COLUMNS = 128;
export const NAME_BYTES = 16, NAME_SHOWN = 12, SECTOR = 512, DIR_GROUP = 8, PIECE_WORDS = 6144;
export const POOL_START = 0x10000, POOL_END = 0x19000000, POOL_DATA = POOL_END - POOL_START;
export const NAME_CHARS = /[^A-Z0-9 +\-_#]/g;

// the answers' status bytes in plain words
export const STATUS_TEXT = ['done', 'the Digitone did not understand the message', 'a message arrived out of order',
    'the sound arrived damaged (its check sum did not match)', 'the +Drive refused to write',
    'the Digitone is busy', 'there is no room there, or it would cover another sample', 'that slot is empty'];
export const STEP_TEXT = ['idle', 'waiting for the sound engine', 'loading into the sound engine', 'checking',
    'writing the sound engine\'s list', 'done', 'failed', 'held', 'moving', 'saving to the +Drive'];

// an error the page can show as it is: what happened, then what to do. code: 'silent', 'old', 'newer', 'status',
// 'cancel', 'room', 'failed', 'stuck', 'damaged'
export class LibError extends Error {
    constructor(message, code = 'error', extra = {}) {
        super(message);
        this.code = code;
        Object.assign(this, extra);
    }
}

const be32 = x => [(x >>> 24) & 255, (x >>> 16) & 255, (x >>> 8) & 255, x & 255];
const u32 = (b, o) => ((b[o] << 24) | (b[o + 1] << 16) | (b[o + 2] << 8) | b[o + 3]) >>> 0;
const put32 = (b, o, x) => { b[o] = (x >>> 24) & 255; b[o + 1] = (x >>> 16) & 255; b[o + 2] = (x >>> 8) & 255; b[o + 3] = x & 255; };
export const roundUp = (n, to = SECTOR) => Math.ceil(n / to) * to;
export const extentOf = frames => roundUp(frames * 2);

// ---- messages and answers ----

export function message(cmd, body = []) {
    return Uint8Array.from([...HEADER, cmd, ...pack7(body instanceof Uint8Array ? body : Uint8Array.from(body)), 0xF7]);
}

// a message the unit gets -> { cmd, body } (the fake unit's side), or null
export function parseMessage(bytes) {
    const b = bytes instanceof Uint8Array ? bytes : Uint8Array.from(bytes);
    if (b.length < 7 || b[b.length - 1] !== 0xF7 || HEADER.some((x, i) => b[i] !== x) || (b[5] & 0x40))
        return null;
    return { cmd: b[5], body: unpack7(b.subarray(6, b.length - 1)) };
}

// an answer of ours -> { cmd, status, body, state? } (state for every answer but DIR's and OUTLINE's), or null
export function parseAnswer(bytes) {
    const b = bytes instanceof Uint8Array ? bytes : Uint8Array.from(bytes || []);
    if (b.length < 8 || b[b.length - 1] !== 0xF7 || HEADER.some((x, i) => b[i] !== x) || !(b[5] & 0x40))
        return null;
    const r = { cmd: b[5] & 0x3F, status: b[6], body: unpack7(b.subarray(7, b.length - 1)) };
    if (r.cmd !== CMD.DIR && r.cmd !== CMD.OUTLINE && r.body.length >= 1)
        r.state = parseState(r.body);
    return r;
}

export function answer(cmd, status, body = []) {
    return Uint8Array.from([...HEADER, cmd | 0x40, status, ...pack7(body instanceof Uint8Array ? body : Uint8Array.from(body)), 0xF7]);
}

// ---- the state, 32 bytes ----

// -> { version, flags, putOpen, writing, busy, held, loadFailed, moving, step, drive, poolBytes, seq, received, done,
// total, failed: [slot] }. A body shorter than 32 bytes (an older build) gives { version, short: true }.
export function parseState(b) {
    if (b.length < STATE_BYTES)
        return { version: b[0], short: true };
    const flags = b[1], lo = u32(b, 24), hi = u32(b, 28), failed = [];
    for (let n = 1; n <= SLOTS; n++)
        if ((n <= 32 ? lo >>> (n - 1) : hi >>> (n - 33)) & 1)
            failed.push(n);
    return { version: b[0], flags, putOpen: !!(flags & FLAG.PUT), writing: !!(flags & FLAG.WRITING),
             busy: !!(flags & FLAG.BUSY), held: !!(flags & FLAG.HELD), loadFailed: !!(flags & FLAG.LOAD_FAILED),
             moving: !!(flags & FLAG.MOVING), step: b[2], drive: (b[3] << 24) >> 24, poolBytes: u32(b, 4),
             seq: u32(b, 8), received: u32(b, 12), done: u32(b, 16), total: u32(b, 20), failed };
}

export function buildState(s) {
    const b = new Uint8Array(STATE_BYTES);
    let lo = 0, hi = 0;
    for (const n of s.failed || [])
        if (n >= 1 && n <= 32) lo |= 1 << (n - 1); else if (n >= 33 && n <= 64) hi |= 1 << (n - 33);
    b[0] = s.version === undefined ? VERSION : s.version;
    b[1] = s.flags || 0;
    b[2] = s.step || 0;
    b[3] = (s.drive || 0) & 255;
    put32(b, 4, s.poolBytes === undefined ? POOL_DATA : s.poolBytes);
    put32(b, 8, s.seq || 0);
    put32(b, 12, s.received || 0);
    put32(b, 16, s.done || 0);
    put32(b, 20, s.total || 0);
    put32(b, 24, lo >>> 0);
    put32(b, 28, hi >>> 0);
    return b;
}

// ---- names ----

// text -> the characters the Digitone shows: capitals, digits, space and + - _ #, at most 16
export const cleanName = text => String(text || '').toUpperCase().replace(NAME_CHARS, '').slice(0, NAME_BYTES);

// a file's name -> a sample's name (no extension; other characters dropped, runs of spaces made one)
export function nameFrom(fileName) {
    const base = String(fileName || '').replace(/^.*[\\/]/, '').replace(/\.[^.]*$/, '');
    const n = cleanName(base.replace(/[.,;:]+/g, ' ').replace(/\s+/g, ' ')).replace(/ +/g, ' ').trim();
    return n || 'SAMPLE';
}

// a name unique among `taken` in the part the Digitone shows (12 characters): a digit added, the name cut to make room
export function uniqueName(name, taken) {
    const shown = new Set([...taken].map(t => cleanName(t).slice(0, NAME_SHOWN).trim()));
    const n = cleanName(name).trim() || 'SAMPLE';
    if (!shown.has(n.slice(0, NAME_SHOWN).trim()))
        return n;
    for (let k = 2; k < 1000; k++) {
        const suffix = ` ${k}`, cut = n.slice(0, NAME_SHOWN - suffix.length).trim();
        const c = cut + suffix;
        if (!shown.has(c))
            return c;
    }
    return n;
}

export function nameBytes(name) {
    const b = new Uint8Array(NAME_BYTES);
    [...cleanName(name)].forEach((c, i) => { b[i] = c.charCodeAt(0); });
    return b;
}

export function nameOf(b) {
    let s = '';
    for (const x of b) {
        if (!x)
            break;
        s += String.fromCharCode(x);
    }
    return s;
}

// ---- an entry, 48 bytes ----

export function rateBits(hz) {
    const v = new DataView(new ArrayBuffer(4));
    v.setFloat32(0, hz / 48000);
    return v.getUint32(0);
}
export function bitsRate(bits) {
    const v = new DataView(new ArrayBuffer(4));
    v.setUint32(0, bits >>> 0);
    return v.getFloat32(0);
}

// 48 bytes -> { slot, used, flags, offset, frames, rateBits, rate, sum, name, hz, bytes (the extent) }
export function parseEntry(b, slot = 0) {
    const flags = u32(b, 0), frames = u32(b, 8), rb = u32(b, 12);
    return { slot, used: !!(flags & 1), flags, offset: u32(b, 4), frames, rateBits: rb, rate: bitsRate(rb),
             sum: u32(b, 16), name: nameOf(b.subarray(20, 36)), hz: u32(b, 36), bytes: extentOf(frames) };
}

export function buildEntry(e) {
    const b = new Uint8Array(ENTRY_BYTES);
    put32(b, 0, e.used === false ? 0 : (e.flags === undefined ? 1 : e.flags));
    put32(b, 4, e.offset >>> 0);
    put32(b, 8, e.frames >>> 0);
    put32(b, 12, e.rateBits !== undefined ? e.rateBits : rateBits(e.hz));
    put32(b, 16, e.sum >>> 0);
    b.set(nameBytes(e.name || ''), 20);
    put32(b, 36, e.hz >>> 0);
    return b;
}

export const emptyEntry = slot => ({ slot, used: false, flags: 0, offset: 0, frames: 0, rateBits: 0, rate: 0, sum: 0,
                                     name: '', hz: 0, bytes: 0 });

// ---- audio ----

// the sum of the frames as unsigned 16-bit words, mod 2^32
export function sumOf(frames) {
    let s = 0;
    for (let i = 0; i < frames.length; i++)
        s = (s + (frames[i] & 0xFFFF)) >>> 0;
    return s;
}

// 128 columns of (min, max) as signed bytes, -127..127 of full scale; a sample shorter than 128 frames still fills
// all 128 (a frame stands for several columns)
export function outlineOf(frames) {
    const out = new Uint8Array(OUTLINE_BYTES), n = frames.length;
    const scale = v => Math.max(-127, Math.min(127, Math.round(v * 127 / 32767)));
    for (let c = 0; c < OUTLINE_COLUMNS; c++) {
        let a = Math.floor(c * n / OUTLINE_COLUMNS), z = Math.floor((c + 1) * n / OUTLINE_COLUMNS);
        if (z <= a)
            z = Math.min(n, a + 1);
        let lo = 0, hi = 0;
        if (n < 8 * OUTLINE_COLUMNS && n > 1) {         // few frames (a single cycle): the line between them, so that it has no gaps
            const at = x => { const i = Math.min(n - 1, Math.floor(x)), j = Math.min(n - 1, i + 1); return Math.round(frames[i] + (frames[j] - frames[i]) * (x - i)); };
            const p = at(c * (n - 1) / OUTLINE_COLUMNS), q = at((c + 1) * (n - 1) / OUTLINE_COLUMNS);
            lo = Math.min(p, q); hi = Math.max(p, q);
            for (let i = Math.ceil(c * (n - 1) / OUTLINE_COLUMNS); i <= (c + 1) * (n - 1) / OUTLINE_COLUMNS; i++) { lo = Math.min(lo, frames[i]); hi = Math.max(hi, frames[i]); }
        } else if (a < n) {
            lo = hi = frames[a];
            for (let i = a + 1; i < z; i++) {
                const v = frames[i];
                if (v < lo) lo = v;
                if (v > hi) hi = v;
            }
        }
        out[2 * c] = scale(lo) & 255;
        out[2 * c + 1] = scale(hi) & 255;
    }
    return out;
}

// the outline's bytes -> [[min, max]] as numbers -127..127
export const outlineColumns = b => Array.from({ length: OUTLINE_COLUMNS }, (_, c) => [(b[2 * c] << 24) >> 24, (b[2 * c + 1] << 24) >> 24]);

// channels (Float32Array each, full scale ±1) -> one Float32Array, their mean
export function toMono(channels) {
    if (channels.length === 1)
        return channels[0];
    const n = Math.min(...channels.map(c => c.length)), out = new Float32Array(n), k = channels.length;
    for (let i = 0; i < n; i++) {
        let s = 0;
        for (let c = 0; c < k; c++)
            s += channels[c][i];
        out[i] = s / k;
    }
    return out;
}

// float frames -> 16-bit: x * 32767 rounded half away from zero, limited to -32768..32767. -> { frames, clipped }
export function quantise(mono, gain = 1) {
    const frames = new Int16Array(mono.length);
    let clipped = 0;
    for (let i = 0; i < mono.length; i++) {
        const x = mono[i] * gain * 32767;
        let v = x < 0 ? -Math.floor(-x + 0.5) : Math.floor(x + 0.5);
        if (v > 32767) { v = 32767; clipped++; } else if (v < -32768) { v = -32768; clipped++; }
        frames[i] = v;
    }
    return { frames, clipped };
}

export function peakOf(mono) {
    let p = 0;
    for (let i = 0; i < mono.length; i++) {
        const a = Math.abs(mono[i]);
        if (a > p) p = a;
    }
    return p;
}

// [start, end): the frames from the first to the last above `db` dBFS (at least 2 frames)
export function trimBounds(mono, db = -50) {
    const t = Math.pow(10, db / 20);
    let a = 0, z = mono.length;
    while (a < z && Math.abs(mono[a]) < t) a++;
    while (z > a && Math.abs(mono[z - 1]) < t) z--;
    if (z - a < 2)
        return [0, mono.length];
    return [a, z];
}

export const NORMAL_DB = -0.3, TRIM_DB = -50, LONG_SECONDS = 60;

// decoded audio -> what is sent. src: { channels: [Float32Array], rate, sourceChannels?, rateGuessed? };
// opt: { name, taken (names in use), normalise, trim, trimDb }.
// -> { name, frames (Int16Array), hz, rateBits, sum, outline, bytes (the extent), seconds, notes }
//    notes: { channels, stereo, clipped (frames limited), long, trimmed: [start, end] or null, gainDb, rateGuessed }
export function prepareAudio(src, opt = {}) {
    const hz = Math.round(src.rate);
    if (!(hz >= 1000 && hz <= 192000))
        throw new LibError(`A sample rate of ${hz} Hz is not one the Digitone plays (1,000 to 192,000 Hz).`, 'format');
    let mono = toMono(src.channels);
    const notes = { channels: src.sourceChannels || src.channels.length, clipped: 0, long: false, trimmed: null, gainDb: 0,
                    rateGuessed: !!src.rateGuessed };
    notes.stereo = notes.channels > 1;
    if (opt.trim) {
        const [a, z] = trimBounds(mono, opt.trimDb === undefined ? TRIM_DB : opt.trimDb);
        if (a > 0 || z < mono.length) {
            notes.trimmed = [a, mono.length - z];
            mono = mono.subarray(a, z);
        }
    }
    const peak = peakOf(mono);
    if (mono.length < 2 || peak === 0)
        throw new LibError('There is no sound in this file.', 'format');
    let gain = 1;
    if (opt.normalise) {
        gain = Math.pow(10, NORMAL_DB / 20) / peak;
        notes.gainDb = 20 * Math.log10(gain);
    }
    const { frames, clipped } = quantise(mono, gain);
    notes.clipped = clipped;
    const seconds = frames.length / hz;
    notes.long = seconds > LONG_SECONDS;
    const name = opt.taken ? uniqueName(opt.name || 'SAMPLE', opt.taken) : cleanName(opt.name || 'SAMPLE') || 'SAMPLE';
    return { name, frames, hz, rateBits: rateBits(hz), sum: sumOf(frames), outline: outlineOf(frames),
             bytes: extentOf(frames.length), seconds, notes };
}

// something worth showing before it is sent: mixed to mono, clipped, very long, a guessed rate, trimmed a lot
export const notable = p => p.notes.stereo || p.notes.clipped > 0 || p.notes.long || p.notes.rateGuessed;

// parseWav's result -> decoded audio (its channels already mixed to one)
export function fromWav(w) {
    const mono = new Float32Array(w.frames.length);
    for (let i = 0; i < mono.length; i++)
        mono[i] = w.frames[i] / 32767;
    return { channels: [mono], rate: w.rate, sourceChannels: w.channels };
}

const ascii = (b, at, n) => String.fromCharCode(...b.subarray(at, at + n));

// an 80-bit IEEE extended (AIFF's rate) -> a number
function extended(b, at) {
    const e = ((b[at] & 0x7F) << 8) | b[at + 1];
    let m = 0;
    for (let i = 0; i < 8; i++)
        m = m * 256 + b[at + 2 + i];
    if (!e && !m)
        return 0;
    return (b[at] & 0x80 ? -1 : 1) * m * Math.pow(2, e - 16383 - 63);
}

// an AIFF or AIFF-C file (PCM 8 to 32 bits, 'sowt', 'fl32') -> decoded audio; browsers other than Safari do not
// decode AIFF themselves
export function parseAiff(bytes) {
    const b = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes);
    const v = new DataView(b.buffer, b.byteOffset, b.byteLength);
    if (b.length < 12 || ascii(b, 0, 4) !== 'FORM' || !['AIFF', 'AIFC'].includes(ascii(b, 8, 4)))
        throw new LibError('This is not an AIFF file.', 'format');
    let comm = null, ssnd = null;
    for (let at = 12; at + 8 <= b.length;) {
        const id = ascii(b, at, 4), n = v.getUint32(at + 4);
        if (id === 'COMM') comm = at + 8;
        else if (id === 'SSND') ssnd = { at: at + 8 + 8 + v.getUint32(at + 8), end: Math.min(b.length, at + 8 + n) };
        at += 8 + n + (n & 1);
    }
    if (comm === null || !ssnd)
        throw new LibError('This AIFF file has no sound data.', 'format');
    const channels = v.getUint16(comm), frames = v.getUint32(comm + 2), bits = v.getUint16(comm + 6);
    const rate = extended(b, comm + 8);
    const kind = ascii(b, 8, 4) === 'AIFC' ? ascii(b, comm + 18, 4) : 'NONE';
    const little = kind === 'sowt', float = kind === 'fl32' || kind === 'FL32';
    if (!['NONE', 'sowt', 'twos', 'fl32', 'FL32'].includes(kind) || (!float && (bits < 8 || bits > 32)) || channels < 1)
        throw new LibError(`An AIFF format this page does not read (${kind.trim()}, ${bits} bits).`, 'format');
    const bytesPer = float ? 4 : Math.ceil(bits / 8), n = Math.min(frames, Math.floor((ssnd.end - ssnd.at) / (bytesPer * channels)));
    const out = Array.from({ length: channels }, () => new Float32Array(n));
    for (let i = 0, at = ssnd.at; i < n; i++)
        for (let c = 0; c < channels; c++, at += bytesPer) {
            let x;
            if (float) x = v.getFloat32(at, little);
            else if (bytesPer === 1) x = ((b[at] << 24) >> 24) / 128;
            else if (bytesPer === 2) x = v.getInt16(at, little) / 32768;
            else if (bytesPer === 3) x = (little ? ((b[at + 2] << 24) | (b[at + 1] << 16) | (b[at] << 8)) : ((b[at] << 24) | (b[at + 1] << 16) | (b[at + 2] << 8))) / 2147483648;
            else x = v.getInt32(at, little) / 2147483648;
            out[c][i] = x;
        }
    return { channels: out, rate, sourceChannels: channels };
}

// the sample rate written in a file's header (WAV, AIFF, FLAC, Ogg Vorbis/Opus, MP3), or null: the browser decodes
// at the rate it is asked for, so the page asks for the file's own
export function sniffRate(bytes) {
    const b = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes);
    if (b.length < 12)
        return null;
    const v = new DataView(b.buffer, b.byteOffset, b.byteLength), id = ascii(b, 0, 4);
    if (id === 'RIFF' && ascii(b, 8, 4) === 'WAVE') {
        for (let at = 12; at + 8 <= b.length;) {
            const n = v.getUint32(at + 4, true);
            if (ascii(b, at, 4) === 'fmt ' && at + 16 <= b.length)
                return v.getUint32(at + 12, true);
            at += 8 + n + (n & 1);
        }
        return null;
    }
    if (id === 'FORM') {
        for (let at = 12; at + 8 <= b.length;) {
            const n = v.getUint32(at + 4);
            if (ascii(b, at, 4) === 'COMM' && at + 26 <= b.length)
                return Math.round(extended(b, at + 16));
            at += 8 + n + (n & 1);
        }
        return null;
    }
    if (id === 'fLaC' && b.length >= 21)
        return (b[18] << 12) | (b[19] << 4) | (b[20] >> 4);
    if (id === 'OggS') {
        const head = b.subarray(0, Math.min(b.length, 200)), find = s => {
            for (let i = 0; i + s.length <= head.length; i++)
                if ([...s].every((c, j) => head[i + j] === c.charCodeAt(0))) return i;
            return -1;
        };
        const vo = find('\x01vorbis');
        if (vo >= 0 && vo + 16 <= head.length)
            return v.getUint32(vo + 12, true);
        if (find('OpusHead') >= 0)
            return 48000;
        return null;
    }
    // MP3: an ID3v2 tag skipped, then the first frame header
    let at = 0;
    if (ascii(b, 0, 3) === 'ID3' && b.length > 10)
        at = 10 + ((b[6] & 0x7F) << 21 | (b[7] & 0x7F) << 14 | (b[8] & 0x7F) << 7 | (b[9] & 0x7F));
    for (const end = Math.min(b.length - 4, at + 4096); at < end; at++)
        if (b[at] === 0xFF && (b[at + 1] & 0xE0) === 0xE0) {
            const ver = (b[at + 1] >> 3) & 3, layer = (b[at + 1] >> 1) & 3, ri = (b[at + 2] >> 2) & 3;
            if (ver === 1 || layer === 0 || ri === 3)
                continue;
            const base = [44100, 48000, 32000][ri];
            return ver === 3 ? base : ver === 2 ? base / 2 : base / 4;
        }
    return null;
}

// ---- the room: where a sample goes ----

// the used slots' extents, from the catalog's entries (except the slots in `but`)
export function extentsOf(entries, but = []) {
    return entries.filter(e => e && e.used && !but.includes(e.slot)).map(e => ({ slot: e.slot, offset: e.offset, bytes: extentOf(e.frames) }));
}

export function gapsOf(extents, lo = POOL_START, hi = POOL_END) {
    const ex = [...extents].sort((a, b) => a.offset - b.offset), gaps = [];
    let at = lo;
    for (const e of ex) {
        if (e.offset > at)
            gaps.push({ offset: at, bytes: e.offset - at });
        at = Math.max(at, e.offset + e.bytes);
    }
    if (hi > at)
        gaps.push({ offset: at, bytes: hi - at });
    return gaps;
}

export const usedBytes = extents => extents.reduce((a, e) => a + e.bytes, 0);

// a place for `need` bytes. -> { ok: true, offset, moves: [{ slot, from, to, bytes }], movedBytes } or
// { ok: false, need, free, short }. The smallest gap that fits; else samples slide toward the start of the pool from
// one gap upward until a gap is large enough, the start chosen that moves the fewest bytes.
export function planPlace(extents, need, lo = POOL_START, hi = POOL_END) {
    need = roundUp(Math.max(need, 1));
    const ex = extents.filter(e => e.bytes > 0).map(e => ({ ...e })).sort((a, b) => a.offset - b.offset);
    const free = (hi - lo) - usedBytes(ex);
    if (need > free)
        return { ok: false, need, free, short: need - free };
    const fits = gapsOf(ex, lo, hi).filter(g => g.bytes >= need).sort((a, b) => a.bytes - b.bytes || a.offset - b.offset);
    if (fits.length)
        return { ok: true, offset: fits[0].offset, moves: [], movedBytes: 0 };
    let best = null;
    for (let s = 0; s < ex.length; s++) {
        let cursor = s === 0 ? lo : ex[s - 1].offset + ex[s - 1].bytes;
        const moves = [];
        let moved = 0, done = null;
        for (let j = s; j < ex.length; j++) {
            if (ex[j].offset !== cursor) {
                moves.push({ slot: ex[j].slot, from: ex[j].offset, to: cursor, bytes: ex[j].bytes });
                moved += ex[j].bytes;
            }
            cursor += ex[j].bytes;
            const next = j + 1 < ex.length ? ex[j + 1].offset : hi;
            if (next - cursor >= need) {
                done = cursor;
                break;
            }
        }
        if (done !== null && (!best || moved < best.movedBytes || (moved === best.movedBytes && moves.length < best.moves.length)))
            best = { ok: true, offset: done, moves, movedBytes: moved };
    }
    return best || { ok: false, need, free, short: 0 };
}

// a plan checked against the extents: every move aligned, inside the pool, over no other sample (over its own old
// place only when it moves to a lower offset), and the new sample's place free afterwards. -> null, or what is wrong
export function checkPlan(extents, plan, need, lo = POOL_START, hi = POOL_END) {
    const now = new Map(extents.map(e => [e.slot, { ...e }]));
    const over = (a, an, b, bn) => a < b + bn && b < a + an;
    for (const m of plan.moves) {
        const e = now.get(m.slot);
        if (!e) return `slot ${m.slot} is not in the library`;
        if (m.to % SECTOR || m.to < lo || m.to + e.bytes > hi) return `slot ${m.slot} would leave the pool`;
        for (const o of now.values())
            if (o.slot !== m.slot && over(m.to, e.bytes, o.offset, o.bytes)) return `slot ${m.slot} would cover slot ${o.slot}`;
        if (over(m.to, e.bytes, e.offset, e.bytes) && m.to > e.offset) return `slot ${m.slot} would move up over itself`;
        e.offset = m.to;
    }
    const n = roundUp(need);
    if (plan.offset % SECTOR || plan.offset < lo || plan.offset + n > hi) return 'the new place is outside the pool';
    for (const o of now.values())
        if (over(plan.offset, n, o.offset, o.bytes)) return `the new place covers slot ${o.slot}`;
    return null;
}

// ---- talking to the unit ----

// A pause between two questions. A browser slows a hidden tab's timers to one a second, later one a minute, which
// would stall a send or a move while the user is in another window. So a hidden page does not pause: the question's
// own round trip (about a millisecond) paces it.
const pause = ms => (typeof document !== 'undefined' && document.hidden) ? Promise.resolve()
                                                                         : new Promise(r => setTimeout(r, ms));
const defaults = opt => ({
    wait: opt.wait || 3000, tries: opt.tries || 3, now: opt.now || (() => Date.now()),
    sleep: opt.sleep || pause, poll: opt.poll === undefined ? 120 : opt.poll,
    busyWait: opt.busyWait || 30000, writeWait: opt.writeWait || 30000, stallMs: opt.stallMs || 120000,
    settleMs: opt.settleMs || 3600000, signal: opt.signal || null,
});

const silent = what => new LibError(`The Digitone did not answer (${what}). Check the USB cable and that Elektron Transfer ` +
    'is closed, then press Connect again.', 'silent');

const statusError = (r, what) => new LibError(`${what[0].toUpperCase() + what.slice(1)}: ${STATUS_TEXT[r.status] || `status ${r.status}`}.`,
    'status', { status: r.status, state: r.state });

// one message, sent until it is answered (o.tries times) -> the answer, or throws 'silent'
export async function talk(link, cmd, body, what, opt = {}) {
    const o = defaults(opt);
    try {
        return await ask(link, message(cmd, body), what, { wait: o.wait, tries: opt.tries || o.tries, now: o.now, parse: parseAnswer,
                                                               foreignMs: opt.foreignMs });
    } catch (e) {
        if (e instanceof LibError)
            throw e;
        throw silent(what);
    }
}

// the same, asked again while the answer is "busy" (bounded by busyWait)
async function talkBusy(link, cmd, body, what, opt = {}) {
    const o = defaults(opt), end = o.now() + o.busyWait;
    for (;;) {
        const r = await talk(link, cmd, body, what, opt);
        if (r.status !== ST.BUSY || o.now() >= end)
            return r;
        await o.sleep(o.poll || 50);
    }
}

const stateOf = (r, what) => {
    if (!r.state || r.state.short)
        throw new LibError(`The Digitone's answer to ${what} was too short.`, 'status');
    return r.state;
};

// HELLO -> the state; throws 'old' for a build before version 8 (and 'newer' for one after it)
export async function hello(link, opt = {}) {
    const r = await talk(link, CMD.HELLO, [], 'hello', opt);
    const version = r.state ? r.state.version : r.body[0];
    if (version < VERSION)
        throw new LibError(`This Digitone runs an older sample test build (version ${version}). The sample library needs ` +
            'a build with the library (version 8): send that build to the Digitone first.', 'old', { version });
    if (version > VERSION)
        throw new LibError('This Digitone runs a newer Digiwerk than 0.6, which this page is for. Open Sample Library in the menu above.',
            'newer', { version });
    return stateOf(r, 'hello');
}

export async function status(link, opt = {}) {
    return stateOf(await talk(link, CMD.STATUS, [], 'status', opt), 'status');
}

const stopped = signal => signal && signal.aborted;

// STATUS asked until the loader is free (not busy, not moving) -> the state. onState(state) at each answer. Throws
// 'stuck' when nothing moves for stallMs, and when settleMs has gone by.
export async function settle(link, onState = () => {}, opt = {}) {
    const o = defaults(opt), t0 = o.now();
    let last = null, since = t0, mark = '';
    for (;;) {
        const s = await status(link, opt);
        onState(s);
        if (!s.busy && !s.moving)
            return s;
        if (opt.until && opt.until(s))
            return s;
        const k = `${s.step}/${s.done}/${s.total}/${s.flags}`;
        if (k !== mark) { mark = k; since = o.now(); }
        if (o.now() - since > o.stallMs || o.now() - t0 > o.settleMs)
            throw new LibError(`The Digitone has been ${STEP_TEXT[s.step] || 'busy'} for a long time without progress. ` +
                'Switch it off and on, then connect again.', 'stuck', { state: s });
        last = s;
        await o.sleep(o.poll);
    }
}
export const waitIdle = settle;

// ---- reading the library ----

// count entries from slot `first` -> [entry]
export async function readEntries(link, first, count = 1, opt = {}) {
    const r = await talkBusy(link, CMD.DIR, [first, count], 'reading the library', opt);
    if (r.status !== ST.OK || r.body.length < count * ENTRY_BYTES)
        throw statusError(r, 'reading the library');
    return Array.from({ length: count }, (_, i) => parseEntry(r.body.subarray(i * ENTRY_BYTES, (i + 1) * ENTRY_BYTES), first + i));
}

export async function readOutline(link, slot, opt = {}) {
    const r = await talkBusy(link, CMD.OUTLINE, [slot], `reading slot ${slot}'s waveform`, opt);
    if (r.status !== ST.OK || r.body.length < OUTLINE_BYTES)
        throw statusError(r, `reading slot ${slot}'s waveform`);
    return r.body.slice(0, OUTLINE_BYTES);
}

// the whole library: DIR in groups of 8, then OUTLINE for each used slot. onProgress({ done, total }).
// -> { entries: [entry] (index 0 is slot 1), outlines: { [slot]: Uint8Array } }
export async function readCatalog(link, onProgress = () => {}, opt = {}) {
    const entries = [];
    let total = SLOTS / DIR_GROUP, done = 0;
    for (let first = 1; first <= SLOTS; first += DIR_GROUP) {
        if (stopped(opt.signal)) throw new LibError('Stopped.', 'cancel');
        entries.push(...await readEntries(link, first, DIR_GROUP, opt));
        onProgress({ done: ++done, total });
    }
    const used = entries.filter(e => e.used);
    total += used.length;
    const outlines = {};
    for (const e of used) {
        if (stopped(opt.signal)) throw new LibError('Stopped.', 'cancel');
        outlines[e.slot] = await readOutline(link, e.slot, opt);
        onProgress({ done: ++done, total });
    }
    return { entries, outlines };
}

// ---- changes ----

// a change: sent once per try (a lost answer may mean it was done: `done(state)` reads whether it was); busy is
// asked again for busyWait; then the loader followed to its end. -> the state at the end
async function change(link, cmd, body, what, done, onState, opt = {}) {
    const o = defaults(opt), end = o.now() + o.busyWait;
    for (let attempt = 0; attempt < o.tries;) {
        let r = null;
        try {
            r = await talk(link, cmd, body, what, { ...opt, tries: 1 });
        } catch (e) {
            if (e.code !== 'silent') throw e;
        }
        if (!r) {                                   // no answer: was it done?
            const s = await settle(link, onState, opt);
            if (await done(s))
                return s;
            attempt++;
            continue;
        }
        if (r.status === ST.BUSY && o.now() < end) {
            await o.sleep(o.poll || 50);
            continue;
        }
        if (r.status === ST.OK) {
            const s = await settle(link, onState, opt);
            if (s.step === STEP.FAILED)
                throw new LibError(`${what[0].toUpperCase() + what.slice(1)} did not finish: the Digitone says it failed. ` +
                    'Press Load on this page to load the library again.', 'failed', { state: s });
            return s;
        }
        if (attempt > 0 || r.status === ST.NONE) {  // a repeat after a lost answer is refused when the first was done
            const s = await settle(link, onState, opt);
            if (await done(s))
                return s;
        }
        throw statusError(r, what);
    }
    throw silent(what);
}

const entryNow = async (link, slot, opt) => (await readEntries(link, slot, 1, opt))[0];

export async function remove(link, slot, opt = {}) {
    return change(link, CMD.REMOVE, [slot], `removing slot ${slot}`,
        async () => !(await entryNow(link, slot, opt)).used, opt.onState, opt);
}

export async function rename(link, slot, name, opt = {}) {
    const want = cleanName(name);
    return change(link, CMD.RENAME, [slot, ...nameBytes(want)], `renaming slot ${slot}`,
        async () => (await entryNow(link, slot, opt)).name === want, opt.onState, opt);
}

// before: the two entries as they were (to tell whether a lost answer's swap was done)
export async function swap(link, a, b, opt = {}) {
    const [ea, eb] = [await entryNow(link, a, opt), await entryNow(link, b, opt)];
    const same = (x, y) => x.used === y.used && (!x.used || (x.offset === y.offset && x.sum === y.sum && x.name === y.name));
    return change(link, CMD.SWAP, [a, b], `swapping slots ${a} and ${b}`,
        async () => same(await entryNow(link, a, opt), eb) && same(await entryNow(link, b, opt), ea), opt.onState, opt);
}

// a sample's data to another offset; onProgress({ phase: 'move', done, total, step }) while it runs
export async function move(link, slot, offset, onProgress = () => {}, opt = {}) {
    const s = await change(link, CMD.MOVE, [slot, ...be32(offset)], `moving slot ${slot}`,
        async () => (await entryNow(link, slot, opt)).offset === offset,
        st => onProgress({ phase: 'move', done: st.done, total: st.total, step: st.step }), opt);
    const e = await entryNow(link, slot, opt);
    if (!e.used || e.offset !== offset)
        throw new LibError(`Slot ${slot} did not move. Read the library again and try once more.`, 'failed', { state: s });
    return s;
}

export async function clearAll(link, opt = {}) {
    return change(link, CMD.CLEAR, [0x43, 0x4C, 0x52], 'emptying the library',
        async s => s.seq > 0 && (await readEntries(link, 1, DIR_GROUP, opt)).every(e => !e.used), opt.onState, opt);
}

// the full load now (after "held" or "failed"); onProgress({ phase: 'load', done, total, step }). -> the state
export async function loadNow(link, onProgress = () => {}, opt = {}) {
    let began = false;
    const s = await change(link, CMD.LOAD, [1], 'loading the library',
        async st => began || st.step === STEP.DONE,
        st => { if (st.busy) began = true; onProgress({ phase: 'load', done: st.done, total: st.total, step: st.step }); }, opt)
        .catch(e => { if (e.code === 'failed') return e.state; throw e; });
    return s;
}

// a stale put (a page closed while sending) closed; harmless when none is open
export async function abort(link, opt = {}) {
    const r = await talk(link, CMD.ABORT, [], 'cancelling the send', opt);
    return r.state;
}

// ---- a put ----

function pieceBody(frames, wordOffset) {
    const n = Math.min(PIECE_WORDS, frames.length - wordOffset), b = new Uint8Array(4 + 2 * n);
    put32(b, 0, wordOffset);
    for (let i = 0; i < n; i++) {
        const w = frames[wordOffset + i] & 0xFFFF;
        b[4 + 2 * i] = w >> 8;
        b[5 + 2 * i] = w & 255;
    }
    return b;
}

// a prepared sample into a slot at prepared.offset (or opt.offset): PUT, the WRITEs one at a time (each answered with
// "writing", then STATUS asked with no timer in between until it clears), END, then the loader followed to done or
// failed. onProgress({ phase: 'send' | 'load', done, total, step }). opt.signal: a Cancel before END sends ABORT
// (the slot is left empty). A damaged arrival (sum wrong) is sent once more from the start.
// -> { entry (as the unit holds it now), state }
export async function putSample(link, slot, prepared, onProgress = () => {}, opt = {}) {
    const o = defaults(opt);
    const offset = prepared.offset !== undefined ? prepared.offset : opt.offset;
    if (offset === undefined)
        throw new LibError('No place was chosen for this sample.', 'room');
    const entry = { offset, frames: prepared.frames.length, rateBits: prepared.rateBits, sum: prepared.sum,
                    name: prepared.name, hz: prepared.hz };
    for (let round = 0; ; round++) {
        const r = await putOnce(link, slot, prepared, entry, onProgress, o, opt);
        if (r !== 'again')
            return r;
        if (round >= 1)
            throw new LibError('The sound arrived damaged twice. Check the USB cable and send it again.', 'damaged');
    }
}

async function cancelPut(link, o, opt) {
    try {
        await talk(link, CMD.ABORT, [], 'cancelling the send', opt);
        await settle(link, () => {}, opt);
    } catch (e) {
        /* the slot is empty either way once the unit sees the ABORT; a later connect closes a put left open */
    }
}

async function putOnce(link, slot, prepared, entry, onProgress, o, opt) {
    const total = entry.frames * 2, frames = prepared.frames;
    const cancelled = () => new LibError('Cancelled. The slot is empty.', 'cancel');
    let s = await settle(link, () => {}, opt);
    if (s.putOpen)                                  // a put left open by a page that went away
        await cancelPut(link, o, opt);
    if (stopped(o.signal))
        throw new LibError('Cancelled before anything was sent. The slot is as it was.', 'cancel');
    // PUT: a repeat after a lost answer finds our put open and is answered "busy": that put is ours
    const body = Uint8Array.from([slot, ...buildEntry(entry), ...prepared.outline]);
    let r = await talkBusy(link, CMD.PUT, body, `opening slot ${slot}`, opt);
    if (r.status === ST.BUSY && r.state && r.state.putOpen && r.state.received === 0)
        r = { ...r, status: ST.OK };
    if (r.status === ST.ROOM)
        throw new LibError(`The Digitone refused the place chosen for slot ${slot}: ${STATUS_TEXT[ST.ROOM]}. Read the library ` +
            'again (Connect) and send it once more.', 'room', { status: r.status });
    if (r.status !== ST.OK)
        throw statusError(r, `opening slot ${slot}`);
    s = r.state;
    onProgress({ phase: 'send', done: 0, total });
    // the pieces
    let ends = 0;
    for (;;) {
        let received = s.received, stuck = 0, errors = 0;
        while (received < total) {
            if (stopped(o.signal)) {
                await cancelPut(link, o, opt);
                throw cancelled();
            }
            const at = received >> 1, msgBody = pieceBody(frames, at);
            r = await talk(link, CMD.WRITE, msgBody, `sending slot ${slot}`, opt);
            const t = o.now();
            let resent = 0;
            // no timer here: the question's own round trip paces the asking (a hidden tab's timers are slowed)
            while (r.state && (r.state.writing || r.status === ST.BUSY) && o.now() - t < o.writeWait) {
                const again = r.status === ST.BUSY && !r.state.writing;
                if (again && ++resent > 50)
                    break;
                r = again ? await talk(link, CMD.WRITE, msgBody, `sending slot ${slot}`, opt)
                          : await talk(link, CMD.STATUS, [], 'status', opt);
            }
            if (!r.state || r.state.short)
                throw new LibError('The Digitone\'s answer was too short.', 'status');
            if (r.state.writing || r.status === ST.BUSY)
                throw new LibError(`The Digitone did not finish writing to its +Drive. Switch it off and on, then send slot ${slot} again.`, 'stuck');
            if (!r.state.putOpen)
                throw new LibError(`The Digitone closed the send of slot ${slot}. Send it again.`, 'failed');
            if (r.status !== ST.OK && r.status !== ST.ORDER)    // out of order: the state says where it is
                throw statusError(r, `sending slot ${slot}`);
            if (r.state.received > received) {
                received = r.state.received;
                stuck = 0;
            } else if (r.state.drive !== 0 && ++errors <= 3) {
                // the +Drive refused this piece: the same piece again
            } else if (++stuck > 3) {
                throw new LibError(r.state.drive !== 0
                    ? `The +Drive refused to write (error ${r.state.drive}). Switch the Digitone off and on and send slot ${slot} again.`
                    : `The Digitone did not take the sound of slot ${slot}. Send it again.`, r.state.drive ? 'drive' : 'stuck');
            } else {
                received = r.state.received;
            }
            onProgress({ phase: 'send', done: received, total });
        }
        if (stopped(o.signal)) {
            await cancelPut(link, o, opt);
            throw cancelled();
        }
        // END: closes the put; a repeat after a lost answer finds no put open (the first was taken)
        r = await talk(link, CMD.END, [], `finishing slot ${slot}`, opt);
        if (r.status === ST.SUM) {
            await cancelPut(link, o, opt);
            return 'again';
        }
        if (r.status === ST.ORDER && r.state && r.state.putOpen && ++ends <= 3) {   // bytes missing: send them
            s = r.state;
            continue;
        }
        if (r.status === ST.DRIVE) {
            await cancelPut(link, o, opt);
            throw new LibError(`The +Drive refused to save slot ${slot}. Switch the Digitone off and on and send it again.`, 'drive');
        }
        if (r.status !== ST.OK && !(r.state && !r.state.putOpen))
            throw statusError(r, `finishing slot ${slot}`);
        break;
    }
    // the unit saves, loads and checks it
    s = await settle(link, st => onProgress({ phase: 'load', done: st.done, total: st.total, step: st.step }), opt);
    const got = (await readEntries(link, slot, 1, opt))[0];
    if (s.step === STEP.FAILED || s.failed.includes(slot))
        throw new LibError(`Slot ${slot} was saved but failed its check in the sound engine. Send it again.`, 'failed',
            { state: s, entry: got });
    if (!got.used || got.offset !== entry.offset || got.frames !== entry.frames || got.sum !== entry.sum)
        throw new LibError(`Slot ${slot} does not hold what was sent. Read the library again and send it once more.`, 'failed',
            { state: s, entry: got });
    onProgress({ phase: 'load', done: 1, total: 1, step: s.step });
    return { entry: got, state: s };
}

// a sample into a slot with the room made first: the plan computed from `entries` (the catalog as read), moves run
// (onProgress({ phase: 'move', index, count, slot, done, total })), then the put. A replace of a used slot whose
// sample has to make way removes it first. -> { entry, state, moved }
export async function placeSample(link, entries, slot, prepared, onProgress = () => {}, opt = {}) {
    const lo = POOL_START, hi = POOL_START + (opt.poolBytes || POOL_DATA);
    const others = extentsOf(entries, [slot]);
    const plan = planPlace(others, prepared.bytes, lo, hi);
    if (!plan.ok)
        throw new LibError(`Not enough room: this sample needs ${mb(plan.need)} MB and ${mb(Math.max(0, plan.free))} MB are free. ` +
            'Remove a sample or shorten this one.', 'room', { plan });
    const bad = checkPlan(others, plan, prepared.bytes, lo, hi);
    if (bad)
        throw new LibError(`The page could not plan the room (${bad}).`, 'room');
    const old = entries.find(e => e && e.slot === slot);
    if (plan.moves.length && old && old.used)
        await remove(link, slot, opt);
    for (let i = 0; i < plan.moves.length; i++) {
        if (stopped(opt.signal))
            throw new LibError('Cancelled while making room. The samples moved so far stay where they are now.', 'cancel');
        const m = plan.moves[i];
        onProgress({ phase: 'move', index: i, count: plan.moves.length, slot: m.slot, done: 0, total: m.bytes });
        await move(link, m.slot, m.to, p => onProgress({ phase: 'move', index: i, count: plan.moves.length, slot: m.slot,
                                                         done: p.done, total: p.total }), opt);
        const e = entries.find(x => x && x.slot === m.slot);
        if (e) e.offset = m.to;
    }
    const r = await putSample(link, slot, { ...prepared, offset: plan.offset }, onProgress, opt);
    return { ...r, moved: plan.moves.length };
}

export const mb = bytes => (bytes / 1e6).toFixed(bytes < 1e7 ? 2 : 1);
export const minutesAt48k = bytes => bytes / 2 / 48000 / 60;
