// SPDX-License-Identifier: GPL-2.0-or-later
// drivelib.js - the +Drive library's protocol and model (dn2-cfw notes/SMP16, section 7), with no DOM in it: the page
// (drive.js), its stand-in unit (drivefake.js) and the Node tests (test_drivelib.mjs, test_drive_unit.mjs) use it.
//
// Version 10: the +Drive holds up to 16,255 samples in up to 511 folders, the loaded project 1,016 slots (banks A to H,
// n = bank * 128 + slot, slot 1..127) that name library samples. Version 11 (0.7, dn2-cfw notes/MSM1 section 11): multi-samples
// too, for the MULTI machine: entries of kind 2, made by msmsfz.js, and 127 slots for them, bank M (n = 1024 + slot). A
// Digitone with version 10 is served as well, without them. USB SysEx, bodies 7-bit packed, numbers big-endian; the
// words of WRITE high byte first, those of READ low byte first. A Port keeps one message in flight whoever asks, so an
// upload, the page's looking around and its once-a-second STATUS run side by side.
import { LibError, message, pack7, unpack7, HEADER, SECTOR, extentOf, rateBits, bitsRate, sumOf, outlineOf, prepareAudio,
         outlineColumns, NAME_CHARS } from './smplib.js';
import { ask } from './smpimage.js';
import { readPack, aboutPlace, readAbout } from './msmsfz.js';

export { LibError, message, pack7, unpack7, HEADER, extentOf, sumOf, outlineOf, outlineColumns, rateBits };

export const VERSION = 11, WITHOUT_MULTI = 10;
export const CMD = { HELLO: 1, WRITE: 3, STATUS: 5, CLEAR: 6, LOAD: 13, OUTLINE: 17, PUT: 18, END: 19, ABORT: 20, REMOVE: 21,
                     RENAME: 22, LIB: 32, FOLDERS: 33, SLOTS: 34, SLOT: 35, ASSIGN: 36, SWAP: 37, FILE: 38, MKDIR: 39,
                     RENDIR: 40, RMDIR: 41, MVDIR: 42, READ: 43 };
export const ST = { OK: 0, BAD: 1, ORDER: 2, SUM: 3, DRIVE: 4, BUSY: 5, ROOM: 6, NONE: 7, NOTEMPTY: 8, FULL: 9 };
export const FLAG = { PUT: 1, WRITING: 2, BUSY: 4, HELD: 8, DRIVE: 16, UNREAD: 32 };
export const STEP = { IDLE: 0, WAIT_DSP: 1, LOADING: 2, CHECKING: 3, DIRECTORY: 4, SAVING: 5 };
export const SLOT = { EMPTY: 0, WAITING: 1, LOADING: 2, LOADED: 3, BAD: 4, MISSING: 5, NOROOM: 6 };
export const STATE_BYTES = 68, OUTLINE_BYTES = 256, NAME_BYTES = 24, RECORD_NAME = 16, ENTRY_BYTES = 60, PUT_BYTES = 306, FOLDER_BYTES = 28;
export const BANKS = 8, BANK_SLOTS = 127, SLOTS = 1024, SLOTS_REAL = BANKS * BANK_SLOTS, FOLDERS = 512, NUM_MAX = 16255;
export const MULTI_BANK = 8, ALL_SLOTS = 1152, SAMPLE = 1, MULTI = 2;        // kinds: 1 a sample, 2 a multi-sample
export const LIB_GROUP = 14, ASSIGN_GROUP = 64, NUMBER_GROUP = 128, PIECE_WORDS = 6144, READ_WORDS = 384;
export const SOUND_BYTES = 0x19000000 - 0x10000, MIN_FRAMES = 4, UNTRIMMED = 4800, MAX_FRAMES = SOUND_BYTES / 2, PLACE = 16 * SECTOR;

// ---- bytes ----
const u16 = (b, o) => (b[o] << 8) | b[o + 1];
const u32 = (b, o) => ((b[o] << 24) | (b[o + 1] << 16) | (b[o + 2] << 8) | b[o + 3]) >>> 0;
const put16 = (b, o, x) => { b[o] = (x >> 8) & 255; b[o + 1] = x & 255; };
const put32 = (b, o, x) => { b[o] = (x >>> 24) & 255; b[o + 1] = (x >>> 16) & 255; b[o + 2] = (x >>> 8) & 255; b[o + 3] = x & 255; };
const words16 = (...xs) => { const b = new Uint8Array(2 * xs.length); xs.forEach((x, i) => put16(b, 2 * i, x)); return b; };
const join = (...parts) => { const out = new Uint8Array(parts.reduce((a, p) => a + p.length, 0)); let at = 0; for (const p of parts) { out.set(p, at); at += p.length; } return out; };
const text = b => { let s = ''; for (const x of b) { if (!x) break; s += String.fromCharCode(x); } return s; };

// ---- names ----

// text -> the characters the Digitone shows: capitals, digits, space and + - _ #, at most 24; accents dropped
export const cleanName = (t, max = NAME_BYTES) => String(t || '').normalize('NFKD').toUpperCase().replace(NAME_CHARS, '').slice(0, max);
const tidy = t => cleanName(cleanName(t, 400).replace(/ +/g, ' ').trim()).trim();

// a file's or a folder's name -> a name on the +Drive
export const nameFromFile = f => tidy(String(f || '').replace(/^.*[\\/]/, '').replace(/\.[^.]*$/, '').replace(/[.,;:]+/g, ' ')) || 'SAMPLE';
export const nameFromFolder = f => tidy(String(f || '').replace(/[.,;:]+/g, ' ')) || 'FOLDER';

export function uniqueName(name, taken) {
    const set = taken instanceof Set ? taken : new Set(taken), n = cleanName(name).trim() || 'SAMPLE';
    if (!set.has(n))
        return n;
    for (let k = 2; ; k++) {
        const c = `${n.slice(0, NAME_BYTES - ` ${k}`.length).trim()} ${k}`;
        if (!set.has(c))
            return c;
    }
}

export function nameBytes(name, max = NAME_BYTES) {
    const b = new Uint8Array(max);
    [...String(name)].slice(0, max).forEach((c, i) => { b[i] = c.charCodeAt(0) & 127; });
    return b;
}

// ---- a sample's id: CRC-32 (zlib's) of its words, low byte first ----
const CRC = Uint32Array.from({ length: 256 }, (_, n) => { for (let k = 0; k < 8; k++) n = n & 1 ? 0xEDB88320 ^ (n >>> 1) : n >>> 1; return n >>> 0; });

