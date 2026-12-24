// SPDX-License-Identifier: GPL-2.0-or-later
// fakeunit.js - a stand-in for a Digitone II running the sample library (dn2-cfw notes/SMP10, version 8), in memory:
// the catalog's 64 entries and outlines, the pool's data kept per 512-byte sector only where written (so 400 MB is
// not allocated), the loader's steps taking a few questions each, and the unit's refusals (overlap, alignment, busy,
// order, sum). Faults can be switched on to test the page: lost answers, a +Drive write error, a damaged piece, a
// slot that fails its check at load, the boot guard's "held", a busy loader, an older build (version 7).
// Used by test_library.mjs (a link on a simulated clock) and by library.html?demo=1 (a link on real timers).
import { CMD, ST, STEP, FLAG, SLOTS, ENTRY_BYTES, OUTLINE_BYTES, SECTOR, POOL_START, POOL_END, POOL_DATA, NAME_BYTES,
         VERSION, PIECE_WORDS, parseMessage, answer, buildState, buildEntry, extentOf, sumOf, outlineOf, rateBits,
         nameOf, cleanName } from './smplib.js';

const u32 = (b, o) => ((b[o] << 24) | (b[o + 1] << 16) | (b[o + 2] << 8) | b[o + 3]) >>> 0;
const over = (a, an, b, bn) => a < b + bn && b < a + an;
const CHANGES = new Set([CMD.PUT, CMD.REMOVE, CMD.RENAME, CMD.SWAP, CMD.MOVE, CMD.CLEAR, CMD.END, CMD.WRITE]);

export class FakeUnit {
    // opt: { version (8; 7 answers as sample-store 0.7), held, writePolls (STATUS questions a piece takes), speed
    // (bytes a loader question covers), faults: {...} (below) }
    constructor(opt = {}) {
        this.version = opt.version === undefined ? VERSION : opt.version;
        this.entries = new Array(SLOTS + 1).fill(null);     // [slot] -> { offset, frames, rateBits, sum, name, hz }
        this.outlines = new Array(SLOTS + 1).fill(null);
        this.sectors = new Map();                           // pool sector index -> Uint8Array(512), frames low byte first
        this.seq = 0;
        this.step = STEP.IDLE;
        this.drive = 0;
        this.held = !!opt.held;
        this.loadFailed = false;
        this.failed = new Set();
        this.put = null;            // { slot, entry, outline, received, pending: { wordOff, bytes } | null, polls }
        this.job = null;            // { phases: [{ step, polls, total, left }], end() }
        this.writePolls = opt.writePolls || 2;
        this.speed = opt.speed || 4 * 1024 * 1024;
        // faults: loseAnswers N (every Nth answer lost, the message carried out), loseRequests N (every Nth message
        // lost before it is read), loseCmds (Set of commands whose next answer is lost, once each), driveErrorOnce,
        // corruptOnce (a word of the next piece arrives changed), failAtLoad (Set of slots whose check fails),
        // busyChanges N (the next N changes answered busy), failOnce (a slot fails its check once only)
        this.faults = Object.assign({ loseAnswers: 0, loseRequests: 0, loseCmds: new Set(), driveErrorOnce: false,
                                      corruptOnce: false, failAtLoad: new Set(), busyChanges: 0 }, opt.faults || {});
        this.received = [];         // every message read: { cmd, body }
        this.answered = 0;
        this.requests = 0;
        this.clock = 0;             // the simulated clock of link() (ms)
        this.sleeps = 0;            // sleep() calls (link()'s clock)
        this.onMessage = null;      // (cmd, body) -> void, for tests
        if (this.held)
            this.step = STEP.HELD;
    }

    // ---- the library, set up directly ----

    // a sample put straight into a slot (no messages): { name, frames (Int16Array) | null, frameCount, hz, offset }
    install(slot, s) {
        const frames = s.frames ? s.frames.length : s.frameCount;
        const offset = s.offset !== undefined ? s.offset : this.freePlace(extentOf(frames));
        const sum = s.frames ? sumOf(s.frames) : 0;
        this.entries[slot] = { offset, frames, rateBits: rateBits(s.hz), sum, name: cleanName(s.name), hz: s.hz };
        this.outlines[slot] = s.frames ? outlineOf(s.frames) : new Uint8Array(OUTLINE_BYTES);
        if (s.frames)
            this.writeFrames(offset, s.frames, 0);
        this.seq++;
        return this.entries[slot];
    }

