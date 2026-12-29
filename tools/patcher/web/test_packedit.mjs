// SPDX-License-Identifier: GPL-2.0-or-later
// test_packedit.mjs - packedit.js, the engine of the multi-sample editor: node test_packedit.mjs
import assert from 'node:assert/strict';
import { Edit, editOfDraft, editOfZones, soundFrames, MIN_VEL } from './packedit.js';
import { buildPack, readPack, readAbout, aboutPlace, zonesOfNames, zonesOfSfz, parseSfz, pickZone, HEAD_BYTES } from './msmsfz.js';
import { zoneSpeed } from './packfiles.js';

let good = 0, bad = 0;
const test = (name, f) => { try { f(); good++; console.log(`ok   ${name}`); } catch (e) { bad++; console.log(`FAIL ${name}: ${e.stack}`); } };
const tone = (n, k = 1) => Int16Array.from({ length: n }, (_, i) => Math.round(9000 * Math.sin(i * k / 9) * Math.exp(-i / n)));
const kit = n => { const e = new Edit('KIT'); for (let i = 0; i < n; i++) e.place(e.addSound({ name: `S${i}`, pcm: tone(400 + 10 * i, i + 1), hz: 48000 }), 36 + i); return e; };
const at = (e, i) => { const { lo, hi, vlo, vhi } = e.zones[i]; return [lo, hi, vlo, vhi]; };
// no two zones at one key and loudness, but mates; everything inside
function sane(e) {
    e.zones.forEach((z, i) => {
        assert(0 <= z.lo && z.lo <= z.hi && z.hi <= 127 && 0 <= z.vlo && z.vlo <= z.vhi && z.vhi <= 127, JSON.stringify(z));
        assert(z.root >= 0 && z.root <= 127 && e.sounds[z.s]);
        e.zones.forEach((x, k) => { if (k > i && x.lo <= z.hi && z.lo <= x.hi && x.vlo <= z.vhi && z.vlo <= x.vhi) assert(e.mates(i).includes(k), `${i} and ${k} overlap: ${JSON.stringify([z, x])}`); });
    });
}

