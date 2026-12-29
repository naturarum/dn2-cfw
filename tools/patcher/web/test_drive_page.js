// SPDX-License-Identifier: GPL-2.0-or-later
// test_drive_page.js - the Sample Library page itself (drive.js, drivelist.js, multiedit.js), against its stand-in: in a browser, on the staged page
//   node tools/patcher/web/drivestage.mjs, then open drive.html?demo and run in its console:   (await import('./test_drive_page.js')).run()
// It presses, drops, types and saves as a person does, and looks at what the stand-in then holds. -> { passed, failed: [text] }
import { readPack, aboutPlace, readAbout } from './msmsfz.js';

const $ = q => document.querySelector(q), all = q => [...document.querySelectorAll(q)], wait = ms => new Promise(r => setTimeout(r, ms));
const text = q => { const e = typeof q === 'string' ? $(q) : q; return e ? e.innerText.replace(/\s+/g, ' ').trim() : ''; };
const until = async (f, ms = 12000) => { for (let t = 0; t < ms; t += 40) { try { const x = await f(); if (x) return x; } catch (e) { /* not yet */ } await wait(40); } return null; };

function wav(n, f, { hz = 48000, ch = 1, a = 0.7, loop = null } = {}) {
    const extra = loop ? 8 + 60 : 0, b = new Uint8Array(44 + 2 * n * ch + extra), v = new DataView(b.buffer), s = (o, t) => [...t].forEach((c, i) => { b[o + i] = c.charCodeAt(0); });
    s(0, 'RIFF'); v.setUint32(4, b.length - 8, true); s(8, 'WAVEfmt '); v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, ch, true); v.setUint32(24, hz, true); v.setUint32(28, 2 * hz * ch, true); v.setUint16(32, 2 * ch, true); v.setUint16(34, 16, true); s(36, 'data'); v.setUint32(40, 2 * n * ch, true);
    for (let i = 0; i < n; i++) for (let c = 0; c < ch; c++) v.setInt16(44 + 2 * (i * ch + c), Math.round(32000 * a * Math.sin(2 * Math.PI * f * i / hz + f) * Math.exp(-2 * i / n)), true);
    if (loop) { const o = 44 + 2 * n * ch; s(o, 'smpl'); v.setUint32(o + 4, 60, true); v.setUint32(o + 8 + 12, 60, true); v.setUint32(o + 8 + 28, 1, true); v.setUint32(o + 8 + 36 + 8, loop[0], true); v.setUint32(o + 8 + 36 + 12, loop[1], true); }
    return b;
}
const file = (name, n = 9000, f = 220, opt = {}) => new File([wav(n, f, opt)], name, { type: 'audio/wav' });
const given = (f, dir = []) => ({ file: f, dir });

// a drop as the browser makes it, onto an element
function dropOn(el, files, x = 0.5, y = 0.5) {
    const dt = new DataTransfer(), b = el.getBoundingClientRect(), at = { bubbles: true, cancelable: true, clientX: b.left + b.width * x, clientY: b.top + b.height * y, dataTransfer: dt };
    for (const f of files) dt.items.add(f);
    for (const t of ['dragenter', 'dragover', 'drop']) el.dispatchEvent(new DragEvent(t, at));
}
function point(el, type, x, y, opt = {}) { const b = el.getBoundingClientRect(); el.dispatchEvent(new PointerEvent(type, { bubbles: true, cancelable: true, pointerId: 7, isPrimary: true, clientX: b.left + x, clientY: b.top + y, ...opt })); }