    freePlace(bytes) {
        const ex = this.extents().sort((a, b) => a.offset - b.offset);
        let at = POOL_START;
        for (const e of ex) {
            if (e.offset - at >= bytes)
                return at;
            at = Math.max(at, e.offset + e.bytes);
        }
        return at;
    }

    extents(but = 0) {
        const out = [];
        for (let n = 1; n <= SLOTS; n++)
            if (this.entries[n] && n !== but)
                out.push({ slot: n, offset: this.entries[n].offset, bytes: extentOf(this.entries[n].frames) });
        return out;
    }

    writeFrames(offset, frames, wordOff) {
        for (let i = 0; i < frames.length; i++) {
            const at = offset + 2 * (wordOff + i), k = Math.floor(at / SECTOR);
            let s = this.sectors.get(k);
            if (!s) { s = new Uint8Array(SECTOR); this.sectors.set(k, s); }
            const w = frames[i] & 0xFFFF;
            s[at % SECTOR] = w & 255;
            s[at % SECTOR + 1] = w >> 8;
        }
    }

    // a slot's frames as the +Drive holds them (unwritten sectors read 0)
    framesOf(slot) {
        const e = this.entries[slot];
        return e ? this.readFrames(e.offset, e.frames) : null;
    }

    readFrames(offset, n) {
        const out = new Int16Array(n);
        for (let i = 0; i < n; i++) {
            const at = offset + 2 * i, s = this.sectors.get(Math.floor(at / SECTOR));
            out[i] = s ? ((s[at % SECTOR] | (s[at % SECTOR + 1] << 8)) << 16) >> 16 : 0;
        }
        return out;
    }

    // the data of n bytes from one pool offset to another, as the loader copies it (the sectors only)
    copyBytes(from, to, n) {
        const k0 = from / SECTOR, d = (to - from) / SECTOR, count = n / SECTOR;
        const src = [];
        for (let i = 0; i < count; i++)
            src.push(this.sectors.get(k0 + i) || null);
        for (let i = 0; i < count; i++)
            this.sectors.delete(k0 + i);
        src.forEach((s, i) => { if (s) this.sectors.set(k0 + d + i, s.slice()); });
    }

    // ---- the state ----

    busy() { return !!this.job; }

    state() {
        let flags = 0;
        if (this.put) flags |= FLAG.PUT;
        if (this.put && this.put.pending) flags |= FLAG.WRITING;
        if (this.job) flags |= FLAG.BUSY;
        if (this.held) flags |= FLAG.HELD;
        if (this.loadFailed) flags |= FLAG.LOAD_FAILED;
        const ph = this.job && this.job.phases[0];
        if (ph && ph.step === STEP.MOVING) flags |= FLAG.MOVING;
        const done = ph ? Math.round(ph.total * (1 - ph.left / ph.polls)) : 0;
        return buildState({ version: this.version, flags, step: ph ? ph.step : this.step, drive: this.drive,
                            poolBytes: POOL_DATA, seq: this.seq, received: this.put ? this.put.received : 0,
                            done, total: ph ? ph.total : 0, failed: [...this.failed] });
    }

    oldState() {         // version 7's 24 bytes (smpimage.js's parseReply)
        const b = new Uint8Array(24);
        b[0] = this.version;
        return b;
    }

    // ---- the loader ----

    polls(bytes) { return Math.max(1, Math.ceil(bytes / this.speed)); }

    start(phases, end) {
        this.job = { phases: phases.map(p => ({ ...p, left: p.polls })), end };
    }

    tick() {
        const j = this.job;
        if (!j)
            return;
        const ph = j.phases[0];
        if (--ph.left > 0)
            return;
        if (ph.run)
            ph.run();
        j.phases.shift();
        if (!j.phases.length) {
            this.job = null;
            this.step = j.end ? j.end() : STEP.DONE;
        }
    }

