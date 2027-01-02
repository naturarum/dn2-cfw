// SPDX-License-Identifier: GPL-2.0-or-later
// drivefake.js - a stand-in for a Digitone II with the +Drive library (dn2-cfw notes/SMP16, message version 11, and 10 without
// multi-samples), in memory: the library's samples and folders, the loaded project's 1,016 + 127 slots, projects to switch between,
// and the loader's work (saving, loading, checking) taking its time. It answers as sample-store 1.3 does (its smps_sysex), its
// refusals included. Faults can be switched on: lost answers and messages, a +Drive that refuses a piece or the last
// step, a damaged piece, samples whose check fails, the boot guard's "held", a library not read yet, other versions.
// Used by test_drivelib.mjs (a link on a simulated clock) and by drive.html?demo (a link on real timers).
import { CMD, ST, FLAG, STEP, SLOT, VERSION, WITHOUT_MULTI, SLOTS, ALL_SLOTS, MULTI, slotKind, preparePack, FOLDERS, NUM_MAX, OUTLINE_BYTES, STATE_BYTES, ENTRY_BYTES, PUT_BYTES, SOUND_BYTES, PLACE, PIECE_WORDS,
         READ_WORDS, MIN_FRAMES, MAX_FRAMES, parseMessage, answer, buildState, buildEntry, buildRecord, extentOf, rateBits, sumOf,
         outlineOf, idOf, slotOk } from './drivelib.js';
import { demoSamples } from './fakeunit.js';
import { buildPack, zonesOfNames, MAGIC } from './msmsfz.js';

const u16 = (b, o) => (b[o] << 8) | b[o + 1];
const u32 = (b, o) => ((b[o] << 24) | (b[o + 1] << 16) | (b[o + 2] << 8) | b[o + 3]) >>> 0;
const nameAt = (b, o, n) => { let s = ''; for (let i = o; i < o + n && b[i] >= 32 && b[i] <= 126; i++) s += String.fromCharCode(b[i]); return s; };
const placeOf = frames => Math.ceil(extentOf(frames) / PLACE) * PLACE;
const READS = new Set([CMD.LIB, CMD.FOLDERS, CMD.SLOTS, CMD.SLOT, CMD.OUTLINE, CMD.READ]);

export class FakeDrive {
    // opt: { version, held, unread (ms until the library is read), totalBytes, others (bytes of other firmwares' samples), loadSpeed (bytes a ms), pieceMs, faults, now }
    constructor(opt = {}) {
        this.version = opt.version === undefined ? VERSION : opt.version;
        this.samples = new Map();           // number -> { kind, folder, sector, frames, hz, rateBits, sum, id, name, birth, beats, outline, data }
        this.folders = new Map();           // number -> { parent, name }
        this.list = new Array(ALL_SLOTS).fill(null);    // n -> { number, isId, mark, frames, hz, name }
        this.projects = [];                 // saved ones: { slot, name, list }
        this.project = { slot: -1, name: 'NEW PROJECT' };
        this.revLib = 1; this.revSlots = 1; this.generation = 1;
        this.nextNumber = 1; this.nextBirth = 1; this.nextSector = 0x8c0000;
        this.totalBytes = opt.totalBytes || 18979225600;        // 0.7.1's
        this.usedBytes = Math.ceil((opt.others || 0) / PLACE) * PLACE;
        this.loadSpeed = opt.loadSpeed || 20000;
        this.pieceMs = opt.pieceMs || 4;
        this.held = !!opt.held;
        this.unread = opt.unread || 0;      // ms from now
        this.driveDead = false;             // no +Drive at power-on
        this.locked = false;                // a list of others that it cannot read: nothing is written
        this.drive = 0;                     // its last result
        this.put = null;                    // { entry, number, outline, data, received, sum, pending, finish }
        this.sound = new Map();             // number -> bytes in the sound memory
        this.bad = new Set(); this.noRoom = new Set();
        this.job = null; this.dirty = false; this.dspReady = false; this.done = 0; this.total = 0; this.loading = 0;
        // faults: loseAnswers N (every Nth lost, the message carried out), loseRequests N, loseCmds (a Set: their next answer
        // lost), lateCmds (a Set: their next answer comes after its wait is over), driveErrors N (the next N pieces refused),
        // finishErrors N, corruptOnce, failAtLoad (Set of numbers), busy N (the next N PUTs answered busy)
        this.faults = { loseAnswers: 0, loseRequests: 0, loseCmds: new Set(), lateCmds: new Set(), driveErrors: 0, finishErrors: 0,
                        corruptOnce: false, failAtLoad: new Set(), busy: 0, ...opt.faults };
        this.t = 0;                         // the simulated clock (ms)
        this.now = opt.now || (() => this.t);
        this.readAt = this.now() + this.unread;
        this.received = [];                 // every message read: { cmd, body }
        this.requests = 0; this.answers = 0;
        this.onMessage = null;
    }