// frames, or one more piece of them after `id` (0 at the start)
export function idOf(frames, id = 0) {
    let c = ~id;
    for (let i = 0; i < frames.length; i++) {
        c = CRC[(c ^ frames[i]) & 255] ^ (c >>> 8);
        c = CRC[(c ^ (frames[i] >> 8)) & 255] ^ (c >>> 8);
    }
    return ~c >>> 0;
}

// ---- slots ----
export const slotIndex = (bank, slot) => bank * 128 + slot;
export const bankOf = n => n >> 7;
export const slotOk = n => Number.isInteger(n) && n >= 1 && n < ALL_SLOTS && (n & 127) !== 0;
export const slotName = n => `${'ABCDEFGHM'[n >> 7]}${String(n & 127).padStart(3, '0')}`;
export const slotKind = n => (n >= SLOTS ? MULTI : SAMPLE);     // what a slot holds

// ---- messages and answers ----
const NO_STATE = new Set([CMD.LIB, CMD.FOLDERS, CMD.SLOTS, CMD.SLOT, CMD.OUTLINE, CMD.READ]);

export function parseMessage(bytes) {
    const b = bytes instanceof Uint8Array ? bytes : Uint8Array.from(bytes);
    if (b.length < 7 || b[b.length - 1] !== 0xF7 || HEADER.some((x, i) => b[i] !== x) || (b[5] & 0x40))
        return null;
    return { cmd: b[5], body: unpack7(b.subarray(6, b.length - 1)) };
}

export function answer(cmd, status, body = new Uint8Array(0)) {
    return Uint8Array.from([...HEADER, cmd | 0x40, status, ...pack7(body), 0xF7]);
}

// -> { cmd, status, body, state? }. A command that only reads has no state in its answer, except when it was refused
// because the library is not read yet (busy) or the +Drive did not answer
export function parseAnswer(bytes) {
    const b = bytes instanceof Uint8Array ? bytes : Uint8Array.from(bytes || []);
    if (b.length < 8 || b[b.length - 1] !== 0xF7 || HEADER.some((x, i) => b[i] !== x) || !(b[5] & 0x40))
        return null;
    const r = { cmd: b[5] & 0x3F, status: b[6], body: unpack7(b.subarray(7, b.length - 1)) };
    if (r.body.length && (!NO_STATE.has(r.cmd) || (r.status !== ST.OK && r.body.length === STATE_BYTES)))
        r.state = parseState(r.body);
    return r;
}

export function parseState(b) {
    if (b.length < STATE_BYTES || (b[0] !== VERSION && b[0] !== WITHOUT_MULTI))
        return { version: b[0], short: true };
    const f = b[1];
    return { version: b[0], multi: b[0] >= VERSION, flags: f, putOpen: !!(f & FLAG.PUT), writing: !!(f & FLAG.WRITING), busy: !!(f & FLAG.BUSY),
             held: !!(f & FLAG.HELD), driveError: !!(f & FLAG.DRIVE), unread: !!(f & FLAG.UNREAD), step: b[2],
             drive: (b[3] << 24) >> 24, revLib: u32(b, 4), revSlots: u32(b, 8), freeBytes: u32(b, 12) * SECTOR,
             totalBytes: u32(b, 16) * SECTOR, samples: u16(b, 20), folders: u16(b, 22), received: u32(b, 24), done: u32(b, 28),
             total: u32(b, 32), soundUsed: u32(b, 36), soundTotal: u32(b, 40), projectSlot: (u16(b, 44) << 16) >> 16,
             slotsUsed: u16(b, 46), projectName: text(b.subarray(48, 64)).trim(), generation: u32(b, 64) };
}

export function buildState(s) {
    const b = new Uint8Array(STATE_BYTES);
    b[0] = s.version || VERSION; b[1] = s.flags || 0; b[2] = s.step || 0; b[3] = (s.drive || 0) & 255;
    put32(b, 4, s.revLib || 0); put32(b, 8, s.revSlots || 0);
    put32(b, 12, (s.freeBytes || 0) / SECTOR); put32(b, 16, (s.totalBytes || 0) / SECTOR);
    put16(b, 20, s.samples || 0); put16(b, 22, s.folders || 0);
    put32(b, 24, s.received || 0); put32(b, 28, s.done || 0); put32(b, 32, s.total || 0);
    put32(b, 36, s.soundUsed || 0); put32(b, 40, s.soundTotal || 0);
    put16(b, 44, s.projectSlot === undefined ? -1 : s.projectSlot); put16(b, 46, s.slotsUsed || 0);
    b.set(nameBytes(s.projectName || '', 16), 48);
    put32(b, 64, s.generation || 0);
    return b;
}

// one sample of LIB's answer, 60 bytes; id 0: not known yet (one of 0.6's, until the Digitone has loaded it once)
export function parseEntry(b) {
    const frames = u32(b, 10), rb = u32(b, 14), hz = u32(b, 46);
    return { number: u16(b, 0), kind: u16(b, 2), folder: u16(b, 4), sector: u32(b, 6), frames, rateBits: rb, sum: u32(b, 18),
             name: text(b.subarray(22, 46)), hz: hz || Math.round(bitsRate(rb) * 48000), birth: u32(b, 50), beats: u16(b, 54), id: u32(b, 56) };
}
export function buildEntry(e) {
    const b = new Uint8Array(ENTRY_BYTES);
    put16(b, 0, e.number); put16(b, 2, e.kind); put16(b, 4, e.folder); put32(b, 6, e.sector); put32(b, 10, e.frames);
    put32(b, 14, e.rateBits); put32(b, 18, e.sum); b.set(nameBytes(e.name), 22); put32(b, 46, e.hz); put32(b, 50, e.birth);
    put16(b, 54, e.beats || 0); put32(b, 56, e.id || 0);
    return b;
}
// SLOT's answer: the slot's own record (what it named, kept when the sample is gone) and its state. mark: the sample's id
// (isId), or its sum
export const parseRecord = b => ({ number: u16(b, 0), used: !!(u16(b, 2) & 1), isId: !!(u16(b, 2) & 2), mark: u32(b, 4), frames: u32(b, 8), hz: u32(b, 12),
                                   name: text(b.subarray(16, 32)), state: b[32] });
export function buildRecord(r, state) {
    const b = new Uint8Array(33);
    if (r) { put16(b, 0, r.number); put16(b, 2, r.isId ? 3 : 1); put32(b, 4, r.mark); put32(b, 8, r.frames); put32(b, 12, r.hz); b.set(nameBytes(r.name, 16), 16); }
    b[32] = state;
    return b;
}

