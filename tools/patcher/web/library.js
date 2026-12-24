// SPDX-License-Identifier: GPL-2.0-or-later
// library.js - the sample library page (dn2-cfw notes/SMP10 6): the Digitone's 64 slots as it holds them, files
// added by dropping or picking them (anything the browser decodes, mixed to mono 16-bit at the file's own rate),
// replace, rename, reorder, remove, the room left and room made by moving samples, a queue that runs one change at a
// time with progress and Cancel, and the unit's own situation (loading, held, failed slots). Over Web MIDI SysEx
// (smplib.js, version 8); with ?demo a stand-in in the page (fakeunit.js) answers instead (&fault=held, old, lose, drive,
// sum, failed, busy, full or boot gives it one of the Digitone's troubles). look.js draws; this file says what is true.
import * as L from './smplib.js';
import { demoUnit } from './fakeunit.js';
import * as look from './look.js';

const $ = id => document.getElementById(id);
const params = new URLSearchParams(location.search);
const DEMO = params.has('demo');
const FAULTS = new Set((params.get('fault') || '').split(',').map(s => s.trim()).filter(Boolean));

// ---- the page's model ----
const lib = { entries: Array.from({ length: L.SLOTS }, (_, i) => L.emptyEntry(i + 1)), outlines: {}, state: null, read: false };
const local = new Map();        // slot -> the prepared sample sent from this page (for Play and Send again)
const tasks = [];               // waiting: { id, kind, label, slot, slots, bytes, run(ctx), whileHeld }
let running = null;             // { task, ctl: AbortController, cancellable }
let nextId = 1;
const conn = { link: null, ready: false, name: '', midi: null, out: null, inp: null, unit: null, wanted: false, asking: 0 };
const entry = n => lib.entries[n - 1];

// ---- small DOM helpers ----
function h(tag, attrs = {}, ...kids) {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
        if (v === undefined || v === null || v === false) continue;
        if (k === 'text') e.textContent = v;
        else if (k === 'class') e.className = v;
        else if (k.startsWith('on')) e[k] = v;
        else e.setAttribute(k, v === true ? '' : v);
    }
    for (const k of kids.flat())
        if (k !== null && k !== undefined && k !== false) e.append(k);
    return e;
}
const say = (el, text, bad = false) => { el.textContent = text; el.classList.toggle('bad', bad); };
const secs = (frames, hz) => { const s = frames / hz; return s < 10 ? `${s.toFixed(2)} s` : s < 60 ? `${s.toFixed(1)} s` : `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')} min`; };
const khz = hz => `${(hz / 1000).toFixed(hz % 1000 ? 1 : 0)} kHz`;
const two = n => String(n).padStart(2, '0');

// a quiet line for screen readers: what starts and ends, not every step of the progress
function announce(text) {
    const el = $('live');
    el.textContent = '';
    setTimeout(() => { el.textContent = text; }, 50);
}

function note(text, bad = false) {
    const list = $('notes');
    const li = h('li', { class: bad ? 'bad' : '' }, h('span', { text }),
        h('button', { class: 'lib-x', type: 'button', text: 'Close', 'aria-label': 'Close this message', onclick: () => li.remove() }));
    list.prepend(li);
    while (list.children.length > 5)
        list.lastChild.remove();
}

// ---- the link: Web MIDI, or the stand-in ----

// answers queue up; a send drops what is still waiting (the page asks one thing at a time, so it is stale)
function midiLink(out, inp) {
    const queue = [];
    let waiter = null;
    inp.onmidimessage = e => {
        if (e.data[0] !== 0xF0) return;
        const d = new Uint8Array(e.data);
        if (waiter) { const w = waiter; waiter = null; w(d); } else { queue.push(d); if (queue.length > 32) queue.shift(); }
    };
    return {
        send(bytes) { queue.length = 0; out.send(bytes); },
        receive(ms) {
            if (queue.length) return Promise.resolve(queue.shift());
            return new Promise(resolve => {
                const t = setTimeout(() => { if (waiter === mine) waiter = null; resolve(null); }, ms);
                const mine = d => { clearTimeout(t); resolve(d); };
                waiter = mine;
            });
        },
    };
}

const opts = extra => ({ poolBytes: lib.state ? lib.state.poolBytes : L.POOL_DATA, ...extra });

async function connect() {
    conn.wanted = true;
    const mine = ++conn.asking;
    $('connect').disabled = true;
    try {
        if (DEMO) {
            if (!conn.unit) {
                conn.unit = demoUnit({ held: FAULTS.has('held'), old: FAULTS.has('old'), full: FAULTS.has('full'),
                    failAtLoad: FAULTS.has('failed') ? [2] : [], load: FAULTS.has('boot') || FAULTS.has('failed'),
                    faults: { loseAnswers: FAULTS.has('lose') ? 7 : 0, driveErrorOnce: FAULTS.has('drive'),
                              corruptOnce: FAULTS.has('sum'), busyChanges: FAULTS.has('busy') ? 3 : 0 } });
            }
            conn.name = 'the stand-in';
            await hello(conn.unit.timedLink(), mine);
            return;
        }
        if (!navigator.requestMIDIAccess) {
            say($('unit-say'), 'This browser has no Web MIDI, which the page needs to talk to the Digitone. Use Chrome, Edge ' +
                'or Brave on a computer. You can still look around: press Look around without a Digitone.', true);
            return;
        }
        if (!conn.midi) {
            say($('unit-say'), 'Asking the browser for MIDI…');
            try {
                conn.midi = await navigator.requestMIDIAccess({ sysex: true });
            } catch (e) {
                say($('unit-say'), 'The browser did not allow MIDI with SysEx for this page. Allow it in the site settings ' +
                    '(the icon at the left of the address), then press Connect again.', true);
                return;
            }
            conn.midi.onstatechange = portsChanged;
        }
        await choosePort(mine);
    } finally {
        if (mine === conn.asking)
            $('connect').disabled = false;
        render();
    }
}

const isDigitone = p => /digitone/i.test(p.name || '');