    // ---- set up directly ----
    addFolder(name, parent = 0) {
        let n = 1;
        while (this.folders.has(n)) n++;
        this.folders.set(n, { parent, name });
        this.revLib++;
        return n;
    }

    // a multi-sample: a pack of msmsfz.js
    addPack(pack, name, folder = 0) { const p = preparePack(pack, name); return this.addSample({ kind: MULTI, name: p.name, frames: p.frames, hz: p.hz, rate: 48000, folder, outline: p.outline }); }

    // s: { name, frames (Int16Array) | count (a made-up tone), hz, folder, noId (one of 0.6's: its id is worked out when it is loaded) }
    addSample(s) {
        const count = s.frames ? s.frames.length : s.count, number = this.newNumber();
        const e = { kind: s.kind || 1, folder: s.folder || 0, sector: this.nextSector, frames: count, hz: s.hz || 48000, rateBits: rateBits(s.rate || s.hz || 48000),
                    sum: s.frames ? sumOf(s.frames) : (count * 7919 + number * 104729) >>> 0, id: s.noId ? 0 : s.frames ? idOf(s.frames) : (count * 6151 + number * 7919) >>> 0, name: s.name, birth: this.nextBirth++, beats: 0,
                    outline: s.outline || (s.frames ? outlineOf(s.frames) : null), data: s.frames || null };
        this.nextSector += placeOf(count) / 512;
        this.usedBytes += placeOf(count);
        this.samples.set(number, e);
        this.revLib++;
        return number;
    }

    setSlot(n, number) {
        const e = number && this.samples.get(number);
        this.list[n] = e ? { number, isId: !!e.id, mark: e.id || e.sum, frames: e.frames, hz: e.hz, name: e.name.slice(0, 16) } : null;
        this.revSlots++;
    }

    newNumber() {
        for (let i = 0, n = this.nextNumber; i < NUM_MAX; i++, n++) {
            if (n > NUM_MAX) n = 1;
            if (!this.samples.has(n) && !(this.put && this.put.number === n)) { this.nextNumber = n + 1; return n; }
        }
        return 0;
    }

    // a sample's words from `at`, `n` of them; one without data is a tone
    words(e, at, n) {
        if (e.data)
            return e.data.subarray(at, at + n);
        const out = new Int16Array(n), f = 60 + e.birth * 7 % 700;
        for (let i = 0; i < n; i++)
            out[i] = Math.round(12000 * Math.sin(2 * Math.PI * f * (at + i) / e.hz) * (1 - (at + i) / e.frames));
        return out;
    }

    outline(e) {
        if (e.outline)
            return e.outline;
        const out = new Uint8Array(OUTLINE_BYTES), k = 3 + e.birth % 9;
        for (let c = 0; c < 128; c++) {
            const a = Math.round(100 * Math.exp(-c / (12 * k)) * (0.6 + 0.4 * Math.abs(Math.sin(c * k / 23))));
            out[2 * c] = -a & 255;
            out[2 * c + 1] = a;
        }
        return out;
    }

    // ---- the OS: projects and power ----
    numberFor(r) {
        const is = e => e && e.frames === r.frames && (r.isId ? e.id : e.sum) === r.mark;
        if (is(this.samples.get(r.number))) return r.number;
        for (const [n, x] of this.samples) if (is(x)) return n;
        return 0;
    }
    install(list, project) {
        this.list = list.map(r => r && { ...r, number: this.numberFor(r) });
        this.project = project;
        this.revSlots++;
        this.generation++;
        this.held = false;
        this.kick();
    }
    save(slot, name) {
        this.projects = this.projects.filter(p => p.slot !== slot);
        this.projects.push({ slot, name, list: this.list.map(r => r && { ...r }) });
        this.project = { slot, name };
    }
    open(slot) { const p = this.projects.find(x => x.slot === slot); this.install(p.list, { slot: p.slot, name: p.name }); }
    newProject() { this.install(new Array(ALL_SLOTS).fill(null), { slot: -1, name: 'NEW PROJECT' }); }
    powerOn(opt = {}) {
        this.put = null; this.job = null; this.dirty = false; this.dspReady = false; this.loading = 0; this.drive = 0;
        this.sound.clear(); this.bad.clear(); this.noRoom.clear();
        this.held = !!opt.held;
        this.unread = opt.unread || 0;
        this.readAt = this.now() + this.unread;
        this.kick();
    }