// ---- what went wrong, in words ----
const SENTENCE = {
    [ST.BAD]: 'the Digitone did not accept it. Reload the page and try again.',
    [ST.ORDER]: 'a part arrived out of order. Try again.',
    [ST.SUM]: 'the sound arrived damaged. Try again.',
    [ST.DRIVE]: 'the +Drive did not answer as it should. Switch the Digitone off and on, then try again.',
    [ST.BUSY]: 'the Digitone is busy. Try again in a moment.',
    [ST.ROOM]: 'there is not enough room.',
    [ST.NONE]: 'it is not on the +Drive any more.',
    [ST.NOTEMPTY]: 'the folder is not empty.',
    [ST.FULL]: 'no more fit: the +Drive holds up to 16,255 samples and multi-samples and 511 folders.',
};
// STATUS's +Drive result when the list that the firmwares share has lost its first sector, or is one Digiwerk does not know, and samples of others are in it:
// Digiwerk then writes nothing at all (sample-store-dn2/shared.c)
export const LOCKED = -20;
const LOCKED_SAYS = 'the +Drive\'s list of samples cannot be read, and other firmwares may have samples there, so Digiwerk saves nothing. Switching off and on does not help. ' +
    'Do not send samples with another firmware either: it may start an empty list over this one. A newer Digiwerk, or a firmware that repairs the list, can help.';
// the +Drive refused: `says`, unless it is that
export const driveSays = (s, says) => (s && s.drive === LOCKED ? LOCKED_SAYS : says);

const cap = s => s[0].toUpperCase() + s.slice(1);
const refused = (r, what, sentence) => new LibError(`${cap(what)}: ${driveSays(r.state, sentence || SENTENCE[r.status] || `the Digitone answered ${r.status}.`)}`,
    'status', { status: r.status, state: r.state });
const silent = what => new LibError(`The Digitone did not answer (${what}). Check the USB cable, close Elektron Transfer, then press ` +
    'Connect again.', 'silent');

// ---- the port: one message in flight ----

// a hidden page's timers run once a second or less: it does not pause, the question's own round trip paces it
const pause = ms => (typeof document !== 'undefined' && document.hidden) ? Promise.resolve() : new Promise(r => setTimeout(r, ms));

export class Port {
    // link: { send(bytes), receive(ms) -> bytes or null }; opt: { wait, tries, now, sleep, poll, busyWait, writeWait, foreignMs }
    constructor(link, opt = {}) {
        this.link = link;
        this.o = { wait: 3000, tries: 3, now: () => Date.now(), sleep: pause, poll: 60, busyWait: 30000, writeWait: 30000, ...opt };
        this.tail = Promise.resolve();
        this.unsure = null;         // a command asked more than once: a late answer to it may still come
        this.closed = false;
        this.waiting = 0;
        this.onState = null;        // every state that arrives, whoever asked
    }

    close() { this.closed = true; }

    // one question and its answer, in turn; a lost one is asked again (o.tries). Throws 'silent'
    ask(cmd, body = [], what = 'a question', opt = {}) {
        this.waiting++;
        const run = this.tail.then(() => this.exchange(cmd, body, what, opt)).finally(() => { this.waiting--; });
        this.tail = run.catch(() => {});
        return run;
    }

    async exchange(cmd, body, what, opt) {
        if (this.closed)
            throw silent(what);
        // answers do not name what they answer (a waveform does not say whose it is). They come in order, though: once
        // another command has been answered, no late one is on its way
        if (this.unsure === cmd)
            await this.once(cmd === CMD.STATUS ? CMD.HELLO : CMD.STATUS, [], what, {});
        const r = await this.once(cmd, body, what, opt);
        if (r.state && !r.state.short && this.onState)
            this.onState(r.state);
        return r;
    }

    async once(cmd, body, what, opt) {
        let sent = 0;
        // (closed while it waited: not once more. The Digitone may be connected again by now, with another project loaded. And one try is one message, also
        // when the answer was lost in a dump of the Digitone's own)
        const link = { send: b => { if (this.closed || (sent && opt.tries === 1)) throw silent(what); sent++; this.link.send(b); }, receive: ms => this.link.receive(ms) };
        try {
            const r = await ask(link, message(cmd, body), what, { wait: opt.wait || this.o.wait, tries: opt.tries || this.o.tries,
                now: this.o.now, parse: parseAnswer, foreignMs: opt.foreignMs || this.o.foreignMs });
            this.unsure = sent > 1 ? cmd : null;
            return r;
        } catch (e) {
            this.unsure = cmd;
            throw silent(what);
        }
    }
}

// asked again while the answer is "busy", for busyWait
async function askBusy(port, cmd, body, what, opt = {}) {
    const end = port.o.now() + port.o.busyWait;
    for (;;) {
        const r = await port.ask(cmd, body, what, opt);
        if (r.status !== ST.BUSY || port.o.now() >= end)
            return r;
        if (stopped(opt.signal))
            throw cancelled();
        await port.o.sleep(port.o.poll);
    }
}
const stopped = signal => !!(signal && signal.aborted);
const cancelled = (t = 'Cancelled.') => new LibError(t, 'cancel');

// ---- the state ----

// HELLO -> the state. Throws 'release06' (0.6's page is another one), 'old', 'newer', 'silent'
export async function hello(port, opt = {}) {
    const r = await port.ask(CMD.HELLO, [], 'hello', opt), v = r.body[0];
    if (v === 8)
        throw new LibError('This Digitone runs Digiwerk 0.6, with 64 slots. It has a page of its own.', 'release06', { version: v });
    if (v === 9)
        throw new LibError('This Digitone runs a Digiwerk test build that this page cannot talk to (version 9).', 'old', { version: v });
    if (v < WITHOUT_MULTI || v === undefined)
        throw new LibError(`This Digitone runs an older Digiwerk test build (version ${v || 'unknown'}). This page needs Digiwerk 0.7.`,
            'old', { version: v });
    if (v > VERSION)
        throw new LibError(`This Digitone runs a newer Digiwerk than this page knows (version ${v}). Reload the page. If this stays, ` +
            'the page has not been updated yet.', 'newer', { version: v });
    if (!r.state || r.state.short)
        throw new LibError('This Digitone runs an earlier test build of this version. Send it the current one.', 'old', { version: v });
    return r.state;
}

export async function status(port, opt = {}) {
    const r = await port.ask(CMD.STATUS, [], 'its state', opt);
    if (!r.state || r.state.short)
        throw refused(r, 'reading its state');
    return r.state;
}

