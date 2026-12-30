// SPDX-License-Identifier: GPL-2.0-or-later
// test_osupdate.mjs - step 03's sending (osupdate.js) against the stand-in (osfake.js), on simulated time, in Node:
//   node tools/patcher/web/test_osupdate.mjs [ID]     (default: release.json's build; `make web` runs it)
// The build and Elektron's file go over whole and byte for byte; blocks and answers get lost, damaged, late or wrong;
// the cable comes out, the device is another one, other programs are at the port; NO, a restart that hangs; and in
// every case what the page says is true: nothing is called installed before the Digitone has restarted and answered.
import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { crc32 } from 'node:zlib';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import * as U from './osupdate.js';
import { Clock, Midi, FakeDigitone, nonsense } from './osfake.js';

const HERE = dirname(fileURLToPath(import.meta.url)), ROOT = join(HERE, '..', '..', '..');
const ID = process.argv[2] || JSON.parse(readFileSync(join(HERE, 'release.json'), 'utf8')).build;
const read = p => new Uint8Array(readFileSync(join(ROOT, p)));
const sha = b => createHash('sha256').update(b).digest('hex');
const BUILD = read(`out/${ID}/${ID}.syx`), STOCK = read('elektron-firmware/Digitone_II_OS1_12.syx');
const build = U.sealed(`${ID}.syx`, BUILD, sha(BUILD), true), stock = U.sealed("Elektron's OS 1.12", STOCK, sha(STOCK), false);
const SMALL = nonsense(1602), small = U.sealed(`${ID}.syx`, SMALL, sha(SMALL), true), BLOCKS = Math.ceil(SMALL.length / U.BLOCK);
const FILES = new Map([[sha(BUILD), { os: '1.12', library: 11 }], [sha(SMALL), { os: '1.12', library: 11 }], [sha(STOCK), { os: '1.12', library: null }]]);

let failed = 0, passed = 0;
const check = (ok, what, extra) => {
    console.log((ok ? 'PASS  ' : 'FAIL  ') + what + (ok ? '' : `  ${JSON.stringify(extra)}`));
    ok ? passed++ : failed++;
};
const same = (a, b) => a.length === b.length && a.every((x, i) => x === b[i]);
const CLAIMS = /\b(done|installed|success|updated|finished|complete)\b/i;

/** a Digitone on USB, a page, and everything the page said */
function scene(opt = {}, more = {}) {
    const clock = new Clock(), midi = new Midi(), unit = opt === null ? null : new FakeDigitone(clock, midi, { files: FILES, ...opt });
    const said = [];
    const memo = { v: 0, get() { return this.v; }, set(v) { this.v = v; } };
    const u = new U.Update({ clock, memo, access: async () => midi, alone: async () => () => {}, ...more,
                             changed: s => said.push({ t: clock.t, ...s, words: U.words(s) }) });
    const until = async (what, most = 600e3) => {
        const stop = clock.t + most;
        while (!what() && clock.t < stop)
            await clock.pass(20);
        return what();
    };
    const at = (...a) => until(() => a.includes(u.s.at));
    const start = async (file = small) => {         // the button, yes, and until the file goes or doesn't
        u.ask(file);
        clock.run(u.yes());
        await at('sending', 'ready', 'leftover', 'stopped');
    };
    return { clock, midi, unit, u, memo, said, until, at, start, run: p => clock.run(p),
             path: () => said.map(s => s.at).filter((x, i, a) => x !== a[i - 1]).join(' '),
             ends: () => unit.heard.map(m => U.parse(m)).filter(r => r && r.type === U.CMD.END).map(r => r.body[0]) };
}
const everyScene = [];                      // what every page said, for the last checks
const go = async (name, opt, f, more) => {
    const s = scene(opt, more);
    everyScene.push([name, s]);
    try {
        await f(s);
    } catch (e) {
        check(false, `${name}: ${e.stack}`);
    }
};

// ---- the messages ----

const hexed = b => Buffer.from(b).toString('hex'), bytes = h => Uint8Array.from(Buffer.from(h.replace(/ /g, ''), 'hex'));
const PONG = bytes('f0 00 20 3c 10 00 04 00 05 00 00 01 2b 16 00 01 02 03 04 06 07 09 00 50 52 51 53 54 55 56 00 57 58 59 5a 5b 5c ' +
    '5d 00 5e 44 69 67 69 74 6f 00 6e 65 20 49 49 00 f7');         // a Digitone II's own answer to a ping
check(hexed(U.message(0, 1)) === 'f0 00 20 3c 10 00 00 00 00 00 00 01 f7'.replace(/ /g, ''), 'a ping, byte for byte the one a Digitone II answered');
const pong = U.parse(PONG);
check(pong.seq === 5 && pong.req === 0 && pong.type === 0x81 && pong.body[0] === 0x2b && pong.body[1] === 22 && pong.body.length === 36,
      'its answer read', pong);
const all = Uint8Array.from({ length: 256 }, (_, i) => i), msg = U.parse(U.message(0x1234, 0x51, all));
check(same(msg.body, all) && msg.seq === 0x1234 && msg.type === 0x51 && U.message(1, 1, all).every((x, i, a) => i === 0 || i === a.length - 1 || x < 128),
      'every byte value goes through 7 in 8');
check([BUILD.subarray(0, 2048), BUILD.subarray(2048, 4097), all, new Uint8Array(0)].every(b => U.crc32(b) === crc32(b, 0xffffffff)),
      'the CRC is zlib\'s from ffffffff, the one the Digitone took');
check(U.parse(PONG.subarray(0, 40)) === null && U.parse(new Uint8Array(0)) === null && U.parse(bytes('f07d444757534100f7')) === null,
      'a cut message, none and another maker\'s: not read');

// ---- the file ----