    // ---- the loader, on the clock ----
    named() { const s = new Set(); for (const r of this.list) if (r && r.number) s.add(r.number); return s; }
    soundOf(set) { let b = 0; for (const n of set) { const e = this.samples.get(n); if (e && e.kind <= MULTI) b += extentOf(e.frames); } return b; }
    lacking() { return [...this.named()].filter(n => !this.sound.has(n) && !this.bad.has(n) && !this.noRoom.has(n)); }

    kick() {
        this.noRoom.clear();
        for (const n of this.sound.keys()) if (!this.named().has(n)) this.sound.delete(n);
        this.done = 0;
        this.total = this.soundOf(this.lacking());
        if (!this.job)
            this.job = this.next(this.now());
    }

    next(t) {
        if (this.dirty)
            return { step: STEP.SAVING, until: t + 25, end: () => { this.dirty = false; } };
        if (this.held)
            return null;
        if (!this.dspReady)
            return { step: STEP.WAIT_DSP, until: t + 200, end: () => { this.dspReady = true; } };
        for (;;) {
            const number = this.lacking()[0];
            if (!number)
                return null;
            const e = this.samples.get(number), bytes = extentOf(e.frames);
            let used = 0;
            for (const b of this.sound.values()) used += b;
            if (used + bytes > SOUND_BYTES) { this.noRoom.add(number); continue; }
            this.loading = number;
            return { step: STEP.LOADING, from: t, until: t + bytes / this.loadSpeed, bytes, end: () => {
                this.done += bytes;
                return { step: STEP.CHECKING, until: this.job.until + 3, end: () => {
                    this.loading = 0;
                    if (!this.samples.has(number)) return null;
                    if (this.faults.failAtLoad.has(number) || (e.data && (e.id ? idOf(e.data) !== e.id : sumOf(e.data) !== e.sum))) { this.bad.add(number); return null; }
                    if (!e.id && e.data) { e.id = idOf(e.data); this.revLib++; this.dirty = true; }
                    this.sound.set(number, bytes);
                    return { step: STEP.DIRECTORY, until: this.job.until + 2, end: () => null };
                } };
            } };
        }
    }

    advance() {
        const t = this.now(), p = this.put;
        if (p && p.pending && t >= p.pending.until) this.finishPiece();
        if (p && p.finish && t >= p.finish) this.finishPut();
        while (this.job && t >= this.job.until) {
            const at = this.job.until;
            this.job = this.job.end() || this.next(at);
        }
    }

    finishPiece() {
        const p = this.put, w = p.pending;
        p.pending = null;
        if (this.faults.driveErrors > 0) { this.faults.driveErrors--; this.drive = -5; return; }
        this.drive = 0;
        p.data.set(w.words, w.word);
        p.sum = (p.sum + w.sum) >>> 0;
        p.id = idOf(w.words, p.id);
        p.received = 2 * (w.word + w.words.length);
    }

    finishPut() {
        const p = this.put;
        p.finish = 0;
        if (this.faults.finishErrors > 0) { this.faults.finishErrors--; this.drive = -5; return; }
        this.samples.set(p.number, { ...p.entry, birth: this.nextBirth++, outline: p.outline, data: p.data });
        this.revLib++;
        this.bad.delete(p.number);
        for (const r of this.list)              // slots that miss it by its id have it again
            if (r && !r.number && r.mark === (r.isId ? p.entry.id : p.entry.sum) && r.frames === p.entry.frames) { r.number = p.number; this.revSlots++; }
        this.put = null;
        this.changed();
    }

    changed() { this.dirty = true; this.kick(); }

    // ---- the state ----
    slotState(n) {
        const r = this.list[n];
        return !r ? SLOT.EMPTY : !r.number ? SLOT.MISSING : this.sound.has(r.number) ? SLOT.LOADED : this.bad.has(r.number) ? SLOT.BAD
            : this.noRoom.has(r.number) ? SLOT.NOROOM : this.loading === r.number ? SLOT.LOADING : SLOT.WAITING;
    }