// after power-on, until the Digitone has read its library -> the state
export async function untilRead(port, onState = () => {}, opt = {}) {
    for (;;) {
        const s = await status(port);
        onState(s);
        if (!s.unread)
            return s;
        if (s.driveError)
            throw new LibError(cap(driveSays(s, 'the Digitone could not read its +Drive when it was switched on. Switch it off and on, then connect again.')),
                'drive', { state: s });
        if (stopped(opt.signal))
            throw cancelled();
        await port.o.sleep(250);
    }
}

// until the Digitone has nothing left to save or load (the tests; the page only watches) -> the state
export async function untilIdle(port, onState = () => {}, opt = {}) {
    const end = port.o.now() + (opt.limit || 600000);
    for (;;) {
        const s = await status(port);
        onState(s);
        if (!s.busy && !s.writing)
            return s;
        if (port.o.now() > end)
            throw new LibError('The Digitone has been busy for a long time. Switch it off and on, then connect again.', 'stuck', { state: s });
        await port.o.sleep(port.o.poll);
    }
}

// ---- reading ----
const reads = async (port, cmd, body, what, least) => {
    const r = await askBusy(port, cmd, body, what);
    if (r.status !== ST.OK || r.body.length < least)
        throw refused(r, what);
    return r.body;
};
// the same for an answer that says what it is about: asked again when that is not what was asked
async function readsOf(port, cmd, body, what, least, isIt) {
    for (let t = 0; t < port.o.tries; t++) {
        const b = await reads(port, cmd, body, what, least);
        if (isIt(b))
            return b;
    }
    throw new LibError(`${cap(what)}: the Digitone kept answering something else. Connect again.`, 'mixed');
}

export async function readFolders(port) {
    const out = new Map();
    for (let first = 1; first;) {
        const b = await reads(port, CMD.FOLDERS, words16(first), 'reading the folders', 3);
        for (let i = 0, at = 3; i < b[2]; i++, at += FOLDER_BYTES)
            out.set(u16(b, at), { number: u16(b, at), parent: u16(b, at + 2), name: text(b.subarray(at + 4, at + 28)) });
        const next = u16(b, 0);
        first = next > first ? next : 0;
    }
    return out;
}

async function readGroup(port, first, count) {
    const b = await reads(port, CMD.LIB, [first >> 8, first & 255, count], 'reading the samples', 3), entries = [];
    for (let i = 0, at = 3; i < b[2]; i++, at += ENTRY_BYTES)
        entries.push(parseEntry(b.subarray(at, at + ENTRY_BYTES)));
    return { entries, next: u16(b, 0) };
}

// a sample by its number, or null
export async function readSample(port, number) {
    const { entries } = await readGroup(port, number, 1);
    return entries.length && entries[0].number === number ? entries[0] : null;
}

// the whole library; read again when it changed meanwhile. onProgress({ done, total, samples, folders }): what is there so far.
// -> { samples: Map, folders: Map, revLib, state }
export async function readLibrary(port, onProgress = () => {}, opt = {}) {
    for (let round = 0; ; round++) {
        const s = await untilRead(port), folders = await readFolders(port), samples = new Map();
        for (let first = 1; first;) {
            if (stopped(opt.signal))
                throw cancelled();
            const { entries, next } = await readGroup(port, first, LIB_GROUP);
            for (const e of entries)
                samples.set(e.number, e);
            onProgress({ done: samples.size, total: Math.max(s.samples, samples.size), samples, folders });
            first = next > first ? next : 0;
        }
        const after = await status(port);
        if (after.revLib === s.revLib || round >= 1)
            return { samples, folders, revLib: s.revLib, state: after };
    }
}

// the project's slots, a bank a message; a slot whose sample is gone is asked for its record, which has its name.
// -> { slots: [1152] of { n, number, state, used, record? }, revSlots, generation, state }. known: the last result, whose
// records are kept while the project and the revision are the same
export async function readSlots(port, known = null) {
    for (let round = 0; ; round++) {
        const s = await status(port), slots = [], same = known && known.revSlots === s.revSlots && known.generation === s.generation;
        for (let bank = 0; bank <= MULTI_BANK; bank++) {
            const first = bank * 128;
            if (bank === MULTI_BANK && !s.multi) {                      // a version without them
                for (let i = 0; i < 128; i++) slots.push({ n: first + i, number: 0, state: 0, used: false });
                continue;
            }
            const b = await readsOf(port, CMD.SLOTS, [first >> 8, first & 255, 128], 'reading the slots', 514, x => u16(x, 0) === first);
            for (let i = 0; i < 128; i++)
                slots.push({ n: first + i, number: u16(b, 2 + 4 * i), state: b[4 * i + 4], used: !!b[4 * i + 5] && i > 0 });
        }
        for (const x of slots)
            if (x.used && !x.number)
                x.record = same && known.slots[x.n].record || await readSlot(port, x.n);
        const after = await status(port);
        if ((after.revSlots === s.revSlots && after.generation === s.generation) || round >= 1)
            return { slots, revSlots: s.revSlots, generation: s.generation, state: after };
    }
}

// a multi-sample's zones, from its head on the +Drive (msmsfz.js, readPack) -> [zone], or null when it makes no sense
export async function readZones(port, entry, onProgress = () => {}, opt = {}) {
    const w = await readFrames(port, entry, onProgress, { ...opt, most: 32 + 16 * Math.max(1, Math.min(512, entry.hz)) }), head = readPack(new Uint8Array(w.buffer), true);
    return head && head.zones;
}

// the same with what its pack says of its sounds (msmsfz.js, readAbout), for a change of it -> { zones, about: [{ name, hz, root }] or null }, or null
export async function readHead(port, entry, onProgress = () => {}, opt = {}) {
    const w = await readFrames(port, entry, onProgress, { ...opt, most: 32 + 16 * Math.max(1, Math.min(512, entry.hz)) }), b = new Uint8Array(w.buffer), head = readPack(b, true);
    if (!head)
        return null;
    const at = aboutPlace(b);
    if (!at || at[0] + at[1] > 2 * entry.frames)
        return { zones: head.zones, about: null };
    const t = await readFrames(port, entry, onProgress, { ...opt, from: at[0] / 2, most: Math.ceil(at[1] / 2) });
    return { zones: head.zones, about: readAbout(new Uint8Array(t.buffer).subarray(0, at[1]), head.zones.length) };
}

export const readSlot = async (port, n) => parseRecord(await reads(port, CMD.SLOT, words16(n), `reading slot ${slotName(n)}`, 33));

