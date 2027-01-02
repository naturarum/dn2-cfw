// SPDX-License-Identifier: GPL-2.0-or-later
// drivefast.js - samples as raw USB blocks instead of SysEx, when the Digitone's build has fast-usb-dn2 (its
// README.md is in elekloader's examples/) and the browser has WebUSB. The page does this by itself. The Digitone shows up as USB MIDI with one more channel for a while, and this page sends a
// sample's frames over that with WebUSB. PUT and END stay drivelib.js's messages, and so does everything else.
//
// Nothing depends on it. Without WebUSB, without the mod, and after any error the frames go by SysEx as always: send()
// says how far the Digitone is, and drivelib.js's sendPieces goes on from there. Written from the kit's description of
// the wire (github.com/w0ts/multitone, spec/fast-transfer.md).
//
// One thing the page cannot do by itself: the browser gives a page a USB device only after the user has clicked and chosen it in
// the browser's own window, once a browser. Until then samples go by SysEx and a button is there, "Allow fast USB".
//
// FastUsb is the channel, fastChannel when the page uses it. test_drivefast.mjs tries both in Node.
import { LibError, message, status, CMD, ST } from './drivelib.js';
import { h, setText } from './dom.js';

const USB = 44, BLOCKS = 45;                            // its two messages
const READ = 0, SWITCH = 1, BACK = 2;                   // of 44; 45 has STATUS, START, STOP
const FAST = 18, LEASE = 180, RENEW = 60000;            // the mode's code; seconds after which the Digitone goes back when nobody asks; ms
const IDS = { vendorId: 0x1935, productId: 0x5758 }, INTERFACE = 2, ENDPOINT = 2;
export const BLOCK = 65536;
const RUN = 1, DONE = 2;
const WHY = { 4: 'it is connected to a slow USB port', 5: 'it is still writing', 9: 'Overbridge is running', 10: 'its USB audio is in use', 11: 'its USB is busy' };

const u32be = (b, o) => ((b[o] << 24) | (b[o + 1] << 16) | (b[o + 2] << 8) | b[o + 3]) >>> 0;
const u32le = (b, o) => (b[o] | (b[o + 1] << 8) | (b[o + 2] << 16) | (b[o + 3] << 24)) >>> 0;

// the block `seq` of these bytes -> its 32 bytes in front, little-endian: 'WX01', 1 (data), its number, its place, its
// length, and two running sums over its big-endian words (a short last word filled with zeros)
export function blockHeader(seq, bytes) {
    let a = 0, b = 0;
    for (let i = 0; i < bytes.length; i += 4) {
        a = (a + (((bytes[i] << 24) | (bytes[i + 1] << 16) | (bytes[i + 2] << 8) | bytes[i + 3]) >>> 0)) >>> 0;
        b = (b + a) >>> 0;
    }
    const out = new DataView(new ArrayBuffer(32));
    [0x31305857, 1, seq, seq * BLOCK, bytes.length, a, b, 0].forEach((x, i) => out.setUint32(4 * i, x, true));
    return new Uint8Array(out.buffer);
}

// frames from..to as they lie on the +Drive: low byte first
export function frameBytes(frames, from, to) {
    const out = new Uint8Array(2 * (to - from));
    for (let i = from, o = 0; i < to; i++) { out[o++] = frames[i] & 255; out[o++] = (frames[i] >> 8) & 255; }
    return out;
}

export class FastUsb {
    // opt: { usb (navigator.usb), relink () => a promise of the MIDI link once the Digitone is back, choose () => a promise of the USB
    //        device the user picked, knows () => whether the user has picked it before, every(f, ms) => a function that ends it }
    constructor(port, opt) {
        this.port = port;
        this.o = { every: (f, ms) => { const t = setInterval(f, ms); return () => clearInterval(t); }, stall: 20000, knows: () => false, ...opt };
        this.device = null;         // open: samples go this way
        this.moving = false;        // the Digitone leaves the USB and comes back: no reason for the page to say it is gone
        this.stopRenew = () => {};  // ends the question that keeps the mode: from the switch there to the switch back, whatever way the samples go
        this.there = false;         // the Digitone is in the mode as far as this page knows, and the page keeps it there
        this.mine = false;          // and this page has switched it. When another one did (two pages are open), only that one sends it back
        this.failed = false;        // it broke off, or the browser would not open it: not tried again on this connection
    }

    // whether the Digitone has it. A build without the mod answers "bad" and nothing more
    async offered() {
        const r = await this.port.ask(USB, [READ], 'fast USB');
        return r.status === ST.OK && r.body.length === 18 && !!(u32be(r.body, 14) >>> FAST & 1);
    }

