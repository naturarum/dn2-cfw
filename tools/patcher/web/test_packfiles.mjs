// SPDX-License-Identifier: GPL-2.0-or-later
// test_packfiles.mjs - files into multi-samples (packfiles.js, on msmsfz.js), in Node:   node tools/patcher/web/test_packfiles.mjs
import * as F from './packfiles.js';
import { readPack, noteOf } from './msmsfz.js';
import { wavOf } from './drivelib.js';
import { fromWav, parseWav } from './smplib.js';

let failed = 0, passed = 0;
const check = (ok, what, extra) => { console.log((ok ? 'PASS  ' : 'FAIL  ') + what + (ok || extra === undefined ? '' : `  ${JSON.stringify(extra)}`)); if (ok) passed++; else failed++; };
const tone = (n, f) => Int16Array.from({ length: n }, (_, i) => Math.round(20000 * Math.sin(2 * Math.PI * f * i / 48000)));
// a WAV file, with a 'smpl' chunk for a root note and a loop
function wav(frames, hz = 48000, smpl = null) {
    const a = wavOf(frames, hz);
    if (!smpl) return a;
    const c = new Uint8Array(8 + 60), v = new DataView(c.buffer);
    'smpl'.split('').forEach((x, i) => { c[i] = x.charCodeAt(0); });
    v.setUint32(4, 60, true); v.setUint32(8 + 12, smpl.root, true); v.setUint32(8 + 28, smpl.loop ? 1 : 0, true);
    if (smpl.loop) { v.setUint32(8 + 36 + 8, smpl.loop[0], true); v.setUint32(8 + 36 + 12, smpl.loop[1], true); }
    const b = new Uint8Array(a.length + c.length);
    b.set(a); b.set(c, a.length);
    new DataView(b.buffer).setUint32(4, b.length - 8, true);
    return b;
}
const file = (path, data) => { const p = path.split('/'); return { file: new File([data], p.pop()), dir: p }; };
const decode = async f => fromWav(parseWav(new Uint8Array(await f.arrayBuffer())));
const draft = async (files, opt) => { const r = await F.readDrafts(files, decode, opt); for (const d of r.drafts) F.draftPack(d); return r; };
const show = p => p.zones.map(z => `${z.lo}-${z.hi}/${z.vlo}-${z.vhi}`).join(' ');
const text = d => F.draftLines(d).map(l => l.text).join('\n');

