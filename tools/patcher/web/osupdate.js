// SPDX-License-Identifier: GPL-2.0-or-later
// osupdate.js - an OS file sent to a Digitone II over USB from the browser (Web MIDI with SysEx), with the messages the
// Digitone's own OS takes an update by (dn2-cfw notes/FT01). There is no page in here: app.js shows what Update says.
//
// What the running OS does with them (read in OS 1.12, and tried on its own code in an emulator, faults included):
//   ping, version   which device it is, which OS it runs
//   start           its OS UPGRADE screen opens; refused while an earlier attempt is still open
//   write           a block of the file, with its CRC-32 and its place. The answer has the bytes it holds in all. A block
//                   it has already is confirmed and left out, a damaged one is refused and changes nothing: so a block
//                   can be sent again when its answer doesn't come
//   the last write  it checks the whole file (checksum and signature), says so, and asks UPGRADE OS NOW?. Only YES on the
//                   Digitone writes anything
//   end, 0          it drops what it has and leaves the screen. The page sends no other end
// Until YES is pressed the Digitone keeps the OS it has, whatever happens on the way. After YES it writes for some 25
// seconds, out of the memory the file came into, and answers all the while: a new start would be let in, and new blocks would
// overwrite what it is writing. From here a file that waits for YES, one that got a NO and one that is being written look
// the same. So once the last block has gone, the Digitone is left alone until it has restarted; and when a whole file from
// before is there, only the person can say that its normal screen is (Update.clear()), and a minute passes all the same.
import { sha256, hex } from './dn2patch.js';

export const CMD = { PING: 0x01, VERSION: 0x02, START: 0x50, WRITE: 0x51, END: 0x52 };
export const BLOCK = 2048;                  // bytes of the file in a write
const ROOM = 0x200000;                      // the OS's receive buffer; it doesn't check that a file fits
const PRODUCT = 0x2b;                       // the Digitone II's number in a ping's answer
const HEAD = [0xF0, 0x00, 0x20, 0x3C, 0x10, 0x00];
const LIBRARY = [0xF0, 0x7D, 0x44, 0x57, 0x53];     // Digiwerk's sample library, which Elektron's OS doesn't have
const HAS_IT_ALL = 'Data not expected';     // a write after the last one, when the file is complete and waits for YES
const DROPPED = /invalid|failed|incompatible|unsupported|cancel|not initiated|not expecting|unexpected|adapter/i;     // its
                                            // words for a file that it has not
const CANCELLED = 'Upgrade canceled';       // NO and YES were pressed on the Digitone
const REST = 5;                             // ms between two blocks, as in the updates we have sent to a Digitone
const TRIES = 3;
const WAIT = { ping: 1000, start: 6000, block: 3000, last: 12000, end: 3000 };      // ms for an answer
const LISTEN = 1500;                        // ms of silence before anything is sent: other programs show by their answers
const WRITING = 60000;                      // ms from YES to the restart, at the very most
const LATE = 45000;                         // ms until the page says it is late (a restart takes about six seconds)

/** why it stopped: code for the page and the tests, more for its words and the grey line */
export class Stop extends Error {
    constructor(code, more = {}) {
        super(more.text || code);
        Object.assign(this, more, { code });
    }
}

// ---- the messages ----

/** 7 bytes in 8, their high bits first */
export function pack7(b) {
    const out = [];
    for (let i = 0; i < b.length; i += 7) {
        const g = b.slice(i, i + 7);
        out.push(g.reduce((m, x, j) => m | (x & 0x80 ? 0x40 >> j : 0), 0));
        for (const x of g)
            out.push(x & 0x7F);
    }
    return out;
}

export function unpack7(p) {
    const out = [];
    for (let i = 0; i < p.length; i++)
        if (i % 8)
            out.push(p[i] | (p[i - i % 8] << i % 8 & 0x80));
    return Uint8Array.from(out);
}

const CRC = Uint32Array.from({ length: 256 }, (_, i) => {
    for (let k = 0; k < 8; k++)
        i = i & 1 ? 0xEDB88320 ^ i >>> 1 : i >>> 1;
    return i;
});

/** CRC-32 as the OS counts it: zlib's polynomial, but from 0 */
export function crc32(b) {
    let c = 0;
    for (const x of b)
        c = CRC[(c ^ x) & 0xFF] ^ c >>> 8;
    return ~c >>> 0;
}

