// SPDX-License-Identifier: GPL-2.0-or-later
// samples.js - the Samples page: WAV files -> the SAMPLE machine's image (smpimage.js) -> the Digitone over Web MIDI
// SysEx. Everything happens in the page: the files are read here and sent to the instrument, nowhere else.
import * as core from './smpimage.js?v=11';

const $ = id => document.getElementById(id);
const items = [];                               // { name, wav, factor }
let midi = null, output = null, input = null, waiting = null, busy = false, proto = 0;
let fmt = core.FORMAT[1];                       // the image this build takes: set when the Digitone answers
let lastFeed = 0;                               // SMP8: the load's state as HELLO gave it (6 failed, 7 held)

const seconds = n => (n / 48000).toFixed(2);
const say = (el, text, bad = false) => { el.textContent = text; el.classList.toggle('bad', bad); };

function framesOf(it) {
    return core.decimate(it.wav.frames, it.factor);
}

// how long a sample lasts at 48 kHz playback of its own rate: frames / rate seconds, and what it takes of the room
function render() {
    const list = $('list');
    list.textContent = '';
    const lens = items.map(it => Math.floor(it.wav.frames.length / it.factor));
    const CAP = fmt.capWords, DIR = fmt.dirWords, MAX = fmt.max;
    const total = core.wordsOf(lens, fmt), over = total > CAP || items.length > MAX;
    items.forEach((it, k) => {
        const li = document.createElement('li');
        const n = document.createElement('span'), name = document.createElement('span'), len = document.createElement('span');
        n.className = 'n';
        n.textContent = String(k + 1);
        name.className = 'name';
        name.textContent = fmt.names ? `${core.sampleName(it.name)}  ·  ${it.name}` : it.name;
        len.className = 'len';
        const rate = it.wav.rate / it.factor;
        len.textContent = `${(lens[k] / rate).toFixed(2)} s · ${(rate / 1000).toFixed(1)} kHz`;
        const sel = document.createElement('select');
        sel.className = 'smp-select';
        sel.setAttribute('aria-label', `Quality of ${it.name}`);
        [[1, 'Full quality'], [2, 'Half the room'], [4, 'A quarter']].forEach(([f, text]) => {
            const o = document.createElement('option');
            o.value = String(f);
            o.textContent = text;
            o.selected = f === it.factor;
            sel.append(o);
        });
        sel.onchange = () => { it.factor = Number(sel.value); render(); };
        const x = document.createElement('button');
        x.className = 'smp-x';
        x.textContent = 'Remove';
        x.setAttribute('aria-label', `Remove ${it.name}`);
        x.onclick = () => { items.splice(k, 1); render(); };
        if (k >= MAX)
            li.className = 'bad';
        li.append(n, name, len, sel, x);
        list.append(li);
    });
    const fill = $('fill');
    fill.style.width = `${Math.min(100, 100 * (total - DIR) / (CAP - DIR))}%`;
    fill.classList.toggle('over', over);
    const room = seconds(CAP - DIR);
    const used = `${Math.round(100 * (total - DIR) / (CAP - DIR))} %`;
    // SMP6: the DSP gets the samples through a slow link at every start: say how long that takes
    // SMP6: the DSP gets the samples through a slow link at every start; SMP8: through the page link (2.9 MB/s measured)
    const rate = fmt.id === 3 ? 2.9e6 : 36000;
    const load = fmt.id >= 2 && items.length ? ` Loading into the DSP at each start takes about ${Math.max(1, Math.round(total * 2 / rate))} s.` : '';
    $('drop-hint').textContent = `or drop them here. Up to ${MAX}, about ${room} seconds in all.`;
    if (!items.length)
        say($('room'), `Room for ${room} s of sound at full quality.`);
    else if (items.length > MAX)
        say($('room'), `${items.length} samples: the Digitone takes ${MAX}. Remove ${items.length - MAX}.`, true);
    else if (over)
        say($('room'), `${used} of the room: too long by ${seconds(total - CAP)} s at full quality. Shorten a file, remove one, or lower a sample's quality.`, true);
    else
        say($('room'), `${used} of the room used (${seconds(total - DIR)} s of ${room} s at full quality).${load}`);
    $('send').disabled = busy || !output || !items.length || over;
    $('clear').disabled = busy || !output;
    $('load').hidden = !(output && proto >= 6 && (lastFeed === 6 || lastFeed === 7));   // SMP8: failed or held
    $('load').disabled = busy;
    $('mem').hidden = !(output && (proto === 2 || proto >= 4));     // SMP2: the memory check (SM02, SM04)
    $('fast-row').hidden = !(output && proto === 4);
    $('pause-row').hidden = !(output && proto >= 7);     // SMP9: a pause between pieces, if a send still holds it back    // SMP7: version 5 sends long pieces instead
    $('how-1').hidden = proto >= 4;
    $('how-4').hidden = proto !== 4;
    $('how-5').hidden = proto < 5;
    $('plc').hidden = !(output && proto >= 3);          // SMP2 8: the probe build SM03's code places
    $('plc-title').textContent = proto >= 5 ? 'Diagnostics' : 'Code places';
    $('plc-intro').hidden = proto >= 5;
    $('lp-row').hidden = proto < 5;                      // SMP7: SM05's fast-link test
    $('plc-scan').hidden = proto >= 5;
    $('plc').querySelectorAll('button').forEach(b => { b.disabled = busy || !output || (b.dataset.arm !== undefined && !b.dataset.passed); });
    $('check').disabled = busy || !output;
}

