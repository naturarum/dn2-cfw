// SPDX-License-Identifier: GPL-2.0-or-later
// msmsfz.js - multi-sample packs for the MULTI machine (dn2-cfw notes/MSM1, sections 1 and 5), with no DOM in it: an SFZ
// file read into regions, regions or plain files turned into zones, and zones with their sound packed into the extent
// the Digitone keeps (tools/dspsplice/src/msm/msm_eng.h has every field). The page (msmlibrary.js), the stand-in
// (msmfake.js) and the Node tests use it.
//
// What is read of SFZ is the Tonverk's subset and a little more; every opcode met and not used is counted, so the page
// can say what it left out before anything is sent.

export const MAGIC = 0x314D5744;            // 'DWM1'
export const HEAD_BYTES = 64, ZONE_BYTES = 32, MAX_ZONES = 512, SCAN = 64, SECTOR = 512;
export const RATE_MAX = 65536, GAIN_MAX = 16, TRACK_MAX = 16;      // the Digitone's own limits for a zone (msm_eng.h)
export const DRUM_KEY = 36;                 // C2: where files without a note in their names start

export class PackError extends Error {
    constructor(message, code = 'pack') {
        super(message);
        this.code = code;
    }
}

// ---- notes ----

const PC = { c: 0, d: 2, e: 4, f: 5, g: 7, a: 9, b: 11 };

