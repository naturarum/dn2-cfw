// SPDX-License-Identifier: GPL-2.0-or-later
// test_osupdate_random.mjs - step 03's sending against the stand-in, with everything at the wrong moment: forty random
// acts a visit (the page's buttons, YES and NO on the Digitone, the cable, the power, Transfer, lost and damaged blocks),
// on simulated time, in Node:
//   node tools/patcher/web/test_osupdate_random.mjs [VISITS] [FIRST]     (default 1000 from 0; `make web` runs it)
// What must hold at every moment: no end but "end, 0" is sent, no block arrives while the Digitone writes its flash, its
// writing screen stays until the person says that the normal one is there, and the page never says that something was or
// wasn't written when it is not so. Afterwards, with everything
// well again, the next attempt has to go through. A visit is its number: a broken rule can be looked at again.
import { createHash } from 'node:crypto';
import * as U from './osupdate.js';
import { Clock, Midi, FakeDigitone, nonsense } from './osfake.js';

const VISITS = +process.argv[2] || 1000, FIRST = +process.argv[3] || 0;
const sha = b => createHash('sha256').update(b).digest('hex');
const A = nonsense(150, 1), B = nonsense(140, 2);
const build = U.sealed('DW70.syx', A, sha(A), true), stock = U.sealed("Elektron's OS 1.12", B, sha(B), false);
const FILES = new Map([[sha(A), { os: '1.12', library: 11 }], [sha(B), { os: '1.12', library: null }]]);
const seen = {};
let bad = 0;

/** numbers that only depend on the visit's */
function dice(seed) {
    let x = seed * 2654435761 >>> 0 || 1;
    return n => {
        x ^= x << 13;
        x >>>= 0;
        x ^= x >>> 17;
        x ^= x << 5;
        x >>>= 0;
        return x % n;
    };
}