const refused = f => { try { f(); return null; } catch (e) { return e.code; } };
const flipped = BUILD.slice(), most = nonsense(20763), over = nonsense(20764);
flipped[1000] ^= 1;
const tries = [() => U.sealed('x', flipped, build.sha256), () => U.sealed('x', BUILD.subarray(0, 1e6), sha(BUILD.subarray(0, 1e6))),
               () => U.sealed('x', PONG, sha(PONG)), () => U.sealed('x', over, sha(over)), () => U.sealed('x', most, sha(most))].map(refused);
check(tries.join() === 'file,file,file,file,', 'refused: a changed byte, a cut file, another file, one a message too big for the Digitone\'s 2 MiB', tries);
await go('unsealed', {}, async s => {
    const link = new U.Link(...['output', 'input'].map(t => s.unit.ports.find(p => p.type === t)), s.clock);
    const e = await s.run(U.send(link, { name: 'x', size: BUILD.length, sha256: build.sha256 })).catch(x => x);
    check(e.code === 'file' && !s.unit.heard.length, 'only a file this page has checked can be sent', e);
});
const mine = BUILD.slice(), kept = U.sealed(`${ID}.syx`, mine, sha(mine), true);
mine.fill(0);

// ---- the straight way, there and back ----

await go('straight', {}, async s => {
    await s.start(kept);
    await s.at('confirm', 'stopped');
    check(s.u.s.at === 'confirm' && same(s.unit.file, BUILD) && s.unit.blocks === Math.ceil(BUILD.length / U.BLOCK) && s.unit.screen === 'asks',
          `${ID}.syx on Elektron's OS: ${s.unit.blocks} blocks, byte for byte, although the page's copy was wiped after the check; it asks UPGRADE OS NOW?`);
    check(s.unit.total === BUILD.length, 'the start names the file\'s size as the OS reads it', s.unit.total);
    await s.clock.pass(300e3);
    check(s.u.s.at === 'confirm' && s.unit.installed === null, 'nothing happens without YES, five minutes long');
    s.unit.press('yes');
    await s.at('done', 'stopped');
    check(s.path() === 'backup asking looking ready sending confirm restarting done' && s.u.s.sure && s.unit.installed === build.sha256 && s.u.s.unit.library === 11,
          'YES, the restart, its answer: done', s.path());
    check(!s.ends().length && !s.unit.wrongEnd, 'no end but "end, 0" was ever sent');
    check(/OS 1\.12 with Digiwerk/.test(U.words(s.u.s).line) && U.words(s.u.s).more[0].includes(ID), 'it says what runs, and where the build\'s name shows');
    check(!s.u.link && !s.u.free && s.unit.ports.every(p => p.connection === 'closed'), 'the port is free again');
});
await go('back', { library: 11 }, async s => {
    await s.start(stock);
    await s.at('confirm', 'stopped');
    check(s.said[0].words.more[1].includes('USB MULTI/MIDI') && s.said.find(x => x.at === 'ready').words.line.includes('OS 1.12 with Digiwerk') && same(s.unit.file, STOCK) && !s.unit.wrongEnd,
          'the way back: Elektron\'s own file on Digiwerk, byte for byte');
    s.unit.press('yes');
    await s.at('done', 'stopped');
    check(s.u.s.at === 'done' && s.u.s.sure && /^Done\. .*It runs OS 1\.12\.$/.test(U.words(s.u.s).line) && !U.words(s.u.s).more.length, 'and OS 1.12 answers without Digiwerk', U.words(s.u.s));
});

// ---- blocks and answers that get lost, damaged, late or wrong ----

/** f(n): what happens to the n-th write of the file (from 0) or to its answer */
const nth = f => {
    let n = 0, asked = 0;                           // the question what it holds is a write of nothing: not counted
    return (m, r) => {
        if (!r || (r.type & 0x7F) !== U.CMD.WRITE)
            return m;
        if (r.type & 0x80 ? r.req === asked : r.body.length === 12) {
            asked = r.type & 0x80 ? asked : r.seq;
            return m;
        }
        return f(n++, m);
    };
};
/** the same for answers: one to a block has a count, one to that question before the first block has none */
const nthAnswer = f => { let n = 0; return (m, r) => r && r.type === 0xD1 && r.body.subarray(0, 4).some(x => x) ? f(n++, m) : m; };
const garbled = m => { const x = m.slice(); x[900] ^= 1; return x; };
for (const [what, opt] of [
    ['a lost block', { onMessage: nth((n, m) => n === 50 ? null : m) }],
    ['a lost answer', { onAnswer: nthAnswer((n, m) => n === 70 ? null : m) }],
    ['two lost in a row', { onMessage: nth((n, m) => n === 3 || n === 4 ? null : m) }],
    ['the first block lost', { onMessage: nth((n, m) => n === 0 ? null : m) }],
    ['a block damaged on the way', { onMessage: nth((n, m) => n === 90 ? garbled(m) : m) }],
    ['a block\'s answer lost, the block then damaged', { onAnswer: nthAnswer((n, m) => n === 40 ? null : m), onMessage: nth((n, m) => n === 41 ? garbled(m) : m) }],
    ['the last block lost', { onMessage: nth((n, m) => n === BLOCKS - 1 ? null : m) }],
    ['the last answer lost', { onAnswer: nthAnswer((n, m) => n === BLOCKS - 1 ? null : m) }],
    ['every 5th message and every 7th answer lost', { onMessage: nth((n, m) => n % 5 === 4 ? null : m), onAnswer: nthAnswer((n, m) => n % 7 === 6 ? null : m) }],
])
    await go(what, opt, async s => {
        await s.start();
        await s.at('confirm', 'stopped');
        check(s.u.s.at === 'confirm' && same(s.unit.file, SMALL) && s.unit.blocks === BLOCKS && s.unit.writes >= BLOCKS,
              `${what}: sent again, the file whole and nothing twice (${s.unit.writes} writes)`, s.u.s);
    });
