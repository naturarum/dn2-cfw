// SPDX-License-Identifier: GPL-2.0-or-later
// test_library_unit.mjs - the web library's own code (smplib.js) against the UNIT's code: sample-store 0.8 in the
// ColdFire emulator with the real SM8A DSP, through scripts/sma_bridge.py (dn2-cfw notes/SMP10). Slow (minutes).
//   node tools/patcher/web/test_library_unit.mjs
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { createInterface } from 'node:readline';
import * as lib from './smplib.js';

const HERE = dirname(fileURLToPath(import.meta.url)), ROOT = join(HERE, '..', '..', '..');
const child = spawn('uv', ['run', 'python', '../../scripts/sma_bridge.py'], {
    cwd: join(ROOT, 'vendor', 'digikit'), stdio: ['pipe', 'pipe', 'inherit'],
    env: { ...process.env, DT2_SYX: '../../out/SM2/SM2.syx', DT2_SECTIONS: '../../out/SM2/emu/sections' } });
const lines = [], waiters = [];
createInterface({ input: child.stdout }).on('line', l => { const w = waiters.shift(); if (w) w(l); else lines.push(l); });
const nextLine = () => new Promise(r => { const l = lines.shift(); if (l !== undefined) r(l); else waiters.push(r); });
const cmd = async text => { child.stdin.write(text + '\n'); return nextLine(); };
const hex = b => Buffer.from(b).toString('hex');
// the link the library talks through: every message is answered (or not) before the next goes
const queue = [];
let chain = Promise.resolve();
const link = {
    send(bytes) { chain = chain.then(async () => { const l = await cmd('M ' + hex(bytes)); if (l !== 'R -') queue.push(Uint8Array.from(Buffer.from(l.slice(2), 'hex'))); }); },
    async receive() { await chain; return queue.shift() || null; },
};
const look = async slot => JSON.parse((await cmd('X ' + slot)).slice(2));
const opt = { sleep: async () => { await cmd('T 20'); }, poll: 1 };

let failed = 0;
const check = (ok, what, extra = '') => { console.log((ok ? 'PASS  ' : 'FAIL  ') + what + (ok ? '' : '  ' + extra)); if (!ok) failed++; };
const tone = (n, hz, f, a = 0.8) => ({ channels: [Float32Array.from({ length: n }, (_, i) => a * Math.sin(2 * Math.PI * f * i / hz) * Math.exp(-i / n * 2))], rate: hz });
const good = (x, p) => x.used && x.frames === p.frames.length && x.dsp_frames === x.frames && x.dsp_offset === x.offset && x.data_equal && x.sum_ok && x.magic;

