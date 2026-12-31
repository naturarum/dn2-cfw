// SPDX-License-Identifier: GPL-2.0-or-later
// drive.js - the Sample Library page (dn2-cfw notes/SMP16, notes/MSM1 section 12): at the top what is on the Digitone and which knob brings it up;
// samples on the left, multi-samples on the right, each with a place to drop files, a map of the project's slots and two lists, "In this project"
// and "On the +Drive"; the multi-sample editor (multiedit.js) in their place. Over Web MIDI SysEx (drivelib.js, version 11; 10 is served without
// multi-samples); with ?demo a stand-in in the page (drivefake.js) answers instead (&big: 16,000 samples; &fault=held, boot, lose, drive, sum,
// failed, v8, v9, v10, v12, dead gives it one of the Digitone's troubles, others 6 GB of samples of another firmware).
//
// Two things run side by side, one message at a time (drivelib.js's Port): the lane, which does the page's changes and its
// reading one after another, and the sender, which sends files. What shows is drawn from the model (lib).
import * as D from './drivelib.js';
import { $, h, setText, num, many, list } from './dom.js';
import { fromWav, parseWav, parseAiff, sniffRate } from './smplib.js';
import * as look from './look.js';
import * as P from './packfiles.js';
import { pickZone, keyName, noteInName, zonesOfNames } from './msmsfz.js';
import { List, SlotMap } from './drivelist.js';
import { Edit, editOfDraft, editOfZones, soundFrames } from './packedit.js';
import { fastChannel } from './drivefast.js';
import { Editor, drawShape, drawOutline, shapeOf } from './multiedit.js';

const params = new URLSearchParams(location.search), DEMO = params.has('demo');
const FAULTS = new Set((params.get('fault') || '').split(',').filter(Boolean));

const lib = new D.Library();
let st = null;                      // the Digitone's last state
let haveLib = false, haveSlots = false;
const conn = { port: null, ready: false, name: '', midi: null, out: null, inp: null, unit: null, wanted: false, asking: 0 };

const seconds = e => (e.kind === D.MULTI ? 0 : e.frames / (e.hz || 48000));
const isMulti = e => !!e && e.kind === D.MULTI, soundsText = e => many(e.hz, 'sound');
// "3 samples and 1 multi-sample"
const saying = numbers => { const m = numbers.filter(n => isMulti(lib.samples.get(n))).length, k = numbers.length - m; return list([k && many(k, 'sample'), m && many(m, 'multi-sample')].filter(Boolean)); };
const withMulti = () => !!(st && st.multi);     // the Digitone has the MULTI machine
const khz = hz => `${(hz / 1000).toFixed(hz % 1000 ? 1 : 0)} kHz`;
const slotRange = s => s.length > 2 && s.at(-1) - s[0] === s.length - 1 ? `${slotLabel(s[0])} to ${slotLabel(s.at(-1))}` : list(s.map(slotLabel), 5);
const slotLabel = n => (n >= D.SLOTS ? `MULT ${n - D.SLOTS}` : D.slotName(n));             // as the page writes a slot
const knob = n => (n >= D.SLOTS ? String(n - D.SLOTS) : `${'ABCDEFGH'[n >> 7]}${n & 127}`);   // as the knob on the Digitone shows it

function announce(text) {           // for screen readers: what starts and ends
    $('live').textContent = '';
    setTimeout(() => { $('live').textContent = text; }, 50);
}

// a message in the corner; opt: { bad, action: [label, fn], keep }. A good one goes by itself. fn() -> false: not now, and the message stays. keep: its button
// is the only way back to something the user made, so it stays until it is used or closed, whatever comes after it
function note(text, opt = {}) {
    const li = h('li', { class: opt.bad ? 'bad' : '' }, h('span', { text }),
        opt.action && h('button', { class: 'lib-x', type: 'button', text: opt.action[0], onclick: () => { if (opt.action[1]() !== false) li.remove(); } }),
        h('button', { class: 'lib-x', type: 'button', text: 'Close', 'aria-label': 'Close this message', onclick: () => li.remove() }));
    if (opt.keep) li.dataset.keep = 'yes';
    $('notes').append(li);
    const all = [...$('notes').children];
    all.filter(x => x !== li && !x.dataset.keep).slice(0, Math.max(0, all.length - 3)).forEach(x => x.remove());
    const go = () => { if (li.matches(':hover, :focus-within')) setTimeout(go, 3000); else li.remove(); };
    if (!opt.bad && !opt.keep) setTimeout(go, opt.action ? 14000 : 9000);
    return li;
}

// something on its way, with a bar and Cancel, in the corner
function activity(cancel, cancelAll) {
    const p = h('p'), bar = h('i'), all = cancelAll && h('button', { class: 'lib-x', type: 'button', text: 'Cancel all', hidden: true, onclick: cancelAll });
    const el = h('div', { class: 'dv-act' }, p, h('button', { class: 'lib-x', type: 'button', text: 'Cancel', onclick: cancel }), all || h('span'),
        h('div', { class: 'lib-meter', 'aria-hidden': 'true' }, bar));
    $('acts').append(el);
    return { set(text, frac, more) { setText(p, text); p.title = text; bar.style.width = `${Math.round(100 * (frac || 0))}%`; if (all) all.hidden = !more; }, end() { el.remove(); } };
}

// a question in a dialog -> the value of its field (true without one), or null
function question({ title, body = [], ok, field = null }) {
    const dlg = $('dlg');
    $('dlg-h').textContent = title;
    $('dlg-body').replaceChildren(...body.map(b => typeof b === 'string' ? h('p', { text: b }) : b), ...(field ? [field] : []));
    $('dlg-ok').textContent = ok;
    $('dlg-ok').disabled = false;
    dlg.returnValue = '';
    dlg.showModal();
    if (field) { field.focus(); if (field.select) field.select(); } else $('dlg-no').focus();
    return new Promise(resolve => { dlg.onclose = () => resolve(dlg.returnValue === 'ok' ? (field ? field.value : true) : null); });
}
$('dlg-no').onclick = () => $('dlg').close('');

const nameField = value => {
    const i = h('input', { type: 'text', value, maxlength: '24', 'aria-label': 'Name', spellcheck: 'false', autocomplete: 'off', required: true });
    i.oninput = () => { const at = i.selectionStart, v = D.cleanName(i.value); if (v !== i.value) { i.value = v; i.setSelectionRange(at, at); } };
    return i;
};
const NAME_HINT = 'Capitals, digits, space and + - _ #, up to 24.';

// ---- the link ----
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
                const mine = d => { clearTimeout(t); resolve(d); };
                const t = setTimeout(() => { if (waiter === mine) waiter = null; resolve(null); }, ms);
                waiter = mine;
            });
        },
    };
}

const sayUnit = (text, bad = false) => { setText($('unit-say'), text); $('unit-say').classList.toggle('bad', bad); $('unit-say').hidden = !text; };

async function connect() {
    conn.wanted = true;
    const mine = ++conn.asking;
    $('connect').disabled = true;
    $('old-link').hidden = true;
    renderNow();
    try {
        if (DEMO) {
            if (!conn.unit) {
                const { demoDrive } = await import('./drivefake.js');
                const v = [...FAULTS].find(f => /^v\d+$/.test(f));
                conn.unit = demoDrive({ now: () => performance.now(), big: params.has('big'), held: FAULTS.has('held'), unread: FAULTS.has('boot') ? 4000 : 0,
                    version: v ? Number(v.slice(1)) : undefined, faults: { loseAnswers: FAULTS.has('lose') ? 40 : 0, driveErrors: FAULTS.has('drive') ? 2 : 0,
                        corruptOnce: FAULTS.has('sum') }, others: FAULTS.has('others') ? 6e9 : 0 });
                if (FAULTS.has('failed')) conn.unit.faults.failAtLoad.add(conn.unit.list[2].number);
                conn.unit.driveDead = FAULTS.has('dead');
                conn.unit.locked = FAULTS.has('locked');
                window.demoUnit = conn.unit;
            }
            conn.name = 'the stand-in';
            await attach(conn.unit.timedLink(), mine);
            return;
        }
        if (!conn.midi) {
            sayUnit('Asking the browser for MIDI.');
            try {
                conn.midi = await navigator.requestMIDIAccess({ sysex: true });
            } catch (e) {
                sayUnit('The browser did not allow MIDI with SysEx for this page. Allow it in the site settings (the icon at the left of ' +
                    'the address), then press Connect again.', true);
                return;
            }
            conn.midi.onstatechange = portsChanged;
        }
        await choosePort(mine);
    } finally {
        if (mine === conn.asking) $('connect').disabled = false;
        render();
    }
}

const isDigitone = p => /digitone/i.test(p.name || '');
const fast = fastChannel({ conn, link: midiLink, isDigitone, say: sayUnit, after: $('connect'), sending: () => uploads.length > 0 });       // drivefast.js

async function choosePort(mine) {
    const outs = [...conn.midi.outputs.values()].filter(p => p.state !== 'disconnected'), ins = [...conn.midi.inputs.values()].filter(p => p.state !== 'disconnected');
    const sel = $('port'), keep = sel.value;
    sel.replaceChildren(...outs.map(o => h('option', { value: o.id, text: o.name })));
    sel.onchange = () => connect();
    const out = outs.find(o => o.id === keep) || outs.find(isDigitone);
    sel.hidden = !outs.length || (outs.length < 2 && !!out);
    if (!outs.length) return lose('No MIDI device found. Is the Digitone switched on and connected by USB?');
    if (!out) { sel.selectedIndex = -1; return lose('No MIDI port is named Digitone. If yours has another name, choose it in the list.'); }
    sel.value = out.id;
    const inp = ins.find(i => i.name === out.name) || ins.find(isDigitone);
    if (!inp) return lose(`${out.name} has no MIDI input this page can read. Connect it again.`);
    sayUnit(`Asking ${out.name}.`);
    try {
        await Promise.all([out.open(), inp.open()]);
    } catch (e) {
        return lose(`${out.name} could not be opened. Close Elektron Transfer and other MIDI programs, then press Connect again.`);
    }
    if (mine !== conn.asking) return;
    if (conn.inp && conn.inp !== inp) conn.inp.onmidimessage = null;
    Object.assign(conn, { out, inp, name: out.name });
    await attach(midiLink(out, inp), mine);
}

function portsChanged() {
    if (fast.moving()) return;              // it changes its USB mode and comes back
    const all = [...conn.midi.outputs.values(), ...conn.midi.inputs.values()], here = p => p && all.some(q => q.id === p.id && q.state === 'connected');
    if (conn.ready && (!here(conn.out) || !here(conn.inp))) {
        lose('The Digitone was disconnected. Connect it again to go on. Files that wait are kept.');
    } else if (!conn.ready && conn.wanted && [...conn.midi.outputs.values()].some(p => isDigitone(p) && p.state === 'connected')) {
        clearTimeout(portsChanged.t);
        portsChanged.t = setTimeout(() => { if (!conn.ready) connect(); }, 600);
    }
}

async function attach(link, mine) {
    if (conn.port) conn.port.close();
    const port = new D.Port(link);
    let first;
    try {
        first = await D.hello(port, { wait: 1200, foreignMs: 15000 });
    } catch (e) {
        if (mine !== conn.asking) return;
        lose(e.code === 'silent' ? `${conn.name[0].toUpperCase() + conn.name.slice(1)} did not answer. Close Elektron Transfer, check that the Digitone runs Digiwerk 0.7, then press Connect again.` : e.message);
        $('old-link').hidden = e.code !== 'release06';
        return;
    }
    if (mine !== conn.asking) return;
    // as many projects loaded as before, but another name: saved meanwhile, or another Digitone. Its slots tell, once they are read
    const before = known && known.generation === first.generation && (known.projectSlot !== first.projectSlot || known.projectName !== first.projectName) ? inSlots() : null;
    conn.port = port;
    conn.ready = true;
    port.onState = seen;
    seen(first);
    sayUnit('');
    render();
    try {
        await lane(async () => {
            const s = await D.untilRead(port, seen);
            if (s.putOpen && !(uploads[0] && uploads[0].resume)) await D.abort(port);
            await readSlots(port);
            await readLibrary(port);
            if (before !== null && inSlots().some((x, n) => x !== before[n] && !ownDoing(n))) otherProject();
            render();
            wasBusy = true;                     // it may have loaded its samples while the library was read
        });
        fast.attached(port);
        announce(`Connected. Project ${projectTitle()}, ${saying([...lib.samples.keys()]) || 'nothing'} on the +Drive.`);
        pump();
        editor.fetchAll();
    } catch (e) {
        if (conn.port === port) lose(e.message);
    }
}

function lose(text) {
    fast.lost();
    if (conn.port) conn.port.close();
    conn.ready = false;
    conn.port = null;
    st = null;
    sayUnit(text, true);
    render();
}

// ---- the lane: changes and reading, one after another ----
let laneTail = Promise.resolve(), laneBusy = 0;
function lane(fn) {
    laneBusy++;
    const r = laneTail.then(fn).finally(() => { laneBusy--; });
    laneTail = r.catch(() => {});
    return r;
}

async function readLibrary(port) {
    const first = !haveLib;
    const r = await D.readLibrary(port, p => {
        if (!first || p.total < 200) return;
        reading = p.done / p.total;
        setText($('now-where'), `Reading its +Drive: ${num(p.done)} of ${num(p.total)}`);
        panelNow();
    });
    lib.setLibrary(r);
    haveLib = true;
    reading = null;
    wanted.failed.clear();
    listChanged();
}

let slotsSeen = '';
async function readSlots(port) {
    lib.setSlots(await D.readSlots(port, lib));
    haveSlots = true;
    const sig = lib.slots.map(x => x.used ? `${x.n}:${x.number}:${x.state}` : '').join();
    if (sig !== slotsSeen) {
        slotsSeen = sig;
        listChanged();
    }
}

// the model brought to what the Digitone says; in the lane
// While the loader works the library's revision may move by itself, a step for each of 0.6's samples whose id it works out (the
// first load after 0.6): the library is read again once it has been still for a second. After a change that failed, at once
let wasBusy = false, doubt = false;
const still = { rev: -1, since: 0 };            // the last revision seen, and since when
async function sync(port) {
    const s = await D.status(port);
    if (s.unread) return;
    if (s.revLib !== lib.revLib && (!s.busy || doubt || lib.revLib < 0 || performance.now() - still.since >= 1000)) await readLibrary(port);
    doubt = false;
    if (s.revSlots !== lib.revSlots || s.generation !== lib.generation || s.busy || wasBusy) await readSlots(port);
    wasBusy = s.busy;
}

// the same before something that names sounds by their numbers: with the library as it is now, also while the Digitone works
async function syncAll(port) { await sync(port); if (st && st.revLib !== lib.revLib) await readLibrary(port); }

function notReady() {
    if (conn.ready && haveLib && haveSlots) return false;
    note(conn.ready ? 'The +Drive is still being read. Try again in a moment.' : 'Connect the Digitone first.', { bad: true });
    return true;
}

// a change of the user's: fn(port) in the lane, then the model brought up to date. -> whether it was done (also when only the reading after it failed)
async function act(fn) {
    if (notReady()) return false;
    const port = conn.port;
    let done = false;
    try {
        await lane(async () => { try { await fn(port); done = true; } catch (e) { doubt = true; throw e; } finally { listChanged(); await sync(port); } });
    } catch (e) {
        if (e.code === 'silent' && conn.port !== port && !done) note('The Digitone was disconnected at that moment. Look whether the last change was made.', { bad: true });
        else trouble(e, port);
    }
    return done;
}
function trouble(e, port) {
    if (e.code === 'silent') { if (conn.port === port) lose(e.message); } else if (e.code !== 'cancel') { note(e.message, { bad: true }); if (!(e instanceof D.LibError)) console.error(e); }
}