async function choosePort(mine) {
    const outs = [...conn.midi.outputs.values()].filter(p => p.state !== 'disconnected');
    const ins = [...conn.midi.inputs.values()].filter(p => p.state !== 'disconnected');
    const sel = $('port');
    const keep = sel.value;
    sel.replaceChildren(...outs.map(o => h('option', { value: o.id, text: o.name })));
    const pick = outs.find(o => o.id === keep) || outs.find(isDigitone) || null;
    sel.hidden = outs.length < 2 && !!pick;
    if (!outs.length) {
        lose('No MIDI device found. Is the Digitone switched on and connected by USB?');
        return;
    }
    if (!pick) {
        sel.hidden = false;
        lose('No MIDI port is named Digitone. If the Digitone has another name here, choose it in the list.');
        sel.onchange = () => connect();
        return;
    }
    sel.value = pick.id;
    sel.onchange = () => connect();
    const out = pick;
    const inp = ins.find(i => i.name === out.name) || ins.find(isDigitone) || null;
    if (!inp) {
        lose(`${out.name} has no MIDI input this page can read. Connect it again.`);
        return;
    }
    say($('unit-say'), `Asking ${out.name}…`);
    try {
        await Promise.all([out.open(), inp.open()]);
    } catch (e) {
        lose(`${out.name} could not be opened. Is Elektron Transfer or another MIDI program using it? Close it and press Connect again.`);
        return;
    }
    if (mine !== conn.asking) return;
    if (conn.inp && conn.inp !== inp) conn.inp.onmidimessage = null;
    conn.out = out;
    conn.inp = inp;
    conn.name = out.name;
    await hello(midiLink(out, inp), mine);
}

// HELLO, a put left open closed, the catalog read, a load in progress watched
async function hello(link, mine) {
    let st;
    try {
        st = await L.hello(link, { wait: 1200, tries: 3, foreignMs: 15000 });
    } catch (e) {
        if (mine !== conn.asking) return;
        if (e.code === 'silent')
            lose(`${conn.name} did not answer. Close Elektron Transfer (it takes the Digitone's answers), check that the ` +
                'Digitone runs a Digiwerk build with the sample library, then press Connect again.');
        else
            lose(e.message);
        return;
    }
    if (mine !== conn.asking) return;
    conn.link = link;
    conn.ready = true;
    lib.state = st;
    if (st.putOpen && !running) {
        await L.abort(link).catch(() => {});
        note('A send that was cut off (the page was closed or the cable pulled) has been cancelled. That slot is empty.');
    }
    situation(st);
    say($('unit-say'), `Connected to ${conn.name}.`);
    // read the library first, then anything waiting
    tasks.unshift(task('read', 'Reading the library', { run: readAll, whileHeld: true, quiet: true }));
    if (st.busy && !st.putOpen)
        tasks.splice(1, 0, task('watch', 'The Digitone is loading its samples', { run: watch, whileHeld: true, quiet: true }));
    render();
    pump();
}

function lose(text) {
    conn.ready = false;
    conn.link = null;
    say($('unit-say'), text, true);
    render();
}

function portsChanged() {
    if (DEMO || !conn.midi) return;
    const here = p => p && [...conn.midi.outputs.values(), ...conn.midi.inputs.values()].some(q => q.id === p.id && q.state === 'connected');
    if (conn.ready && (!here(conn.out) || !here(conn.inp))) {
        if (running && running.ctl) running.ctl.abort();
        lose('The Digitone was disconnected. Connect it again to go on; nothing waiting is lost.');
        situation(null);
    } else if (!conn.ready && conn.wanted && [...conn.midi.outputs.values()].some(p => isDigitone(p) && p.state === 'connected')) {
        clearTimeout(portsChanged.t);
        portsChanged.t = setTimeout(() => { if (!conn.ready) connect(); }, 600);
    }
}

// ---- the unit's situation ----
function situation(st) {
    const box = $('situation'), load = $('load'), meter = $('situation-meter');
    if (!st || !conn.ready) { box.hidden = true; return; }
    let text = '', bad = false, button = '', progress = null;
    const loading = st.busy && !st.putOpen && [L.STEP.WAIT_DSP, L.STEP.LOADING, L.STEP.CHECKING, L.STEP.DIRECTORY].includes(st.step)
        && !(running && ['put', 'move', 'load'].includes(running.task.kind));
    if (st.held) {
        text = 'Held. The last load after power-on did not finish (the power went off or the Digitone stopped), so the ' +
            'Digitone waits for you before it loads its samples again; until then SAMPLER stays silent. Removing a sample ' +
            'works while it waits; the rest waits for the load.';
        button = 'Load the samples';
        bad = true;
    } else if (loading) {
        text = st.total ? `The Digitone is loading its samples into the sound engine: ${L.mb(st.done)} of ${L.mb(st.total)} MB.`
            : `The Digitone is loading its samples (${L.STEP_TEXT[st.step]}).`;
        progress = st.total ? st.done / st.total : null;
    } else if (st.loadFailed) {
        text = `The last load failed${st.drive ? ` (the +Drive answered ${st.drive})` : ''}, so SAMPLER stays silent. Load again; if it fails again, switch the Digitone off and on.`;
        button = 'Load again';
        bad = true;
    } else if (st.failed.length) {
        const n = st.failed.length;
        text = `${n === 1 ? 'One sample' : `${n} samples`} failed the check when loaded and ${n === 1 ? 'stays' : 'stay'} silent ` +
            `(slot${n > 1 ? 's' : ''} ${st.failed.join(', ')}). Send ${n === 1 ? 'it' : 'them'} again: the button is on the slot.`;
        bad = true;
    }
    const kind = st.held ? 'held' : loading ? 'loading' : st.loadFailed ? 'loadFailed' : st.failed.length ? `failed ${st.failed.join()}` : '';
    if (kind !== situation.kind) {
        if (kind && kind !== 'loading') announce(text);
        else if (kind === 'loading') announce('The Digitone is loading its samples.');
        else if (situation.kind === 'loading') announce('The Digitone has loaded its samples.');
        situation.kind = kind;
    }
    box.hidden = !text;
    box.classList.toggle('bad', bad);
    say($('situation-say'), text);
    load.hidden = !button;
    load.textContent = button;
    load.disabled = !!running && running.task.kind === 'load';
    meter.hidden = progress === null;
    if (progress !== null) $('situation-bar').style.width = `${Math.round(100 * progress)}%`;
}

// ---- the queue ----
function task(kind, label, t) {
    return { id: nextId++, kind, label, slots: t.slots || (t.slot ? [t.slot] : []), bytes: 0, ...t };
}