const be32 = n => [n >>> 24, n >>> 16 & 0xFF, n >>> 8 & 0xFF, n & 0xFF];
const u32 = (b, i) => (b[i] << 24 | b[i + 1] << 16 | b[i + 2] << 8 | b[i + 3]) >>> 0;
const textAt = (b, i) => {
    const end = b.indexOf(0, i);
    return String.fromCharCode(...b.subarray(i, end < 0 ? b.length : end)).replace(/[^ -~]/g, '?');
};

export function message(seq, type, body = []) {
    return Uint8Array.from([...HEAD, ...pack7([seq >> 8, seq & 0xFF, 0, 0, type, ...body]), 0xF7]);
}

/** a message on this channel: its number, the number of the one it answers, its type (an answer's has 0x80), the rest */
export function parse(m) {
    if (m.length < 12 || m[m.length - 1] !== 0xF7 || HEAD.some((x, i) => m[i] !== x))
        return null;
    const d = unpack7(m.subarray(HEAD.length, m.length - 1));
    return d.length < 5 ? null : { seq: d[0] << 8 | d[1], req: d[2] << 8 | d[3], type: d[4], body: d.subarray(5) };
}

// ---- the file ----

const DATA = new WeakMap();                 // a sealed file -> its bytes, out of everyone's reach

/** the only thing that can be sent: a copy of the bytes, once they have the sha256 they should and fit the Digitone */
export function sealed(name, bytes, sha, digiwerk) {
    const b = Uint8Array.from(bytes), got = hex(sha256(b)), n = b.length, msgs = (n - 32) / 128;
    if (got !== sha)
        throw new Stop('file', { text: `${name}: sha256 ${got}, not ${sha}` });
    const frame = at => [0xF0, 0, 0x20, 0x3C, 0x15].every((x, i) => b[at + i] === x) && b[at + 6] === 0x7F &&
        b[at + 8] === 0x10 && (b[at + 12] << 14 | b[at + 13] << 7 | b[at + 14]) === msgs && b[at + 15] === 0xF7;
    if (!(msgs > 0) || msgs % 1 || !frame(0) || b[7] !== 1 || !frame(n - 16) || b[n - 9] !== 2 || msgs * 101 > ROOM)
        throw new Stop('file', { text: `${name}: ${n} bytes, not an OS file a Digitone II has room for` });
    const f = Object.freeze({ name, size: n, sha256: got, digiwerk: !!digiwerk });
    DATA.set(f, b);
    return f;
}

// ---- the link: one question at a time over a pair of MIDI ports ----

// Every program at the port gets every answer. Ours are told by the number of the question, and the numbers start
// anywhere: what answers another number was asked by somebody else. Kept for the whole visit: an answer can come late.
const ASKED = new Map();                    // number -> type
let number = 0x1000 + Math.floor(Math.random() * 0x6000);

export class Link {
    constructor(out, inp, clock) {
        Object.assign(this, { out, inp, clock, waiting: null, dead: null, askedLibrary: false, heard: null, heardAt: 0,
                              ear: e => this.got(e.data) });
        inp.onmidimessage = this.ear;
    }

    /** another program had an answer here in the last ms: 'transfer', 'library', 'page', or null */
    other(ms = 5000) { return this.heard && this.clock.now() - this.heardAt < ms ? this.heard : null; }

    hear(who) { Object.assign(this, { heard: who, heardAt: this.clock.now() }); }

    got(m) {
        if (m[0] !== 0xF0)
            return;                                 // notes and clock: the Digitone may be playing
        const w = this.waiting, r = parse(m);
        if (r) {
            if (!(r.type & 0x80))
                return;                             // a question that came back, not an answer
            if (ASKED.get(r.req) !== (r.type & 0x7F))
                this.hear('transfer');              // Elektron's messages, and not to us
            else if (w && w.seqs && w.seqs.has(r.req))
                w.done(r.body);                     // else a late one, whose block has been sent again and confirmed
        } else if (LIBRARY.every((x, i) => m[i] === x)) {
            if (w && w.library && m[5] === 0x41)
                w.done(unpack7(m.subarray(7, m.length - 1)));
            else if (m[5] & 0x40 && !(this.askedLibrary && m[5] === 0x41))
                this.hear('library');
        } else if (m[1] === 0x7D)
            this.hear('page');                      // another custom firmware's page
    }

    /** sends a message and waits: the answer, or null when none came in ms */
    wait(bytes, ms, what) {
        if (this.dead)
            return Promise.reject(this.dead);
        if (this.waiting)
            this.waiting.done(null);
        return new Promise((resolve, reject) => {
            const end = (f, v) => {
                if (this.waiting === w) {
                    this.waiting = null;
                    cancel();
                    f(v);
                }
            };
            const w = this.waiting = { ...what, done: v => end(resolve, v), fail: e => end(reject, e) };
            const cancel = this.clock.after(ms, () => w.done(null));
            try {
                this.out.send(bytes);
            } catch (e) {
                w.fail(this.dead = new Stop('unplugged', { text: `the browser could not send: ${e.message}` }));
            }
        });
    }

