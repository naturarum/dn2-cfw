// SPDX-License-Identifier: GPL-2.0-or-later
// test_drive_node.mjs - what the Sample Library page (drive.js, multiedit.js) does to the +Drive and to a project's slots when things happen in between:
// another project loaded, a slot changed on the Digitone, a send cancelled, a link lost. The page runs as it is, in Node, with a stand-in for the
// browser's document that shows nothing, against its stand-in Digitone (drivefake.js). What it looks like: test_drive_page.js, in a browser.
//   node tools/patcher/web/test_drive_node.mjs
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { readPack, buildPack, zonesOfSfz, parseSfz } from './msmsfz.js';
import { soundFor } from './packfiles.js';

if (!process.argv[2]) {             // its parts have nothing to do with each other: side by side, each with a page and a Digitone of its own
    const run = n => new Promise(done => { let out = ''; const c = spawn(process.execPath, [fileURLToPath(import.meta.url), ...n.split(' ')]); c.stdout.on('data', d => { out += d; }); c.stderr.on('data', d => { out += d; }); c.on('exit', code => done({ out, code })); });
    const jobs = ['4,9', '1,3', '6,10', '7,8,11', '12,13,14 5', '15,16,17 5', '18,19,20,21 5', '22,23,24,25 5', '26,27,28,29 5', '30,31,32 5', '33,34 5', '35 5', '36', '37', '2', '5'], all = [];       // the long ones first, five at a time
    await Promise.all(Array.from({ length: 5 }, async () => { while (jobs.length) all.push(await run(jobs.shift())); }));
    const lines = all.flatMap(r => r.out.split('\n')).filter(l => l && !/^\d+ passed/.test(l)), failed = lines.filter(l => l.startsWith('FAIL')).length, crashed = all.filter(r => r.code > 1 || !/\d+ passed/.test(r.out)).length;
    console.log(lines.join('\n'));
    console.log(`\n${lines.filter(l => l.startsWith('ok')).length} passed, ${failed + crashed} failed`);
    process.exit(failed + crashed ? 1 : 0);
}

// the later parts wait for dead links a lot: their clock runs as many times as fast as the second argument says
const FAST = Number(process.argv[3] || 1);
if (FAST > 1) {
    const d0 = Date.now(), p0 = performance.now(), D = Date.now.bind(Date), P = performance.now.bind(performance), T = globalThis.setTimeout, I = globalThis.setInterval;
    Date.now = () => d0 + (D() - d0) * FAST; performance.now = () => p0 + (P() - p0) * FAST;
    globalThis.setTimeout = (f, ms = 0, ...a) => T(f, ms / FAST, ...a); globalThis.setInterval = (f, ms, ...a) => I(f, ms / FAST, ...a);
}
class Classes { constructor() { this.s = new Set(); } add(...x) { x.forEach(y => this.s.add(y)); } remove(...x) { x.forEach(y => this.s.delete(y)); } contains(x) { return this.s.has(x); }
    toggle(x, f = !this.s.has(x)) { if (f) this.s.add(x); else this.s.delete(x); return f; } }
const pen = () => new Proxy({}, { get: (t, k) => (k in t ? t[k] : () => ({ data: new Uint8ClampedArray(65536), addColorStop() {} })), set: (t, k, v) => { t[k] = v; return true; } });
const dialogs = [];
let onDialog = null;            // f(dialog): what the user does with the next question
class El extends EventTarget {
    constructor(tag = 'div') { super(); Object.assign(this, { tagName: tag.toUpperCase(), children: [], parent: null, attrs: {}, style: { setProperty() {} }, dataset: {}, classList: new Classes(), own: '', value: '', clientWidth: 0, clientHeight: 0, scrollTop: 0, scrollLeft: 0, hidden: false, checked: false }); }
    get textContent() { return this.own + this.children.map(c => (typeof c === 'string' ? c : c.textContent)).join(''); }
    set textContent(x) { this.own = String(x); this.children = []; }
    get outerHTML() { return this.tagName + this.textContent; }
    get className() { return [...this.classList.s].join(' '); }
    set className(x) { this.classList = new Classes(); this.classList.add(...String(x).split(/\s+/).filter(Boolean)); }
    append(...k) { for (const c of k.flat()) { if (c instanceof El) c.parent = this; this.children.push(c); } }
    prepend(...k) { this.children.unshift(...k); }
    replaceChildren(...k) { this.own = ''; this.children = []; this.append(...k); }
    insertBefore(a) { if (!this.children.includes(a)) this.append(a); }
    remove() { if (this.parent) this.parent.children = this.parent.children.filter(x => x !== this); this.parent = null; }
    get firstChild() { return this.children[0] || null; }
    get nextSibling() { return null; }
    get parentElement() { return this.parent || new El(); }
    setAttribute(k, v) { this.attrs[k] = v; }
    getAttribute(k) { return this.attrs[k]; }
    removeAttribute(k) { delete this.attrs[k]; }
    getContext() { return this.pen || (this.pen = pen()); }
    getBoundingClientRect() { return { left: 0, top: 0, width: 100, height: 100 }; }
    querySelector() { return null; }
    querySelectorAll() { return []; }
    closest() { return null; }
    matches() { return false; }
    contains() { return false; }
    focus() {} blur() {} select() {} setPointerCapture() {}
    click() { if (this.onclick) this.onclick({ target: this }); }
    showModal() { this.open = true; dialogs.push(this); setTimeout(() => { if (onDialog) onDialog(this); else this.close('ok'); }, 0); }
    close(v) { this.open = false; this.returnValue = v; if (this.onclose) this.onclose(); }
}
const ids = new Map(), $ = id => { if (!ids.has(id)) ids.set(id, new El(id === 'dlg' || id === 'ask' ? 'dialog' : 'div')); return ids.get(id); };
Object.assign(globalThis, { window: globalThis, location: { search: '?demo', hash: '' }, devicePixelRatio: 1, scrollTo() {}, addEventListener() {}, matchMedia: () => ({ matches: true, addEventListener() {} }),
    document: Object.assign(new EventTarget(), { getElementById: $, createElement: t => new El(t), createElementNS: (n, t) => new El(t), querySelector: s => (s === 'dialog[open]' ? null : new El()), body: new El('body'), activeElement: null, documentElement: new El() }),
    ResizeObserver: class { observe() {} }, IntersectionObserver: class { observe() {} }, requestAnimationFrame: f => setTimeout(f, 40), getComputedStyle: () => ({ getPropertyValue: () => '' }), localStorage: { getItem: () => null, setItem() {} } });