function enqueue(t) {
    tasks.push(t);
    render();
    pump();
}

async function pump() {
    if (running || !conn.ready || !tasks.length)
        return;
    const held = lib.state && lib.state.held;
    const i = tasks.findIndex(t => !held || t.whileHeld);
    if (i < 0) {
        render();
        return;
    }
    const t = tasks.splice(i, 1)[0];
    const ctl = new AbortController();
    running = { task: t, ctl, cancellable: !t.quiet && t.kind !== 'load' };
    work(t.label, null);
    if (!t.quiet) announce(t.label);
    render();
    try {
        // the unit first finishes what it is doing (a load after power-on, a commit)
        if (t.kind !== 'watch' && t.kind !== 'read') {
            const st = await L.settle(conn.link, s => { lib.state = s; situation(s); }, { signal: ctl.signal });
            lib.state = st;
            if (st.held && !t.whileHeld) {
                tasks.unshift(t);
                return;
            }
        }
        await t.run({ link: conn.link, signal: ctl.signal, progress: (text, frac) => work(text, frac), task: t });
    } catch (e) {
        failed(t, e);
    } finally {
        running = null;
        try {
            if (conn.ready) { lib.state = await L.status(conn.link); situation(lib.state); }
        } catch (e) {
            if (e.code === 'silent') lose(e.message);
        }
        render();
        pump();
    }
}

function failed(t, e) {
    if (e.code === 'cancel') {
        note(`${t.label}: ${e.message}`);
    } else if (e.code === 'silent') {
        lose(e.message);
        if (t.kind === 'put' || t.kind === 'rename' || t.kind === 'swap' || t.kind === 'remove')
            tasks.unshift({ ...t, id: nextId++ });       // tried again once connected
        note(`${t.label}: not finished, the Digitone stopped answering. It is tried again when you connect.`, true);
        return;
    } else {
        note(`${t.label}: ${e.message}`, true);
    }
    // what the unit holds now
    if (conn.ready && t.slots.length)
        tasks.unshift(task('read', 'Reading the library', { run: ctx => readSlots(ctx, t.slots), whileHeld: true, quiet: true }));
}

function work(text, frac) {
    progress = { text, frac: frac === undefined ? null : frac };
    panelNow();
    say($('work-say'), text);
    $('work-bar').style.width = frac === null || frac === undefined ? '0' : `${Math.round(100 * Math.max(0, Math.min(1, frac)))}%`;
}

$('work-cancel').onclick = () => {
    if (running && running.cancellable) {
        running.ctl.abort();
        $('work-cancel').disabled = true;
        work('Cancelling…', null);
    }
};

// ---- the tasks ----

async function readAll(ctx) {
    const r = await L.readCatalog(ctx.link, p => ctx.progress(`Reading the library: ${p.done} of ${p.total}`, p.done / p.total), { signal: ctx.signal });
    lib.entries = r.entries;
    lib.outlines = r.outlines;
    lib.read = true;
    for (const n of [...local.keys()]) {
        const e = entry(n), p = local.get(n);
        if (!e.used || e.sum !== p.sum || e.frames !== p.frames.length) local.delete(n);
    }
    renderSlots();
}

async function readSlots(ctx, slots) {
    for (const n of slots) {
        const [e] = await L.readEntries(ctx.link, n, 1);
        lib.entries[n - 1] = e;
        if (e.used && !lib.outlines[n]) lib.outlines[n] = await L.readOutline(ctx.link, n);
        if (!e.used) { delete lib.outlines[n]; local.delete(n); }
    }
    renderSlots();
}

async function readOffsets(ctx) {
    for (let first = 1; first <= L.SLOTS; first += L.DIR_GROUP)
        (await L.readEntries(ctx.link, first, L.DIR_GROUP)).forEach(e => { lib.entries[e.slot - 1] = e; });
}

async function watch(ctx) {
    await L.settle(ctx.link, s => {
        lib.state = s;
        situation(s);
        ctx.progress(s.total ? `The Digitone is loading its samples: ${L.mb(s.done)} of ${L.mb(s.total)} MB` : 'The Digitone is busy', s.total ? s.done / s.total : null);
    }, { signal: ctx.signal });
}

function putTask(slot, prepared, fileName) {
    const t = task('put', `Sending ${prepared.name} to slot ${slot}`, { slot, prepared, fileName, run: async ctx => {
        const name = prepared.name, size = L.mb(prepared.bytes);
        const r = await L.placeSample(ctx.link, lib.entries, slot, prepared, p => {
            if (p.phase === 'move') {
                const e = entry(p.slot);
                ctx.progress(`Making room: moving slot ${p.slot}${e && e.name ? ` (${e.name})` : ''}, ${p.index + 1} of ${p.count}` +
                    (p.total ? `: ${L.mb(p.done)} of ${L.mb(p.total)} MB` : ''), p.total ? p.done / p.total : null);
                running.cancellable = true;
            } else if (p.phase === 'send') {
                ctx.progress(`Sending ${name} to slot ${slot}: ${L.mb(p.done)} of ${size} MB`, p.done / p.total);
            } else {
                running.cancellable = false;
                $('work-cancel').disabled = true;
                ctx.progress(`Slot ${slot}: the Digitone is ${L.STEP_TEXT[p.step] || 'finishing'}`, p.total ? p.done / p.total : 1);
            }
        }, opts({ signal: ctx.signal })).catch(e => {
            if (e.code === 'failed' && e.entry && e.entry.used && e.entry.sum === prepared.sum) {
                local.set(slot, prepared);          // its check failed: Send again needs no file
                lib.outlines[slot] = prepared.outline;
            }
            throw e;
        });
        lib.entries[slot - 1] = r.entry;
        lib.outlines[slot] = prepared.outline;
        local.set(slot, prepared);
        shown = slot;
        held = performance.now();
        if (r.moved) await readOffsets(ctx);
        renderSlots();
        announce(`Slot ${slot}: ${name} sent.`);
    } });
    t.bytes = prepared.bytes;
    return t;
}

function simple(kind, label, slots, fn, whileHeld = false) {
    return task(kind, label, { slots, whileHeld, run: async ctx => {
        await fn(ctx);
        renderSlots();
    } });
}

// ---- adding files ----