    // the phases of loading the slots `slots` into the sound engine (a full load or one sample after a put or a move)
    loadPhases(slots, full) {
        const bytes = slots.reduce((a, n) => a + (this.entries[n] ? extentOf(this.entries[n].frames) : 0), 0);
        return [
            { step: STEP.WAIT_DSP, polls: 1, total: 0 },
            { step: STEP.LOADING, polls: this.polls(bytes) + 1, total: bytes },
            { step: STEP.CHECKING, polls: 1, total: 0, run: () => {
                for (const n of slots) {
                    const e = this.entries[n];
                    if (!e) continue;
                    const ok = !this.faults.failAtLoad.has(n) && sumOf(this.framesOf(n)) === e.sum;
                    if (ok) this.failed.delete(n); else this.failed.add(n);
                    if (!ok && this.faults.failOnce) this.faults.failAtLoad.delete(n);
                }
                if (full) this.held = false;
            } },
            { step: STEP.DIRECTORY, polls: 1, total: 0 },
        ];
    }

    fullLoad() {
        const slots = [];
        for (let n = 1; n <= SLOTS; n++) if (this.entries[n]) slots.push(n);
        this.failed.clear();
        this.held = false;
        this.loadFailed = false;
        this.start(this.loadPhases(slots, true), () => STEP.DONE);
    }

    commit(then = []) {
        this.start([{ step: STEP.SAVING, polls: 1, total: 0, run: () => { this.seq++; } }, ...then], () => STEP.DONE);
    }

    // power-on as the note's section 3 says (held stays held until LOAD 1)
    powerOn() {
        this.put = null;
        this.job = null;
        if (this.held) { this.step = STEP.HELD; return; }
        this.fullLoad();
    }

    // ---- the messages ----

    // a message's bytes -> the answer's bytes, or null (lost)
    handle(bytes) {
        this.requests++;
        if (this.faults.loseRequests && this.requests % this.faults.loseRequests === 0)
            return null;
        const m = parseMessage(bytes);
        if (!m)
            return null;
        this.received.push(m);
        if (this.onMessage)
            this.onMessage(m.cmd, m.body);
        const out = this.version < 8 ? this.old(m) : this.answer(m);
        this.answered++;
        if (this.faults.loseCmds.has(m.cmd)) {
            this.faults.loseCmds.delete(m.cmd);
            return null;
        }
        if (this.faults.loseAnswers && this.answered % this.faults.loseAnswers === 0)
            return null;
        return out;
    }

    old(m) {
        if (m.cmd === CMD.HELLO || m.cmd === CMD.STATUS)
            return answer(m.cmd, 0, this.oldState());
        return answer(m.cmd, ST.BAD, this.oldState());
    }