// once a second, when nothing else runs: the page follows the Digitone
setInterval(() => {
    if (!conn.ready || laneBusy || !haveLib) return;
    const port = conn.port;
    lane(() => sync(port)).catch(e => trouble(e, port));
}, 1000);

const projectKey = () => st ? st.generation : -1;        // the Digitone's project. Another number: one was loaded or made, if only the same again
const projectShown = () => lib.generation;               // the one whose slots the page shows: a moment behind, until they are read
const projectTitle = () => !st ? '' : st.projectSlot < 0 && /^(NEW PROJECT)?$/.test(st.projectName) ? 'New project' : st.projectName || 'No name';

let drawing = false, loadedProject = null, known = null;     // the project and the state that were seen last, kept while the Digitone is away
const inSlots = () => lib.slots.map(x => { const e = x.used && lib.samples.get(x.number); return x.used ? `${x.number}/${e ? `${e.sum}/${e.frames}` : ''}` : ''; });        // the sounds of the project (not by their ids: those of 0.6 get theirs later)
// a slot that holds what a change of this page put there, one whose answer never came: a file on its way, a change of slots, or its Undo
const ownDoing = n => uploads.some(j => j.number > 0 && j.number === held(n)) || undo.some(u => u.slots.some((s, i) => s === n && ((u.maybe && held(n) === u.left[i]) || (u.asked && held(n) === u.was[i].number))));
function otherProject() {
    undo.length = 0;
    fresh.clear();
    told = null;
    for (const x of Object.values(side)) x.aim = 0;
    for (const j of uploads) {                  // files on their way: their slots were the other project's, and so are those that are done
        j.batch.slots.length = j.batch.over.length = j.batch.aside.length = 0;
        if (j.slot && !j.placed) { reserved.delete(j.slot); j.slot = 0; j.batch.loaded.add(j); }
    }
    setTimeout(() => { listChanged(); editorWhere(); announce(`The Digitone has loaded the project ${projectTitle()}.`); }, 0);
}
function seen(s) {                  // every state that arrives
    if (loadedProject !== null && loadedProject !== s.generation) otherProject();       // also while it was not connected
    st = known = s;
    loadedProject = s.generation;
    if (s.revLib !== still.rev) Object.assign(still, { rev: s.revLib, since: performance.now() });
    if (!drawing) { drawing = true; setTimeout(() => { drawing = false; renderState(); panelNow(); }, 60); }
}

// ---- the top: what is on the Digitone, and where ----
let told = null;                    // what it speaks of: { sent: true, numbers, slots, kind, added } the sounds just sent or added, or { number, slot } the one chosen
const kbd = t => h('kbd', { text: t });
// "Choose the machine MULTI and turn MULT to 3"
function whereLine(slots) {
    const multi = slots[0] >= D.SLOTS, run = slots.length > 1 && slots.at(-1) - slots[0] === slots.length - 1;
    return ['Choose the machine', kbd(multi ? 'MULTI' : 'SAMPLER'), 'and turn', kbd(multi ? 'MULT' : 'SAMP'), 'to', ...(run ? [kbd(knob(slots[0])), 'up to', kbd(knob(slots.at(-1)))]
        : slots.slice(0, 3).flatMap((n, i) => [i ? 'or' : null, kbd(knob(n))])), slots.length > 3 && !run ? `and ${num(slots.length - 3)} more` : null].filter(Boolean);
}
function renderNow() {
    const on = conn.ready && st, put = (kick, title, where) => { setText($('now-kick'), kick); setText($('now-h'), title); const w = [].concat(where).filter(Boolean), sig = w.map(x => (typeof x === 'string' ? x : x.outerHTML)).join('|'); if ($('now-where').dataset.sig !== sig) { $('now-where').dataset.sig = sig; $('now-where').replaceChildren(...w.map(x => (typeof x === 'string' ? h('span', { text: x }) : x))); } };
    $('now-buttons').hidden = !!on;
    $('state').hidden = !on;
    if (!on) return put('For the machines SAMPLER and MULTI', 'Sample Library', 'Drop your sounds here, and the page says where they are on the Digitone.');
    if (!haveLib || !haveSlots || reading !== null) return put('Connected', 'One moment', 'Reading its +Drive');
    if (sending) {
        const of = sending.batch.count > 1 ? `, ${num(sending.batch.count - sending.batch.left + 1)} of ${num(sending.batch.count)}` : '';
        return put(`Sending${of}`, sending.name, `${D.sizeText((sending.frac || 0) * sending.bytes)} of ${D.sizeText(sending.bytes)}`);
    }
    const t = told;
    if (t && t.sent) {
        const all = t.numbers.map(n => lib.samples.get(n)).filter(Boolean), slots = t.slots.filter(n => t.numbers.includes(held(n)));      // (moved or undone since: not there)
        if (all.length && (slots.length || !t.added)) {
            const title = `${all.length === 1 ? `${all[0].name} is` : `${saying(t.numbers)} are`} ${t.added ? 'in this project' : 'on your Digitone'}`;
            return put(t.added ? 'Just added' : 'Just sent', title, slots.length ? whereLine(slots) : `On the +Drive. Add ${all.length === 1 ? 'it' : 'them'} to a project to play ${all.length === 1 ? 'it' : 'them'}.`);
        }
    }
    const e = t && !t.sent && lib.samples.get(t.number);
    if (e) {
        const slots = lib.slotsOf(e.number), here = slots.includes(t.slot) ? [t.slot] : slots;
        return put(slots.length ? 'In this project' : 'On the +Drive', e.name, slots.length ? whereLine(here) : 'Add it to this project to play it.');
    }
    const a = lib.slots.filter(x => x.used && x.n < D.SLOTS).length, b = lib.slots.filter(x => x.used && x.n >= D.SLOTS).length;
    put('Project', projectTitle(), a + b ? `${list([a && many(a, 'sample'), b && many(b, 'multi-sample')].filter(Boolean))}. Click one to see which knob brings it up.` : 'It has no sounds of yours yet. Drop some below.');
}

let lastKind = '', others = false;
function renderState() {
    const on = conn.ready && st, wide = (id, f) => { $(id).style.width = `${(100 * Math.max(0, Math.min(1, f || 0))).toFixed(2)}%`; };
    renderNow();
    if (!on) { lastKind = 'off'; others = false; return; }
    const waiting = uploads.reduce((a, j) => a + j.bytes, 0), some = (f, min) => (f > 0 ? Math.max(min, f) : 0);
    setText($('room-say'), `${D.sizeText(st.totalBytes - st.freeBytes)} of ${D.sizeText(st.totalBytes)}`);
    // from 0.7.1 on what dn2mk2, RIFT and Wishes have on the +Drive counts as used too, and is in no list here: more in use than our own sounds take, and nothing on its way
    if (haveLib && lib.revLib === st.revLib && !(st.busy && st.step === D.STEP.SAVING) && !st.putOpen && !st.writing && !uploads.length) others = st.totalBytes - st.freeBytes > lib.driveBytes();
    $('room-others').hidden = !others;
    setText($('sound-say'), `${D.sizeText(st.soundUsed)} of ${D.sizeText(st.soundTotal)}`);
    wide('room-bar', some(1 - st.freeBytes / st.totalBytes, 0.01));
    wide('room-wait', some(waiting / st.totalBytes, 0.01));
    wide('sound-bar', some(st.soundUsed / st.soundTotal, 0.01));
    const bad = lib.slots.filter(x => x.state === D.SLOT.BAD).length, none = lib.slots.filter(x => x.state === D.SLOT.NOROOM).length;
    let kind = 'ready', text = 'Connected', button = '';
    if (st.unread && st.drive !== D.LOCKED) { kind = 'unread'; text = 'Reading its +Drive after switching on'; }
    else if (st.held) { kind = 'held'; text = 'Its last starts did not finish loading, so SAMPLER is silent until you load the samples.'; button = 'Load the samples'; }
    else if (st.busy && st.step === D.STEP.LOADING) { kind = 'load'; text = st.total && st.done <= st.total ? `Loading ${D.sizeText(st.done)} of ${D.sizeText(st.total)}` : 'Loading samples'; }
    else if (st.busy && st.step === D.STEP.CHECKING) { kind = 'load'; text = 'Checking what it loaded'; }
    else if (st.busy && st.step === D.STEP.WAIT_DSP) { kind = 'load'; text = 'Waiting for its sound engine'; }
    else if (st.busy && st.step === D.STEP.SAVING) { kind = 'save'; text = 'Saving to the +Drive'; }
    else if (st.putOpen) { kind = 'receive'; text = 'Receiving'; }
    else if (st.busy) { kind = 'save'; text = 'Working'; }
    else if (st.driveError) { kind = 'drive'; text = D.driveSays(st, `the +Drive refused the last thing it was asked to write (${st.drive}). Switch the Digitone off and on.`).replace(/^t/, 'T'); }
    else if (bad || none) {
        kind = 'bad'; button = 'Load again';
        text = [bad && `${many(bad, 'slot')} damaged on the +Drive: send the file again.`, none && `${many(none, 'slot')} without room in the sound memory: remove others.`].filter(Boolean).join(' ');
    }
    if (kind !== lastKind) {
        if (['held', 'drive', 'bad'].includes(kind)) announce(text);
        else if (kind === 'load') announce('The Digitone is loading samples.');
        else if (lastKind === 'load') announce('The Digitone has loaded the samples.');
        lastKind = kind;
    }
    setText($('doing-say'), text);
    $('doing').className = ['held', 'drive', 'bad'].includes(kind) ? 'bad' : kind === 'ready' ? '' : 'work';
    $('load').hidden = !button;
    setText($('load'), button || 'Load the samples');
    setText($('project-name'), haveSlots ? projectTitle() + (st.projectSlot < 0 ? ', not saved yet' : '') : '');
}
$('load').onclick = () => act(port => D.loadNow(port));

// ---- the panel ----
let panel = null, reading = null;
function panelNow() {
    if (!panel) return;
    const job = sending;
    if (!conn.ready || !st) return panel.set({ mode: 'off', caption: conn.asking && $('connect').disabled ? 'Looking for the Digitone' : 'No Digitone connected' });
    if (reading !== null || !haveLib) return panel.set({ mode: 'read', frac: reading || 0, caption: 'Reading the +Drive' });
    if (job && job.outline) return panel.set({ mode: 'send', slot: job.slot ? knob(job.slot) : '  ', name: job.name.slice(0, 15), frac: job.frac || 0, ...(job.pack ? { keys: job.outline } : { cols: D.outlineColumns(job.outline) }), caption: `Sending ${job.name}` });
    if (st.busy && st.step === D.STEP.LOADING && st.total > 4e6 && !playing) return panel.set({ mode: 'busy', title: 'LOADING THE SAMPLES', frac: st.done / st.total, caption: projectTitle() });
    const t = told, first = lib.slots.find(y => y.used && y.number), number = playing && playing.number ? playing.number : t ? t.sent ? t.numbers[0] : t.number : first ? first.number : 0, e = lib.samples.get(number);
    if (!e) return panel.set({ mode: 'empty', used: new Set(), caption: lib.samples.size ? 'Choose a sound' : 'No sounds of yours yet' });
    want(e.number);
    const slots = lib.slotsOf(e.number), n = t && !t.sent && slots.includes(t.slot) ? t.slot : slots[0], o = outlines.get(e.number), p = playing && playing.number === e.number ? playing : null;
    const what = p && p.got !== null ? `Fetching ${Math.round(100 * p.got)}%` : `${isMulti(e) ? soundsText(e) : khz(e.hz)}, ${D.sizeText(2 * e.frames)}`;
    if (isMulti(e)) return panel.set({ mode: 'slot', slot: n ? knob(n) : '  ', name: e.name.slice(0, 15), right: `${e.hz}Z`, keys: o || null, lit: p ? p.key : null, caption: what });
    panel.set({ mode: 'slot', slot: n ? knob(n) : '  ', name: e.name.slice(0, 15), seconds: seconds(e), cols: o ? D.outlineColumns(o) : null, caption: what, head: p && p.at !== null ? headOf : null });
}
const headOf = () => playing && playing.at !== null ? Math.min(1, (audio.currentTime - playing.at) / playing.whole) : 0;

// ---- pictures, for what is in view ----
const outlines = new Map(), wanted = { 1: [], 2: [], ed: [], one: 0, busy: false, failed: new Set() };
function want(number) { if (!outlines.has(number)) { wanted.one = number; fetchOutlines(); } }
async function fetchOutlines() {
    if (wanted.busy) return;
    wanted.busy = true;
    try {
        for (;;) {
            const port = conn.port, need = n => lib.samples.has(n) && !outlines.has(n) && !wanted.failed.has(n);
            const n = need(wanted.one) ? wanted.one : wanted.ed.find(need) || wanted[1].find(need) || wanted[2].find(need);
            if (!port || !n) break;
            try {
                outlines.set(n, await D.readOutline(port, n));
                if (outlines.size > 4000) outlines.delete(outlines.keys().next().value);
            } catch (e) {
                if (e.code === 'silent') break;     // the next STATUS says so
                wanted.failed.add(n);
            }
            drawPicture(n);
            editor.drew(n);
            if (told && (told.number === n || (told.sent && told.numbers[0] === n)) || !told) panelNow();
        }
    } finally {
        wanted.busy = false;
    }
}
function drawPicture(number) {
    const e = lib.samples.get(number), p = playing && playing.number === number ? playing : null;
    if (e) for (const s of Object.values(side)) for (const r of s.list.rows(number)) if (r.canvas) {
        if (isMulti(e)) drawKeys(r.canvas, outlines.get(number), p && p.key);
        else drawOutline(r.canvas, outlines.get(number), p && p.got !== null ? p.got : 1, p && p.at !== null ? headOf() : null);
    }
}
// a multi-sample over its keys, from its outline (drivelib.js, keysOf): its sounds as blocks, softer ones below, a sound's own pitch bright; the
// keyboard under them. The key that sounds in the accent's colour
const BLACK = new Set([1, 3, 6, 8, 10]);
function rangeOf(o) {               // the keys to show: those in use; the outer sounds may reach over the whole keyboard, so the roots say how far
    const used = [], roots = [];
    for (let k = 0; k < 128; k++) { if (o[2 * k]) used.push(k); if (o[2 * k + 1] & 1) roots.push(k); }
    if (!used.length) return [36, 71];
    let a = Math.max(used[0], Math.min(24, ...roots)), b = Math.min(used.at(-1), Math.max(107, ...roots));
    if (b - a < 23) { const more = 23 - (b - a); a = Math.max(0, a - Math.floor(more / 2)); b = Math.min(127, a + 23); a = Math.max(0, b - 23); }
    return [a, b];
}
function drawKeys(c, o, lit = null) {
    const dpr = Math.min(2, Math.ceil(window.devicePixelRatio || 1)), W = Math.round(c.clientWidth * dpr), H = Math.round(c.clientHeight * dpr), x = c.getContext('2d');
    if (!W) return;
    if (c.width !== W || c.height !== H) { c.width = W; c.height = H; }
    x.fillStyle = '#060606';
    x.fillRect(0, 0, W, H);
    if (!o) return;
    const [lo, hi] = c.range = rangeOf(o), kw = W / (hi - lo + 1), kb = Math.round(H * 0.27), top = H - kb - 3 * dpr, at = k => Math.round((k - lo) * kw);
    let from = lo;
    for (let k = lo; k <= hi; k++) {
        const n = o[2 * k], last = k === hi || o[2 * k + 2] !== n || o[2 * k + 3] & 2;
        if (n && last) {
            const l = at(from), w = Math.max(1, at(k + 1) - l - dpr), on = lit !== null && lit >= from && lit <= k;
            for (let i = 0; i < n; i++) { const b = Math.round(top - i * top / n), t = Math.round(top - (i + 1) * top / n); x.fillStyle = on ? '#ff781f' : '#8a8a8a'; x.fillRect(l, t, w, Math.max(1, b - t - (n > 1 && n < 20 ? dpr : 0))); }
            if (!on && k > from && w > 6 * dpr) for (let q = from; q <= k; q++) if (o[2 * q + 1] & 1) { x.fillStyle = '#f2f2f2'; for (let i = 0; i < n; i++) { const b = Math.round(top - i * top / n), t = Math.round(top - (i + 1) * top / n); x.fillRect(at(q), t, Math.max(2 * dpr, Math.min(at(q + 1) - at(q) - dpr, 9 * dpr)), Math.max(1, b - t - (n > 1 && n < 20 ? dpr : 0))); } }
        }
        if (last || !n) from = k + 1;
    }
    for (let k = lo; k <= hi; k++) {
        const black = BLACK.has(k % 12);
        x.fillStyle = k === lit ? '#ff781f' : black ? '#1d1d1d' : o[2 * k] ? '#f2f2f2' : '#5a5a5a';
        x.fillRect(at(k), H - kb, Math.max(1, at(k + 1) - at(k) - dpr), black ? Math.round(kb * 0.62) : kb);
    }
}