const sleep = ms => new Promise(r => setTimeout(r, ms));
async function until(f, ms = 20000, what = 'something') { for (const t = Date.now(); !f();) { if (Date.now() - t > ms * FAST) throw new Error(`waited in vain for ${what}`); await sleep(8); } }
await import('./drive.js');
const p = globalThis.drivePage, L = p.lib, E = p.editor;
await until(() => globalThis.demoUnit && L.samples.size && p.state() && p.side[2].items().length, 20000, 'the first reading');
const u = globalThis.demoUnit, notes = () => $('notes').children.map(n => n.children[0].textContent), clear = () => $('notes').children.splice(0);
const press = (text, nth = -1) => { const n = $('notes').children.filter(x => x.children[1] && x.children[1].textContent === text).at(nth); if (!n) throw new Error(`no message with ${text}: ${notes().join(' // ')}`); n.children[1].onclick(); };
const number = n => (u.list[n] ? u.list[n].number : 0), name = n => { const e = u.samples.get(number(n)); return e ? e.name : ''; }, entry = n => L.samples.get(number(n));
const synced = async () => { await until(() => p.state().generation === L.generation && L.slots.every(x => (u.list[x.n] ? u.list[x.n].number : 0) === x.number || (u.list[x.n] && !u.samples.has(u.list[x.n].number))), 20000, 'the page to follow'); await sleep(40); };
const sent = async () => { await until(() => !p.uploads.length, 30000, 'the queue to end'); await sleep(60); await synced(); };
const open = async n => { await p.editMulti(entry(n), n); await until(() => E.on, 5000, 'the editor'); await until(() => !E.edit.missing.length, 20000, 'its sounds'); };
const save = async () => { E.save(); await until(() => !E.on, 20000, 'the editor to close'); };
const project = async n => { u.open(n); await sleep(1100); await synced(); };
function wav(n, f, loop = null) {
    const b = new Uint8Array(44 + 2 * n + (loop ? 68 : 0)), v = new DataView(b.buffer), s = (o, t) => [...t].forEach((c, i) => { b[o + i] = c.charCodeAt(0); });
    s(0, 'RIFF'); v.setUint32(4, b.length - 8, true); s(8, 'WAVEfmt '); v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true); v.setUint32(24, 48000, true); v.setUint32(28, 96000, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true); s(36, 'data'); v.setUint32(40, 2 * n, true);
    for (let i = 0; i < n; i++) v.setInt16(44 + 2 * i, Math.round(20000 * Math.sin(i * f)), true);
    return b;
}
const file = (n, len = 9000, f = 0.05) => ({ file: new File([wav(len, f)], n, { type: 'audio/wav' }), dir: [] });
const pointed = n => ({ slot: n, project: p.state().generation, held: L.slots[n].used ? L.slots[n].number : -1 });

let good = 0, bad = 0;
const only = process.argv[2] ? process.argv[2].split(',').map(Number) : null;
let nth = 0;
const check = (ok, what, more = '') => { if (ok) { good++; console.log(`ok   ${what}`); } else { bad++; console.log(`FAIL ${what}: ${typeof more === 'string' ? more : JSON.stringify(more)}`); } };
const part = async (what, f) => { if (only && !only.includes(++nth)) return; onDialog = null; await sleep(150); await synced(); clear(); try { await f(); } catch (e) { bad++; console.log(`FAIL ${what}: ${e.stack}`); if (E.on) E.close(); } };
const strings = number(1025), kit = number(1026);
await synced();