await go('a late answer', {}, async s => {
    let n = 0;
    s.unit.onAnswer = (m, r) => {
        if (r.type === 0xD1 && ++n === 60) {       // after its block has been sent again
            s.clock.after(3100, () => s.unit.say(m));
            return null;
        }
        return m;
    };
    await s.start();
    await s.at('confirm', 'stopped');
    check(s.u.s.at === 'confirm' && same(s.unit.file, SMALL) && !s.said.some(x => x.why), 'an answer that comes after its block was sent again: passed over');
});

const stops = [
    ['silent from 40 % on', s => { s.unit.onMessage = nth((n, m) => { if (n >= 40) s.unit.mute = true; return m; }); }, 'lost', 'open'],
    ['the same block damaged three times', s => { s.unit.onMessage = nth((n, m) => n >= 20 && n < 23 ? garbled(m) : m); }, 'damaged', 'left'],
    ['an answer with a wrong count', s => { s.unit.onAnswer = nthAnswer((n, m) => n === 30 ? s.unit.reply(U.parse(m).req, 0x51, [0, 1, 2, 3, 0, 0]) : m); }, 'answer', 'left'],
    ['"I have it all" halfway', s => { s.unit.onAnswer = nthAnswer((n, m) => n === 30 ? s.unit.reply(U.parse(m).req, 0x51, [0, 0, 0xF8, 0, 1, 0]) : m); }, 'answer', 'left'],
    ['an answer too short', s => { s.unit.onAnswer = nthAnswer((n, m) => n === 30 ? s.unit.reply(U.parse(m).req, 0x51, [0]) : m); }, 'answer', 'left'],
    ['the last block taken, but never "I have it all"', s => { s.unit.onAnswer = nthAnswer((n, m) => n === BLOCKS - 1 ? s.unit.reply(U.parse(m).req, 0x51, [...U.parse(m).body.subarray(0, 4), 0, 0]) : m); }, 'answer', 'left'],
    ['an error from the Digitone', s => { s.unit.onMessage = nth((n, m) => { if (n === 60) Object.assign(s.unit, { step: 5, error: 'Invalid checksum', screen: 'failed' }); return m; }); }, 'refused', 'failed'],
    ['a file whose checksum the Digitone refuses', s => { s.unit.files = new Map(); }, 'refused', 'failed'],
    ['NO, then YES to cancel, on the Digitone', s => { s.unit.onMessage = nth((n, m) => { if (n === 25) { s.unit.press('no'); s.unit.press('yes'); } return m; }); }, 'there', 'failed'],
    ['its upgrade screen doesn\'t open', s => { s.unit.stuck = true; }, 'nostart', 'none'],
    ['no answer to the start', s => { s.unit.onMessage = (m, r) => r && r.type === U.CMD.START ? null : m; }, 'nostart', 'left'],
    ['the start\'s answer lost', s => { s.unit.onAnswer = (m, r) => r && r.type === 0xD0 ? null : m; }, 'nostart', 'left'],
];
for (const [what, set, code, screen] of stops)
    await go(what, {}, async s => {
        set(s);
        await s.start();
        await s.at('confirm', 'stopped');
        const { why } = s.u.s, w = U.words(s.u.s);
        check(s.u.s.at === 'stopped' && why.code === code && why.screen === screen && s.unit.installed === null &&
              w.more[0] === 'Nothing was written: the Digitone keeps the OS it has.', `${what}: "${w.line}" (${w.detail})`, [why, w]);
        Object.assign(s.unit, { onMessage: null, onAnswer: null, mute: false, stuck: false, files: FILES });
        s.unit.press('no');                         // "UPGRADE FAILED", if that is what it shows
        await s.start();
        await s.at('confirm', 'stopped');
        check(s.u.s.at === 'confirm' && same(s.unit.file, SMALL), '  and the next try goes through', s.u.s);
    });

await go('silent after the last block', {}, async s => {
    s.unit.onAnswer = nthAnswer((n, m) => { if (n >= BLOCKS - 1) s.unit.onAnswer = () => null; return n >= BLOCKS - 1 ? null : m; });
    await s.start();
    await s.at('confirm', 'stopped');
    const w = U.words(s.u.s);
    check(s.u.s.why.code === 'lost' && s.u.s.why.whole && /unless you pressed YES/.test(w.more[0]) && /If it asks “UPGRADE OS NOW\?”/.test(w.more[1]) && /SUCCESS! REBOOTING/.test(w.more[2]) && w.more.length === 3 && !s.ends().length, `no answer to the last block: "${w.line} ${w.more.join(' ')}"`, w);
});
await go('the cable out during the last block', {}, async s => {
    s.unit.onAnswer = nthAnswer((n, m) => { if (n === BLOCKS - 1) s.clock.after(1, () => s.unit.pull()); return m; });
    await s.start();
    await s.at('confirm', 'stopped');
    check(s.u.s.why.code === 'unplugged' && s.u.s.why.whole && s.unit.screen === 'asks', 'the cable out as the last block arrives: the Digitone asks, and the page says what that means', U.words(s.u.s));
});

// ---- the cable ----