test('a sound on a key, and a second one there: soft and hard', () => {
    const e = kit(3);
    assert.deepEqual([0, 1, 2].map(i => at(e, i)), [[36, 36, 0, 127], [37, 37, 0, 127], [38, 38, 0, 127]]);
    const h = e.place(e.addSound({ name: 'HARD', pcm: tone(300), hz: 48000 }), 37, 127);
    assert.deepEqual([at(e, 1), at(e, h)], [[37, 37, 0, 63], [37, 37, 64, 127]]);
    const s = e.place(e.addSound({ name: 'SOFTEST', pcm: tone(301), hz: 48000 }), 37, 0);
    assert.deepEqual([at(e, s), at(e, 1), at(e, h)], [[37, 37, 0, 31], [37, 37, 32, 63], [37, 37, 64, 127]]);
    assert.equal(e.at(37, 20), s); assert.equal(e.at(37, 40), 1); assert.equal(e.at(37, 127), h); assert.equal(e.at(50, 60), -1);
    sane(e);
    while (e.place(0, 37, 0) >= 0) sane(e);
    assert.equal(e.spot(37, 0), null); assert(e.spot(37, 127)); assert.deepEqual(e.spot(90, 10), { lo: 90, hi: 90, vlo: 0, vhi: 127, root: 90, over: -1 });
    assert(Math.min(...e.zones.map(z => z.vhi - z.vlo + 1)) >= MIN_VEL);
});
test('pulled over a neighbour, which keeps its last key', () => {
    const e = kit(3);
    e.zones[1].hi = 40; e.zones[2].lo = 41; e.zones[2].hi = 45;
    assert(e.stretch(0, 'hi', 39)); assert.deepEqual([at(e, 0), at(e, 1)], [[36, 39, 0, 127], [40, 40, 0, 127]]);
    assert(!e.stretch(0, 'hi', 60)); assert.deepEqual(at(e, 0), [36, 39, 0, 127]);
    assert(e.stretch(1, 'hi', 99)); assert.deepEqual([at(e, 1), at(e, 2)], [[40, 44, 0, 127], [45, 45, 0, 127]]);
    assert(e.stretch(2, 'hi', 500)); assert.equal(e.zones[2].hi, 127);
    assert(e.stretch(0, 'lo', -5)); assert.equal(e.zones[0].lo, 0);
    assert(e.stretch(1, 'vlo', 100)); assert(e.stretch(1, 'vhi', 101)); assert.deepEqual(at(e, 1), [40, 44, 100, 103]);
    sane(e);
});
test('softer and louder ones close up: pulled back, taken away', () => {
    const e = kit(1), hard = e.place(0, 36, 127), mid = e.place(0, 36, 40);
    assert.deepEqual([at(e, 0), at(e, mid), at(e, hard)], [[36, 36, 0, 31], [36, 36, 32, 63], [36, 36, 64, 127]]);
    assert(e.stretch(hard, 'vlo', 100)); assert.deepEqual([at(e, mid), at(e, hard)], [[36, 36, 32, 99], [36, 36, 100, 127]]);
    assert(e.stretch(0, 'vhi', 10)); assert.deepEqual([at(e, 0), at(e, mid)], [[36, 36, 0, 10], [36, 36, 11, 99]]);
    e.remove(mid); assert.deepEqual(e.zones.map(z => [z.vlo, z.vhi]), [[0, 99], [100, 127]]);
    e.remove(0); assert.deepEqual(e.zones.map(z => [z.vlo, z.vhi]), [[0, 127]]); e.undo(); assert.equal(e.zones.length, 2); sane(e);
});
test('a copy of its own', () => {
    const e = kit(2), c = e.copy(); c.set(0, { volume: -3 }); c.addSound({ name: 'X', pcm: tone(50), hz: 48000 });
    assert.equal(e.zones[0].volume, 0); assert.equal(e.sounds.length, 2); assert(!e.copy().changed); assert.equal(c.sounds[0].pcm, e.sounds[0].pcm);
});
test('moved only where nothing stands, its own pitch with it', () => {
    const e = kit(2);
    assert(!e.shift(0, 1)); assert(e.shift(0, 12)); assert.deepEqual([at(e, 0), e.zones[0].root], [[48, 48, 0, 127], 48]);
    assert(e.shift(0, 500)); assert.equal(e.zones[0].hi, 127); assert(!e.shift(0, 0));
});
test('those that take turns stay together, and count anew when one goes', () => {
    const e = new Edit();
    for (let i = 0; i < 3; i++) e.zones.push({ s: e.addSound({ name: `T${i}`, pcm: tone(200 + i), hz: 48000 }), lo: 40, hi: 42, vlo: 0, vhi: 127, root: 41, tune: 0, track: 1, volume: 0, loop: false, seq: [i + 1, 3], rand: null });
    assert(e.shift(1, 2)); assert(e.zones.every(z => z.lo === 42 && z.hi === 44 && z.root === 43));
    assert(e.stretch(2, 'lo', 40)); assert(e.zones.every(z => z.lo === 40)); sane(e);
    e.remove(0); assert.deepEqual(e.zones.map(z => z.seq), [[1, 2], [2, 2]]); e.remove(0); assert.deepEqual(e.zones[0].seq, null);
});
test('undo and redo', () => {
    const e = kit(2), a = JSON.stringify(e.zones);
    e.stretch(1, 'hi', 60); const b = JSON.stringify(e.zones);
    assert(e.undo()); assert.equal(JSON.stringify(e.zones), a); assert(e.redo()); assert.equal(JSON.stringify(e.zones), b);
    e.undo(); e.set(0, { volume: -6 }); assert(!e.redo()); assert(!e.set(0, { volume: -6 }));
});
test('arranged: a key each, or by the notes in the names', () => {
    const e = new Edit();
    for (const n of ['PIANO C3', 'PIANO C4 SOFT', 'PIANO C4 HARD', 'PIANO C5']) e.addSound({ name: n, pcm: tone(300 + n.length + e.sounds.length), hz: 44100 });
    assert(e.arrange(false)); assert.deepEqual(e.zones.map(z => z.lo), [36, 37, 38, 39]);
    assert(e.arrange(true)); sane(e); assert.equal(e.zones.length, 4); assert.deepEqual([...new Set(e.zones.map(z => z.root))], [48, 60, 72]);
    assert.deepEqual(e.zones.filter(z => z.root === 60).map(z => [z.vlo, z.vhi]), [[0, 63], [64, 127]]);
    e.addSound({ name: 'NO NOTE', pcm: tone(99), hz: 48000 }); assert(!e.arrange(true));
});
test('20,000 changes at random: no two zones ever fight for a note', () => {
    let seed = 7; const rnd = n => { seed = (seed * 1103515245 + 12345) & 0x7fffffff; return seed % n; };
    const e = kit(5), edges = ['lo', 'hi', 'vlo', 'vhi'];
    for (let k = 0; k < 20000; k++) {
        const i = e.zones.length ? rnd(e.zones.length) : -1, w = rnd(12);
        if (i < 0 || (w < 2 && e.zones.length < 40)) e.place(rnd(e.sounds.length), rnd(128), rnd(128));
        else if (w < 7) { const g = edges[rnd(4)]; e.stretch(i, g, rnd(140) - 6); } else if (w < 10) e.shift(i, rnd(41) - 20, rnd(3) ? 0 : rnd(61) - 30); else if (w === 10) e.undo(); else if (rnd(3) === 0) e.remove(i);
        if (k % 20 === 0) sane(e);
    }
    sane(e);
});