const ascii4 = (b, at = 0) => String.fromCharCode(...b.subarray(at, at + 4));

// a File -> decoded audio at the file's own rate where the page can tell it
async function decode(file) {
    const bytes = new Uint8Array(await file.arrayBuffer());
    if (ascii4(bytes) === 'RIFF' && ascii4(bytes, 8) === 'WAVE') {
        try { return L.fromWav(L.parseWav(bytes)); } catch (e) { /* a WAV the parser does not read: the browser may */ }
    }
    if (ascii4(bytes) === 'FORM') {
        try { return L.parseAiff(bytes); } catch (e) { /* likewise */ }
    }
    const rate = L.sniffRate(bytes);
    const Ctx = window.OfflineAudioContext || window.webkitOfflineAudioContext;
    if (!Ctx)
        throw new L.LibError('This browser cannot decode sound files.', 'format');
    let buf;
    try {
        const ctx = new Ctx(1, 1, rate && rate >= 3000 && rate <= 192000 ? rate : 48000);
        buf = await new Promise((resolve, reject) => {
            const p = ctx.decodeAudioData(bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength), resolve, reject);
            if (p && p.then) p.then(resolve, reject);
        });
    } catch (e) {
        throw new L.LibError('The browser could not read this file as sound.', 'format');
    }
    const channels = [];
    for (let c = 0; c < buf.numberOfChannels; c++)
        channels.push(buf.getChannelData(c));
    return { channels, rate: buf.sampleRate, sourceChannels: buf.numberOfChannels, rateGuessed: !rate };
}

const reserved = () => new Set([...tasks, ...(running ? [running.task] : [])].filter(t => t.kind === 'put').map(t => t.slot));
const takenNames = but => [...lib.entries.filter(e => e.used && !but.includes(e.slot)).map(e => e.name),
    ...[...tasks, ...(running ? [running.task] : [])].filter(t => t.kind === 'put').map(t => t.prepared.name)];

let review = [];                // { file, src, slot, prepared, normalise, trim }
let reading = 0;                // files being decoded

async function addFiles(files, target = null) {
    files = [...files];
    if (!files.length) return;
    if (!conn.ready) {
        note('Connect the Digitone first: the page puts the files into its free slots.', true);
        return;
    }
    const busySlots = reserved();
    if (target && busySlots.has(target)) {
        note(`Slot ${target} already has a sample waiting to be sent. Drop on another slot, or wait.`, true);
        return;
    }
    // the slots: the one dropped on, then the free ones after it, then from slot 1
    const free = [];
    const order = target ? [...Array(L.SLOTS - target + 1).keys()].map(i => target + i).concat([...Array(target - 1).keys()].map(i => i + 1))
        : [...Array(L.SLOTS).keys()].map(i => i + 1);
    for (const n of order)
        if ((n === target || !entry(n).used) && !busySlots.has(n) && !review.some(r => r.slot === n)) free.push(n);
    const jobs = [];
    const norm = $('opt-norm').checked, trim = $('opt-trim').checked;
    reading++;
    for (const file of files) {
        if (!free.length) {
            note(`${file.name}: all 64 slots are full. Remove a sample, or drop the file on a slot to replace it.`, true);
            continue;
        }
        work(`Reading ${file.name}…`, null);
        $('work').hidden = false;
        try {
            const src = await decode(file);
            const slot = free.shift();
            const taken = [...takenNames([slot]), ...jobs.map(j => j.prepared.name), ...review.map(r => r.prepared.name)];
            const j = { file, src, slot, normalise: norm, trim, name: L.nameFrom(file.name), taken };
            j.prepared = L.prepareAudio(src, { name: j.name, taken, normalise: norm, trim });
            jobs.push(j);
        } catch (e) {
            note(`${file.name}: ${e.message}`, true);
        }
    }
    reading--;
    if (!running) work('', null);
    render();
    if (!jobs.length) return;
    const replacing = jobs.filter(j => entry(j.slot).used);
    if (replacing.length) {
        const j = replacing[0];
        if (!confirm(`Replace slot ${j.slot} (${entry(j.slot).name || 'no name'}) with ${j.file.name}? The old sample is ` +
            'removed from the Digitone when the new one starts to arrive.')) {
            jobs.splice(jobs.indexOf(j), 1);
            if (!jobs.length) return;
        }
    }
    if (jobs.some(j => L.notable(j.prepared)) || review.length) {
        review.push(...jobs);
        renderReview();
        $('review').scrollIntoView({ block: 'nearest', behavior: 'smooth' });
        return;
    }
    for (const j of jobs)
        enqueue(putTask(j.slot, j.prepared, j.file.name));
}

function whyText(j) {
    const p = j.prepared, n = p.notes, out = [];
    if (n.stereo) out.push(`${n.channels === 2 ? 'Stereo' : `${n.channels} channels`}: mixed to mono.`);
    if (n.clipped) out.push(`${n.clipped.toLocaleString()} frame${n.clipped > 1 ? 's are' : ' is'} above full scale and ${n.clipped > 1 ? 'were' : 'was'} limited. Normalise lowers the whole sample instead.`);
    if (n.long) out.push(`Long: ${secs(p.frames.length, p.hz)}, ${L.mb(p.bytes)} MB of the +Drive.`);
    if (n.rateGuessed) out.push('The page could not read the file\'s sample rate, so it was decoded at 48 kHz.');
    if (n.trimmed && (n.trimmed[0] || n.trimmed[1])) out.push(`Trimmed ${secs(n.trimmed[0], p.hz)} at the start and ${secs(n.trimmed[1], p.hz)} at the end.`);
    if (j.normalise) out.push(`Normalised: ${n.gainDb >= 0 ? '+' : ''}${n.gainDb.toFixed(1)} dB.`);
    return out;
}