async function add(files) {
    for (const f of files) {
        try {
            const wav = core.parseWav(new Uint8Array(await f.arrayBuffer()));
            if (wav.frames.length < 2)
                throw new core.ImageError('no sound in it');
            items.push({ name: f.name, wav, factor: 1 });
        } catch (e) {
            say($('room'), `${f.name}: ${e.message}.`, true);
            return;
        }
    }
    render();
}

// --- Web MIDI ---
const link = {
    send(bytes) { output.send(bytes); },
    // a wait that ends clears only itself: another wait may have begun meanwhile
    receive(ms) {
        return new Promise(resolve => {
            const mine = data => { clearTimeout(t); if (waiting === mine) waiting = null; resolve(data); };
            const t = setTimeout(() => { if (waiting === mine) waiting = null; resolve(null); }, ms);
            waiting = mine;
        });
    },
};

// the devices connected now: a port that opens or closes is a state change too, and must not start another ask
const devices = () => [...midi.outputs.values(), ...midi.inputs.values()].filter(p => p.state !== 'disconnected')
    .map(p => `${p.type} ${p.id}`).sort().join('\n');
let known = null, asking = 0;

function ports() {
    known = devices();
    const outs = [...midi.outputs.values()], ins = [...midi.inputs.values()];
    const sel = $('port');
    sel.textContent = '';
    outs.forEach(o => {
        const opt = document.createElement('option');
        opt.value = o.id;
        opt.textContent = o.name;
        sel.append(opt);
    });
    const pick = outs.find(o => /digitone/i.test(o.name)) || outs[0];
    sel.hidden = outs.length < 2;
    if (pick)
        sel.value = pick.id;
    choose(outs, ins);
    sel.onchange = () => choose(outs, ins);
}

