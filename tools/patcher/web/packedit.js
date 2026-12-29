// SPDX-License-Identifier: GPL-2.0-or-later
// packedit.js - a multi-sample under change (dn2-cfw notes/MSM1 section 12), with no DOM in it: sounds, the zones that play them, what the
// editor (multiedit.js) does to them, and the way to a pack (msmsfz.js) and back. test_packedit.mjs tests it.
//
// A sound: { name, pcm: Int16Array or null while it is still on the Digitone, hz, frames, loop: [first, last] or null, from: its place in
// the pack it came with }. A zone: { s: its sound's index, lo, hi, vlo, vhi, root, tune (cents), track, volume (dB), loop, seq, rand }.
// Two zones never share a key at the same loudness, but for those that take turns or are chosen by chance: these have the same keys and
// loudness and are moved and stretched together (mates).
import { buildPack, noteInName, keyName, PackError } from './msmsfz.js';

const clamp = (x, a, b) => Math.max(a, Math.min(b, x));
export const MIN_VEL = 4;               // the least height of a zone in the editor
const over = (a, b) => a.lo <= b.hi && b.lo <= a.hi && a.vlo <= b.vhi && b.vlo <= a.vhi;
const same = (a, b) => a.lo === b.lo && a.hi === b.hi && a.vlo === b.vlo && a.vhi === b.vhi;

// the order in which a pack has its zones (msmsfz.js, buildPack)
const inOrder = (p, q) => p.lo - q.lo || p.vlo - q.vlo || (p.seq ? p.seq[0] : 0) - (q.seq ? q.seq[0] : 0);

export class Edit {
    constructor(name = '') { Object.assign(this, { name, sounds: [], zones: [], past: [], ahead: [] }); }
    // the same once more, without its past; the sounds themselves are shared
    copy() { const e = new Edit(this.name); e.sounds = this.sounds.map(s => ({ ...s })); e.zones = JSON.parse(JSON.stringify(this.zones)); return e; }
    // a copy to keep once it was made into a pack: all its sounds are here. One that is still on the Digitone and on no key is left out: the place it
    // has there is one of the pack before
    kept() {
        const e = this.copy(), to = new Map();
        e.sounds = e.sounds.filter((s, i) => { if (!s.pcm) return false; to.set(i, to.size); return true; }).map(s => ({ ...s, from: -1, of: null, entry: 0 }));
        for (const z of e.zones) z.s = to.get(z.s);
        return e;
    }
    // what its keys play: the same text for the same zones, however they came about
    get state() { const r = x => Math.round(1000 * x) / 1000; return JSON.stringify([...this.zones].sort(inOrder).map(z => ({ ...z, tune: r(z.tune), track: r(z.track), volume: r(z.volume) }))); }

    // ---- undo ----
    keep() { this.past.push(JSON.stringify(this.zones)); if (this.past.length > 200) this.past.shift(); this.ahead.length = 0; }
    undo() { if (!this.past.length) return false; this.ahead.push(JSON.stringify(this.zones)); this.zones = JSON.parse(this.past.pop()); return true; }
    redo() { if (!this.ahead.length) return false; this.past.push(JSON.stringify(this.zones)); this.zones = JSON.parse(this.ahead.pop()); return true; }
    get changed() { return this.past.length > 0; }

    // ---- what is where ----
    mates(i) { const z = this.zones[i]; return this.zones.map((x, k) => k).filter(k => k === i || ((z.seq || z.rand) && same(this.zones[k], z))); }
    // the zone that a key plays at a loudness, the first of those that take turns; or -1
    at(key, vel) { return this.zones.findIndex(z => z.lo <= key && key <= z.hi && z.vlo <= vel && vel <= z.vhi); }
    free(r, but = []) { return !this.zones.some((z, i) => !but.includes(i) && over(z, r)); }
    // the first key from `from` up (then down) that nothing plays
    freeKey(from = 36) {
        const used = k => this.zones.some(z => z.lo <= k && k <= z.hi);
        for (let k = from; k < 128; k++) if (!used(k)) return k;
        for (let k = from - 1; k >= 0; k--) if (!used(k)) return k;
        return -1;
    }

    addSound(s) { const i = this.sounds.findIndex(x => x.pcm && x.pcm === s.pcm); if (i >= 0) return i; this.sounds.push({ loop: null, from: -1, frames: s.pcm ? s.pcm.length : 0, ...s }); return this.sounds.length - 1; }

