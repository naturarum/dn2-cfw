// SPDX-License-Identifier: GPL-2.0-or-later
// test_drivefast.mjs - the fast USB channel (drivefast.js) against the stand-in unit (drivefake.js) with fast-usb-dn2's two
// messages and its endpoint added here, in Node:   node tools/patcher/web/test_drivefast.mjs
// The switch there and back, a sample over the channel, and everything that can go wrong on the way: the sample arrives by
// SysEx all the same. The unit's own code answers in test_drivefast_unit.mjs.
import * as D from './drivelib.js';
import { FastUsb, fastChannel, BLOCK, blockHeader, frameBytes } from './drivefast.js';
import { FakeDrive } from './drivefake.js';

let failed = 0, passed = 0;
const check = (ok, what, extra) => { console.log((ok ? 'PASS  ' : 'FAIL  ') + what + (ok || extra === undefined ? '' : `  ${JSON.stringify(extra)}`)); if (ok) passed++; else failed++; };
const thrown = async p => { try { await p; return null; } catch (e) { return e; } };
const same = (a, b) => a.length === b.length && a.every((x, i) => x === b[i]);
const prep = (n, name = 'TONE') => D.prepare({ channels: [Float32Array.from({ length: n }, (_, i) => 0.5 * Math.sin(i / 7))], rate: 48000 }, { name });
const count = (u, cmd) => u.received.filter(m => m.cmd === cmd).length;

// the stand-in with the mod. opt.faults: { refuse: the reason byte of a switch, loseSwitch, breakAt: the transfer that fails, hangAt: the one nobody
// takes, noStart, spoil: the block whose sum is wrong }
class FastUnit {
    constructor(faults = {}, without = false) {
        Object.assign(this, { drive: new FakeDrive(), faults, without, on: false, pending: 0, run: 0, done: 0, seq: 0, header: null, transfers: 0, switches: [], asks: [], opened: 0, closed: 0 });
        this.link = this.newLink();
        const unit = this;
        this.usb = {
            devices: [], getDevices: async () => (unit.on ? [unit.device()] : []),
        };
    }

    newLink() {
        const inner = this.drive.link(), unit = this, own = [];
        let dead = false;
        const link = {
            now: inner.now, sleep: inner.sleep, die() { dead = true; },
            send(bytes) {
                own.length = 0;
                if (dead) throw new Error('a message to a link that is gone');
                const m = D.parseMessage(bytes);
                if (m.cmd < 44) {
                    if (unit.run === 1 && (m.cmd === D.CMD.WRITE || m.cmd === D.CMD.ABORT)) { own.push(D.answer(m.cmd, D.ST.BUSY, D.buildState({}))); return; }
                    inner.send(bytes);
                    return;
                }
                inner.send(D.message(D.CMD.STATUS));                    // (its clock goes on)
                unit.asks.push([m.cmd, ...m.body]);
                own.push(unit.without ? D.answer(m.cmd, D.ST.BAD) : m.cmd === 44 ? unit.mode(m.body) : unit.blocks(m.body));
                if (unit.faults.loseSwitch && m.cmd === 44 && m.body[0] === 1) { unit.faults.loseSwitch = false; own.length = 0; inner.receive(0); }
            },
            receive: ms => (own.length ? Promise.resolve(own.shift()) : inner.receive(ms)),
        };
        return link;
    }

    mode([op, code]) {
        let why = 0, action = 0;
        if (op === 1 || op === 2) {
            if (this.pending) why = 11;
            else if (this.faults.refuse) why = this.faults.refuse;
            else if (this.on !== (op === 1 && code === 18)) { this.pending = op; action = 1; }
        }
        const b = [1, op, why, action, 0, action ? 200 : 0, this.on ? 18 : 2, (this.on ? 1 : 0) | (this.pending ? 4 : 0), 2, 2, 0, 0, 0, this.on ? 180 : 0, 0, 4, 0, 100];
        return D.answer(44, why ? D.ST.BUSY : D.ST.OK, Uint8Array.from(b));
    }