// ---- the two sides: samples and multi-samples ----
const reserved = new Map();         // slot -> the file on its way to it
const fresh = new Set();            // the slots filled last
const undo = [];                    // the slot changes that can be undone: { project, slots, left: what they held after it, was: the marks of what they held before, run(port, project) }
const STATE = { [D.SLOT.WAITING]: 'waiting', [D.SLOT.LOADING]: 'loading', [D.SLOT.LOADED]: '', [D.SLOT.BAD]: 'damaged: send it again', [D.SLOT.MISSING]: 'not on the +Drive', [D.SLOT.NOROOM]: 'no room' };
const TROUBLE = new Set([D.SLOT.BAD, D.SLOT.MISSING, D.SLOT.NOROOM]);

// how many sounds of each kind a folder holds, with those in its folders, and how many of them the project uses -> Map(folder -> { 1: [all, used], 2: [...] })
const deep = { kids: null, where: null, map: null };
function counts() {
    const kids = lib.index();
    lib.slotsOf(0);
    if (deep.kids === kids && deep.where === lib.where) return deep.map;
    const map = new Map(), walk = n => {
        if (map.has(n)) return map.get(n);
        const r = { 1: [0, 0], 2: [0, 0] }, c = kids.get(n) || { folders: [], samples: [] };
        map.set(n, r);                          // (folders inside each other end here)
        for (const e of c.samples) { const k = r[isMulti(e) ? 2 : 1]; k[0]++; if (lib.slotsOf(e.number).length) k[1]++; }
        for (const f of c.folders) { const q = walk(f.number); for (const k of [1, 2]) { r[k][0] += q[k][0]; r[k][1] += q[k][1]; } }
        return r;
    };
    for (const n of kids.keys()) walk(n);
    return Object.assign(deep, { kids, where: lib.where, map }).map;
}

class Side {
    constructor(kind) {
        const multi = kind === D.MULTI, id = x => $(`${x}-${kind}`);
        Object.assign(this, { kind, multi, id, el: id('side'), first: multi ? D.SLOTS + 1 : 1, end: multi ? D.ALL_SLOTS : D.SLOTS, tab: 'project', folder: 0, query: '', aim: 0, maps: [], what: multi ? 'multi-sample' : 'sample' });
        this.list = new List(id('list'), {
            id: `l${kind}`, label: multi ? 'Multi-samples' : 'Samples', height: i => (multi && !i.folder ? 138 : 41), open: i => (multi && !i.folder ? 42 : 38), make: i => this.make(i), sig: i => this.sig(i),
            acts: items => this.acts(items), actsSig: i => `${conn.ready}/${this.tab}/${playing ? playing.number : ''}/${i.x ? 1 : 0}/${i.coming ? 1 : 0}`, enter: i => this.enter(i),
            play: (i, e) => { if (i.number && i.x) play(i.number, multi ? keyAt(e) : null); }, gone: items => { if (items.length && conn.ready) this.gone(items); }, rename: () => { const c = this.list.chosen(); if (c.length === 1 && c[0].x && conn.ready) rename(c[0], this); },
            up: () => this.up(), moved: () => this.moved(), seen: n => { wanted[kind] = n; if (conn.ready && n.some(x => !outlines.has(x))) fetchOutlines(); } });
        for (let b = 0; b < (multi ? 1 : D.BANKS); b++) {
            const m = new SlotMap(this.first + 128 * b, 127, multi ? 43 : 16, n => this.stateOf(n));
            this.maps.push(m);
            const count = h('i', { style: 'font-style:normal' });
            id('map').append(multi ? m.canvas : h('div', { class: 'bank' }, h('span', {}, h('b', { text: 'ABCDEFGH'[b] }), count), m.canvas));
            m.count = 127;
            m.say = count;
            m.canvas.onpointermove = e => this.saySlot(m.at(e));
            m.canvas.onpointerleave = () => this.saySlot(0);
            m.canvas.onclick = e => { const n = m.at(e); if (!n || !conn.ready) return; if (lib.slots[n].used) this.show(n); else { this.aim = n; this.refresh(); } };
        }
        for (const t of ['project', 'drive']) id(`tab-${t}`).onclick = () => this.open(t);
        id('find').oninput = () => { this.query = id('find').value.trim(); id('list').scrollTop = 0; this.list.sel.clear(); this.refresh(); };
        id('find').onkeydown = e => {
            if (e.key === 'Escape') { e.preventDefault(); this.clearSearch(); this.refresh(); }
            if ((e.key === 'ArrowDown' || e.key === 'Enter') && this.list.items.length) { e.preventDefault(); id('list').focus(); this.list.pick(this.list.items[0].key); }
        };
        id('list').addEventListener('click', e => { const b = e.target.closest('.vl-own'); if (b) { const i = this.list.of(b); if (i) this.own(i); } });
        const art = id('ico').getContext('2d'), put = (a, b, w, hh, c = '#f2f2f2') => { art.fillStyle = c; art.fillRect(a, b, w, hh); };
        id('ico').width = 20;
        id('ico').height = 14;
        if (multi) { for (let i = 0; i < 4; i++) { put(i * 5, 0, 4, 3, '#8e8e8e'); put(i * 5, 4, 4, 3, i % 2 ? '#8e8e8e' : '#f2f2f2'); } for (let i = 0; i < 7; i++) put(i * 3, 9, 2, 5); }
        else [2, 5, 9, 14, 11, 7, 9, 5, 3, 2].forEach((v, i) => put(i * 2, 7 - Math.round(v / 2), 1, v));
    }
    stateOf(n) { const x = lib.slots[n]; return reserved.has(n) ? 'wait' : !x.used ? 'free' : TROUBLE.has(x.state) ? 'bad' : fresh.has(n) ? 'new' : x.state === D.SLOT.LOADED ? 'used' : 'wait'; }
    // where the next one goes: the free slot chosen on the map, or the first after it
    next(count = 1) { return lib.freeRun(this.aim || this.first, count, new Set(reserved.keys())); }
    clearSearch() { this.query = ''; this.id('find').value = ''; }
    open(tab, folder = null) {
        if (this.tab !== tab || (folder !== null && folder !== this.folder)) { this.list.sel.clear(); this.id('list').scrollTop = 0; }
        this.tab = tab;
        if (folder !== null) this.folder = folder;
        this.clearSearch();
        this.refresh();
    }
    // a slot, or a sample of the +Drive, brought into view and chosen
    show(n) { if (this.tab !== 'project' || this.query) this.open('project'); this.list.pick(`n${n}`); }
    showSample(number) { const e = lib.samples.get(number); if (!e) return; this.open('drive', e.folder); this.list.pick(`s${number}`); }
    saySlot(n) {
        const el = this.id('slot-say');
        if (n) el.replaceChildren(h('b', { text: slotLabel(n) }), ` ${reserved.get(n) || (lib.slots[n].used ? lib.slotLabel(n) || 'no name' : 'free: click it to put the next one here')}`);
        else if (conn.ready && haveSlots) { const [a] = this.next(); el.replaceChildren(...(a ? ['The next one goes to ', h('b', { text: slotLabel(a) })] : ['No slot is free'])); }
        else el.replaceChildren();
    }

    items() {
        const words = this.query.toUpperCase().split(/\s+/).filter(Boolean), out = [];
        if (!haveLib || !haveSlots) return out;
        if (this.tab === 'project') {
            for (let n = this.first; n < this.end; n++) {
                const x = lib.slots[n], coming = reserved.get(n);
                if (!D.slotOk(n) || !(x.used || coming)) continue;
                const name = coming || lib.slotLabel(n) || 'NO NAME';
                if (words.every(w => name.includes(w) || slotLabel(n).includes(w))) out.push({ key: `n${n}`, slot: n, number: coming ? 0 : x.number, name, x: coming ? null : lib.samples.get(x.number) || null, coming: !!coming });
            }
            return out;
        }
        if (this.folder && !lib.folders.has(this.folder)) this.folder = 0;
        const r = words.length ? lib.search(this.query) : lib.sorted(this.folder), c = counts(), here = f => { const q = c.get(f.number); return !q || q[this.kind][0] > 0 || q[1][0] + q[2][0] === 0; };
        for (const f of r.folders) if (here(f)) out.push({ key: `f${f.number}`, folder: true, number: f.number, name: f.name, x: f });
        for (const e of r.samples) if (isMulti(e) === this.multi) out.push({ key: `s${e.number}`, number: e.number, name: e.name || 'NO NAME', x: e });
        return out;
    }
    refresh() {
        const on = conn.ready && haveLib && haveSlots, id = this.id, items = this.items();
        let used = 0;
        for (let n = this.first; n < this.end; n++) if (D.slotOk(n) && lib.slots[n].used) used++;
        const all = lib.count(D.MULTI), of = haveLib ? this.multi ? all : lib.samples.size - all : 0;
        setText(id('used'), num(used));
        setText(id('n-project'), haveSlots ? num(used) : '');
        setText(id('n-drive'), haveLib ? num(of) : '');
        for (const t of ['project', 'drive']) { id(`tab-${t}`).setAttribute('aria-selected', String(this.tab === t)); id(`tab-${t}`).tabIndex = 0; }
        if (this.aim && lib.slots[this.aim].used) this.aim = 0;
        this.maps.forEach((m, b) => { m.aim = this.aim >= m.first && this.aim < m.first + 127 ? this.aim : 0; m.draw(); if (!this.multi) { const k = lib.bankUsed(b); setText(m.say, k ? String(k) : ''); m.say.parentElement.parentElement.classList.toggle('has', k > 0); } });
        this.saySlot(0);
        const folder = this.folder ? lib.pathName(this.folder) : '', [n] = this.next(), one = this.multi ? 'It goes' : 'They go';
        setText(id('to'), !on ? '' : this.tab === 'drive' ? `${one} onto the +Drive only${folder ? `, into ${folder}` : ''}` : n ? `${one} onto the +Drive and into this project${this.multi ? `, as ${slotLabel(n)}` : ''}` : `${one} onto the +Drive only: every slot is used`);
        this.crumbs();
        this.list.set(items);
        const none = items.length ? '' : !on ? (conn.ready ? 'Reading the +Drive' : `Connect the Digitone to see its ${this.what}s.`) : this.query ? 'Nothing here has this in its name.'
            : this.tab === 'project' ? `This project has no ${this.what}s yet.${of ? ' Drop some above, or add some from the +Drive.' : ' Drop some above.'}` : this.folder ? 'This folder is empty.' : `There are no ${this.what}s on the +Drive yet. Drop some above.`;
        id('none').hidden = !none;
        setText(id('none'), none);
    }
    crumbs() {
        const el = this.id('crumbs'), show = this.tab === 'drive' && haveLib;
        el.hidden = !show;
        if (!show) return;
        const path = lib.path(this.folder), b = (name, n, here) => h('button', { type: 'button', text: name, 'data-folder': n, 'aria-current': here ? 'location' : null, onclick: () => this.open('drive', n) }), sig = `${this.query}/${path.map(f => f.number + f.name)}/${conn.ready}/${this.query ? this.list.items.length : 0}`;
        if (el.dataset.sig === sig) return;
        el.dataset.sig = sig;
        el.replaceChildren(h('span', {}, b('+Drive', 0, !path.length && !this.query), ...(this.query ? [h('i', { text: '/' }), h('span', { class: 'grey', text: `“${this.query}” in all folders` })] : path.flatMap((f, i) => [h('i', { text: '/' }), b(f.name, f.number, i === path.length - 1)]))),
            ...(this.query ? [] : [h('button', { class: 'small', type: 'button', text: 'New folder', disabled: !conn.ready, onclick: () => newFolder(this) })]));
    }