function renderReview() {
    const list = $('review-list');
    $('review').hidden = !review.length;
    list.replaceChildren(...review.map((j, k) => {
        const p = j.prepared;
        const redo = () => {
            try {
                j.prepared = L.prepareAudio(j.src, { name: j.name, taken: j.taken, normalise: j.normalise, trim: j.trim });
            } catch (e) {
                note(`${j.file.name}: ${e.message}`, true);
            }
            renderReview();
        };
        const cb = (label, key) => h('label', {}, h('input', { type: 'checkbox', checked: j[key], onchange: e => { j[key] = e.target.checked; redo(); } }), label);
        return h('li', {},
            h('span', { class: 'file', text: j.file.name }),
            h('span', { class: 'what', text: `Slot ${j.slot}${entry(j.slot).used ? ' (replaces ' + entry(j.slot).name + ')' : ''} · ${p.name} · ${secs(p.frames.length, p.hz)} · ${khz(p.hz)} · ${L.mb(p.bytes)} MB` }),
            h('ul', { class: 'why' }, whyText(j).map(t => h('li', { text: t }))),
            h('div', { class: 'opts' }, cb('Normalise', 'normalise'), cb('Trim silence', 'trim')),
            h('div', { class: 'acts' },
                playButton(`review-${k}`, () => j.prepared, `Play ${p.name}`),
                h('button', { class: 'lib-x', type: 'button', text: 'Leave out', 'aria-label': `Leave out ${j.file.name}`,
                    onclick: () => { review.splice(k, 1); renderReview(); render(); } })));
    }));
    $('review-send').textContent = review.length > 1 ? `Send ${review.length} files` : 'Send';
    render();
}

$('review-send').onclick = () => {
    const jobs = review;
    review = [];
    renderReview();
    for (const j of jobs)
        enqueue(putTask(j.slot, j.prepared, j.file.name));
};
$('review-cancel').onclick = () => { review = []; renderReview(); };

// ---- playing a sample sent from here ----
let audio = null, playing = null;

function stopPlay() {
    if (playing) {
        try { playing.node.stop(); } catch (e) { /* already ended */ }
        const b = document.querySelector(`[data-play="${playing.key}"]`);
        if (b) { b.textContent = 'Play'; b.classList.remove('on'); }
        playing = null;
        panelNow();
    }
}

function play(key, p) {
    const was = playing && playing.key;
    stopPlay();
    if (was === key) return;
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) { note('This browser cannot play sound.', true); return; }
    audio = audio || new AC();
    audio.resume();
    let buf;
    try {
        buf = audio.createBuffer(1, p.frames.length, p.hz);
    } catch (e) {
        note(`The browser cannot play a sample at ${p.hz} Hz.`, true);
        return;
    }
    const ch = buf.getChannelData(0);
    for (let i = 0; i < p.frames.length; i++) ch[i] = p.frames[i] / 32768;
    const node = audio.createBufferSource();
    node.buffer = buf;
    node.connect(audio.destination);
    node.onended = () => { if (playing && playing.node === node) stopPlay(); };
    node.start();
    playing = { key, node, at: audio.currentTime };
    if (key.startsWith('slot-')) { shown = Number(key.slice(5)); held = performance.now(); }
    panelNow();
    const b = document.querySelector(`[data-play="${key}"]`);
    if (b) { b.textContent = 'Stop'; b.classList.add('on'); }
}

function playButton(key, get, label) {
    const on = playing && playing.key === key;
    return h('button', { class: `lib-x${on ? ' on' : ''}`, type: 'button', 'data-play': key, 'aria-label': label, text: on ? 'Stop' : 'Play',
                         onclick: () => play(key, get()) });
}

// ---- the slots ----

let dragFrom = 0;

let editing = 0;                // a slot whose name is being edited: the list is not rebuilt under it

function renderSlots() {
    if (editing) {
        room();
        situation(lib.state);
        return;
    }
    const list = $('slots'), waiting = reserved(), failedSlots = new Set(lib.state ? lib.state.failed : []);
    list.classList.toggle('lib-off', !conn.ready);
    if (!lib.read) {
        list.replaceChildren();
        cells(waiting, failedSlots);
        panelNow();
        $('slots-count').textContent = '';
        room();
        situation(lib.state);
        return;
    }
    const rows = [];
    let used = 0;
    for (let n = 1; n <= L.SLOTS; n++) {
        const e = entry(n), pend = waiting.has(n), bad = failedSlots.has(n) && e.used;
        if (e.used) used++;
        const run = running && running.task.kind === 'put' && running.task.slot === n;
        const cls = `lib-slot${e.used ? '' : ' empty'}${bad ? ' failed' : ''}${pend ? ' pending' : ''}`;
        const label = e.used ? `Slot ${n}, ${e.name || 'no name'}, ${secs(e.frames, e.hz || 48000)}` : `Slot ${n}, empty`;
        const canvas = h('div', { class: 'wave' }, look.strip(e.used && lib.outlines[n] ? L.outlineColumns(lib.outlines[n]) : null));
        const meta = e.used ? `${secs(e.frames, e.hz || 48000)} · ${khz(e.hz || 48000)} · ${L.mb(L.extentOf(e.frames))} MB` : '';
        let sub = null;
        if (pend) sub = h('span', { class: 'sub', text: run ? 'Being sent now' : 'Waiting to be sent' });
        else if (bad) sub = h('span', { class: 'sub bad', text: 'Failed its check when loaded: silent.' });
        else if (e.used) sub = h('span', { class: 'sub meta-narrow', text: meta });
        const name = e.used ? nameButton(n, e) : h('span', { text: pend ? '' : 'Empty' });
        const acts = [];
        if (e.used && local.has(n)) acts.push(playButton(`slot-${n}`, () => local.get(n), `Play slot ${n}, ${e.name}`));
        if (bad) acts.push(h('button', { class: 'lib-x', type: 'button', text: 'Send again', 'aria-label': `Send slot ${n} again`,
            disabled: !conn.ready || pend, onclick: () => sendAgain(n) }));
        if (e.used) {
            acts.push(h('button', { class: 'lib-x', type: 'button', text: 'Replace', 'aria-label': `Replace slot ${n}, ${e.name}`,
                disabled: !conn.ready || pend, onclick: () => pickFor(n) }));
            acts.push(h('button', { class: 'lib-x', type: 'button', text: 'Remove', 'aria-label': `Remove slot ${n}, ${e.name}`,
                disabled: !conn.ready || pend, onclick: () => removeSlot(n) }));
        } else if (!pend) {
            acts.push(h('button', { class: 'lib-x', type: 'button', text: 'Add a file', 'aria-label': `Add a file to slot ${n}`,
                disabled: !conn.ready, onclick: () => pickFor(n) }));
        }
        const li = h('li', { class: cls, 'data-slot': n, tabindex: '0', 'aria-label': label, draggable: e.used && conn.ready && !pend ? 'true' : null,
                             'aria-keyshortcuts': e.used ? 'Alt+ArrowUp Alt+ArrowDown' : null },
            h('span', { class: 'n', text: two(n) }), canvas, h('span', { class: 'name' }, name, sub),
            h('span', { class: 'meta', text: meta }), h('span', { class: 'acts' }, acts));
        rows.push(li);
    }
    list.replaceChildren(...foldEmpty(rows));
    cells(waiting, failedSlots);
    panelNow();
    $('slots-count').textContent = lib.read ? `${used} of ${L.SLOTS} used` : '';
    room();
    situation(lib.state);
}

