// SPDX-License-Identifier: GPL-2.0-or-later
// test_osupdate_unit.mjs - step 03's sending (osupdate.js) against Elektron's OWN update code: the main OS in an emulator,
// through scripts/osup_bridge.py (dn2-cfw notes/FT01). Needs vendor/digikit and a boot snapshot; about a minute.
//   node tools/patcher/web/test_osupdate_unit.mjs [ID]            (default: release.json's build)
//   node tools/patcher/web/test_osupdate_unit.mjs [ID] --screens  only makes the screens step 03 shows, from the build's own OS
// 1. The stand-in of the other tests (osfake.js) and the OS get the same questions, wrong ones among them: the same answers.
// 2. The page's sender puts the build on Elektron's OS and on the build itself, and Elektron's file on the build: whole,
//    checked by the OS's own checksum and signature, and it asks UPGRADE OS NOW?. After NO the next one goes through, after
//    YES the flash holds exactly the file.
// 3. Blocks and answers lost, Stop, an attempt left halfway: the OS's screens and states are what the page says they are.
// 4. YES, and another file sent while it writes: the Digitone's screen stays as it is until the page is told that the normal
//    one is there; told so wrongly, it still starts nothing, and the flash holds exactly the first file.
import { spawn } from 'node:child_process';
import { mkdirSync, readFileSync, readdirSync, rmSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { createInterface } from 'node:readline';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import * as U from './osupdate.js';
import { Clock, Midi, FakeDigitone } from './osfake.js';

const HERE = dirname(fileURLToPath(import.meta.url)), ROOT = join(HERE, '..', '..', '..');
const args = process.argv.slice(2), SCREENS = args.includes('--screens');
const ID = args.find(a => !a.startsWith('-')) || JSON.parse(readFileSync(join(HERE, 'release.json'), 'utf8')).build;
const read = p => new Uint8Array(readFileSync(join(ROOT, p))), sha = b => createHash('sha256').update(b).digest('hex');
const BUILD = read(`out/${ID}/${ID}.syx`), STOCK = read('elektron-firmware/Digitone_II_OS1_12.syx');
const build = U.sealed(`${ID}.syx`, BUILD, sha(BUILD), true), stock = U.sealed("Elektron's OS 1.12", STOCK, sha(STOCK), false);
const FILES = new Map([[sha(BUILD), { os: '1.12', library: 11 }], [sha(STOCK), { os: '1.12', library: null }]]);
const hexed = b => Buffer.from(b).toString('hex');

/** what an OS file puts into the flash: 101 bytes a message, 7 in 8; its size and checksum, then this */
function container(syx) {
    const parts = [];
    for (let i = 16; i < syx.length - 16; i += 128)
        parts.push(U.unpack7(syx.subarray(i + 10, i + 126)).subarray(0, 101));
    const all = Buffer.concat(parts);
    return all.subarray(8, 8 + all.readUInt32BE(0));
}

let failed = 0, passed = 0;
const check = (ok, what, extra) => {
    console.log((ok ? 'PASS  ' : 'FAIL  ') + what + (ok ? '' : `  ${JSON.stringify(extra)}`));
    ok ? passed++ : failed++;
};

/** the OS in the emulator, as a device on the page's MIDI ports. onMessage, onAnswer: as FakeDigitone's */
class RealDigitone {
    constructor(name, midi, dir) {
        this.port = 'Elektron Digitone II';
        this.os = name;
        this.dir = join(ROOT, dir);
        mkdirSync(this.dir, { recursive: true });
        this.child = spawn('uv', ['run', 'python', '../../scripts/osup_bridge.py', name, this.dir],
                           { cwd: join(ROOT, 'vendor', 'digikit'), stdio: ['pipe', 'pipe', 'ignore'] });
        const lines = [], waiters = [];
        createInterface({ input: this.child.stdout }).on('line', l => { const w = waiters.shift(); w ? w(l) : lines.push(l); });
        this.child.on('exit', () => { while (waiters.length) waiters.shift()(''); });
        const next = () => new Promise(r => lines.length ? r(lines.shift()) : waiters.push(r));
        this.tail = Promise.resolve();
        this.cmd = line => this.tail = this.tail.then(async () => {
            this.child.stdin.write(line + '\n');
            const l = await next();
            if (!l || l[0] !== line[0].replace('M', 'R'))
                throw new Error(`the emulator ended or lost its place at "${line.slice(0, 60)}": ${l}`);
            return l;
        });
        midi.plug(this);
    }

    /** a message's answer, straight */
    async put(m) {
        const a = (await this.cmd(`M ${hexed(m)}`)).split(' ')[1];
        return a === '-' ? null : Uint8Array.from(Buffer.from(a, 'hex'));
    }

    async hear(m) {
        const a = this.onMessage ? this.onMessage(m, U.parse(m)) : m;
        if (a && a[1] === 0x7D && this.os === 'stock')
            return this.cmd(`F ${hexed(a)}`);           // Elektron's OS has no answer to the library's question
        const b = a && await this.put(a);
        const c = b && this.onAnswer ? this.onAnswer(b, U.parse(b)) : b, p = this.ports && this.ports[0];
        if (c && p && p.onmidimessage)
            p.onmidimessage({ data: c });
    }

    async state() { return JSON.parse((await this.cmd('X')).slice(2)); }

    async press(...keys) { await this.cmd(`K ${keys.join(' ')}`); }

    /** what it has written to its flash since YES */
    async flash() { return JSON.parse((await this.cmd('I')).slice(2)); }

    /** until it restarts, or s emulated seconds -> is that file in its flash, from 0x80000 on, and nothing else? */
    async flashed(syx, s = 20) {
        let f = await this.flash();
        for (; s > 0 && !f.restarts; s -= 0.5) {
            await this.cmd('W 0.5');
            f = await this.flash();
        }
        const image = readFileSync(f.path), c = container(syx), rest = image.subarray(c.length);
        return { ...f, exact: f.lowest === 0x80000 && image.subarray(0, c.length).equals(c) && rest.length < 512 };
    }

    /** how many pixels of two panels differ */
    static differ(a, b) { return [...a].filter((x, i) => x !== b[i]).length; }

    /** the panel now: OUT/name.png, and its pixels as text */
    async screen(name) {
        await this.cmd('W 1.2');
        await this.cmd(`P ${name}`);
        return readFileSync(join(this.dir, `${name}.txt`), 'utf8');
    }

    end() { this.child.stdin.end('Q\n'); }
}

const block = (m, r) => r && r.type === U.CMD.WRITE && m.length > 100;             // not the question what it holds
const took = r => r && r.type === (U.CMD.WRITE | 0x80) && r.body.subarray(0, 4).some(x => x);       // the answer to a block

/** a page and its Digitone. All time is the emulator's: what the page waits passes there, times faster; an answer is
 *  late when the OS has dealt with everything and the time has passed. A restart takes the Digitone off USB */
async function page(os, what, { dir = `out/patcher/osupdate/${os}-${what}`, faster = 1 } = {}) {
    const midi = new Midi(), unit = new RealDigitone(os, midi, dir), seen = [];
    let t = 1e12, memo = 0;
    const pass = ms => { t += ms; return unit.cmd(`W ${ms / 1000 / faster}`); }, turn = () => new Promise(r => setImmediate(r));
    const clock = { now: () => t, date: () => t, rest: () => Promise.resolve(),
        async sleep(ms) {
            await pass(ms);
            if (unit.ports && (await unit.flash()).restarts)
                midi.unplug(unit);
        },
        after(ms, fn) {
            let off = false;
            (async () => {
                await turn();
                await unit.tail;
                await turn();
                if (!off)
                    await pass(ms);
                if (!off)
                    fn();
            })();
            return () => { off = true; };
        } };
    const u = new U.Update({ clock, access: async () => midi, alone: async () => () => {}, changed: s => seen.push(s.at),
                             memo: { get: () => memo, set: v => { memo = v; } } });
    const send = async file => {
        u.forget();
        u.ask(file);
        await u.yes();
        return u.s;
    };
    return { unit, u, send, seen, clock };
}
const TEXT = readFileSync(join(HERE, 'osupdate.js'), 'utf8');

// ---- 1. the stand-in and the OS, question by question ----

async function side() {
    const { unit } = await page('stock', 'side'), clock = new Clock();
    const fake = new FakeDigitone(clock, new Midi(), { files: FILES });
    const be32 = n => [n >>> 24, n >>> 16 & 0xFF, n >>> 8 & 0xFF, n & 0xFF], ascii = s => [...new TextEncoder().encode(s), 0];
    const start = (size = BUILD.length, kind = 'sysex') => [0x50, [...be32(size), ...ascii(kind), 1]];
    const write = (at, n = U.BLOCK, crc) => { const b = BUILD.subarray(at, at + n); return [0x51, [...be32(crc === undefined ? U.crc32(b) : crc), ...be32(n), ...be32(at), ...b]]; };
    const changed = at => { const [t, b] = write(at); b[12 + 200] ^= 1; return [t, [...be32(U.crc32(b.slice(12))), ...b.slice(4)]]; };
    const end = [0x52, [0]], held = [0x51, new Array(12).fill(0)];
    const all = [['ping', 1, []], ['version', 2, []],
        ['a write with nothing going on', ...write(0)], ['holds?', ...held], ['end', ...end], ['another kind of file', ...start(1000, 'wave')],
        ['start', ...start()], ['holds?', ...held], ['start again', ...start()], ['block 1', ...write(0)], ['block 2', ...write(2048)], ['block 2 again', ...write(2048)],
        ['block 1 again', ...write(0)], ['holds?', ...held], ['block 3, wrong CRC', ...write(4096, 2048, 7)], ['block 3', ...write(4096)], ['start in the middle', ...start()], ['ping', 1, []],
        ['end', ...end], ['block 4 after it', ...write(6144)], ['start', ...start()], ['block 1', ...write(0)], ['block 3: one missing', ...write(4096)], ['holds?', ...held],
        ['block 4 after the error', ...write(6144)], ['end after the error', ...end], ['start', ...start()], ['block 1 with a changed byte', ...changed(0)], ['start after an error', ...start()],
        ['a block that is no SysEx', ...write(20)], ['end', ...end], ['start', ...start()], ['half a block', ...write(0, 1000)], ['the next half', ...write(1000, 1000)], ['a very long one', ...write(2000, 4000)], ['end', ...end],
        ['end twice', ...end]];
    const wrong = [];
    let seq = 100;
    for (const [what, type, body] of all) {
        const m = U.message(++seq, type, body), real = U.parse(await unit.put(m)), mine = U.parse(fake.answer(m));
        if (!real || real.type !== mine.type || real.req !== seq || hexed(real.body) !== hexed(mine.body))
            wrong.push([what, real && hexed(real.body), hexed(mine.body)]);
    }
    unit.end();
    check(!wrong.length, `the stand-in answers ${all.length} questions as the OS does, every byte`, wrong);
}

// ---- 2. whole files ----

async function whole(os, file, name, opt) {
    const p = await page(os, `whole-${name}`, opt), { unit, send } = p, normal = await unit.screen('normal'), t = performance.now();
    const s = await send(file), x = await unit.state();
    check(s.at === 'confirm' && x.state === 3 && x.got === file.size && x.total === file.size && !x.error,
          `${file.name} on ${os === 'stock' ? "Elektron's OS" : os}: ${x.blocks} blocks, its checksum and signature right for the OS (${((performance.now() - t) / 1000).toFixed(0)} s here)`, [s, x]);
    check(s.unit.name === 'Digitone II' && s.unit.os === '1.12' && s.unit.library === (os === 'stock' ? null : 11), `it was told as what it is: ${U.words({ ...s, at: 'ready' }).line}`, s.unit);
    return { ...p, normal, asks: await unit.screen('asks') };
}

async function no() {
    const { unit, u, send, seen, clock, asks } = await whole('stock', build, 'build', { faster: 20 });      // nothing is written here
    await unit.press('no');
    const after = await unit.screen('after-no'), held = await U.holds(new U.Link(unit.ports[1], unit.ports[0], clock));
    check(asks !== after && held.count === build.size && held.whole, 'NO: the question goes, and it still tells that it holds the file', held);
    seen.length = 0;
    const first = await send(stock);
    await u.yes();                                      // its normal screen is there
    const s = u.s, x = await unit.state();
    check(first.at === 'leftover' && seen.includes('waiting') && s.at === 'confirm' && x.state === 3 && x.got === stock.size && !(await unit.flash()).bytes,
          'the next file: the page asks what the screen shows, waits its minute, then the file goes through; nothing has been written', [first, s, x]);
    unit.end();
}

async function yes() {
    const { unit } = await whole(ID, stock, 'stock');
    await unit.press('yes');
    const seen = new Set();
    for (let i = 0; i < 4; i++)
        seen.add(await unit.screen(`yes-${i}`));
    const f = await unit.flashed(STOCK);
    check(seen.size >= 2 && f.exact, `YES: its screens go on, and its flash holds exactly the file: ${f.bytes} bytes from 0x${f.lowest.toString(16)} on`, [seen.size, f]);
    unit.end();
}

// ---- 4. a file sent while it writes ----

async function race() {
    const { unit, u, send, seen, normal } = await whole('stock', build, 'race'), starts = [], ends = [];
    await unit.cmd('E 2');                              // two seconds for each of the flash's eight blocks
    await unit.press('yes');
    for (let i = 0; i < 40 && (await unit.flash()).erased < 2; i++)
        await unit.cmd('W 0.5');
    unit.onMessage = (m, r) => {
        if (block(m, r) || (r && r.type === U.CMD.START))
            starts.push(r.type);
        if (r && r.type === U.CMD.END)
            ends.push(r.body[0]);
        return m;
    };
    seen.length = 0;
    const before = await unit.flash(), writes = await unit.screen('writes'), first = await send(stock), stays = await unit.screen('stays');
    check(before.erased > 0 && !before.restarts && first.at === 'leftover' && !ends.length && RealDigitone.differ(writes, normal) > 500 && RealDigitone.differ(stays, normal) > 500,
          'YES, then another file while it writes: the page asks what the screen shows, and the Digitone goes on saying that it writes',
          [before, first, ends, RealDigitone.differ(writes, normal), RealDigitone.differ(stays, normal)]);
    await u.yes();                                      // its normal screen is there: wrong
    const s = u.s, f = await unit.flashed(BUILD, 40);
    check(s.at === 'stopped' && s.why.code === 'installed' && seen.includes('waiting') && ends.join() === '0' && !starts.length && f.exact,
          `  told wrongly that its normal screen is there: it starts nothing ("${U.words(s).line}"), and the flash holds exactly the first one`, [s, ends, starts, f]);
    unit.end();
}

// ---- 3. what goes wrong ----

async function faults() {
    const { unit, u, send, seen } = await page(ID, 'faults'), before = await unit.screen('before');
    let n = 0, answers = 0;
    unit.onMessage = (m, r) => {
        if (!block(m, r))
            return m;
        n++;
        if (n === 60)
            u.cancel();
        const x = m.slice();
        x[500] ^= n === 20 ? 1 : 0;
        return n === 10 || n === 11 ? null : x;
    };
    unit.onAnswer = (m, r) => took(r) && ++answers === 30 ? null : m;
    let s = await send(build), x = await unit.state();
    check(s.at === 'stopped' && s.why.code === 'cancelled' && s.why.screen === 'left' && x.state === 0 && x.got === 0 && s.why.at === 2048 * (n - 4) && await unit.screen('stopped') === before,
          `two blocks lost, one damaged, one answer lost, then Stop at block ${n - 4}: every one was taken once, and its screen is as it was before`, [s, x, n]);
    // an attempt that a closed page left halfway
    unit.onMessage = unit.onAnswer = null;
    const be32 = v => [v >>> 24, v >>> 16 & 0xFF, v >>> 8 & 0xFF, v & 0xFF], b = BUILD.subarray(0, 2048);
    await unit.put(U.message(1, 0x50, [...be32(BUILD.length), ...new TextEncoder().encode('sysex\0'), 1]));
    await unit.put(U.message(2, 0x51, [...be32(U.crc32(b)), ...be32(2048), ...be32(0), ...b]));
    x = await unit.state();
    n = 0;
    unit.onMessage = (m, r) => { if (block(m, r) && ++n === 40) u.cancel(); return m; };
    s = await send(build);
    check(x.state === 2 && s.why.code === 'cancelled' && s.why.at === 2048 * 40 && seen.includes('sending'), 'an attempt that was left halfway is dropped, and the new one starts from the first block', [x, s]);
    // the person says NO, then YES to cancel, on the Digitone
    n = 0;
    let pressed = null;
    unit.onMessage = m => m;
    unit.onAnswer = (m, r) => { if (took(r) && ++n === 30) pressed = unit.press('no', 'yes'); return m; };
    s = await send(build);
    await pressed;
    check(s.at === 'stopped' && s.why.code === 'there', `NO and YES on the Digitone: "${U.words(s).line}"`, s);
    unit.end();
}

// ---- the screens step 03 shows ----

async function screens() {
    const { unit, u } = await page(ID, 'screens', { dir: `out/${ID}/emu/os-update` }), wants = [];
    unit.onAnswer = (m, r) => { if (took(r) && wants.push(0) === 1) wants.first = unit.screen('receiving'); return m; };
    u.ask(build);
    await u.yes();
    await wants.first;
    await unit.screen('asks');
    await unit.press('yes');
    const names = ['erasing', 'success'];           // WRITING FLASH goes by unseen: nothing is written here
    for (let i = 0, last = ''; i < 60 && names.length; i++) {
        await unit.cmd('W 0.25');
        await unit.cmd('P now');
        const t = readFileSync(join(unit.dir, 'now.txt'), 'utf8').split('\n').slice(0, 44).join('\n');         // above its bar, which moves
        if (last !== t)
            await unit.cmd(`P ${names.shift()}`);
        last = t;
    }
    unit.end();
    for (const f of readdirSync(unit.dir))
        if (/^now\.|\.leds\./.test(f))
            rmSync(join(unit.dir, f));
    console.log(`out/${ID}/emu/os-update/: ${readdirSync(unit.dir).filter(f => f.endsWith('.png')).join(' ')}; look at them before they go into the page`);
}

if (SCREENS)
    await screens();
else {
    const all = [no, race, yes, faults, side, () => whole(ID, build, 'itself').then(w => w.unit.end())];
    const next = async () => {                          // four emulators at a time
        for (let f; (f = all.shift());)
            await f().catch(e => check(false, String(e.stack)));
    };
    await Promise.all([next(), next(), next(), next()]);
    check(!/END, \[1\]/.test(TEXT), 'the sender has no line that sends another end than "end, 0"');
    console.log(failed ? `${failed} of ${passed + failed} failed` : `osupdate against ${ID}'s and Elektron's own OS: all ${passed} passed`);
}
process.exit(failed ? 1 : 0);