    /** the answer's body. seqs: the numbers this question had when it was asked before, whose answers count too */
    ask(type, body, ms, seqs = new Set()) {
        number = number % 0xFFFF + 1;
        ASKED.set(number, type);
        seqs.add(number);
        return this.wait(message(number, type, body), ms, { seqs });
    }

    /** the version of Digiwerk's sample library, null when there is none */
    async library() {
        this.askedLibrary = true;
        const b = await this.wait(Uint8Array.from([...LIBRARY, 1, 0xF7]), WAIT.ping, { library: true });
        return b && b.length ? b[0] : null;
    }

    lost() {
        this.dead = this.dead || new Stop('unplugged');
        if (this.waiting)
            this.waiting.fail(this.dead);
    }

    close() {
        this.lost();
        if (this.inp.onmidimessage !== this.ear)
            return;                                 // a newer link has these ports
        this.inp.onmidimessage = null;
        for (const p of [this.inp, this.out])
            Promise.resolve(p.close()).catch(() => {});
    }
}

/** who answers there: { product, name, types }, or null */
export async function ping(link, tries = 2, still = v => v) {
    for (let i = 0; i < tries; i++) {
        const b = still(await link.ask(CMD.PING, [], WAIT.ping));
        if (b && b.length > 2)
            return { product: b[0], types: [...b.subarray(2, 2 + b[1])], name: textAt(b, 2 + b[1]) };
    }
    return null;
}

/** the OS it runs, as it names it: { os: '1.12', build: '0062' } */
export async function version(link) {
    const b = await link.ask(CMD.VERSION, [], WAIT.ping);
    if (!b)
        return { os: '', build: '' };
    const build = textAt(b, 0);
    return { os: textAt(b, build.length + 1).trim(), build };
}

/** what it holds of an update: { count, the bytes; whole: a file that waits for YES, got a NO, or is being written now }.
 *  Asked by a write of nothing with a wrong CRC, which is refused at any time and changes nothing */
export async function holds(link) {
    const b = await link.ask(CMD.WRITE, new Array(12).fill(0), WAIT.ping);
    if (!b || b.length < 5)
        return null;
    const count = u32(b, 0);
    return { count, whole: count > 0 && b[4] === 3 && !DROPPED.test(textAt(b, 5)) };
}

// ---- the update ----

/** start, block after block, until the Digitone says it has the whole file; a Stop when it can't */
export async function send(link, file, { progress = () => {}, stopped = () => false } = {}) {
    const data = DATA.get(file);
    if (!data)
        throw new Stop('file', { text: 'not a file this page has checked' });
    let at = 0, open = false;                   // open: there may be something of ours on the Digitone
    try {
        await start(link, data.length);
        open = true;
        while (!stopped()) {
            if (at === data.length)
                return;
            if (at)
                await link.clock.rest(REST);
            await write(link, data, at);
            at = Math.min(at + BLOCK, data.length);
            progress(at);
        }
        throw new Stop('cancelled');                // after the last block too
    } catch (e) {
        const stop = e instanceof Stop ? e : new Stop('bug', { text: String(e && e.message || e) });
        if (stop.code === 'held')
            throw stop;                             // nothing of ours has begun, and what is there may be going on
        // whole: the last block has gone. It may ask for YES, and may have got it: its screen stays as it is
        const whole = at === data.length || (at + BLOCK >= data.length && ['lost', 'unplugged'].includes(stop.code));
        const screen = whole ? 'open' : open || stop.open ? await leave(link) : 'none';
        throw Object.assign(stop, { at, size: data.length, screen, whole });
    }
}

async function start(link, size) {
    const held = await holds(link);
    if (!held || held.whole)                    // never while it may be writing: see above
        throw new Stop(held ? 'held' : 'nostart', { text: held ? `it holds ${held.count} bytes` : 'no answer' });
    const body = [...be32(size), ...new TextEncoder().encode('sysex\0'), 1];        // 1: ask for YES when the file is there
    for (let again = false; ; again = true) {
        const b = await link.ask(CMD.START, body, WAIT.start);
        if (!b)
            throw new Stop('nostart', { text: 'no answer to the start', open: true });
        if (b[0] === 0)
            return;
        // an earlier attempt that never ended (a page closed halfway, a cable pulled) is dropped, unless another program
        // is at it now
        const text = textAt(b, 1);
        if (again || !/in progress/.test(text) || link.other())
            throw new Stop(link.other() ? 'other' : 'nostart', { who: link.other(), text });
        await link.ask(CMD.END, [0], WAIT.end);
    }
}