export const readOutline = async (port, number) =>
    (await readsOf(port, CMD.OUTLINE, words16(number), 'reading a waveform', 2 + OUTLINE_BYTES, b => u16(b, 0) === number)).slice(2, 2 + OUTLINE_BYTES);

// a sample's sound (`most` frames from frame `from` on) -> Int16Array. onProgress({ done, total }) in frames
export async function readFrames(port, entry, onProgress = () => {}, opt = {}) {
    const start = opt.from || 0, total = Math.min(entry.frames - start, opt.most || entry.frames), out = new Int16Array(total), body = new Uint8Array(8);
    put16(body, 0, entry.number);
    for (let at = 0; at < total;) {
        if (stopped(opt.signal))
            throw cancelled();
        const n = Math.min(READ_WORDS, total - at);
        put32(body, 2, start + at);
        put16(body, 6, n);
        const from = start + at, b = await readsOf(port, CMD.READ, body, `fetching ${entry.name}`, 6 + 2 * n, x => u16(x, 0) === entry.number && u32(x, 2) === from);
        for (let i = 0; i < n; i++)
            out[at + i] = b[6 + 2 * i] | (b[7 + 2 * i] << 8);
        at += n;
        onProgress({ done: at, total });
    }
    return out;
}

// ---- changes ----

// one that may be repeated: asked again when its answer is lost
async function change(port, cmd, body, what, sentences = {}) {
    const r = await askBusy(port, cmd, body, what);
    if (r.status !== ST.OK)
        throw refused(r, what, sentences[r.status]);
    return r;
}

// one that must not be done twice, or is refused the second time: when its answer is lost, done() reads whether it happened
async function changeOnce(port, cmd, body, what, done, sentences = {}) {
    for (let t = 0; t < port.o.tries; t++) {
        let r;
        try {
            r = await askBusy(port, cmd, body, what, { tries: 1 });
        } catch (e) {
            if (e.code !== 'silent' || port.closed) throw e;
            const x = await done();
            if (x) return x;
            continue;
        }
        if (r.status !== ST.OK)
            throw refused(r, what, sentences[r.status]);
        return r;
    }
    throw silent(what);
}

const MOVED_ON = 'The project changed on the Digitone meanwhile. Nothing was done.';
// one that belongs to the project that is loaded (project: its generation): it is never sent again without a look whether that still is so. done: as above, or
// null for one that may be repeated. Its first answer can come from another project all the same: elsewhere()
async function changeHere(port, project, cmd, body, what, done, sentences = {}) {
    for (let lost = 0, end = port.o.now() + port.o.busyWait; ;) {
        let r = null;
        try {
            r = await port.ask(cmd, body, what, { tries: 1 });
        } catch (e) {
            if (e.code !== 'silent' || port.closed || ++lost >= port.o.tries) throw e;
        }
        if (r && r.status === ST.OK)
            return r;
        if (r && (r.status !== ST.BUSY || port.o.now() >= end))
            throw refused(r, what, sentences[r.status]);
        if (r)
            await port.o.sleep(port.o.poll);
        const s = r && r.state && !r.state.short ? r.state : await status(port);
        if (s.generation !== project)
            throw new LibError(r ? MOVED_ON : 'A project was loaded on the Digitone before it answered. The change may be made in the one before.', 'changed');
        const x = !r && done && await done();
        if (x)
            return x;
    }
}

function groups(list, n) {
    const out = [];
    for (let i = 0; i < list.length; i += n)
        out.push(list.slice(i, i + n));
    return out;
}

// pairs: [[n, number]], number 0 empties the slot. project: the generation they are meant for. The Digitone can load another one between the last look at
// it and this message; its answer then comes from there, and what is left is not sent. -> the slots that were changed in that other project, or []
// tried: gets the slots of every message that goes out, for a caller that has to know how far it came when this throws
export async function assign(port, pairs, project = null, tried = []) {
    for (const g of groups(pairs, ASSIGN_GROUP)) {
        tried.push(...g.map(p => p[0]));
        const body = words16(...g.flat()), what = 'putting samples into the project', say = { [ST.ROOM]: 'the project\'s samples would not fit into the sound memory. Empty some slots first.' };
        const r = project === null ? await change(port, CMD.ASSIGN, body, what, say) : await changeHere(port, project, CMD.ASSIGN, body, what, null, say);
        if (elsewhere(r, project))
            return g.map(p => p[0]);
    }
    return [];
}
const elsewhere = (r, project) => project !== null && !!r.state && !r.state.short && r.state.generation !== project;

// -> the two slots when they were swapped in another project (as above), or []. tried: as above
export async function swap(port, a, b, project = null, tried = []) {
    // (with a number, that says it all: the Digitone may put the id in the place of the sum meanwhile)
    const same = (x, y) => x.used === y.used && x.number === y.number && (x.number > 0 || (x.mark === y.mark && x.frames === y.frames && x.name === y.name));
    const [ra, rb] = [await readSlot(port, a), await readSlot(port, b)];
    if (same(ra, rb))
        return [];
    if (project !== null && (await status(port)).generation !== project)       // (what was just read may be another project's)
        throw new LibError(MOVED_ON, 'changed');
    tried.push(a, b);
    const what = `swapping ${slotName(a)} and ${slotName(b)}`, done = async () => same(await readSlot(port, a), rb) && same(await readSlot(port, b), ra);
    const r = await (project === null ? changeOnce(port, CMD.SWAP, words16(a, b), what, done) : changeHere(port, project, CMD.SWAP, words16(a, b), what, done));
    return elsewhere(r, project) ? [a, b] : [];
}

export const rename = (port, number, name) => change(port, CMD.RENAME, join(words16(number), nameBytes(name)), 'renaming');

export async function file(port, folder, numbers) {
    for (const g of groups(numbers, NUMBER_GROUP))
        await change(port, CMD.FILE, words16(folder, ...g), 'moving');
}

// out of the library; onProgress({ done, total })
export async function remove(port, numbers, onProgress = () => {}) {
    let done = 0;
    for (const g of groups(numbers, NUMBER_GROUP)) {
        await changeOnce(port, CMD.REMOVE, words16(...g), 'deleting', async () => !(await readSample(port, g[0])));
        onProgress({ done: done += g.length, total: numbers.length });
    }
}