export async function run(only = '') {
    const P = window.drivePage, u = () => window.demoUnit, out = [], bad = [];
    const check = (ok, what, more = '') => { if (ok) out.push(what); else bad.push(`${what}${more === '' ? '' : `: ${typeof more === 'string' ? more : JSON.stringify(more)}`}`); };
    const quiet = async () => { await until(() => !P.uploads.length && !$('#acts .dv-act') && !P.state().busy && !P.state().putOpen, 30000); await wait(1200); };
    const S = P.side[1], M = P.side[2], slot = n => u().list[n], name = n => { const x = slot(n); const e = x && x.number && u().samples.get(x.number); return e ? e.name : null; };
    const sampleOf = n => { const f = [...u().samples].find(([, x]) => x.name === n); return f ? { ...f[1], number: f[0] } : null; };
    const folderNo = n => { const f = [...u().folders].find(([, x]) => x.name === n); return f ? f[0] : 0; };
    const notes = () => all('#notes li').map(text).join(' // '), clearNotes = () => all('#notes li').forEach(li => li.remove());
    const errors = [], oldError = console.error; console.error = (...a) => { errors.push(a.map(String).join(' ')); oldError(...a); };
    const onError = e => errors.push(e.message || String(e.reason)); window.addEventListener('error', onError); window.addEventListener('unhandledrejection', onError);
    const parts = {
        async start() {
            await until(() => $('#list-1 .vl-row')); await quiet();
            check(text('#now-h') === 'FIRST LIGHT' && /11 samples and 2 multi-samples/.test(text('#now-where')), 'top: the project and what is in it', text('.told'));
            check(text('#used-1') === '11' && text('#used-2') === '2' && text('#n-drive-1') === '19' && text('#n-drive-2') === '2', 'used and stored counts');
            check(all('#list-1 .vl-row').length === 11 && all('#list-2 .vl-row').length === 2, 'the project\'s lists');
            check(all('#map-1 .bank.has').length === 2 && text('#map-1 .bank') === 'A 6', 'the map names the banks in use', text('#map-1'));
        },
        async choose() {
            all('#list-1 .vl-row')[2].click(); await wait(80);
            check(text('#now-where') === 'Choose the machine SAMPLER and turn SAMP to A3' && text('#now-h') === 'HAT CLOSED', 'a sample chosen: its knob', text('.told'));
            check(all('#list-1 .vl-acts button').map(b => b.textContent).join() === 'Play,Rename,Move,Save as WAV,Remove', 'its buttons');
            $('#list-2 .vl-row .t').click(); await wait(80);
            check(text('#now-where') === 'Choose the machine MULTI and turn MULT to 1' && !$('#list-1 .vl-acts') && all('#list-2 .vl-acts button').map(b => b.textContent).join() === 'Edit,Rename,Move,Remove', 'a multi-sample chosen: its knob; the other side lets go', text('.told'));
            $('#list-2 .vl-row .t').click(); await wait(80);
            check(!$('#list-2 .vl-acts'), 'once more: closed');
        },
        async sendSamples() {
            clearNotes();
            dropOn($('#drop-1'), [file('Zap one.wav', 9000, 300), file('Zap two.wav', 9000, 310, { ch: 2 }), file('notes.txt')].map((f, i) => i === 2 ? new File(['x'], 'notes.txt', { type: 'text/plain' }) : f));
            await until(() => P.uploads.length); await quiet();
            check(name(6) === 'ZAP ONE' && name(7) === 'ZAP TWO', 'two dropped samples: side by side in the first bank with room', [name(6), name(7)]);
            check(text('#now-kick') === 'JUST SENT' && text('#now-h') === '2 samples are on your Digitone' && /SAMP to A6 (up to|or) A7$/.test(text('#now-where')), 'the top says so', text('.told'));
            check(/1 was stereo and are|1 was stereo/.test(notes()) && /1 other file left out/.test(notes()), 'what was mixed and left out', notes());
            check(all('#list-1 .new').length === 2, 'marked new', all('#list-1 .new').length);
        },
        async sendOnlyToDrive() {
            clearNotes();
            $('#tab-drive-1').click(); await wait(50);
            const drums = all('#list-1 .vl-open').find(b => text(b) === 'DRUMS'); drums.click(); await wait(80);
            check(/into DRUMS$/.test(text('#to-1')), 'the drop place says where', text('#to-1'));
            const used = text('#used-1');
            dropOn($('#drop-1'), [file('Loose.wav', 7000, 500)]); await until(() => P.uploads.length); await quiet();
            const e = [...u().samples.values()].find(x => x.name === 'LOOSE');
            check(e && u().folders.get(e.folder).name === 'DRUMS' && text('#used-1') === used, 'with the +Drive open: into its folder, no slot', e && e.folder);
            const add = [...all('#list-1 .vl-own')].find(b => /LOOSE/.test(text(b.closest('.vl-row'))));
            check(add && add.textContent === 'Add', 'its Add button');
            add.click(); await until(() => name(4) === 'LOOSE'); await wait(300);
            check(name(4) === 'LOOSE' && text('#now-where') === 'Choose the machine SAMPLER and turn SAMP to A4' && text('#now-kick') === 'JUST ADDED', 'Add: into the first free slot', [name(4), text('.told')]);
            const own = [...all('#list-1 .vl-own')].find(b => /LOOSE/.test(text(b.closest('.vl-row'))));
            check(own && own.textContent === 'A004', 'then its slot', own && own.textContent);
            const undo = [...all('#notes button')].find(b => b.textContent === 'Undo'); undo.click(); await until(() => !slot(4) || !slot(4).number); await wait(300);
            check(!name(4), 'Undo takes it out again', name(4));
            S.open('project', 0);
        },
        async slots() {
            clearNotes();
            const c = S.maps[1].canvas, b = c.getBoundingClientRect(), at = n => ({ clientX: b.left + ((n - 1) % 16 + 0.5) * b.width / 16, clientY: b.top + (Math.floor((n - 1) / 16) + 0.5) * b.height / 8, bubbles: true });
            c.dispatchEvent(new PointerEvent('pointermove', at(3))); check(/^B003/.test(text('#slot-say-1')), 'the map names the slot under the pointer', text('#slot-say-1'));
            c.dispatchEvent(new MouseEvent('click', at(20))); await wait(60);
            check(S.aim === 148 && /B020$/.test(text('#slot-say-1')), 'a free one clicked: the next one goes there', [S.aim, text('#slot-say-1')]);
            c.dispatchEvent(new MouseEvent('click', at(2))); await wait(100);
            check(S.list.chosen().length === 1 && S.list.chosen()[0].slot === 130, 'a used one clicked: shown in the list');
            dropOn(c, [file('Aimed.wav', 8000, 700)], (((30 - 1) % 16) + 0.5) / 16, (Math.floor(29 / 16) + 0.5) / 8); await until(() => P.uploads.length); await quiet();
            check(name(128 + 30) === 'AIMED', 'a file dropped on a square of the map goes there', name(158));
            S.show(158); await wait(60); [...all('#list-1 .vl-acts button')].find(x => x.textContent === 'Move').click(); await wait(80);
            const f = $('#dlg input'); f.value = 'b2'; f.dispatchEvent(new Event('input')); check(/change places/.test(text('#dlg-body')), 'Move says what happens', text('#dlg-body'));
            f.value = 'Q9'; f.dispatchEvent(new Event('input')); check($('#dlg-ok').disabled, 'and refuses what is no slot');
            const was = name(130); f.value = 'B002'; f.dispatchEvent(new Event('input')); $('#dlg-ok').click(); await until(() => name(130) === 'AIMED'); await wait(300);
            check(name(130) === 'AIMED' && name(158) === was, 'the two changed places', [name(130), name(158)]);
            S.show(130); await wait(60); [...all('#list-1 .vl-acts button')].find(x => x.textContent === 'Remove').click(); await until(() => !name(130)); await wait(300);
            check(!name(130) && [...u().samples.values()].some(e => e.name === 'AIMED'), 'Remove: out of the project, still on the +Drive');
        },
        async folders() {
            clearNotes();
            S.open('drive', 0); await wait(60);
            [...all('#crumbs-1 button')].find(x => x.textContent === 'New folder').click(); await wait(80);
            $('#dlg input').value = 'BOX'; $('#dlg-ok').click(); await until(() => folderNo('BOX')); await wait(300);
            const box = folderNo('BOX');
            check(!!box && S.list.item(`f${box}`), 'a new folder');
            M.open('drive', 0); await wait(60); check(M.list.items.some(i => i.name === 'BOX'), 'an empty folder shows on both sides'); M.open('project', 0);
            const e = sampleOf('AIMED'); S.showSample(e.number); await wait(60);
            check(S.list.chosen()[0].name === 'AIMED', 'shown on the +Drive');
            [...all('#list-1 .vl-acts button')].find(x => x.textContent === 'Move').click(); await wait(80); $('#dlg select').value = String(box); $('#dlg-ok').click(); await until(() => u().samples.get(e.number).folder === box); await wait(300);
            check(u().samples.get(e.number).folder === box, 'moved into the folder');
            S.open('drive', 0); await wait(60); S.list.pick(`f${box}`); await wait(60);
            check(all('#list-1 .vl-acts button').map(b => b.textContent).join() === 'Open,Add all to the project,Rename,Move,Delete', 'a folder\'s buttons');
            [...all('#list-1 .vl-acts button')].find(x => /Add all/.test(x.textContent)).click(); await until(() => u().list.some(x => x && x.number === e.number)); await wait(300);
            check(/AIMED is in/.test(notes()), 'all of a folder into the project', notes());
            $('#find-1').value = 'aim'; $('#find-1').dispatchEvent(new Event('input')); await wait(60);
            check(S.list.items.length === 1 && /BOX/.test(text('#list-1')), 'search: in all folders, and where it is', text('#list-1'));
            $('#find-1').value = ''; $('#find-1').dispatchEvent(new Event('input'));
            S.open('drive', 0); S.list.pick(`f${box}`); await wait(60); [...all('#list-1 .vl-acts button')].find(x => x.textContent === 'Delete').click(); await wait(80);
            check(/BOX/.test(text('#dlg-h')) && /will be missing/.test(text('#dlg-body')), 'deleting asks and says who misses it', text('#dlg'));
            $('#dlg-no').click(); await wait(100); check(u().folders.has(box), 'Cancel keeps it');
            S.list.pick(`f${box}`); await wait(60); [...all('#list-1 .vl-acts button')].find(x => x.textContent === 'Delete').click(); await wait(80); $('#dlg-ok').click(); await until(() => !u().folders.has(box)); await wait(500);
            check(!u().folders.has(box) && !u().samples.has(e.number), 'deleted with what was in it');
            S.open('project', 0); await wait(80);
            const gone = S.list.items.find(i => !i.x && !i.coming); S.list.pick(gone.key); await wait(60);
            check(/not on the \+Drive/.test(text('#list-1 .open')) && /Send the same file again/.test(text('#list-1 .open')), 'its slot says that it is missing', text('#list-1 .open')); [...all('#list-1 .vl-acts button')].find(x => x.textContent === 'Remove').click(); await until(() => !u().list[gone.slot]); await wait(300);
        },
        async question() {
            clearNotes();
            const files = ['A', 'B', 'C'].map((n, i) => file(`Bit ${n}.wav`, 6000, 900 + 37 * i));
            dropOn($('.told'), files); await until(() => $('#ask').open);
            check(/These are 3 sound files/.test(text('#ask-h')) && /MULT 3/.test(text('#ask-multi-to')) && text('#ask-n') === '3 samples', 'dropped beside the sides: it asks', text('#ask'));
            $('#ask-no').click(); await wait(100); check(!P.uploads.length, 'Cancel sends nothing');
            dropOn($('.told'), files); await until(() => $('#ask').open); $('#ask-multi').click(); await until(() => P.editor.on);
            check(P.editor.edit.zones.length === 3 && text('#ed-where') === 'MULTI, MULT 3', 'one multi-sample: the editor opens');
            $('#ed-cancel').click(); await until(() => !P.editor.on, 1000); check(!P.editor.on, 'left without a question when nothing was changed');
        },
        async build() {
            clearNotes();
            $('#build').click(); await wait(100);
            check(P.editor.on && $('#sides').hidden && $('#ed-save').disabled, 'Build your own: an empty one, nothing to save yet');
            const ed = P.editor, s = $('#ed-scroll'), cv = $('#ed-canvas');
            const cap = cv.setPointerCapture; cv.setPointerCapture = () => {}; cv.hasPointerCapture = () => true;       // a made-up pointer cannot be captured
            const x = key => (key + 0.5) * ed.kw - s.scrollLeft, y = vel => (127.5 - vel) * 262 / 128;
            dropOn(cv, [file('Kick.wav', 12000, 60)], x(36) / cv.clientWidth, 0.2); await until(() => ed.edit.zones.length === 1); await wait(200);
            check(ed.edit.zones[0].lo === 36 && ed.edit.zones[0].vhi === 127, 'a file dropped on a key', ed.edit.zones);
            dropOn(cv, [file('Kick hard.wav', 12000, 70)], x(36) / cv.clientWidth, y(120) / cv.clientHeight); await until(() => ed.edit.zones.length === 2); await wait(200);
            check(ed.edit.zones.map(z => `${z.vlo}-${z.vhi}`).join() === '0-63,64-127', 'a second one on its upper half: soft and hard', ed.edit.zones);
            await ed.addFiles([given(file('Snare.wav', 9000, 200)), given(file('Clap.wav', 9000, 210))]); await wait(200);
            check(ed.edit.zones.length === 4 && ed.edit.zones.slice(2).map(z => z.lo).join() === '37,38', 'chosen files: on the next free keys', ed.edit.zones);
            point(cv, 'pointermove', x(38), y(60)); point(cv, 'pointerdown', x(38), y(60)); point(cv, 'pointerup', x(38), y(60)); await wait(80);
            check(ed.sel === 3 && text('#set-h') === 'SNARE' && ed.hearing, 'a click chooses a sound and plays it', [ed.sel, text('#set-h')]);
            point(cv, 'pointerdown', x(38) + ed.kw / 2, y(60)); point(cv, 'pointermove', x(45) + ed.kw / 2, y(60)); point(cv, 'pointerup', x(45) + ed.kw / 2, y(60)); await wait(80);
            check(ed.edit.zones[3].lo === 38 && ed.edit.zones[3].hi === 45, 'its right edge pulled over seven more keys', ed.edit.zones[3]);
            point(cv, 'pointerdown', x(41), y(60)); point(cv, 'pointermove', x(50), y(60)); point(cv, 'pointerup', x(50), y(60)); await wait(80);
            check(ed.edit.zones[3].lo === 47 && ed.edit.zones[3].root === 47, 'moved by nine keys, its own pitch with it', ed.edit.zones[3]);
            cv.setPointerCapture = cap; delete cv.hasPointerCapture;
            const set = (id, v) => { $(id).value = String(v); $(id).dispatchEvent(new Event('change')); };
            set('#set-level', -6); set('#set-lo', 46); set('#set-root', 50); $('#set-track').click(); $('#set-loop').click(); await wait(80);
            const z = ed.edit.zones[3]; check(z.volume === -6 && z.lo === 46 && z.root === 50 && z.track === 0 && z.loop === true, 'the settings', z);
            const count = ed.edit.past.length; $('#ed-undo').click(); $('#ed-undo').click(); $('#ed-redo').click(); await wait(50); check(ed.edit.past.length === count - 1, 'undo and redo');
            s.focus(); const press = (key, o = {}) => s.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true, cancelable: true, ...o }));
            press('ArrowRight'); const first = ed.sel; press('ArrowUp'); check(ed.edit.zones[first].lo === 36 && ed.edit.zones[ed.sel].vlo === 64, 'the arrows go from sound to sound', [first, ed.sel]);
            press('Delete'); check(ed.edit.zones.length === 3 && ed.edit.zones[first].vhi === 127, 'Delete: the softer one takes over', ed.edit.zones);
            $('#ed-name').value = 'my box'; $('#ed-name').dispatchEvent(new Event('input')); check($('#ed-name').value === 'MY BOX', 'names in capitals');
            $('#ed-save').click(); await until(() => !P.editor.on); await quiet();
            check(name(1027) === 'MY BOX' && text('#now-h') === 'MY BOX is on your Digitone' && /MULT to 3$/.test(text('#now-where')), 'saved: MULT 3', [name(1027), text('.told')]);
            const e = u().samples.get(slot(1027).number), w = new Uint8Array(e.data.buffer.slice(e.data.byteOffset, e.data.byteOffset + e.data.byteLength)), r = readPack(w), at = aboutPlace(w), about = at && readAbout(w.subarray(at[0], at[0] + at[1]), r.zones.length);
            check(r && r.zones.length === 3 && about && about.map(q => q.name).sort().join() === 'Clap,Kick,Snare', 'what arrived is a pack with its sounds\' names', about);
        },
        async edit() {
            clearNotes(); M.open('project', 0);
            const old = slot(1027).number; M.show(1027); await wait(80); $('#list-2 .vl-acts button').click(); await until(() => P.editor.on); await wait(100);
            const ed = P.editor; check(ed.edit.missing.length === 0 && $('#ed-keep').hidden === false, 'one made here opens at once, with its sounds');
            check(ed.edit.sounds.some(s => s.name === 'Kick'), 'and their names', ed.edit.sounds.map(s => s.name));
            ed.choose(0); $('#set-level').value = '-3'; $('#set-level').dispatchEvent(new Event('change')); $('#ed-save').click(); await until(() => !P.editor.on); await quiet();
            check(name(1027) === 'MY BOX 2' && u().samples.has(old), 'changed: the new version in its slot, the one before kept', name(1027));
            check(/The version before is still on the \+Drive: MY BOX\./.test(notes()), 'said so', notes());
            const second = slot(1027).number; M.show(1027); await wait(80); $('#list-2 .vl-acts button').click(); await until(() => P.editor.on); await wait(100);
            ed.choose(0); $('#set-level').value = '-9'; $('#set-level').dispatchEvent(new Event('change')); $('#ed-save').click(); await until(() => !P.editor.on); await quiet();
            check(name(1027) === 'MY BOX 3' && u().samples.has(second) && u().samples.has(old), 'and again: MY BOX 3', name(1027));
            [...all('#notes button')].filter(b => b.textContent === 'Delete it').at(-1).click(); await until(() => $('#dlg').open); check(/save it on the Digitone first/.test(text('#dlg-body')), 'the one before can be deleted: it asks', text('#dlg-body')); $('#dlg-ok').click(); await until(() => !u().samples.has(second)); await wait(300);
            check(!u().samples.has(second) && name(1027) === 'MY BOX 3', 'deleted');
            // from the Digitone, not from memory
            P.edits.clear(); M.show(1027); await wait(80); $('#list-2 .vl-acts button').click(); await until(() => P.editor.on);
            check(ed.edit.missing.length > 0 || ed.edit.sounds.every(s => s.pcm), 'fetched from the Digitone'); await until(() => !ed.edit.missing.length, 20000); await wait(100);
            check(!ed.edit.missing.length && ed.edit.sounds.some(s => s.name === 'Kick') && ed.edit.zones[0].volume < -8.9, 'its sounds, names and levels are back', [ed.edit.sounds.map(s => s.name), ed.edit.zones[0].volume]);
            const before = slot(1027).number; $('#ed-save').click(); await until(() => !P.editor.on); await quiet();
            check(slot(1027).number === before, 'saved unchanged: nothing is sent', [slot(1027).number, before]);
            M.show(1027); await wait(80); $('#list-2 .vl-acts button').click(); await until(() => P.editor.on); await wait(200); ed.choose(0); $('#set-remove').click(); await wait(60); $('#ed-cancel').click(); await wait(100);
            check($('#dlg').open && /Leave without saving/.test(text('#dlg-h')), 'leaving with a change asks'); $('#dlg-no').click(); await wait(80); check(P.editor.on, 'Cancel stays');
            $('#ed-cancel').click(); await wait(80); $('#dlg-ok').click(); await until(() => !P.editor.on); check(slot(1027).number === before, 'Leave changes nothing');
        },
        async packs() {
            clearNotes();
            const sfz = (n, k) => given(new File([Array.from({ length: n }, (_, i) => `<region> sample=s/${k}${i}.wav lokey=${40 + 4 * i} hikey=${43 + 4 * i} pitch_keycenter=${41 + 4 * i} ampeg_release=1`).join('\n')], `Pack ${k}.sfz`), ['PACK']);
            const files = [sfz(3, 'a'), ...[0, 1, 2].map(i => given(file(`a${i}.wav`, 8000, 100 + 30 * i, { loop: i === 1 ? [2000, 6000] : null }), ['PACK', 's']))];
            await P.takeFiles(files, S); await until(() => P.editor.on);
            check(P.editor.on && P.editor.edit.zones.length === 3 && P.editor.edit.zones[1].loop && /goes to the right side/.test(notes()), 'an SFZ pack given to the samples: to the right side, its loop kept', notes());
            check(/3 zones from E3/.test(text('#ed-lines')) && /ampeg_release/.test(text('#ed-lines')), 'what was read and not used is said', text('#ed-lines'));
            check($('#ed-each').hidden, 'no arranging buttons for a finished pack'); $('#ed-cancel').click(); await until(() => !P.editor.on);
            P.takeFiles([sfz(2, 'a'), sfz(2, 'b'), ...['a0', 'a1', 'b0', 'b1'].map((n, i) => given(file(`${n}.wav`, 8000, 400 + 30 * i), ['PACK', 's']))], M); await until(() => $('#dlg').open);
            check(/These are 2 multi-samples/.test(text('#dlg-h')), 'two packs in one folder: a list to choose from', text('#dlg')); all('#dlg input')[0].click(); await wait(50); check(text('#dlg-ok') === 'SEND 1', 'one left out', text('#dlg-ok')); $('#dlg-ok').click(); await until(() => P.uploads.length); await quiet();
            check([...u().samples.values()].filter(e => /^PACK /.test(e.name)).map(e => e.name).join() === 'PACK B', 'only the other is sent', notes());
            clearNotes(); await P.takeFiles([given(new File(['<region> sample=no.wav'], 'Lost.sfz'))], M); check(/none of them came with it/.test(notes()), 'an SFZ file without its sounds: said', notes());
            clearNotes(); await P.takeFiles([given(new File(['x'], 'a.txt'))], S); check(/no sound file/.test(notes()), 'no sound file: said', notes());
            clearNotes(); await P.takeFiles([given(new File([new Uint8Array(500)], 'broken.wav'))], S); await quiet(); check(/broken\.wav/.test(notes()), 'a broken file: said', notes());
        },
        async project() {
            clearNotes();
            $('#demo-project').click(); await until(() => text('#now-h') === 'NIGHT SET' || text('#project-name') === 'NIGHT SET'); await quiet();
            check(/NIGHT SET/.test(text('#project-name')) && text('#used-2') === '0' && /has no multi-samples yet/.test(text('#none-2')), 'another project on the Digitone: the page follows', [text('#project-name'), text('#none-2')]);
            check(/not on the \+Drive/.test(text('#list-1')), 'what it misses is said');
            const [n] = S.next(); dropOn($('#drop-1'), [file('Late.wav', 60000, 640)]); await until(() => P.uploads.length && P.uploads[0].slot); $('#demo-project').click(); await quiet();
            check(!name(n) || name(n) !== 'LATE', 'a file on its way while the project changes takes no slot of the new one', [n, name(n)]); check(/on the \+Drive only/.test(notes()), 'and it says so', notes());
            check([...u().samples.values()].some(e => e.name === 'LATE'), 'it is on the +Drive');
        },
        async power() {
            clearNotes(); u().powerOn(); $('#demo-restart').click(); await wait(2500); await until(() => text('#doing-say') === 'Connected', 30000); await quiet();
            check(text('#doing-say') === 'Connected' && all('#list-1 .vl-row').length > 5, 'off and on: all there again', text('#state'));
        },
        async keys() {
            S.open('project', 0); const L = $('#list-1'); L.focus(); const press = (key, o = {}) => L.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true, cancelable: true, ...o }));
            S.list.clear(); S.list.cursor = S.list.items[0].key; press('ArrowDown'); press('ArrowDown', { shiftKey: true }); press('ArrowDown', { shiftKey: true });
            check(S.list.sel.size === 3 && /^3 chosen/.test(text('#list-1 .vl-acts')), 'arrows and Shift choose several', [S.list.sel.size, text('#list-1 .vl-acts')]);
            press('Escape'); check(!S.list.sel.size, 'Escape lets go'); press('s'); check(/^S/.test(S.list.chosen()[0].name), 'a letter goes to the next name with it', S.list.chosen()[0].name);
            const before = u().list.filter(x => x).length; press('Delete'); await until(() => u().list.filter(x => x).length === before - 1); check(u().list.filter(x => x).length === before - 1, 'Delete: out of the project');
            await wait(400); document.body.dispatchEvent(new KeyboardEvent('keydown', { key: 'z', metaKey: true, bubbles: true })); await until(() => u().list.filter(x => x).length === before); check(u().list.filter(x => x).length === before, 'Cmd + Z brings it back');
        },
    };
    for (const [n, f] of Object.entries(parts)) if (!only || only.split(',').includes(n) || n === 'start') { try { await f(); } catch (e) { bad.push(`${n} stopped: ${e.stack || e}`); if (P.editor.on) P.editor.close(); for (const d of all('dialog[open]')) d.close(''); } }
    console.error = oldError; window.removeEventListener('error', onError); window.removeEventListener('unhandledrejection', onError);
    if (errors.length) bad.push(`errors: ${errors.slice(0, 5).join(' // ')}`);
    return { passed: out.length, failed: bad };
}