/** one block, sent again when its answer doesn't come or says it arrived damaged */
async function write(link, data, at) {
    const part = data.subarray(at, at + BLOCK), n = part.length, last = at + n === data.length, seqs = new Set();
    const body = [...be32(crc32(part)), ...be32(n), ...be32(at), ...part];
    for (let left = TRIES - 1; ; left--) {
        const b = await link.ask(CMD.WRITE, body, last ? WAIT.last : WAIT.block, seqs);
        const op = b && b.length > 4 ? b[4] : null, count = op === null ? 0 : u32(b, 0), text = b ? textAt(b, 5) : '';
        if (count === at + n && (op === (last ? 1 : 0) || (last && seqs.size > 1 && op === 3 && text === HAS_IT_ALL)))
            return;
        if (b && op !== 2)
            throw new Stop(text === CANCELLED ? 'there' : op > 2 ? 'refused' : 'answer',
                           { text: text || `answer ${hex(b)} to ${at} + ${n}` });
        if (!left)
            throw new Stop(b ? 'damaged' : 'lost', { text: `${TRIES} times ${b ? 'damaged' : 'no answer'}` });
    }
}

/** after an attempt that stopped: 'left', the Digitone dropped it and left its screen; 'failed', it says so on its screen
 *  until NO; 'open', it didn't answer */
async function leave(link) {
    const b = link.dead ? null : await link.ask(CMD.END, [0], WAIT.end).catch(() => null);
    return !b ? 'open' : b[0] === 2 ? 'left' : 'failed';
}

// ---- the whole way: find it, ask, send, wait for YES and for the restart ----

/** real time. rest: a pause that a hidden tab doesn't stretch to a second, as it does a timer */
export const realClock = {
    now: () => performance.now(),
    date: () => Date.now(),
    after(ms, fn) {
        const t = setTimeout(fn, ms);
        return () => clearTimeout(t);
    },
    sleep: ms => new Promise(r => setTimeout(r, ms)),
    rest: ms => new Promise(r => {
        const end = performance.now() + ms, c = new MessageChannel();
        c.port1.onmessage = () => {
            if (performance.now() < end)
                return c.port2.postMessage(0);
            c.port1.close();
            r();
        };
        c.port2.postMessage(0);
    }),
};

/** the browser's MIDI ports, with SysEx. It asks the user the first time */
export async function browserMidi() {
    if (!navigator.requestMIDIAccess)
        throw new Stop('nomidi', { text: 'no requestMIDIAccess in this browser' });
    try {
        return await navigator.requestMIDIAccess({ sysex: true });
    } catch (e) {
        throw new Stop('denied', { text: `${e.name}: ${e.message}` });
    }
}

/** one tab at a time -> a function that lets the next one in, or null when another one has it */
export const oneTab = () => !navigator.locks ? Promise.resolve(() => {}) : new Promise(got =>
    navigator.locks.request('digiwerk-os-update', { ifAvailable: true }, lock =>
        lock ? new Promise(free => got(free)) : got(null)).catch(() => got(() => {})));

/** when the page last took a whole file away from a Digitone, which may have been writing it all the same. Kept in the
 *  browser, for a page that is opened anew meanwhile */
export const browserMemo = {
    key: 'digiwerk-os-update',
    value: 0,
    get() {
        try {
            return Math.max(this.value, Number(localStorage.getItem(this.key)) || 0);
        } catch {
            return this.value;
        }
    },
    set(v) {
        this.value = v;
        try {
            localStorage.setItem(this.key, v);
        } catch { /* no storage: this page still knows */ }
    },
};

const REPLACED = {};                        // thrown when what was going on has been left

/** One attempt at a time. s is what the page shows; changed(s) is called whenever it changes:
 *    idle, backup (the question before anything else; the port is still free, for Transfer to make the backup),
 *    asking (the browser for MIDI), looking (for the Digitone), leftover (a question: it has a whole file from before, what
 *    does its screen show?), waiting { left } (it may be writing that one), ready (another question, when it runs an OS we
 *    have not tried this with), sending { sent }, confirm (YES on the Digitone), restarting { late }, done { sure },
 *    stopped { why }
 *  with file, and once it is found unit: { name, os, build, library } */