    // ---- a row ----
    sig(i) {
        const e = i.x;
        if (i.folder) { const c = counts().get(i.number) || { 1: [0, 0], 2: [0, 0] }; return `${e.name}/${c[this.kind]}/${conn.ready}/${this.query && e.parent}`; }
        if (this.tab === 'project') return `${i.slot}/${i.name}/${i.coming}/${lib.slots[i.slot].state}/${fresh.has(i.slot)}/${conn.ready}/${e ? 1 : 0}`;
        return `${e.name}/${this.query && e.folder}/${lib.slotsOf(i.number)}/${conn.ready}`;
    }
    make(i) {
        const e = i.x, project = this.tab === 'project', drag = conn.ready && !i.coming ? 'true' : null, path = this.query && !project ? h('small', { text: lib.pathName(i.folder ? e.parent : e.folder) }) : null;
        if (i.folder) {
            const [all, used] = (counts().get(i.number) || { 1: [0, 0], 2: [0, 0] })[this.kind], what = all ? `${many(all, this.what)}${used ? `, ${all === 1 ? '' : used === all ? 'all ' : `${num(used)} `}in this project` : ''}` : 'empty';
            return { el: h('div', { class: 'row dir', draggable: drag, 'data-folder': i.number, 'aria-label': `Folder ${e.name}, ${what}` }, h('i', { 'aria-hidden': 'true' }),
                h('button', { class: 'vl-open', type: 'button', tabindex: '-1', title: `Open ${e.name}`, role: 'gridcell' }, h('b', { text: e.name })), path || h('span'), h('span', { class: 's', role: 'gridcell', text: what })) };
        }
        const canvas = h('canvas'), slots = project ? [i.slot] : lib.slotsOf(i.number), state = i.coming ? 'on its way' : project ? STATE[lib.slots[i.slot].state] || '' : '', bad = project && !i.coming && TROUBLE.has(lib.slots[i.slot].state), is = project && fresh.has(i.slot);
        const wave = h('button', { class: 'vl-wave', type: 'button', tabindex: '-1', disabled: !e, 'aria-label': `Play ${i.name}`, title: this.multi ? 'Click a key to hear it' : 'Play' }, canvas), name = h('b', { text: i.name, title: i.name }), mark = is ? h('em', { class: 'new caps', text: 'New' }) : null;
        const label = `${project ? `${slotLabel(i.slot)}, ` : ''}${i.name}${e ? `, ${this.multi ? soundsText(e) : D.timeText(seconds(e))}` : ''}${state ? `, ${state}` : ''}${!project && slots.length ? `, in ${slots.map(slotLabel).join(', ')}` : ''}`;
        const add = project ? null : e.kind > D.MULTI ? h('span', { class: 's', text: 'from a later version' })
            : h('button', { class: `vl-own${slots.length ? '' : ' add'}`, type: 'button', tabindex: '-1', disabled: !conn.ready, text: slots.length ? slots.length > 1 ? `${knob(slots[0])} +${slots.length - 1}` : this.multi ? `MULT ${knob(slots[0])}` : slotLabel(slots[0]) : 'Add', title: slots.length ? `In this project: ${slots.map(slotLabel).join(', ')}` : 'Add it to this project' });
        const draw = () => { if (e) drawPicture(i.number); };
        if (!this.multi) {
            const time = h('span', { class: `s${bad ? ' bad' : ''}`, role: 'gridcell', text: state || (e ? D.timeText(seconds(e)) : '') });
            const el = project ? h('div', { class: 'row at', draggable: drag, 'data-slot': i.slot, 'aria-label': label }, h('span', { class: 'n', role: 'gridcell', text: slotLabel(i.slot) }), h('span', { role: 'gridcell' }, wave), h('span', { class: 'name', role: 'gridcell' }, name, mark), time)
                : h('div', { class: 'row on', draggable: drag, 'aria-label': label }, h('span', { role: 'gridcell' }, wave), h('span', { class: 'name', role: 'gridcell' }, name, path), time, h('span', { role: 'gridcell' }, add));
            return { el, canvas, draw };
        }
        const no = project ? [h('span', { class: 'caps', text: 'MULT' }), h('strong', { class: i.slot - D.SLOTS > 99 ? 'long' : '', text: String(i.slot - D.SLOTS) })] : [add], foot = h('div', { class: 'in', role: 'gridcell' }, h('div', { class: 't' }, name, mark, path, h('span', { class: bad ? 'bad' : '', text: state && !(e && state === '') ? state : e ? `${soundsText(e)}, ${D.sizeText(2 * e.frames)}` : '' })), wave);
        return { el: h('div', { class: `card-row${is ? ' is-new' : ''}`, draggable: drag, 'data-slot': project ? i.slot : null, 'aria-label': label }, h('div', { class: 'card' }, h('div', { class: 'no', role: 'gridcell' }, ...no), foot)), canvas, foot, draw };
    }

    // ---- what can be done with the chosen ----
    acts(items) {
        const b = (text, fn, first = false) => h('button', { class: `small${first ? ' first' : ''}`, type: 'button', text, disabled: !conn.ready, onclick: fn }), project = this.tab === 'project', one = items.length === 1 ? items[0] : null;
        if (!one) return [h('span', { text: `${num(items.length)} chosen` }), !project && b('Add to the project', () => this.add(items), true), !project && b('Move', () => moveTo(items, this)), b(project ? 'Remove' : 'Delete', () => this.gone(items))].filter(Boolean);
        if (one.folder) return [b('Open', () => this.open('drive', one.number), true), b('Add all to the project', () => this.add([one])), b('Rename', () => rename(one, this)), b('Move', () => moveTo([one], this)), b('Delete', () => this.gone([one]))];
        if (one.coming) return [h('span', { text: 'On its way to the Digitone' })];
        const e = one.x, on = playing && playing.number === one.number;
        if (!e) return [b('Move', () => moveSlot(one.slot, this)), b('Remove', () => this.gone([one])), !this.multi && h('span', { text: 'Send the same file again to bring it back' })].filter(Boolean);
        return [this.multi ? b('Edit', () => editMulti(e, one.slot), true) : b(on ? 'Stop' : 'Play', () => play(one.number)), b('Rename', () => rename(one, this)), b('Move', () => (project ? moveSlot(one.slot, this) : moveTo([one], this))),
            !this.multi && b('Save as WAV', () => saveWav(e)), b(project ? 'Remove' : 'Delete', () => this.gone([one]))].filter(Boolean);
    }
    moved() { const c = this.list.chosen(), i = c.length === 1 ? c[0] : null; if (i && i.x && !i.folder) { told = { number: i.number, slot: i.slot || 0 }; const o = side[this.multi ? 1 : 2]; if (o) o.list.clear(); } renderNow(); panelNow(); }
    enter(i) {
        if (!i || !conn.ready) return;
        if (i.folder) return this.open('drive', i.number);
        if (!i.x) return;
        if (this.tab === 'drive') return this.own(i);
        if (this.multi) editMulti(i.x, i.slot); else play(i.number);
    }
    // the button at the end of a row on the +Drive: to its slot, or into the project
    own(i) { if (!i.x || i.x.kind > D.MULTI) return; const s = lib.slotsOf(i.number); if (s.length) this.show(s[0]); else this.add([i]); }
    up() { if (this.tab !== 'drive') return; if (this.query) { this.clearSearch(); return this.refresh(); } if (this.folder) { const was = this.folder; this.open('drive', (lib.folders.get(was) || { parent: 0 }).parent); this.list.pick(`f${was}`); } }
    // the samples of some rows, those inside chosen folders too, of this side's kind
    samples(items) {
        const out = new Set();
        for (const i of items) if (i.folder) lib.under(i.number).samples.map(n => lib.samples.get(n)).filter(e => isMulti(e) === this.multi).sort(D.byName).forEach(e => out.add(e.number)); else if (i.number) out.add(i.number);
        return [...out];
    }
    add(items) {
        const all = this.samples(items), rest = all.filter(n => !lib.slotsOf(n).length);
        if (!all.length) return note(`There is no ${this.what} in there.`, { bad: true });
        if (!rest.length) return note(all.length === 1 ? 'It is in this project already.' : 'They are all in this project already.');
        return putIntoProject(rest, this.aim || this.first);
    }
    gone(items) { if (this.tab === 'project') emptySlots(items.filter(i => !i.coming).map(i => i.slot)); else deleteFrom(items, this); }
}
const side = {};
function listChanged() { if (editor) editorWhere(); for (const s of Object.values(side)) s.refresh(); renderNow(); }

// ---- the project's slots ----
// a slot that was pointed at (a file dropped on it, the editor opened for it), with the project and what it held then: files take a while to be read,
// and an editor can stay open for an hour. It is filled only while it is still what it was
const held = n => (lib.slots[n].used ? lib.slots[n].number : -1);
const pointed = n => (n ? { slot: n, project: projectShown(), held: held(n) } : null);
const stillThere = p => !!p && p.project === projectKey() && p.project === projectShown() && held(p.slot) === p.held && !reserved.has(p.slot);

// a sound as it was met. A number alone does not say which: it is given again once its sound was deleted
const markOf = n => { const e = n > 0 ? lib.samples.get(n) : null; return { number: n, kind: e ? e.kind : 0, id: e ? e.id : 0, sum: e ? e.sum : 0, frames: e ? e.frames : 0 }; };
// a mark, or an entry of the library from before -> its entry now, or null
const stillIs = m => { const e = m && m.number > 0 && lib.samples.get(m.number); return e && e.kind === m.kind && e.frames === m.frames && (e.id && m.id ? e.id === m.id : e.sum === m.sum) ? e : null; };

const LOADED = 'A project was loaded on the Digitone meanwhile, so what arrived after that is on the +Drive only.';
const NOT_HERE = 'A project was loaded on the Digitone since. That change cannot be undone here.';
// a change that went into another project: it was loaded in the few milliseconds between the page's last look and the change. What it held there is not
// known here; its file on the +Drive still has it
const astrayText = (slots, all = slots) => {
    const before = all.indexOf(slots[0]), rest = all.length - before - slots.length;
    return `${projectTitle()} was loaded on the Digitone at that very moment, so the change went into it: ${slotRange(slots)}.${st && st.projectSlot >= 0 ? ' To have it as it was, load it again on the Digitone before you save it.' : ''}${before > 0 ? ` ${many(before, 'slot')} had been changed in the project before.` : ''}${rest > 0 ? ` ${many(rest, 'slot')} ${rest === 1 ? 'was' : 'were'} not changed.` : ''}`;
};

// a change of slots: refused when the Digitone has meanwhile loaded another project or changed them itself. fn(port, project, tried) -> the slots it changed in
// another project (drivelib.js, assign); left: what they hold after it; back(slots, marks of what they held) -> the fn that undoes it, or null. One that stops on
// its way (many slots go in several messages) can be undone as far as it came
async function changeSlots(slots, fn, left, back, text) {
    const project = projectShown(), before = slots.map(held), was = before.map(markOf);
    let entry = null, astray = [];
    const tried = [], sure = () => tried.length - (tried.length % D.ASSIGN_GROUP || D.ASSIGN_GROUP);          // how many are changed for certain when the last message was not answered
    const keep = (part, maybe) => {                                 // at once: the next answer may come from another project
        const at = part.map(n => slots.indexOf(n)), run = part.length && loadedProject === project && back(part, at.map(i => was[i]));
        if (run) entry = remember({ project, slots: part, left: at.map(i => left[i]), was: at.map(i => was[i]), run, maybe });
    };
    const ok = await act(async port => {
        await syncAll(port);
        if (projectKey() !== project || slots.some((n, i) => held(n) !== before[i]))
            throw new D.LibError('The project changed on the Digitone meanwhile. Nothing was done.', 'changed');
        try { astray = await fn(port, project, tried); } catch (e) { keep(e.code === 'status' ? tried.slice(0, sure()) : tried, true); throw e; }      // (refused: the last message did nothing)
        if (!astray.length) keep(slots, false);
    });
    if (astray.length) note(astrayText(astray, slots), { bad: true });
    if (!ok && entry && sure() > 0) note(`${num(sure())} of ${many(slots.length, 'slot')} were changed before that.`, { bad: true, action: undoButton(entry) });
    if (!ok || astray.length) return false;
    if (loadedProject !== project) { note('A project was loaded on the Digitone right after that. The change was made in the one before.', { bad: true }); return false; }
    note(text, entry ? { action: undoButton(entry) } : {});
    return true;
}
const undoButton = u => ['Undo', () => !notReady() && undoIt(u).then(r => { if (r === 'none') note('That change was never made, so there is nothing to undo.'); })];
function remember(u) { undo.push(u); return u; }
async function undoIt(u) {
    if (notReady()) return;
    if (u.project !== projectKey()) return note(NOT_HERE, { bad: true });
    if (!undo.includes(u)) return note('That was undone already.');
    const at = undo.indexOf(u);
    undo.splice(at, 1);
    let astray = [], why = '', later = false, none = false;
    const ok = await act(async port => {
        try {
            await syncAll(port);
            if (projectKey() !== u.project) throw new D.LibError(NOT_HERE, 'changed');
            const todo = u.slots.map((n, i) => i).filter(i => held(u.slots[i]) !== u.was[i].number), since = todo.filter(i => held(u.slots[i]) !== u.left[i]).map(i => u.slots[i]);
            if (!todo.length) { none = true; return; }              // undone the last time, with only the answer lost; or it was never done (maybe)
            later = since.length > 0 && undo.slice(at).some(x => x.slots.some(n => since.includes(n)));         // by a change that can be undone itself
            if (since.length) throw new D.LibError(`${slotRange(since)} ${since.length > 1 ? 'were' : 'was'} changed again since. Nothing was undone.${later ? ' Undo the later change first.' : ''}`, 'changed');
            astray = await u.run(port, u.project, todo);
        } catch (e) { why = e.code || 'error'; throw e; }
    });
    if (astray.length) return note(astrayText(astray, u.slots), { bad: true });
    if (ok && none && u.maybe) return 'none';
    if (ok) return announce('Undone.');
    if ((why === 'changed' && !later) || u.project !== loadedProject) return;
    if (!later) Object.assign(u, { maybe: false, asked: true });  // (it was asked for: when there is nothing left to do the next time, it is done, and not the one before it)
    undo.splice(Math.min(at, undo.length), 0, u);                 // it did not get there, or it has to wait: it keeps its place
    if (!later) note(`${slotRange(u.slots)}: the Undo may not have arrived.`, { bad: true, action: undoButton(u) });
}
async function undoLast() {
    if (notReady()) return;
    await laneTail;                                                 // the last change may still wait for its turn: it is the one that is meant
    for (let u; (u = undo.at(-1)); ) if ((await undoIt(u)) !== 'none') return;        // (one that turns out never to have been made: the one before it)
    note('There is no change of the slots to undo.');
}
document.addEventListener('keydown', e => {
    if ((e.metaKey || e.ctrlKey) && !e.shiftKey && e.key.toLowerCase() === 'z' && !editor.on && !(e.target.closest && e.target.closest('input, dialog'))) { e.preventDefault(); undoLast(); }
});

// what a change replaced can be put back, unless a sample is gone. was: the marks of what the slots held; todo: which of them have not got it back yet
const putBack = (slots, was) => (was.some(m => m.number === 0) ? null : (port, project, todo) => {
    const gone = todo.find(i => was[i].number > 0 && !stillIs(was[i]));
    if (gone !== undefined) throw new D.LibError(`What ${slotLabel(slots[gone])} held is not on the +Drive any more, so it cannot be put back.`, 'changed');
    return D.assign(port, todo.map(i => [slots[i], Math.max(0, was[i].number)]), project);
});