    answer(m) {
        const { cmd, body } = m;
        const reply = (status, b) => answer(cmd, status, b || this.state());
        if (cmd === CMD.STATUS && this.put && this.put.pending && --this.put.polls <= 0)
            this.finishPiece();
        if (cmd !== CMD.WRITE)
            this.tick();
        const slotOk = n => n >= 1 && n <= SLOTS;
        if (CHANGES.has(cmd) && cmd !== CMD.WRITE && cmd !== CMD.END && this.faults.busyChanges > 0) {
            this.faults.busyChanges--;
            return reply(ST.BUSY);
        }
        switch (cmd) {
        case CMD.HELLO:
        case CMD.STATUS:
            return reply(ST.OK);
        case CMD.DIR: {
            const [first, count] = body;
            if (body.length !== 2 || !slotOk(first) || count < 1 || count > 8 || first + count - 1 > SLOTS)
                return answer(cmd, ST.BAD, []);
            const out = new Uint8Array(count * ENTRY_BYTES);
            for (let i = 0; i < count; i++) {
                const e = this.entries[first + i];
                if (e) out.set(buildEntry({ ...e, flags: 1 }), i * ENTRY_BYTES);
            }
            return answer(cmd, ST.OK, out);
        }
        case CMD.OUTLINE: {
            if (body.length !== 1 || !slotOk(body[0]))
                return answer(cmd, ST.BAD, []);
            if (!this.entries[body[0]])
                return answer(cmd, ST.NONE, []);
            return answer(cmd, ST.OK, this.outlines[body[0]]);
        }
        case CMD.PUT: {
            if (body.length !== 1 + ENTRY_BYTES + OUTLINE_BYTES || !slotOk(body[0]))
                return reply(ST.BAD);
            if (this.job || this.put)
                return reply(ST.BUSY);
            const slot = body[0], e = body.subarray(1, 1 + ENTRY_BYTES);
            const entry = { offset: u32(e, 4), frames: u32(e, 8), rateBits: u32(e, 12), sum: u32(e, 16),
                            name: nameOf(e.subarray(20, 20 + NAME_BYTES)), hz: u32(e, 36) };
            const bytes = extentOf(entry.frames);
            if (entry.frames < 2 || entry.offset % SECTOR || entry.offset < POOL_START || entry.offset + bytes > POOL_END)
                return reply(ST.ROOM);
            if (this.extents(slot).some(x => over(entry.offset, bytes, x.offset, x.bytes)))
                return reply(ST.ROOM);
            const had = !!this.entries[slot];
            this.entries[slot] = null;
            this.outlines[slot] = null;
            this.failed.delete(slot);
            if (had) this.seq++;
            this.put = { slot, entry, outline: body.slice(1 + ENTRY_BYTES), received: 0, pending: null, polls: 0 };
            return reply(ST.OK);
        }
        case CMD.WRITE: {
            if (!this.put)
                return reply(ST.ORDER);
            if (this.put.pending)
                return reply(ST.BUSY);
            if (body.length < 6 || (body.length - 4) & 1)
                return reply(ST.BAD);
            const wordOff = u32(body, 0), n = (body.length - 4) >> 1, frames = this.put.entry.frames;
            if (n > PIECE_WORDS || wordOff + n > frames)
                return reply(ST.BAD);
            if (wordOff * 2 !== this.put.received)
                return reply(ST.ORDER);
            const words = new Int16Array(n);
            for (let i = 0; i < n; i++)
                words[i] = ((body[4 + 2 * i] << 8) | body[5 + 2 * i]) << 16 >> 16;
            if (this.faults.corruptOnce) {
                this.faults.corruptOnce = false;
                words[n >> 1] ^= 0x0100;
            }
            this.put.pending = { wordOff, words };
            this.put.polls = this.writePolls;
            return reply(ST.OK);
        }
        case CMD.END: {
            if (!this.put)
                return reply(ST.ORDER);
            if (this.put.pending)
                return reply(ST.BUSY);
            const p = this.put, e = p.entry;
            if (p.received < e.frames * 2)
                return reply(ST.ORDER);
            if (sumOf(this.readFrames(e.offset, e.frames)) !== e.sum)
                return reply(ST.SUM);
            this.put = null;
            this.entries[p.slot] = e;
            this.outlines[p.slot] = p.outline;
            const slot = p.slot;
            this.start([{ step: STEP.SAVING, polls: 1, total: 0, run: () => { this.seq++; } }, ...this.loadPhases([slot], false)],
                () => this.failed.has(slot) ? STEP.FAILED : STEP.DONE);
            return reply(ST.OK);
        }
        case CMD.ABORT: {
            if (!this.put)
                return reply(ST.ORDER);
            this.put = null;
            return reply(ST.OK);
        }
        case CMD.REMOVE: {
            if (body.length !== 1 || !slotOk(body[0]))
                return reply(ST.BAD);
            if (this.job || this.put)
                return reply(ST.BUSY);
            if (!this.entries[body[0]])
                return reply(ST.NONE);
            this.entries[body[0]] = null;
            this.outlines[body[0]] = null;
            this.failed.delete(body[0]);
            this.commit([{ step: STEP.DIRECTORY, polls: 1, total: 0 }]);
            return reply(ST.OK);
        }
        case CMD.RENAME: {
            if (body.length !== 1 + NAME_BYTES || !slotOk(body[0]))
                return reply(ST.BAD);
            const name = nameOf(body.subarray(1));
            if (cleanName(name) !== name)
                return reply(ST.BAD);
            if (this.job || this.put)
                return reply(ST.BUSY);
            if (!this.entries[body[0]])
                return reply(ST.NONE);
            this.entries[body[0]] = { ...this.entries[body[0]], name };
            this.commit([{ step: STEP.DIRECTORY, polls: 1, total: 0 }]);
            return reply(ST.OK);
        }
        case CMD.SWAP: {
            const [a, b] = body;
            if (body.length !== 2 || !slotOk(a) || !slotOk(b))
                return reply(ST.BAD);
            if (this.job || this.put)
                return reply(ST.BUSY);
            [this.entries[a], this.entries[b]] = [this.entries[b], this.entries[a]];
            [this.outlines[a], this.outlines[b]] = [this.outlines[b], this.outlines[a]];
            const fa = this.failed.has(a), fb = this.failed.has(b);
            this.failed.delete(a); this.failed.delete(b);
            if (fa) this.failed.add(b);
            if (fb) this.failed.add(a);
            this.commit([{ step: STEP.DIRECTORY, polls: 1, total: 0 }]);
            return reply(ST.OK);
        }
        case CMD.MOVE: {
            if (body.length !== 5 || !slotOk(body[0]))
                return reply(ST.BAD);
            if (this.job || this.put)
                return reply(ST.BUSY);
            const slot = body[0], to = u32(body, 1), e = this.entries[slot];
            if (!e)
                return reply(ST.NONE);
            const bytes = extentOf(e.frames);
            if (to % SECTOR || to < POOL_START || to + bytes > POOL_END)
                return reply(ST.ROOM);
            if (this.extents(slot).some(x => over(to, bytes, x.offset, x.bytes)))
                return reply(ST.ROOM);
            if (to > e.offset && over(to, bytes, e.offset, bytes))
                return reply(ST.ROOM);
            const from = e.offset;
            this.start([
                { step: STEP.MOVING, polls: this.polls(bytes) + 2, total: bytes, run: () => {
                    this.copyBytes(from, to, bytes);
                    this.entries[slot] = { ...this.entries[slot], offset: to };
                } },
                { step: STEP.SAVING, polls: 1, total: 0, run: () => { this.seq++; } },
                ...this.loadPhases([slot], false),
            ], () => this.failed.has(slot) ? STEP.FAILED : STEP.DONE);
            return reply(ST.OK);
        }
        case CMD.CLEAR: {
            if (body.length !== 3 || body[0] !== 0x43 || body[1] !== 0x4C || body[2] !== 0x52)
                return reply(ST.BAD);
            if (this.job || this.put)
                return reply(ST.BUSY);
            this.entries.fill(null);
            this.outlines.fill(null);
            this.failed.clear();
            this.commit([{ step: STEP.DIRECTORY, polls: 1, total: 0 }]);
            return reply(ST.OK);
        }
        case CMD.LOAD: {
            if (!body.length)
                return reply(ST.OK);
            if (body.length !== 1 || body[0] !== 1)
                return reply(ST.BAD);
            if (this.job || this.put)
                return reply(ST.BUSY);
            this.fullLoad();
            return reply(ST.OK);
        }
        default:
            return reply(ST.BAD);
        }
    }