    state() {
        const j = this.job, p = this.put, unread = this.driveDead || this.now() < this.readAt;
        const part = j && j.step === STEP.LOADING ? Math.min(j.bytes, (this.now() - j.from) * this.loadSpeed) : 0;
        return buildState({ version: this.version,
            flags: (p ? FLAG.PUT : 0) | (p && (p.pending || p.finish) ? FLAG.WRITING : 0) | (j ? FLAG.BUSY : 0) | (this.held ? FLAG.HELD : 0)
                | (this.drive || this.driveDead || this.locked ? FLAG.DRIVE : 0) | (unread ? FLAG.UNREAD : 0),
            step: j ? j.step : 0, drive: this.locked ? -20 : this.driveDead ? -1 : this.drive, revLib: this.revLib, revSlots: this.revSlots,
            freeBytes: this.totalBytes - this.usedBytes, totalBytes: this.totalBytes, samples: this.samples.size, folders: this.folders.size,
            received: p ? p.received : 0, done: this.done + part, total: this.total, soundUsed: this.soundOf(this.named()),
            soundTotal: SOUND_BYTES, projectSlot: this.project.slot, slotsUsed: this.list.slice(0, SLOTS).filter(Boolean).length, projectName: this.project.name, generation: this.generation });
    }

    // ---- the messages ----

    // a message's bytes -> the answer's, or null (lost)
    handle(bytes) {
        this.requests++;
        if (this.faults.loseRequests && this.requests % this.faults.loseRequests === 0)
            return null;
        const m = parseMessage(bytes);
        if (!m)
            return null;
        this.advance();
        this.received.push(m);
        if (this.onMessage)
            this.onMessage(m.cmd, m.body);
        if (this.version !== VERSION && this.version !== WITHOUT_MULTI) {
            const b = new Uint8Array(this.version >= VERSION ? STATE_BYTES : 32);
            b[0] = this.version;
            return answer(m.cmd, 0, b);
        }
        const out = this.reply(m.cmd, m.body);
        this.answers++;
        if (this.faults.loseCmds.delete(m.cmd))
            return null;
        return this.faults.loseAnswers && this.answers % this.faults.loseAnswers === 0 ? null : out;
    }

    reply(cmd, b) {
        const st = (status, number) => {
            const s = this.state();
            return answer(cmd, status, number === undefined ? s : Uint8Array.from([...s, number >> 8, number & 255]));
        };
        if (cmd === CMD.HELLO || cmd === CMD.STATUS)
            return st(ST.OK);
        if (this.driveDead || this.now() < this.readAt)
            return st(this.driveDead ? ST.DRIVE : ST.BUSY);
        if (this.locked && cmd === CMD.PUT)
            return st(ST.DRIVE);
        if (READS.has(cmd))
            return this.read(cmd, b);
        const p = this.put;
        switch (cmd) {
        case CMD.PUT: {
            const r = this.openPut(b);
            return typeof r === 'object' ? st(ST.OK, r.number) : st(r);
        }
        case CMD.WRITE:
            return st(this.write(b));
        case CMD.END:
            if (p && (p.pending || p.finish)) return st(ST.BUSY);
            if (!p || p.received !== 2 * p.entry.frames) return st(ST.ORDER);
            if (p.sum !== p.entry.sum || p.id !== p.entry.id) return st(ST.SUM);
            p.finish = this.now() + this.pieceMs;
            return st(ST.OK, p.number);
        case CMD.ABORT:
            if (p && (p.pending || p.finish)) return st(ST.BUSY);
            if (p) { this.usedBytes -= placeOf(p.entry.frames); this.put = null; }
            return st(ST.OK);
        case CMD.LOAD:
            if (b.length && b[0] === 1) { this.held = false; this.bad.clear(); this.kick(); }
            return st(ST.OK);
        case CMD.CLEAR:
            if (b.length !== 4 || u32(b, 0) !== 0x434c5235) return st(ST.BAD);
            if (p) return st(ST.BUSY);
            for (const n of [...this.samples.keys()]) this.drop(n);
            this.folders.clear();
            this.revLib++;
            this.changed();
            return st(ST.OK);
        case CMD.ASSIGN: case CMD.SWAP: case CMD.RENAME: case CMD.FILE: case CMD.REMOVE: case CMD.MKDIR: case CMD.RENDIR: case CMD.MVDIR: case CMD.RMDIR: {
            const r = this.change(cmd, b);
            if (typeof r === 'number' && r !== ST.OK) return st(r);
            if (cmd === CMD.ASSIGN) this.held = false;
            this.changed();
            return st(ST.OK, typeof r === 'object' ? r.number : undefined);
        }
        default:
            return answer(cmd, ST.BAD);
        }
    }