// samples into slots: the first into slot `first` (over what is there, if replace) or the next free one, the others into the next free ones
async function putIntoProject(numbers, first, replace = false) {          // replace: over what `first` holds (a sound dropped on it)
    const kind = D.slotKind(first), s = side[kind];
    numbers = numbers.filter(n => lib.samples.has(n) && lib.samples.get(n).kind === kind);
    if (!numbers.length || notReady()) return;
    if (replace && reserved.has(first)) return note(`${slotLabel(first)} waits for a file that is on its way.`, { bad: true });
    const slots = replace ? lib.freeSlots(first, numbers.length, new Set(reserved.keys()), true) : lib.freeRun(first, numbers.length, new Set(reserved.keys()));
    if (slots.length < numbers.length) return note(`${saying(numbers)} chosen, but the project has only ${many(slots.length, 'free slot')} for ${numbers.length > 1 ? 'them' : 'it'}.`, { bad: true });
    const pairs = slots.map((n, i) => [n, numbers[i]]), needs = lib.soundBytes(pairs);
    if (needs > st.soundTotal) return note(`The project's sounds would need ${D.sizeText(needs)}. The sound memory holds ${D.sizeText(st.soundTotal)}.`, { bad: true });
    const old = replace && lib.slots[slots[0]].used ? lib.slotLabel(slots[0]) : '', e = lib.samples.get(numbers[0]);
    const text = numbers.length === 1 ? `${e.name} is in ${slotLabel(slots[0])}${old ? `, where ${old} was` : ''}.` : `${saying(numbers)} are in ${slotRange(slots)}${old ? `. ${old} was in ${slotLabel(slots[0])}` : ''}.`;
    if (!(await changeSlots(slots, (port, project, tried) => D.assign(port, pairs, project, tried), numbers, putBack, text))) return;
    fresh.clear();
    slots.forEach(n => fresh.add(n));
    told = { sent: true, added: true, numbers, slots, kind };
    if (s.tab === 'project') s.list.reveal(`n${slots[0]}`);
    listChanged();
    renderState();
    panelNow();
}
function emptySlots(slots) {
    slots = slots.filter(n => lib.slots[n].used);
    if (!slots.length) return;
    const one = slots.length === 1 ? lib.slotLabel(slots[0]) || 'It' : '', kept = slots.every(n => lib.slots[n].number);
    return changeSlots(slots, (port, project, tried) => D.assign(port, slots.map(n => [n, 0]), project, tried), slots.map(() => -1), putBack, `${one ? `${one} is` : `${num(slots.length)} are`} out of this project.${kept ? ` ${one ? 'It stays' : 'They stay'} on the +Drive.` : ''}`);
}
function swapSlots(a, b) {
    if (a === b) return;
    if (D.slotKind(a) !== D.slotKind(b)) return note('Samples stay in the banks A to H, multi-samples in their own slots.', { bad: true });
    if (reserved.has(a) || reserved.has(b)) return note(`${slotLabel(reserved.has(a) ? a : b)} waits for a file that is on its way.`, { bad: true });
    const swap = (port, project, tried) => D.swap(port, a, b, project, tried), s = side[D.slotKind(a)], text = lib.slots[b].used ? `${lib.slotLabel(a) || slotLabel(a)} is in ${slotLabel(b)} now, ${lib.slotLabel(b) || 'the other one'} in ${slotLabel(a)}.` : `${lib.slotLabel(a) || 'It'} is in ${slotLabel(b)} now.`;
    return changeSlots([a, b], swap, [held(b), held(a)], () => (port, project) => D.swap(port, a, b, project), text).then(ok => { if (ok && s.tab === 'project') { fresh.delete(a); s.show(b); } });
}
// "B12", "b 012", "MULT 3", "3" -> a slot of this kind, or 0
function slotOf(text, multi) {
    const m = /^\s*(?:MULT\s*|M(?=\d)|([A-H])\s*)?0*(\d{1,3})\s*$/i.exec(text), k = m ? Number(m[2]) : 0;
    if (!m || k < 1 || k > 127 || (multi ? m[1] : !m[1])) return 0;
    return multi ? D.SLOTS + k : 'ABCDEFGH'.indexOf(m[1].toUpperCase()) * 128 + k;
}
async function moveSlot(n, s) {
    const i = h('input', { type: 'text', value: s.multi ? knob(n) : slotLabel(n), maxlength: '8', 'aria-label': 'Slot', spellcheck: 'false', autocomplete: 'off', required: true }), say = h('p', { class: 'grey', role: 'status' }), name = lib.slotLabel(n) || slotLabel(n);
    const look = () => { const to = slotOf(i.value, s.multi); $('dlg-ok').disabled = !to || to === n; setText(say, !to ? (s.multi ? 'A number from 1 to 127.' : 'A bank from A to H and a number from 1 to 127, as B12.') : to === n ? 'It is there now.' : lib.slots[to].used ? `${slotLabel(to)} holds ${lib.slotLabel(to) || 'another one'}. They change places.` : `${slotLabel(to)} is free.`); };
    i.oninput = look;
    const asked = question({ title: s.multi ? `Which MULT number should ${name} have?` : `Which slot should ${name} go to?`, ok: 'Move', field: i, body: [say] });
    look();
    const v = await asked, to = v ? slotOf(v, s.multi) : 0;
    s.id('list').focus();
    if (to && to !== n) swapSlots(n, to);
}

// ---- the +Drive's changes ----
async function rename(i, s) {
    const e = i.x, v = await question({ title: i.folder ? 'Rename the folder' : `Rename the ${s.what}`, ok: 'Rename', field: nameField(e.name), body: [h('p', { class: 'grey', text: NAME_HINT })] }), name = D.cleanName(v).trim();
    s.id('list').focus();
    if (!v || !name || name === e.name) return;
    await act(async port => {
        if (i.folder) { await D.rendir(port, i.number, name); lib.folderSet({ ...lib.folders.get(i.number), name }); } else { await D.rename(port, i.number, name); lib.renamed(i.number, name); }
    });
    s.list.reveal(i.key);
}
async function newFolder(s) {
    const parent = s.folder, v = await question({ title: 'New folder', ok: 'Make it', field: nameField(''), body: [h('p', { class: 'grey', text: `In ${lib.pathName(parent) || '+Drive'}. ${NAME_HINT}` })] }), name = D.cleanName(v).trim();
    if (!v || !name) return;
    let n = 0;
    if (await act(async port => { n = await D.mkdir(port, parent, name); lib.folderSet({ number: n, parent, name }); })) { s.refresh(); s.id('list').focus(); s.list.pick(`f${n}`); }
}
// folders and samples into a folder
async function moveInto(items, folder) {
    const samples = items.filter(i => !i.folder && lib.samples.has(i.number) && lib.samples.get(i.number).folder !== folder).map(i => i.number), folders = items.filter(i => i.folder && i.number !== folder && lib.folders.get(i.number).parent !== folder).map(i => i.number);
    if (folders.some(f => lib.path(folder).some(p => p.number === f))) return note('A folder cannot go into itself.', { bad: true });
    if (!samples.length && !folders.length) return;
    const ok = await act(async port => {
        if (samples.length) { await D.file(port, folder, samples); lib.filed(folder, samples); }
        for (const f of folders) { await D.mvdir(port, f, folder); lib.folderSet({ ...lib.folders.get(f), parent: folder }); }
    });
    if (ok) note(`${list([folders.length && many(folders.length, 'folder'), samples.length && saying(samples)].filter(Boolean))} moved to ${lib.pathName(folder) || '+Drive'}.`);
}
async function moveTo(items, s) {
    const shut = new Set(items.filter(i => i.folder).flatMap(i => lib.under(i.number).folders)), sel = h('select', { size: '12', 'aria-label': 'Folder' }, h('option', { value: '0', text: '+Drive (no folder)' }));
    const walk = (n, depth, done) => { for (const f of lib.sorted(n).folders) if (!shut.has(f.number) && !done.has(f.number)) { done.add(f.number); sel.append(h('option', { value: f.number, text: `${'\u00a0\u00a0\u00a0'.repeat(depth)}${f.name}` })); walk(f.number, depth + 1, done); } };
    walk(0, 1, new Set());
    sel.value = String(s.folder);
    sel.ondblclick = () => $('dlg').close('ok');
    sel.onkeydown = e => { if (e.key === 'Enter') { e.preventDefault(); $('dlg').close('ok'); } };
    const v = await question({ title: items.length === 1 ? `Which folder should ${items[0].name} go to?` : `Which folder should these ${items.length} go to?`, ok: 'Move', field: sel });
    s.id('list').focus();
    if (v !== null) moveInto(items, Number(v));
}
async function deleteFrom(items, s, before = false) {          // before: the version before one that was changed
    const folders = [], inside = new Set();
    for (const i of items) if (i.folder) { const u = lib.under(i.number); u.samples.forEach(n => inside.add(n)); for (const f of u.folders) if (!folders.includes(f)) folders.push(f); } else inside.add(i.number);
    const numbers = [...inside], marks = numbers.map(markOf), slots = numbers.flatMap(n => lib.slotsOf(n)).sort((a, b) => a - b), one = items.length === 1 ? items[0].name : '', it = numbers.length === 1 ? 'it' : 'them';
    const what = list([folders.length && many(folders.length, 'folder'), numbers.length && saying(numbers)].filter(Boolean)), body = [];
    if (one && folders.length) body.push(`This deletes ${what}.`);
    if (numbers.length) {
        if (slots.length) body.push(`This project uses ${numbers.length === 1 ? 'it' : 'some of them'}: ${list(slots.map(slotLabel), 12)} will be missing.`);
        else body.push(`This project, ${projectTitle()}, does not use ${it}.`);
        body.push(`Other projects that use ${it} will miss ${it} too. This page can only check the project that is loaded.`);
        if (before) body.push('If this project uses the new version now, save it on the Digitone first: as it was saved last, it still asks for this one.');
        body.push(`This cannot be undone here.${s.multi || numbers.some(n => isMulti(lib.samples.get(n))) ? ' A multi-sample sent again is a new one: put it into the projects that miss it.' : ' Sending the same files again, with the same settings, brings them back.'}`);
    }
    const ok = await question({ title: one ? `Delete ${one} from the +Drive?` : `Delete ${what} from the +Drive?`, ok: 'Delete', body });
    s.id('list').focus();
    if (!ok) return;
    let stop = false;
    const big = numbers.length + folders.length > 200 ? activity(() => { stop = true; }) : null;
    await act(async port => {
        await syncAll(port);
        for (let k = 0; k < numbers.length && !stop; k += D.NUMBER_GROUP) {
            const g = numbers.slice(k, k + D.NUMBER_GROUP).filter((n, i) => stillIs(marks[k + i]));      // the very ones the question was about
            if (!g.length) continue;
            await D.remove(port, g);
            lib.removed(g);
            for (const n of g) { outlines.delete(n); ids.delete(n); }
            if (big) big.set(`Deleting: ${num(Math.min(numbers.length, k + g.length))} of ${num(numbers.length)}`, (k + g.length) / numbers.length);
        }
        for (const f of stop ? [] : folders) { await D.rmdir(port, f); lib.folderGone(f); }
    });
    if (big) big.end();
}
$('clear').onclick = async () => {
    const ok = await question({ title: 'Empty the +Drive library?', ok: 'Empty it', body: [`This deletes all ${saying([...lib.samples.keys()]) || 'samples'} and ${many(lib.folders.size, 'folder')} from the +Drive. Every project that uses them will miss them.`,
        'This cannot be undone here. Projects and presets themselves are not deleted, and samples of other firmwares stay.'] });
    if (!ok) return;
    stopSending();
    if (await act(port => D.clearAll(port))) { outlines.clear(); ids.clear(); zoneTables.clear(); zoneSounds.clear(); edits.clear(); told = null; for (const s of Object.values(side)) s.open(s.tab, 0); }
};
$('reread').onclick = () => act(async port => { outlines.clear(); ids.clear(); wanted.failed.clear(); for (const s of Object.values(side)) s.list.els.forEach(r => { r.sig = ''; }); lib.revLib = lib.revSlots = -1; await sync(port); });

// ---- sounds of this session: prepared here or fetched, the most recent up to 150 MB ----
const sounds = new Map();           // id/frames -> { frames, hz, id, ... }
function keepSound(p) {
    const k = `${p.id}/${p.frames.length}`;
    sounds.delete(k);
    sounds.set(k, p);
    let b = 0;
    for (const x of sounds.values()) b += 2 * x.frames.length;
    for (const [q, x] of sounds) { if (b <= 150e6 || q === k) break; b -= 2 * x.frames.length; sounds.delete(q); }
}
const ids = new Map();              // number -> the id of one the library has none for yet, once it was fetched
const heard = number => { const e = lib.samples.get(number); return e && sounds.get(`${e.id || ids.get(number)}/${e.frames}`); };
function keepFetched(e, frames) { const s = { frames, hz: e.hz, id: D.idOf(frames) }; ids.set(e.number, s.id); keepSound(s); return s; }

let audio = null, playing = null;   // { number, got (fetched 0..1) or null, at (its start) or null, whole (seconds), node, ctl }
const FIRST_SECONDS = 10;
function sounding() { audio = audio || new AudioContext(); audio.resume(); return audio; }

function stopPlay() {
    const p = playing;
    if (!p) return;
    playing = null;
    p.ctl.abort();
    if (p.node) { p.node.onended = null; try { p.node.stop(); } catch (e) { /* ended */ } }
    if (p.number) drawPicture(p.number);
    playChanged();
}
function playChanged() { for (const s of Object.values(side)) s.list.render(); if (editor.on) editor.tray.render(); panelNow(); }

// the key and the loudness under the pointer on a multi-sample's picture -> [key, velocity] or null
function keyAt(e) {
    const c = e && e.target.closest && e.target.closest('.vl-wave'), v = c && c.querySelector('canvas'), b = v && v.getBoundingClientRect();
    if (!b || !e.clientX || !v.range) return null;
    const [lo, hi] = v.range, y = (e.clientY - b.top) / (b.height * 0.73);
    return [Math.max(lo, Math.min(hi, lo + Math.floor((e.clientX - b.left) / b.width * (hi - lo + 1)))), y > 1 ? 100 : Math.max(1, Math.min(127, Math.round(127 * (1 - y))))];
}
async function play(number, at = null) {
    const again = playing && playing.number === number, e = lib.samples.get(number);
    const other = again && at && playing.key !== at[0];             // another key of a multi-sample: that one now
    stopPlay();
    if ((again && !other) || !e) return;
    if (isMulti(e)) return playMulti(e, at);
    const p = playing = { number, got: null, at: null, whole: seconds(e), node: null, ctl: new AbortController() };
    sounding();
    playChanged();
    let s = heard(number);
    if (!s) {
        if (!conn.ready) return stopPlay();
        const most = FIRST_SECONDS * e.hz;
        p.got = 0;
        try {
            const frames = await D.readFrames(conn.port, e, x => { p.got = x.done / e.frames; drawPicture(number); panelNow(); }, { most, signal: p.ctl.signal });
            s = frames.length === e.frames ? keepFetched(e, frames) : { frames, hz: e.hz };
            if (frames.length < e.frames && playing === p) announce(`The first ${FIRST_SECONDS} seconds of ${e.name}`);
        } catch (x) {
            if (playing === p) stopPlay();
            return trouble(x, conn.port);
        }
        if (playing !== p) return;
        p.got = null;
    }
    sound(p, s);
}
// a multi-sample of the library: the sound that a key plays (at null: one in the middle), its first seconds
const zoneTables = new Map(), zoneSounds = new Map(), turns = new Map();       // its id -> its zones; id/zone -> the frames fetched, the last few
async function playMulti(e, at) {
    const p = playing = { number: e.number, got: 0, at: null, whole: 1, node: null, ctl: new AbortController(), key: null };
    sounding();
    playChanged();
    if (!conn.ready) return stopPlay();
    const port = conn.port, signal = p.ctl.signal;
    try {
        if (!zoneTables.has(e.id)) {
            const z = await D.readZones(port, e, () => {}, { signal });
            if (!z) throw new D.LibError(`${e.name}: its keys cannot be read. Send it again.`, 'format');
            zoneTables.set(e.id, z);
        }
        const zones = zoneTables.get(e.id), has = k => zones.some(z => z.lo <= k && k <= z.hi), [near, vel] = at || [60, 100];
        const k = [...Array(128).keys()].filter(has).sort((a, b) => Math.abs(a - near) - Math.abs(b - near))[0], turn = turns.get(`${e.id}/${k}`) || 0, i = pickZone(zones, k, vel, turn, Math.floor(Math.random() * 255));
        turns.set(`${e.id}/${k}`, turn + 1);
        if (playing !== p) return;
        if (i < 0 || (at && k !== near)) return stopPlay();         // nothing on this key
        p.key = k;
        const z = zones[i], id = `${e.id}/${i}`;
        if (!zoneSounds.has(id)) {
            zoneSounds.set(id, await D.readFrames(port, e, x => { p.got = x.done / x.total; drawPicture(e.number); panelNow(); }, { from: z.at / 2, most: Math.min(z.frames, Math.ceil(FIRST_SECONDS * 48000 * z.rate)), signal }));
            if (zoneSounds.size > 24) zoneSounds.delete(zoneSounds.keys().next().value);
        }
        if (playing !== p) return;
        p.got = null;
        const speed = z.rate * 2 ** ((k - 60) * z.track / 12), frames = zoneSounds.get(id);
        p.whole = frames.length / 48000 / speed;
        sound(p, { frames, hz: 48000 }, { speed, gain: z.gain });
        drawPicture(e.number);
    } catch (x) {
        if (playing === p) stopPlay();
        trouble(x, port);
    }
}
function sound(p, s, { speed = 1, gain = 1 } = {}) {
    let buf;
    try {
        buf = audio.createBuffer(1, s.frames.length, s.hz);
    } catch (e) {
        stopPlay();
        return note(`This browser cannot play a sample at ${khz(s.hz)}.`, { bad: true });
    }
    const ch = buf.getChannelData(0);
    for (let i = 0; i < ch.length; i++) ch[i] = s.frames[i] / 32768;
    p.node = audio.createBufferSource();
    p.node.buffer = buf;
    p.node.playbackRate.value = speed;
    const level = audio.createGain();
    level.gain.value = Math.min(1, gain);
    p.node.connect(level).connect(audio.destination);
    p.node.onended = () => { if (playing === p) stopPlay(); };
    p.node.start();
    p.at = audio.currentTime;
    panelNow();
    const step = () => { if (playing !== p) return; if (p.number && p.key === undefined) drawPicture(p.number); requestAnimationFrame(step); };
    step();
}