// a run of empty slots is one row
function foldEmpty(rows) {
    const out = [];
    for (let i = 0; i < rows.length;) {
        let j = i;
        while (j < rows.length && rows[j].classList.contains('empty') && !rows[j].classList.contains('pending')) j++;
        if (j - i < 2) { out.push(rows[i]); i++; continue; }
        const n = i + 1;
        out.push(h('li', { class: 'lib-slot empty run', 'data-slot': n }, h('span', { class: 'n', text: `${two(n)}–${two(j)}` }),
            h('span', { class: 'name', text: 'Empty' }), h('span', { class: 'acts' }, h('button', { class: 'lib-x', type: 'button',
                text: 'Add files', disabled: !conn.ready, onclick: () => pickFor(n) }))));
        i = j;
    }
    return out;
}

let shown = 0;                  // the slot the panel shows

function cells(waiting, failedSlots) {
    const box = $('cells');
    box.replaceChildren(...Array.from({ length: L.SLOTS }, (_, i) => {
        const n = i + 1, e = entry(n), run = running && running.task.kind === 'put' && running.task.slot === n;
        const cls = `lk-cell${e.used ? ' used' : ''}${failedSlots.has(n) && e.used ? ' failed' : ''}${waiting.has(n) ? ' pending' : ''}` +
            `${run ? ' run' : ''}${n === shown && e.used ? ' shown' : ''}`;
        return h('button', { class: cls, type: 'button', 'data-slot': n, title: e.used ? `${n} ${e.name}` : `${n}, empty`,
            'aria-label': e.used ? `Show slot ${n}, ${e.name}` : `Add a file to slot ${n}`, disabled: !e.used && (!conn.ready || waiting.has(n)),
            onclick: () => e.used ? showSlot(n) : pickFor(n) }, two(n));
    }));
}

// a square pressed: the sample on the panel and its row in view
function showSlot(n) {
    shown = n;
    held = performance.now();
    panelNow();
    const li = document.querySelector(`.lib-slot[data-slot="${n}"]`);
    if (li) li.scrollIntoView({ block: 'nearest' });
}

const mark = () => document.querySelectorAll('.lk-cell').forEach(c => c.classList.toggle('shown', Number(c.dataset.slot) === shown && entry(shown).used));

let panel = null, held = -1e9, progress = { text: '', frac: null };

function panelNow() {
    if (!panel) return;
    const used = lib.entries.filter(e => e.used), t = running && running.task;
    if (!conn.ready) return panel.set({ mode: 'off', caption: conn.asking ? 'Looking for the Digitone' : 'No Digitone connected' });
    if (t && t.kind === 'put') {
        const p = t.prepared, frac = progress.frac === null ? 0 : progress.frac;
        return panel.set({ mode: 'send', slot: t.slot, name: p.name.slice(0, 12), frac, cols: L.outlineColumns(p.outline), caption: progress.text || t.label });
    }
    if (t && t.kind === 'read' && !lib.read) return panel.set({ mode: 'read', frac: progress.frac || 0, caption: 'Reading the library' });
    if (t && ['watch', 'load'].includes(t.kind)) return panel.set({ mode: 'busy', title: 'LOADING THE SAMPLES', frac: progress.frac, caption: progress.text });
    if (!used.length) return panel.set({ mode: 'empty', used: new Set(), caption: 'The library is empty. Drop sound files here' });
    if (!shown || !entry(shown).used) shown = used[0].slot;
    mark();
    const e = entry(shown), p = playing && playing.key === `slot-${shown}` ? playing : null;
    panel.set({ mode: 'slot', slot: shown, name: e.name.slice(0, 12), seconds: e.frames / (e.hz || 48000),
        cols: lib.outlines[shown] ? L.outlineColumns(lib.outlines[shown]) : null, caption: `Slot ${shown} · ${khz(e.hz || 48000)} · ${L.mb(L.extentOf(e.frames))} MB`,
        head: p ? () => Math.min(1, (audio.currentTime - p.at) / (e.frames / (e.hz || 48000))) : null });
}

function nameButton(n, e) {
    const shown = e.name.slice(0, L.NAME_SHOWN), more = e.name.slice(L.NAME_SHOWN);
    return h('button', { class: 'name-btn', type: 'button', 'aria-label': `Rename slot ${n}, ${e.name}`, title: 'Rename',
                         disabled: !conn.ready, onclick: ev => editName(ev.currentTarget, n) },
        shown || '(no name)', more ? h('span', { class: 'more', text: more }) : null);
}

function editName(btn, n) {
    const e = entry(n);
    const input = h('input', { type: 'text', value: e.name, maxlength: String(L.NAME_BYTES), 'aria-label': `New name for slot ${n}`,
                               spellcheck: 'false', autocomplete: 'off' });
    const hint = h('span', { class: 'sub', text: 'Enter to keep, Escape to leave. The Digitone shows 12 characters.' });
    let done = false;
    editing = n;
    const finish = keep => {
        if (done) return;
        done = true;
        editing = 0;
        const name = L.cleanName(input.value).trim();
        if (keep && name && name !== e.name) {
            const clash = lib.entries.find(x => x.used && x.slot !== n && x.name.slice(0, L.NAME_SHOWN) === name.slice(0, L.NAME_SHOWN));
            if (clash) note(`Slot ${clash.slot} shows the same name on the Digitone (${clash.name}).`);
            enqueue(simple('rename', `Renaming slot ${n} to ${name}`, [n], async ctx => {
                await L.rename(ctx.link, n, name, opts({ signal: ctx.signal }));
                lib.entries[n - 1] = { ...entry(n), name };
            }));
        }
        renderSlots();
        const row = document.querySelector(`[data-slot="${n}"] .name-btn`);
        if (row) row.focus();
    };
    input.oninput = () => {
        const at = input.selectionStart, v = L.cleanName(input.value);
        if (v !== input.value) { input.value = v; input.setSelectionRange(at, at); }
    };
    input.onkeydown = ev => {
        if (ev.key === 'Enter') { ev.preventDefault(); finish(true); }
        else if (ev.key === 'Escape') { ev.preventDefault(); finish(false); }
        ev.stopPropagation();
    };
    input.onblur = () => finish(true);
    btn.parentElement.replaceChildren(input, hint);
    input.focus();
    input.select();
}