const same = (a, b) => a.length === b.length && a.every((x, i) => x === b[i]);
test('into a pack and back: names, own pitches, levels, loops, turns, chance; every key plays as before', () => {
    const e = kit(4);
    e.sounds[1].hz = 44100; e.sounds[2].loop = [100, 380]; e.zones[2].loop = true; e.zones[2].hi = 60; e.zones[2].root = 45; e.zones[3].lo = 61; e.zones[3].hi = 70; e.zones[3].volume = -6; e.zones[3].tune = 12.5; e.zones[1].track = 0;
    const s = e.addSound({ name: 'TURN', pcm: tone(511), hz: 32000 });
    e.zones.push({ ...e.zones[3], s, lo: 80, hi: 82, root: 81, seq: [1, 2] }, { ...e.zones[3], lo: 80, hi: 82, root: 81, seq: [2, 2] }, { ...e.zones[0], lo: 90, hi: 90, root: 90, rand: [0, 0.5] }, { ...e.zones[1], lo: 90, hi: 90, root: 90, rand: [0.5, 1] });
    const p = e.pack(), r = readPack(p.bytes), [a, n] = aboutPlace(p.bytes), about = readAbout(p.bytes.subarray(a, a + n), r.zones.length);
    assert(r && about); assert.equal(r.bytes % 512, 0); assert(r.zones.every(z => z.at >= a + n && z.at % 512 === 0));
    const f = editOfZones(r.zones, 'KIT', about);
    assert.deepEqual(f.missing.length, new Set(f.zones.map(z => z.s)).size);
    for (const x of f.sounds) x.pcm = soundFrames(x, p.words.slice(x.from / 2, x.from / 2 + x.take));
    assert.deepEqual(f.missing, []);
    const q = f.pack(), r2 = readPack(q.bytes);
    assert.deepEqual(new Set(f.sounds.map(x => x.name)), new Set(e.sounds.map(x => x.name)));
    assert.equal(r2.zones.length, r.zones.length);
    r.zones.forEach((z, i) => {
        const y = r2.zones[i];
        for (const k of ['lo', 'hi', 'vlo', 'vhi', 'loop', 'frames', 'loopAt', 'track']) assert.equal(y[k], z[k], `zone ${i} ${k}`);
        assert(Math.abs(y.rate / z.rate - 1) < 1e-6 && Math.abs(y.gain - z.gain) < 1e-6, `zone ${i} rate ${y.rate} ${z.rate}`);
        assert.deepEqual([y.seq, y.rand], [z.seq, z.rand]);
        assert(same(q.words.subarray(y.at / 2, y.at / 2 + y.frames), p.words.subarray(z.at / 2, z.at / 2 + z.frames)), `zone ${i} sound`);
    });
    for (let key = 0; key < 128; key++) for (const vel of [1, 63, 64, 127]) assert.equal(pickZone(r2.zones, key, vel, 1, 100), pickZone(r.zones, key, vel, 1, 100));
    assert.equal(q.bytes.length, p.bytes.length);
});
test('one without names, as packs were made before: the same sound comes back, with names of its own', () => {
    const names = ['A C3.wav', 'A C4.wav', 'A C5.wav'], audio = new Map(names.map((n, i) => [n, { pcm: tone(700 + i, 2), hz: 44100, smpl: null }]));
    const p = buildPack('OLD', zonesOfNames(names).zones, audio), r = readPack(p.bytes);
    assert.equal(aboutPlace(p.bytes), null);
    const f = editOfZones(r.zones, 'OLD');
    for (const x of f.sounds) x.pcm = soundFrames(x, p.words.slice(x.from / 2, x.from / 2 + x.take));
    const r2 = readPack(f.pack().bytes);
    r.zones.forEach((z, i) => { assert(Math.abs(r2.zones[i].rate / z.rate - 1) < 1e-6); assert.equal(r2.zones[i].frames, z.frames); });
    assert(f.sounds.every(s => s.name.length > 0 && s.hz === 44100)); assert.deepEqual(f.zones.map(z => z.root), [48, 60, 72]); assert(f.zones.every(z => Math.abs(z.tune) < 0.01));
    for (const hz of [48000, 32000, 96000, 22050]) {
        const q = readPack(buildPack('OLD', zonesOfNames(['K1', 'K2', 'K3']).zones, new Map(['K1', 'K2', 'K3'].map((n, i) => [n, { pcm: tone(700 + i, 2), hz, smpl: null }]))).bytes), g = editOfZones(q.zones, 'OLD');
        assert.equal(g.sounds[0].hz, hz); assert.deepEqual(g.zones.map(z => z.root), [36, 37, 38]);
    }
});
test('a pack without the text is byte for byte what it was; a broken text is no text', () => {
    const names = ['K 1.wav', 'K 2.wav'], audio = new Map(names.map((n, i) => [n, { pcm: tone(300 + i), hz: 48000, smpl: null }]));
    const p = buildPack('K', zonesOfNames(names).zones, audio); assert(p.bytes.subarray(32, HEAD_BYTES).every(x => x === 0));
    assert.equal(readAbout(new TextEncoder().encode('{"v":1,"s":[],"z":[[0,60]]}'), 1), null); assert.equal(readAbout(new Uint8Array([1, 2, 3]), 1), null);
    assert.equal(readAbout(new TextEncoder().encode('{"v":1,"s":[["X",48000]],"z":[[0,60]]}'), 2), null);
});
test('a draft from files becomes an edit that plays the same', () => {
    const names = ['Kick.wav', 'Snare.wav'], audio = new Map(names.map((n, i) => [n, { pcm: tone(900 + i, 3), hz: 48000, smpl: i ? { root: 60, loop: [50, 700] } : null }]));
    const d = { title: 'KIT', audio, plan: { zones: zonesOfNames(names).zones } }; d.pack = buildPack('KIT', d.plan.zones, audio);
    const e = editOfDraft(d), a = readPack(d.pack.bytes), b = readPack(e.pack().bytes);
    assert.deepEqual(e.sounds.map(s => s.name), ['Kick', 'Snare']); assert.equal(e.zones[1].loop, true); assert.deepEqual(e.sounds[1].loop, [50, 700]);
    a.zones.forEach((z, i) => { for (const k of ['lo', 'hi', 'frames', 'loopAt', 'loop', 'rate', 'gain']) assert.equal(b.zones[i][k], z[k]); });
    assert.equal(zoneSpeed({ ...e.zones[0] }, 36), 1);
});
test('slices of one file, and loops of their own: each stays what the pack makes of it', () => {
    const sfz = parseSfz(['<group> sample=break.wav', '<region> key=36 end=999', '<region> key=37 offset=1000 end=1999', '<region> key=38 offset=2000 end=2999 volume=-3 tune=20',
        '<region> key=39 loop_mode=loop_continuous loop_start=100 loop_end=900', '<region> key=40 loop_mode=loop_continuous loop_start=1500 loop_end=2500 offset=1200', '<region> key=41', '<region> key=42 end=999'].join('\n'));
    const { zones } = zonesOfSfz(sfz), audio = new Map([['break.wav', { pcm: tone(4000, 2), hz: 44100, smpl: { root: null, loop: [500, 3500] } }]]);
    const d = { title: 'BREAK', audio, plan: { zones }, pack: buildPack('BREAK', zones, audio) }, e = editOfDraft(d), q = e.pack(), a = readPack(d.pack.bytes), b = readPack(q.bytes);
    assert.equal(a.zones.length, 7); assert.equal(e.sounds.length, d.pack.blocks.length); assert(new Set(e.sounds.map(s => s.name)).size === e.sounds.length);
    a.zones.forEach((z, i) => {
        const y = b.zones[i];
        for (const k of ['lo', 'hi', 'frames', 'loop', 'loopAt', 'rate', 'gain', 'track']) assert.equal(y[k], z[k], `zone ${i} ${k}: ${y[k]} ${z[k]}`);
        assert(same(q.words.subarray(y.at / 2, y.at / 2 + y.frames), d.pack.words.subarray(z.at / 2, z.at / 2 + z.frames)), `zone ${i} sound`);
    });
    assert.equal(a.zones[0].at, a.zones[6].at); assert.equal(b.zones[0].at, b.zones[6].at);          // and what two zones share, they share still
});
test('the same zones in another order make the same pack; a pack read back and unchanged makes itself again', () => {
    const e = kit(6), a = e.pack('X'), c = e.copy(); c.zones.reverse();
    assert.equal(c.state, e.state); assert(same(c.pack('X').words, a.words));
    const r = readPack(a.bytes), [at, n] = aboutPlace(a.bytes), f = editOfZones(r.zones, 'X', readAbout(a.bytes.subarray(at, at + n), r.zones.length));
    for (const x of f.sounds) x.pcm = soundFrames(x, a.words.slice(x.from / 2, x.from / 2 + x.take));
    assert(same(f.pack('X').words, a.words)); const was = f.state; f.set(0, { volume: -2 }); assert.notEqual(f.state, was); f.set(0, { volume: 0 }); assert.equal(f.state, was);
});
test('the copy that is kept has only sounds that are here', () => {
    const e = kit(4); e.sounds[1].pcm = null; e.sounds[1].from = 5120; e.remove(1); e.sounds[2].from = 1024;
    const k = e.kept(); assert.deepEqual(k.sounds.map(s => s.name), ['S0', 'S2', 'S3']); assert(k.sounds.every(s => s.pcm && s.from === -1)); assert.deepEqual(k.zones.map(z => k.sounds[z.s].name), ['S0', 'S2', 'S3']);
    assert(same(k.pack('X').words, e.pack('X').words));
});
test('nothing on the keys, or sounds not fetched: said, not packed', () => {
    assert.throws(() => new Edit('X').pack(), /no sound on any key/);
    const e = kit(1); e.sounds[0].pcm = null; assert.deepEqual(e.missing, [0]); assert.throws(() => e.pack(), /not here yet|None of the sound/);
});
console.log(`\n${good} passed, ${bad} failed`);
process.exit(bad ? 1 : 0);