// "60", "c4", "F#3", "eb2" -> a MIDI note (C4 = 60), or null
export function noteOf(text) {
    const t = String(text).trim();
    if (/^-?\d+$/.test(t))
        return Number(t);
    const m = /^([a-gA-G])([#b]?)(-?\d+)$/.exec(t);
    if (!m)
        return null;
    return 12 * (Number(m[3]) + 1) + PC[m[1].toLowerCase()] + (m[2] === '#' ? 1 : m[2] === 'b' ? -1 : 0);
}

const NAMES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'];
export const noteName = n => `${NAMES[((n % 12) + 12) % 12]}${Math.floor(n / 12) - 1}`;
// a key as the Digitone's screens name it: C5 is 60, which SFZ and most packs call C4
export const keyName = n => `${NAMES[n % 12]}${Math.floor(n / 12)}`;

// a note written in a file's name ("Piano C3.wav", "kick_F#1", "A-1"): the last one that stands by itself, or null
export function noteInName(fileName) {
    const base = String(fileName).replace(/^.*[\\/]/, '').replace(/\.[^.]*$/, '');
    const re = /(?:^|[^A-Za-z0-9#])([A-Ga-g])([#b]?)(-?\d)(?![0-9A-Za-z#])/g;
    let m, last = null;
    while ((m = re.exec(base)))
        last = noteOf(m[1] + m[2] + m[3]);
    return last;
}

// ---- SFZ text ----

const USED = new Set(['sample', 'lokey', 'hikey', 'key', 'pitch_keycenter', 'lovel', 'hivel', 'tune', 'transpose',
    'pitch_keytrack', 'volume', 'offset', 'end', 'loop_mode', 'loopmode', 'loop_start', 'loopstart', 'loop_end', 'loopend',
    'seq_length', 'seq_position', 'lorand', 'hirand', 'trigger', 'sw_last', 'sw_default', 'sw_lokey', 'sw_hikey']);
const CONTROL = new Set(['default_path', 'note_offset', 'octave_offset']);
const CONTROL_QUIET = /^(hint_|label_cc|set_cc|label_key|set_hdcc)/;

// text -> { regions: [{ opcode: value }], control: {}, unused: Map(opcode -> times met), notes: [text], headers: Map }
// includes: name -> text of a file an #include may name (looked up by its path's end, case ignored)
export function parseSfz(text, includes = {}) {
    const unused = new Map(), notes = [], headers = new Map(), defines = [];
    const count = (m, k) => m.set(k, (m.get(k) || 0) + 1);
    const findInclude = path => {
        const want = path.replace(/\\/g, '/').toLowerCase();
        for (const [name, body] of Object.entries(includes)) {
            const have = name.replace(/\\/g, '/').toLowerCase();
            if (have === want || have.endsWith('/' + want) || want.endsWith('/' + have) || have.split('/').pop() === want.split('/').pop())
                return body;
        }
        return null;
    };
    // comments out, #include in, #define applied, in the order of the text
    const flat = (src, depth) => {
        let out = '';
        for (let line of String(src).replace(/\r\n?/g, '\n').replace(/\/\*[\s\S]*?\*\//g, ' ').split('\n')) {
            const cut = line.indexOf('//');
            if (cut >= 0) line = line.slice(0, cut);
            let m = /^\s*#include\s+"([^"]+)"/.exec(line);
            if (m) {
                const body = depth < 8 ? findInclude(m[1]) : null;
                if (body === null) notes.push(`#include "${m[1]}": that file is not among the pack's files.`);
                else out += flat(body, depth + 1);
                continue;
            }
            m = /^\s*#define\s+(\$[A-Za-z0-9_]+)\s+(\S+)/.exec(line);
            if (m) {
                defines.push([m[1], m[2]]);
                defines.sort((a, b) => b[0].length - a[0].length);
                continue;
            }
            for (const [k, v] of defines)
                line = line.split(k).join(v);
            out += line + '\n';
        }
        return out;
    };
    const src = flat(text, 0);
    // headers and opcodes: a value runs to the next opcode, header or line end (so a file name may hold spaces)
    const re = /<([a-zA-Z_]+)>|([A-Za-z_][A-Za-z0-9_]*)=/g;
    const tokens = [];
    let m;
    while ((m = re.exec(src)))
        tokens.push({ at: m.index, end: re.lastIndex, header: m[1], op: m[2] });
    const levels = { global: {}, master: {}, group: {} }, control = {}, regions = [];
    let where = null, region = null;
    // "key" stands for lokey, hikey and pitch_keycenter where it is written, so a region's key outweighs its group's
    // pitch_keycenter, and a lokey written after it outweighs it in turn
    const put = (to, op, value) => {
        to[op] = value;
        if (op === 'key') { to.lokey = value; to.hikey = value; to.pitch_keycenter = value; }
    };
    for (let i = 0; i < tokens.length; i++) {
        const t = tokens[i];
        if (t.header) {
            where = t.header.toLowerCase();
            count(headers, where);
            if (where === 'global') { levels.global = {}; levels.master = {}; levels.group = {}; }
            else if (where === 'master') { levels.master = {}; levels.group = {}; }
            else if (where === 'group') levels.group = {};
            else if (where === 'region') { region = { ...levels.global, ...levels.master, ...levels.group }; regions.push(region); }
            continue;
        }
        const stop = i + 1 < tokens.length ? tokens[i + 1].at : src.length;
        let value = src.slice(t.end, stop);
        const nl = value.indexOf('\n');
        if (nl >= 0) value = value.slice(0, nl);
        value = value.trim();
        const op = t.op.toLowerCase();
        if (where === 'control') {
            if (CONTROL.has(op)) control[op] = value;
            else if (!CONTROL_QUIET.test(op)) count(unused, op);
        } else if (where === 'region') {
            put(region, op, value);
        } else if (where === 'global' || where === 'master' || where === 'group') {
            put(levels[where], op, value);
        } else if (where !== null) {
            count(unused, `<${where}> ${op}`);
        }
    }
    for (const r of regions)
        for (const op of Object.keys(r))
            if (!USED.has(op)) count(unused, op);
    for (const hname of ['effect', 'midi', 'sample'])
        if (headers.has(hname)) notes.push(`<${hname}> sections are not read.`);
    return { regions, control, unused, notes, headers };
}

const num = (v, d) => { const x = Number(v); return v === undefined || v === '' || Number.isNaN(x) ? d : x; };
const clamp = (x, a, b) => Math.max(a, Math.min(b, x));

// parseSfz's result -> { zones: [zone], skipped: [{ why, sample }], byRoot }
// a zone: { sample (the path as the SFZ names it, default_path applied), lo, hi, vlo, vhi, root (a note, or 'sample'),
//           tune (cents, transpose in it), track (1 = a semitone a key), volume (dB), offset, end (or null), loopMode,
//           loopStart, loopEnd (or null), seq: [place, length] or null, rand: [from, to] or null }
export function zonesOfSfz(parsed) {
    const { regions, control } = parsed;
    const shift = num(control.note_offset, 0) + 12 * num(control.octave_offset, 0);
    const base = (control.default_path || '').replace(/\\/g, '/');
    const zones = [], skipped = [];
    let anyRange = false;
    for (const r of regions) {
        const sample = r.sample;
        const skip = why => skipped.push({ why, sample: sample || '' });
        if (!sample) { skip('no sample named'); continue; }
        if (sample.startsWith('*')) { skip('a generator, not a file'); continue; }
        const trig = (r.trigger || 'attack').toLowerCase();
        if (trig !== 'attack') { skip(`plays on "${trig}", which the Digitone does not do`); continue; }
        if (r.sw_last !== undefined && noteOf(r.sw_last) !== noteOf(r.sw_default === undefined ? r.sw_last + 'x' : r.sw_default)) {
            skip('needs a keyswitch');
            continue;
        }
        let lo = r.lokey !== undefined ? noteOf(r.lokey) : null, hi = r.hikey !== undefined ? noteOf(r.hikey) : null;
        let root = r.pitch_keycenter !== undefined ? (String(r.pitch_keycenter).toLowerCase() === 'sample' ? 'sample' : noteOf(r.pitch_keycenter)) : null;
        if (r.lokey !== undefined || r.hikey !== undefined) anyRange = true;
        if ((r.lokey !== undefined && lo === null) || (r.hikey !== undefined && hi === null) || (r.pitch_keycenter !== undefined && root === null)) {
            skip('a key that is not a note');
            continue;
        }
        if (root === null) root = 60;
        if (root !== 'sample') root += shift;
        lo = lo === null ? 0 : lo + shift;
        hi = hi === null ? 127 : hi + shift;
        if (lo < 0 && hi < 0) { skip('no key (lokey and hikey of -1)'); continue; }
        lo = clamp(lo, 0, 127);
        hi = clamp(hi, 0, 127);
        if (hi < lo) { skip('its high key is below its low key'); continue; }
        const vlo = clamp(Math.round(num(r.lovel, 0)), 0, 127), vhi = clamp(Math.round(num(r.hivel, 127)), 0, 127);
        if (vhi < vlo) { skip('its high velocity is below its low velocity'); continue; }
        const end = r.end === undefined ? null : Math.round(num(r.end, 0));
        if (end !== null && end <= 0) { skip('end at 0: it is switched off'); continue; }
        const ls = r.loop_start !== undefined ? r.loop_start : r.loopstart, le = r.loop_end !== undefined ? r.loop_end : r.loopend;
        const lm = (r.loop_mode !== undefined ? r.loop_mode : r.loopmode !== undefined ? r.loopmode : '').toLowerCase();
        const seqLen = Math.round(num(r.seq_length, 1)), seqPos = Math.round(num(r.seq_position, 1));
        const rnd = r.lorand !== undefined || r.hirand !== undefined ? [clamp(num(r.lorand, 0), 0, 1), clamp(num(r.hirand, 1), 0, 1)] : null;
        zones.push({
            sample: (base && !/^([a-zA-Z]:)?[\\/]/.test(sample) ? base.replace(/\/?$/, '/') : '') + sample.replace(/\\/g, '/'),
            lo, hi, vlo, vhi, root,
            tune: num(r.tune, 0) + 100 * num(r.transpose, 0), track: num(r.pitch_keytrack, 100) / 100, volume: num(r.volume, 0),
            offset: Math.max(0, Math.round(num(r.offset, 0))), end,
            loopMode: lm, loopStart: ls === undefined ? null : Math.max(0, Math.round(num(ls, 0))),
            loopEnd: le === undefined ? null : Math.round(num(le, 0)),
            seq: seqLen > 1 ? [clamp(seqPos, 1, 255), clamp(seqLen, 2, 255)] : null,
            rand: rnd && rnd[1] > rnd[0] ? rnd : null,
        });
    }
    if (!anyRange && zones.length)
        rangesByRoot(zones);
    return { zones, skipped, byRoot: !anyRange && zones.length > 0 };
}

// zones with roots and no ranges: each root takes the keys nearest to it (as the Tonverk plays such a pack)
export function rangesByRoot(zones) {
    const roots = [...new Set(zones.map(z => (z.root === 'sample' ? 60 : z.root)))].sort((a, b) => a - b);
    const range = new Map();
    roots.forEach((r, i) => {
        const lo = i === 0 ? 0 : Math.floor((roots[i - 1] + r) / 2) + 1;
        const hi = i === roots.length - 1 ? 127 : Math.floor((r + roots[i + 1]) / 2);
        range.set(r, [clamp(lo, 0, 127), clamp(hi, 0, 127)]);
    });
    for (const z of zones)
        [z.lo, z.hi] = range.get(z.root === 'sample' ? 60 : z.root);
    return zones;
}

const plainZone = (sample, lo, hi, root) => ({ sample, lo, hi, vlo: 0, vhi: 127, root, tune: 0, track: 1, volume: 0, offset: 0, end: null, loopMode: '',
    loopStart: null, loopEnd: null, seq: null, rand: null });

// files without an SFZ: their names -> zones naming each file as its sample. Every name with a note in it: the notes are the
// roots and each takes the keys nearest to it (zonesOfRoots). Otherwise, or with `each`, a key each from C2 up, in the order
// given (a drum kit)
export function zonesOfNames(names, each = false) {
    const notes = names.map(noteInName);
    if (!each && names.length > 0 && notes.every(n => n !== null && n >= 0 && n <= 127))
        return { ...zonesOfRoots(names, notes), pitched: true, dropped: 0 };
    const room = 128 - DRUM_KEY;
    return { zones: names.slice(0, room).map((name, i) => plainZone(name, DRUM_KEY + i, DRUM_KEY + i, DRUM_KEY + i)), pitched: false, dropped: Math.max(0, names.length - room) };
}

// files and their root notes -> zones, each root with the keys nearest to it. Several files of one note: velocity layers, soft to loud
// in the order given; or, when their names count takes ("rr1", "round 2"), a round robin. -> { zones, layers: '', 'velocity', 'round' }
export function zonesOfRoots(names, roots) {
    const zones = names.map((name, i) => plainZone(name, 0, 127, roots[i])), at = new Map();
    zones.forEach(z => { if (at.has(z.root)) at.get(z.root).push(z); else at.set(z.root, [z]); });
    const some = [...at.values()].filter(g => g.length > 1), round = some.length > 0 && some.flat().every(z => /(^|[^a-z])(rr|round)[ _-]?\d+/i.test(z.sample.replace(/^.*\//, '')));
    for (const g of some)
        g.forEach((z, i) => {
            if (round) z.seq = [i + 1, g.length];
            else { z.vlo = Math.floor(128 * i / g.length); z.vhi = Math.floor(128 * (i + 1) / g.length) - 1; }
        });
    rangesByRoot(zones);
    return { zones, layers: !some.length ? '' : round ? 'round' : 'velocity' };
}

// the file a zone's sample names, among the pack's files: the same path's end, else the same file name; case ignored
export function findFile(sample, names) {
    const want = sample.replace(/\\/g, '/').toLowerCase().replace(/^\.\//, '');
    const norm = names.map(n => n.replace(/\\/g, '/').toLowerCase());
    let i = norm.findIndex(n => n === want || n.endsWith('/' + want));
    if (i < 0) i = norm.findIndex(n => want.endsWith('/' + n));
    if (i < 0) i = norm.findIndex(n => n.split('/').pop() === want.split('/').pop());
    return i < 0 ? null : names[i];
}

// ---- a WAV file's own loop and root (its 'smpl' chunk) ----

export function wavSmpl(bytes) {
    const b = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes);
    if (b.length < 12 || String.fromCharCode(...b.subarray(0, 4)) !== 'RIFF')
        return null;
    const v = new DataView(b.buffer, b.byteOffset, b.byteLength);
    for (let at = 12; at + 8 <= b.length;) {
        const id = String.fromCharCode(...b.subarray(at, at + 4)), n = v.getUint32(at + 4, true);
        if (id === 'smpl' && at + 8 + 36 <= b.length) {
            const root = v.getUint32(at + 8 + 12, true), loops = v.getUint32(at + 8 + 28, true);
            const out = { root: root <= 127 ? root : null, loop: null };
            if (loops >= 1 && at + 8 + 36 + 24 <= b.length)
                out.loop = [v.getUint32(at + 8 + 36 + 8, true), v.getUint32(at + 8 + 36 + 12, true)];
            return out;
        }
        at += 8 + n + (n & 1);
    }
    return null;
}

// ---- the pack ----

const f32 = x => { const v = new DataView(new ArrayBuffer(4)); v.setFloat32(0, x, true); return v.getUint32(0, true); };

function quantise(mono, a, z) {
    const out = new Int16Array(z - a);
    let clipped = 0;
    for (let i = a; i < z; i++) {
        const x = mono[i] * 32767;
        let s = x < 0 ? -Math.floor(-x + 0.5) : Math.floor(x + 0.5);
        if (s > 32767) { s = 32767; clipped++; } else if (s < -32768) { s = -32768; clipped++; }
        out[i - a] = s;
    }
    return { out, clipped };
}

// zones and their sound -> the extent.
// zones: zonesOfSfz's or zonesOfNames's; audio: Map(sample -> { mono: Float32Array (full scale 1) or pcm: Int16Array, hz, smpl? }) for
// every zone kept (a zone whose sample is not in it is left out and reported).
// opt.about: zone -> { name, hz } of its sound, to be kept in the pack for a later change of it (packedit.js): a block of text between the zones
// and the sounds, its place and length in the header's words 8 and 9, which the Digitone does not read (without it they are 0)
// -> { bytes: Uint8Array (whole sectors), words: Int16Array over the same bytes, sum, zones: [zone as packed], name,
//      notes: { missing: [sample], clipped, shared (zones that share another's sound), seconds, loops } }
export function buildPack(name, zones, audio, opt = {}) {
    const kept = [], missing = new Set();
    let clipped = 0, shared = 0, loops = 0, seconds = 0;
    const blocks = [], blockOf = new Map();
    for (const z of zones) {
        const a = audio.get(z.sample);
        if (!a) { missing.add(z.sample); continue; }
        if (!(a.hz >= 1000 && a.hz <= 192000))
            throw new PackError(`${z.sample}: a sample rate of ${a.hz} Hz is not one the Digitone plays (1,000 to 192,000 Hz).`);
        const n = (a.pcm || a.mono).length, smpl = a.smpl || null;
        let from = Math.min(z.offset, Math.max(0, n - 2));
        let to = z.end === null ? n : Math.min(n, z.end + 1);          // SFZ's end is the last frame played
        let mode = z.loopMode, ls = z.loopStart, le = z.loopEnd;
        if (ls === null && le === null && smpl && smpl.loop && mode !== 'no_loop' && mode !== 'one_shot')
            [ls, le] = smpl.loop;
        if (!mode)
            mode = ls !== null || le !== null ? 'loop_continuous' : 'no_loop';
        let loop = mode === 'loop_continuous' || mode === 'loop_sustain';
        let loopAt = 0, tail = null;
        if (loop) {
            ls = clamp(ls === null ? from : ls, from, to - 1);
            le = clamp(le === null ? to - 1 : le, 0, to - 1);
            if (le <= ls) loop = false;
            else { to = le + 1; loopAt = ls - from; tail = ls; }
        }
        if (to - from < 2) { missing.add(`${z.sample} (nothing left to play)`); continue; }
        const root = z.root === 'sample' ? (smpl && smpl.root !== null ? smpl.root : 60) : z.root;
        const key = `${z.sample}|${from}|${to}|${loop ? tail : ''}`;
        let bi = blockOf.get(key);
        if (bi === undefined) {
            const q = a.pcm ? { out: a.pcm.slice(from, to), clipped: 0 } : quantise(a.mono, from, to);     // pcm: 16-bit already (packfiles.js)
            clipped += q.clipped;
            let frames = q.out;
            if (loop) {                                 // the loop's first frame once more: what the last one is read with
                frames = new Int16Array(q.out.length + 1);
                frames.set(q.out);
                frames[q.out.length] = q.out[tail - from];
            }
            bi = blocks.length;
            blocks.push(frames);
            blockOf.set(key, bi);
            seconds += frames.length / a.hz;
        } else {
            shared++;
        }
        if (loop) loops++;
        const none = x => (Math.abs(x) < 1e-6 ? 0 : x);         // so little is nothing: a float with fewer digits than others is refused
        const track = Number.isFinite(z.track) ? none(clamp(z.track, -TRACK_MAX, TRACK_MAX)) : 1;
        const rate = (a.hz / 48000) * Math.pow(2, ((60 - root) * track + (Number.isFinite(z.tune) ? z.tune : 0) / 100) / 12);
        if (!(rate >= 1 / 65536 && rate <= RATE_MAX))
            throw new PackError(`${z.sample}: its root note and tuning put its pitch out of the Digitone's range.`);
        kept.push({ ...z, root, loop, loopAt, block: bi, frames: blocks[bi].length, hz: a.hz, track, rate,
                    gain: none(clamp(Number.isFinite(z.volume) ? Math.pow(10, z.volume / 20) : 1, 0, 8)) });
    }
    if (!kept.length)
        throw new PackError(missing.size ? 'None of the sound files this pack names are among the files given.' : 'This pack has no zones to play.');
    if (kept.length > MAX_ZONES)
        throw new PackError(`This pack has ${kept.length} zones; a multi-sample holds ${MAX_ZONES}.`);
    kept.sort((p, q) => p.lo - q.lo || p.vlo - q.vlo || (p.seq ? p.seq[0] : 0) - (q.seq ? q.seq[0] : 0));
    // the Digitone tries at most SCAN zones for a key, from the first that holds it
    for (let k = 0; k < 128; k++) {
        const first = kept.findIndex(z => z.lo <= k && k <= z.hi);
        if (first < 0) continue;
        let last = first;
        kept.forEach((z, i) => { if (z.lo <= k && k <= z.hi) last = i; });
        if (last - first >= SCAN)
            throw new PackError(`Key ${keyName(k)} has zones too far apart in this pack (more than ${SCAN} between the first and the last).`);
    }
    const told = opt.about ? new TextEncoder().encode(JSON.stringify(aboutOf(kept, opt.about))) : null;
    const table = HEAD_BYTES + ZONE_BYTES * kept.length, data0 = Math.ceil((table + (told ? told.length : 0)) / SECTOR) * SECTOR;
    const at = [];
    let total = data0;
    for (const f of blocks) {
        at.push(total);
        total += Math.ceil(f.length * 2 / SECTOR) * SECTOR;
    }
    if (total > 0x19000000 - 0x10000)
        throw new PackError('This pack is larger than the Digitone\'s whole sample memory.');
    const bytes = new Uint8Array(total), v = new DataView(bytes.buffer);
    v.setUint32(0, MAGIC, true);
    v.setUint32(8, kept.length, true);
    v.setUint32(12, total, true);
    const nm = String(name || 'MULTI').toUpperCase().replace(/[^A-Z0-9 +\-_#]/g, '').slice(0, 16);
    for (let i = 0; i < nm.length; i++) bytes[16 + i] = nm.charCodeAt(i);
    if (told) { v.setUint32(32, table, true); v.setUint32(36, told.length, true); bytes.set(told, table); }
    kept.forEach((z, i) => {
        const o = HEAD_BYTES + ZONE_BYTES * i;
        bytes[o] = z.lo;
        bytes[o + 1] = z.hi | (z.loop ? 0x80 : 0);
        bytes[o + 2] = z.vlo;
        bytes[o + 3] = z.vhi;
        v.setUint32(o + 4, at[z.block], true);
        v.setUint32(o + 8, z.frames, true);
        v.setUint32(o + 12, f32(z.rate), true);
        if (z.seq) { bytes[o + 16] = z.seq[0]; bytes[o + 17] = z.seq[1]; }
        if (z.rand) { bytes[o + 18] = Math.round(z.rand[0] * 255); bytes[o + 19] = Math.round(z.rand[1] * 255); }
        v.setUint32(o + 20, f32(z.gain), true);
        v.setUint32(o + 24, z.loop ? z.loopAt : 0, true);
        v.setUint32(o + 28, f32(z.track), true);
        z.at = at[z.block];
    });
    // the words as the page sends them: each 16-bit word of the extent, low byte first on the Digitone and in every machine a
    // browser runs on, so they are the bytes themselves and not a second copy of a large pack
    const words = new Int16Array(bytes.buffer);
    if (new Uint8Array(Uint16Array.of(1).buffer)[0] !== 1)
        throw new PackError('This computer keeps its numbers in an order the page does not know.');
    blocks.forEach((f, i) => words.set(f, at[i] / 2));
    if (!readPack(bytes))                   // the Digitone would send it back only after all of it has been sent
        throw new PackError('This pack could not be put together: a zone in it makes no sense.');
    let sum = 0;
    for (let i = 0; i < words.length; i++)
        sum = (sum + (words[i] & 0xffff)) >>> 0;
    return { name: nm, bytes, words, sum, zones: kept, blocks,
             notes: { missing: [...missing], clipped, shared, loops, seconds } };
}

// what a pack says of its sounds: { v: 1, s: [[name, hz]], z: [[sound, root] for each zone, in the table's order] }
function aboutOf(zones, about) {
    const s = [], at = new Map(), z = zones.map(x => {
        const a = about(x), k = `${a.name}/${a.hz}/${x.block}`;
        if (!at.has(k)) { at.set(k, s.length); s.push([a.name, a.hz]); }
        return [at.get(k), x.root];
    });
    return { v: 1, s, z };
}
// where that text lies -> [byte, bytes], or null; `bytes`: the pack's first 64
export function aboutPlace(bytes) {
    const v = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength), nz = v.getUint32(8, true), at = v.getUint32(32, true), n = v.getUint32(36, true);
    return n && n < 200000 && at === HEAD_BYTES + ZONE_BYTES * nz ? [at, n] : null;
}
// the text -> [{ name, hz, root }] for each zone, or null when it does not fit the zones
export function readAbout(text, zones) {
    try {
        const a = JSON.parse(new TextDecoder().decode(text));
        if (a.v !== 1 || a.z.length !== zones) return null;
        const out = a.z.map(([s, root]) => ({ name: String(a.s[s][0]).slice(0, 40), hz: Number(a.s[s][1]), root: Number(root) }));
        return out.every(x => x.hz >= 1000 && x.hz <= 192000 && x.root >= 0 && x.root <= 127) ? out : null;
    } catch (e) {
        return null;
    }
}

// an extent's header and zones read back (the stand-in and the tests): -> { zones: [{ lo, hi, vlo, vhi, loop, at, frames,
// rate, seq, rand, gain, loopAt, track }], bytes, name } or null when it makes no sense (the unit's own rule).
// headOnly: `bytes` ends behind the zones' table
export function readPack(bytes, headOnly = false) {
    const b = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes);
    if (b.length < HEAD_BYTES + ZONE_BYTES)
        return null;
    const v = new DataView(b.buffer, b.byteOffset, b.byteLength), nz = v.getUint32(8, true), top = v.getUint32(12, true);
    if (v.getUint32(0, true) !== MAGIC || nz < 1 || nz > MAX_ZONES || HEAD_BYTES + ZONE_BYTES * nz > b.length || (top > b.length && !headOnly))
        return null;
    const zones = [];
    let low = 0;
    for (let i = 0; i < nz; i++) {
        const o = HEAD_BYTES + ZONE_BYTES * i, lo = b[o], hi = b[o + 1] & 0x7F, at = v.getUint32(o + 4, true), frames = v.getUint32(o + 8, true);
        if (lo > 127 || lo < low || hi < lo || b[o + 2] > b[o + 3] || b[o + 3] > 127 || (at & 3) || at < HEAD_BYTES + ZONE_BYTES * nz
            || at > top || frames < 2 || frames > (top - at) >> 1)
            return null;
        const rate = v.getFloat32(o + 12, true), gain = v.getFloat32(o + 20, true), track = v.getFloat32(o + 28, true);
        if (!(rate >= 1.1754944e-38 && rate <= RATE_MAX) || !(gain === 0 || (gain >= 1.1754944e-38 && gain <= GAIN_MAX))
            || !(track === 0 || (Math.abs(track) >= 1.1754944e-38 && Math.abs(track) <= TRACK_MAX)))
            return null;
        low = lo;
        zones.push({ lo, hi, vlo: b[o + 2], vhi: b[o + 3], loop: !!(b[o + 1] & 0x80), at, frames, rate: v.getFloat32(o + 12, true),
                     seq: b[o + 17] > 1 ? [b[o + 16], b[o + 17]] : null, rand: b[o + 18] | b[o + 19] ? [b[o + 18], b[o + 19]] : null,
                     gain: v.getFloat32(o + 20, true), loopAt: v.getUint32(o + 24, true), track: v.getFloat32(o + 28, true) });
    }
    let name = '';
    for (let i = 16; i < 32 && b[i]; i++) name += String.fromCharCode(b[i]);
    return { zones, bytes: top, name };
}

// the Digitone's own choice of a zone (store.c, msm_pick), for the stand-in, the tests and the page's audition:
// zones as readPack gives them; count: the key's round-robin counter; rnd: 0..254. -> the zone's index, or -1
export function pickZone(zones, key, vel, count = 0, rnd = 0) {
    let first = -1;
    let i = zones.findIndex(z => z.lo <= key && key <= z.hi);
    if (i < 0) return -1;
    for (let n = 0; i < zones.length && n < SCAN; i++, n++) {
        const z = zones[i];
        if (z.lo > key) break;
        if (z.hi < key || z.vlo > vel || z.vhi < vel) continue;
        if (first < 0) first = i;
        if (z.seq && count % z.seq[1] + 1 !== z.seq[0]) continue;
        if (z.rand && !(z.rand[0] <= rnd && rnd < z.rand[1])) continue;
        return i;
    }
    return first;
}