async function saveWav(e) {
    const ctl = new AbortController();
    let s = heard(e.number);
    if (!s) {
        const a = activity(() => ctl.abort()), port = conn.port;
        try {
            const frames = await D.readFrames(port, e, p => a.set(`Fetching ${e.name}: ${D.sizeText(2 * p.done)} of ${D.sizeText(2 * p.total)}`, p.done / p.total), { signal: ctl.signal });
            s = keepFetched(e, frames);
        } catch (x) {
            return trouble(x, port);
        } finally {
            a.end();
        }
    }
    if (e.id ? s.id !== e.id : D.sumOf(s.frames) !== e.sum) note(`${e.name} is damaged on the +Drive. The file has what is left of it.`, { bad: true });
    const url = URL.createObjectURL(new Blob([D.wavOf(s.frames, s.hz)], { type: 'audio/wav' }));
    h('a', { href: url, download: `${e.name || 'SAMPLE'}.wav` }).click();
    setTimeout(() => URL.revokeObjectURL(url), 60000);
}

// ---- files in ----
const AUDIO = /\.(wav|wave|aif|aiff|aifc|flac|mp3|ogg|oga|opus|m4a|aac|caf)$/i, ascii4 = (b, at = 0) => String.fromCharCode(...b.subarray(at, at + 4));

// a File -> decoded audio at the file's own rate, where the page can tell it
async function decode(file) {
    const bytes = new Uint8Array(await file.arrayBuffer()), id = ascii4(bytes);
    if (id === 'RIFF' && ascii4(bytes, 8) === 'WAVE') { try { return fromWav(parseWav(bytes)); } catch (e) { /* the browser may read it */ } }
    if (id === 'FORM') { try { return parseAiff(bytes); } catch (e) { /* likewise */ } }
    const rate = sniffRate(bytes);
    let buf;
    try {
        buf = await new OfflineAudioContext(1, 1, rate && rate >= 3000 && rate <= 192000 ? rate : 48000).decodeAudioData(bytes.buffer);
    } catch (e) {
        throw new D.LibError('The browser could not read this file as sound.', 'format');
    }
    return { channels: Array.from({ length: buf.numberOfChannels }, (_, c) => buf.getChannelData(c)), rate: buf.sampleRate, sourceChannels: buf.numberOfChannels, rateGuessed: !rate };
}

// a job's sound: kept from before, or read from its file again
async function soundOf(job) {
    if (job.pack) return job.pack;          // a multi-sample: made of many files, kept until it is sent
    const k = sounds.get(job.key);
    if (k && k.outline) return k;
    const p = D.prepare(await decode(job.file), { name: job.name, normalise: job.normalise, trim: job.trim });
    job.key = `${p.id}/${p.frames.length}`;
    Object.assign(job, { sum: p.sum, id: p.id, frames: p.frames.length, hz: p.hz, bytes: p.bytes, notes: p.notes, outline: p.outline });
    keepSound(p);
    return p;
}

// what was dropped -> [{ file, dir: [folder names] }]. The entries must be taken before anything is awaited
function droppedFiles(dt) {
    const entries = [...dt.items].map(i => i.webkitGetAsEntry && i.webkitGetAsEntry()).filter(Boolean), plain = [...dt.files].map(file => ({ file, dir: [] }));
    if (!entries.some(e => e.isDirectory)) return Promise.resolve(plain);
    const out = [], walk = async (e, dir) => {
        if (e.isFile) return out.push({ file: await new Promise((ok, no) => e.file(ok, no)), dir });
        const r = e.createReader();
        for (;;) {
            const some = await new Promise((ok, no) => r.readEntries(ok, no));
            if (!some.length) break;
            for (const x of some) await walk(x, [...dir, e.name]);
        }
    };
    return (async () => { for (const e of entries) await walk(e, []); return out; })();
}
// files of a chooser: fn([{ file, dir }])
function chosenFiles(id, fn) {
    const i = $(id);
    i.onchange = () => { const files = [...i.files].map(file => ({ file, dir: (file.webkitRelativePath || '').split('/').slice(0, -1) })); i.value = ''; if (files.length) fn(files); };
    i.click();
}