    // ---- changes. Each keeps the state before for undo and says whether it did something ----
    // where a sound put on a key at a loudness goes: the key alone, or the louder or softer half of what is there -> { lo, hi, vlo, vhi, root, over (the
    // zone it shares with, or -1) }, or null when that half is too low to be hit
    spot(key, vel = 127) {
        key = clamp(Math.round(key), 0, 127);
        const here = this.zones.map((z, i) => i).filter(i => this.zones[i].lo <= key && key <= this.zones[i].hi);
        if (!here.length) return { lo: key, hi: key, vlo: 0, vhi: 127, root: key, over: -1 };
        const far = z => (vel < z.vlo ? z.vlo - vel : vel > z.vhi ? vel - z.vhi : 0), i = here.reduce((a, b) => (far(this.zones[b]) < far(this.zones[a]) ? b : a)), z = this.zones[i];
        if (z.vhi - z.vlo + 1 < 2 * MIN_VEL) return null;
        const mid = Math.floor((z.vlo + z.vhi + 1) / 2), hard = vel >= mid;
        return { lo: z.lo, hi: z.hi, vlo: hard ? mid : z.vlo, vhi: hard ? z.vhi : mid - 1, root: z.lo === z.hi ? key : z.root, over: i };
    }
    // a sound put there -> its zone, or -1
    place(s, key, vel = 127) {
        const w = this.spot(key, vel);
        if (!w) return -1;
        this.keep();
        const { over: i, ...at } = w;
        if (i >= 0) for (const k of this.mates(i)) { if (at.vlo > this.zones[k].vlo) this.zones[k].vhi = at.vlo - 1; else this.zones[k].vlo = at.vhi + 1; }
        this.zones.push({ s, ...at, tune: 0, track: 1, volume: 0, loop: !!this.sounds[s].loop, seq: null, rand: null });
        return this.zones.length - 1;
    }

    // an edge pulled to a key or a loudness: whoever stands in the way gives way, down to one key (MIN_VEL steps), and no further. Pulled back over
    // loudness, the one that touched it follows, so that no hit falls between two
    stretch(i, edge, to, keep = true) {
        const me = this.mates(i), z = this.zones[me[0]], key = edge === 'lo' || edge === 'hi', least = key ? 1 : MIN_VEL;
        const [a, b] = key ? ['lo', 'hi'] : ['vlo', 'vhi'], up = edge === b;
        to = Math.round(to);
        to = up ? clamp(to, z[a] + least - 1, 127) : clamp(to, 0, z[b] - least + 1);
        if (to === z[edge]) return false;
        const others = this.zones.filter((x, k) => !me.includes(k)), across = x => (key ? x.vlo <= z.vhi && z.vlo <= x.vhi : x.lo <= z.hi && z.lo <= x.hi);
        for (const x of others) {
            if (!across(x)) continue;
            if (up && x[a] > z[b]) to = Math.min(to, x[b] - least);              // it keeps its last key
            if (!up && x[b] < z[a]) to = Math.max(to, x[a] + least);
        }
        if (up ? to <= z[edge] && to < z[a] + least - 1 : to >= z[edge] && to > z[b] - least + 1) return false;
        if (to === z[edge]) return false;
        if (keep) this.keep();
        const inside = x => !key && x.lo >= z.lo && x.hi <= z.hi, was = z[edge];
        for (const x of others) {
            if (!across(x)) continue;
            if (up && x[a] > was && (x[a] <= to || (x[a] === was + 1 && inside(x)))) x[a] = to + 1;
            if (!up && x[b] < was && (x[b] >= to || (x[b] === was - 1 && inside(x)))) x[b] = to - 1;
        }
        for (const k of me) this.zones[k][edge] = to;
        return true;
    }

    // the whole zone to other keys and another loudness, where nothing stands; its own pitch moves with it
    shift(i, keys, vels = 0, keep = true) {
        const me = this.mates(i), z = this.zones[me[0]];
        keys = clamp(Math.round(keys), -z.lo, 127 - z.hi);
        vels = clamp(Math.round(vels), -z.vlo, 127 - z.vhi);
        if (!keys && !vels) return false;
        const r = { lo: z.lo + keys, hi: z.hi + keys, vlo: z.vlo + vels, vhi: z.vhi + vels };
        if (!this.free(r, me)) return false;
        if (keep) this.keep();
        for (const k of me) { const x = this.zones[k]; Object.assign(x, r); x.root = clamp(x.root + keys, 0, 127); }
        return true;
    }