// ask the chosen port who it is. Only the latest ask may speak: an earlier one that ends later says nothing.
async function choose(outs, ins) {
    const mine = ++asking;
    const out = outs.find(o => o.id === $('port').value) || null;
    const inp = out ? ins.find(i => i.name === out.name) || ins.find(i => /digitone/i.test(i.name)) || ins[0] || null : null;
    if (input)
        input.onmidimessage = null;
    output = null;
    input = inp;
    render();
    if (!out || !inp) {
        say($('unit'), 'No MIDI device found. Is the Digitone on and connected by USB?', true);
        return;
    }
    say($('unit'), `Asking ${out.name}…`);
    let heard = 0, r = null;
    try {
        await Promise.all([out.open(), inp.open()]);
        if (mine !== asking)
            return;
        inp.onmidimessage = e => { heard++; if (waiting && e.data[0] === 0xF0) waiting(e.data); };
        for (let t = 0; t < 3 && !r; t++) {
            out.send(core.message(core.CMD.HELLO));
            for (const end = Date.now() + 1000; !r && Date.now() < end;)
                r = core.parseReply(await link.receive(end - Date.now()) || []);
            if (mine !== asking)
                return;
        }
    } catch (e) {
        say($('unit'), `${out.name} could not be opened: ${e.message}. Is Elektron Transfer or another MIDI program using it?`, true);
        return;
    }
    if (!r) {
        const what = heard ? `${out.name} sent ${heard} MIDI message${heard > 1 ? 's' : ''}, but none is the SAMPLE machine's answer`
            : `${out.name} sent nothing back`;
        const other = outs.length > 1 ? ' If this is not the Digitone, choose it in the list.' : '';
        say($('unit'), `${what}. This page needs a SAMPLE test build on the Digitone, and Elektron Transfer closed.${other}`, true);
        return;
    }
    if ((r.version || 0) >= 8) {                // SMP10: SM08 and later keep a library of slots, with a page of its own
        say($('unit'), 'This Digitone has the new sample library, which this page cannot fill. Use ', true);
        const a = document.createElement('a');
        a.href = 'library.html';
        a.textContent = 'the Sample library page';
        $('unit').append(a, ' instead.');
        return;
    }
    output = out;
    proto = r.version || 0;
    fmt = core.formatFor(proto);
    lastFeed = r.feed || 0;
    if (proto >= 3 && proto <= 4)
        plcLoad().catch(() => say($('unit'), `${plcFile()} could not be loaded.`, true));
    const held = r.imageWords ? `${seconds(r.imageWords - fmt.dirWords)} s of samples on it` : 'no samples on it yet';
    say($('unit'), `${out.name}: ${held}; the DSP: ${core.FEED_TEXT[r.feed] || r.feed}.`);
    render();
}

async function connect() {
    if (!navigator.requestMIDIAccess) {
        say($('unit'), 'This browser has no Web MIDI. Use Chrome or Edge on a computer.', true);
        return;
    }
    try {
        midi = await navigator.requestMIDIAccess({ sysex: true });
    } catch (e) {
        say($('unit'), 'The browser did not allow MIDI with SysEx for this page.', true);
        return;
    }
    midi.onstatechange = () => { if (!busy && devices() !== known) ports(); };
    ports();
}