    blocks([op]) {
        let status = D.ST.OK;
        const p = this.drive.put;
        if (op === 1) {
            if (!this.on || !p || p.received || this.run === 1 || this.faults.noStart) status = D.ST.BUSY;
            else Object.assign(this, { run: 1, done: 0, seq: 0, header: null });
        } else if (op === 2 && this.run === 1) { this.run = 3; this.halted = true; }
        const b = new DataView(new ArrayBuffer(32));
        b.setUint8(0, 1); b.setUint8(1, this.run); b.setUint32(12, this.done, true);
        return D.answer(45, status, new Uint8Array(b.buffer));
    }

    // the Digitone leaves the USB and comes back
    async relink() {
        if (!this.pending) throw new Error('no switch is under way');
        this.link.die();
        this.on = this.pending === 1;
        this.switches.push(this.on);
        this.pending = 0;
        this.link = this.newLink();
        return this.link;
    }

    device() {
        const unit = this;
        return {
            vendorId: 0x1935, productId: 0x5758, configuration: { configurationValue: 1 },
            async open() { unit.opened++; if (unit.faults.closed) throw new Error('Access denied.'); },
            async close() { unit.closed++; }, async claimInterface(n) { if (n !== 2) throw new Error('no such interface'); },
            async clearHalt(way, ep) { if (way === 'out' && ep === 2) unit.halted = false; },
            transferOut(ep, bytes) {
                const k = unit.transfers++, f = unit.faults;
                if (k === f.hangAt) return new Promise(() => {});
                if (k === f.breakAt || unit.halted || unit.run !== 1 || ep !== 2) { unit.halted = true; return Promise.resolve({ status: 'stall', bytesWritten: 0 }); }
                return Promise.resolve(unit.take(bytes));
            },
        };
    }

    take(bytes) {
        const p = this.drive.put, ok = { status: 'ok', bytesWritten: bytes.length };
        if (!this.header) { this.header = bytes; return ok; }
        const h = this.header, at = this.seq * BLOCK, want = Math.min(BLOCK, 2 * p.entry.frames - at);
        this.header = null;
        if (this.faults.spoil === this.seq || !same(h, blockHeader(this.seq, bytes)) || bytes.length !== want) { this.run = 3; this.halted = true; return ok; }
        const w = Int16Array.from({ length: bytes.length / 2 }, (_, i) => bytes[2 * i] | (bytes[2 * i + 1] << 8));
        p.data.set(w, at / 2);
        p.sum = (p.sum + D.sumOf(w)) >>> 0;
        p.id = D.idOf(w, p.id);
        p.received += bytes.length;
        this.seq++;
        this.done += bytes.length;
        if (this.done === 2 * p.entry.frames) this.run = 2;
        return ok;
    }
}

function setup(faults, without) {
    const unit = new FastUnit(faults, without), port = new D.Port(unit.link, { now: unit.link.now, sleep: unit.link.sleep, writeWait: 2000 }), timers = [];
    const fast = new FastUsb(port, { usb: unit.usb, relink: () => unit.relink(), choose: async () => unit.device(), stall: 30,
        every: f => { timers.push(f); return () => timers.splice(timers.indexOf(f), 1); } });
    return { unit, port, fast, timers };
}
const held = (u, e, p) => same(u.drive.samples.get(e.number).data, p.frames);

// ---- the wire ----
{
    const h = blockHeader(3, Uint8Array.from([1, 2, 3, 4, 5, 6])), v = new DataView(h.buffer), x = k => v.getUint32(4 * k, true);
    check(String.fromCharCode(...h.subarray(0, 4)) === 'WX01' && x(1) === 1 && x(2) === 3 && x(3) === 3 * 65536 && x(4) === 6 && x(5) === 0x01020304 + 0x05060000 && x(6) === 2 * 0x01020304 + 0x05060000 && x(7) === 0,
          'a header: 32 bytes, little-endian; the sums over big-endian words, the last one filled up', [...h]);
    check(blockHeader(0, new Uint8Array(BLOCK).fill(255)).length === 32 && same(frameBytes(Int16Array.from([9, 1, -2, 300]), 1, 4), [1, 0, 254, 255, 44, 1]), 'frames: low byte first');
}