// -> the new folder's number
export async function mkdir(port, parent, name) {
    const before = await readFolders(port);
    const r = await changeOnce(port, CMD.MKDIR, join(words16(parent), nameBytes(name)), 'making a folder', async () => {
        const f = [...(await readFolders(port)).values()].find(x => !before.has(x.number) && x.parent === parent && x.name === name);
        return f && { number: f.number };
    }, { [ST.FULL]: 'the +Drive already has 511 folders, the most it can hold.' });
    return r.number || u16(r.body, STATE_BYTES);
}
export const rendir = (port, folder, name) => change(port, CMD.RENDIR, join(words16(folder), nameBytes(name)), 'renaming a folder');
export const mvdir = (port, folder, parent) => change(port, CMD.MVDIR, words16(folder, parent), 'moving a folder',
    { [ST.BAD]: 'a folder cannot go into itself.' });
export const rmdir = (port, folder) => changeOnce(port, CMD.RMDIR, words16(folder), 'deleting a folder',
    async () => !(await readFolders(port)).has(folder));

export async function clearAll(port) {
    const s = await status(port);
    if (s.putOpen)
        await abort(port);
    await change(port, CMD.CLEAR, [0x43, 0x4C, 0x52, 0x35], 'emptying the +Drive library');
}
export const loadNow = port => change(port, CMD.LOAD, [1], 'loading the samples');
export const abort = port => askBusy(port, CMD.ABORT, [], 'cancelling');

// ---- sending a sample ----

// decoded audio -> what is sent, as 0.6's page prepares it: { name, frames, hz, rateBits, sum, id, outline, bytes, seconds, notes }
export function prepare(src, opt = {}) {
    const short = new LibError(`This is too short for a sample: the Digitone needs at least ${MIN_FRAMES} frames.`, 'format');
    if (Math.min(...src.channels.map(c => c.length)) < MIN_FRAMES)
        throw short;
    const whole = src.channels[0].length < UNTRIMMED;       // a single cycle that loses a frame is out of tune
    const p = prepareAudio(src, { normalise: opt.normalise, trim: opt.trim && !whole });
    if (p.frames.length < MIN_FRAMES)
        throw short;
    if (p.frames.length > MAX_FRAMES)
        throw new LibError('This is longer than the sound memory (419 MB).', 'format');
    p.id = idOf(p.frames);
    p.name = cleanName(opt.name || 'SAMPLE').trim() || 'SAMPLE';
    return p;
}

// a multi-sample's 256 bytes in the waveform's place: for each key how many zones it has over the velocities (0: none), then bit 0 a
// zone's root lies there, bit 1 a zone begins there. For this page's lists; the Digitone keeps them and does not read them
export function keysOf(zones) {
    const out = new Uint8Array(OUTLINE_BYTES);
    for (let k = 0; k < 128; k++) {
        const here = zones.filter(z => z.lo <= k && k <= z.hi);
        out[2 * k] = Math.min(127, new Set(here.map(z => `${z.vlo}-${z.vhi}`)).size);
        out[2 * k + 1] = (here.some(z => z.root === k) ? 1 : 0) | (here.some(z => z.lo === k) ? 2 : 0);
    }
    return out;
}

// a pack (msmsfz.js, buildPack) -> what is sent, like a sample: its words are its frames, its zones stand where the rate in Hz does
export function preparePack(pack, name) {
    if (pack.words.length > MAX_FRAMES)
        throw new LibError('This is larger than the sound memory (419 MB).', 'format');
    return { kind: MULTI, name: cleanName(name || pack.name || 'MULTI').trim() || 'MULTI', frames: pack.words, hz: pack.zones.length, rateBits: rateBits(48000),
             sum: pack.sum, id: idOf(pack.words), outline: keysOf(pack.zones), bytes: 2 * pack.words.length, seconds: pack.notes.seconds, notes: pack.notes };
}

export function putBody(p, folder) {
    const b = new Uint8Array(46), id = new Uint8Array(4);
    put16(b, 0, p.kind || 1); put16(b, 2, folder); put32(b, 4, p.frames.length); put32(b, 8, p.rateBits); put32(b, 12, p.sum);
    put32(b, 16, p.hz); b.set(nameBytes(p.name), 20); put16(b, 44, p.beats || 0); put32(id, 0, p.id);
    return join(b, p.outline, id);
}

function pieceBody(frames, at) {
    const n = Math.min(PIECE_WORDS, frames.length - at), b = new Uint8Array(4 + 2 * n);
    put32(b, 0, at);
    for (let i = 0; i < n; i++)
        put16(b, 4 + 2 * i, frames[at + i] & 0xFFFF);
    return b;
}

// a prepared sample into the library. onProgress({ done, total }) in bytes. opt:
//   signal   a Cancel: nothing stays on the +Drive
//   resume   { number }: this very sample was being sent when the Digitone stopped answering; it goes on where it was
//   onOpen   (number) => void: the number it will have, for resume
//   fast     { send }: drivefast.js's, when the page has the fast USB channel open
//   gate     f => f(): what surrounds the last step, which changes the library (the page keeps its reading apart from it)
// -> the sample as the library holds it
export async function putSample(port, p, folder, onProgress = () => {}, opt = {}) {
    const same = e => e && e.id === p.id && e.frames === p.frames.length && e.name === p.name;
    let resume = opt.resume;
    for (let round = 0, damaged = 0; ; round++) {
        let s = await status(port), number = 0;
        if (resume) {
            if (s.putOpen)
                number = resume.number;
            else {
                const e = await readBack(port, resume.number);          // it may have arrived with only the answer lost
                if (same(e))
                    return e;
            }
            resume = null;
        }
        if (!number) {
            if (s.putOpen)
                await abort(port);                                      // left open by a page that went away
            if (stopped(opt.signal))
                throw cancelled();
            ({ number, state: s } = await openPut(port, p, folder, opt));
        }
        if (opt.onOpen)
            opt.onOpen(number);
        if (opt.fast)
            s = await opt.fast.send(port, p, s, onProgress, opt);       // what gets through over the fast channel (drivefast.js); the rest, or all, below
        const r = await sendPieces(port, p, s, onProgress, opt);
        if (r === 'done') {
            const e = await readBack(port, number);
            if (e === undefined)                    // the Digitone has taken it and checked it, only it cannot be read now
                return { number, kind: p.kind || SAMPLE, folder, sector: 0, frames: p.frames.length, rateBits: p.rateBits, sum: p.sum, name: p.name, hz: p.hz, birth: 0, beats: 0, id: p.id };
            if (same(e))
                return e;
            throw new LibError(`${p.name}: the +Drive does not hold what was sent. Send it again.`, 'failed');
        }
        if (r === 'damaged' && ++damaged > 1)
            throw new LibError(`${p.name} arrived damaged twice. Check the USB cable and send it again.`, 'damaged');
        if (round >= 3)
            throw new LibError(`${p.name}: the Digitone stopped receiving it. Send it again.`, 'failed');
    }
}