    // the switch, with every other question waiting: a message cut off by it would never be answered -> false: it was in that mode already
    async change(body) {
        let free;
        const before = this.port.tail;
        this.port.tail = before.then(() => new Promise(r => { free = r; }));
        await before;
        await Promise.resolve();
        try {
            const r = await this.port.exchange(USB, body, 'fast USB', {});
            if (r.status !== ST.OK && !(r.body[7] & 4))         // (4: under way. The first answer was lost)
                throw new LibError(`The Digitone cannot switch now: ${WHY[r.body[2]] || 'it is busy'}.`, 'fast');
            if (!r.body[3] && !(r.body[7] & 4))
                return false;
            this.moving = true;
            this.port.link = await this.o.relink();
            return true;
        } finally {
            this.moving = false;
            free();
        }
    }

    async on() {
        if (await this.change([SWITCH, FAST, 0, LEASE >> 8, LEASE & 255]))
            this.mine = true;
        this.there = true;
        this.stopRenew();
        this.stopRenew = this.o.every(() => { this.port.ask(USB, [READ], 'fast USB').catch(() => {}); }, RENEW);
        try {
            const known = async () => (await this.o.usb.getDevices()).find(d => d.vendorId === IDS.vendorId && d.productId === IDS.productId);
            let d = await known();
            for (let t = 0; !d && this.o.knows() && t < 1500; t += 100) {       // its MIDI ports are there a little before the browser lists it
                await this.port.o.sleep(100);
                d = await known();
            }
            d = d || await this.o.choose(IDS);
            await d.open();
            if (!d.configuration)
                await d.selectConfiguration(1);
            await d.claimInterface(INTERFACE);
            await d.clearHalt('out', ENDPOINT);         // after one that broke off it refuses everything until then
            this.device = d;
        } catch (e) {
            this.failed = true;
            await this.off();
            throw new LibError(`The browser could not open the fast channel (${e.message}). Samples go the usual way.`, 'fast');
        }
    }

    // back to the mode of USB CONFIG. When another page switched it, this one only stops asking: that page sends it back, or, when it is gone, the lease ends
    async off() {
        await this.drop();
        if (this.mine)
            await this.change([BACK]);
        this.there = this.mine = false;
        this.stopRenew();
    }

    // the Digitone is gone
    lost() {
        this.stopRenew();
        return this.drop();
    }

    // the channel closed: from here on samples go by SysEx. The Digitone stays in the mode until off(), and must not leave it by itself in the middle of one
    async drop() {
        const d = this.device;
        this.device = null;
        if (d)
            await d.close().catch(() => {});        // (it may be gone with the cable)
    }

    async blocks() {
        const r = await this.port.ask(BLOCKS, [0], 'fast USB');
        return r.body.length === 32 ? { run: r.body[1], done: u32le(r.body, 12) } : { run: 0, done: 0 };
    }

    // one transfer -> true, or false: refused, or nobody took it for so long that nobody will
    async transfer(bytes) {
        let t;
        const late = new Promise(r => { t = setTimeout(() => r(null), this.o.stall); });
        const r = await Promise.race([this.device.transferOut(ENDPOINT, bytes).catch(() => null), late]);
        clearTimeout(t);
        return !!r && r.status === 'ok' && r.bytesWritten === bytes.length;
    }

    // drivelib.js's putSample, between PUT and the first WRITE: the frames of p, as many as get through -> the state to go on from
    async send(port, p, s, onProgress, opt) {
        if (!this.device || port !== this.port || !s.putOpen || s.received)
            return s;
        const start = await port.ask(BLOCKS, [1, 0], `sending ${p.name}`);
        if (start.status !== ST.OK)
            return s;
        const total = 2 * p.frames.length;
        let whole = true;
        for (let at = 0, seq = 0; at < total && whole && !(opt.signal && opt.signal.aborted); at += BLOCK, seq++) {
            const b = frameBytes(p.frames, at / 2, Math.min(total, at + BLOCK) / 2);
            whole = await this.transfer(blockHeader(seq, b)) && await this.transfer(b);
            if (whole)
                onProgress({ done: at + b.length, total });
        }
        let r = await this.blocks();
        for (let end = port.o.now() + port.o.writeWait; whole && r.run === RUN && port.o.now() < end; r = await this.blocks()) {
            if (opt.signal && opt.signal.aborted)
                break;
            await port.o.sleep(port.o.poll);        // the last blocks are being written
        }
        if (r.run !== DONE) {
            await port.ask(BLOCKS, [2], `sending ${p.name}`);
            this.failed = true;                     // SysEx from here on, until the Digitone is connected again
            await this.drop();
        }
        return status(port);
    }
}

// ---- when the page uses it ----

const wait = ms => new Promise(r => setTimeout(r, ms));
const ALLOWED = 'digiwerk-fast-usb';                    // in the browser's storage: the user has chosen the device once
const CHOOSE = 120000;                                  // ms the second click is waited for; the Digitone is kept in the mode that long
const REST = 20000;                                     // ms after the last sample: back to the mode of USB CONFIG