    finishPiece() {
        const p = this.put, w = p.pending;
        p.pending = null;
        if (this.faults.driveErrorOnce) {
            this.faults.driveErrorOnce = false;
            this.drive = -5;
            return;
        }
        this.drive = 0;
        this.writeFrames(p.entry.offset, w.words, w.wordOff);
        p.received += 2 * w.words.length;
    }

    // ---- links ----

    // a link on a simulated clock (the tests): answers at once; receive(ms) with nothing waiting moves the clock on
    // by ms and gives null. now() and sleep() for the page's options; sleeps counts sleep() calls.
    link() {
        const queue = [];
        const unit = this;
        return {
            sent: 0,
            send(bytes) {
                this.sent++;
                queue.length = 0;                   // an answer still waiting is stale: the page asks one thing at a time
                const a = unit.handle(bytes);
                if (a) queue.push(a);
            },
            receive(ms) {
                if (queue.length) return Promise.resolve(queue.shift());
                unit.clock += ms;
                return Promise.resolve(null);
            },
            now: () => unit.clock,
            sleep: ms => { unit.sleeps++; unit.clock += ms; return Promise.resolve(); },
        };
    }

    // a link on real timers (the demo page): an answer arrives after latency(bytes) ms
    timedLink(latency = n => 1 + n / 4000) {
        const queue = [], unit = this;
        let waiter = null;
        return {
            send(bytes) {
                queue.length = 0;
                const a = unit.handle(bytes);
                if (!a) return;
                setTimeout(() => {
                    if (waiter) { const w = waiter; waiter = null; w(a); } else queue.push(a);
                }, latency(bytes.length + a.length));
            },
            receive(ms) {
                if (queue.length) return Promise.resolve(queue.shift());
                return new Promise(resolve => {
                    const t = setTimeout(() => { if (waiter === mine) waiter = null; resolve(null); }, ms);
                    const mine = a => { clearTimeout(t); resolve(a); };
                    waiter = mine;
                });
            },
        };
    }
}