await go('the cable out at 40 %', {}, async s => {
    await s.start();
    await s.until(() => s.unit.got > 82e3);
    s.unit.pull();
    await s.at('stopped');
    check(s.u.s.why.code === 'unplugged' && /^The Digitone was disconnected at (39|4\d) %\. Connect it again, then try again\.$/.test(U.words(s.u.s).line) &&
          s.unit.step === 2, `the cable out: "${U.words(s.u.s).line}"`, U.words(s.u.s));
    await s.clock.pass(20e3);
    s.unit.putBack();
    await s.clock.pass(5e3);
    check(s.u.s.at === 'stopped' && s.unit.got < 1e5, 'nothing starts again by itself');
    await s.start();
    await s.at('confirm', 'stopped');
    check(s.u.s.at === 'confirm' && same(s.unit.file, SMALL) && s.ends().join() === '0', 'the next try drops what was left there and goes through', s.ends());
});
await go('the question', {}, async s => {
    s.u.ask(small);
    await s.clock.pass(60e3);
    check(s.u.s.at === 'backup' && !s.unit.heard.length && s.unit.ports.every(p => p.connection === 'closed'), 'the backup question comes first: the port stays free for Transfer, nothing is sent');
    s.unit.transfer();
    await s.clock.pass(20e3);
    s.unit.other();
    s.u.yes();
    await s.at('confirm', 'stopped');
    check(s.u.s.at === 'confirm', 'the backup made meanwhile, Transfer closed, yes: it goes through');
});
await go('the cable out at the second question', { os: '1.11' }, async s => {
    await s.start();
    s.unit.pull();
    check(s.u.s.at === 'stopped' && s.u.s.why.code === 'unplugged', 'the cable out at the second question');
});
await go('the cable out before YES', {}, async s => {
    await s.start();
    await s.at('confirm');
    s.unit.pull();
    check(s.u.s.at === 'restarting', 'the cable out before YES looks like a restart ...');
    await s.clock.pass(9e3);
    s.unit.putBack();
    await s.at('confirm', 'done', 'stopped');
    check(s.u.s.at === 'confirm' && s.u.s.again && s.unit.screen === 'asks', '... but the Digitone still holds the file: YES is still to come');
    s.unit.press('yes');
    await s.at('done', 'stopped');
    check(s.u.s.at === 'done', 'and then it is done');
});

// ---- never a new file while it may be writing the one before ----

const STARTS = s => s.unit.heard.filter(m => (U.parse(m) || {}).type === U.CMD.START).length;
/** the page is left and a file sent again -> what the page asks, what it had sent by then, and the Digitone's screen; then the
 *  person says "its normal screen is there", true or not */
const again = async (s, file, says = true) => {
    s.u.forget();
    s.u.ask(file);
    s.run(s.u.yes());
    await s.at('leftover', 'waiting', 'sending', 'stopped');
    const then = { at: s.u.s.at, ends: s.ends().length, screen: s.unit.screen, line: U.words(s.u.s).line };
    if (says && then.at === 'leftover')
        s.run(s.u.yes());
    return then;
};
await go('NO, then again', {}, async s => {
    await s.start();
    await s.at('confirm');
    s.unit.press('no');
    const then = await again(s, small), t = s.clock.t;
    check(then.at === 'leftover' && !then.ends && s.u.s.at === 'waiting', `NO, then a file again: "${then.line}"`, then);
    await s.at('sending', 'stopped');
    check(s.u.s.at === 'sending' && s.ends().join() === '0' && s.clock.t - t >= 60e3, '  the normal screen is there: it still waits a minute', [s.u.s, s.clock.t - t]);
    await s.at('confirm', 'stopped');
    check(s.u.s.at === 'confirm', '  then it goes');
});
await go('the question still stands', {}, async s => {
    await s.start();
    await s.at('confirm');
    const then = await again(s, stock, false);
    check(then.at === 'leftover' && then.screen === 'asks' && !then.ends, 'the question still stands (a page opened anew): the page leaves it alone', then);
    s.run(s.u.yes());                               // no normal screen there: wrong
    await s.clock.pass(100);
    check(s.unit.screen === 'normal', '  told that its normal screen is there, it takes the question away: nobody can press YES any more', s.unit.screen);
    await s.at('confirm', 'stopped');
    check(s.u.s.at === 'confirm' && same(s.unit.file, STOCK), '  and the new file goes', s.u.s);
});
await go('YES, and a page that asks', {}, async s => {
    await s.start();
    await s.at('confirm');
    s.unit.press('yes');
    const then = await again(s, stock, false), seen = new Set();
    check(then.at === 'leftover' && then.screen === 'ERASING FLASH...' && !then.ends, 'YES, "I pressed NO" and another file: the Digitone\'s screen stays as it is', then);
    await s.until(() => { seen.add(s.unit.screen); return s.u.s.at !== 'leftover'; });
    check(['ERASING FLASH...', 'WRITING FLASH', 'SUCCESS! REBOOTING'].every(x => seen.has(x)) && !seen.has('normal') && s.u.s.why.code === 'installed' && !s.ends().length && STARTS(s) === 1,
          `  and it restarts: "${U.words(s.u.s).line}"`, [[...seen], s.u.s]);
});
await go('it hangs while the page asks', { hang: true }, async s => {
    await s.start();
    await s.at('confirm');
    s.unit.press('yes');
    await again(s, stock, false);
    await s.clock.pass(60e3);
    const w = U.words(s.u.s);
    check(s.u.s.at === 'leftover' && s.unit.screen === 'SUCCESS! REBOOTING' && /SUCCESS! REBOOTING.*off and on/.test(w.more.join(' ')), 'it hangs on SUCCESS! REBOOTING while the page asks: the page has said what to do', [s.u.s, w]);
});
for (const [what, wait] of [['at once', 0], ['ten seconds later', 10e3], ['as it restarts', 23e3]])
    await go(`YES, and another file ${what}`, {}, async s => {
        await s.start();
        await s.at('confirm');
        s.unit.press('yes');
        await s.clock.pass(wait);
        await again(s, stock);                      // "I pressed NO" and "its normal screen is there": both wrong
        await s.at('sending', 'stopped');
        check(s.u.s.at === 'stopped' && ['installed', 'silent'].includes(s.u.s.why.code) && !s.unit.broken && s.unit.installed === small.sha256 && STARTS(s) === 1,
              `YES, and another file ${what}, although it is told twice that nothing is being written: nothing is started: "${U.words(s.u.s).line}"`, [s.u.s, s.unit.broken]);
        await s.clock.pass(10e3);
        await s.start(stock);
        await s.at('confirm', 'stopped');
        check(s.u.s.at === 'confirm' && same(s.unit.file, STOCK), '  and once it is back, the other file goes', s.u.s);
    });
