// SPDX-License-Identifier: GPL-2.0-or-later
// osfake.js - a stand-in for a Digitone II that takes an OS update over USB, for the MIDI ports a browser shows it by, and
// for time: for test_osupdate.mjs, and for trying the page without a Digitone (osstage.mjs). Never part of the site.
//
// It takes an update as OS 1.12 does: the same states, counts, refusals and texts (dn2-cfw notes/FT01).
// test_osupdate_unit.mjs puts the same questions to Elektron's own code in an emulator and compares the answers.
import { pack7, parse, crc32 } from './osupdate.js';
import { sha256, hex } from './dn2patch.js';

const HEAD = [0xF0, 0x00, 0x20, 0x3C, 0x10, 0x00], LIBRARY = [0xF0, 0x7D, 0x44, 0x57, 0x53];
const be32 = n => [n >>> 24, n >>> 16 & 0xFF, n >>> 8 & 0xFF, n & 0xFF];
const u32 = (b, i) => (b[i] << 24 | b[i + 1] << 16 | b[i + 2] << 8 | b[i + 3]) >>> 0;
const text = s => [...new TextEncoder().encode(s), 0];
const u21 = (b, i) => b[i] << 14 | b[i + 1] << 7 | b[i + 2];

/** time that runs from event to event, as soon as nothing else is left to do */
export class Clock {
    constructor() {
        Object.assign(this, { t: 0, n: 0, due: new Set() });
        this.now = () => this.t;
        this.date = () => 1.7e12 + this.t;
        this.after = (ms, fn) => {
            const e = { at: this.t + Math.max(0, ms), n: this.n++, fn };
            this.due.add(e);
            return () => this.due.delete(e);
        };
        this.sleep = this.rest = ms => new Promise(r => this.after(ms, r));
    }

    /** until p is settled -> its value */
    async run(p, most = 3600e3) {
        let over = false;
        const end = () => { over = true; }, stop = this.t + most;
        p.then(end, end);
        while (await new Promise(r => setImmediate(r)), !over) {
            const e = [...this.due].reduce((a, b) => !a || b.at < a.at || (b.at === a.at && b.n < a.n) ? b : a, null);
            if (!e || e.at > stop)
                throw new Error(`nothing more happens (at ${this.t} ms)`);
            this.due.delete(e);
            this.t = e.at;
            e.fn();
        }
        return p;
    }

    pass(ms) { return this.run(this.sleep(ms)); }
}

// ---- the browser's side: what navigator.requestMIDIAccess gives, as Chrome does it (Blink's midi_port.cc, midi_output.cc) ----
// open() always succeeds, a port that is gone is "pending" then; send() to one is dropped without a word; a port that another
// program holds (Windows) is not in the lists; a device that comes back has new ports, or the ones it had (samePorts)

class Port {
    constructor(unit, type, id) {
        Object.assign(this, { unit, type, id, name: unit.port, manufacturer: 'Elektron', state: 'connected',
                              connection: 'closed', onmidimessage: null });
    }

    async open() {
        if (this.unit.refuses)                      // not Chrome, but allowed
            throw Object.assign(new Error('The port is in use.'), { name: 'InvalidAccessError' });
        this.connection = this.state === 'connected' ? 'open' : 'pending';
        return this;
    }

    async close() {
        this.connection = 'closed';
        return this;
    }

    send(bytes) {
        if (this.state === 'connected')
            this.unit.hear(Uint8Array.from(bytes));
    }
}

export class Midi {
    constructor() { Object.assign(this, { all: [], onstatechange: null, n: 0 }); }

    list(type) {
        return new Map(this.all.filter(p => p.type === type && p.state === 'connected' && !p.unit.taken).map(p => [p.id, p]));
    }

    get inputs() { return this.list('input'); }

    get outputs() { return this.list('output'); }

    /** a device comes: its input, then its output, an event each */
    plug(unit) {
        const had = unit.samePorts && this.all.filter(p => p.unit === unit);
        unit.ports = had && had.length ? had : [new Port(unit, 'input', `i${++this.n}`), new Port(unit, 'output', `o${this.n}`)];
        for (const p of unit.ports) {
            if (!this.all.includes(p))
                this.all.push(p);
            p.state = 'connected';
            if (p.connection === 'pending')
                p.connection = 'open';
            this.tell(p);
        }
    }

    unplug(unit) {
        for (const p of unit.ports || []) {
            p.state = 'disconnected';
            if (p.connection === 'open')
                p.connection = 'pending';
            this.tell(p);
        }
        unit.ports = null;
    }

    tell(port) {
        if (this.onstatechange)
            this.onstatechange({ port });
    }
}

// ---- a file ----

/** an OS file of n data messages, framed as the real ones and full of nonsense: the faults don't need two and a half
 *  megabytes. salt: another file */