export class Update {
    constructor({ changed = () => {}, access = browserMidi, clock = realClock, alone = oneTab, memo = browserMemo } = {}) {
        Object.assign(this, { access, changed, clock, alone, memo, midi: null, link: null, free: null, run: 0,
                              cancelled: false });
        this.s = { at: 'idle' };
    }

    get busy() { return !['idle', 'done', 'stopped'].includes(this.s.at); }

    set(at, more = {}) {
        this.s = { file: this.s.file, unit: this.s.unit, ...more, at, touched: !!this.midi };
        this.changed(this.s);
    }

    /** the button: are the projects backed up? */
    ask(file) {
        if (this.busy)
            return;
        this.s = { at: 'idle', file };
        this.set('backup');
    }

    /** yes, to the question that is there; also "try again", which has had the first one */
    async yes() {
        if (this.s.at === 'backup' || this.s.at === 'stopped')
            await this.look();
        else if (this.s.at === 'leftover')
            await this.clear();
        else if (this.s.at === 'ready')
            await this.send();
    }

    /** finds the Digitone II and asks it what it runs. Then the file goes, unless that is another OS than 1.12 */
    async look() {
        const run = ++this.run, still = v => { if (run !== this.run) throw REPLACED; return v; };
        this.s = { at: 'idle', file: this.s.file };
        this.set('asking');
        const links = [];
        try {
            const free = await this.alone();
            if (!free)
                throw new Stop('tab');
            if (run !== this.run)
                return free();
            this.free = free;
            if (!this.midi) {
                this.midi = still(await this.access());
                this.midi.onstatechange = () => this.portsChanged();
            }
            this.set('looking');
            const pairs = this.pairs();
            if (!pairs.length)
                throw new Stop('none');
            let error = '';
            for (const [out, inp] of pairs)
                try {
                    await Promise.all([out.open(), inp.open()]);
                    links.push(new Link(out, inp, this.clock));
                } catch (e) {
                    error = String(e && e.message || e);
                }
            still();
            if (!links.length)
                throw new Stop('taken', { text: error });
            still(await this.clock.sleep(LISTEN));
            const found = [];
            let other = null;
            for (const l of links) {
                const p = await ping(l, 2, still);
                if (l.other())
                    throw new Stop('other', { who: l.other() });
                if (p && p.product === PRODUCT)
                    found.push([l, p]);
                else if (p)
                    other = p;
            }
            if (found.length !== 1)
                throw new Stop(found.length ? 'two' : other ? 'device' : error ? 'taken' : 'silent',
                               { name: other && other.name, text: error });
            const [link, p] = found[0];
            if (!p.types.includes(CMD.START) || !p.types.includes(CMD.WRITE))
                throw new Stop('cannot', { text: `its messages: ${hex(p.types)}` });
            const unit = { name: p.name, ...still(await version(link)), library: await this.library(link, 2, still) };
            if (link.other())
                throw new Stop('other', { who: link.other() });
            links.splice(links.indexOf(link), 1);
            this.link = link;
            const held = still(await holds(link));
            if (!held)
                throw new Stop('silent', { text: 'no answer to "what do you hold"' });
            if (!held.whole)
                return await this.goOn(unit, still, this.restOfTheMinute());
            this.set('leftover', { unit });
            this.portsChanged();                    // it may have gone since
        } catch (e) {
            if (e !== REPLACED && run === this.run)
                this.stop(e);
        } finally {
            links.forEach(l => l.close());
        }
    }

    /** Digiwerk's library, asked more than once: "none" is only known by the silence */
    async library(link, tries, still) {
        for (let i = 0; i < tries; i++) {
            const v = still(await link.library());
            if (v !== null)
                return v;
        }
        return null;
    }

    /** its normal screen is there, says the person: the file from before is dropped. Should it be written after all, that
     *  does no harm, but its screen no longer tells; so it gets its time in any case. After this nobody can press YES for it */
    async clear() {
        const run = this.run, still = v => { if (run !== this.run) throw REPLACED; return v; }, { unit } = this.s;
        this.set('waiting', { unit, left: WRITING });
        this.memo.set(this.clock.date());
        try {
            still(await this.link.ask(CMD.END, [0], WAIT.end));
            await this.goOn(unit, still, WRITING);
        } catch (e) {
            if (e !== REPLACED && run === this.run)
                this.stop(e);
        }
    }

    /** ms that are left of the minute after clear(), on this page or on one before it: they share the computer's clock only */
    restOfTheMinute() {
        const now = this.clock.date();
        if (this.memo.get() > now)                  // it was set back
            this.memo.set(now);
        return Math.max(0, this.memo.get() + WRITING - now);
    }