// page: { conn, link (midiLink), isDigitone, say (sayUnit), after (the element the button stands behind), sending () => whether samples wait or are being sent }
// -> { ready() => a promise of what putSample takes as opt.fast (undefined: SysEx), moving(), attached(port), lost() }
export function fastChannel(page, usb = typeof navigator === 'undefined' ? null : navigator.usb, store = globalThis.localStorage) {
    const { conn } = page;
    if (!usb)                                           // no WebUSB: the page as it always was
        return { ready: async () => undefined, moving: () => false, attached() {}, lost() {} };
    const button = h('button', { class: 'btn', type: 'button', hidden: true, title: 'Samples go over a faster USB channel once you have chosen the Digitone in the browser\'s window. The browser asks once.' });
    let fast = null, offered = Promise.resolve(false), has = false, clicked = false, picked = null, rest = 0, limit = 0, turn = Promise.resolve();
    const allowed = () => { try { return store.getItem(ALLOWED) === '1'; } catch (e) { return false; } };
    const allow = yes => { try { if (yes) store.setItem(ALLOWED, '1'); else store.removeItem(ALLOWED); } catch (e) { /* no storage: the button every time */ } };
    const show = () => { setText(button, picked ? 'Choose the Digitone' : 'Allow fast USB'); button.hidden = !picked && (!has || allowed() || clicked || !!fast.device); };
    const inTurn = f => { const r = turn.then(f); turn = r.catch(() => {}); return r; };       // there and back, one after another
    page.after.after(button);

    const ports = () => [conn.midi.outputs, conn.midi.inputs].map(m => [...m.values()].find(x => page.isDigitone(x) && x.state === 'connected'));
    // the MIDI ports go and come back; ones that never seem to go are taken after 2 seconds
    async function relink() {
        for (let t = 0; t < 2000 && ports().every(Boolean); t += 50) await wait(50);
        for (let t = 0; t < 10000; t += 100) {
            const [out, inp] = ports();
            if (out && inp) {
                await wait(300);
                await Promise.all([out.open(), inp.open()]);
                Object.assign(conn, { out, inp });
                return page.link(out, inp);
            }
            await wait(100);
        }
        throw new LibError('The Digitone did not come back. Connect the USB cable again.', 'silent');
    }
    // the browser's window, which opens only right after a click. By the time the Digitone is back that may be too long ago: then once more
    const choose = async ids => {
        if (!clicked) {                                 // chosen once, but not any more: taken back in the browser's settings, or another Digitone
            allow(false);
            throw new Error('it has to be chosen again');
        }
        try {
            return await usb.requestDevice({ filters: [ids] });
        } catch (e) {
            if (e.name !== 'SecurityError') throw e;
            await new Promise((go, no) => {
                picked = go;
                limit = setTimeout(() => { picked = null; no(new Error('the Digitone was not chosen')); }, CHOOSE);
                show();
                page.say('Press "Choose the Digitone".');
            });
            return usb.requestDevice({ filters: [ids] });
        }
    };
    // back, once nothing has been sent for a while: the mode of USB CONFIG may have USB audio, this one has not
    function later() {
        clearTimeout(rest);
        rest = setTimeout(() => {
            const mine = fast;
            if (!mine || !mine.there) return;
            if (page.sending() || clicked) return later();
            inTurn(() => mine.off()).catch(later);
        }, REST);
    }
    button.onclick = () => {
        if (picked) { const go = picked; clearTimeout(limit); picked = null; show(); go(); return; }
        const mine = fast;
        clicked = true;
        mine.failed = false;
        show();
        inTurn(async () => {
            try {
                await mine.on();
                allow(true);
                page.say('');
            } catch (e) {
                page.say(e.message, true);
            }
            if (fast !== mine) return;
            clicked = false;
            show();
            later();
        });
    };
    const way = { send: async (port, p, s, onProgress, opt) => { try { return fast ? await fast.send(port, p, s, onProgress, opt) : s; } finally { later(); } } };
    // a page that is closed sends it back at once; without this the lease does, three minutes after its last question
    globalThis.addEventListener('pagehide', () => { if (fast && fast.mine && conn.port) conn.port.link.send(message(USB, [BACK])); });
    return {
        // before a sample. Whatever is in the way (no mod, not allowed yet, USB audio in use), the answer is SysEx and never a question
        async ready() {
            clearTimeout(rest);
            const mine = fast;
            await offered;
            if (!mine || mine !== fast || !has || clicked) return undefined;
            if (!mine.device && !mine.failed && allowed())
                await inTurn(() => mine.device || mine.on()).catch(() => {});
            later();
            if (fast === mine) show();
            return mine.device ? way : undefined;
        },
        moving: () => !!fast && fast.moving,
        attached(port) {
            if (!conn.midi) return;                     // the demo
            const mine = fast = new FastUsb(port, { usb, relink, choose, knows: allowed });
            offered = mine.offered().catch(() => false).then(x => { if (fast === mine) { has = x; show(); } });
        },
        lost() { if (fast) fast.lost(); clearTimeout(rest); clearTimeout(limit); fast = picked = null; has = clicked = false; turn = Promise.resolve(); button.hidden = true; },
    };
}