export function nonsense(n, salt = 0) {
    const f = new Uint8Array(32 + 128 * n), head = [0xF0, 0, 0x20, 0x3C, 0x15, 0], first = 242;
    const frame = kind => [...head, 0x7F, kind, 0x10, 0, first >> 7, first & 127, n >> 14, n >> 7 & 127, n & 127, 0xF7];
    f.set(frame(1));
    f.set(frame(2), f.length - 16);
    for (let i = 0; i < n; i++) {
        const m = f.subarray(16 + 128 * i, 144 + 128 * i), c = first + i;
        m.set([...head, 0x7E, c >> 14, c >> 7 & 127, c & 127]);
        for (let k = 10; k < 126; k++)
            m[k] = i * 31 + k * 7 + salt & 127;
        m[126] = m.subarray(7, 126).reduce((t, x, k) => t + (x ^ k + 0x10), 0x10) & 127;
        m[127] = 0xF7;
    }
    return f;
}

// ---- the Digitone ----

const DEVICE = { port: 'Elektron Digitone II', name: 'Digitone II', product: 0x2b, os: '1.12', build: '0062', library: null };
const TYPES = [1, 2, 3, 4, 6, 7, 9, 0x50, 0x52, 0x51, 0x53, 0x54, 0x55, 0x56, 0x57, 0x58, 0x59, 0x5a, 0x5b, 0x5c, 0x5d, 0x5e];

export class FakeDigitone {
    /** opt: DEVICE's fields; files: Map(sha256 -> { os, library }), those whose checksum and signature are right;
     *  onMessage(bytes, parsed), onAnswer(bytes, parsed): -> the bytes, others in their place, or null when they get lost */
    constructor(clock, midi, opt = {}) {
        Object.assign(this, DEVICE, { files: new Map(), onMessage: null, onAnswer: null, taken: false, refuses: false,
                                      samePorts: false, mute: false, hang: false, stuck: false, delay: 8, clock, midi }, opt);
        Object.assign(this, { seq: 0, heard: [], installed: null, wrongEnd: false, writes: 0, ports: null, writing: null,
                              broken: false });
        this.idle();
        this.screen = 'normal';
        midi.plug(this);
    }

    idle() {
        Object.assign(this, { step: 0, got: 0, total: 0, blocks: 0, ask: 1, error: '', pending: [], file: [], reader: null });
    }

    // ---- messages ----

    hear(m) {
        const a = this.onMessage ? this.onMessage(m, parse(m)) : m;
        if (!a || this.mute)
            return;
        this.heard.push(a);
        const b = this.answer(a);
        if (!b)
            return;
        const c = this.onAnswer ? this.onAnswer(b, parse(b)) : b;
        if (c)
            this.clock.after(this.delay, () => this.say(c));
    }

    say(bytes) {
        const p = this.ports && this.ports[0];
        if (p && p.connection === 'open' && p.onmidimessage)
            p.onmidimessage({ data: Uint8Array.from(bytes) });
    }

    reply(req, type, body) {
        this.seq = this.seq + 1 & 0xFFFF;
        const head = [this.seq >> 8, this.seq & 0xFF, req >> 8, req & 0xFF, type | 0x80];
        return Uint8Array.from([...HEAD, ...pack7([...head, ...body]), 0xF7]);
    }

    /** the answer to a message, or null */
    answer(m) {
        if (LIBRARY.every((x, i) => m[i] === x))
            return this.library === null || m[5] !== 1 ? null
                : Uint8Array.from([...LIBRARY, 0x41, 0, ...pack7([this.library, ...new Array(63).fill(0)]), 0xF7]);
        const r = parse(m);
        if (!r || r.type & 0x80)
            return null;
        const b = r.body;
        switch (r.type) {
        case 0x01: return this.reply(r.seq, 1, [this.product, TYPES.length, ...TYPES, ...text(this.name)]);
        case 0x02: return this.reply(r.seq, 2, [...text(this.build), ...text(this.os)]);
        case 0x50: return this.reply(r.seq, 0x50, this.start(b));
        case 0x51: return this.reply(r.seq, 0x51, this.write(u32(b, 0), u32(b, 8), b.subarray(12, 12 + u32(b, 4))));
        case 0x52: return this.reply(r.seq, 0x52, this.end(b[0]));
        default: return null;
        }
    }

    start(b) {
        const kind = String.fromCharCode(...b.subarray(4, b.indexOf(0, 4)));
        if (this.step === 2)
            return [1, ...text('OS Upgrade is already in progress')];
        if (kind !== 'sysex')
            return [1, ...text('Unsupported file type')];
        if (this.stuck)
            return [1, ...text('Could not initiate OS upgrade')];
        this.idle();
        Object.assign(this, { step: 1, total: u32(b, 0), ask: b[4 + kind.length + 1], screen: 'waiting' });
        return [0, 0];
    }

    write(crc, at, data) {
        this.writes += data.length ? 1 : 0;
        let op = 3, why = '';
        if (this.step === 5)
            why = this.error;
        else if (this.step !== 1 && this.step !== 2)
            why = 'Data not expected';
        else if (crc32(data) !== crc)
            op = 2;
        else if (!this.take(data, at))
            why = this.error;
        else
            op = this.step === 3 ? 1 : 0;
        return [...be32(this.got), op, ...text(why)];
    }