// ---- the demo's samples, made here ----

function synth(n, f) {
    const out = new Int16Array(n);
    for (let i = 0; i < n; i++)
        out[i] = Math.max(-32768, Math.min(32767, Math.round(f(i) * 32767)));
    return out;
}

let seed = 12345;
const noise = () => { seed = (Math.imul(seed, 1103515245) + 12345) >>> 0; return ((seed >>> 8) / 0x800000) - 1; };

export function demoSamples() {
    seed = 12345;
    const r = 48000;
    const kick = synth(r * 0.6, i => {
        const t = i / r, ph = 2 * Math.PI * (45 * t + 160 * 0.03 * (1 - Math.exp(-t / 0.03)));
        return 0.95 * Math.exp(-t / 0.18) * Math.sin(ph);
    });
    let lp = 0;
    const snare = synth(r * 0.4, i => {
        const t = i / r, n = noise();
        lp += 0.5 * (n - lp);
        return 0.6 * Math.exp(-t / 0.09) * (n - lp) + 0.4 * Math.exp(-t / 0.05) * Math.sin(2 * Math.PI * 190 * t);
    });
    let hp = 0, prev = 0;
    const hat = synth(Math.round(44100 * 0.12), i => {
        const t = i / 44100, n = noise();
        hp = 0.7 * (hp + n - prev); prev = n;
        return 0.5 * Math.exp(-t / 0.025) * hp;
    });
    const bass = synth(r * 1.5, i => {
        const t = i / r, f = 55, x = (t * f) % 1;
        return 0.7 * Math.min(1, t / 0.005) * Math.exp(-t / 0.9) * (2 * x - 1) * (0.6 + 0.4 * Math.cos(2 * Math.PI * 3 * t));
    });
    const pad = synth(Math.round(32000 * 4), i => {
        const t = i / 32000, env = Math.min(1, t / 1.2) * Math.min(1, (4 - t) / 1.0);
        return 0.25 * env * [220, 277.18, 329.63, 440.5].reduce((a, f) => a + Math.sin(2 * Math.PI * f * t + Math.sin(t * 0.7)), 0);
    });
    const chirp = synth(r * 2, i => {
        const t = i / r;
        return 0.5 * Math.sin(2 * Math.PI * (200 * t + 400 * t * t)) * (1 - t / 2);
    });
    return [
        { slot: 1, name: 'KICK 808ISH', frames: kick, hz: 48000 },
        { slot: 2, name: 'SNARE', frames: snare, hz: 48000 },
        { slot: 3, name: 'HAT CLOSED', frames: hat, hz: 44100 },
        { slot: 5, name: 'BASS SAW A', frames: bass, hz: 48000 },
        { slot: 9, name: 'PAD AMAJ', frames: pad, hz: 32000 },
        { slot: 10, name: 'CHIRP', frames: chirp, hz: 48000 },
    ];
}

// a unit for the demo page: the samples above with a gap between some of them; `full` fills most of the pool with
// silent samples so that making room (moving samples) can be tried. faults: names from the page's address
export function demoUnit(opt = {}) {
    const u = new FakeUnit({ version: opt.old ? 7 : VERSION, held: !!opt.held, speed: opt.speed || 2 * 1024 * 1024,
                             faults: opt.faults });
    let at = POOL_START;
    for (const s of demoSamples()) {
        u.install(s.slot, { ...s, offset: at });
        at += extentOf(s.frames.length) + (s.slot === 2 ? 64 * SECTOR : 0);
    }
    if (opt.full) {
        // silent samples of 20 MiB with 3 MiB between them to the end of the pool: no gap much larger than 16 MiB,
        // about 80 MB free in all
        const bytes = 20 * 1024 * 1024, gap = 3 * 1024 * 1024;
        at = 0x01000000;
        for (let slot = 20; slot <= SLOTS && at + bytes <= POOL_END; slot++) {
            u.install(slot, { name: `LONG ${slot - 19}`, frameCount: bytes / 2, hz: 48000, offset: at });
            at += bytes + gap;
        }
    }
    for (const n of opt.failAtLoad || [])
        u.faults.failAtLoad.add(n);
    u.faults.failOnce = true;           // sent again, it passes
    if (!opt.held && opt.load)
        u.powerOn();
    return u;
}