async function send() {
    busy = true;
    render();
    const bar = $('progress');
    try {
        const words = core.buildImage(items.slice(0, fmt.max).map(it => ({ frames: framesOf(it), rate: it.wav.rate / it.factor, name: it.name })), fmt);
        const r = await core.sendImage(link, words, p => {
            bar.style.width = `${100 * p.done / p.total}%`;
            say($('smp-say'), p.phase === 'send' ? `Sending: ${p.done} of ${p.total}` : `On the Digitone: ${core.FEED_TEXT[p.state.feed] || ''} (${p.done} of ${p.total})`);
        }, { dirWords: fmt.dirWords, window: $('fast').checked && proto === 4 ? 8 : 1, loadTimeout: 600000 + words.length / 12,
             piece: proto >= 6 ? core.SECTOR_PIECE : proto >= 5 ? core.LONG_PIECE : undefined,
             loadTotal: proto >= 6 ? words.length * 2 : undefined,
             pause: proto >= 7 ? Math.max(0, Math.min(200, Number($('pause').value) || 0)) : 0 });
        const where = r.stored ? 'They are on the +Drive' : 'The +Drive refused them: they are in memory until the Digitone is switched off';
        if (r.feed === 5)
            bar.style.width = '100%';
        // SMP2 part A: how fast it went, for the larger pool's plan
        const kb = r.bytes / 1024, sec = ms => (ms / 1000).toFixed(1), rate = ms => (kb / Math.max(ms, 1) * 1000).toFixed(1);
        const took = `Sent ${kb.toFixed(0)} KB in ${sec(r.sendMs)} s (${rate(r.sendMs)} KB/s${r.resent ? `, ${r.resent} rounds sent again` : ''}); loaded into the DSP in ${sec(r.loadMs)} s (${rate(r.loadMs)} KB/s).`;
        const then = proto === 4 ? 'run a code place below, arm the engine there, then choose SAMPLE on a track and play' : 'choose SAMPLE on a track and play';
        if (proto >= 6) {                       // SMP8: how the load over the page link went
            const l = await core.loadStatus(link);
            bar.style.width = l.state === 9 ? '100%' : bar.style.width;
            // SMP9 (version 7): where the main processor's time went while it received and while it loaded
            const pr = (r.sendProf ? ` While receiving, ${core.profText(r.sendProf)}.` : '') + (r.loadProf ? ` While writing the header and loading, ${core.profText(r.loadProf)}.` : '');
            say($('smp-say'), `${l.state === 9 ? 'Done' : 'Not loaded'}. ${where}. ${loadLine(l)} Sent ${(r.bytes / 1e6).toFixed(1)} MB over USB in ${(r.sendMs / 1000).toFixed(1)} s.${pr}${l.state === 9 ? ' ' + then[0].toUpperCase() + then.slice(1) + '.' : ''}`, l.state !== 9 || !r.stored);
            busy = false;
            render();
            return;
        }
        if (r.feed === 5)
            say($('smp-say'), `Done. ${where}, and loaded: ${then}. ${took}`, !r.stored);
        else if (r.feed === 6)
            say($('smp-say'), `${where}, but the DSP did not take them. Switch the Digitone off and on.`, true);
        else
            say($('smp-say'), `${where}. The DSP is still ${core.FEED_TEXT[r.feed] || 'busy'}.`, !r.stored);
    } catch (e) {
        say($('smp-say'), `Not sent: ${e.message}.`, true);
    }
    busy = false;
    render();
}

// SMP8: one line on a load over the page link
function loadLine(l) {
    const f = core.loadRates(l), mbs = x => x === null ? 'n/a' : `${x.toFixed(1)} MB/s`;
    if (l.state === 9)
        return `Loaded ${(l.bytes / 1e6).toFixed(1)} MB into the DSP in ${f.seconds.toFixed(1)} s (+Drive ${mbs(f.cardMBs)}, link ${mbs(f.linkMBs)}), checked.`;
    if (l.state === 10)
        return `The load FAILED while ${l.why}${l.err ? ` (+Drive error ${l.err})` : ''}, after ${(l.sent / 1e6).toFixed(1)} of ${(l.bytes / 1e6).toFixed(1)} MB. Press Load to try again.`;
    if (l.state === 11)
        return 'The last load did not finish (the power went, or the DSP stopped), so the Digitone did not load by itself. Press Load.';
    return `Loading: ${l.step}, ${(l.sent / 1e6).toFixed(1)} of ${(l.bytes / 1e6).toFixed(1)} MB.`;
}

async function loadNow() {
    busy = true;
    render();
    const bar = $('progress');
    try {
        let l = await core.loadStart(link);
        if (l.status !== 0)
            throw new core.ImageError(core.STATUS_TEXT[l.status] || `status ${l.status}`);
        l = await core.loadWait(link, x => {
            bar.style.width = `${x.bytes ? 100 * x.sent / x.bytes : 0}%`;
            say($('smp-say'), loadLine(x));
        });
        say($('smp-say'), loadLine(l), l.state !== 9);
        lastFeed = l.feed;
    } catch (e) {
        say($('smp-say'), `Not loaded: ${e.message}.`, true);
    }
    busy = false;
    render();
}

async function clear() {
    busy = true;
    render();
    try {
        const r = await core.ask(link, core.message(core.CMD.CLEAR), 'remove');
        if (r.status === 0)
            say($('smp-say'), proto >= 2 ? 'Removed from the +Drive, and the DSP has forgotten them.'
                : 'Removed from the +Drive. Switch the Digitone off and on: until then the DSP still holds them.');
        else
            say($('smp-say'), `Not removed: ${core.STATUS_TEXT[r.status] || r.status}.`, true);
    } catch (e) {
        say($('smp-say'), `Not removed: ${e.message}.`, true);
    }
    busy = false;
    render();
}