    take(data, at) {
        this.step = 2;
        if (at < this.got)
            return true;                            // it has that already
        if (this.writing)
            this.broken = true;                     // it writes its flash out of the memory this goes into
        this.got += data.length;
        this.blocks++;
        this.file.push(...data);
        this.pending.push(...data);
        for (let end; this.step === 2 && (end = this.pending.indexOf(0xF7)) >= 0;) {
            const why = this.read(this.pending.splice(0, end + 1));
            if (why) {
                this.step = 5;
                this.error = why;
                this.screen = 'failed';
            }
        }
        if (this.step === 2)
            this.screen = 'receiving';
        return this.step !== 5;
    }

    /** one message of the file, as the OS's decoder reads it -> what is wrong with it */
    read(m) {
        const r = this.reader;
        if (m[0] !== 0xF0)
            return 'Invalid internal byte stream';
        if (m[6] === 0x7E) {
            if (!r || r.n === r.count)
                return '';                          // not in a file: passed over
            if (u21(m, 7) !== r.first + r.n)
                return 'Invalid file contents';
            let t = 0x10;
            for (let i = 0; i < 119; i++)
                t += m[7 + i] ^ i + 0x10;
            if ((t & 0x7F) !== m[126])
                return 'Invalid checksum';
            r.n++;
            return '';
        }
        if (m[7] === 1) {
            if (m[8] !== 0x10)
                return 'Incompatible OS';
            this.reader = { first: u21(m, 9), count: u21(m, 12), n: 0 };
            return '';
        }
        if (!r)
            return '';
        if (m[7] !== 2 || r.n !== r.count || u21(m, 12) !== r.count)
            return 'Invalid file contents';
        this.sha = hex(sha256(Uint8Array.from(this.file)));
        if (!this.files.has(this.sha))
            return 'Checksum failed';
        this.step = 3;
        this.screen = this.ask ? 'asks' : 'waits for the computer';
        return '';
    }

    end(go) {
        if (this.step === 5) {
            const why = this.error;
            this.idle();
            return [1, ...text(why)];
        }
        if (go) {                                   // the page only ever sends "end, 0"
            this.wrongEnd = true;
            return [0, 0];
        }
        this.idle();
        this.screen = 'normal';
        return [2, 0];
    }

    // ---- the person in front of it ----

    press(key) {
        if (this.screen === 'asks')
            key === 'yes' ? this.install() : this.screen = 'normal';        // NO: it keeps the file until something new comes
        else if (key === 'no' && ['waiting', 'receiving'].includes(this.screen))
            Object.assign(this, { before: this.screen, screen: 'cancel?' });
        else if (this.screen === 'cancel?') {
            this.screen = this.before;
            if (key === 'yes') {
                this.idle();
                Object.assign(this, { step: 5, error: 'Upgrade canceled', screen: 'normal' });
            }
        } else if (this.screen === 'failed')
            this.screen = 'normal';
    }

    /** YES: it erases, writes and restarts, whatever else comes in. A cable that is out doesn't matter, the power does */
    install() {
        const job = this.writing = { sha: this.sha };
        const then = (ms, f) => this.clock.after(ms, () => { if (this.writing === job) f(); });
        const show = text => { if (/FLASH/.test(this.screen)) this.screen = text; };      // unless an end has closed it
        this.screen = 'ERASING FLASH...';
        then(9000, () => {
            show('WRITING FLASH');
            then(12000, () => {
                show('SUCCESS! REBOOTING');
                this.installed = job.sha;
                then(3000, () => this.hang ? this.mute = true : this.power());      // nothing responds when it hangs
            });
        });
    }

    /** off and on, or its own restart */
    power(off = 6000) {
        this.midi.unplug(this);
        this.idle();
        Object.assign(this, { screen: 'off', mute: true, writing: null });
        if (this.installed)
            Object.assign(this, this.files.get(this.installed));
        this.clock.after(off, () => {
            this.screen = 'normal';
            this.midi.plug(this);
            if (!this.dead)
                this.clock.after(700, () => { this.mute = false; });        // USB is there a little before its answers are
        });
    }

    pull() { this.midi.unplug(this); }

    putBack() { this.midi.plug(this); }

    // ---- other programs on the same port: their answers reach everyone ----

    transfer(every = 400) {
        let n = 0;
        const go = () => {
            this.say(this.reply(++n, [0x05, 0x53, 0x09][n % 3], [1, 2, 3, 4]));
            this.other = this.clock.after(every, go);
        };
        this.other = this.clock.after(every, go);
    }

    libraryPage(every = 1000) {
        const go = () => {
            this.say([...LIBRARY, 0x45, 0, ...pack7([11, 0, 0, 0, 1, 2, 3, 4]), 0xF7]);
            this.other = this.clock.after(every, go);
        };
        this.other = this.clock.after(every, go);
    }
}
