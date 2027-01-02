// SPDX-License-Identifier: GPL-2.0-or-later
// test_drivefast_unit.mjs - the fast USB channel's page side (drivefast.js) against the UNIT's code: sample-store and
// fast-usb-dn2 (FU1T, scripts/fu_build.py) in the ColdFire emulator, through scripts/fast_bridge.py.
//   node tools/patcher/web/test_drivefast_unit.mjs
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { createInterface } from 'node:readline';
import * as D from './drivelib.js';
import { FastUsb } from './drivefast.js';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..', '..');
const child = spawn('uv', ['run', 'python', '../../scripts/fast_bridge.py'], { cwd: join(ROOT, 'vendor', 'digikit'), stdio: ['pipe', 'pipe', 'inherit'] });
const lines = [], waiters = [];
createInterface({ input: child.stdout }).on('line', l => { const w = waiters.shift(); if (w) w(l); else lines.push(l); });
child.on('exit', () => { while (waiters.length) waiters.shift()(null); });
const nextLine = () => new Promise(r => { if (lines.length) r(lines.shift()); else waiters.push(r); });
let chain = Promise.resolve();              // the bridge does one thing at a time
const cmd = line => { const r = chain.then(async () => { child.stdin.write(line + '\n'); const l = await nextLine(); if (l === null) throw new Error('the bridge ended'); return l; }); chain = r.catch(() => {}); return r; };
const look = async () => JSON.parse((await cmd('X')).slice(2));
const hex = b => Buffer.from(b).toString('hex');

let clock = 0, there = 0, transfers = 0, fault = null;       // fault: { at: the transfer, how: 'pull' | 'spoil' | 'break' }
const sent = [];                                            // the messages' numbers
const newLink = () => {
    const queue = [];
    let last = null;
    return {
        send(b) { queue.length = 0; sent.push(b[5]); last = cmd('M ' + hex(b)).then(l => { if (l !== 'R -') queue.push(Uint8Array.from(Buffer.from(l.slice(2), 'hex'))); }); },
        async receive(ms) { await last; if (queue.length) return queue.shift(); clock += ms; return null; },
    };
};
const device = {
    vendorId: 0x1935, productId: 0x5758, configuration: {},
    async open() {}, async close() {}, async claimInterface() {}, async clearHalt() { await cmd('H'); },
    async transferOut(ep, bytes) {
        const f = fault && fault.at === transfers++ ? fault.how : '';
        if (f === 'pull') { await cmd('P'); throw new Error('The device was disconnected.'); }
        if (f === 'break') return { status: 'stall', bytesWritten: 0 };
        const b = Uint8Array.from(bytes);
        if (f === 'spoil') b[b.length >> 1] ^= 1;
        return await cmd('O ' + hex(b)) === 'O 1' ? { status: 'ok', bytesWritten: b.length } : { status: 'stall', bytesWritten: 0 };
    },
};
const port = new D.Port(newLink(), { now: () => clock, sleep: async ms => { clock += ms; await cmd('T 20'); } });
const fast = new FastUsb(port, { usb: { getDevices: async () => [device] }, relink: async () => { there = Number((await cmd('U')).slice(2)); return newLink(); }, every: () => () => {} });

let failed = 0, passed = 0;
const check = (ok, what, extra = '') => { console.log((ok ? 'PASS  ' : 'FAIL  ') + what + (ok ? '' : '  ' + JSON.stringify(extra))); if (ok) passed++; else failed++; };
const tone = (n, f) => D.prepare({ channels: [Float32Array.from({ length: n }, (_, i) => 0.8 * Math.sin(2 * Math.PI * f * i / 48000))], rate: 48000 }, { name: `T${n}` });
const writes = () => sent.filter(c => c === D.CMD.WRITE).length;

// a sample to the unit, then into a slot: the store's loader reads it back from the +Drive, and the bridge compares
let slot = 1;
const put = async p => {
    const w = writes(), e = await D.putSample(port, p, 0, () => {}, { fast });
    await D.assign(port, [[slot, e.number]]);
    for (let i = 0; i < 200 && !(await look()).held[slot]; i++) await cmd('T 50');
    const x = await look(), s = x.library[e.number];
    return { ok: e.id === p.id && s.frames === p.frames.length && x.held[slot++] === true, writes: writes() - w, held: x.held };
};

check(await fast.offered(), 'the unit offers it');
await fast.on();
check(there === 1 && fast.device, 'there', there);
for (const n of [4, 32768, 32769, 150001]) {
    const r = await put(tone(n, 220));
    check(r.ok && !r.writes, `${n} frames, without a WRITE`, r);
}
for (const [how, at, what] of [['break', 2, 'a transfer that fails'], ['spoil', 3, 'a damaged block'], ['pull', 3, 'the cable pulled']]) {
    if (!fast.device) await fast.on();
    transfers = 0;
    fault = { at, how };
    const r = await put(tone(100000 + at, 330));
    fault = null;
    check(transfers > at, `${what}: it got that far`, transfers);
    check(r.ok && r.writes > 0 && !fast.device, `${what}: the rest by SysEx, the sample whole`, r);
}
await fast.on();
const r = await put(tone(70000, 440));
check(r.ok && !r.writes, 'and the fast way again', r);
await fast.off();
check(!there && !fast.device, 'back in USB MIDI', there);
const s = await put(tone(9000, 550));
check(s.ok && s.writes > 0, 'where samples go by SysEx', s);

child.stdin.write('Q\n');
console.log(`${passed} passed, ${failed} failed`);
process.exit(failed ? 1 : 0);