// SMP2: the probe build's memory check
async function check() {
    busy = true;
    render();
    const bar = $('mem-bar'), hex = x => '0x' + x.toString(16).toUpperCase().padStart(8, '0');
    bar.style.width = '0';
    try {
        const r = await core.checkMemory(link, p => {
            bar.style.width = `${100 * p.done / Math.max(p.total, 1)}%`;
            say($('mem-say'), `${core.PROBE_TEXT[p.state] || ''}: ${p.done} of ${p.total}`);
        });
        const sec = (r.ms / 1000).toFixed(1);
        if (r.state === 4) {
            bar.style.width = '100%';
            say($('mem-say'), `Passed: ${r.areas} areas between 0x84000000 and 0x9D000000 hold what was written (${r.done} frames in ${sec} s).`);
        } else if (r.state === 5)
            say($('mem-say'), `FAILED at ${hex(r.addr)} (area ${r.area + 1} of ${r.areas}, ${r.reading ? 'reading back' : 'writing'}): the DSP's sum is ${hex(r.got)}, expected ${hex(r.want)}. Nothing more is loaded until the Digitone is switched off and on.`, true);
        else
            say($('mem-say'), `Not run: ${core.PROBE_TEXT[r.state] || r.state} (after ${sec} s).`, true);
    } catch (e) {
        say($('mem-say'), `Not checked: ${e.message}.`, true);
    }
    busy = false;
    render();
}

// SMP2 8: the probe build SM03's code places
let places = null;
const hex8 = x => '0x' + (x >>> 0).toString(16).toUpperCase().padStart(8, '0');
function plcLine(text, bad = false) {
    const li = document.createElement('li');
    li.textContent = text;
    li.classList.toggle('bad', bad);
    $('plc-list').append(li);
    return li;
}

const plcFile = () => proto >= 4 ? 'sm04-places.json' : 'sm03-places.json';

// SMP6: the engine in a place whose probe passed (or none: fn 0)
async function plcArm(p) {
    busy = true;
    render();
    const name = p ? `the engine in place ${p.label}` : 'no engine';
    const li = plcLine(`Arming ${name}…`);
    try {
        const r = await core.armEngine(link, p ? p.engine : 0);
        if (r.armed)
            say(li, p ? `Armed: the engine in place ${p.label} plays SAMPLE now, until the Digitone is switched off. If the sound stops, switch off and on, and note the place.`
                : 'Disarmed: SAMPLE sounds as FM Tone again.');
        else
            say(li, `Not armed: ${core.X_TEXT[r.state] || r.state}.`, true);
    } catch (e) {
        say(li, `Not armed: ${e.message}.`, true);
    }
    busy = false;
    render();
}

async function plcLoad() {
    if (places && places.file === plcFile())
        return places;
    places = await (await fetch(plcFile(), { cache: 'no-store' })).json();
    places.file = plcFile();
    const box = $('plc-buttons');
    box.textContent = '';
    for (const p of places.places) {
        const b = document.createElement('button');
        b.className = 'btn';
        b.textContent = p.label === 'REF' ? 'Run the reference' : `Run place ${p.label}`;
        b.title = p.what;
        b.onclick = () => plcRun(p);
        box.append(b);
        if (p.engine) {                         // SMP6: enabled once the place's probe has passed in this sitting
            const a = document.createElement('button');
            a.className = 'btn primary';
            a.textContent = `Arm the engine in ${p.label}`;
            a.dataset.arm = p.id;
            a.dataset.passed = '';
            a.onclick = () => plcArm(p);
            box.append(a);
        }
    }
    if (places.places.some(p => p.engine)) {
        const d = document.createElement('button');
        d.className = 'btn';
        d.textContent = 'Disarm';
        d.onclick = () => plcArm(null);
        box.append(d);
    }
    render();
    return places;
}