await part('another project while the editor is open', async () => {
    u.open(4); u.setSlot(1025, kit); u.save(4, 'NIGHT SET'); await project(0);
    await open(1025); E.edit.set(0, { volume: -6 }); await project(4);
    check($('ed-where').textContent === 'MULTI, MULT 2', 'the editor says the slot of the project that is loaded now', $('ed-where').textContent);
    await save(); await sent();
    check(number(1025) === kit && /^STRUCK STRINGS/.test(name(1026)) && number(1026) !== strings, 'saved there: into a free slot, the other one untouched', [name(1025), name(1026)]);
    await project(0);
    check(number(1025) === strings && u.samples.has(strings), 'the first project has what it had', name(1025));
});
await part('saving makes a new version and keeps the one before', async () => {
    await project(0); u.setSlot(1030, kit); await sleep(1100); await synced();
    await open(1026); E.edit.set(0, { volume: -3 }); await save(); await sent();
    check(number(1026) !== kit && number(1026) === number(1030) && u.samples.has(kit) && name(1026) === 'KIT ONE KEY EACH 2', 'in every slot of this project that had it', [name(1026), name(1030)]);
    check(notes().some(t => /The version before is still on the \+Drive: KIT ONE KEY EACH\./.test(t)), 'said', notes());
    let asked = ''; onDialog = d => { asked = $('dlg-body').textContent; d.close(''); }; press('Delete it'); await sleep(50);
    check(/save it on the Digitone first/.test(asked) && u.samples.has(kit), 'deleting it asks, and says to save the project first', asked);
    const now = number(1026); await open(1026); await save(); await sent();
    check(number(1026) === now && !p.uploads.length, 'saved without a change: nothing is sent');
    p.edits.clear(); await open(1026); check(!E.changed, 'read from the Digitone: not changed'); await save(); await sent(); check(number(1026) === now, 'nor then');
    await open(1026); E.edit.set(0, { volume: 0 }); E.edit.set(0, { volume: -3 }); check(!E.changed, 'changed and changed back: not changed'); E.close();
    await open(1026); $('ed-name').value = 'BOX'; await save(); await sleep(100); check(number(1026) === now && u.samples.get(now).name === 'BOX', 'only another name: renamed, the same one', u.samples.get(now).name);
    await project(0);
});
await part('a slot that changed while the editor was open', async () => {
    const c = number(1025); await open(1025); u.setSlot(1025, kit); await sleep(1100); await synced(); E.edit.set(0, { volume: -7 }); await save(); await sent();
    check(number(1025) === kit && L.slotsOf(number(1025)).includes(1025), 'the new one in it stays', name(1025)); u.setSlot(1025, c); await sleep(1100); await synced();
});
await part('a sound off its key before it was fetched', async () => {
    p.edits.clear(); await p.editMulti(entry(1025), 1025); await until(() => E.on); const e = E.edit, z = e.zones.length - 1, s = e.zones[z].s, was = e.sounds[s].name;
    e.sounds[s].pcm = null; e.remove(z); E.refresh(); await until(() => !e.missing.length); await save(); await sent();
    const n = L.slotsOf([...L.samples.values()].at(-1).number)[0] || 1025; await open(n);
    check(!E.edit.sounds.some(q => !q.pcm) && !E.edit.sounds.some(q => q.name === was && !q.pcm), 'is not kept as if it were here', E.edit.sounds.length); E.close();
    p.edits.clear(); await p.editMulti(entry(n), n); await until(() => E.on); const far = E.edit.sounds.at(-1); far.of = { number: number(n), id: 12345 }; await until(() => notes().some(t => /any more/.test(t)), 8000, 'a word about it').catch(() => {});
    check(!far.pcm && notes().some(t => /not on the \+Drive any more/.test(t)), 'nor read from another one than it came from', notes()); E.close();
});
await part('files dropped on a slot', async () => {
    await project(0); const was = number(2), free = 40;
    await p.takeFiles([file('Over.wav')], p.side[1], pointed(2)); await sent();
    check(name(2) === 'OVER' && notes().some(t => /OVER is in A002, where SNARE was/.test(t)), 'over what it held: said', notes()); press('Undo'); await sleep(200); await synced(); check(number(2) === was, 'and undone', name(2));
    const old = pointed(free); u.setSlot(free, was); await sleep(1100); await synced(); await p.takeFiles([file('Late one.wav', 8000)], p.side[1], old); await sent();
    check(number(free) === was && L.slotsOf([...L.samples.values()].find(e => e.name === 'LATE ONE').number).length === 1 && notes().some(t => /not what it was any more/.test(t)), 'a slot filled meanwhile: into a free one, and said', [name(free), notes()]);
    const there = pointed(50); await project(4); u.setSlot(50, was); await sleep(1100); await synced(); clear(); await p.takeFiles([file('Elsewhere.wav', 7000)], p.side[1], there); await sent();
    check(number(50) === was, 'another project meanwhile: its slot is not touched', name(50)); await project(0);
});
await part('Undo over newer changes', async () => {
    const was = number(1); await p.side[1].gone([{ slot: 1, key: 'n1' }]); await synced(); check(!number(1), 'a slot emptied');
    await p.takeFiles([file('Newer.wav', 6000)], p.side[1], pointed(1)); await sent(); check(name(1) === 'NEWER', 'and filled again'); clear(); const uu = p.undo.find(x => x.slots.length === 1 && x.slots[0] === 1 && x.left[0] === -1);
    p.undoIt(uu); await sleep(300); await synced(); check(name(1) === 'NEWER' && notes().some(t => /changed again since/.test(t)), 'the older change is not undone over it', [name(1), notes()]);
    await p.putIntoProject([was], 60); await synced(); u.setSlot(60, number(3)); await sleep(1100); await synced(); clear(); p.undoLast(); await sleep(300); await synced(); check(number(60) === number(3), 'nor over what the Digitone put there', [name(60), notes()]);
});
await part('another project before the rest of a batch has arrived', async () => {
    await project(4); u.setSlot(1, number(3) || kit - 1); u.save(4, 'NIGHT SET'); const theirs = number(1); await project(0); const was = number(1), run = p.takeFiles([file('First.wav', 5000), file('Second.wav', 90000)], p.side[1], pointed(1));
    await until(() => name(1) === 'FIRST', 20000, 'the first one'); u.open(4); await run; await sent();
    check(!notes().some(t => /is in A001/.test(t)) && notes().some(t => /A project was loaded on the Digitone meanwhile/.test(t)), 'nothing is said about its slots, and that they are the other one\'s', notes()); p.undoLast(); await sleep(300); await synced(); check(number(1) === theirs, 'Undo leaves them alone', name(1));
    await project(0); u.setSlot(1, was); await sleep(1100); await synced(); clear(); await p.putIntoProject([was], 70); await synced(); await project(4); press('Undo'); await sleep(100); check(notes().some(t => /A project was loaded on the Digitone since/.test(t)), 'a message from before it was loaded: said', notes()); await project(0);
});
await part('saved unchanged, and not in this project', async () => {
    await project(0); for (const n of L.slotsOf(kit)) u.setSlot(n, 0); await sleep(1100); await synced(); await p.editMulti(L.samples.get(kit)); await until(() => E.on); await until(() => !E.edit.missing.length); const says = $('ed-where').textContent; await save(); await synced();
    check(L.slotsOf(kit).length === 1 && says === `MULTI, MULT ${L.slotsOf(kit)[0] - 1024}`, 'it goes where the editor says', [says, L.slotsOf(kit)]);
});
await part('slices and loops of one file', async () => {
    const text = ['<group> sample=break.wav', '<region> key=36 end=999', '<region> key=37 offset=1000 end=1999', '<region> key=38 loop_mode=loop_continuous loop_start=200 loop_end=700'].join('\n'), f = file('break.wav', 4000, 0.03);
    await p.takeFiles([{ file: new File([text], 'Break.sfz'), dir: [] }, f], p.side[2]); await until(() => E.on); check(E.edit.sounds.map(s => s.frames).join() === '1000,1000,701', 'cut as the SFZ file says', E.edit.sounds.map(s => s.frames)); await save(); await sent();
    const e = [...u.samples.values()].find(x => x.name === 'BREAK'), r = readPack(new Uint8Array(e.data.buffer.slice(e.data.byteOffset, e.data.byteOffset + e.data.byteLength)));
    const { zones } = zonesOfSfz(parseSfz(text)), bytes = new Uint8Array(await f.file.arrayBuffer()), pcm = new Int16Array(bytes.buffer, 44, 4000), audio = new Map([['break.wav', soundFor({ channels: [Float32Array.from(pcm, x => x / 32767)], rate: 48000 }, bytes)]]), direct = readPack(buildPack('BREAK', zones, audio).bytes);
    check(r.zones.map(z => `${z.lo}/${z.frames}/${z.loop}/${z.loopAt}`).join() === direct.zones.map(z => `${z.lo}/${z.frames}/${z.loop}/${z.loopAt}`).join(), 'and so they arrive', r.zones.map(z => [z.lo, z.frames, z.loop, z.loopAt]));
});
await part('folders, and one that did not arrive', async () => {
    const drums = [...L.folders.values()].find(f => f.name === 'DRUMS').number, s = p.side[2]; s.open('drive', drums);
    await p.takeFiles([file('One.wav', 5000), file('Two.wav', 5000, 0.07)], s); await until(() => E.on); $('ed-name').value = 'IN DRUMS'; await save(); await sent();
    const e = [...u.samples.values()].find(x => x.name === 'IN DRUMS'); check(e && e.folder === drums && !L.slotsOf([...L.samples.values()].find(x => x.name === 'IN DRUMS').number).length, 'with a folder of the +Drive open: into it, and in no slot', e && e.folder);
    s.open('project', 0); await p.putIntoProject([[...L.samples.values()].find(x => x.name === 'IN DRUMS').number], 1040); await synced(); const n = L.slotsOf([...L.samples.values()].find(x => x.name === 'IN DRUMS').number)[0], had = number(n);
    clear(); await open(n); E.edit.set(0, { volume: -11 }); E.save(); await until(() => p.uploads.length && p.uploads[0].ctl); p.uploads[0].ctl.abort(); await sent();
    check(number(n) === had && notes().some(t => /IN DRUMS( 2)? was not sent/.test(t)), 'a change that was cancelled: the slot keeps what it had', notes());
    press('Open it again'); await until(() => E.on); check(E.edit.zones[0].volume === -11 && E.changed, 'and it can be opened again as it was made'); await save(); await sent();
    check(number(n) !== had && u.samples.get(number(n)).folder === drums, 'sent then: in its slot, in the folder of the one before', [name(n), u.samples.get(number(n)).folder]);
});
await part('the link lost between a slot\'s change and its answer', async () => {
    await project(0); const first = p.side[1].next()[0], run = p.takeFiles([file('Twice.wav', 6500)], p.side[1]); await until(() => p.uploads.length); const job = p.uploads[0];
    await run; await sent();
    const e = [...L.samples.values()].find(x => x.name === 'TWICE'); check(L.slotsOf(e.number).join() === String(first), 'one slot', L.slotsOf(e.number));
    // the same job once more, as after a link that was lost with the answer to its last step
    const again = { ...job, resume: { number: e.number }, batch: { ...job.batch, left: 1, slots: [], numbers: [], already: [], failed: [], over: [], lost: [] }, project: p.state().generation }; p.reserved.set(job.slot, job.name); p.uploads.push(again); p.pump(); await sent();
    check(L.slotsOf(e.number).join() === String(first), 'and one slot still when it is sent on', L.slotsOf(e.number));
});