    /** waits, then sends, or asks once more when it runs another OS than 1.12 */
    async goOn(unit, still, wait) {
        const end = this.clock.now() + wait;
        for (let left; (left = end - this.clock.now()) > 0;) {
            this.set('waiting', { unit, left });
            still(await this.clock.sleep(Math.min(left, 1000)));
        }
        if (wait && !still(await holds(this.link)) && !still(await holds(this.link)))
            throw new Stop('hangs', { text: `no answer after ${WRITING / 1000} s` });
        this.set('ready', { unit });
        this.portsChanged();                        // it may have gone since
        if (this.s.at === 'ready' && unit.os === '1.12')
            await this.send();
    }

    async send() {
        const run = this.run, { file } = this.s;
        this.cancelled = false;
        if (this.link.other())
            return this.stop(new Stop('other', { who: this.link.other() }));
        this.set('sending', { sent: 0 });
        try {
            await send(this.link, file, { stopped: () => this.cancelled,
                                          progress: sent => this.set('sending', { sent }) });
            this.set('confirm');
            this.portsChanged();
        } catch (e) {
            if (run === this.run)
                this.stop(e);
        }
    }

    /** stops a send after the block that is on its way */
    cancel() { this.cancelled = true; }

    /** back to the start, in any state but sending: nothing is waited for any more, the port is free for other programs */
    forget() {
        if (this.s.at === 'sending')
            return this.cancel();
        if (this.s.at === 'waiting')
            return this.stop(new Stop('early'));        // not without a word: it may be writing
        this.run++;
        this.release();
        this.set('idle');
    }

    stop(e) {
        const why = e instanceof Stop ? e : new Stop('bug', { text: String(e && e.message || e) });
        if (this.link && this.link.other(30000))    // whatever went wrong: somebody else was at it too
            why.who = this.link.other(30000);
        this.run++;
        this.release();
        this.set('stopped', { why });
    }

    release() {
        if (this.link)
            this.link.close();
        if (this.free)
            this.free();
        this.link = this.free = null;
    }

    /** [output, input] of every Digitone on USB */
    pairs() {
        const mine = ports => [...ports.values()].filter(p => p.state !== 'disconnected' && /digitone/i.test(p.name || ''));
        const ins = mine(this.midi.inputs);
        return mine(this.midi.outputs).map(o => {
            const i = ins.findIndex(p => p.name === o.name);
            return [o, ...ins.splice(Math.max(i, 0), 1)];
        }).filter(p => p[1]);
    }

    portsChanged() {
        const l = this.link;
        if (l && [l.out, l.inp].some(p => p.state === 'disconnected')) {
            l.lost();                               // a send that waits for an answer stops there
            if (this.s.at === 'ready')
                this.stop(l.dead);
            else if (this.s.at === 'leftover' || this.s.at === 'waiting')
                this.stop(new Stop('installed'));
            else if (this.s.at === 'confirm') {
                this.link = null;
                l.close();
                const run = this.run;
                this.set('restarting');
                this.clock.after(LATE, () => {
                    if (run === this.run && this.s.at === 'restarting')
                        this.set('restarting', { late: true });
                });
            }
        }
        if (this.s.at === 'restarting')
            this.back();
    }

    /** it left USB after the last block: what does it run once it answers again? */
    async back() {
        const run = this.run, { file, unit } = this.s;
        if (this.asking === run)
            return;
        const still = v => { if (run !== this.run) throw REPLACED; return v; };
        this.asking = run;
        let l = null;
        try {
            while (this.pairs().length) {
                for (const [out, inp] of this.pairs()) {
                    try {
                        await Promise.all([out.open(), inp.open()]);
                        still();
                        l = new Link(out, inp, this.clock);
                        const p = await ping(l, 1, still);
                        if (p && p.product === PRODUCT) {
                            const held = still(await holds(l));
                            if (held === null)
                                continue;
                            if (held.count === file.size) { // it never restarted: the cable was out, YES is still to come
                                this.link = l;
                                l = this.asking = null;
                                this.set('confirm', { again: true });
                                return this.portsChanged();
                            }
                            const v = still(await version(l)), library = await this.library(l, 4, still);
                            const now = { ...unit, ...v, library };
                            this.run++;
                            this.release();
                            return (library !== null) === file.digiwerk
                                ? this.set('done', { unit: now, sure: library !== unit.library })
                                : this.set('stopped', { unit: now, why: new Stop('kept') });
                        }
                    } catch (e) {
                        if (e === REPLACED)
                            throw e;                                // else not yet: USB is there before its answers are
                    } finally {
                        if (l)
                            l.close();
                        l = null;
                    }
                }
                await this.clock.sleep(1000);
                still();
            }
        } catch (e) {
            if (e !== REPLACED)
                throw e;
        } finally {
            if (this.asking === run)
                this.asking = null;
        }
    }
}