// ---- there and back ----
{
    const { unit, port, fast, timers } = setup();
    check(await fast.offered(), 'the Digitone says that it has it');
    const all = Promise.all([D.status(port), fast.on(), D.status(port), D.status(port)]);
    const got = await all;
    check(unit.on && fast.device && got.length === 4 && got[3].version === 11 && port.link === unit.link && !fast.moving, 'there, and the questions meanwhile are asked afterwards');
    check(timers.length === 1, 'and it is asked every minute, or it would go back');
    check(unit.asks.some(a => same(a, [44, 1, 18, 0, 0, 180])), 'the switch asks for three minutes: time for two questions that get lost', unit.asks);
    const n = unit.asks.length;
    timers[0]();
    await D.status(port);
    check(unit.asks.length === n + 1 && same(unit.asks[n], [44, 0]), 'that question is a READ');
    await fast.off();
    check(!unit.on && !fast.device && unit.closed === 1 && !timers.length && same(unit.switches, [true, false]), 'and back');
    const e = await thrown(setup({ refuse: 9 }).fast.on());
    check(e && /Overbridge/.test(e.message), 'refused while Overbridge runs, and it says so', e && e.message);
    const l = setup({ loseSwitch: true });
    await l.fast.on();
    check(l.unit.on && l.fast.device, 'its answer lost: asked again, and there');
    const c = setup({ closed: true }), x = await thrown(c.fast.on());
    check(x && /usual way/.test(x.message) && !c.unit.on && !c.fast.device && (await D.status(c.port)).version === 11, 'the browser cannot open it: back again', x && x.message);
    check(!await setup({}, true).fast.offered(), 'a build without the mod: not offered');
}

{
    const { unit, fast, timers } = setup();
    let go;
    fast.o.choose = () => new Promise(r => { go = () => r(unit.device()); });
    unit.usb.getDevices = async () => [];
    const on = fast.on();
    for (let i = 0; i < 100 && !go; i++) await new Promise(r => setTimeout(r, 1));
    check(unit.on && timers.length === 1, 'the browser\'s window is open: the mode is kept meanwhile', timers.length);
    go();
    await on;
    check(timers.length === 1 && !!fast.device, 'chosen: still asked once a minute', timers.length);
    await fast.lost();
    check(!timers.length && !fast.device, 'the Digitone is gone: no more questions');
}

// ---- samples ----
{
    const { unit, port, fast } = setup();
    await fast.on();
    for (const n of [4, 100, 32768, 32769, 100000]) {
        const p = prep(n, `S${n}`), seen = [], e = await D.putSample(port, p, 0, x => seen.push(x.done), { fast });
        check(held(unit, e, p) && e.id === p.id && seen.at(-1) === 2 * n && seen.every((x, i) => !i || x >= seen[i - 1]), `${n} frames`, seen);
    }
    check(count(unit.drive, D.CMD.WRITE) === 0, 'not one WRITE');
    const p = prep(5000, 'OLD WAY'), e = await D.putSample(port, p, 0, () => {}, {});
    check(held(unit, e, p) && count(unit.drive, D.CMD.WRITE) === 1, 'without opt.fast: WRITE, as always');
}
for (const [what, faults, onWay] of [['it does not start', { noStart: true }, true], ['the first header fails', { breakAt: 0 }], ['a block in the middle fails', { breakAt: 3 }], ['the last one fails', { breakAt: 7 }],
        ['nobody takes the next one', { hangAt: 2 }], ['a block arrives damaged', { spoil: 1 }], ['the last one does', { spoil: 3 }]]) {
    const { unit, port, fast, timers } = setup(faults), p = prep(100000), q = prep(3000, 'NEXT');
    await fast.on();
    const e = await D.putSample(port, p, 0, () => {}, { fast }), w = count(unit.drive, D.CMD.WRITE), f = await D.putSample(port, q, 0, () => {}, { fast });
    check(held(unit, e, p) && held(unit, f, q) && w > 0 && !!fast.device === !!onWay && unit.drive.samples.size === 2 && !unit.drive.put, `${what}: the rest by SysEx, and the next sample`, { w, device: !!fast.device });
    if (onWay) continue;
    check(fast.failed, `${what}: not tried again by itself`);
    check(unit.on && timers.length === 1, `${what}: the mode is kept while SysEx goes on, or it would end in the middle of a sample`, timers.length);
    if ('breakAt' in faults) check(unit.transfers === faults.breakAt + 1, `${what}: nothing is sent after it`, unit.transfers);
    await fast.on();                        // connected again
    check(timers.length === 1, `${what}: asked once a minute, not twice`, timers.length);
    unit.faults = {};
    const n = count(unit.drive, D.CMD.WRITE), g = await D.putSample(port, prep(70000, 'AGAIN'), 0, () => {}, { fast });
    check(g.frames === 70000 && count(unit.drive, D.CMD.WRITE) === n, `${what}: switched on again, the fast way again`);
}
{
    const { unit, port, fast } = setup(), p = prep(200000), ctl = new AbortController();
    await fast.on();
    const e = await thrown(D.putSample(port, p, 0, x => { if (x.done >= 2 * BLOCK) ctl.abort(); }, { fast, signal: ctl.signal }));
    check(e && e.code === 'cancel' && !unit.drive.put && !unit.drive.samples.size && unit.run === 3, 'Cancel: STOP, and nothing stays', e && e.message);
}
{
    const { unit, port, fast } = setup(), p = prep(100000);     // begun by SysEx, the page connected again: it goes on where it was
    const ctl = new AbortController();
    let number = 0;
    await thrown(D.putSample(port, p, 0, x => { if (x.done) { port.close(); ctl.abort(); } }, { onOpen: n => { number = n; }, signal: ctl.signal }));
    const port2 = new D.Port(unit.link, { now: unit.link.now, sleep: unit.link.sleep }), fast2 = new FastUsb(port2, { ...fast.o });
    await fast2.on();
    const e = await D.putSample(port2, p, 0, () => {}, { fast: fast2, resume: { number } });
    check(held(unit, e, p) && fast2.device && !unit.transfers && !unit.asks.some(a => a[0] === 45), 'a sample that has begun by SysEx ends by SysEx: no START either', unit.asks);
}

