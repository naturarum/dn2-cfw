// SPDX-License-Identifier: GPL-2.0-or-later
// test_msmsfz.mjs - msmsfz.js by itself: SFZ text to regions and zones, plain file names to zones, zones and sound to
// the extent, the extent read back, and the Digitone's choice of a zone.   node tools/patcher/web/test_msmsfz.mjs
import assert from 'node:assert/strict';
import * as Z from './msmsfz.js';

let n = 0;
const test = (name, fn) => { fn(); n++; console.log('ok  ', name); };
const tone = (frames, hz = 48000, f = 220, a = 0.5) => ({ mono: Float32Array.from({ length: frames }, (_, i) => a * Math.sin(2 * Math.PI * f * i / hz)), hz });

test('notes: numbers and names, C4 is 60', () => {
    assert.equal(Z.noteOf('60'), 60);
    assert.equal(Z.noteOf('c4'), 60);
    assert.equal(Z.noteOf('C-1'), 0);
    assert.equal(Z.noteOf('F#3'), 54);
    assert.equal(Z.noteOf('eb2'), 39);
    assert.equal(Z.noteOf('g9'), 127);
    assert.equal(Z.noteOf('h2'), null);
    assert.equal(Z.noteName(60), 'C4');
    assert.equal(Z.noteName(54), 'F#3');
});

test('a note in a file name', () => {
    assert.equal(Z.noteInName('Piano C3.wav'), 48);
    assert.equal(Z.noteInName('samples/kick_F#1.aif'), 30);
    assert.equal(Z.noteInName('Rhodes-A-1.wav'), 9);
    assert.equal(Z.noteInName('Bass2 E2 soft.flac'), 40);
    assert.equal(Z.noteInName('snare 03.wav'), null);
    assert.equal(Z.noteInName('Bd808.wav'), null);
    assert.equal(Z.noteInName('take A.wav'), null);
});

const sfz = `
// a small piano
<control> default_path=samples/ note_offset=0 hint_ram_based=1 set_cc7=100
#define $LOW 36
<global> ampeg_release=0.6 loop_mode=no_loop
<group> lovel=0 hivel=63 volume=-6
<region> sample=Piano C2 soft.wav lokey=$LOW hikey=41 pitch_keycenter=c2
<region> sample=Piano F#2 soft.wav key=f#2 lokey=42 hikey=47 tune=-12   // a comment
<group> lovel=64 hivel=127 cutoff=5000
<region> sample=Piano C2 loud.wav lokey=36 hikey=41 pitch_keycenter=36
<region> sample=Piano F#2 loud.wav lokey=42 hikey=47 pitch_keycenter=42 transpose=1 pan=30
<group>
<region> sample=rel.wav trigger=release key=36
<region> sample=*sine key=60
<region> sample=loop.wav key=60 loop_mode=loop_continuous loop_start=100 loop_end=299 offset=20
<region> sample=fixed.wav lokey=70 hikey=80 pitch_keycenter=72 pitch_keytrack=0 end=499
`;

test('SFZ: headers, inheritance, #define, comments, values with spaces', () => {
    const p = Z.parseSfz(sfz);
    assert.equal(p.regions.length, 8);
    assert.equal(p.control.default_path, 'samples/');
    assert.equal(p.regions[0].sample, 'Piano C2 soft.wav');
    assert.equal(p.regions[0].lokey, '36');
    assert.equal(p.regions[0].hivel, '63');
    assert.equal(p.regions[0].ampeg_release, '0.6');
    assert.equal(p.regions[1].tune, '-12');
    assert.equal(p.regions[2].hivel, '127');
    assert.equal(p.regions[2].volume, undefined);           // a new group drops the last group's opcodes
    assert.equal(p.regions[2].cutoff, '5000');
    assert.equal(p.unused.get('ampeg_release'), 8);
    assert.equal(p.unused.get('cutoff'), 2);
    assert.equal(p.unused.get('pan'), 1);
    assert.equal(p.unused.has('hint_ram_based'), false);
    assert.equal(p.unused.has('lokey'), false);
});