{   // an SFZ pack in its folder, as it is dropped
    const sfz = '// a piano\n<control> default_path=Samples\\\n<global> ampeg_release=0.4\n<group> lovel=1 hivel=80\n<region> sample=A2 p.wav pitch_keycenter=A2 lokey=0 hikey=50\n<region> sample=a4 p.WAV pitch_keycenter=69 lokey=51 hikey=127\n' +
        '<group> lovel=81\n<region> sample=A2 f.wav pitch_keycenter=45 lokey=0 hikey=50 tune=-12\n<region> sample=Gone.wav pitch_keycenter=69 lokey=51 hikey=127\n<region> sample=A2 p.wav trigger=release';
    const files = [file('Piano/Piano.sfz', sfz), file('Piano/Samples/A2 p.wav', wav(tone(5000, 110))), file('Piano/Samples/A4 p.wav', wav(tone(4000, 440))), file('Piano/Samples/A2 f.wav', wav(tone(6000, 110))), file('Piano/Samples/extra.wav', wav(tone(900, 300))), file('Piano/readme.txt', 'x')];
    const seen = [], { drafts: [d], problems } = await draft(files, { onProgress: x => seen.push(x.text), isSound: f => /\.wav$/i.test(f.name) });
    const p = readPack(d.pack.bytes), t = text(d);
    check(!problems.length && d.title === 'Piano' && show(p) === '0-50/1-80 0-50/81-127 51-127/1-80' && d.pack.words.length * 2 === d.pack.bytes.length, 'an SFZ pack: its zones, file names found whatever their case', show(p));
    check(/Left out, the sound file did not come with the pack: Samples\/Gone\.wav/.test(t) && /plays on "release"/.test(t) && /1 sound file not used by the SFZ file/.test(t) && /ampeg_release/.test(t) && /up to 2 velocity layers/.test(t), 'what is left out is said', t);
    check(seen.length === 3 && seen[0] === 'Reading Piano: 1 of 4', 'progress, a file at a time (the missing one is not read)', seen);
    check(Math.abs(F.zoneSpeed(d.pack.zones.find(z => z.vlo === 81), 57) - 2 ** ((12 - 0.12) / 12)) < 1e-9, 'the speed a key plays a zone at');
}
{   // plain files with notes in their names
    const names = ['Rhodes C2.wav', 'Rhodes C3.wav', 'Rhodes C4.wav'], { drafts: [d] } = await draft(names.map((n, i) => file(`Warm Rhodes/${n}`, wav(tone(3000 + i, 65 * 2 ** i)))));
    check(d.title === 'Warm Rhodes' && show(readPack(d.pack.bytes)) === '0-42/0-127 43-54/0-127 55-127/0-127' && d.plan.how === 'names' && d.choice, 'notes in the names: each plays the keys nearest to it; named after its folder', [d.title, show(readPack(d.pack.bytes))]);
    d.keys = 'each';
    F.draftPack(d, 'RHODES');
    check(show(readPack(d.pack.bytes)) === '36-36/0-127 37-37/0-127 38-38/0-127' && d.pack.name === 'RHODES' && d.choice, 'or a key each, when that is chosen');
    const two = await draft([file('EP C3 soft.wav', wav(tone(2000, 131))), file('EP C3 loud.wav', wav(tone(2000, 132))), file('EP C5 soft.wav', wav(tone(2000, 523))), file('EP C5 loud.wav', wav(tone(2000, 524)))]);
    check(two.drafts[0].title === 'EP' && show(readPack(two.drafts[0].pack.bytes)) === '0-60/0-63 0-60/64-127 61-127/0-63 61-127/64-127' && /velocity layers, soft to loud/.test(text(two.drafts[0])), 'several files of a note: velocity layers', [two.drafts[0].title, show(readPack(two.drafts[0].pack.bytes))]);
    const rr = await draft(['rr1', 'rr2', 'rr3'].map((r, i) => file(`Snare D2 ${r}.wav`, wav(tone(1000 + i, 200)))));
    const z = readPack(rr.drafts[0].pack.bytes).zones;
    check(z.length === 3 && z.every((q, i) => q.seq && q.seq[0] === i + 1 && q.seq[1] === 3 && q.vlo === 0) && /take turns/.test(text(rr.drafts[0])), 'takes that are counted: a round robin', z);
}
{   // plain files without notes: a drum kit; or by the root notes stored in them
    const kit = await draft(['Kick.wav', 'Snare.wav', 'Hat 2.wav', 'Hat 10.wav'].map((n, i) => file(n, wav(tone(1000 + i, 100)))));
    const d = kit.drafts[0];
    check(d.title === 'MULTI' && show(readPack(d.pack.bytes)) === '36-36/0-127 37-37/0-127 38-38/0-127 39-39/0-127' && d.pack.zones.map(z => z.sample).join() === 'Hat 2.wav,Hat 10.wav,Kick.wav,Snare.wav' && !d.choice && /One key each, from C3 up/.test(text(d)), 'no notes: a key each from C2, by name with numbers in order', d.pack.zones.map(z => z.sample));
    const roots = await draft([[40, 'one'], [52, 'two'], [64, 'three']].map(([r, n]) => file(`Bass/${n}.wav`, wav(tone(2400, 80), 44100, { root: r, loop: r === 52 ? [800, 1999] : null }))));
    const p = readPack(roots.drafts[0].pack.bytes);
    check(roots.drafts[0].plan.how === 'roots' && show(p) === '0-46/0-127 47-58/0-127 59-127/0-127' && p.zones[1].loop && p.zones[1].loopAt === 800 && p.zones[1].frames === 2001 && /root notes stored in the files/.test(text(roots.drafts[0])), 'root notes and a loop stored in the files', [show(p), p.zones[1]]);
    const many = await draft(Array.from({ length: 95 }, (_, i) => file(`Hit ${i}.wav`, wav(tone(64, 100)))));
    check(readPack(many.drafts[0].pack.bytes).zones.length === 92 && /3 files left out: the keys end at G10/.test(text(many.drafts[0])), 'more files than keys: said', text(many.drafts[0]));
}
{   // what cannot be one
    const a = await F.readDrafts([file('Piano.sfz', '<region> sample=a.wav')], decode), b = await F.readDrafts([file('a.txt', 'x')], decode, { isSound: () => false });
    check(!a.drafts.length && /none of them came with it/.test(a.problems[0]) && /no sound file/.test(b.problems[0]), 'an SFZ file alone, nothing with sound: said', [a.problems, b.problems]);
    const c = await F.readDrafts([file('p.sfz', '<region> sample=x.wav\n<region> sample=bad.wav key=c5'), file('x.wav', wav(tone(100, 100))), file('bad.wav', 'no wav')], decode);
    F.draftPack(c.drafts[0]);
    check(c.drafts[0].failed.length === 1 && /Could not be read: bad\.wav/.test(text(c.drafts[0])) && readPack(c.drafts[0].pack.bytes).zones.length === 1, 'a broken file: left out and named', text(c.drafts[0]));
    const st = F.soundFor({ channels: [Float32Array.of(1.2, -1), Float32Array.of(1, -1)], rate: 44100.0 }, new Uint8Array(4));
    check(st.pcm[0] === 32767 && st.pcm[1] === -32767 && st.clipped === 1 && st.stereo && st.hz === 44100, 'stereo mixed, what is over full scale limited and counted', st);
    check(F.sharedName(['Piano C2.wav', 'Piano C3.wav']) === 'Piano' && F.sharedName(['a/Kick 01.wav', 'a/Kick 02.wav']) === 'Kick' && F.sharedName(['Kick.wav', 'Snare.wav']) === '' && noteOf('C2') === 36, 'a name from the files\' names');
    const two = await draft([file('Pack/A.sfz', '<region> sample=x.wav'), file('Pack/B.sfz', '<region> sample=x.wav key=60'), file('Pack/x.wav', wav(tone(400, 100)))]);
    check(two.drafts.map(d => d.title).join() === 'A,B' && two.drafts.every(d => !d.unused), 'two SFZ files over the same sounds: two multi-samples');
}

console.log(`\n${passed} passed, ${failed} failed`);
process.exit(failed ? 1 : 0);