const isSound = f => !f.name.startsWith('.') && (AUDIO.test(f.name) || (/^audio\//.test(f.type) && !/midi/.test(f.type)));
const quick = () => new Promise(r => { const c = new MessageChannel(); c.port1.onmessage = r; c.port2.postMessage(0); });        // the page stays quick

const uploads = [];                 // the files that wait and the one being sent
let sending = null, looking = false;
const busyReading = () => { if (looking) note('Files are being read already. Add these when that is done.', { bad: true }); return looking; };

// files dropped or chosen: s the side they were given to, or null: anywhere on the page. at: the slot of the map they were dropped on (pointed)
async function takeFiles(files, s, at = null) {
    if (notReady() || busyReading()) return;
    const all = files.length, ok = files.filter(f => isSound(f.file)), sfz = files.filter(f => P.isSfz(f.file.name));
    if (!ok.length && !sfz.length) return note(all ? 'There is no sound file among these.' : 'There is nothing in there.', { bad: true });
    if (sfz.length && (!s || !s.multi) && withMulti()) { if (s) note(`${sfz.length === 1 ? sfz[0].file.name : 'An SFZ pack'} is a multi-sample, so it goes to the right side.`); return addPacks(files); }
    if (s) return s.multi ? addPacks(files, at) : addFiles(files, at);
    if (ok.length === 1 || !withMulti()) return addFiles(files);
    const what = await ask(ok);
    if (what === 'multi') addPacks(files); else if (what === 'samples') addFiles(files);
}
// "DRUMS has 8 sound files. What should it be?" -> 'multi', 'samples' or ''
async function ask(files) {
    const dlg = $('ask'), n = files.length, dir = files[0].dir[0], same = dir && files.every(f => f.dir[0] === dir), names = files.map(f => f.file.name), a = side[1].next(n), [m] = side[2].next();
    setText($('ask-h'), `${same ? `${D.nameFromFolder(dir)} has ${many(n, 'sound file')}` : `These are ${many(n, 'sound file')}`}. What should ${same ? 'it' : 'they'} be?`);
    setText($('ask-multi-say'), `All ${num(n)} on the keys of one sound, like ${names.every(x => noteInName(x) !== null) ? 'a piano' : 'a drum kit'}.`);
    setText($('ask-multi-to'), m ? `MULTI, ${slotLabel(m)}` : 'On the +Drive only');
    setText($('ask-n'), `${num(n)} samples`);
    setText($('ask-samples-to'), a.length === n ? `SAMPLER, ${slotRange(a)}` : 'On the +Drive only');
    $('ask-waves').replaceChildren(...files.slice(0, 8).map(() => h('canvas')));
    dlg.returnValue = '';
    dlg.showModal();
    drawKeys($('ask-keys'), D.keysOf(zonesOfNames(names).zones));
    (async () => { for (const [i, c] of [...$('ask-waves').children].entries()) { if (!dlg.open) return; try { drawShape(c, shapeOf(P.soundFor(await decode(files[i].file), new Uint8Array(0)).pcm)); } catch (e) { /* no picture */ } } })();
    return new Promise(resolve => { dlg.onclose = () => resolve(dlg.returnValue); });
}
$('ask-no').onclick = () => $('ask').close('');

// ---- samples ----
async function addFiles(files, at = null) {
    const s = side[1], all = files.length, folder = s.tab === 'drive' ? s.folder : 0, first = at || s.tab === 'project' ? s.aim || s.first : 0;
    files = files.filter(f => isSound(f.file));
    if (!files.length) return note('There is no sound file among these.', { bad: true });
    looking = true;
    const ctl = new AbortController(), a = activity(() => ctl.abort()), jobs = [], bad = [];
    files.sort((x, y) => x.dir.join('/').localeCompare(y.dir.join('/')) || x.file.name.localeCompare(y.file.name, 'en', { numeric: true }));
    try {
        for (const [i, f] of files.entries()) {
            a.set(`Reading ${files.length > 1 ? `${num(i + 1)} of ${num(files.length)}: ` : ''}${f.file.name}`, i / files.length);
            const job = { file: f.file, dir: f.dir.map(D.nameFromFolder), folder, name: D.nameFromFile(f.file.name), normalise: $('opt-norm').checked, trim: $('opt-trim').checked, key: '', slot: 0 };
            try { await soundOf(job); jobs.push(job); } catch (e) { bad.push(`${f.file.name}: ${e.message}`); }
            await quick();
            if (ctl.signal.aborted) return;
        }
    } finally {
        a.end();
        looking = false;
    }
    if (bad.length) note(bad.length === 1 ? bad[0] : `${many(bad.length, 'file')} could not be read: ${list(bad.map(b => b.split(':')[0]), 5)}.`, { bad: true });
    if (jobs.length && !notReady()) queue(jobs, { folder, first, at, left: all - files.length });
}

// ---- multi-samples: an SFZ pack, or plain files (packfiles.js); one opens in the editor, several are sent as they are ----
async function addPacks(files, at = null) {
    if (!withMulti()) return note('This Digitone has no MULTI machine. Multi-samples need Digiwerk 0.7.', { bad: true });
    looking = true;
    const ctl = new AbortController(), a = activity(() => ctl.abort()), s = side[2];
    let r = { drafts: [], problems: [] };
    try {
        r = await P.readDrafts(files, decode, { isSound, signal: ctl.signal, onProgress: x => a.set(x.text, x.frac) });
    } catch (e) {
        r.problems.push(e.message);
    } finally {
        a.end();
        looking = false;
    }
    for (const t of r.problems) note(t, { bad: true });
    const drafts = [];
    for (const d of r.drafts) try { P.draftPack(d); drafts.push(d); } catch (e) { note(`${d.title}: ${e.message}`, { bad: true }); }
    if (!drafts.length) return;
    if (drafts.length === 1) return openWhenFree({ edit: editOfDraft(drafts[0], D.cleanName(drafts[0].title).trim() || 'MULTI'), lines: P.draftLines(drafts[0]), arrange: !drafts[0].plan.parsed, at });
    const boxes = drafts.map(d => h('input', { type: 'checkbox', checked: true })), rows = drafts.map((d, i) => h('li', {}, h('label', {}, boxes[i], h('span', { text: D.cleanName(d.title).trim() || 'MULTI' }), h('small', { text: `${many(d.pack.zones.length, 'sound')}, ${D.sizeText(d.pack.bytes.length)}` }))));
    const count = () => { const n = boxes.filter(b => b.checked).length; $('dlg-ok').disabled = !n; setText($('dlg-ok'), n ? `Send ${n}` : 'Send'); }, asked = question({ title: `These are ${drafts.length} multi-samples`, ok: `Send ${drafts.length}`, body: [h('ul', { class: 'many', onchange: count }, ...rows)] });
    if (!(await asked) || notReady()) return;
    const jobs = drafts.filter((d, i) => boxes[i].checked).map(d => jobOf(editOfDraft(d), D.cleanName(d.title).trim() || 'MULTI'));
    queue(jobs, { folder: s.tab === 'drive' ? s.folder : 0, first: at || s.tab === 'project' ? s.aim || s.first : 0, at, left: 0 });
}
const edits = new Map();            // the id of a multi-sample made here -> its Edit, sounds included: the last few, for the next change
function jobOf(edit, name) {
    const p = D.preparePack(edit.pack(name), name), kept = edit.kept(), size = e => e.sounds.reduce((a, s) => a + 2 * s.pcm.length, 0);
    kept.name = p.name;
    edits.delete(p.id);
    edits.set(p.id, kept);
    let b = 0;
    for (const e of edits.values()) b += size(e);
    for (const [k, e] of edits) { if (b <= 200e6 || k === p.id) break; b -= size(e); edits.delete(k); }
    return { pack: p, edit: kept, kind: p.kind, name: p.name, dir: [], key: '', sum: p.sum, id: p.id, frames: p.frames.length, hz: p.hz, bytes: p.bytes, outline: p.outline, slot: 0 };
}

// ---- the editor ----
// what it was opened for: old, the library's entry it changes; at, the slot it was opened from or files were dropped on (pointed); only: onto the +Drive only
let editing = { old: null, at: null, folder: 0, only: false, project: -1 }, asked = 0;     // asked: counts what was to be opened; the last one wins
function openEditor({ edit, old = null, lines = [], arrange = false, at = null }) {
    const s = side[2];
    asked++;
    editing = { old, at, folder: old ? old.folder : s.tab === 'drive' ? s.folder : 0, project: projectShown(), only: !old && !at && s.tab === 'drive' };
    stopPlay();
    editor.open({ edit, old, lines, arrange, where: editorSlot() });
}
const editorBusy = () => { if (editor.on) note('Finish the multi-sample that is open first.', { bad: true }); return editor.on; };
// what was read from files while another one was opened waits for it
function openWhenFree(o) {
    if (!editor.on) return openEditor(o);
    note(`${o.edit.name} is read. Open it when you are done here.`, { keep: true, action: ['Open it', () => !editorBusy() && !openEditor(o)] });
}
// where it goes: { slots: those of the version before, in the project it was opened in } or { at } or { next }, or nothing: onto the +Drive only
function editorPlace() {
    const e = editing, here = stillIs(e.old) && e.project === projectShown() ? lib.slotsOf(e.old.number).filter(n => !reserved.has(n)) : [];
    if (here.length) return { slots: e.at && here.includes(e.at.slot) ? [e.at.slot, ...here.filter(n => n !== e.at.slot)] : here };
    if (e.only) return {};
    if (!e.old && stillThere(e.at)) return { at: e.at };
    return { next: side[2].next()[0] || 0 };
}
function editorSlot() { const p = editorPlace(), n = p.slots ? p.slots[0] : p.at ? p.at.slot : p.next; return n ? `MULTI, ${slotLabel(n)}` : 'On the +Drive only'; }       // "MULTI, MULT 4"
function editorWhere() { if (editor && editor.on) setText($('ed-where'), editorSlot()); }
async function editMulti(e, slot = 0) {
    if (notReady()) return;
    const at = pointed(slot), kept = edits.get(e.id), mine = ++asked;
    if (kept) { const c = kept.copy(); c.name = e.name; return openEditor({ edit: c, old: e, at }); }
    const port = conn.port, ctl = new AbortController(), a = activity(() => ctl.abort());
    a.set(`Reading ${e.name}`, 0);
    try {
        const r = await D.readHead(port, e, () => {}, { signal: ctl.signal });
        if (mine !== asked) return;             // another one was opened meanwhile
        if (!r) throw new D.LibError(`${e.name}: its keys cannot be read. Send it again.`, 'format');
        const edit = editOfZones(r.zones, e.name, r.about);
        for (const s of edit.sounds) s.of = { number: e.number, id: e.id };
        if (lib.slotsOf(e.number).some(n => lib.slots[n].state === D.SLOT.BAD)) note(`${e.name} is damaged on the +Drive. Some of its sounds may be damaged too: listen to them before you save.`, { bad: true });
        openEditor({ edit, old: e, at });
    } catch (x) {
        trouble(x, port);
    } finally {
        a.end();
    }
}
// a sound of the editor that is still on the Digitone: one of its multi-sample's own, or a sample. The very one: its number could be another's by now
async function fetchSound(s, signal, onProgress) {
    if (s.entry) {
        const e = lib.samples.get(s.entry), had = e && heard(s.entry);
        if (!e || e.frames !== s.frames || (s.id && e.id && e.id !== s.id)) throw new D.LibError('it is not on the +Drive any more. Take it off the keys.', 'gone');
        if (had) return had.frames;
        const frames = await D.readFrames(conn.port, e, p => onProgress(p.done / p.total), { signal }), got = keepFetched(e, frames);
        if (e.id ? got.id !== e.id : D.sumOf(frames) !== e.sum) note(`${e.name} is damaged on the +Drive, and so it is here. Listen to it before you save.`, { bad: true });
        return got.frames;
    }
    const e = s.of && lib.samples.get(s.of.number);
    if (!e || e.id !== s.of.id) throw new D.LibError('the multi-sample it is in is not on the +Drive any more. Take it off the keys.', 'gone');
    return soundFrames(s, await D.readFrames(conn.port, e, p => onProgress(p.done / p.total), { from: s.from / 2, most: s.take, signal }));
}
// what the editor made, on its way to the Digitone -> true when the editor can close. changed: other keys, sounds or settings than it was opened with
async function saveEdit({ edit, name, old, changed }) {
    if (notReady()) return false;
    const p = editorPlace(), there = stillIs(old), project = projectShown();
    if (there && !changed) {                                        // nothing to send: its name, and a slot when it has none
        if (name !== there.name && !(await act(async port => { await D.rename(port, there.number, name); lib.renamed(there.number, name); }))) return false;
        if (p.next && project !== loadedProject) note(LOADED, { bad: true }); else if (p.next) await putIntoProject([there.number], p.next);
        return true;
    }
    const job = jobOf(edit, name);
    job.old = old;
    job.made = true;                    // by hand: it is not lost when it does not arrive
    if (p.slots) job.instead = { number: old.number, name: old.name };
    return queue([job], { folder: lib.folders.has(editing.folder) ? editing.folder : 0, first: p.slots ? p.slots[0] : p.at || p.next ? side[2].aim || side[2].first : 0,
        at: p.slots ? pointed(p.slots[0]) : p.at || null, left: 0 });
}
$('build').onclick = () => { if (!notReady()) openEditor({ edit: new Edit('MY KIT'), arrange: true }); };

// ---- the queue ----
// into the queue, with names no other sample of the folder has, and their slots kept -> whether they are in it. first: a slot of their kind to look from (0:
// onto the +Drive only); at: the slot pointed at for the first of them
function queue(jobs, { folder, first, at = null, left }) {
    const need = jobs.reduce((a, j) => a + (lib.bySound(j) ? 0 : j.bytes), 0), waiting = uploads.reduce((a, j) => a + j.bytes, 0);
    if (need + waiting > st.freeBytes) { note(`${jobs.length === 1 ? 'This needs' : 'These need'} ${D.sizeText(need)}. The +Drive has ${D.sizeText(st.freeBytes - waiting)} free.`, { bad: true }); return false; }
    const multi = jobs[0].kind === D.MULTI, files = n => (multi ? many(n, 'multi-sample') : many(n, 'sample'));
    const batch = { left: jobs.length, count: jobs.length, kind: multi ? D.MULTI : D.SAMPLE, folder, sent: 0, numbers: [], slots: [], already: [], failed: [], cancelled: 0, others: left, slotTrouble: '', files, stereo: 0, limited: 0, guessed: 0, before: null, over: [], lost: [], aside: [], loaded: new Set() };        // loaded: those that lost their slots to another project
    if (first) {
        const replace = stillThere(at), slots = replace ? lib.freeSlots(at.slot, jobs.length, new Set(reserved.keys()), true) : lib.freeRun(first, jobs.length, new Set(reserved.keys())), old = replace && at.held > 0 ? lib.samples.get(at.held) : null;
        if (at && !replace) note(`${slotLabel(at.slot)} is not what it was any more, so ${jobs.length === 1 ? 'it goes into a free slot' : 'they go into free slots'}.`, { bad: true });
        const room = st.soundTotal - st.soundUsed + (old && (jobs[0].instead || lib.slotsOf(old.number).length === 1) ? D.extentOf(old.frames) : 0);     // (a changed one goes into every slot of the one before)
        if (slots.length < jobs.length) batch.slotTrouble = `The project has only ${many(slots.length, 'free slot')} for ${files(jobs.length)}.`;
        else if (need > room) batch.slotTrouble = `The sound memory has room for ${D.sizeText(Math.max(0, room))} more, ${jobs.length === 1 ? 'this needs' : 'these need'} ${D.sizeText(need)}.`;
        else jobs.forEach((j, i) => { j.slot = slots[i]; j.project = projectShown(); j.replace = held(slots[i]); reserved.set(slots[i], j.name); });
        if (batch.slotTrouble) { batch.told = true; note(`${batch.slotTrouble} ${jobs.length === 1 ? 'It goes' : 'They go'} onto the +Drive only.`, { bad: true }); }
    }
    const taken = new Map(), names = at => { if (!taken.has(at)) taken.set(at, new Set([...lib.samples.values()].filter(e => `${e.folder}` === at).map(e => e.name).concat(uploads.filter(u => u.where === at).map(u => u.name)))); return taken.get(at); };
    for (const j of jobs) {
        j.folder = folder;
        j.where = [folder, ...j.dir].join('/');
        if (!lib.bySound(j)) {
            const all = names(j.where);
            j.name = j.old ? nextVersion(j.name, all) : D.uniqueName(j.name, all);
            all.add(j.name);
            if (j.slot) reserved.set(j.slot, j.name);
        }
        Object.assign(j, { batch, number: 0, mark: null, nth: undefined, twin: undefined, mended: false, before: new Map(), placed: false, counted: false, ended: false });      // what is done of it: send
        uploads.push(j);
    }
    listChanged();
    renderState();
    announce(`Sending ${files(jobs.length)}.`);
    pump();
    return true;
}
// a changed one's name beside the one before: KIT, KIT 2, KIT 3
function nextVersion(name, taken) {
    if (!taken.has(name)) return name;
    const m = /^(.*?)(?: (\d+))?$/.exec(name);
    for (let k = Number(m[2] || 1) + 1; ; k++) { const c = `${m[1].slice(0, D.NAME_BYTES - ` ${k}`.length).trim()} ${k}`; if (!taken.has(c)) return c; }
}

// the folder of a job, made when it is not there
async function folderFor(job) {
    let at = job.folder;
    for (const name of job.dir) {
        if (at && !lib.folders.has(at)) break;
        const f = lib.children(at).folders.find(x => x.name === name);
        if (f) { at = f.number; continue; }
        const parent = at;
        at = await lane(async () => { const n = await D.mkdir(conn.port, parent, name); lib.folderSet({ number: n, parent, name }); return n; });
        listChanged();
    }
    if (at && !lib.folders.has(at)) throw new D.LibError(`${job.name}: its folder is not on the +Drive any more.`, 'folder');
    return at;
}

let tray = null;
// a file that is given up. One that has arrived already stays on the +Drive
function drop(job) {
    if (!job.number) { job.batch.cancelled++; job.batch.lost.push(job); }
    else if (job.slot && !job.placed) job.batch.slotTrouble = `${nameOf(job.number) || job.name} is on the +Drive. The Digitone was gone before it said whether it is in ${slotLabel(job.slot)} too.`;
}
function stopSending() {
    const now = sending;
    for (const j of uploads.splice(0)) { if (j === now) continue; if (reserved.get(j.slot) === j.name) reserved.delete(j.slot); drop(j); if (!--j.batch.left) report(j.batch); }
    if (now) { uploads.push(now); now.ctl.abort(); } else if (tray) { tray.end(); tray = null; }
    listChanged();
}

async function pump() {
    if (sending || !conn.ready || !uploads.length) return;
    const job = sending = uploads[0], port = conn.port;
    job.ctl = new AbortController();
    tray = tray || activity(() => { if (sending) sending.ctl.abort(); else stopSending(); }, stopSending);
    let keep = false;
    try {
        await send(job, port);
    } catch (e) {
        if (e.code === 'cancel') { job.ended = false; drop(job); }        // (taken back: nothing of it is there)
        else if (e.code === 'silent') {
            keep = !job.ctl.signal.aborted;                         // sent on when the Digitone is back, unless it was cancelled
            if (!keep) drop(job);
            if (conn.port === port) lose(keep ? `${e.message} The file is sent on when it is back.` : e.message);
        } else { job.batch.failed.push({ job, text: e.message }); if (!(e instanceof D.LibError)) console.error(e); }
    }
    sending = null;
    if (!keep) {
        uploads.splice(uploads.indexOf(job), 1);
        if (reserved.get(job.slot) === job.name) reserved.delete(job.slot);
        if (!--job.batch.left) report(job.batch);
        listChanged();
    }
    if (!uploads.length) { tray.end(); tray = null; } else if (keep) tray.set(`${many(uploads.length, 'file')} waiting for the Digitone`, 0, false);
    renderState();
    panelNow();
    pump();
}

// a file to the +Drive, then into its slots. What is done of it is kept on the job, so that one that is sent on after a lost link is neither counted nor put
// anywhere twice: number and mark (the library's, once it has arrived), before (slot -> the mark of what it held until this one went in), placed
async function send(job, port) {
    const batch = job.batch;
    if (job.number && !stillIs(job.mark)) {                         // it was deleted meanwhile: once more
        const at = batch.already.findIndex(x => x.number === job.number);
        if (at >= 0) { batch.already.splice(at, 1); job.counted = false; }
        Object.assign(job, { number: 0, resume: null, twin: undefined, ended: false });
    }
    if (!job.number) await deliver(job, port);
    try {
        await place(job, port);
    } catch (e) {
        if (e.code === 'silent') throw e;
        if (e.code !== 'changed' || !batch.loaded.has(job)) batch.slotTrouble = e.message;         // it is on the +Drive all the same
        if (!(e instanceof D.LibError)) console.error(e);
    }
    const old = job.old && stillIs(job.old);
    if (old && old.number !== job.number) batch.before = old;       // the version before stays: other projects may use it
}

async function deliver(job, port) {
    const more = () => uploads.length > 1, say = (text, f) => { job.frac = f; if (tray) tray.set(`${text}${more() ? `, ${num(uploads.length - 1)} more` : ''}`, f, more()); renderNow(); };
    const signal = job.ctl.signal, batch = job.batch, there = n => { Object.assign(job, { number: n, mark: markOf(n) }); if (job.nth === undefined) job.nth = batch.numbers.push(n) - 1; else batch.numbers[job.nth] = n; if (job.word) job.word.remove(); };
    say(job.name, 0);
    if (job.twin === undefined) {
        const dup = lib.bySound(job), hurt = dup && lib.slotsOf(dup.number).some(n => lib.slots[n].state === D.SLOT.BAD);
        if (dup && !hurt) { there(dup.number); job.counted = true; batch.already.push(dup); return; }
        job.twin = hurt ? { ...dup } : null;                        // the same sound, damaged: this one takes its place
    }
    const twin = job.twin, folder = twin ? (lib.folders.has(twin.folder) ? twin.folder : 0) : await folderFor(job), p = { ...await soundOf(job), name: twin ? twin.name : job.name };
    if (signal.aborted) throw new D.LibError('Cancelled.', 'cancel');
    const e = await D.putSample(port, p, folder, x => { say(`Sending ${p.name}: ${D.sizeText(x.done)} of ${D.sizeText(x.total)}`, x.done / x.total); panelNow(); }, {
        signal, resume: job.resume, fast: job.resume ? undefined : await fast.ready(), onOpen: n => { job.resume = { number: n }; job.ended = false; },
        // its last step changes the library: in the lane, and the model follows at once
        gate: f => lane(async () => {
            job.ended = true;                                       // from here on it may be there, whatever is heard of it
            const r = await f();
            if (r.state && !r.state.putOpen && !lib.samples.has(job.resume.number))
                lib.added({ number: job.resume.number, kind: p.kind || D.SAMPLE, folder, sector: 0, frames: p.frames.length, rateBits: p.rateBits, sum: p.sum, name: p.name, hz: p.hz, birth: 0, beats: 0, id: p.id });
            return r;
        }) });
    lib.samples.set(e.number, e);
    lib.touch();
    outlines.set(e.number, p.outline);
    there(e.number);
    if (!job.counted) {
        job.counted = true;
        batch.sent++;
        if (job.notes) { if (job.notes.stereo) batch.stereo++; if (job.notes.clipped) batch.limited++; if (job.notes.rateGuessed) batch.guessed++; }
    }
    listChanged();
}

// what the Digitone has just agreed to, in the model at once: the next reading may be refused or late
function nowHold(slots, number) { for (const n of slots) lib.slots[n] = { n, number, state: D.SLOT.WAITING, used: true }; lib.where = null; }

async function place(job, port) {
    const batch = job.batch, number = job.number;
    if (job.twin && stillIs(job.twin)) try {                        // where the damaged one was
        await lane(async () => {
            await sync(port);
            const old = stillIs(job.twin), slots = old ? lib.slotsOf(old.number) : [], astray = slots.length ? await D.assign(port, slots.map(n => [n, number]), projectKey()) : [];
            if (astray.length) throw new D.LibError(astrayText(astray), 'astray');
            if (!old) return;
            if (slots.length) { nowHold(slots, number); job.mended = true; batch.loaded.delete(job); batch.slots.push(...slots); }
            await D.remove(port, [old.number]);
            lib.removed([old.number]);
        });
    } catch (e) {
        if (e.code === 'silent') throw e;
        batch.slotTrouble = e.message;
    }
    if (job.slot && !job.placed) await lane(async () => {
        await sync(port);
        const own = job.slot;
        if (!own) return;                                           // another project was loaded: seen
        if (projectKey() !== job.project) { if (!job.mended) batch.loaded.add(job); return; }
        if (!stillIs(job.mark)) { batch.slotTrouble = `${job.name} is not on the +Drive any more.`; return; }
        // its own slot, while that holds what it did when this was sent for it; for a changed multi-sample every slot of the version before; and those it went
        // into before the link was lost. When there is none, the next free one
        const mine = held(own) === job.replace || held(own) === number, old = job.instead && stillIs(job.old), to = new Set([...job.before.keys()].filter(n => held(n) === number));
        if (mine) to.add(own);
        if (old) for (const n of lib.slotsOf(old.number)) if (n === own || !reserved.has(n)) to.add(n);
        if (!to.size) for (const n of lib.freeSlots(own, 1, new Set(reserved.keys()))) to.add(n);
        if (!to.size) { batch.slotTrouble = 'The project has no free slot left.'; return; }
        const all = [...to].sort((a, b) => a - b), todo = all.filter(n => held(n) !== number);
        for (const n of todo) job.before.set(n, markOf(held(n)));
        if (todo.length) {
            let astray;
            try { astray = await D.assign(port, todo.map(n => [n, number]), job.project); } catch (e) { if (e.code !== 'silent') todo.forEach(n => job.before.delete(n)); throw e; }
            if (astray.length) throw new D.LibError(astrayText(astray), 'astray');
            nowHold(todo, number);
        }
        job.placed = true;
        reserved.delete(own);
        batch.slots = [...new Set([...batch.slots, mine ? own : all[0]])];
        if (!mine) batch.aside.push(`${slotLabel(own)} was changed meanwhile, so ${nameOf(number)} is in ${slotRange(all)}.`);
        const went = all.filter(n => job.before.has(n)), was = went.map(n => job.before.get(n));
        if (was.some(m => m.number > 0) && !was.some(m => m.number === 0)) over(batch, job.project, went, was, number);
        try { await readSlots(port); } catch (e) { if (e.code === 'silent') throw e; lib.revSlots = -1; }      // (refused: the next look reads them)
    });
}
const nameOf = n => (lib.samples.has(n) ? lib.samples.get(n).name : '');

// a sound went over what these slots held: kept at once for Undo, with what it left there, and said when its batch has ended
function over(batch, project, slots, was, number) {
    batch.over.push({ undo: remember({ project, slots, left: slots.map(() => number), was, run: putBack(slots, was) }), slots, number, is: nameOf(number), was: nameOf(was[0].number) });
}

// what became of the files added together
function report(b) {
    const out = [], where = e => (e.folder ? `in ${lib.pathName(e.folder)}` : 'on the +Drive'), numbers = [...new Set(b.numbers)], slots = b.slots.filter(n => numbers.includes(held(n))).sort((x, y) => x - y);     // (one may have been moved since)
    if (numbers.length) {
        fresh.clear();
        slots.forEach(n => fresh.add(n));
        told = { sent: true, numbers, slots: b.slots, kind: b.kind };       // (renderNow looks which of them hold it)
        for (const s of Object.values(side)) s.list.clear();
        const s = side[b.kind];
        if (slots.length && s.tab === 'project') setTimeout(() => s.list.reveal(`n${slots[0]}`), 0);
        announce(`${numbers.length === 1 ? nameOf(numbers[0]) : saying(numbers)} on the Digitone${slots.length ? `, ${slotRange(slots)}` : ''}.`);
    }
    if (b.sent && (b.stereo || b.limited || b.guessed || b.others || b.already.length)) out.push(`${b.files(b.sent)} sent.`);
    if (b.already.length === 1) out.push(`${b.already[0].name} was already ${where(b.already[0])}, so it was not sent again.`);
    else if (b.already.length) out.push(`${b.files(b.already.length)} were already on the +Drive and not sent again.`);
    if (b.stereo) out.push(b.sent === 1 ? 'It was stereo and is mixed to mono.' : `${b.stereo === b.sent ? 'They were' : `${num(b.stereo)} ${b.stereo === 1 ? 'was' : 'were'}`} stereo and are mixed to mono.`);
    if (b.limited) out.push(b.sent === 1 ? 'Its peaks above full scale are limited.' : `${many(b.limited, 'sample')} had peaks above full scale, which are limited.`);
    if (b.guessed) out.push(b.sent === 1 ? 'Its sample rate could not be read, so it was decoded at 48 kHz.' : `The sample rate of ${num(b.guessed)} could not be read, so they were decoded at 48 kHz.`);
    if (b.others) out.push(`${many(b.others, 'other file')} left out: no sound.`);
    if (b.cancelled) out.push(`${b.files(b.cancelled)} cancelled.`);
    for (const j of b.lost) if (j.ended && !j.made) out.push(`${j.name} may have arrived all the same: look on the +Drive.`);
    if (out.length) note(out.join(' '));
    for (const o of b.over) if (!b.before && undo.includes(o.undo) && held(o.slots[0]) === o.number) note(`${o.is} is in ${slotLabel(o.slots[0])}${o.was ? `, where ${o.was} was` : ''}.`, { action: undoButton(o.undo) });
    for (const t of b.aside) note(t);
    if (b.before) note(`The version before is still on the +Drive: ${b.before.name}.`, { action: ['Delete it', () => { if (notReady()) return false; const e = stillIs(b.before); if (e) deleteFrom([{ number: e.number, name: e.name, x: e }], side[2], true); }] });
    for (const j of b.lost) if (j.made) note(j.ended ? `The Digitone was gone before it said whether ${j.name} arrived. Look on the +Drive.` : `${j.name} was not sent.`, { bad: true, keep: true, action: ['Open it again', () => reopen(j)] });
    if (b.slotTrouble && !b.told) note(b.slotTrouble, { bad: true });
    if (b.loaded.size) note(LOADED, { bad: true });
    if (b.failed.length) {
        const again = b.failed.map(f => f.job);
        for (const j of again) if (j.made) j.word = note(`${j.name} is not on the Digitone.`, { bad: true, keep: true, action: ['Open it again', () => reopen(j)] });       // (goes when it is sent again and arrives)
        note(b.failed.length === 1 ? b.failed[0].text : `${b.files(b.failed.length)} not sent: ${list(b.failed.map(f => f.job.name), 5)}. ${b.failed[0].text}`,
            { bad: true, action: ['Send again', () => { if (notReady()) return false; for (const j of again) { j.resume = null; j.slot = 0; j.instead = null; } return queue(again, { folder: b.folder, first: 0, left: 0 }); }] });
    }
}

// one from the editor that did not get there: as it was made, in the editor again -> whether it is open
function reopen(j) {
    if (editorBusy() || notReady()) return false;
    const c = j.edit.copy(), old = stillIs(j.old) || null;
    c.name = j.name;
    openEditor({ edit: c, old, at: old && lib.slotsOf(old.number).length ? pointed(lib.slotsOf(old.number)[0]) : null });
    editor.unsaved = true;
    return true;
}

for (const id of ['opt-norm', 'opt-trim']) {
    const key = `digiwerk-library-${id}`;       // as 0.6's page keeps them
    try { $(id).checked = localStorage.getItem(key) === '1'; } catch (e) { /* no storage */ }
    $(id).onchange = () => { try { localStorage.setItem(key, $(id).checked ? '1' : '0'); } catch (e) { /* no storage */ } };
}

// ---- dragging: a sound to a slot of the map or to a folder, one of the project onto another, files from outside ----
const drag = { side: null, items: [], el: null };
const hasFiles = e => e.dataTransfer && [...e.dataTransfer.types].includes('Files');
function ghost(e, text) { $('ghost').textContent = text; e.dataTransfer.setDragImage($('ghost'), 10, 14); }
document.addEventListener('dragstart', e => {
    const r = !editor.on && e.target.closest && e.target.closest('.vl-row'), s = r && Object.values(side).find(x => x.list.of(r)), i = s && s.list.of(r);
    if (!i || !conn.ready) return;
    if (!s.list.sel.has(i.key)) s.list.pick(i.key);
    const items = s.tab === 'project' ? [i] : s.list.chosen();
    Object.assign(drag, { side: s, items, el: r });
    ghost(e, items.length === 1 ? items[0].name : `${items.length} chosen`);
    e.dataTransfer.effectAllowed = 'copyMove';
    e.dataTransfer.setData('text/plain', $('ghost').textContent);
    r.classList.add('lifted');
});
document.addEventListener('dragend', () => {
    if (drag.el) drag.el.classList.remove('lifted');
    Object.assign(drag, { side: null, items: [], el: null });
    marks(null);
    for (const s of Object.values(side)) s.list.render();
});

let marked = null;
function marks(t) {
    const el = t && t.el, map = t && t.map;
    if (marked && marked.map && marked.map !== map) { marked.map.over = 0; marked.map.draw(); marked.side.saySlot(0); }
    if (map) { map.over = t.slot; map.draw(); t.side.saySlot(t.slot); }
    if (marked && marked.el !== el) marked.el.classList.remove('over');
    if (el) el.classList.add('over');
    marked = t;
}
// where a drop would go -> { el, side, slot, map } | { el, folder } | { el, side } | { el } (files, anywhere) | null
function target(e) {
    const t = e.target.closest ? e.target : null, files = hasFiles(e);
    if (editor.on || document.querySelector('dialog[open]') || !t || !(files || drag.side) || (files && !conn.ready)) return null;
    const s = Object.values(side).find(x => x.el.contains(t)), canvas = t.closest('.sm'), folder = t.closest('[data-folder]'), row = t.closest('.vl-row[data-slot]');
    if (canvas && s && (files || s === drag.side)) { const n = canvas.map.at(e); return n && !reserved.has(n) ? { el: canvas, side: s, slot: n, map: canvas.map } : null; }
    if (folder && s && (files || s === drag.side)) { const n = Number(folder.dataset.folder); if (files || (s.tab === 'drive' && !drag.items.some(i => i.folder && i.number === n))) return { el: folder, side: s, folder: n }; }
    if (!files) return row && s === drag.side && s.tab === 'project' && Number(row.dataset.slot) !== drag.items[0].slot ? { el: row, side: s, slot: Number(row.dataset.slot) } : null;
    return s && !(s.multi && !withMulti()) ? { el: s.el, side: s } : { el: $('page') };
}
let depth = 0;
document.addEventListener('dragenter', e => { if (hasFiles(e)) { depth++; document.body.classList.add('dropping'); } });
document.addEventListener('dragleave', e => { if (hasFiles(e) && --depth <= 0) { depth = 0; document.body.classList.remove('dropping'); marks(null); } });
document.addEventListener('dragover', e => {
    const t = target(e);
    marks(t);
    if (t) { e.preventDefault(); e.dataTransfer.dropEffect = hasFiles(e) || (t.slot && drag.side && drag.side.tab === 'drive') ? 'copy' : 'move'; }
    else if (hasFiles(e)) { e.preventDefault(); e.dataTransfer.dropEffect = 'none'; }
});
document.addEventListener('drop', async e => {
    const t = target(e), files = hasFiles(e);
    depth = 0;
    document.body.classList.remove('dropping');
    marks(null);
    if (files || t) e.preventDefault();
    if (!t) { if (files && !editor.on) notReady(); return; }
    if (files) {
        const got = droppedFiles(e.dataTransfer), at = pointed(t.slot);
        let all;
        try { all = await got; } catch (x) { return note('The browser could not read what was dropped.', { bad: true }); }
        if (t.folder !== undefined) t.side.open('drive', t.folder);
        return takeFiles(all, t.side || null, at);
    }
    const s = t.side, items = drag.items;
    if (t.folder !== undefined) moveInto(items, t.folder);
    else if (s.tab === 'project') swapSlots(items[0].slot, t.slot);
    else putIntoProject(s.samples(items), t.slot, true);
});

// ---- the whole page ----
let editor = null;
function render() {
    const on = conn.ready;
    $('connect').classList.toggle('primary', !on);
    $('demo-link').hidden = on || DEMO;
    for (const id of ['add-1', 'add-2', 'build', 'reread', 'clear']) $(id).disabled = !on || !haveLib;
    document.body.classList.toggle('dv-off', !on);
    document.body.classList.toggle('no-multi', !!on && !withMulti());
    listChanged();
    renderState();
    panelNow();
}

for (const k of [D.SAMPLE, D.MULTI]) side[k] = new Side(k);
$('add-1').onclick = () => chosenFiles('files', f => takeFiles(f, side[1]));
$('add-2').onclick = () => chosenFiles('dir', f => takeFiles(f, side[2]));
editor = new Editor({
    audio: sounding, note, say: announce, ghost, ask: question, stop: stopPlay, ready: () => conn.ready && haveLib, playing: () => (playing ? playing.number : 0),
    samples: q => { const words = q.toUpperCase().split(/\s+/).filter(Boolean); return [...lib.samples.values()].filter(e => e.kind === D.SAMPLE && words.every(w => e.name.includes(w))).sort(D.byName); },
    outline: n => outlines.get(n), want: n => { wanted.ed = n; if (conn.ready && n.some(x => !outlines.has(x))) fetchOutlines(); },
    playSample: e => play(e.number), playFrames: (frames, hz) => { stopPlay(); sounding(); const p = playing = { number: 0, got: null, at: null, whole: frames.length / hz, node: null, ctl: new AbortController() }; sound(p, { frames, hz }); },
    fetch: fetchSound, dropped: droppedFiles, chooseFiles: fn => chosenFiles('files', fn), save: saveEdit,
    shown: on => { for (const el of [document.querySelector('.now'), $('sides'), $('more')]) el.hidden = on; $('demo-note').hidden = on || !DEMO; $('editor').hidden = !on; if (!on) { wanted.ed = []; render(); window.scrollTo({ top: 0 }); } },
    async read(files) {             // files -> their sounds, for the keys
        const out = { sounds: [], problems: [] }, all = files.filter(f => isSound(f.file)), a = activity(() => ctl.abort()), ctl = new AbortController();
        all.sort((x, y) => x.file.name.localeCompare(y.file.name, 'en', { numeric: true }));
        if (!all.length) out.problems.push('There is no sound file among these.');
        try {
            for (const [i, f] of all.entries()) {
                a.set(`Reading ${f.file.name}`, i / all.length);
                try { const s = P.soundFor(await decode(f.file), new Uint8Array(await f.file.arrayBuffer())); out.sounds.push({ name: f.file.name.replace(/\.[^.]*$/, ''), pcm: s.pcm, hz: s.hz, loop: s.smpl && s.smpl.loop && s.smpl.loop[1] < s.pcm.length ? s.smpl.loop : null }); } catch (e) { out.problems.push(`${f.file.name}: ${e.message}`); }
                await quick();
                if (ctl.signal.aborted) return { sounds: [], problems: [] };
            }
        } finally { a.end(); }
        return out;
    },
});

window.addEventListener('beforeunload', e => { if (uploads.length || looking || editor.changed || [...$('notes').children].some(x => x.dataset.keep)) { e.preventDefault(); e.returnValue = ''; } });
$('connect').onclick = () => connect();
look.header();
panel = new look.Panel($('panel'), $('panel-say'));
render();
if (DEMO) {
    $('demo-note').hidden = false;
    $('demo-restart').onclick = () => { if (conn.unit) { conn.unit.powerOn(); note('The stand-in was switched off and on.'); connect(); } };
    $('demo-project').onclick = () => { const u = conn.unit; if (u) { const now = u.project.slot; u.save(now < 0 ? 7 : now, now < 0 ? 'KEPT' : u.project.name); u.open(now === 4 ? 0 : 4); } };
    document.title = 'Digiwerk Sample Library (demo)';
    window.drivePage = { takeFiles, play, putIntoProject, editMulti, lib, uploads, side, editor, edits, reserved, undo, undoIt, undoLast, swapSlots, pump, state: () => st, told: () => told };     // for trying things from the console
    connect();
} else if (!navigator.requestMIDIAccess) {
    sayUnit('This browser has no Web MIDI, which the page needs to talk to the Digitone. Use Chrome, Edge or Brave on a computer. The demo works here too.', true);
    $('connect').disabled = true;
}