test('SFZ: zones, with what is skipped and why', () => {
    const { zones, skipped, byRoot } = Z.zonesOfSfz(Z.parseSfz(sfz));
    assert.equal(byRoot, false);
    assert.equal(zones.length, 6);
    assert.deepEqual(skipped.map(s => s.sample), ['rel.wav', '*sine']);
    const z = zones[0];
    assert.deepEqual([z.sample, z.lo, z.hi, z.vlo, z.vhi, z.root, z.volume], ['samples/Piano C2 soft.wav', 36, 41, 0, 63, 36, -6]);
    assert.deepEqual([zones[1].lo, zones[1].hi, zones[1].root, zones[1].tune], [42, 47, 42, -12]);
    assert.equal(zones[3].tune, 100);                       // transpose in cents
    assert.deepEqual([zones[4].loopMode, zones[4].loopStart, zones[4].loopEnd, zones[4].offset], ['loop_continuous', 100, 299, 20]);
    assert.deepEqual([zones[5].track, zones[5].end], [0, 499]);
});

test('SFZ: #include, octave_offset, keyswitches, round robin and random', () => {
    const p = Z.parseSfz(`<control> octave_offset=1\n#include "more/zones.sfz"\n<region> sample=k.wav key=36 sw_last=24 sw_default=24\n` +
        `<region> sample=k2.wav key=36 sw_last=25 sw_default=24\n<region> sample=gone.wav key=40\n#include "nothere.sfz"`,
        { 'pack/more/zones.sfz': '<group> key=38 seq_length=2\n<region> sample=s1.wav seq_position=1\n<region> sample=s2.wav seq_position=2\n' +
          '<region> sample=h.wav key=42 lorand=0 hirand=0.5 seq_length=1\n<region> sample=h2.wav key=42 lorand=0.5 hirand=1 seq_length=1' });
    const { zones, skipped } = Z.zonesOfSfz(p);
    assert.deepEqual(zones.map(z => z.sample), ['s1.wav', 's2.wav', 'h.wav', 'h2.wav', 'k.wav', 'gone.wav']);
    assert.deepEqual(zones.map(z => z.lo), [50, 50, 54, 54, 48, 52]);
    assert.deepEqual(zones[0].seq, [1, 2]);
    assert.deepEqual(zones[1].seq, [2, 2]);
    assert.deepEqual(zones[2].rand, [0, 0.5]);
    assert.equal(zones[2].seq, null);
    assert.equal(skipped[0].why, 'needs a keyswitch');
    assert.match(p.notes.join(' '), /nothere\.sfz/);
});

test('SFZ: key is lokey, hikey and the root where it is written', () => {
    const z = text => Z.zonesOfSfz(Z.parseSfz(text)).zones[0];
    let a = z('<group> pitch_keycenter=60\n<region> sample=a.wav key=36');           // the region's key outweighs the group's root
    assert.deepEqual([a.lo, a.hi, a.root], [36, 36, 36]);
    a = z('<group> key=36\n<region> sample=a.wav pitch_keycenter=40');                // and the other way round
    assert.deepEqual([a.lo, a.hi, a.root], [36, 36, 40]);
    a = z('<region> sample=a.wav key=36 hikey=40');                                   // written after it, hikey outweighs key
    assert.deepEqual([a.lo, a.hi, a.root], [36, 40, 36]);
    a = z('<region> sample=a.wav hikey=40 key=36');                                   // written before it, key outweighs hikey
    assert.deepEqual([a.lo, a.hi, a.root], [36, 36, 36]);
    const bad = Z.zonesOfSfz(Z.parseSfz('<region> sample=a.wav key=zz\n<region> sample=b.wav pitch_keycenter=x9'));
    assert.equal(bad.zones.length, 0);
    assert.deepEqual(bad.skipped.map(s => s.why), ['a key that is not a note', 'a key that is not a note']);
});