// ---- the page: by itself ----
// its clock runs 50 times as fast; the button is an object with what fastChannel touches
{
    const T = globalThis.setTimeout, realEvent = globalThis.addEventListener;
    globalThis.setTimeout = (f, ms = 0, ...a) => T(f, ms / 50, ...a);
    const leave = [];
    globalThis.addEventListener = (n, f) => { if (n === 'pagehide') leave.push(f); };
    let button = null;
    globalThis.document = { createElement: () => (button = { hidden: false, textContent: '', setAttribute(k, v) { this[k] = v === '' ? true : v; }, append() {} }) };
    const wait = ms => new Promise(r => globalThis.setTimeout(r, ms));
    const page = async ({ faults, without, granted = false, choice = 'ok', stored = granted, usb = true, on = false } = {}) => {
        const unit = new FastUnit(faults, without), kept = new Map(stored ? [['digiwerk-fast-usb', '1']] : []), said = [], x = { granted, choice, asked: 0, sending: false };
        unit.on = on;
        const midi = () => ({ name: 'Digitone II', state: 'connected', open: async () => {} });
        const conn = { midi: { outputs: new Map([[1, midi()]]), inputs: new Map([[2, midi()]]) } };
        const link = () => { unit.relinks = (unit.relinks || 0) + 1; return unit.relinking; };
        // the browser lists the device only while the Digitone is there with the channel, and only once it was chosen
        const nav = { getDevices: async () => (x.granted && unit.on ? [unit.device()] : []), async requestDevice() {
            x.asked++;
            if (x.choice === 'late') { x.choice = 'ok'; throw Object.assign(new Error('no gesture'), { name: 'SecurityError' }); }
            if (x.choice === 'cancel') throw Object.assign(new Error('No device selected.'), { name: 'NotFoundError' });
            x.granted = true;
            return unit.device();
        } };
        const go = unit.mode.bind(unit);
        unit.mode = b => { const r = go(b); if (unit.pending) unit.relinking = unit.relink(); return r; };       // it leaves at once here
        const ch = fastChannel({ conn, link, isDigitone: () => true, say: t => said.push(t), after: { after() {} }, sending: () => x.sending }, usb ? nav : null,
                               { getItem: k => kept.get(k) ?? null, setItem: (k, v) => kept.set(k, v), removeItem: k => kept.delete(k) });
        const port = conn.port = new D.Port(unit.link, { now: unit.link.now, sleep: unit.link.sleep, writeWait: 2000 });
        const attach = async () => { ch.attached(port); await wait(100); };
        const send = async (n, name) => { const p = prep(n, name), w = count(unit.drive, D.CMD.WRITE), e = await D.putSample(port, p, 0, () => {}, { fast: await ch.ready() }); return held(unit, e, p) && (count(unit.drive, D.CMD.WRITE) > w ? 'SysEx' : 'fast'); };
        await attach();
        return { unit, ch, port, kept, said, x, conn, attach, send };
    };
    {
        button = null;
        const g = await page({ usb: false });
        check(await g.send(50000) === 'SysEx' && button === null && !g.unit.asks.length, 'no WebUSB: SysEx, no button, and the Digitone is not asked');
    }
    {
        const g = await page({ without: true });
        check(await g.send(50000) === 'SysEx' && button.hidden && !g.x.asked && !g.said.length && !g.unit.switches.length, 'a build without the mod: SysEx, no button, not a word');
    }
    {
        const g = await page();
        check(await g.send(50000, 'A') === 'SysEx' && !button.hidden && button.textContent === 'Allow fast USB' && !g.x.asked && !g.unit.switches.length, 'not allowed yet: SysEx without a question; the button is there');
        button.onclick();
        await wait(8000);
        check(g.x.asked === 1 && g.unit.on && button.hidden && g.kept.size === 1, 'clicked and chosen: there, the button is gone', { asked: g.x.asked, on: g.unit.on });
        check(await g.send(50000, 'B') === 'fast' && await g.send(70000, 'C') === 'fast' && g.unit.switches.length === 1, 'then samples go fast by themselves, on one switch');
        g.x.sending = true;
        await wait(50000);
        check(g.unit.on, 'files still wait: it stays');
        g.x.sending = false;
        await wait(50000);
        check(!g.unit.on && same(g.unit.switches, [true, false]) && g.unit.closed === 1, 'nothing to send for a while: back in the mode of USB CONFIG');
        check(await g.send(50000, 'D') === 'fast' && g.x.asked === 1 && g.unit.on, 'the next sample: there again, not asked again');
        const n = g.unit.asks.length;
        leave.at(-1)();
        await wait(100);
        check(same(g.unit.asks[n] || [], [44, 2]), 'the page is closed: it sends the Digitone back', g.unit.asks.slice(n));
        g.ch.lost();
    }
    {
        const g = await page({ granted: true });
        check(button.hidden && !g.unit.switches.length, 'allowed on an earlier visit: no button, and no switch before there is a sample');
        check(await g.send(50000) === 'fast' && !g.x.asked && !g.said.length, 'the first sample goes fast, nothing asked, nothing said');
        g.ch.lost();
    }
    {
        const g = await page({ granted: false, stored: true });
        check(await g.send(50000, 'A') === 'SysEx' && !g.unit.on && !button.hidden && !g.x.asked && await g.send(50000, 'B') === 'SysEx' && g.unit.switches.length === 2, 'taken back in the browser: SysEx, once there and back only, and the button again', { sw: g.unit.switches, hidden: button.hidden });
        g.ch.lost();
    }
    {
        const g = await page({ granted: true, faults: { refuse: 10 } });
        check(await g.send(50000, 'A') === 'SysEx' && !g.said.length && !g.unit.switches.length, 'its USB audio is in use: SysEx');
        g.unit.faults.refuse = 0;
        check(await g.send(50000, 'B') === 'fast', 'and fast once it is free');
        g.ch.lost();
    }
    {
        const g = await page({ granted: true, faults: { breakAt: 1 } });
        check(await g.send(200000, 'A') === 'SysEx' && await g.send(50000, 'B') === 'SysEx' && g.unit.switches.length === 1, 'one that broke off: the rest and the next by SysEx');
        g.ch.lost();
        g.unit.faults = {};
        await g.attach();
        check(await g.send(50000, 'C') === 'fast', 'connected again: fast');
        g.ch.lost();
    }
    {
        const g = await page({ choice: 'cancel' });
        button.onclick();
        await wait(8000);
        check(!g.unit.on && g.said.at(-1).includes('usual way') && !button.hidden && await g.send(50000) === 'SysEx', 'the browser\'s window closed without a choice: back, SysEx, the button stays', g.said);
        g.ch.lost();
    }
    {
        const g = await page({ choice: 'late' });
        button.onclick();
        await wait(8000);
        check(button.textContent === 'Choose the Digitone' && !button.hidden && await g.send(50000, 'A') === 'SysEx', 'the click too long ago: once more, and samples go on meanwhile', button.textContent);
        button.onclick();
        await wait(2000);
        check(g.x.asked === 2 && button.hidden && await g.send(50000, 'B') === 'fast', 'then it is there');
        g.ch.lost();
    }
    {
        const g = await page({ choice: 'late' });
        button.onclick();
        await wait(8000);
        g.ch.lost();                            // the cable, while the button waits for its second click
        g.x.granted = true; g.kept.set('digiwerk-fast-usb', '1');
        await g.attach();
        check(await g.send(50000) === 'fast', 'a lost link in the middle of that holds nothing up');
        g.x.sending = true;
        await wait(150000);
        check(g.unit.on && !g.unit.asks.some(q => q[0] === 44 && q[1] === 2), 'nor does its time limit end the new one', g.unit.asks.slice(-3));
        g.ch.lost();
    }
    {
        const g = await page({ choice: 'late' });
        button.onclick();
        await wait(8000);
        g.ch.lost();
        g.unit.on = false;                      // the cable was out: the Digitone is in its own mode again
        await g.attach();
        check(button.textContent === 'Allow fast USB' && !button.hidden, 'connected again after that: the button is what it was at first', button.textContent);
        button.onclick();
        await wait(8000);
        check(g.x.asked === 2 && button.hidden && await g.send(50000) === 'fast', 'and one click does it', { asked: g.x.asked, hidden: button.hidden });
        g.ch.lost();
    }
    {
        const g = await page({ choice: 'late' });
        button.onclick();
        await wait(8000);
        check(g.unit.on && button.textContent === 'Choose the Digitone', 'the second click is waited for', button.textContent);
        await wait(150000);
        const n = g.unit.asks.length;
        check(!g.unit.on && !button.hidden && button.textContent === 'Allow fast USB' && g.said.at(-1).includes('usual way'), 'nobody clicks for two minutes: back, and the button is what it was at first', { on: g.unit.on, text: button.textContent, said: g.said });
        await wait(150000);
        check(g.unit.asks.length === n && await g.send(50000) === 'SysEx', 'and the Digitone is not asked any more', g.unit.asks.slice(n));
        button.onclick();
        await wait(8000);
        check(g.unit.on && button.hidden && await g.send(50000) === 'fast', 'a new click does it');
        g.ch.lost();
    }
    {
        const g = await page({ granted: true });
        await g.send(50000, 'A');
        g.unit.faults.refuse = 5;
        await wait(30000);
        const n = g.unit.asks.filter(a => a[1] === 2).length;
        g.unit.faults.refuse = 0;
        check(g.unit.on && n >= 1, 'it cannot go back now: it stays', { on: g.unit.on, n });
        await wait(40000);
        check(!g.unit.on, 'and is sent back at the next try');
        g.ch.lost();
    }
    {
        const g = await page({ granted: true });
        const [a, b] = await Promise.all([g.ch.ready(), g.ch.ready()]);
        check(a && b && g.unit.asks.filter(x => x[0] === 44 && x[1] === 1).length === 1 && g.unit.opened === 1, 'two that want it at once: one switch, opened once', { asks: g.unit.asks, opened: g.unit.opened });
        g.ch.lost();
    }
    {
        const g = await page({ granted: true, on: true }), backs = () => g.unit.asks.filter(a => a[0] === 44 && a[1] === 2).length;
        check(await g.send(50000, 'A') === 'fast' && !g.unit.switches.length, 'another page has switched it: samples go fast here too');
        leave.at(-1)();
        await wait(50000);
        const n = g.unit.asks.length;
        await wait(130000);
        check(g.unit.on && !backs() && g.unit.closed === 1 && g.unit.asks.length === n, 'nothing to send, or closed: it is not sent back from here, and not kept any longer either', { asks: g.unit.asks.slice(n), closed: g.unit.closed });
        check(await g.send(50000, 'B') === 'fast' && !backs(), 'the next sample goes fast again');
        g.ch.lost();
    }
    {
        const g = await page({ granted: true, on: true, faults: { closed: true } });
        check(await g.send(50000) === 'SysEx' && g.unit.on && !g.unit.asks.some(a => a[0] === 44 && a[1] === 2), 'the other page has the channel open: SysEx here, and that page keeps its mode', g.unit.asks);
        g.ch.lost();
    }
    globalThis.setTimeout = T; globalThis.addEventListener = realEvent;
}

console.log(`${passed} passed, ${failed} failed`);
process.exit(failed ? 1 : 0);