    read(cmd, b) {
        const ok = body => answer(cmd, ST.OK, body), no = s => answer(cmd, s), num = b.length >= 2 ? u16(b, 0) : 0, e = this.samples.get(num);
        if (cmd === CMD.LIB) {
            const most = b.length >= 3 ? b[2] : 0;
            if (num < 1 || most < 1 || most > 14) return no(ST.BAD);
            if (this.sortedAt !== this.revLib) { this.sorted = [...this.samples.keys()].sort((x, y) => x - y); this.sortedAt = this.revLib; }
            let i = 0, z = this.sorted.length;
            while (i < z) { const m = (i + z) >> 1; if (this.sorted[m] < num) i = m + 1; else z = m; }
            const some = this.sorted.slice(i, i + most), next = this.sorted[i + most] || 0, out = new Uint8Array(3 + ENTRY_BYTES * some.length);
            out.set([next >> 8, next & 255, some.length]);
            some.forEach((n, k) => out.set(buildEntry({ ...this.samples.get(n), number: n }), 3 + ENTRY_BYTES * k));
            return ok(out);
        }
        if (cmd === CMD.FOLDERS) {
            const all = [...this.folders.keys()].sort((x, y) => x - y).filter(n => n >= num), some = all.slice(0, 28), next = all[28] || 0;
            const out = new Uint8Array(3 + 28 * some.length);
            out.set([next >> 8, next & 255, some.length]);
            some.forEach((n, k) => { const f = this.folders.get(n), at = 3 + 28 * k; out.set([n >> 8, n & 255, f.parent >> 8, f.parent & 255], at);
                for (let i = 0; i < Math.min(24, f.name.length); i++) out[at + 4 + i] = f.name.charCodeAt(i); });
            return ok(out);
        }
        if (cmd === CMD.SLOTS) {
            const all = this.version >= VERSION ? ALL_SLOTS : SLOTS, first = b.length >= 3 ? num : all, count = b.length >= 3 ? b[2] : 0;
            if (count < 1 || count > 128 || first + count > all) return no(ST.BAD);
            const out = new Uint8Array(2 + 4 * count);
            out.set([first >> 8, first & 255]);
            for (let k = 0; k < count; k++) {
                const r = this.list[first + k];
                if (r) out.set([r.number >> 8, r.number & 255, this.slotState(first + k), 1], 2 + 4 * k);
            }
            return ok(out);
        }
        if (cmd === CMD.SLOT)
            return slotOk(num) ? ok(buildRecord(this.list[num], this.slotState(num))) : no(ST.BAD);
        if (!e)
            return no(ST.NONE);
        if (cmd === CMD.OUTLINE)
            return ok(Uint8Array.from([num >> 8, num & 255, ...this.outline(e)]));
        const at = b.length >= 8 ? u32(b, 2) : 0, n = b.length >= 8 ? u16(b, 6) : 0;
        if (n < 1 || n > READ_WORDS || at + n > e.frames) return no(ST.BAD);
        const w = this.words(e, at, n), out = new Uint8Array(6 + 2 * n);
        out.set(b.subarray(0, 6));
        for (let i = 0; i < n; i++) { out[6 + 2 * i] = w[i] & 255; out[7 + 2 * i] = (w[i] >> 8) & 255; }
        return ok(out);
    }

    openPut(b) {
        if (b.length !== PUT_BYTES) return ST.BAD;
        const p = this.put;
        if (p && !p.pending && !p.finish && !p.received && p.body.every((x, i) => x === b[i])) return p;      // the same again: its answer was lost
        if (p) return ST.BUSY;
        if (this.faults.busy > 0) { this.faults.busy--; return ST.BUSY; }
        const e = { kind: u16(b, 0), folder: u16(b, 2), frames: u32(b, 4), rateBits: u32(b, 8), sum: u32(b, 12), hz: u32(b, 16),
                    name: nameAt(b, 20, 24), beats: u16(b, 44), id: u32(b, 302), sector: this.nextSector };
        if ((e.kind !== 1 && !(e.kind === MULTI && this.version >= VERSION && e.frames >= 48)) || (e.folder && !this.folders.has(e.folder)) || e.frames < MIN_FRAMES || e.frames > MAX_FRAMES || !e.rateBits)
            return ST.BAD;
        if (placeOf(e.frames) > this.totalBytes - this.usedBytes) return ST.ROOM;
        const number = this.newNumber();
        if (!number) return ST.FULL;
        this.usedBytes += placeOf(e.frames);
        this.nextSector += placeOf(e.frames) / 512;
        this.put = { entry: e, number, body: b.slice(), outline: b.slice(46, 302), data: new Int16Array(e.frames), received: 0, sum: 0, id: 0, pending: null, finish: 0 };
        return this.put;
    }