test('SFZ: roots without ranges take the keys nearest to them', () => {
    const { zones, byRoot } = Z.zonesOfSfz(Z.parseSfz('<region> sample=a.wav pitch_keycenter=48\n<region> sample=b.wav pitch_keycenter=60 lovel=1 hivel=80\n' +
        '<region> sample=b2.wav pitch_keycenter=60 lovel=81\n<region> sample=c.wav pitch_keycenter=67'));
    assert.equal(byRoot, true);
    assert.deepEqual(zones.map(z => [z.lo, z.hi]), [[0, 54], [55, 63], [55, 63], [64, 127]]);
    assert.deepEqual([zones[1].vlo, zones[1].vhi, zones[2].vlo], [1, 80, 81]);
});

test('a level or a tracking next to nothing is nothing, never a number the Digitone refuses', () => {
    const zone = { sample: 'a', lo: 0, hi: 127, vlo: 0, vhi: 127, root: 60, tune: 0, offset: 0, end: null, loopMode: '', loopStart: null, loopEnd: null, seq: null, rand: null };
    for (const [volume, track] of [[-800, 1], [-6, 1e-39], [-400, -1e-20]]) {
        const z = Z.readPack(Z.buildPack('Q', [{ ...zone, volume, track }], new Map([['a', { pcm: new Int16Array(100).fill(9), hz: 48000 }]])).bytes).zones[0];
        assert.ok(z.gain === (volume < -100 ? 0 : Math.fround(10 ** (volume / 20))) && z.track === (track === 1 ? 1 : 0), JSON.stringify(z));
    }
});

test('files without an SFZ: notes in the names are roots; without notes a key each from C2', () => {
    const p = Z.zonesOfNames(['Piano C2.wav', 'Piano C3.wav', 'Piano C4.wav']);
    assert.equal(p.pitched, true);
    assert.deepEqual(p.zones.map(z => [z.lo, z.hi, z.root]), [[0, 42, 36], [43, 54, 48], [55, 127, 60]]);
    const d = Z.zonesOfNames(['kick.wav', 'snare 03.wav', 'hat.wav']);
    assert.equal(d.pitched, false);
    assert.deepEqual(d.zones.map(z => [z.lo, z.hi, z.root]), [[36, 36, 36], [37, 37, 37], [38, 38, 38]]);
    const many = Z.zonesOfNames(Array.from({ length: 100 }, (_, i) => `hit ${i}.wav`));
    assert.equal(many.zones.length, 92);
    assert.equal(many.dropped, 8);
});

test('finding a zone\'s file among the pack\'s files', () => {
    const names = ['MyPack/pack.sfz', 'MyPack/Samples/Piano C2.wav', 'MyPack/Samples/other.WAV'];
    assert.equal(Z.findFile('Samples/Piano C2.wav', names), names[1]);
    assert.equal(Z.findFile('samples\\OTHER.wav', names), names[2]);
    assert.equal(Z.findFile('../elsewhere/Piano C2.wav', names), names[1]);
    assert.equal(Z.findFile('none.wav', names), null);
});

test('a WAV file\'s own loop and root', () => {
    const b = new Uint8Array(12 + 8 + 60 + 8 + 4), v = new DataView(b.buffer);
    b.set([...'RIFF'].map(c => c.charCodeAt(0)), 0);
    b.set([...'WAVE'].map(c => c.charCodeAt(0)), 8);
    b.set([...'smpl'].map(c => c.charCodeAt(0)), 12);
    v.setUint32(16, 60, true);
    v.setUint32(20 + 12, 57, true);
    v.setUint32(20 + 28, 1, true);
    v.setUint32(20 + 36 + 8, 1000, true);
    v.setUint32(20 + 36 + 12, 1999, true);
    assert.deepEqual(Z.wavSmpl(b), { root: 57, loop: [1000, 1999] });
    assert.equal(Z.wavSmpl(new Uint8Array(40)), null);
});