// ---- what the third review found (29 December 2026), each with the order of events that showed it ----
const D = await import('./drivelib.js'), top = () => `${$('now-h').textContent} | ${$('now-where').children.map(c => (typeof c === 'string' ? c : c.textContent)).join(' ')}`;
const cutAt = (what, carried) => { const h = u.handle.bind(u); let dead = false; u.handle = b => { if (dead) return null; if (!what(b)) return h(b); if (carried) h(b); dead = true; return null; }; return { h, dead: () => dead }; };
const back = async cut => { u.handle = cut.h; await $('connect').onclick(); await synced(); };
const lost = cut => until(() => cut.dead() && !p.state(), 120000, 'the page to notice that the link is gone');
const isAssign = b => b[5] === D.CMD.ASSIGN, find = n => [...L.samples.values()].find(e => e.name === n);
let level = -4;
const other = () => { level -= 0.37; E.edit.set(0, { volume: level }); return level; };              // a change that no pack of before has
const empty = async n => { const k = p.undo.length; p.side[1].gone([{ slot: n, key: `n${n}` }]); await until(() => !number(n) && p.undo.length > k); await synced(); };

await part('the editor is not taken from what is open', async () => {
    await open(1026); E.edit.set(0, { volume: -3 }); await save(); await sent(); clear();        // kept here, so it opens at once
    const a = p.editMulti(entry(1025), 1025), b = p.editMulti(entry(1026), 1026), its = entry(1026).name; await until(() => E.on); E.edit.set(1, { volume: -20 }); await a; await b; await sleep(300);
    check(E.edit.name === its && E.changed && E.edit.zones.some(z => z.volume === -20), 'by another one whose reading was asked for before', E.edit.name); E.close();
    const run = p.takeFiles(Array.from({ length: 30 }, (_, i) => file(`Piano ${i}.wav`, 60000, 0.01 + i / 1000)), p.side[2]); await p.editMulti(entry(1026), 1026); await until(() => E.on); E.edit.set(0, { volume: -21 }); await run; await sleep(100);
    check(E.edit.name === its && notes().some(t => /PIANO is read\. Open it when/.test(t)), 'nor by files that were read meanwhile: said', [E.edit.name, notes()]);
    press('Open it'); check(E.edit.name === its && notes().some(t => /PIANO is read/.test(t)) && notes().some(t => /Finish the multi-sample/.test(t)), 'they wait as long as it is open', notes());
    E.close(); press('Open it'); check(E.on && E.edit.name === 'PIANO' && E.edit.zones.length === 30 && !notes().some(t => /PIANO is read/.test(t)), 'and open then', E.edit && E.edit.name); E.close();
});
await part('another project right after a change', async () => {
    await project(0); u.save(0, 'FIRST LIGHT'); const list = () => u.list.map(r => (r ? r.number : 0)).join(), r = u.reply.bind(u); let armed = false; u.open(4); const night = list(); u.open(0); await sleep(1100); await synced();
    u.reply = (cmd, b) => { if (armed && cmd !== D.CMD.ASSIGN) { armed = false; u.open(4); } const x = r(cmd, b); if (cmd === D.CMD.ASSIGN) armed = true; return x; };
    clear(); await p.putIntoProject([number(1)], 2, true); await sleep(300); await synced(); u.reply = r;
    check(p.state().projectName === 'NIGHT SET' && !p.undo.length && !notes().some(t => /is in A002/.test(t)) && notes().some(t => /right after that\. The change was made in the one before/.test(t)), 'its Undo is not filed under the new one, and it is said', [p.undo.length, notes()]);
    p.undoLast(); await sleep(300); await synced(); check(list() === night, 'the new one stays as it was'); await project(0);
    for (const [what, act, cmd] of [['a sound put there', () => p.putIntoProject([number(1)], 2, true), D.CMD.ASSIGN], ['two swapped', () => p.swapSlots(2, 5), D.CMD.SWAP]]) {
        await project(0); let once = 0; u.reply = (c, b) => { if (c === cmd && !once++) u.open(4); return r(c, b); }; clear(); await act(); await sleep(300); await synced(); u.reply = r;
        check(notes().some(t => /NIGHT SET was loaded on the Digitone at that very moment, so the change went into it: .*load it again on the Digitone before you save it/.test(t)) && !notes().some(t => /is in A00/.test(t)) && !p.undo.length, `at the very moment of the change, ${what}: said, with what to do, and nothing to undo`, notes());
        u.open(4); await sleep(1100); await synced(); check(list() === night, 'and that brings it back');
    }
    await project(0); let once = 0; u.reply = (c, b) => { if (c === D.CMD.ASSIGN && !once++) u.open(4); return r(c, b); }; clear(); await p.takeFiles([file('Astray.wav', 5500)], p.side[1], pointed(2)); await sent(); u.reply = r;
    check(notes().some(t => /at that very moment/.test(t)) && !p.undo.length && /On the \+Drive\. Add it/.test(top()), 'the same with a file that was sent', [notes(), top()]); await project(0);
});
await part('Cancel when the link is gone', async () => {
    await open(1026); const v = other(); E.save(); await until(() => p.uploads.length && p.uploads[0].resume && p.uploads[0].frac > 0); const h = u.handle; u.handle = () => null; clear(); await sleep(100); p.uploads[0].ctl.abort();
    await until(() => !p.uploads.length, 60000, 'the queue to end'); check(notes().some(t => /was not sent/.test(t)) && !/sent on/.test($('unit-say').textContent), 'the change is still here, and nothing else is promised', [notes(), $('unit-say').textContent]);
    u.handle = h; await $('connect').onclick(); await synced(); press('Open it again'); await until(() => E.on); check(E.edit.zones[0].volume === v && E.changed, 'and opens again as it was made'); E.close(); clear();
    p.takeFiles([file('Long.wav', 300000)], p.side[1]); await until(() => p.uploads.length && p.uploads[0].frac > 0.1); u.handle = () => null; await until(() => !p.state(), 60000); await sleep(200); const acts = () => $('acts').children.map(a => a.children[0].textContent);
    check(acts().join() === '1 file waiting for the Digitone', 'a file that waits says so', acts()); $('acts').children[0].children[1].onclick(); await sleep(100); check(!acts().length && !p.uploads.length && !p.reserved.size, 'cancelled then: the word is gone too', acts()); u.handle = h; await $('connect').onclick(); await synced();
});
await part('a message that holds a change', async () => {
    await open(1026); const v = other(); E.save(); await until(() => p.uploads.length && p.uploads[0].ctl); p.uploads[0].ctl.abort(); await sent(); const there = () => notes().some(t => /was not sent/.test(t));
    await open(1025); press('Open it again'); check(there() && E.edit.name === entry(1025).name, 'stays when another multi-sample is open', notes()); E.close();
    for (const n of [1, 2, 3, 5]) await empty(n); check(there() && notes().length <= 3, 'and whatever is said after it', notes());
    const h = u.handle; u.handle = () => null; await until(() => !p.state(), 60000); press('Open it again'); check(there() && !E.on, 'and while the Digitone is away', notes()); u.handle = h; await $('connect').onclick(); await synced(); press('Open it again'); check(E.on && E.edit.zones[0].volume === v && !there(), 'then it opens'); E.close();
});
await part('a change from before the link was lost', async () => {
    u.open(4); const was = name(200); u.open(0); await sleep(1300); await synced(); const h = u.handle.bind(u); let seen = 0; u.handle = b => { if (isAssign(b) && !seen++) return null; return h(b); };
    clear(); const act = p.putIntoProject([number(1)], 200); await until(() => seen); const c = $('connect').onclick(); u.open(4); await c; await act; await sleep(4000); await synced(); u.handle = h;
    check(p.state().projectName === 'NIGHT SET' && name(200) === was && seen === 1, 'is not made once more when it is back, with another project loaded', [name(200), seen]); check(notes().some(t => /disconnected at that moment/.test(t)), 'and that is said', notes()); await project(0);
});
await part('Undo when the link is gone', async () => {
    await project(0); const a = number(1), b = number(3), s = p.side[1]; await empty(1); await empty(3); const h = u.handle; u.handle = () => null; clear(); p.undoLast(); await until(() => !p.state(), 60000);
    await until(() => p.undo.length === 2, 3000).catch(() => {}); check(p.undo.length === 2 && notes().some(t => /A003: the Undo may not have arrived/.test(t)), 'it is not forgotten', [p.undo.length, notes()]); clear(); p.undoLast(); check(notes().join() === 'Connect the Digitone first.', 'and says why it cannot be done now', notes());
    u.handle = h; await $('connect').onclick(); await synced(); p.undoLast(); await until(() => number(3) === b, 8000); await synced(); check(number(3) === b && !number(1), 'then the last change is the first to go'); p.undoLast(); await until(() => number(1) === a, 8000); check(number(1) === a, 'and the one before after it');
    await synced(); await empty(3); const c2 = cutAt(isAssign, true); clear(); p.undoLast(); await lost(c2); await back(c2); check(number(3) === b, 'done with only its answer lost');
    p.undoLast(); await until(() => $('live').textContent === 'Undone.', 4000).catch(() => {}); check(number(3) === b && $('live').textContent === 'Undone.' && !notes().some(t => /changed again/.test(t)), 'undone once more: it is so already', [$('live').textContent, notes()]);
});
await part('a file that is sent on after its slot was filled', async () => {
    const was = number(2); for (const carried of [false, true]) {
        clear(); const cut = cutAt(isAssign, carried), n = `OVER ${carried ? 'B' : 'A'}`; p.takeFiles([file(`${n}.wav`, 6000 + carried)], p.side[1], pointed(2)); await lost(cut); await back(cut); await sent(); const t = p.told();
        check(name(2) === n && t.numbers.length === 1 && t.slots.join() === '2' && notes().filter(x => /is in A002/.test(x)).length === 1 && /turn SAMP to A2$/.test(top()), `counted and said once, the change ${carried ? 'carried out' : 'lost'}`, [name(2), t, notes(), top()]);
        p.undoLast(); await until(() => number(2) === was, 8000).catch(() => {}); await synced(); check(number(2) === was, 'and undone', name(2));
    }
    const kit = number(1026); u.setSlot(1030, kit); await sleep(1100); await synced(); await open(1026); other(); const cut = cutAt(isAssign, true); E.save(); await until(() => !E.on); await lost(cut); await back(cut); await sent();
    check(number(1026) !== kit && number(1026) === number(1030), 'a change of one in two slots'); p.undoLast(); await until(() => number(1026) === kit, 8000).catch(() => {}); await synced(); check(number(1026) === kit && number(1030) === kit, 'Undo brings back both', [name(1026), name(1030)]);
});
await part('a change whose own slot was filled meanwhile', async () => {
    const kit = number(1026); for (const n of L.slotsOf(kit)) if (n !== 1026) u.setSlot(n, 0); await sleep(1100); await synced(); await open(1026); other(); clear(); E.save(); await until(() => p.uploads.length && p.uploads[0].resume); u.setSlot(1026, number(1025)); await sent(); u.setSlot(1026, kit); const alone = L.slotsOf([...L.samples.values()].at(-1).number);
    check(alone.length === 1 && alone[0] !== 1026 && notes().some(t => new RegExp(`MULT 2 was changed meanwhile, so .* is in MULT ${alone[0] - 1024}`).test(t)), 'in no other slot: into the next free one, said', [alone, notes()]);
    u.setSlot(alone[0], 0); u.setSlot(1030, kit); await sleep(1100); await synced(); await open(1026); other(); clear(); E.save(); await until(() => p.uploads.length && p.uploads[0].resume); const strings = number(1025); u.setSlot(1026, strings); await sent();
    const n = number(1030); check(n !== kit && number(1026) === strings && L.slotsOf(n).join() === '1030' && notes().some(t => /MULT 2 was changed meanwhile, so .* is in MULT 6/.test(t)), 'in another slot too: only there, said', [L.slotsOf(n), notes()]);
    p.undoLast(); await until(() => number(1030) === kit, 8000).catch(() => {}); check(number(1030) === kit, 'and that can be undone', name(1030)); u.setSlot(1026, kit); await sleep(1100); await synced();
});
await part('room for a change of one in two slots', async () => {
    const kit = number(1026); u.setSlot(1030, kit); await sleep(1100); await synced(); await open(1026); other();
    const big = u.addSample({ name: 'BIG', count: Math.floor((D.SOUND_BYTES - u.soundOf(u.named()) - 40000) / 2) }); u.loadSpeed = 1e9; u.setSlot(100, big); u.kick(); await until(() => L.slots[100].state === 3); await sleep(1200); clear(); E.save(); await sent();
    check(number(1026) !== kit && number(1026) === number(1030) && !notes().some(t => /sound memory/.test(t)), 'the one before leaves it: it fits', [name(1026), notes()]); u.setSlot(100, 0); await sleep(1100); await synced();
});
await part('what the top says', async () => {
    await project(0); await p.takeFiles([file('Over.wav', 6100)], p.side[1], pointed(2)); await sent(); check(/^OVER is on your Digitone \| .* turn SAMP to A2$/.test(top()), 'where it is', top()); p.undoLast(); await until(() => name(2) !== 'OVER', 8000); await synced(); await sleep(100);
    check(/^OVER is on your Digitone \| On the \+Drive\. Add it/.test(top()), 'after Undo: in no slot', top()); await p.putIntoProject([find('OVER').number], 60); await synced(); check(/^OVER is in this project \| .* turn SAMP to A60$/.test(top()), 'added', top());
    p.undoLast(); await until(() => !number(60), 8000); await synced(); await sleep(100); check(/^FIRST LIGHT/.test(top()), 'and undone: the project', top());
    const run = p.takeFiles([file('Mine one.wav', 5000), file('Mine two.wav', 90000)], p.side[1], pointed(40)); await until(() => name(40) === 'MINE ONE'); u.open(4); u.setSlot(40, number(1)); await run; await sent(); await sleep(200);
    check(/On the \+Drive\. Add them/.test(top()) && !/A40/.test($('live').textContent), 'another project before the second one: not the first one\'s slot there', [top(), $('live').textContent]); await project(0);
});
await part('it has arrived, and only a reading after it was refused', async () => {
    await open(1026); other(); clear(); let on = false; const r = u.reply.bind(u);
    u.reply = (c, b) => { if (c === D.CMD.ASSIGN) on = true; else if (on && c === D.CMD.SLOTS) { on = false; return Uint8Array.from([...r(D.CMD.STATUS, []).slice(0, 5), c | 0x40, D.ST.DRIVE, 0xF7]); } return r(c, b); };
    E.save(); await sent(); u.reply = r; check(!notes().some(t => /not on the Digitone|was not sent/.test(t)) && /turn MULT to 2$/.test(top()), 'it is not called missing', [notes(), top()]);
});
await part('only its name saved', async () => {
    await project(0); const kit = number(1026); await open(1026); $('ed-name').value = 'BOX'; E.save(); await sleep(20); E.edit.set(0, { volume: -30 }); E.did(); await sleep(600); check(E.on && E.changed && u.samples.get(kit).name === 'BOX', 'changed again before that was done: it stays open', [E.on, u.samples.get(kit).name]);
    await save(); await sent(); await open(1026); check(E.edit.zones[0].volume === -30, 'and is saved with the next press', E.edit.zones[0].volume); E.close();
    for (const n of L.slotsOf(kit)) u.setSlot(n, 0); await sleep(1100); await synced(); await p.editMulti(L.samples.get(kit)); await until(() => E.on && !E.edit.missing.length); $('ed-name').value = 'BOX NINE'; let once = 0; const r = u.reply.bind(u);
    u.reply = (c, b) => { const x = r(c, b); if (c === D.CMD.RENAME && !once++) setTimeout(() => u.open(4), 0); return x; }; clear(); E.save(); await until(() => !E.on); await sleep(300); await synced(); u.reply = r;
    check(p.state().projectName === 'NIGHT SET' && !L.slotsOf(kit).length && notes().some(t => /on the \+Drive only/.test(t)), 'another project loaded meanwhile: it is not put into that one, and that is said', [L.slotsOf(kit), notes()]); await project(0);
});
await part('a damaged sound', async () => {
    globalThis.AudioContext = class { constructor() { this.currentTime = 0; this.destination = {}; } resume() {} createBuffer(c, n) { return { getChannelData: () => new Float32Array(n) }; } createGain() { return { gain: { value: 1, setTargetAtTime() {}, setValueAtTime() {}, linearRampToValueAtTime() {}, exponentialRampToValueAtTime() {}, cancelScheduledValues() {} }, connect: x => x, disconnect() {} }; } createBufferSource() { return { playbackRate: {}, connect: x => x, start() {}, stop() {}, disconnect() {} }; } };
    const good16 = Int16Array.from({ length: 9000 }, (_, i) => 20000 * Math.sin(i / 20)), n = u.addSample({ name: 'MINE', frames: good16 }); u.samples.get(n).data = good16.slice().fill(12345, 3000, 6000); u.setSlot(50, n); u.kick(); await until(() => L.samples.has(n) && L.slots[50].state === 4, 20000, 'damaged');
    $('build').onclick(); await until(() => E.on); clear(); E.add({ entry: L.samples.get(n), number: n, name: 'MINE' }, 60, 127); await until(() => !E.edit.missing.length); check(notes().some(t => /MINE is damaged on the \+Drive/.test(t)), 'onto a key: said', notes()); E.close(); u.setSlot(50, 0); await sleep(1100); await synced();
    for (const cutIt of [false, true]) {
        const f = cutIt ? 'Third.wav' : 'Second.wav', at = cutIt ? 52 : 51; await p.takeFiles([file(f, 7000 + at)], p.side[1], pointed(at)); await sent(); const first = number(at); u.faults.failAtLoad.add(first); u.sound.delete(first); u.bad.add(first); u.revSlots++; await until(() => L.slots[at].state === 4, 20000, 'damaged'); clear(); p.undo.length = 0;
        const cut = cutIt && cutAt(isAssign, false); p.takeFiles([file(f, 7000 + at)], p.side[1], pointed(at)); await until(() => p.uploads.length); if (cut) { await lost(cut); await back(cut); } await sent();
        const id = u.samples.get(number(at)).id, all = [...u.samples.values()].filter(e => e.id === id).length; check(number(at) !== first && all === 1 && L.slotsOf(number(at)).join() === String(at) && !p.undo.length, `sent again onto its own slot${cutIt ? ', the link lost in between' : ''}: in its place, once, and nothing to undo`, [name(at), all, L.slotsOf(number(at)), p.undo.length]);
    }
});
await part('a number that was given again', async () => {
    onDialog = d => d.close('ok'); await p.takeFiles([file('Lead.wav', 7000)], p.side[1], pointed(50)); await sent(); const lead = number(50), x = L.samples.get(lead); await p.putIntoProject([number(3)], 50, true); await synced(); const now = number(50);
    p.side[1].open('drive', 0); p.side[1].gone([{ number: lead, name: 'LEAD', x }]); p.side[1].open('project'); await until(() => !u.samples.has(lead)); await synced(); u.nextNumber = lead; await p.takeFiles([file('Other.wav', 8000, 0.2)], p.side[1]); await sent(); check(find('OTHER').number === lead, 'another sound has it now');
    clear(); const uu = p.undo.find(q => q.slots[0] === 50 && q.was[0].number === lead); p.undoIt(uu); await sleep(400); await synced(); check(number(50) === now && notes().some(t => /What A050 held is not on the \+Drive any more/.test(t)), 'Undo does not take it for the old one', [name(50), notes()]);
    const other = L.samples.get(lead); let asks = 0; onDialog = d => { asks++; u.samples.set(lead, { ...u.samples.get(lead), id: 77, frames: 4321, name: 'THIRD' }); u.revLib++; setTimeout(() => d.close('ok'), 0); }; p.side[1].open('drive', 0); p.side[1].gone([{ number: lead, name: 'OTHER', x: other }]); await sleep(1500); check(asks === 1 && u.samples.has(lead), 'nor does Delete, when it changed while it asked', u.samples.has(lead)); p.side[1].open('project');
});

