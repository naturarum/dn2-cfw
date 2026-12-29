// SPDX-License-Identifier: GPL-2.0-or-later
// packfiles.js - files into multi-samples for the MULTI machine (dn2-cfw notes/MSM1 sections 5 and 11), with no DOM in it: which
// files make a pack, their sound read, what the pack holds and what was left out in plain words. The page (drive.js) shows it
// before anything is sent; test_packfiles.mjs tests it.
import { parseSfz, zonesOfSfz, zonesOfNames, zonesOfRoots, findFile, buildPack, wavSmpl, keyName, DRUM_KEY } from './msmsfz.js';

export const isSfz = name => /\.sfz$/i.test(name);
const pathOf = f => [...(f.dir || []), f.file.name].join('/');
const num = n => n.toLocaleString('en-GB');
const many = (n, one, more = `${one}s`) => `${num(n)} ${n === 1 ? one : more}`;

// what a set of files' names begin with, up to a word's end ("Piano C2.wav", "Piano C3.wav" -> "Piano"), or ''
export function sharedName(fileNames) {
    const bases = fileNames.map(n => n.replace(/^.*\//, '').replace(/\.[^.]*$/, ''));
    let k = 0;
    while (k < bases[0].length && bases.every(b => b[k] !== undefined && b[k].toLowerCase() === bases[0][k].toLowerCase())) k++;
    const whole = bases.every(b => b.length === k) || /[\s_\-.]$/.test(bases[0].slice(0, k));
    const name = (whole ? bases[0].slice(0, k) : bases[0].slice(0, k).replace(/[\s_\-.]*[^\s_\-.]*$/, '')).replace(/[\s_\-.]+$/, '');
    return name.length >= 2 && bases.length > 1 ? name : '';
}

// a decoded file -> what a pack takes of it: mono, 16-bit, its rate, and the loop and root a WAV file has of its own
export function soundFor(src, bytes) {
    const k = src.channels.length, n = Math.min(...src.channels.map(c => c.length)), pcm = new Int16Array(n);
    let clipped = 0;
    for (let i = 0; i < n; i++) {
        let s = 0;
        for (let c = 0; c < k; c++) s += src.channels[c][i];
        const x = s / k * 32767, r = x < 0 ? -Math.floor(-x + 0.5) : Math.floor(x + 0.5);
        if (r > 32767 || r < -32768) clipped++;
        pcm[i] = Math.max(-32768, Math.min(32767, r));
    }
    return { pcm, hz: Math.round(src.rate), smpl: wavSmpl(bytes), clipped, stereo: (src.sourceChannels || k) > 1, rateGuessed: !!src.rateGuessed };
}

// files: [{ file, dir: [folder names] }], the SFZ files and the sound files together. decode(file) -> { channels, rate,
// sourceChannels, rateGuessed }. An SFZ file makes a pack each; without one all the sound files make one.
// opt: { onProgress({ text, frac }), signal, isSound(file) }
// -> { drafts: [draft], problems: [text] }; draftPack makes the pack of a draft
export async function readDrafts(files, decode, opt = {}) {
    const say = opt.onProgress || (() => {}), stop = () => opt.signal && opt.signal.aborted;
    const sfz = files.filter(f => isSfz(f.file.name)), sounds = files.filter(f => !isSfz(f.file.name) && (!opt.isSound || opt.isSound(f.file)));
    sounds.sort((a, b) => pathOf(a).localeCompare(pathOf(b), 'en', { numeric: true }));
    if (!sounds.length)
        return { drafts: [], problems: [sfz.length ? `${sfz[0].file.name} names its sound files, but none of them came with it. Choose the pack's whole folder, or the SFZ file together with its sound files.`
            : 'There is no sound file among these.'] };
    const names = sounds.map(pathOf), cache = new Map(), problems = [], drafts = [], used = new Set();
    const sound = async path => {
        if (!cache.has(path)) {
            const file = sounds[names.indexOf(path)].file;
            cache.set(path, soundFor(await decode(file), new Uint8Array(await file.arrayBuffer())));
        }
        return cache.get(path);
    };
    const includes = {};
    for (const f of sfz) includes[pathOf(f)] = await f.file.text();
    const plans = sfz.length ? sfz.map(f => { const parsed = parseSfz(includes[pathOf(f)], includes); return { title: f.file.name.replace(/\.[^.]*$/, ''), parsed, ...zonesOfSfz(parsed) }; })
        : [{ title: sounds[0].dir && sounds[0].dir.length && sounds.every(f => f.dir.join('/') === sounds[0].dir.join('/')) ? sounds[0].dir.at(-1) : sharedName(names) || 'MULTI',
             parsed: null, zones: names.map(sample => ({ sample })), skipped: [], byRoot: false }];
    for (const plan of plans) {
        const audio = new Map(), failed = [], wanted = [...new Set(plan.zones.map(z => z.sample))], from = new Set();
        for (const [i, name] of wanted.entries()) {
            if (stop()) return { drafts: [], problems: [] };
            const path = plan.parsed ? findFile(name, names) : name;
            if (!path) continue;
            say({ text: `Reading ${plan.title}: ${num(i + 1)} of ${num(wanted.length)}`, frac: i / wanted.length });
            try { audio.set(name, await sound(path)); from.add(path); used.add(path); } catch (e) { failed.push(`${path}: ${e.message}`); }
            await new Promise(r => setTimeout(r, 0));
        }
        drafts.push({ title: plan.title, plan, audio, failed, from, names, keys: 'auto' });
    }
    if (sfz.length)
        for (const d of drafts) d.unused = names.length - used.size;
    return { drafts, problems };
}

// the pack of a draft; draft.keys, for one without an SFZ file: 'auto' by the notes in the names, else by the root notes the files
// have of their own, else a key each; 'each' a key each. Throws msmsfz.js's PackError
export function draftPack(d, name) {
    if (!d.plan.parsed) {
        const all = d.names.filter(n => d.audio.has(n)), roots = all.map(n => { const s = d.audio.get(n).smpl; return s && s.root !== null ? s.root : null; });
        let r = zonesOfNames(all, d.keys === 'each'), how = r.pitched ? 'names' : 'each';
        if (d.keys !== 'each' && !r.pitched && all.length > 1 && roots.every(x => x !== null) && new Set(roots).size > 1) { r = zonesOfRoots(all, roots); how = 'roots'; }
        Object.assign(d.plan, { zones: r.zones, dropped: r.dropped || 0, how, layers: r.layers || '' });
        d.choice = zonesOfNames(all).pitched || how === 'roots' || d.keys === 'each';
    }
    d.pack = buildPack(name || d.title, d.plan.zones, d.audio);
    return d.pack;
}

const time = s => (s < 60 ? `${s.toFixed(1)} s` : `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`);

// what a pack holds and what was left out: [{ text, bad }]
export function draftLines(d) {
    const { plan, pack } = d, z = pack.zones, out = [], list = (a, most = 5) => a.slice(0, most).join(', ') + (a.length > most ? ` and ${num(a.length - most)} more` : '');
    const lo = Math.min(...z.map(x => x.lo)), hi = Math.max(...z.map(x => x.hi)), sounds = [...d.audio.values()];
    const layers = Math.max(...Array.from({ length: 128 }, (_, k) => new Set(z.filter(x => x.lo <= k && k <= x.hi).map(x => `${x.vlo}-${x.vhi}`)).size));
    const rr = z.filter(x => x.seq).length, rnd = z.filter(x => x.rand).length, stereo = sounds.filter(a => a.stereo).length, guessed = sounds.filter(a => a.rateGuessed).length;
    const clipped = sounds.reduce((a, x) => a + x.clipped, 0);
    out.push({ text: `${many(z.length, 'zone')} from ${keyName(lo)} to ${keyName(hi)}${layers > 1 ? `, up to ${layers} velocity layers on a key` : ''}${pack.notes.loops ? `, ${num(pack.notes.loops)} with a loop` : ''}` +
        `${rr ? `, ${num(rr)} in round robin` : ''}${rnd ? `, ${num(rnd)} chosen by chance` : ''}. ${time(pack.notes.seconds)} of sound.` });
    if (plan.how === 'names') out.push({ text: 'The notes in the files\' names say where each belongs; it plays the keys nearest to its note. A C4 there is MIDI note 60, the Digitone\'s C5.' });
    if (plan.how === 'roots') out.push({ text: 'The root notes stored in the files say where each belongs; it plays the keys nearest to its note.' });
    if (plan.how === 'each') out.push({ text: `One key each, from ${keyName(DRUM_KEY)} up, in the order of the names.` });
    if (plan.layers === 'velocity') out.push({ text: 'Several files have the same note: they are velocity layers, soft to loud in the order of their names.' });
    if (plan.layers === 'round') out.push({ text: 'Several files have the same note: they take turns (round robin).' });
    if (plan.byRoot) out.push({ text: 'This SFZ file gives root notes and no key ranges: each zone plays the keys nearest to its root.' });
    if (stereo) out.push({ text: `${many(stereo, 'stereo file')}: mixed to mono.` });
    if (plan.dropped) out.push({ text: `${many(plan.dropped, 'file')} left out: the keys end at ${keyName(127)}.`, bad: true });
    if (pack.notes.missing.length) out.push({ text: `Left out, the sound file did not come with the pack: ${list(pack.notes.missing)}.`, bad: true });
    if (d.failed.length) out.push({ text: `Could not be read: ${list(d.failed, 3)}`, bad: true });
    if (guessed) out.push({ text: `${many(guessed, 'file')} whose sample rate could not be read: decoded at 48 kHz, so loop points may be off.`, bad: true });
    if (clipped) out.push({ text: `${many(clipped, 'frame')} above full scale ${clipped === 1 ? 'was' : 'were'} limited.`, bad: true });
    if (plan.skipped.length) {
        const why = new Map();
        for (const s of plan.skipped) why.set(s.why, (why.get(s.why) || 0) + 1);
        out.push({ text: `Regions left out: ${[...why].map(([w, c]) => `${num(c)} (${w})`).join(', ')}.`, bad: true });
    }
    if (d.unused) out.push({ text: `${many(d.unused, 'sound file')} not used by the SFZ file${d.unused === 1 ? '' : 's'}.` });
    if (plan.parsed) {
        for (const n of plan.parsed.notes) out.push({ text: n, bad: true });
        const u = [...plan.parsed.unused].sort((a, b) => b[1] - a[1]);
        if (u.length) out.push({ text: `Not used from the SFZ file, because the Digitone's own envelopes, filter, LFOs and effects shape the sound: ${list(u.map(([k]) => k), 10)}.` });
    }
    return out;
}

// how a key plays a zone: its speed (1 = as recorded) and level, for listening before it is sent
export const zoneSpeed = (z, key) => 2 ** (((key - z.root) * z.track + (Number.isFinite(z.tune) ? z.tune : 0) / 100) / 12);