async function plcRun(p) {
    busy = true;
    render();
    const name = p.label === 'REF' ? 'Reference' : `Place ${p.label}`;
    const li = plcLine(`${name} (${p.what}): running…`);
    try {
        const r = await core.checkPlace(link, p, 64, { onCall: o => { li.textContent = `${name}: ${o.calls} of 64 calls…`; } });
        if (!r.intact)
            say(li, `${name}: NOT RUN. Its code is no longer what the build put there (changed at ${hex8(r.changedAt)}): something writes into this memory.`, true);
        else if (r.stopped)
            say(li, `${name}: STOPPED at ${r.stopped}, after ${r.calls} good calls. If the sound has stopped, switch off and on.`, true);
        else if (r.wrong.length)
            say(li, `${name}: WRONG ANSWERS in ${r.wrong.length} of ${r.calls} calls (first: x ${hex8(r.wrong[0].x)}, got ${hex8(r.wrong[0].got)}, expected ${hex8(r.wrong[0].want)}).`, true);
        else {
            say(li, `${name}: passed. Code intact, ${r.calls} calls, every answer right. (${p.what})`);
            const arm = $('plc-buttons').querySelector(`[data-arm="${p.id}"]`);
            if (arm)
                arm.dataset.passed = '1';
        }
    } catch (e) {
        say(li, `${name}: not finished: ${e.message}.`, true);
    }
    busy = false;
    render();
}

async function plcScan() {
    busy = true;
    render();
    const li = plcLine('Scan: reading…');
    try {
        const pl = await plcLoad();
        const t0 = Date.now();
        const rows = await core.scanMarks(link, pl.marks, { onMark: o => { li.textContent = `Scan: ${o.length} of ${pl.marks.length} ranges…`; } });
        const bytes = rows.reduce((a, r) => a + 4 * r.words, 0);
        const dirty = rows.filter(r => !r.clean), stopped = rows.find(r => r.stopped);
        if (stopped)
            say(li, `Scan: STOPPED in the range at ${hex8(stopped.lo)} (${stopped.stopped}).`, true);
        else if (!dirty.length)
            say(li, `Scan: clean. ${rows.length} ranges, ${Math.round(bytes / 1024)} KB, all still zero (${((Date.now() - t0) / 1000).toFixed(0)} s).`);
        else {
            say(li, `Scan: WRITTEN in ${dirty.length} of ${rows.length} ranges.`, true);
            for (const r of dirty)
                plcLine(`  range ${hex8(r.lo)} (${r.what}): ${r.hits.map(h => `${hex8(h.addr)} sum ${hex8(h.value)}`).join(', ')}${r.hits.length >= 8 ? ', …' : ''}`, true);
        }
    } catch (e) {
        say(li, `Scan: not finished: ${e.message}.`, true);
    }
    busy = false;
    render();
}

// the diagnostics line: usb | dsp ADDR [N] | cf ADDR [N] [W] | card SECTOR  (numbers in hex with 0x, or decimal)
async function plcCommand() {
    const words = $('plc-cmd').value.trim().split(/\s+/), num = t => Number(t);
    const li = plcLine(`> ${words.join(' ')}`);
    busy = true;
    render();
    try {
        const [what, a, b, c] = words;
        if (what === 'usb') {
            const r = await core.usbSpeed(link);
            const kb = s => s && s.ms > 0 ? `${(s.bytes / 1024 / (s.ms / 1000)).toFixed(1)} KB/s` : 'none';
            say(li, `usb: longest message answered ${r.best} bytes (${r.sizes.map(s => `${s.size}${s.ok ? '' : ' no'}`).join(', ')}); one at a time ${kb(r.single)}; eight at a time ${kb(r.burst)}${r.burst && r.burst.lost ? `, ${r.burst.lost} lost` : ''}.`);
        } else if (what === 'dsp' && a) {
            const v = await core.dspRead(link, num(a), Math.min(64, num(b || 1)));
            say(li, `dsp ${hex8(num(a))}: ${v.map(hex8).join(' ')}`);
        } else if (what === 'cf' && a) {
            const w = num(c || 4), n = Math.min(Math.floor(48 / w), num(b || 1));
            const v = await core.cfRead(link, num(a), n, w);
            say(li, `cf ${hex8(num(a))}: ${v.map(x => '0x' + x.toString(16).toUpperCase().padStart(2 * w, '0')).join(' ')}`);
        } else if (what === 'card' && a) {
            const r = await core.cardRead(link, num(a), 64);
            say(li, `card sector ${hex8(num(a))}: result ${r.result}, byte sum ${r.sum}, first bytes ${[...r.bytes].map(x => x.toString(16).padStart(2, '0')).join(' ')}`, r.result !== 0);
        } else
            say(li, 'Commands: usb · dsp ADDR [N] · cf ADDR [N] [W] · card SECTOR', true);
    } catch (e) {
        say(li, `${words[0]}: ${e.message}.`, true);
    }
    busy = false;
    render();
}