// ---- and what the reading of those corrections found ----
await part('a change that has to be asked for again', async () => {
    const list = () => u.list.map(r => (r ? r.number : 0)).join(), h = u.handle.bind(u); await project(0); u.save(0, 'FIRST LIGHT'); u.open(4); const night = list(); u.open(0); await sleep(1100); await synced();
    for (const [what, act, cmd] of [['put', () => p.putIntoProject([number(1)], 2, true), D.CMD.ASSIGN], ['swapped', () => p.swapSlots(2, 5), D.CMD.SWAP]]) for (const carried of [true, false]) {
        await project(0); let n = 0; u.handle = b => { if (b[5] !== cmd || n++) return h(b); if (carried) h(b); setTimeout(() => u.open(4), 1000); return null; }; clear(); await act(); await sleep(300); await synced(); u.handle = h;
        check(n === 1 && list() === night && notes().some(t => /loaded on the Digitone before it answered\. The change may be made in the one before/.test(t)), `${what}, its ${carried ? 'answer' : 'message'} lost, another project by then: not there, and said`, [n, notes()]);
    }
    await project(0); let n = 0; u.handle = b => (b[5] === D.CMD.ASSIGN && !n++ ? null : h(b)); clear(); await p.putIntoProject([number(1)], 2, true); await synced(); u.handle = h; check(n === 2 && number(2) === number(1) && notes().some(t => /is in A002/.test(t)), 'the same project still: asked again and done', [n, notes()]); p.undoLast(); await sleep(500); await synced();
    const r = u.reply.bind(u); let busy = 0; u.reply = (c, b) => { if (c !== D.CMD.ASSIGN || busy > 4) return r(c, b); if (++busy === 2) u.open(4); const x = r(D.CMD.STATUS, []); x[5] = c | 0x40; x[6] = D.ST.BUSY; return x; };
    clear(); await p.putIntoProject([number(1)], 2, true); await sleep(300); await synced(); u.reply = r; check(busy === 2 && list() === night && notes().some(t => /Nothing was done/.test(t)), 'busy while it loads another project: given up at once', [busy, notes()]);
    await project(0); let g = 0; const many70 = Array.from({ length: 70 }, (_, i) => u.addSample({ name: `M${i}`, count: 3000 + i })); await until(() => many70.every(x => L.samples.has(x))); u.reply = (c, b) => { if (c === D.CMD.ASSIGN && ++g === 2) u.open(4); return r(c, b); };
    clear(); await p.putIntoProject(many70, 400); await sleep(300); await synced(); u.reply = r; check(g === 2 && notes().some(t => /at that very moment.* 64 slots had been changed in the project before\./.test(t)), 'in the middle of many slots: said how far it came', notes()); await project(0);
});
await part('Undo pressed at once', async () => {
    const a = number(2), b = number(5); await p.putIntoProject([number(1)], 2, true); await synced(); p.side[1].gone([{ slot: 5, key: 'n5' }]); p.undoLast(); await sleep(1500); await synced();
    check(number(5) === b && number(2) === number(1), 'takes back the change that was just made, not the one before', [name(5), name(2)]); p.undoLast(); await sleep(800); await synced(); check(number(2) === a, 'which comes next');
    await p.putIntoProject([number(1)], 2, true); await sleep(200); const old = p.undo.at(-1); await p.takeFiles([file('Later.wav', 6200)], p.side[1], pointed(2)); await sent(); clear(); p.undoIt(old); await sleep(600);
    check(name(2) === 'LATER' && notes().some(t => /Undo the later change first/.test(t)) && p.undo[0] === old, 'an older one has to wait for the later one, and is kept', [name(2), notes()]); p.undoLast(); await sleep(600); p.undoLast(); await sleep(600); await synced(); check(number(2) === a, 'then both go back', name(2));
});
await part('arrived, and the reading that looks at it is refused', async () => {
    const r = u.reply.bind(u), no = c => Uint8Array.from([...r(D.CMD.STATUS, []).slice(0, 5), c | 0x40, D.ST.DRIVE, 0xF7]);
    for (const times of [1, 3]) { const kit = number(1026); await open(1026); other(); clear(); let on = false, k = 0; u.reply = (c, b) => { if (c === D.CMD.END) on = true; else if (on && c === D.CMD.LIB && k < times) { k++; return no(c); } return r(c, b); };
        E.save(); await sent(); u.reply = r; await sleep(1200); await synced(); check(number(1026) !== kit && u.samples.has(number(1026)) && !notes().some(t => /not on the Digitone/.test(t)), `${times === 1 ? 'once' : 'every time'}: it goes into its slot all the same`, [name(1026), notes()]); }
});
await part('messages that are over', async () => {
    await open(1026); other(); u.faults.driveErrors = 9; clear(); E.save(); await sent(); check(notes().some(t => /is not on the Digitone/.test(t)), 'a change that the +Drive refused', notes()); u.faults.driveErrors = 0; press('Send again'); await sent(); await sleep(200); check(!notes().some(t => /is not on the Digitone/.test(t)), 'sent again: nothing is missing any more', notes());
    await open(1026); other(); const cut = cutAt(b => b[5] === D.CMD.END, true); clear(); E.save(); await until(() => cut.dead()); p.uploads[0].ctl.abort(); await until(() => !p.uploads.length, 60000); await sleep(200);
    check(notes().some(t => /gone before it said whether KIT .* arrived/.test(t)) && !notes().some(t => /was not sent/.test(t)), 'Cancel after its last step went out: it may be there, and that is said', notes()); await back(cut); clear();
    const s = p.side[1]; await p.takeFiles([file('Same.wav', 6300)], s, pointed(60)); await sent(); const n = number(60), c2 = cutAt(isAssign, false); clear(); p.takeFiles([file('Same.wav', 6300)], s, pointed(3)); await lost(c2); u.drop(n); await back(c2); await sent();
    check(name(3) === 'SAME' && number(3) !== n && !notes().some(t => /was not sent again/.test(t)), 'one that was there and is deleted while the link is away: sent after all, and not called sent before', [name(3), notes()]);
});
await part('a repaired sound whose project was loaded again', async () => {
    await p.takeFiles([file('Mine.wav', 6400)], p.side[1], pointed(50)); await sent(); const first = number(50); u.save(0, 'FIRST LIGHT'); u.faults.failAtLoad.add(first); u.sound.delete(first); u.bad.add(first); u.revSlots++; await until(() => L.slots[50].state === 4, 20000, 'damaged');
    const cut = cutAt(isAssign, false); clear(); p.takeFiles([file('Mine.wav', 6400)], p.side[1], pointed(50)); await lost(cut); u.open(4); u.open(0); await back(cut); await sent(); await sleep(300);
    check(number(50) !== first && !u.samples.has(first) && !notes().some(t => /\+Drive only/.test(t)) && /turn SAMP to A50$/.test(top()), 'it is in its slot, and the page says so', [number(50), notes(), top()]);
});
await part('another Digitone that has loaded as many projects', async () => {
    await empty(3); check(p.undo.length === 1, 'a change to undo'); const h = u.handle; u.handle = () => null; await until(() => !p.state(), 60000); u.project = { slot: 9, name: 'OTHER ONE' }; u.setSlot(9, number(1)); u.handle = h; await $('connect').onclick(); await synced(); check(!p.undo.length && p.state().projectName === 'OTHER ONE', 'is not taken for the same', p.undo.length);
});
await part('what was dropped in the last moment before a slot', async () => {
    const kit = number(1026); u.setSlot(1026, 0); await sleep(1100); await synced(); await p.editMulti(L.samples.get(kit)); await until(() => E.on && !E.edit.missing.length); clear(); E.save(); await sleep(5); other(); await sleep(900);
    check(E.on && notes().some(t => /changed in the last moment is not saved yet/.test(t)) && L.slotsOf(kit).length === 1, 'saved for a slot only, and changed: it stays open, and says why', [E.on, notes()]); E.close();
});
await part('many slots, stopped on the way', async () => {
    const all = Array.from({ length: 100 }, (_, i) => u.addSample({ name: `M${i}`, count: 3000 + i })), at = i => 301 + i + (301 + i >= 384 ? 1 : 0); all.forEach((n, i) => u.setSlot(at(i), n)); await until(() => all.every((n, i) => L.samples.has(n) && L.slots[at(i)].number === n), 30000);
    const left = () => all.filter((n, i) => number(at(i)) === n).length, items = all.map((n, i) => ({ slot: at(i), key: `n${at(i)}` })), r = u.reply.bind(u);
    for (const how of ['refused', 'its message lost with the link', 'its answer lost with the link']) {
        clear(); p.undo.length = 0; let k = 0, cut = null; if (how === 'refused') u.reply = (c, b) => (c === D.CMD.ASSIGN && ++k === 2 ? Uint8Array.from([...r(D.CMD.STATUS, []).slice(0, 5), c | 0x40, D.ST.DRIVE, 0xF7]) : r(c, b)); else cut = cutAt(b => isAssign(b) && ++k === 2, /answer/.test(how));
        p.side[1].gone(items); if (cut) { await lost(cut); await sleep(200); } else await until(() => notes().length > 1, 20000); const said = notes(), gone = 100 - left(); u.reply = r; if (cut) await back(cut);
        check(gone === (/answer/.test(how) ? 100 : 64) && said.some(t => /^64 of 100 slots were changed before that\.$/.test(t)) && p.undo.length === 1, `the second message ${how}: said how far it came`, [gone, said, p.undo.length]);
        press('Undo'); await until(() => left() === 100, 20000).catch(() => {}); await synced(); check(left() === 100, 'and Undo brings all of them back', left());
    }
    const was = number(2), first = number(1); await p.putIntoProject([first], 2, true); await synced(); await empty(5); const cut = cutAt(isAssign, false); p.side[1].gone([{ slot: 3, key: 'n3' }]); await lost(cut); await back(cut); check(p.undo.length === 3 && number(3) > 0, 'one slot, and it was never changed: kept as perhaps made', p.undo.length);
    p.undoLast(); await until(() => number(5) > 0, 8000).catch(() => {}); await synced(); check(number(5) > 0 && number(2) === first, 'Undo takes back the one before it, that was made', [name(5), name(2)]); p.undoLast(); await until(() => number(2) === was, 8000).catch(() => {}); check(number(2) === was, 'then the next');
});
await part('an Undo whose answer is lost as well', async () => {
    const was = number(2), first = number(1), bass = number(5); await p.putIntoProject([first], 2, true); await synced(); const c1 = cutAt(isAssign, true); p.side[1].gone([{ slot: 5, key: 'n5' }]); await lost(c1); await back(c1); check(!number(5) && p.undo.length === 2, 'a change that was made, its answer lost: it can be undone', p.undo.length);
    const c2 = cutAt(isAssign, true); p.undoLast(); await lost(c2); await back(c2); check(number(5) === bass && number(2) === first, 'undone, that answer lost too'); p.undoLast(); await sleep(900); await synced();
    check(number(5) === bass && number(2) === first && $('live').textContent === 'Undone.', 'Undo once more ends there, and leaves the change before it alone', [name(5), name(2)]); p.undoLast(); await until(() => number(2) === was, 8000).catch(() => {}); check(number(2) === was, 'which is next');
});
await part('the project saved while the Digitone was away', async () => {
    u.newProject(); await sleep(1100); await synced(); const a = [...L.samples.values()].find(e => e.kind === 1).number; await p.putIntoProject([a], 1); await synced(); const n = p.undo.length, cut = cutAt(isAssign, false); clear(); p.takeFiles([file('Mine.wav', 6600)], p.side[1], pointed(2)); await lost(cut); u.save(12, 'NEW NAME'); await back(cut); await sent();
    check(p.state().projectName === 'NEW NAME' && name(2) === 'MINE' && !notes().some(t => /A project was loaded/.test(t)) && p.undo.length >= n && n === 1, 'is the same project: the file goes into its slot, and Undo stays', [name(2), notes(), p.undo.length]);
    const mine = number(2), c2 = cutAt(isAssign, true); clear(); p.takeFiles([file('Over.wav', 6700)], p.side[1], pointed(2)); await lost(c2); u.save(13, 'NAME TWO'); await back(c2); await sent(); check(name(2) === 'OVER' && !notes().some(t => /A project was loaded/.test(t)) && notes().some(t => /OVER is in A002, where MINE was/.test(t)), 'also when the file had gone in and only the answer was lost', [name(2), notes()]);
    p.undoLast(); await until(() => number(2) === mine, 8000).catch(() => {}); await synced(); const k = p.undo.length, c3 = cutAt(isAssign, true); p.side[1].gone([{ slot: 1, key: 'n1' }]); await lost(c3); u.save(14, 'NAME THREE'); await back(c3); check(!number(1) && p.undo.length === k + 1, 'and when one was removed', [name(1), p.undo.length]); p.undoLast(); await until(() => number(1) === a, 8000).catch(() => {}); check(number(1) === a, 'which can be undone', name(1));
});
await part('samples of another firmware on the +Drive', async () => {
    const seen = [], el = $('room-others'), look = setInterval(() => seen.push(!el.hidden), 5), all = () => `${D.sizeText(u.usedBytes)} of 19.0 GB`;
    await sleep(600); check(el.hidden && $('room-say').textContent === all(), 'none: the page says nothing of it', $('room-say').textContent);
    p.takeFiles([file('Ours.wav', 48000)], p.side[1], pointed(20)); await sent(); await synced(); await sleep(400); check(name(20) === 'OURS' && !seen.includes(true), 'nor while a file of ours is sent, and after it', [name(20), seen.length]);
    u.usedBytes += 6e9 - 6e9 % 8192; await until(() => !el.hidden, 8000).catch(() => {}); check(!el.hidden && $('room-say').textContent === all() && /^6\.0/.test(all()), '6 GB of theirs: it says so, and counts them', $('room-say').textContent);
    seen.length = 0; p.takeFiles([file('More.wav', 61000)], p.side[1], pointed(21)); await sent(); await synced(); await sleep(400); check(name(21) === 'MORE' && !seen.includes(false), 'and goes on saying so while a file is sent', [name(21), seen.length]);
    clearInterval(look);
});
await part('a list of samples that cannot be read', async () => {
    const say = () => $('doing-say').textContent;
    u.locked = true; await until(() => /cannot be read/.test(say()), 8000).catch(() => {}); check(/^The \+Drive's list/.test(say()) && /does not help/.test(say()) && /another firmware/.test(say()) && !/Switch the Digitone/.test(say()), 'what does not help, and what not to do', say());
    p.takeFiles([file('Locked.wav', 5000)], p.side[1]); await until(() => notes().some(t => /does not help/.test(t)), 20000).catch(() => {}); check(notes().some(t => /does not help/.test(t)) && ![...u.samples.values()].some(e => e.name === 'LOCKED'), 'a file sent all the same: the same message', notes());
    u.locked = false; clear();
});

console.log(`\n${good} passed, ${bad} failed`);
process.exit(bad ? 1 : 0);