try {
    const h = await lib.hello(link, opt);
    check(h.version === 8 && h.poolBytes === lib.POOL_DATA && h.seq === 0, 'hello: version 8, the pool\'s room, no catalog yet', JSON.stringify(h));
    let cat = await lib.readCatalog(link, () => {}, opt);
    check(cat.entries.length === 64 && cat.entries.every(e => !e.used), 'readCatalog: 64 empty slots');

    const pA = lib.prepareAudio(tone(9000, 48000, 220), { name: 'kick one.wav' });
    const pB = lib.prepareAudio(tone(5001, 44100, 440), { name: 'snare' });
    const pC = lib.prepareAudio(tone(14000, 32000, 110), { name: 'long pad' });
    let prog = 0;
    const rA = await lib.placeSample(link, cat.entries, 3, pA, () => { prog++; }, opt);
    cat = await lib.readCatalog(link, () => {}, opt);
    const rB = await lib.placeSample(link, cat.entries, 1, pB, () => {}, opt);
    cat = await lib.readCatalog(link, () => {}, opt);
    const rC = await lib.placeSample(link, cat.entries, 64, pC, () => {}, opt);
    cat = await lib.readCatalog(link, () => {}, opt);
    const [xA, xB, xC] = [await look(3), await look(1), await look(64)];
    check(good(xA, pA) && good(xB, pB) && good(xC, pC) && prog > 2, 'placeSample x3: on the +Drive, in the DSP, their sums right, the entries live',
          JSON.stringify([xA, xB, xC]));
    check(cat.entries[2].name === pA.name && cat.entries[2].frames === 9000 && cat.entries[0].hz === 44100 && cat.entries[63].used
          && hex(cat.outlines[3]) === hex(pA.outline) && rA.state.step === lib.STEP.DONE,
          'readCatalog: the names, rates and outlines as sent', JSON.stringify(cat.entries[2]));

    await lib.rename(link, 1, 'SNARE TWO', opt);
    await lib.swap(link, 1, 20, opt);
    await lib.remove(link, 3, opt);
    cat = await lib.readCatalog(link, () => {}, opt);
    const [x1, x20, x3] = [await look(1), await look(20), await look(3)];
    check(!x1.used && x1.dsp_frames === 0 && good(x20, pB) && x20.name === 'SNARE TWO' && !x3.used && x3.dsp_frames === 0
          && cat.entries[19].name === 'SNARE TWO' && !cat.entries[2].used,
          'rename, swap to an empty slot, remove: the catalog and the DSP\'s directory follow', JSON.stringify([x1, x20, x3]));

    // the gap slot 3 left is reused by a sample that fits it; then a move to another place
    const pD = lib.prepareAudio(tone(6000, 48000, 330), { name: 'fits the gap' });
    const rD = await lib.placeSample(link, cat.entries, 5, pD, () => {}, opt);
    cat = await lib.readCatalog(link, () => {}, opt);
    const x5 = await look(5);
    check(good(x5, pD) && x5.offset === lib.POOL_START && rD.moved === 0, 'a new sample takes the gap a removed one left', JSON.stringify(x5));
    const to = 0x38000;
    await lib.move(link, 5, to, () => {}, opt);
    const x5b = await look(5);
    check(good(x5b, pD) && x5b.offset === to, 'move: the sample at its new place on the +Drive and in the DSP', JSON.stringify(x5b));

    // a +Drive error on a piece: the library sends it again
    const pE = lib.prepareAudio(tone(3000, 48000, 550), { name: 'retry' });
    cat = await lib.readCatalog(link, () => {}, opt);
    let tripped = false;
    const flaky = { send(b) { if (!tripped && b[5] === lib.CMD.WRITE) { tripped = true; chain = chain.then(() => cmd('FAIL 1')); link.send(b); chain = chain.then(async () => { await cmd('T 30'); await cmd('FAIL 0'); }); } else link.send(b); },
                    receive: ms => link.receive(ms) };
    await lib.placeSample(flaky, cat.entries, 7, pE, () => {}, opt);
    const x7 = await look(7);
    check(tripped && good(x7, pE), 'a piece the +Drive refused once is sent again, the sample whole', JSON.stringify(x7));

    // power off and on: everything loaded and checked again
    await cmd('BOOT');
    const s = await lib.settle(link, () => {}, opt);
    cat = await lib.readCatalog(link, () => {}, opt);
    const after = [await look(5), await look(7), await look(20), await look(64)];
    check(s.failed.length === 0 && s.step === lib.STEP.DONE && good(after[0], pD) && good(after[1], pE) && good(after[2], pB) && good(after[3], pC)
          && cat.entries.filter(e => e.used).length === 4,
          'after a power cycle: four samples loaded and checked, the catalog as left', JSON.stringify({ s, after }));

    await lib.clearAll(link, opt);
    cat = await lib.readCatalog(link, () => {}, opt);
    const x20c = await look(20);
    check(cat.entries.every(e => !e.used) && !x20c.magic, 'clearAll: an empty library, the DSP\'s directory off');
} catch (e) {
    check(false, 'no exception', e && (e.stack || e.message));
}
child.stdin.write('Q\n');
child.stdin.end();
console.log(failed ? `${failed} FAILED` : 'all passed');
process.exit(failed ? 1 : 0);