// ---- the words ----

const RELOAD = "If Elektron Transfer can't find the Digitone now, reload this page first.";

const runs = u => u.library !== null ? `OS ${u.os} with Digiwerk` : /^\d/.test(u.os) ? `OS ${u.os}`
    : u.os ? `a custom OS (${u.os})` : 'an OS it did not name';
const percent = s => Math.floor(100 * s.sent / s.file.size);
const HANG = 'If it stays on SUCCESS! REBOOTING and nothing responds, wait ten seconds, then switch it off and on. ' +
    'The new OS is written by then.';
const NOT_OFF = "Don't switch the Digitone off for a minute. If YES was pressed for the file from before, it may still be " +
    'writing, although its screen looks normal.';
const WHO = {
    transfer: 'Another program is talking to the Digitone, most likely Elektron Transfer. Close it, then try again.',
    library: 'The Sample Library page is connected to the Digitone. Close that tab, then try again.',
    page: 'Another page is connected to the Digitone. Close it, then try again.',
};

/** why it stopped, in a sentence or two */
function reason({ code, who, name, at, size }, file, unit) {
    const there = at === undefined ? '' : ` at ${Math.floor(100 * at / size)} %`;
    switch (code) {
    case 'nomidi': return `This browser can't send over USB. Open this page in Chrome, Edge or Brave on a computer, or ` +
        'use Elektron Transfer.';
    case 'denied': return "The browser doesn't let this page use MIDI devices. Allow it (the icon at the left of the " +
        'address), then try again.';
    case 'tab': return 'Another tab of this page is busy with the Digitone. Use that one, or close it.';
    case 'none': return 'No Digitone found. Connect it over USB and switch it on, then try again.';
    case 'taken': return "The browser can't open the Digitone's MIDI port: another program has it, most likely Elektron " +
        'Transfer. Close it, then try again.';
    case 'other': return WHO[who];
    case 'silent': return "The Digitone doesn't answer. It has to be on its normal screen, not in the STARTUP menu. " +
        'Close Elektron Transfer if it is open, then try again.';
    case 'device': return `That's a ${name}. This page sends to a Digitone II only.`;
    case 'cannot': return "This Digitone's OS doesn't offer updates over USB to this page. Use Elektron Transfer.";
    case 'two': return 'Two Digitone II are connected. Leave only the one you want to send to, then try again.';
    case 'held': return 'The Digitone still has a whole file from before. If it is erasing or writing, wait until it has ' +
        'restarted. If its normal screen is there, try again.';
    case 'early': return 'Stopped, as you asked.';
    case 'hangs': return 'The Digitone stopped answering. It was probably installing the file from before.';
    case 'installed': return 'The Digitone left USB: it was installing the file from before, or the cable came out. Try ' +
        'again when it is back.';
    case 'nostart': return "The Digitone didn't open its OS UPGRADE screen. Press NO on it until its normal screen is " +
        'back, then try again.';
    case 'cancelled': return `Stopped${there}, as you asked.`;
    case 'there': return `It was cancelled on the Digitone${there}.`;
    case 'unplugged': return `The Digitone was disconnected${there}. Connect it again, then try again.`;
    case 'lost': return `The Digitone stopped answering${there}. Check the cable, then try again.`;
    case 'damaged': return `A part of the file kept arriving damaged${there}. Try another cable or USB port.`;
    case 'refused': return `The Digitone refused the file${there}. Try again.`;
    case 'answer': return `The Digitone gave an answer this page doesn't know${there}, so it stopped. Try again.`;
    case 'kept': return `Your Digitone restarted, but it runs ${runs(unit)}: ${file.name} was not installed. Send it ` +
        'again, and press YES when the Digitone asks.';
    default: return `Something went wrong in this page${there}, so it stopped. Please report this.`;
    }
}