// a sample just sent, read back -> it, null when it is not there, or undefined when the +Drive refuses to say, three times
async function readBack(port, number) {
    for (let t = 0; t < 3; t++) {
        if (t) await port.o.sleep(5 * port.o.poll);
        try {
            return await readSample(port, number);
        } catch (e) {
            if (e.code === 'silent') throw e;
        }
    }
    return undefined;
}

async function openPut(port, p, folder, opt) {
    const end = port.o.now() + port.o.busyWait, what = `sending ${p.name}`;
    for (;;) {
        const r = await port.ask(CMD.PUT, putBody(p, folder), what);    // the same again after a lost answer: the same number
        if (r.status === ST.OK)
            return { number: u16(r.body, STATE_BYTES), state: r.state };
        if (r.status !== ST.BUSY || port.o.now() > end)
            throw refused(r, what, { [ST.ROOM]: `the +Drive has no free place for it (${sizeText(extentOf(p.frames.length))}).`,
                [ST.BAD]: 'the Digitone did not accept it. The folder may be gone.' }[r.status]);
        if (stopped(opt.signal))
            throw cancelled();
        if (r.state && r.state.putOpen && !r.state.writing)             // another one is open
            await abort(port);
        await port.o.sleep(port.o.poll);
    }
}

// the pieces from where the Digitone is, then END -> 'done', 'again' (it closed the send) or 'damaged' (its sum or its id is wrong)
async function sendPieces(port, p, s, onProgress, opt) {
    const total = 2 * p.frames.length, what = `sending ${p.name}`;
    const giveUp = async () => { await abort(port).catch(() => {}); };
    let have = s.received, stuck = 0, ends = 0;
    // a piece still being written, no timer in between: the question's round trip paces it
    const written = async r => {
        for (let t = port.o.now(), was = ''; r.state && r.state.writing;) {
            const at = `${r.state.step}/${r.state.done}/${r.state.received}`;
            if (at !== was) {               // it gets on, if only with what it loads
                was = at;
                t = port.o.now();
            }
            if (port.o.now() - t > port.o.writeWait)
                throw new LibError(`${p.name}: the +Drive has not finished writing. Switch the Digitone off and on, then send it again.`, 'stuck');
            r = await port.ask(CMD.STATUS, [], what);
        }
        return r.state;
    };
    s = await written({ state: s });
    have = s.received;
    for (;;) {
        onProgress({ done: have, total });
        while (have < total) {
            if (stopped(opt.signal)) {
                await giveUp();
                throw cancelled();
            }
            const r = await port.ask(CMD.WRITE, pieceBody(p.frames, have >> 1), what);
            s = await written(r);
            if (!s)
                throw refused(r, what);
            if (!s.putOpen)
                return 'again';
            if (s.received > have) {
                stuck = 0;
            } else if (++stuck > 4) {
                await giveUp();
                throw new LibError(s.drive ? `${p.name}: ${driveSays(s, `the +Drive refused to write (${s.drive}). Switch the Digitone off and on, then send it again.`)}`
                    : `${p.name}: the Digitone did not accept it. Send it again.`, s.drive ? 'drive' : 'stuck');
            } else if (r.status === ST.BUSY || s.drive) {
                await port.o.sleep(port.o.poll);
            }
            have = s.received;
            onProgress({ done: have, total });
        }
        if (stopped(opt.signal)) {
            await giveUp();
            throw cancelled();
        }
        const r = await (opt.gate || (f => f()))(async () => {
            const e = await port.ask(CMD.END, [], what);
            return { status: e.status, state: await written(e) };
        });
        if (r.status === ST.SUM) {
            await giveUp();
            return 'damaged';
        }
        if (!r.state)
            throw refused(r, what);
        if (!r.state.putOpen)                   // closed: taken, or (a lost answer's repeat) taken the first time
            return 'done';
        have = r.state.received;                // bytes missing, or the +Drive refused its last step
        if (++ends > 3) {
            await giveUp();
            throw new LibError(`${p.name}: ${driveSays(r.state, 'the +Drive refused to save it. Switch the Digitone off and on, then send it again.')}`, 'drive');
        }
        await port.o.sleep(port.o.poll);
    }
}

// ---- the model: what the page knows ----

const order = new Intl.Collator('en', { numeric: true, sensitivity: 'base' });
export const byName = (a, b) => order.compare(a.name, b.name) || a.number - b.number;

export class Library {
    constructor() {
        this.samples = new Map();
        this.folders = new Map();
        this.slots = Array.from({ length: ALL_SLOTS }, (_, n) => ({ n, number: 0, state: 0, used: false }));
        this.revLib = -1;               // the revisions this model stands for
        this.revSlots = -1;
        this.generation = -1;           // the project the slots are of
        this.touch();
    }

    touch() { this.kids = null; this.where = null; this.sounds = null; }

    setLibrary(r) { this.samples = r.samples; this.folders = r.folders; if (r.revLib !== undefined) this.revLib = r.revLib; this.touch(); }
    setSlots(r) { this.slots = r.slots; this.revSlots = r.revSlots; this.generation = r.generation; this.where = null; }

    // the page's own changes: the model follows, the revision by what the Digitone counts for each
    counted(by) { this.revLib = (this.revLib + by) >>> 0; this.touch(); }
    added(e) { this.samples.set(e.number, e); this.counted(1); }
    renamed(number, name) { const e = this.samples.get(number); if (e) this.samples.set(number, { ...e, name }); this.counted(1); }
    filed(folder, numbers) {
        for (const x of numbers) { const e = this.samples.get(x); if (e) this.samples.set(x, { ...e, folder }); }
        this.counted(numbers.length);
    }
    removed(numbers) { for (const x of numbers) this.samples.delete(x); this.counted(numbers.length); }
    folderSet(f) { this.folders.set(f.number, f); this.counted(1); }
    folderGone(number) { this.folders.delete(number); this.counted(1); }

    // folder -> { folders, samples }, unsorted. A folder whose parent is gone shows at the top
    index() {
        if (this.kids)
            return this.kids;
        const m = new Map([[0, { folders: [], samples: [] }]]);
        for (const f of this.folders.values())
            m.set(f.number, { folders: [], samples: [] });
        for (const f of this.folders.values())
            (m.get(f.parent) || m.get(0)).folders.push(f);
        for (const e of this.samples.values())
            (m.get(e.folder) || m.get(0)).samples.push(e);
        return this.kids = m;
    }
    children(folder) { return this.index().get(folder) || { folders: [], samples: [] }; }
    sorted(folder) { const c = this.children(folder); return { folders: [...c.folders].sort(byName), samples: [...c.samples].sort(byName) }; }