await go('the page left and opened anew while it writes', {}, async s => {
    await s.start();
    await s.at('confirm');
    s.unit.press('yes');
    await s.clock.pass(2e3);
    await again(s, stock);
    await s.clock.pass(1500);
    s.u.forget();                                   // Cancel
    const w = U.words(s.u.s);
    check(s.u.s.at === 'stopped' && /Don't switch the Digitone off/.test(w.more[0]), `left while it waits: "${w.line} ${w.more[0]}"`, s.u.s);
    const c = new U.Update({ clock: s.clock, memo: s.memo, access: async () => s.midi, alone: async () => () => {} });
    c.ask(stock);
    s.run(c.yes());
    await s.until(() => ['leftover', 'waiting', 'sending', 'stopped'].includes(c.s.at));
    check(c.s.at === 'waiting' && c.s.left < 60e3 && c.s.left > 50e3, '  a page that is opened anew waits for the rest of the minute', c.s);
    await s.until(() => ['sending', 'stopped'].includes(c.s.at));
    check(c.s.at === 'stopped' && !s.unit.broken && s.unit.installed === small.sha256, '  and starts nothing while it writes', c.s);
});
await go('the computer\'s clock is set while the page waits', {}, async s => {
    await s.start();
    await s.at('confirm');
    s.unit.press('yes');
    await s.clock.pass(2e3);
    await again(s, stock);
    const { date } = s.clock;
    s.clock.date = () => date() + 3600e3;           // an hour on: the minute is not over
    await s.at('sending', 'stopped');
    check(s.u.s.at === 'stopped' && s.u.s.why.code === 'installed' && !s.unit.broken && s.unit.installed === small.sha256,
          'the computer\'s clock set forward while it waits: still nothing is started', [s.u.s, s.unit.broken]);
});
await go('the computer\'s clock is set back', {}, async s => {
    await s.start();
    await s.at('confirm');
    s.unit.press('no');
    await again(s, stock);
    await s.clock.pass(100);
    const { date } = s.clock, t = s.clock.t;
    s.clock.date = () => date() - 3600e3;
    await s.at('sending', 'stopped');
    check(s.u.s.at === 'sending' && s.clock.t - t < 65e3, 'set back: it waits its minute, not an hour', [s.u.s, s.clock.t - t]);
    s.u.cancel();
    await s.at('stopped');
    const waits = [];
    for (let i = 0; i < 2; i++) {
        const from = s.clock.t;
        s.run(s.u.yes());
        await s.at('sending');
        waits.push(s.clock.t - from);
        s.u.cancel();
        await s.at('stopped');
    }
    check(waits[0] < 65e3 && waits[1] < 5e3, '  and the time after that not at all', waits);
});
await go('it hangs while the page waits', { hang: true }, async s => {
    await s.start();
    await s.at('confirm');
    s.unit.press('yes');
    await s.clock.pass(2e3);
    await again(s, stock);
    await s.at('sending', 'stopped');
    const w = U.words(s.u.s);
    check(s.u.s.at === 'stopped' && s.u.s.why.code === 'hangs' && STARTS(s) === 1 && /switch it off and on/.test(w.more[0]) &&
          ![w.line, ...w.more].some(x => /Nothing was written/.test(x)), `it hangs after the writing while the page waits: "${w.line} ${w.more[0]}"`, s.u.s);
    s.unit.power();
    await s.clock.pass(10e3);
    await s.start(stock);
    await s.at('confirm', 'stopped');
    check(s.u.s.at === 'confirm' && same(s.unit.file, STOCK), '  and once it is back, the other file goes', s.u.s);
});
await go('YES before the last answer got through', {}, async s => {
    s.unit.onAnswer = nthAnswer((n, m) => { if (n === BLOCKS - 1) s.clock.after(30e3, () => s.unit.press('yes')); return n >= BLOCKS - 1 ? null : m; });
    await s.start();
    await s.at('confirm', 'stopped');
    const w = U.words(s.u.s);
    check(s.u.s.at === 'stopped' && s.u.s.why.whole && /unless you pressed YES/.test(w.more[0]) && !s.unit.broken, `YES pressed while the last answer is missing: "${w.more[0]}"`, w);
    s.unit.onAnswer = null;
    s.run(s.u.yes());                               // try again
    await s.at('leftover', 'sending', 'stopped', 'confirm');
    const then = [s.u.s.at, s.unit.screen, s.ends().length];
    s.run(s.u.yes());
    await s.at('confirm', 'stopped');
    check(then[0] === 'leftover' && /FLASH/.test(then[1]) && !then[2] && !s.unit.broken && s.unit.installed === small.sha256, '  "try again" does the writing no harm', [then, s.u.s]);
});
await go('sending is not started by itself either', {}, async s => {
    await s.start();
    await s.at('confirm');
    s.unit.press('yes');
    const link = new U.Link(s.unit.ports[1], s.unit.ports[0], s.clock), e = await s.run(U.send(link, stock)).catch(x => x);
    const w = U.words({ at: 'stopped', file: stock, why: e });
    check(e.code === 'held' && /still has a whole file/.test(w.line) && !w.more.length && !s.unit.broken && STARTS(s) === 1 && !s.ends().length, `the sender itself refuses to start over a whole file: "${w.line}"`, e);
});
await go('a file that was refused before', {}, async s => {
    for (const error of ['Invalid checksum', 'Checksum failed', 'Invalid file contents', 'Invalid internal byte stream', 'Incompatible OS', 'Upgrade canceled',
                         'OS upgrade was not initiated properly', 'Not expecting any data', 'Unexpected decoding error', 'Power adapter must be connected']) {
        Object.assign(s.unit, { step: 5, error, got: 5000, screen: 'failed' });
        await s.start();
        check(s.u.s.at === 'sending', `"${error}" from before: nothing whole is there, the file goes`, s.u.s);
        s.u.cancel();
        await s.at('stopped');
    }
});
await go('an OS that words it differently', {}, async s => {
    s.unit.onAnswer = (m, r) => r && r.type === 0xD1 && r.body[4] === 3 ? s.unit.reply(r.req, 0x51, [...r.body.subarray(0, 5), ...new TextEncoder().encode('Nothing more is expected\0')]) : m;
    await s.start();
    await s.at('confirm');
    const then = await again(s, stock, false);
    check(then.at === 'leftover', 'a whole file is known by any words that are not those of a refusal', then);
});

// ---- one attempt after another ----

await go('cancelled and started again', {}, async s => {
    s.u.ask(small);
    s.u.yes();
    await s.clock.pass(700);
    s.u.forget();
    await s.clock.pass(200);
    await s.start();
    await s.at('confirm', 'stopped');
    check(s.u.s.at === 'confirm', 'cancelled while it looks, and started again at once: the first one leaves the second one\'s port alone', s.u.s);
});
await go('left after the restart and started again', {}, async s => {
    await s.start();
    await s.at('confirm');
    s.unit.press('yes');
    await s.at('restarting');
    await s.until(() => s.unit.ports && !s.unit.mute);
    await s.clock.pass(1200);
    s.u.forget();
    const heard = s.unit.heard.length;
    await s.clock.pass(10e3);
    check(s.u.s.at === 'idle' && s.unit.heard.length === heard && s.unit.ports.every(p => p.connection === 'closed'), '"stop waiting" just after the restart: nothing more is asked', s.unit.heard.length - heard);
    await s.start();
    await s.at('confirm', 'stopped');
    check(s.u.s.at === 'confirm', '"stop waiting" just after the restart, and a new send: goes through', s.u.s);
});
const back = U.sealed("Elektron's OS 1.12", SMALL, sha(SMALL), false), left = [];     // its library's silence takes the longest
for (let t = 0; t <= 14000; t += 350)
    await go(`left ${t} ms after it left USB`, { library: 11, files: new Map([[sha(SMALL), { os: '1.12', library: null }]]) }, async s => {
        await s.start(back);
        await s.at('confirm');
        s.unit.press('yes');
        await s.at('restarting');
        await s.clock.pass(t);
        const was = s.u.s.at, heard = s.unit.heard.length;
        s.u.forget();
        await s.clock.pass(10e3);
        left.push([was, s.u.s.at === 'idle' && s.unit.heard.length === heard && s.unit.ports.every(p => p.connection === 'closed')]);
    });
check(left.length === 41 && left.every(x => x[1]) && ['restarting', 'done'].every(w => left.some(x => x[0] === w)),
      `left at ${left.length} moments of the way back: nothing more is asked, nothing more is said`, left);

// ---- the wrong device, none, two ----

const DIGITONE = { port: 'Elektron Digitone', name: 'Digitone', product: 0x14 };
await go('a Digitone', DIGITONE, async s => {
    await s.start();
    await s.at('stopped', 'confirm');
    check(s.u.s.why.code === 'device' && s.unit.heard.length === 1 && U.words(s.u.s).line.startsWith("That's a Digitone. "), `a Digitone: "${U.words(s.u.s).line}", one ping sent`, U.words(s.u.s));
});
await go('no device', null, async s => {
    await s.start();
    check(s.u.s.why.code === 'none', 'no Digitone on USB');
});
await go('two', {}, async s => {
    const b = new FakeDigitone(s.clock, s.midi, { files: FILES });
    await s.start();
    await s.at('stopped', 'confirm');
    check(s.u.s.why.code === 'two' && !b.step && !s.unit.step, 'two Digitone II: neither is touched');
});
await go('a Digitone and a Digitone II', DIGITONE, async s => {
    const b = new FakeDigitone(s.clock, s.midi, { files: FILES });
    await s.start();
    await s.at('stopped', 'confirm');
    check(s.u.s.at === 'confirm' && same(b.file, SMALL) && !s.unit.writes, 'a Digitone beside it: the right one gets the file');
});
await go('an OS without updates over USB', {}, async s => {
    s.unit.onAnswer = (m, r) => r && r.type === 0x81 ? s.unit.reply(r.req, 1, [0x2b, 3, 1, 2, 3, ...new TextEncoder().encode('Digitone II\0')]) : m;
    await s.start();
    check(s.u.s.at === 'stopped' && s.u.s.why.code === 'cannot' && !s.unit.step, `its ping names no update messages: "${U.words(s.u.s).line}"`, s.u.s);
});
await go('no answer', { mute: true }, async s => {
    await s.start();
    check(s.u.s.why.code === 'silent', `the STARTUP menu: "${U.words(s.u.s).line}"`);
});
await go('another OS', { os: '1.11', build: '0059' }, async s => {
    await s.start();
    const w = U.words(s.u.s);
    await s.clock.pass(30e3);
    check(s.u.s.at === 'ready' && !s.unit.step && /It runs OS 1\.11\./.test(w.line) && /only to a Digitone with OS 1\.12/.test(w.more[0]), 'OS 1.11: named, that we have not tried it, and it waits', [s.u.s, w]);
    s.u.yes();
    await s.at('confirm', 'stopped');
    check(s.u.s.at === 'confirm', '  "send it": it goes');
});

// ---- other programs ----

for (const [who, code] of [['transfer', /Elektron Transfer/], ['libraryPage', /Sample Library/]]) {
    await go(`${who} at the port`, {}, async s => {
        s.unit[who]();
        await s.start();
        await s.at('stopped', 'confirm');
        check(s.u.s.why.code === 'other' && code.test(U.words(s.u.s).line) && !s.unit.step && s.unit.heard.length < 3, `${who} heard before anything is sent: "${U.words(s.u.s).line}"`, s.u.s);
    });
    await go(`${who} comes at the second question`, { os: '1.11' }, async s => {
        await s.start();
        s.unit[who](200);
        await s.clock.pass(2e3);
        s.u.yes();
        check(s.u.s.at === 'stopped' && s.u.s.why.code === 'other' && !s.unit.step, `${who} heard while the second question stands`, s.u.s);
    });
}
await go('Transfer closed again', { os: '1.11' }, async s => {
    await s.start();
    s.unit.transfer();
    await s.clock.pass(3e3);
    s.unit.other();
    await s.clock.pass(6e3);
    s.u.yes();
    await s.at('confirm', 'stopped');
    check(s.u.s.at === 'confirm', 'Transfer heard, then closed for six seconds: it goes');
});
await go('Transfer in the middle', {}, async s => {
    await s.start();
    await s.until(() => s.unit.got > 5e4);
    s.unit.transfer(100);
    await s.until(() => s.unit.got > 11e4);
    check(s.u.s.at === 'sending', 'Transfer opened in the middle of it: blocks that are confirmed go on');
    s.unit.mute = true;
    await s.at('stopped', 'confirm');
    check(s.u.s.why.code === 'lost' && s.u.s.why.who === 'transfer' && U.words(s.u.s).more.at(-1).includes('Elektron Transfer'), 'and it is named when something goes wrong', U.words(s.u.s));
});
for (const [how, code] of [['taken', 'none'], ['refuses', 'taken']])
    await go(`the port in use: ${how}`, { [how]: true }, async s => {
        await s.start();
        const w = U.words(s.u.s);
        check(s.u.s.why.code === code && /Elektron Transfer/.test([w.line, ...w.more].join(' ')), `the port is in use: "${[w.line, ...w.more].join(' ')}"`);
        s.unit[how] = false;
        await s.start();
        await s.at('confirm', 'stopped');
        check(s.u.s.at === 'confirm', '  and the next try goes through');
    });
await go('the same ports again', { samePorts: true }, async s => {
    await s.start();
    await s.until(() => s.unit.got > 82e3);
    s.unit.pull();
    await s.at('stopped');
    s.unit.putBack();
    await s.start();
    await s.at('confirm', 'stopped');
    s.unit.pull();
    await s.clock.pass(3e3);
    s.unit.putBack();
    await s.at('confirm', 'stopped', 'done');
    const again = s.u.s.at === 'confirm' && s.u.s.again;
    s.unit.press('yes');
    await s.at('done', 'stopped');
    check(again && s.u.s.at === 'done' && s.unit.ports.every(p => p.connection === 'closed'), 'a browser that gives back the same ports when the device returns: all of it goes as before', s.u.s);
});
await go('MIDI not allowed', {}, async s => {
    await s.start();
    check(s.u.s.why.code === 'denied' && !s.unit.heard.length, 'the browser says no');
}, { access: async () => { throw new U.Stop('denied', { text: 'NotAllowedError' }); } });
await go('another tab', {}, async s => {
    await s.start();
    check(s.u.s.why.code === 'tab' && !s.unit.heard.length, 'another tab is at it');
}, { alone: async () => null });

// ---- the person: Stop, NO, one press too many, a restart that hangs ----

await go('Stop at 30 %', {}, async s => {
    await s.start();
    await s.until(() => s.unit.got > 6e4);
    s.u.cancel();
    await s.at('stopped', 'confirm');
    check(s.u.s.why.code === 'cancelled' && s.u.s.why.screen === 'left' && s.unit.screen === 'normal' && !s.unit.step && s.unit.got === 0, 'Stop: the Digitone drops it and leaves its screen', s.u.s);
});
await go('Stop on the last block', {}, async s => {
    s.unit.onMessage = nth((n, m) => { if (n === BLOCKS - 1) s.u.cancel(); return m; });
    await s.start();
    await s.at('stopped', 'confirm');
    const w = U.words(s.u.s);
    check(s.u.s.why.code === 'cancelled' && s.unit.screen === 'asks' && !s.ends().length && /unless you pressed YES/.test(w.more[0]) && /keep it switched on/.test(w.more[0]) && /If it asks/.test(w.more[1]) && /SUCCESS! REBOOTING/.test(w.more[2]),
          `Stop on the last block: the question stays, and the page says so. "${[w.line, ...w.more].join(' ')}"`, [s.u.s, w]);
});
await go('Stop on the last block, and YES at the same moment', {}, async s => {
    s.unit.onAnswer = nthAnswer((n, m) => {
        if (n === BLOCKS - 1) {
            s.u.cancel();
            s.clock.after(2, () => s.unit.press('yes'));    // before the page has the answer
        }
        return m;
    });
    await s.start();
    await s.at('stopped', 'confirm');
    const screen = s.unit.screen, w = U.words(s.u.s);
    s.unit.onAnswer = null;
    const then = await again(s, stock);
    await s.at('stopped', 'sending');
    check(screen === 'ERASING FLASH...' && /unless you pressed YES/.test(w.more[0]) && then.at === 'leftover' && !then.ends && !s.unit.broken && s.unit.installed === small.sha256,
          '  and YES at the same moment: its screen stays, and the next file is not started', [screen, then, w, s.unit.broken]);
});
await go('NO', {}, async s => {
    await s.start();
    await s.at('confirm');
    s.unit.press('no');
    await s.clock.pass(60e3);
    check(s.u.s.at === 'confirm', 'NO: the page still waits ...');
    s.u.forget();
    check(s.u.s.at === 'idle' && s.unit.ports.every(p => p.connection === 'closed') && s.unit.installed === null, '... until it is told, then the port is free');
    await s.start();
    s.run(s.u.yes());
    await s.at('confirm');
    s.unit.press('no');
    s.unit.power();
    await s.at('done', 'stopped');
    check(s.u.s.at === 'stopped' && s.u.s.why.code === 'kept', `NO, then off and on: "${U.words(s.u.s).line}"`, U.words(s.u.s));
});
await go('impatient', {}, async s => {
    s.u.ask(small);
    s.u.ask(stock);
    s.u.yes();
    s.u.yes();
    s.u.ask(stock);
    await s.at('sending');
    s.u.ask(stock);
    s.u.yes();
    s.u.yes();
    await s.at('confirm', 'stopped');
    s.u.ask(stock);
    s.u.yes();
    check(s.u.s.at === 'confirm' && s.unit.writes === BLOCKS && s.unit.heard.filter(m => (U.parse(m) || {}).type === U.CMD.START).length === 1, 'pressed again and again: one attempt, no block twice', s.unit.writes);
});
await go('left at the question', {}, async s => {
    s.u.ask(small);
    s.u.forget();
    s.u.yes();
    await s.clock.pass(10e3);
    check(s.u.s.at === 'idle' && !s.unit.heard.length, '"not yet": back to the start, and a yes after it does nothing');
});
await go('left while it looks', {}, async s => {
    s.u.ask(small);
    s.u.yes();
    await s.clock.pass(700);
    s.u.forget();
    await s.clock.pass(10e3);
    check(s.u.s.at === 'idle' && s.unit.heard.length === 0 && s.unit.ports.every(p => p.connection === 'closed'), 'left while it looks: nothing goes on behind it');
});
await go('Digiwerk on Digiwerk', { library: 11 }, async s => {
    await s.start();
    await s.at('confirm');
    s.unit.press('no');
    s.unit.power();
    await s.at('done', 'stopped');
    const w = U.words(s.u.s);
    check(s.u.s.at === 'done' && !s.u.s.sure && !/Done/.test(w.line) && w.more[0].includes(ID), `Digiwerk before and after: the page can't tell the builds apart, and doesn't say "Done": "${w.line} ${w.more[0]}"`, w);
});
await go('one library answer lost', { library: 11 }, async s => {
    let n = 0;
    s.unit.onAnswer = m => m[1] === 0x7D && ++n === 1 ? null : m;
    await s.start();
    await s.at('confirm');
    s.unit.press('no');
    s.unit.power();
    await s.at('done', 'stopped');
    check(s.u.s.at === 'done' && !s.u.s.sure, 'one lost answer about the library, then NO: no false "Done"', s.u.s);
});
await go('another firmware that calls itself 1.12', {}, async s => {
    await s.start(stock);
    await s.at('confirm');
    s.unit.press('no');
    s.unit.power();
    await s.at('done', 'stopped');
    const w = U.words(s.u.s);
    check(s.u.s.at === 'done' && !s.u.s.sure && !/Elektron|Done/.test(w.line) && /If you pressed NO/.test(w.more[0]), `OS 1.12 before and after: "${w.line} ${w.more[0]}"`, w);
});
await go('from 0.6', { library: 8 }, async s => {
    await s.start();
    await s.at('confirm');
    s.unit.press('yes');
    await s.at('done', 'stopped');
    check(s.u.s.at === 'done' && s.u.s.sure, 'from another version of Digiwerk\'s library: done');
});
await go('late answers', {}, async s => {
    s.unit.onAnswer = (m, r) => {                   // slow: every answer comes after the page has given up on it
        s.clock.after(3500, () => s.unit.say(m));
        return null;
    };
    await s.start();
    await s.at('stopped');
    s.unit.onAnswer = null;
    await s.start();
    await s.at('confirm', 'stopped');
    check(s.u.s.at === 'confirm', 'answers left over from the try before are not taken for another program\'s', s.u.s);
});
await go('hangs', { hang: true }, async s => {
    await s.start();
    await s.at('confirm');
    s.unit.press('yes');
    await s.clock.pass(240e3);
    check(s.unit.screen === 'SUCCESS! REBOOTING' && s.u.s.at === 'confirm' && /SUCCESS! REBOOTING.*off and on/.test(U.words(s.u.s).more.join(' ')), 'it hangs on SUCCESS! REBOOTING: the page waits, and has said what to do');
    s.unit.power(3000);
    await s.at('done', 'stopped');
    check(s.u.s.at === 'done', 'off and on: it answers, done');
});
await go('never comes back', {}, async s => {
    await s.start();
    await s.at('confirm');
    s.unit.dead = true;
    s.unit.press('yes');
    await s.at('restarting');
    await s.clock.pass(400e3);
    check(s.u.s.at === 'restarting' && s.u.s.late && !CLAIMS.test(U.words(s.u.s).line), `on USB but silent: "${U.words(s.u.s).line}", never "done"`);
    s.unit.power(100);
    s.unit.dead = false;
    await s.clock.pass(5e3);
    s.unit.mute = false;
    await s.at('done', 'stopped');
    check(s.u.s.at === 'done', 'and when it answers after all: done');
});

// ---- what every page said ----

const wrong = [], codes = new Set();
let states = 0;
for (const [name, s] of everyScene)
    for (const x of s.said) {
        const t = [x.words.line, x.words.ask || '', ...x.words.more, x.words.detail || ''].join(' | ');
        states++;
        if (x.why)
            codes.add(x.why.code);
        if (/undefined|null|NaN|\[object|—|–/.test(t))
            wrong.push([name, t]);
        if (x.at !== 'done' && CLAIMS.test(x.words.line) && !(x.why && x.why.code === 'kept'))
            wrong.push([name, x.at, x.words.line]);
        if (x.why && x.why.at !== undefined && !x.words.more[0].startsWith(x.why.whole ? 'Nothing was written, unless you pressed YES' : 'Nothing was written:'))
            wrong.push([name, 'silent about what was written', t]);
        if (x.at === 'done' && s.unit.installed === null && (x.sure || CLAIMS.test(x.words.line) || !/If it isn't|If you pressed NO/.test(t)))
            wrong.push([name, 'done, but nothing is installed']);
    }
const known = readFileSync(join(HERE, 'osupdate.js'), 'utf8').match(/case '(\w+)': return [`'"W]/g).map(x => x.slice(6, x.indexOf("'", 6)));
check(!wrong.length, `${states} states of ${everyScene.length} pages: none claims anything too early, none has a hole in its words`, wrong.slice(0, 5));
check([...codes].every(c => known.includes(c)), `every reason has its words (${[...codes].sort().join(' ')})`, [...codes].filter(c => !known.includes(c)));
check(everyScene.every(([, s]) => !s.unit || !s.unit.wrongEnd), 'no page ever sent an end but "end, 0"');
check(everyScene.every(([, s]) => !s.unit || !s.unit.broken), 'and none ever sent a block while the Digitone was writing');
console.log(failed ? `${failed} of ${passed + failed} failed` : `osupdate: all ${passed} passed`);
process.exit(failed ? 1 : 0);