    set(i, what) {
        const all = this.mates(i), z = this.zones[i];
        if (Object.entries(what).every(([k, v]) => z[k] === v)) return false;
        this.keep();
        for (const k of 'root' in what || 'volume' in what || 'loop' in what || 'tune' in what ? [i] : all) Object.assign(this.zones[k], what);
        return true;
    }
    // off the keys; its sound stays. A softer or louder one on the very same keys takes over its loudness
    remove(i) {
        this.keep();
        const z = this.zones[i], rest = this.mates(i).filter(k => k !== i), next = rest.length ? null : ['vhi', 'vlo'].map(e => this.zones.find(x => x !== z && x.lo === z.lo && x.hi === z.hi && (e === 'vhi' ? x.vhi === z.vlo - 1 : x.vlo === z.vhi + 1))).find(Boolean);
        if (next) { const low = next.vhi < z.vlo; for (const k of this.mates(this.zones.indexOf(next))) { if (low) this.zones[k].vhi = z.vhi; else this.zones[k].vlo = z.vlo; } }
        if (z.seq) rest.forEach((k, n) => { this.zones[k].seq = rest.length > 1 ? [n + 1, rest.length] : null; });
        if (z.rand && rest.length < 2) rest.forEach(k => { this.zones[k].rand = null; });
        this.zones.splice(i, 1);
        return true;
    }
    // every sound on a key of its own, or by the notes in their names
    arrange(byNames, from = 36) {
        const used = this.sounds.map((s, i) => i), notes = used.map(i => noteInName(this.sounds[i].name));
        if (byNames && !notes.every(n => n !== null && n >= 0 && n <= 127)) return false;
        this.keep();
        const zone = (s, lo, hi, root) => ({ s, lo, hi, vlo: 0, vhi: 127, root, tune: 0, track: 1, volume: 0, loop: !!this.sounds[s].loop, seq: null, rand: null });
        if (!byNames) { this.zones = used.slice(0, 128 - from).map((s, i) => zone(s, from + i, from + i, from + i)); return true; }
        const roots = [...new Set(notes)].sort((a, b) => a - b);
        this.zones = [];
        roots.forEach((r, i) => {
            const lo = i ? Math.floor((roots[i - 1] + r) / 2) + 1 : 0, hi = i < roots.length - 1 ? Math.floor((r + roots[i + 1]) / 2) : 127, g = used.filter(k => notes[k] === r);
            g.forEach((s, k) => this.zones.push({ ...zone(s, lo, hi, r), vlo: Math.floor(128 * k / g.length), vhi: Math.floor(128 * (k + 1) / g.length) - 1 }));
        });
        return true;
    }

    // ---- to a pack and back ----
    get missing() { return [...new Set(this.zones.map(z => z.s))].filter(s => !this.sounds[s].pcm); }        // sounds still on the Digitone
    get bytes() { return [...new Set(this.zones.map(z => z.s))].reduce((a, s) => a + Math.ceil(2 * (this.sounds[s].frames + 1) / 512) * 512, 0); }
    pack(name = this.name) {
        if (!this.zones.length) throw new PackError('There is no sound on any key yet.');
        const audio = new Map(this.sounds.map((s, i) => [String(i), s.pcm && { pcm: s.pcm, hz: s.hz, smpl: null }]).filter(([, a]) => a));
        const zones = [...this.zones].sort(inOrder).map(z => {              // so the same zones always make the same pack
            const l = this.sounds[z.s].loop;
            return { sample: String(z.s), lo: z.lo, hi: z.hi, vlo: z.vlo, vhi: z.vhi, root: z.root, tune: z.tune, track: z.track, volume: z.volume, offset: 0, end: null,
                loopMode: z.loop ? 'loop_continuous' : 'no_loop', loopStart: z.loop && l ? l[0] : null, loopEnd: z.loop && l ? l[1] : null, seq: z.seq, rand: z.rand };
        });
        const p = buildPack(name, zones, audio, { about: z => { const s = this.sounds[Number(z.sample)]; return { name: s.name, hz: s.hz }; } });
        if (p.notes.missing.length) throw new PackError('Some of its sounds are not here yet.');
        return p;
    }
}