    // from the top down to the folder
    path(folder) {
        const out = [];
        for (let f = this.folders.get(folder); f && out.length < FOLDERS && !out.includes(f); f = this.folders.get(f.parent))
            out.unshift(f);
        return out;
    }
    pathName(folder) { return this.path(folder).map(f => f.name).join(' / '); }

    // everything in a folder: its folders deepest first (the order to delete them in), and the samples
    under(folder) {
        const folders = [], samples = [], seen = new Set(), walk = n => {
            if (seen.has(n)) return;
            seen.add(n);
            const c = this.children(n);
            for (const f of c.folders) walk(f.number);
            for (const e of c.samples) samples.push(e.number);
            folders.push(n);
        };
        walk(folder);
        return { folders, samples };
    }

    // text in a sample's or a folder's name, every word of it; sorted
    search(q) {
        const words = cleanSearch(q);
        const hit = x => { const n = x.name.toUpperCase(); return words.every(w => n.includes(w)); };
        return words.length ? { folders: [...this.folders.values()].filter(hit).sort(byName), samples: [...this.samples.values()].filter(hit).sort(byName) }
            : { folders: [], samples: [] };
    }

    // the slots of the loaded project that have a sample
    slotsOf(number) {
        if (!this.where) {
            this.where = new Map();
            for (const x of this.slots)
                if (x.used && x.number)
                    if (this.where.has(x.number)) this.where.get(x.number).push(x.n); else this.where.set(x.number, [x.n]);
        }
        return this.where.get(number) || [];
    }
    bankUsed(bank) { let k = 0; for (let n = bank * 128 + 1; n < bank * 128 + 128; n++) if (this.slots[n].used) k++; return k; }
    slotLabel(n) {
        const x = this.slots[n];
        if (!x.used) return '';
        const e = x.number && this.samples.get(x.number);
        return e ? e.name : x.record ? x.record.name : '';
    }

    // the same sound (a prepared sample's or multi-sample's), already on the +Drive: as long and with the same id; by the sum
    // where the id is not known yet
    bySound({ id, sum, frames, kind = SAMPLE }) {
        const n = frames.length === undefined ? frames : frames.length;
        if (!this.sounds) {
            this.sounds = new Map();
            for (const e of this.samples.values())
                if (e.kind === SAMPLE || e.kind === MULTI) this.sounds.set(`${e.kind}/${e.id || `sum ${e.sum}`}/${e.frames}`, e);
        }
        return this.sounds.get(`${kind}/${id}/${n}`) || this.sounds.get(`${kind}/sum ${sum}/${n}`) || null;
    }

    count(kind) { let k = 0; for (const e of this.samples.values()) if (e.kind === kind) k++; return k; }

    // `count` free slots from slot `first` on, then on from the first of its kind (A001, M001); `first` itself is taken when it is
    // used, if replace. reserved: slots a file on its way will have. -> [n], fewer when the project has no more
    freeSlots(first, count, reserved = new Set(), replace = false) {
        const out = [], lo = first >= SLOTS ? SLOTS : 0, size = first >= SLOTS ? ALL_SLOTS - SLOTS : SLOTS;
        for (let k = 0; k < size && out.length < count; k++) {
            const n = lo + (first - lo + k) % size;
            if (slotOk(n) && !reserved.has(n) && (!this.slots[n].used || (k === 0 && replace)))
                out.push(n);
        }
        return out;
    }

    // the same, side by side when a bank has that many free ones in a row: from `first` on, then from the first of its kind; else as freeSlots
    freeRun(first, count, reserved = new Set()) {
        const lo = first >= SLOTS ? SLOTS : 0, size = first >= SLOTS ? ALL_SLOTS - SLOTS : SLOTS;
        if (count > 1 && count <= BANK_SLOTS)
            for (let k = 0, run = 0; k < size + count; k++) {
                const n = lo + (first - lo + k) % size;
                run = slotOk(n) && !reserved.has(n) && !this.slots[n].used ? run + 1 : 0;
                if (run === count)
                    return Array.from({ length: count }, (_, i) => n - count + 1 + i);
            }
        return this.freeSlots(first, count, reserved);
    }

    // what the library's own sounds take on the +Drive, each in whole places of 8 kB as the store has them
    driveBytes() {
        let b = 0;
        for (const e of this.samples.values()) b += Math.ceil(extentOf(e.frames) / PLACE) * PLACE;
        return b;
    }

    // the sound memory the project takes once `pairs` ([n, number]) are done: a sample in several slots counts once
    soundBytes(pairs = []) {
        const now = new Map(this.slots.filter(x => x.used && x.number).map(x => [x.n, x.number]));
        for (const [n, number] of pairs)
            if (number) now.set(n, number); else now.delete(n);
        let b = 0;
        for (const number of new Set(now.values())) { const e = this.samples.get(number); if (e) b += extentOf(e.frames); }
        return b;
    }
}
const cleanSearch = q => String(q || '').toUpperCase().split(/\s+/).filter(Boolean);

// ---- files out ----

// a mono 16-bit WAV file
export function wavOf(frames, hz) {
    const b = new Uint8Array(44 + 2 * frames.length), v = new DataView(b.buffer), str = (at, s) => [...s].forEach((c, i) => { b[at + i] = c.charCodeAt(0); });
    str(0, 'RIFF'); v.setUint32(4, 36 + 2 * frames.length, true); str(8, 'WAVEfmt '); v.setUint32(16, 16, true);
    v.setUint16(20, 1, true); v.setUint16(22, 1, true); v.setUint32(24, hz, true); v.setUint32(28, 2 * hz, true);
    v.setUint16(32, 2, true); v.setUint16(34, 16, true); str(36, 'data'); v.setUint32(40, 2 * frames.length, true);
    for (let i = 0; i < frames.length; i++)
        v.setInt16(44 + 2 * i, frames[i], true);
    return b;
}

// ---- numbers in words ----
export const sizeText = b => b >= 1e9 ? `${(b / 1e9).toFixed(b >= 1e10 ? 1 : 2)} GB` : b >= 1e6 ? `${(b / 1e6).toFixed(b >= 1e7 ? 0 : 1)} MB` : `${b ? Math.max(1, Math.round(b / 1e3)) : 0} kB`;
export const timeText = s => s < 10 ? `${s.toFixed(2)} s` : s < 60 ? `${s.toFixed(1)} s` : `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`;