// SMP7: SM05's test of the Digitakt's page link (smpimage.js fastLinkTest), in plain words
async function lpTest() {
    busy = true;
    render();
    const li = plcLine('Fast link: testing (about a minute at most)…');
    try {
        const r = await core.fastLinkTest(link);
        const kb = r.ms ? (4 * r.sent / 1024 / (r.ms / 1000)).toFixed(0) : 0;
        const right = (r.checks || []).filter(c => c.got === c.want).length;
        const regs = g => g ? `port ${hex8(g.lpStat)}, DMA ${hex8(g.dmaStat)}, ${g.left} words left, at ${hex8(g.addr)}` : 'not read';
        if (!r.on)
            say(li, 'Fast link: the DSP did not turn its port on. Is SM05 on the Digitone?', true);
        else if (!r.readyAfter && !r.sent)
            say(li, `Fast link: NOT CONNECTED as far as this test can tell. The DSP's port is on, but its ready signal never reached the main processor (ready ${r.readyBefore} before, ${r.readyAfter} after; ${core.LP_TEXT[r.state] || r.state}).`, true);
        else if (r.checks.length && right === r.checks.length && r.state === 2)
            say(li, `Fast link: WORKS. ${r.sent} words (${Math.round(4 * r.sent / 1024)} KB) in ${(r.ms / 1000).toFixed(2)} s: ${kb} KB/s, ${r.checks.length} of ${r.checks.length} words checked right.`);
        else
            say(li, `Fast link: PARTLY. Ready ${r.readyBefore} before, ${r.readyAfter} after; ${core.LP_TEXT[r.state] || r.state} after ${r.sent} of ${r.words} words in ${(r.ms / 1000).toFixed(2)} s; ${right} of ${r.checks.length} words checked right.`, true);
        plcLine(`  details: seed ${hex8(r.seed)}, area ${hex8(r.at)}; before: ${regs(r.regsBefore)}; after: ${regs(r.regsAfter)}; frames ${r.frames}, waits ${r.waited}; port off ${r.off ? 'yes' : 'NO'}`);
        for (const c of r.checks || [])
            if (c.got !== c.want)
                plcLine(`  word ${c.i}: got ${hex8(c.got)}, expected ${hex8(c.want)}`, true);
    } catch (e) {
        say(li, `Fast link: not finished: ${e.message}.`, true);
    }
    busy = false;
    render();
}

$('lp-go').onclick = lpTest;
$('load').onclick = loadNow;
$('plc-go').onclick = plcCommand;
$('plc-cmd').onkeydown = e => { if (e.key === 'Enter' && !$('plc-go').disabled) plcCommand(); };
$('plc-scan').onclick = plcScan;
$('check').onclick = check;
$('clear').onclick = clear;
$('pick').onclick = () => $('file').click();
$('file').onchange = e => { add([...e.target.files]); e.target.value = ''; };
const drop = $('drop');
drop.ondragover = e => { e.preventDefault(); drop.classList.add('over'); };
drop.ondragleave = () => drop.classList.remove('over');
drop.ondrop = e => { e.preventDefault(); drop.classList.remove('over'); add([...e.dataTransfer.files]); };
$('connect').onclick = connect;
$('send').onclick = send;
render();