    write(b) {
        const p = this.put, at = b.length >= 4 ? u32(b, 0) : -1, n = (b.length - 4) >> 1;
        if (p && (p.pending || p.finish)) return ST.BUSY;
        if (!p || b.length < 6 || b.length & 1 || n > PIECE_WORDS) return ST.BAD;
        if (p.received && 2 * (at + n) === p.received) return ST.OK;        // the piece just taken, sent again
        if (2 * at !== p.received || at + n > p.entry.frames) return ST.ORDER;
        if (at & 255 || (n & 255 && at + n !== p.entry.frames)) return ST.BAD;
        const words = new Int16Array(n);
        for (let i = 0; i < n; i++) words[i] = u16(b, 4 + 2 * i);
        if (p.entry.kind === MULTI && !at && (n < 48 || ((words[0] & 0xffff) | (words[1] & 0xffff) << 16) !== MAGIC || ((words[6] & 0xffff) | (words[7] & 0xffff) << 16) > 2 * p.entry.frames)) return ST.BAD;
        if (this.faults.corruptOnce) { this.faults.corruptOnce = false; words[n >> 1] ^= 0x100; }
        p.pending = { until: this.now() + this.pieceMs, word: at, words, sum: sumOf(words) };
        return ST.OK;
    }

    drop(number) {
        const e = this.samples.get(number);
        this.usedBytes -= placeOf(e.frames);
        this.samples.delete(number);
        this.sound.delete(number);
        this.bad.delete(number);
        this.revLib++;
        for (const r of this.list) if (r && r.number === number) { r.number = 0; this.revSlots++; }
    }

    // -> a status, or { number }
    change(cmd, b) {
        const x = i => u16(b, i), a = b.length >= 2 ? x(0) : 0xffff, c = b.length >= 4 ? x(2) : 0xffff;
        const folderOk = f => f === 0 || this.folders.has(f);
        if (cmd === CMD.ASSIGN) {
            if (b.length < 4 || b.length & 3 || b.length > 256) return ST.BAD;
            const want = new Map(this.list.map((r, n) => [n, r ? r.number : 0]));
            for (let i = 0; i < b.length; i += 4) {
                if (!slotOk(x(i)) || (x(i) >= SLOTS && this.version < VERSION)) return ST.BAD;
                const number = x(i + 2);
                if (number && !(this.samples.has(number) && this.samples.get(number).kind === slotKind(x(i)))) return ST.NONE;
                want.set(x(i), number);
            }
            if (this.soundOf(new Set(want.values())) > SOUND_BYTES) return ST.ROOM;
            for (let i = 0; i < b.length; i += 4) this.setSlot(x(i), x(i + 2));
            return ST.OK;
        }
        if (cmd === CMD.SWAP) {
            if (b.length !== 4 || !slotOk(a) || !slotOk(c) || a === c || slotKind(a) !== slotKind(c)) return ST.BAD;
            [this.list[a], this.list[c]] = [this.list[c], this.list[a]];
            this.revSlots += 2;
            return ST.OK;
        }
        if (cmd === CMD.RENAME) {
            if (b.length !== 26) return ST.BAD;
            const e = this.samples.get(a);
            if (!e) return ST.NONE;
            e.name = nameAt(b, 2, 24);
            this.revLib++;
            for (const r of this.list) if (r && r.number === a) { r.name = e.name.slice(0, 16); this.revSlots++; }
            return ST.OK;
        }
        if (cmd === CMD.FILE || cmd === CMD.REMOVE) {
            const from = cmd === CMD.FILE ? 2 : 0, numbers = [];
            if (b.length < from + 2 || b.length & 1 || b.length > from + 256 || (from && !folderOk(a))) return ST.BAD;
            for (let i = from; i < b.length; i += 2) numbers.push(x(i));
            if (numbers.some(n => !this.samples.has(n))) return ST.NONE;
            for (const n of numbers)
                if (from) { this.samples.get(n).folder = a; this.revLib++; } else if (this.samples.has(n)) this.drop(n);
            return ST.OK;
        }
        if (cmd === CMD.MKDIR) {
            if (b.length !== 26 || !folderOk(a)) return ST.BAD;
            if (this.folders.size >= FOLDERS - 1) return ST.FULL;
            return { number: this.addFolder(nameAt(b, 2, 24), a) };
        }
        const f = this.folders.get(a);
        if (!f) return ST.NONE;
        if (cmd === CMD.RENDIR) {
            if (b.length !== 26) return ST.BAD;
            f.name = nameAt(b, 2, 24);
        } else if (cmd === CMD.MVDIR) {
            if (b.length !== 4 || !folderOk(c)) return ST.BAD;
            for (let i = c, k = 0; i && k < FOLDERS; i = this.folders.get(i).parent, k++) if (i === a) return ST.BAD;
            f.parent = c;
        } else {
            if (b.length !== 2) return ST.BAD;
            if ([...this.folders.values()].some(y => y.parent === a) || [...this.samples.values()].some(y => y.folder === a)) return ST.NOTEMPTY;
            this.folders.delete(a);
        }
        this.revLib++;
        return ST.OK;
    }