const audio = new Map([
    ['samples/Piano C2 soft.wav', tone(3000, 44100)], ['samples/Piano F#2 soft.wav', tone(2500, 44100)],
    ['samples/Piano C2 loud.wav', tone(3000, 48000, 220, 0.9)], ['samples/Piano F#2 loud.wav', tone(2600)],
    ['samples/loop.wav', tone(1000, 48000, 480)], ['samples/fixed.wav', tone(800, 32000)]]);

test('the pack: header, zones in order, sound on sector boundaries, the sum', () => {
    const { zones } = Z.zonesOfSfz(Z.parseSfz(sfz));
    const p = Z.buildPack('my piano!', zones, audio);
    const v = new DataView(p.bytes.buffer);
    assert.equal(v.getUint32(0, true), Z.MAGIC);
    assert.equal(v.getUint32(8, true), 6);
    assert.equal(v.getUint32(12, true), p.bytes.length);
    assert.equal(p.bytes.length % 512, 0);
    assert.equal(p.name, 'MY PIANO');
    assert.equal(String.fromCharCode(...p.bytes.subarray(16, 24)), 'MY PIANO');
    assert.deepEqual(p.zones.map(z => [z.lo, z.vlo]), [[36, 0], [36, 64], [42, 0], [42, 64], [60, 0], [70, 0]]);
    for (const z of p.zones) assert.equal(z.at % 512, 0);
    assert.equal(p.zones[0].at, 512);
    let sum = 0;
    for (let i = 0; i < p.bytes.length; i += 2) sum = (sum + v.getUint16(i, true)) >>> 0;
    assert.equal(p.sum, sum);
    assert.equal(p.words.length, p.bytes.length / 2);
    assert.equal(p.words[0] & 0xffff, Z.MAGIC & 0xffff);
    assert.equal(p.notes.missing.length, 0);
    const back = Z.readPack(p.bytes);
    assert.equal(back.zones.length, 6);
    assert.equal(back.name, 'MY PIANO');
    // rate: the file's rate over 48000, the root and the tuning folded in
    const z0 = back.zones[0];
    assert.ok(Math.abs(z0.rate - (44100 / 48000) * 2 ** ((60 - 36) / 12)) < 1e-5);
    assert.ok(Math.abs(back.zones[2].rate - (44100 / 48000) * 2 ** ((60 - 42 - 0.12) / 12)) < 1e-5);
    assert.ok(Math.abs(z0.gain - 10 ** (-6 / 20)) < 1e-6);
    assert.equal(z0.track, 1);
    // the zone that does not follow the key: its rate is the file's alone
    assert.equal(back.zones[5].track, 0);
    assert.ok(Math.abs(back.zones[5].rate - 32000 / 48000) < 1e-6);
    assert.equal(back.zones[5].frames, 500);                // end=499 is the last frame played
});

test('the pack: a loop is cut after its last frame, with its first frame once more behind it', () => {
    const { zones } = Z.zonesOfSfz(Z.parseSfz(sfz));
    const p = Z.buildPack('P', zones, audio), z = Z.readPack(p.bytes).zones[4];
    assert.equal(z.loop, true);
    assert.equal(z.frames, 299 - 20 + 1 + 1);               // offset 20 to loop_end 299, and the copy
    assert.equal(z.loopAt, 80);
    const v = new DataView(p.bytes.buffer);
    assert.equal(v.getInt16(z.at + 2 * (z.frames - 1), true), v.getInt16(z.at + 2 * z.loopAt, true));
    const src = audio.get('samples/loop.wav').mono;
    assert.equal(v.getInt16(z.at, true), Math.round(src[20] * 32767));
    assert.equal(Z.readPack(p.bytes).zones[0].loop, false);
});