const shortName = n => n.replace(/^.*\//, '').replace(/\.[^.]*$/, '');

// a pack made from files (packfiles.js, a draft with its pack) -> an Edit. A sound is what a zone plays of its file: a pack may cut several from one,
// each with an offset, an end or a loop of its own
export function editOfDraft(d, name) {
    const e = new Edit(name || d.title), at = new Map(), names = new Map();
    for (const z of d.pack.zones) {
        if (!at.has(z.block)) {
            const f = d.pack.blocks[z.block], a = d.audio.get(z.sample), whole = !z.loop && f.length === (a.pcm || a.mono).length, n = (names.get(z.sample) || 0) + 1, own = whole && a.smpl && a.smpl.loop;
            names.set(z.sample, n);
            at.set(z.block, e.sounds.length);
            e.sounds.push({ name: shortName(z.sample) + (n > 1 ? ` ${n}` : ''), pcm: z.loop ? f.slice(0, -1) : f, hz: z.hz, frames: f.length - (z.loop ? 1 : 0), from: -1,
                loop: z.loop ? [z.loopAt, z.frames - 2] : own && own[1] < f.length && own[0] < own[1] ? [...own] : null });
        }
        e.zones.push({ s: at.get(z.block), lo: z.lo, hi: z.hi, vlo: z.vlo, vhi: z.vhi, root: z.root, tune: Number.isFinite(z.tune) ? z.tune : 0, track: z.track, volume: Number.isFinite(z.volume) ? z.volume : 0, loop: !!z.loop, seq: z.seq, rand: z.rand });
    }
    return e;
}

// a pack from before its names were kept: the sample rate its files most likely had, the one with which its sounds lie in tune on a key of
// their own. (Its sound stays the same with any: the rate and the root only share out what a zone's speed is)
const RATES = [48000, 44100, 96000, 88200, 32000, 24000, 22050, 16000, 11025, 8000];
function likelyRate(zones) {
    const cost = hz => zones.reduce((a, z) => {
        if (!z.track) return a;
        const r = 60 - 12 * Math.log2(z.rate * 48000 / hz) / z.track;
        return a + Math.min(1, 5 * Math.abs(r - Math.round(r))) + Math.min(12, Math.max(0, z.lo - r, r - z.hi));
    }, 0);
    return RATES.reduce((a, b) => (cost(b) < cost(a) - 1e-6 ? b : a));
}

// the zones of one on the Digitone (msmsfz.js, readPack) -> an Edit whose sounds have still to be fetched: sound k's frames begin at
// sounds[k].from (bytes) and are sounds[k].take long. about: what the pack says of its sounds (readAbout), or null
export function editOfZones(zones, name, about = null) {
    const e = new Edit(name), at = new Map(), likely = about ? 0 : likelyRate(zones);
    zones.forEach((z, i) => {
        const key = `${z.at}/${z.frames}/${z.loop ? z.loopAt : ''}`, a = about && about[i], semis = hz => 12 * Math.log2(z.rate * 48000 / hz), hz = a ? a.hz : likely;
        const root = a ? a.root : z.track ? clamp(Math.round(60 - semis(hz) / z.track), 0, 127) : clamp(Math.round((z.lo + z.hi) / 2), 0, 127);
        if (!at.has(key)) {
            at.set(key, e.sounds.length);
            e.sounds.push({ name: a ? a.name : z.lo === z.hi ? `SOUND ${e.sounds.length + 1}` : `${keyName(root)}${z.vhi - z.vlo < 100 ? (z.vlo + z.vhi) / 2 < 64 ? ' SOFT' : ' HARD' : ''}${z.seq ? ` ${z.seq[0]}` : ''}`, pcm: null, hz, frames: z.frames - (z.loop ? 1 : 0), take: z.frames, from: z.at,
                loop: z.loop ? [z.loopAt, z.frames - 2] : null });
        }
        e.zones.push({ s: at.get(key), lo: z.lo, hi: z.hi, vlo: z.vlo, vhi: z.vhi, root, tune: Math.round(1e4 * 100 * (semis(hz) - (60 - root) * z.track)) / 1e4, track: z.track,
            volume: z.gain > 0 ? 20 * Math.log10(z.gain) : -96, loop: z.loop, seq: z.seq, rand: z.rand ? z.rand.map(x => x / 255) : null });
    });
    return e;
}
// a fetched sound's frames, the copy behind a loop left off
export const soundFrames = (s, frames) => (s.loop && frames.length === s.take ? frames.slice(0, s.take - 1) : frames);