/** what the page says to a state: line; more, a sentence or a few; detail, exact, for a report */
export function words(s) {
    const { file, unit, why } = s, name = file && file.name, id = name && name.replace(/\.syx$/, '');
    const detail = unit && `${unit.name}, OS ${unit.os || '?'} (${unit.build || '?'})` +
        (unit.library === null ? '' : `, Digiwerk library ${unit.library}`);
    switch (s.at) {
    case 'backup': return { line: 'Are your projects backed up?',
                            more: ['If not, do that first with Elektron Transfer. Close Transfer before you go on.',
                                   ...(s.touched ? [RELOAD] : []),
                                   ...(file.digiwerk ? [] : ['If USB CONFIG on the Digitone is on USB MULTI/MIDI, pick one of ' +
                                       "Elektron's three choices first."])] };
    case 'asking': return { line: 'Looking for your Digitone.',
                            more: ['If the browser asks, let this page use MIDI devices.'] };
    case 'looking': return { line: 'Looking for your Digitone.', more: [] };
    case 'leftover': return {
        line: 'The Digitone still has a whole file from before.', detail,
        more: ['If it asks “UPGRADE OS NOW?”: YES installs that file. To send this one instead, press NO.',
               'If it is erasing or writing, leave it alone. It restarts by itself.', HANG] };
    case 'waiting': return {
        line: `This page waits ${Math.ceil(s.left / 1000)} s, to be sure that the Digitone isn't writing.`, detail,
        more: ['Keep it switched on, even if its screen looks normal. After that, this page goes on by itself.'] };
    case 'ready': return {
        line: `Digitone II found. It runs ${runs(unit)}.`, detail,
        more: unit.os === '1.12' ? [] : ['We have sent updates only to a Digitone with OS 1.12 so far. Send it anyway?'] };
    case 'sending': return {
        line: `Sending ${name}: ${percent(s)} %`, detail,
        more: ['Leave the cable in and this page open. The Digitone changes nothing until you press YES on it.'] };
    case 'confirm': return {
        line: s.again ? 'The Digitone is back on USB and still has the file.'
            : 'The Digitone has the whole file and has checked it. Now press YES on the Digitone.',
        more: [s.again ? `If it asks “UPGRADE OS NOW?”, YES installs ${id}, NO keeps the OS it has. If it is erasing or ` +
                   'writing, leave it alone.'
                   : `Its screen asks “UPGRADE OS NOW?”. YES installs ${id}, NO keeps the OS it has.`,
               'Keep it switched on until it has restarted by itself. This page waits for it.', HANG] };
    case 'restarting': return {
        line: s.late ? "The Digitone doesn't answer yet."
            : 'The Digitone left USB. If you pressed YES, it is restarting. This page waits for it.',
        more: [HANG, 'If the cable came out, put it back in.'], late: !!s.late };
    case 'done': return {                                   // sure: what answers now is not what was there before
        line: `${s.sure ? 'Done. ' : ''}Your Digitone restarted and answers. It runs ${runs(unit)}.`, detail,
        more: !file.digiwerk ? (s.sure ? [] : ['If you pressed NO, it still runs what it had.'])
            : [s.sure ? `Its start-up animation shows the build's name: ${id}.`
                : `Its start-up animation shows which build that is. If it isn't ${id}, send it again and press YES.`] };
    case 'stopped': {
        const more = [];
        if (why.at !== undefined) {
            more.push(...(why.whole ? ['Nothing was written, unless you pressed YES on the Digitone. In that case keep it ' +
                'switched on until it has restarted.',
                'If it asks “UPGRADE OS NOW?”, it has the whole file after all: YES installs it, NO keeps the OS it has.', HANG]
                : ['Nothing was written: the Digitone keeps the OS it has.']));
            if (why.screen === 'failed' && why.code !== 'there')
                more.push('If it shows UPGRADE FAILED, press NO on it.');
            else if (why.screen === 'open' && !why.whole)
                more.push('If it still shows OS UPGRADE: NO, then YES on the Digitone closes that. Trying again does ' +
                    'too.');
            if (why.who && why.code !== 'other')
                more.push(WHO[why.who]);
        }
        if (why.code === 'early')
            more.push(NOT_OFF);
        if (['installed', 'hangs'].includes(why.code))
            more.push('If nothing on it responds after a minute, switch it off and on. That file is written by then.');
        if (why.code === 'none')            // on Windows a port that is in use isn't listed, until the device comes anew
            more.push('If it is connected, another program may have it: close Elektron Transfer and any other program ' +
                'or page that uses the Digitone. Then pull the USB cable out, put it back in and try again.');
        const where = why.at === undefined ? '' : ` at ${why.at} of ${why.size} bytes`;
        return { line: reason(why, file, unit), more,
                 detail: `${why.code}${where}${why.text && why.text !== why.code ? `: ${why.text}` : ''}` };
    }
    default: return { line: '', more: [] };
    }
}