test('the pack: a WAV file\'s own loop is used when the SFZ names none; no_loop wins', () => {
    const a = new Map([['a.wav', { ...tone(1000), smpl: { root: 50, loop: [200, 699] } }]]);
    const mk = text => Z.readPack(Z.buildPack('P', Z.zonesOfSfz(Z.parseSfz(text)).zones, a).bytes).zones[0];
    const z = mk('<region> sample=a.wav key=60');
    assert.deepEqual([z.loop, z.frames, z.loopAt], [true, 701, 200]);
    assert.equal(mk('<region> sample=a.wav key=60 loop_mode=no_loop').loop, false);
    assert.equal(mk('<region> sample=a.wav key=60 loop_mode=one_shot').frames, 1000);
    const r = mk('<region> sample=a.wav lokey=0 hikey=127 pitch_keycenter=sample');
    assert.ok(Math.abs(r.rate - 2 ** ((60 - 50) / 12)) < 1e-5);
});

test('the pack: zones that play the same frames share them', () => {
    const a = new Map([['a.wav', tone(4000)]]);
    const p = Z.buildPack('P', Z.zonesOfSfz(Z.parseSfz('<region> sample=a.wav lokey=0 hikey=59 pitch_keycenter=48\n' +
        '<region> sample=a.wav lokey=60 hikey=127 pitch_keycenter=72 volume=3')).zones, a);
    assert.equal(p.notes.shared, 1);
    assert.equal(p.zones[0].at, p.zones[1].at);
    assert.equal(p.bytes.length, 512 + 8192);
});