    // ---- links ----

    // on the simulated clock: a message takes a millisecond, a wait for an answer that does not come moves the clock on
    link() {
        const unit = this, queue = [], late = [];
        return {
            send(bytes) {
                unit.t += 1;
                queue.length = 0;
                while (late.length) queue.push(late.shift());
                const cmd = bytes[5], a = unit.handle(bytes);
                if (a) (unit.faults.lateCmds.delete(cmd) ? late : queue).push(a);
            },
            receive(ms) {
                if (queue.length) return Promise.resolve(queue.shift());
                unit.t += ms;
                return Promise.resolve(null);
            },
            now: () => unit.t,
            sleep: ms => { unit.t += ms; return Promise.resolve(); },
        };
    }

    // on real timers (the demo)
    timedLink(latency = n => 1 + n / 4000) {
        const queue = [], unit = this;
        let waiter = null;
        return {
            send(bytes) {
                queue.length = 0;
                const a = unit.handle(bytes);
                if (a) setTimeout(() => { if (waiter) { const w = waiter; waiter = null; w(a); } else queue.push(a); }, latency(bytes.length + a.length));
            },
            receive(ms) {
                if (queue.length) return Promise.resolve(queue.shift());
                return new Promise(resolve => {
                    const mine = a => { clearTimeout(t); resolve(a); }, t = setTimeout(() => { if (waiter === mine) waiter = null; resolve(null); }, ms);
                    waiter = mine;
                });
            },
        };
    }
}

// ---- the demo's Digitone ----

const made = (seconds, hz, f) => Int16Array.from({ length: Math.round(seconds * hz) }, (_, i) => Math.max(-32768, Math.min(32767, Math.round(32767 * f(i / hz)))));

function drums() {
    let seed = 99;
    const noise = () => { seed = (Math.imul(seed, 1103515245) + 12345) >>> 0; return (seed >>> 8) / 0x800000 - 1; };
    const kick = (f, d) => made(4 * d, 48000, t => 0.95 * Math.exp(-t / d) * Math.sin(2 * Math.PI * (f * t + 4 * (1 - Math.exp(-t / 0.03)))));
    const hit = (f, d, n) => made(5 * d, 44100, t => Math.exp(-t / d) * (n * noise() + (1 - n) * Math.sin(2 * Math.PI * f * t)) * 0.8);
    return { KICKS: { 'KICK LONG': kick(42, 0.3), 'KICK SHORT': kick(55, 0.09), 'KICK DEEP': kick(34, 0.4) },
             SNARES: { 'SNARE TIGHT': hit(210, 0.05, 0.7), 'SNARE BIG': hit(180, 0.14, 0.8), RIM: hit(900, 0.02, 0.2) },
             HATS: { 'HAT 1': hit(6000, 0.03, 0.95), 'HAT 2': hit(7000, 0.05, 0.9), 'HAT OPEN': hit(6500, 0.2, 0.95) } };
}