async function visit(seed) {
    const rnd = dice(seed), clock = new Clock(), midi = new Midi(), log = [];
    const fail = why => {
        if (bad++ < 12)
            console.log(`FAIL  visit ${seed} at ${clock.t} ms: ${why}\n      ${log.slice(-14).join(' | ')}`);
    };
    const unit = new FakeDigitone(clock, midi, { files: FILES, library: rnd(2) ? 11 : null, os: rnd(8) ? '1.12' : '1.11',
                                                 samePorts: !!rnd(2), delay: 1 + rnd(12) });
    let loss = 0;                               // of a hundred messages and of a hundred answers
    let end = 0;                                // the answers from the last block on: 1, 2 get lost, YES is pressed with 2; 3: Stop is
    let installs = 0, before = 0;               // how often it began to write, and how often when this send began
    const install = unit.install.bind(unit);
    unit.install = () => {
        installs++;
        install();
    };
    unit.onMessage = (m, r) => {                // damaged only when it is a block: the others have no checksum, USB has
        if (r && r.type === U.CMD.END && unit.writing && unit.writing !== word)
            fail('its writing screen is taken away, and the person has said nothing');
        if (rnd(100) >= loss)
            return m;
        if (rnd(3) || m.length < 100)
            return null;
        const y = m.slice();
        y[20 + rnd(y.length - 21)] ^= 1;
        return y;
    };
    unit.onAnswer = (m, r) => {
        if (end && unit.step === 3 && r && r.type >= 0xD0) {
            if (end === 2 && unit.screen === 'asks')
                clock.after(rnd(9000), () => unit.press('yes'));
            if (end === 3)
                u.cancel();
            return end === 3 ? m : null;
        }
        return rnd(100) < loss ? null : m;
    };

    let taken = false;                          // the lock between the tabs
    const alone = async () => {
        if (taken)
            return null;
        taken = true;
        return () => { taken = false; };
    };
    const memo = { v: 0, get() { return this.v; }, set(v) { this.v = v; } };
    const u = new U.Update({ clock, alone, memo, access: async () => midi, changed: s => {
        const w = U.words(s), said = [w.line, ...w.more, w.detail || ''].join(' ');
        if (s.at !== 'sending' || !s.sent)
            log.push(`${clock.t} ${s.at}${s.why ? ` ${s.why.code} ${s.why.screen || ''}` : ''}${s.sure ? ' sure' : ''}`);
        seen[s.at] = (seen[s.at] || 0) + 1;
        if (s.at === 'sending' && s.sent === 0)
            before = installs;
        if (/undefined|null|NaN/.test(said))
            fail(`a hole in the words: ${said}`);
        if (s.at === 'done' && s.sure && unit.installed !== s.file.sha256)
            fail('"Done", but it is not there');
        if (s.at === 'stopped' && /^Nothing was written:/.test(w.more[0] || '') && (installs !== before || unit.writing))
            fail(`"Nothing was written", but it is being written (${unit.screen})`);
        if (s.at === 'confirm' && !s.again && unit.sha !== s.file.sha256)
            fail('"has the whole file", but it has not');
    } });
    /** the rules -> true when a port is open that shouldn't be */
    const broken = () => {
        if (unit.wrongEnd)
            fail('an end but "end, 0"');
        if (unit.broken)
            fail('a block arrived while it was writing its flash');
        unit.broken = false;
        if (!u.busy && taken)
            fail('the other tabs are still locked out');
        return ['idle', 'backup', 'done', 'stopped'].includes(u.s.at) && midi.all.some(p => p.connection === 'open');
    };
    const transfer = () => {
        if (!unit.other)
            return unit.transfer(100 + rnd(2000));
        unit.other();
        unit.other = null;
    };
    const cable = () => unit.ports ? unit.pull() : unit.screen === 'off' || unit.putBack();
    let word = null;                            // the writing of which the person said that its normal screen is there
    const yes = () => {
        if (u.s.at === 'leftover')
            word = unit.writing;
        return u.yes();
    };
    const send = () => u.ask(rnd(2) ? build : stock), again = () => { u.forget(); send(); return yes(); };
    const wrong = () => {                       // YES, a file again, and "its normal screen is there" while it writes
        unit.press('yes');
        clock.after(3600 + rnd(4000), () => u.s.at === 'leftover' && yes());
        return again();
    };
    const acts = [['send', send], ['yes', yes], ['yes', yes], ['yes', yes],
        ['leave', () => u.forget()], ['again at once', again], ['again at once', again], ['stop', () => u.cancel()],
        ['YES, and again', wrong], ['YES, and again', wrong], ['YES', () => unit.press('yes')], ['NO', () => unit.press('no')],
        ['cable', cable], ['off and on', () => unit.power(rnd(9000))], ['Transfer', transfer],
        ['loss', () => { loss = [0, 0, 0, 5, 30, 100][rnd(6)]; }], ['port taken', () => { unit.taken = !unit.taken; }],
        ['hang', () => { unit.hang = !unit.hang; }], ['end', () => { end = rnd(4); }], ['end', () => { end = rnd(4); }]];
    for (let i = 0; i < 40; i++) {
        const [name, act] = acts[rnd(acts.length)];
        log.push(name);
        Promise.resolve(act()).catch(e => fail(`threw ${e.stack}`));
        await clock.pass([0, 5, 60, 700, 3000, 20000][rnd(6)]);
        if (broken()) {                         // it may be about to close it
            await clock.pass(3000);
            if (broken())
                fail(`a port is still open in "${u.s.at}"`);
        }
    }

    // everything well again
    loss = end = 0;
    unit.hang = unit.taken = false;
    if (unit.other)
        transfer();
    await clock.pass(40e3);
    if (!unit.ports && unit.screen !== 'off')
        unit.putBack();
    if (unit.writing)
        unit.power();
    await clock.pass(40e3);
    for (let i = rnd(2) ? 4 : 0; i && unit.screen !== 'normal'; i--) {
        unit.press('no');
        if (unit.screen === 'cancel?')
            unit.press('yes');
    }
    while (u.busy) {
        u.forget();
        await clock.pass(30e3);
    }
    await clock.pass(61e3);
    log.push('all well');
    u.ask(build);
    u.yes();
    await clock.pass(100e3);
    if (u.s.at === 'leftover') {
        yes();
        await clock.pass(100e3);
    }
    if (u.s.at === 'ready') {
        u.yes();
        await clock.pass(30e3);
    }
    if (u.s.at !== 'confirm' || unit.sha !== build.sha256)
        fail(`the last attempt ends in "${u.s.at}" ${u.s.why ? `${u.s.why.code} ${u.s.why.text}` : ''}`);
    unit.press('yes');
    await clock.pass(60e3);
    if (u.s.at !== 'done' || unit.installed !== build.sha256)
        fail(`after YES it ends in "${u.s.at}" ${u.s.why ? u.s.why.code : ''}`);
}

for (let seed = FIRST; seed < FIRST + VISITS; seed++)
    await visit(seed).catch(e => { bad++; console.log(`FAIL  visit ${seed}: ${e.stack}`); });
const missing = ['idle', 'backup', 'asking', 'looking', 'leftover', 'waiting', 'ready', 'sending', 'confirm', 'restarting', 'done', 'stopped']
    .filter(x => !seen[x]);
if (missing.length)
    console.log(`FAIL  never seen: ${missing.join(', ')}`);
console.log(`osupdate, at random: ${VISITS} visits, ${bad ? `${bad} broken rules` : 'no broken rule'}; ` +
            Object.entries(seen).map(([k, n]) => `${k} ${n}`).join(', '));
process.exit(bad || missing.length ? 1 : 0);