test('the pack: what cannot be packed says so', () => {
    const z = Z.zonesOfSfz(Z.parseSfz('<region> sample=a.wav key=60\n<region> sample=b.wav key=61')).zones;
    const p = Z.buildPack('P', z, new Map([['a.wav', tone(100)]]));
    assert.deepEqual(p.notes.missing, ['b.wav']);
    assert.equal(p.zones.length, 1);
    assert.throws(() => Z.buildPack('P', z, new Map()), /None of the sound files/);
    assert.throws(() => Z.buildPack('P', z, new Map([['a.wav', { mono: new Float32Array(100), hz: 500 }]])), /sample rate/);
    const many = Array.from({ length: 513 }, (_, i) => ({ ...z[0], lo: i % 128, hi: i % 128, root: 60 }));
    assert.throws(() => Z.buildPack('P', many, new Map([['a.wav', tone(100)]])), /513 zones/);
    const deep = Array.from({ length: 130 }, (_, i) => ({ ...z[0], lo: 60, hi: 60, vlo: 0, vhi: 127, seq: [i % 250 + 1, 250] }));
    assert.throws(() => Z.buildPack('P', deep, new Map([['a.wav', tone(100)]])), /too far apart/);
    const loud = Z.buildPack('P', [z[0]], new Map([['a.wav', { mono: Float32Array.from({ length: 50 }, () => 1.5), hz: 48000 }]]));
    assert.equal(loud.notes.clipped, 50);
    // values a hostile SFZ file could ask for stay inside the Digitone's limits, or the pack is refused
    const wild = text => Z.readPack(Z.buildPack('P', Z.zonesOfSfz(Z.parseSfz(text)).zones, new Map([['a.wav', tone(100)]])).bytes).zones[0];
    assert.equal(wild('<region> sample=a.wav key=60 pitch_keytrack=5000').track, 16);
    assert.equal(wild('<region> sample=a.wav key=60 pitch_keytrack=-99999').track, -16);
    assert.equal(wild('<region> sample=a.wav key=60 volume=200').gain, 8);
    assert.equal(wild('<region> sample=a.wav key=60 volume=-1e9').gain, 0);
    assert.throws(() => wild('<region> sample=a.wav lokey=0 hikey=127 pitch_keycenter=0 pitch_keytrack=1600 tune=99999'), /out of the Digitone's range/);
});

test('an extent that makes no sense is not read (the unit\'s own rule)', () => {
    const p = Z.buildPack('P', Z.zonesOfSfz(Z.parseSfz(sfz)).zones, audio);
    const bad = fn => { const b = p.bytes.slice(); fn(b, new DataView(b.buffer)); return Z.readPack(b); };
    assert.equal(bad(b => { b[1] ^= 0x20; }), null);
    assert.equal(bad((b, v) => v.setUint32(8, 0, true)), null);
    assert.equal(bad((b, v) => v.setUint32(8, 513, true)), null);
    assert.equal(bad((b, v) => v.setUint32(64 + 32 + 8, 1e6, true)), null);         // more frames than the extent holds
    assert.equal(bad(b => { b[64 + 32] = 20; }), null);                              // not in rising order of the low key
    assert.equal(bad(b => { b[64 + 2] = 100; }), null);                              // low velocity above the high one
    for (const [word, value] of [[12, 0], [12, -1], [12, NaN], [12, 70000], [20, -0.5], [20, 17], [20, Infinity], [20, NaN], [28, 17], [28, -17], [28, NaN]])
        assert.equal(bad((b, v) => v.setFloat32(64 + word, value, true)), null, `word ${word} = ${value}`);   // rate, level, tracking
    for (const [word, value] of [[12, 65536], [20, 0], [20, 16], [28, 0], [28, -16], [28, 16]])
        assert.notEqual(bad((b, v) => v.setFloat32(64 + word, value, true)), null, `word ${word} = ${value}`);
    assert.notEqual(bad(() => {}), null);
});

test('the choice of a zone: key, velocity, round robin, random, and never silence for a pack\'s mistake', () => {
    const a = new Map(['a', 'b', 'c', 'd', 'e', 'f', 'g'].map(k => [`${k}.wav`, tone(64)]));
    const text = '<region> sample=a.wav lokey=0 hikey=59 hivel=63\n<region> sample=b.wav lokey=0 hikey=59 lovel=64\n' +
        '<group> key=60 seq_length=3\n<region> sample=c.wav seq_position=1\n<region> sample=d.wav seq_position=2\n<region> sample=e.wav seq_position=3\n' +
        '<group> lokey=61 hikey=127\n<region> sample=f.wav lorand=0 hirand=0.5\n<region> sample=g.wav lorand=0.5 hirand=1';
    const zones = Z.readPack(Z.buildPack('P', Z.zonesOfSfz(Z.parseSfz(text)).zones, a).bytes).zones;
    assert.equal(Z.pickZone(zones, 30, 10), 0);
    assert.equal(Z.pickZone(zones, 30, 64), 1);
    assert.deepEqual([0, 1, 2, 3, 4].map(c => Z.pickZone(zones, 60, 100, c)), [2, 3, 4, 2, 3]);
    assert.equal(Z.pickZone(zones, 90, 100, 0, 0), 5);
    assert.equal(Z.pickZone(zones, 90, 100, 0, 127), 5);
    assert.equal(Z.pickZone(zones, 90, 100, 0, 128), 6);
    assert.equal(Z.pickZone(zones, 90, 100, 0, 254), 6);
    const gap = Z.readPack(Z.buildPack('P', Z.zonesOfSfz(Z.parseSfz('<region> sample=a.wav lokey=10 hikey=20\n' +
        '<region> sample=b.wav key=60 seq_length=2 seq_position=2')).zones, a).bytes).zones;
    assert.equal(Z.pickZone(gap, 5, 100), -1);              // no zone on that key
    assert.equal(Z.pickZone(gap, 60, 100, 0), 1);           // its turn never comes at count 0: the first that holds the key
    assert.equal(Z.pickZone(gap, 60, 100, 1), 1);
});

console.log(`${n} passed`);