// two multi-samples: struck strings in two velocity layers, and the drums a key each
function packs() {
    const audio = new Map(), zones = [], tone = (f, v) => made(1.6, 32000, t => (v ? 0.8 : 0.35) * Math.exp(-t * (v ? 2.2 : 3.2)) * Math.min(1, t * 400)
        * [1, 2, 3, 4.01, 5.02].slice(0, v ? 5 : 2).reduce((a, k) => a + Math.sin(2 * Math.PI * f * k * t) / (k * k), 0) / 1.6);
    const mono = x => Float32Array.from(x, y => y / 32768);
    for (let root = 33; root <= 93; root += 6)
        for (const v of [0, 1]) {
            const sample = `STRING ${root} ${v}`;
            audio.set(sample, { mono: mono(tone(440 * 2 ** ((root - 69) / 12), v)), hz: 32000 });
            zones.push({ sample, lo: root === 33 ? 0 : root - 2, hi: root === 93 ? 127 : root + 3, vlo: v ? 80 : 0, vhi: v ? 127 : 79, root, tune: 0, track: 1, volume: 0, offset: 0, end: null, loopMode: '', loopStart: null, loopEnd: null, seq: null, rand: null });
        }
    const kit = new Map(Object.values(drums()).flatMap(Object.entries).map(([n, x]) => [n, { mono: mono(x), hz: 48000 }]));
    return [['STRUCK STRINGS', buildPack('STRUCK STRINGS', zones, audio)], ['KIT ONE KEY EACH', buildPack('KIT', zonesOfNames([...kit.keys()]).zones, kit)]];
}

// opt: { version, held, unread, big (16,000 samples in 500 folders), faults, now }
export function demoDrive(opt = {}) {
    const u = new FakeDrive({ loadSpeed: 700, ...opt });
    const old = u.addFolder('FROM 0.6'), at = {};
    for (const s of demoSamples()) at[s.slot] = u.addSample({ ...s, folder: old, noId: true });
    const top = u.addFolder('DRUMS'), nums = [];
    for (const [name, set] of Object.entries(drums())) {
        const f = u.addFolder(name, top);
        for (const [n, frames] of Object.entries(set)) nums.push(u.addSample({ name: n, frames, hz: name === 'KICKS' ? 48000 : 44100, folder: f }));
    }
    const tones = u.addFolder('TONES');
    for (const [name, f] of [['SINE C2', 65.4], ['SINE C3', 130.8], ['SINE C4', 261.6]])
        u.addSample({ name, frames: made(1.2, 48000, t => 0.6 * Math.sin(2 * Math.PI * f * t) * Math.min(1, (1.2 - t) * 8)), folder: tones });
    const drone = u.addSample({ name: 'DRONE 40 SECONDS', frames: made(40, 48000, t => 0.4 * Math.sin(2 * Math.PI * 55 * t) * (1 + 0.3 * Math.sin(t)) * Math.min(1, (40 - t) / 4)), folder: tones });
    const gone = u.addSample({ name: 'VOICE TAKE 3', frames: made(1.9, 48000, t => 0.5 * Math.sin(2 * Math.PI * (180 + 20 * Math.sin(9 * t)) * t) * Math.exp(-t)) });
    const multi = u.version >= VERSION ? packs().map(([name, pack], i) => u.addPack(pack, name, i ? top : tones)) : [];
    // a second project to switch to, with a sample that is no longer in the library
    [nums[1], nums[4], nums[7], at[5], drone].forEach((n, i) => u.setSlot(i + 1, n));
    u.setSlot(9, gone);
    u.save(4, 'NIGHT SET');
    u.drop(gone);
    u.list = new Array(ALL_SLOTS).fill(null);
    for (const [slot, n] of Object.entries(at)) u.setSlot(Number(slot), n);
    nums.slice(0, 5).forEach((n, i) => u.setSlot(128 + 1 + i, n));
    multi.forEach((n, i) => u.setSlot(SLOTS + 1 + i, n));
    u.save(0, 'FIRST LIGHT');
    if (opt.big) {
        const dirs = [];
        for (let i = 0; i < 494; i++) dirs.push(u.addFolder(`PACK ${String(i + 1).padStart(3, '0')}`, i < 60 ? 0 : dirs[(i * 7) % 60]));
        for (let i = 0; u.samples.size < 16000; i++)
            u.addSample({ name: `${['KICK', 'SNARE', 'HAT', 'TOM', 'CHORD', 'BASS', 'VOX', 'PAD'][i % 8]} ${i + 1}`, count: 4000 + (i * 6151) % 90000,
                          hz: i % 3 ? 48000 : 44100, folder: i < 3000 ? dirs[0] : dirs[i % dirs.length] });
    }
    u.powerOn({ held: opt.held, unread: opt.unread });
    return u;
}