function removeSlot(n) {
    const e = entry(n);
    if (!confirm(`Remove slot ${n} (${e.name || 'no name'}) from the Digitone? This cannot be undone from this page.`)) return;
    enqueue(simple('remove', `Removing slot ${n} (${e.name})`, [n], async ctx => {
        await L.remove(ctx.link, n, opts({ signal: ctx.signal }));
        lib.entries[n - 1] = L.emptyEntry(n);
        delete lib.outlines[n];
        local.delete(n);
        stopPlay();
    }, true));
}

function swapSlots(a, b) {
    if (a === b || a < 1 || b < 1 || a > L.SLOTS || b > L.SLOTS) return;
    const w = reserved();
    if (w.has(a) || w.has(b)) {
        note(`Slot ${w.has(a) ? a : b} has a sample waiting to be sent; swap it when it has arrived.`, true);
        return;
    }
    const ea = entry(a), eb = entry(b);
    const what = eb.used ? `Swapping slots ${a} and ${b}` : `Moving ${ea.name} to slot ${b}`;
    enqueue(simple('swap', what, [a, b], async ctx => {
        await L.swap(ctx.link, a, b, opts({ signal: ctx.signal }));
        [lib.entries[a - 1], lib.entries[b - 1]] = [{ ...entry(b), slot: a }, { ...entry(a), slot: b }];
        [lib.outlines[a], lib.outlines[b]] = [lib.outlines[b], lib.outlines[a]];
        for (const n of [a, b]) if (!lib.outlines[n]) delete lib.outlines[n];
        const la = local.get(a), lb = local.get(b);
        local.delete(a); local.delete(b);
        if (la) local.set(b, la);
        if (lb) local.set(a, lb);
        stopPlay();
    }));
}

function sendAgain(n) {
    const p = local.get(n);
    if (p) enqueue(putTask(n, p, p.name));
    else pickFor(n);
}

let pickTarget = null;
function pickFor(n) {
    pickTarget = n;
    $('file').click();
}
$('pick').onclick = () => { pickTarget = null; $('file').click(); };
$('file').onchange = e => {
    const files = [...e.target.files];
    e.target.value = '';
    addFiles(files, pickTarget);
    pickTarget = null;
};

// keyboard: Alt + up/down swaps a focused used slot with its neighbour
$('slots').addEventListener('keydown', e => {
    const li = e.target.closest && e.target.closest('.lib-slot');
    if (!li || e.target !== li || !e.altKey || (e.key !== 'ArrowUp' && e.key !== 'ArrowDown')) return;
    const n = Number(li.dataset.slot), m = n + (e.key === 'ArrowUp' ? -1 : 1);
    if (!entry(n).used || !conn.ready || m < 1 || m > L.SLOTS) return;
    e.preventDefault();
    swapSlots(n, m);
    refocus = m;
});
let refocus = 0;

// ---- dragging: files from outside (anywhere; on a slot to put them there), slots onto slots (swap) ----
const SLOT_TYPE = 'application/x-digiwerk-slot';
const hasFiles = e => e.dataTransfer && [...e.dataTransfer.types].includes('Files');
let dragDepth = 0;

$('slots').addEventListener('dragstart', e => {
    const li = e.target.closest && e.target.closest('.lib-slot');
    if (!li || li.getAttribute('draggable') !== 'true') return;
    dragFrom = Number(li.dataset.slot);
    e.dataTransfer.setData(SLOT_TYPE, String(dragFrom));
    e.dataTransfer.setData('text/plain', `Slot ${dragFrom}`);
    e.dataTransfer.effectAllowed = 'move';
    li.classList.add('lifted');
});
$('slots').addEventListener('dragend', () => {
    dragFrom = 0;
    document.querySelectorAll('.lib-slot.lifted, .lib-slot.over').forEach(x => x.classList.remove('lifted', 'over'));
});

document.addEventListener('dragenter', e => {
    if (hasFiles(e)) { dragDepth++; document.body.classList.add('dropping'); }
});
document.addEventListener('dragleave', e => {
    if (hasFiles(e) && --dragDepth <= 0) { dragDepth = 0; document.body.classList.remove('dropping'); }
});
document.addEventListener('dragover', e => {
    const li = e.target.closest && e.target.closest('[data-slot]');
    document.querySelectorAll('.over').forEach(x => { if (x !== li) x.classList.remove('over'); });
    if (hasFiles(e)) {
        e.preventDefault();
        e.dataTransfer.dropEffect = 'copy';
        if (li && !reserved().has(Number(li.dataset.slot))) li.classList.add('over');
    } else if (dragFrom && li && Number(li.dataset.slot) !== dragFrom) {
        e.preventDefault();
        e.dataTransfer.dropEffect = 'move';
        li.classList.add('over');
    }
});
document.addEventListener('drop', e => {
    const li = e.target.closest && e.target.closest('[data-slot]');
    document.body.classList.remove('dropping');
    dragDepth = 0;
    document.querySelectorAll('.over').forEach(x => x.classList.remove('over'));
    if (hasFiles(e)) {
        e.preventDefault();
        addFiles(e.dataTransfer.files, li ? Number(li.dataset.slot) : null);
    } else if (dragFrom && li) {
        e.preventDefault();
        swapSlots(dragFrom, Number(li.dataset.slot));
    }
});

// ---- the room ----
function room() {
    const total = lib.state ? lib.state.poolBytes : L.POOL_DATA;
    const used = L.usedBytes(L.extentsOf(lib.entries));
    const waiting = [...tasks, ...review.map(r => ({ kind: 'put', bytes: r.prepared.bytes }))]
        .filter(t => t.kind === 'put').reduce((a, t) => a + t.bytes, 0);
    const free = Math.max(0, total - used);
    $('room-used').style.width = `${(100 * used / total).toFixed(2)}%`;
    $('room-wait').style.width = `${(100 * Math.min(waiting, free) / total).toFixed(2)}%`;
    if (!lib.read) {
        say($('room-say'), `Room for ${L.mb(total)} MB: about ${Math.floor(L.minutesAt48k(total))} minutes of sound at 48 kHz mono.`);
        return;
    }
    const mins = L.minutesAt48k(free);
    const t = `${L.mb(used)} MB used, ${L.mb(free)} MB free: about ${mins >= 10 ? Math.floor(mins) : mins.toFixed(1)} minutes of sound at 48 kHz mono.`;
    say($('room-say'), waiting ? `${t} ${L.mb(waiting)} MB waiting to be sent.` : t, waiting > free);
}

// ---- the whole page ----
function render() {
    const ready = conn.ready;
    $('connect').textContent = ready ? 'Connect again' : 'Connect';
    $('connect').classList.toggle('primary', !ready);
    $('demo-link').hidden = ready || DEMO;
    $('cells').classList.toggle('lib-off', !ready);
    if (ready) $('connect').disabled = !!running || tasks.length > 0;
    $('reread').disabled = !ready || !!running;
    $('clear').disabled = !ready || !lib.entries.some(e => e.used);
    // the work panel: what runs now and what waits
    const show = !!running || tasks.length > 0;
    if (!show && !reading) work('', null);
    if (!running && tasks.length && conn.ready && lib.state && lib.state.held)
        work('Waiting for the load: press Load the samples above.', null);
    else if (!running && tasks.length && !conn.ready)
        work('Waiting for the Digitone: connect it to go on.', null);
    $('work').hidden = !show && !reading;
    $('work-cancel').hidden = !running || !running.cancellable;
    $('work-cancel').disabled = !running || !running.cancellable || running.ctl.signal.aborted;
    $('queue').replaceChildren(...tasks.filter(t => !t.quiet).map(t => h('li', {}, h('span', { text: t.label }),
        h('button', { class: 'lib-x', type: 'button', text: 'Leave out', 'aria-label': `Leave out: ${t.label}`,
            onclick: () => { const i = tasks.indexOf(t); if (i >= 0) tasks.splice(i, 1); render(); renderSlots(); } }))));
    renderSlots();
    if (refocus) {
        const li = document.querySelector(`.lib-slot[data-slot="${refocus}"]`);
        if (li) li.focus();
        refocus = 0;
    }
}

$('connect').onclick = () => connect();
$('load').onclick = () => {
    if (running && running.task.kind === 'load') return;
    enqueue(task('load', 'Loading the samples into the sound engine', { whileHeld: true, run: async ctx => {
        const s = await L.loadNow(ctx.link, p => {
            ctx.progress(p.total ? `Loading the samples: ${L.mb(p.done)} of ${L.mb(p.total)} MB` : `Loading the samples (${L.STEP_TEXT[p.step]})`,
                p.total ? p.done / p.total : null);
        }, opts({ signal: ctx.signal }));
        lib.state = s;
        if (s.step === L.STEP.FAILED || s.loadFailed)
            note('The load failed. Switch the Digitone off and on; if it fails again, empty the library (More, below) and send the samples again.', true);
        else
            note(s.failed.length ? `Loaded; ${s.failed.length} sample${s.failed.length > 1 ? 's' : ''} failed the check (marked below).` : 'Loaded.');
    } }));
};
$('reread').onclick = () => enqueue(task('read', 'Reading the library', { run: readAll, whileHeld: true }));
$('clear').onclick = () => {
    const n = lib.entries.filter(e => e.used).length;
    if (!confirm(`Remove all ${n} samples from the Digitone? This cannot be undone from this page.`)) return;
    for (const t of tasks.filter(t => t.kind === 'put')) tasks.splice(tasks.indexOf(t), 1);
    enqueue(simple('clear', 'Emptying the library', [], async ctx => {
        await L.clearAll(ctx.link, opts({ signal: ctx.signal }));
        lib.entries = Array.from({ length: L.SLOTS }, (_, i) => L.emptyEntry(i + 1));
        lib.outlines = {};
        local.clear();
        stopPlay();
    }, true));
};

for (const id of ['opt-norm', 'opt-trim']) {
    const key = `digiwerk-library-${id}`;
    try { $(id).checked = localStorage.getItem(key) === '1'; } catch (e) { /* no storage */ }
    $(id).onchange = () => { try { localStorage.setItem(key, $(id).checked ? '1' : '0'); } catch (e) { /* no storage */ } };
}

window.addEventListener('beforeunload', e => {
    if (running && running.task.kind !== 'read' && running.task.kind !== 'watch' || tasks.some(t => !t.quiet) || review.length) {
        e.preventDefault();
        e.returnValue = '';
    }
});

look.header();
panel = new look.Panel($('panel'), $('panel-say'));
// the panel follows the pointer over the list, and walks through the samples when nothing else is going on
$('slots').addEventListener('mouseover', e => {
    const li = e.target.closest('.lib-slot'), n = li ? Number(li.dataset.slot) : 0;
    if (n && entry(n).used && !li.classList.contains('run')) { held = performance.now(); if (n !== shown) { shown = n; panelNow(); } }
});
setInterval(() => {
    const used = lib.entries.filter(e => e.used);
    if (!conn.ready || running || playing || used.length < 2 || performance.now() - held < 6000 || document.hidden
        || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    shown = (used.find(e => e.slot > shown) || used[0]).slot;
    panelNow();
}, 2600);

if (DEMO) {
    $('demo-note').hidden = false;
    $('demo-restart').onclick = () => {
        if (!conn.unit) return;
        if (running && running.ctl) running.ctl.abort();
        conn.unit.powerOn();
        note('The stand-in was switched off and on.');
        connect();
    };
    document.title = 'Digiwerk Sample Library (demo)';
    connect();
} else if (!navigator.requestMIDIAccess) {
    say($('unit-say'), 'This browser has no Web MIDI, which the page needs to talk to the Digitone. Use Chrome, Edge or Brave ' +
        'on a computer. The demo works here too.', true);
    $('connect').disabled = true;
}
render();
