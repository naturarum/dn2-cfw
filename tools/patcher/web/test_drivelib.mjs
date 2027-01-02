// SPDX-License-Identifier: GPL-2.0-or-later
// test_drivelib.mjs - the +Drive library's layer (drivelib.js) against the stand-in unit (drivefake.js), in Node:
//   node tools/patcher/web/test_drivelib.mjs
// The messages byte by byte, reading, every change, sending with lost, late, refused and damaged pieces, cancel and
// resume, several things at once on one port, the model, and a library of 16,000 samples.
import * as D from './drivelib.js';
import { buildPack, zonesOfNames, readPack } from './msmsfz.js';
import { FakeDrive, demoDrive } from './drivefake.js';
import { FakeUnit } from './fakeunit.js';

let failed = 0, passed = 0;
const check = (ok, what, extra) => { console.log((ok ? 'PASS  ' : 'FAIL  ') + what + (ok || extra === undefined ? '' : `  ${JSON.stringify(extra)}`)); if (ok) passed++; else failed++; };
const thrown = async p => { try { await p; return null; } catch (e) { return e; } };
const same = (a, b) => a.length === b.length && a.every((x, i) => x === b[i]);
const count = (u, cmd) => u.received.filter(m => m.cmd === cmd).length;

function setup(opt = {}) {
    const unit = opt.unit || new FakeDrive(opt), link = unit.link();
    return { unit, port: new D.Port(link, { now: link.now, sleep: link.sleep }) };
}
const tone = (n, f = 440, hz = 48000) => ({ channels: [Float32Array.from({ length: n }, (_, i) => 0.5 * Math.sin(2 * Math.PI * f * i / hz))], rate: hz });
const prep = (n, name = 'TONE', f = 440, hz = 48000) => D.prepare(tone(n, f, hz), { name });
const exact = (u, number, p) => same(u.samples.get(number).data, p.frames);

// ---- bytes, as the note's tables ----
{
    const s = { flags: 0x0D, step: 2, drive: -5, revLib: 0x01020304, revSlots: 9, freeBytes: 512 * 1000, totalBytes: 512 * 5000, samples: 300,
                folders: 7, received: 11, done: 22, total: 33, soundUsed: 44, soundTotal: 55, projectSlot: -1, slotsUsed: 66, projectName: 'NEW PROJECT', generation: 0x0A0B0C0D };
    const b = D.buildState(s), p = D.parseState(b);
    check(b.length === 68 && same(b.subarray(64), [10, 11, 12, 13]) && b[0] === 11 && same(b.subarray(4, 8), [1, 2, 3, 4]) && same(b.subarray(44, 46), [255, 255]) && b[21] === 44 && b[48] === 78,
          'state: 68 bytes, the fields where the note has them');
    check(p.putOpen && !p.writing && p.busy && p.held && !p.driveError && p.step === 2 && p.drive === -5 && p.freeBytes === 512000 && p.projectSlot === -1 &&
          p.slotsUsed === 66 && p.projectName === 'NEW PROJECT' && p.samples === 300 && p.generation === 0x0A0B0C0D, 'state: read back');
    const e = { number: 258, kind: 1, folder: 3, sector: 0x8c0000, frames: 1000, rateBits: D.rateBits(44100), sum: 0xDEADBEEF, name: 'A NAME OF 24 CHARACTERS!', hz: 44100, birth: 5, beats: 16, id: 0xCAFE0001 };
    const eb = D.buildEntry(e), pe = D.parseEntry(eb);
    check(eb.length === 60 && eb[56] === 0xCA && eb[59] === 1 && eb[0] === 1 && eb[1] === 2 && eb[22] === 65 && eb[55] === 16 && Object.keys(e).every(k => pe[k] === e[k]), 'a sample: 60 bytes there and back');
    const q = prep(100, 'KICK'), body = D.putBody(q, 0x0102);
    check(body.length === 306 && same(body.subarray(302), [q.id >>> 24, q.id >>> 16 & 255, q.id >>> 8 & 255, q.id & 255]) && body[1] === 1 && body[2] === 1 && body[3] === 2 && body[7] === 100 && body[20] === 75 && same(body.subarray(46, 302), q.outline),
          'PUT: 306 bytes, kind, folder, frames, name at 20, outline at 46, id at 302');
    check(D.slotName(0x8c) === 'B012' && D.slotName(1) === 'A001' && D.slotName(1023) === 'H127' && !D.slotOk(128) && !D.slotOk(0) && !D.slotOk(1024) && D.slotOk(127),
          'slots: n = bank * 128 + slot, never a multiple of 128');
    check(D.nameFromFile('x/My Café (dry)_01.wav') === 'MY CAFE DRY_01' && D.nameFromFile('ééé.wav') === 'EEE' && D.nameFromFile('...wav') === 'SAMPLE' &&
          D.nameFromFile('a very long file name with much more.wav').length <= 24, 'names: capitals, accents dropped, at most 24');
    check(D.uniqueName('KICK', ['KICK', 'KICK 2']) === 'KICK 3' && D.uniqueName('A'.repeat(24), ['A'.repeat(24)]) === `${'A'.repeat(22)} 2`, 'names: made unique inside 24 characters');
    const w = D.wavOf(Int16Array.from([1, -2, 300]), 44100), back = (await import('./smplib.js')).parseWav(w);
    check(w.length === 50 && back.rate === 44100 && back.frames.length === 3, 'a WAV file written is one the page reads');
}

// ---- hello ----
{
    const { port } = setup();
    const s = await D.hello(port);
    check(s.version === 11 && s.multi && s.samples === 0 && s.soundTotal === D.SOUND_BYTES && s.projectName === 'NEW PROJECT', 'hello: version 11');
    for (const [v, code] of [[8, 'release06'], [7, 'old'], [9, 'old'], [12, 'newer']]) {
        const e = await thrown(D.hello(setup({ version: v }).port));
        check(e && e.code === code && e.version === v, `hello: version ${v} is "${code}"`, e);
    }
    const u06 = new FakeUnit(), l = u06.link(), e = await thrown(D.hello(new D.Port(l, { now: l.now, sleep: l.sleep })));
    check(e && e.code === 'release06', 'hello: the stand-in of 0.6 itself is known as 0.6', e);
    const q = { t: 0, send() {}, receive(ms) { q.t += ms; return Promise.resolve(null); } };
    check((await thrown(D.hello(new D.Port(q, { now: () => q.t })))).code === 'silent', 'hello: nothing answers');
    const slow = setup({ unread: 4000 }), r = await D.hello(slow.port);
    check(r.unread && !(await D.untilRead(slow.port)).unread, 'a library not read yet: waited for');
    const dead = setup();
    dead.unit.driveDead = true;
    check((await thrown(D.untilRead(dead.port))).code === 'drive', 'no +Drive at power-on: said so');
    for (const all of [true, false]) {          // our own tables cannot be read either, or they can
        const no = setup();
        no.unit.locked = true;
        no.unit.driveDead = all;
        const e = await thrown(all ? D.untilRead(no.port) : D.putSample(no.port, prep(700, 'NEW'), 0));
        check(/does not help/.test(e.message) && /another firmware/.test(e.message) && !/[Ss]witch (it|the Digitone) off and on/.test(e.message) && !no.unit.samples.size, 'a list it cannot read: what does not help, and what not to do', e.message);
    }
}

// ---- reading ----
{
    const { unit, port } = setup({ unit: demoDrive({ now: undefined }) });
    const lib = new D.Library(), prog = [];
    lib.setLibrary(await D.readLibrary(port, p => prog.push(p.done)));
    lib.setSlots(await D.readSlots(port));
    check(lib.samples.size === unit.samples.size && lib.folders.size === unit.folders.size && [...lib.samples.values()].every(e => unit.samples.get(e.number).name === e.name
          && unit.samples.get(e.number).folder === e.folder), 'the whole library and its folders read');
    check(lib.revLib === unit.revLib && prog.length === Math.ceil(unit.samples.size / 14), 'read in groups of 14, the revision kept');
    check(lib.slots.every(x => x.used === !!unit.list[x.n]) && lib.slots[129].used && lib.bankUsed(1) === 5, 'the slots of all eight banks');
    const [a] = lib.search('kick deep').samples, o = await D.readOutline(port, a.number);
    check(a.name === 'KICK DEEP' && lib.pathName(a.folder) === 'DRUMS / KICKS' && same(o, D.outlineOf(unit.samples.get(a.number).data)), 'search, a path, a waveform');
    const f = await D.readFrames(port, a), first = await D.readFrames(port, a, () => {}, { most: 1000 });
    check(same(f, unit.samples.get(a.number).data) && first.length === 1000, 'READ: a sample fetched exactly; only its start when asked');
    unit.open(4);
    const s = await D.readSlots(port, { slots: lib.slots, revSlots: lib.revSlots });
    check(s.slots[9].used && s.slots[9].number === 0 && s.slots[9].state === D.SLOT.MISSING && s.slots[9].record.name === 'VOICE TAKE 3' && s.state.projectName === 'NIGHT SET',
          'another project loaded on the unit: its slots, and the name of one whose sample is gone');
    const before = count(unit, D.CMD.SLOT);
    await D.readSlots(port, s);
    check(count(unit, D.CMD.SLOT) === before, 'the names of missing samples are asked for once');
}

// ---- sending, and the changes ----
{
    const { unit, port } = setup();
    const lib = new D.Library(), prog = [];
    const read = async () => { lib.setLibrary(await D.readLibrary(port)); lib.setSlots(await D.readSlots(port)); };
    const f = await D.mkdir(port, 0, 'DRUMS'), g = await D.mkdir(port, f, 'KICKS');
    const a = prep(20000, 'A TONE'), b = prep(6144 * 3, 'B EXACT', 300), c = prep(4, 'C TINY', 9000), e = prep(6144 * 2 + 256, 'D EDGE', 100, 44100);
    const ea = await D.putSample(port, a, g, p => prog.push(p.done));
    const eb = await D.putSample(port, b, 0), ec = await D.putSample(port, c, f), ee = await D.putSample(port, e, f);
    check(exact(unit, ea.number, a) && exact(unit, eb.number, b) && exact(unit, ec.number, c) && exact(unit, ee.number, e) && ea.folder === g && ee.hz === 44100,
          'sent: four samples exactly, in their folders, one of 4 frames');
    check(prog[0] === 0 && prog.at(-1) === 40000 && count(unit, D.CMD.WRITE) === 4 + 3 + 1 + 3, 'sent: progress in bytes, one message a piece');
    await read();
    await D.assign(port, [[1, ea.number], [140, eb.number], [2, ea.number]]);
    await D.untilIdle(port);
    lib.setSlots(await D.readSlots(port));
    check(lib.slotsOf(ea.number).join() === '1,2' && lib.slots[140].state === D.SLOT.LOADED && lib.soundBytes() === D.extentOf(20000) + D.extentOf(18432),
          'put into slots, loaded; a sample in two slots counts once');
    await D.swap(port, 1, 200);
    await D.swap(port, 2, 140);
    lib.setSlots(await D.readSlots(port));
    check(!lib.slots[1].used && lib.slots[200].number === ea.number && lib.slots[2].number === eb.number && lib.slots[140].number === ea.number, 'swap: with an empty slot and with a used one');
    await D.rename(port, ea.number, 'NEW NAME'); lib.renamed(ea.number, 'NEW NAME');
    await D.file(port, 0, [ea.number, ec.number]); lib.filed(0, [ea.number, ec.number]);
    await D.rendir(port, g, 'BASS DRUMS'); lib.folderSet({ number: g, parent: f, name: 'BASS DRUMS' });
    await D.mvdir(port, g, 0); lib.folderSet({ number: g, parent: 0, name: 'BASS DRUMS' });
    check((await thrown(D.mvdir(port, f, f))).status === D.ST.BAD, 'a folder into itself: refused');
    check((await thrown(D.rmdir(port, f))).status === D.ST.NOTEMPTY, 'a folder with something in it: refused');
    await D.rmdir(port, g); lib.folderGone(g);
    await D.remove(port, [ea.number]); lib.removed([ea.number]);
    const model = JSON.stringify([[...lib.samples], [...lib.folders]]), rev = lib.revLib;
    await read();
    check(JSON.stringify([[...lib.samples], [...lib.folders]]) === model && lib.revLib === rev, 'rename, move, delete: the model follows without reading again, the revision too');
    check(lib.slots[200].state === D.SLOT.MISSING && lib.slotLabel(200) === 'NEW NAME', 'a deleted sample\'s slots say it is missing, by name');
    const again = await D.putSample(port, { ...a, name: 'SENT AGAIN' }, 0);
    check(unit.list[200].number === again.number && unit.list[140].number === again.number, 'the same sound sent again: its slots have it back');
    await D.assign(port, [[200, 0]]);
    check(!unit.list[200], 'a slot emptied');
    const many = Array.from({ length: 200 }, (_, i) => [D.slotIndex(2 + (i / 127 | 0), 1 + i % 127), eb.number]), n0 = count(unit, D.CMD.ASSIGN);
    await D.assign(port, many);
    check(count(unit, D.CMD.ASSIGN) - n0 === 4 && many.every(([n]) => unit.list[n].number === eb.number), '200 slots in four messages of 64 at most');
    await D.clearAll(port);
    check(!unit.samples.size && !unit.folders.size && unit.list[140].number === 0, 'the library emptied');
}

// ---- ids, generations, answers that say what they are about ----
{
    const words = Int16Array.from([0x3231, 0x3433, 0x3635, 0x3837]), crc = (await import('node:zlib')).crc32;
    const p = prep(6000, 'FORWARD', 77), bytes = new Uint8Array(p.frames.buffer, p.frames.byteOffset, 12000);
    check(D.idOf(words) === crc('12345678') && p.id === crc(bytes) && D.idOf(p.frames.subarray(100), D.idOf(p.frames.subarray(0, 100))) === p.id,
          'id: zlib\'s CRC-32 of the words, low byte first, also in pieces');
    const { unit, port } = setup(), lib = new D.Library(), back = { ...p, frames: p.frames.slice().reverse(), name: 'REVERSED' };
    back.id = D.idOf(back.frames); back.outline = D.outlineOf(back.frames);
    const e = await D.putSample(port, p, 0);
    lib.setLibrary(await D.readLibrary(port));
    check(back.sum === p.sum && lib.bySound(p).number === e.number && lib.bySound(back) === null, 'a sample and its reverse: the same sum, not taken for the same sample');
    const r = await D.putSample(port, back, 0);
    check(exact(unit, r.number, back) && unit.samples.size === 2 && r.id === back.id, 'the reverse sent too');
    const mixed = await thrown(D.putSample(port, { ...back, id: p.id, name: 'MIXED UP' }, 0));
    check(mixed.code === 'damaged' && unit.samples.size === 2 && !unit.put, 'words in the wrong order (the sum right, the id not): refused as damaged');

    const old = unit.addSample({ name: 'OLD ONE', frames: prep(3000, 'X', 500).frames, noId: true }), oldP = prep(3000, 'X', 500);
    lib.setLibrary(await D.readLibrary(port));
    check(lib.samples.get(old).id === 0 && lib.bySound(oldP).number === old, 'one of 0.6\'s without an id: known by its sum');
    await D.assign(port, [[7, old]]);
    check(!(await D.readSlot(port, 7)).isId, 'its slot\'s record has the sum');
    await D.untilIdle(port);
    lib.setLibrary(await D.readLibrary(port));
    await D.assign(port, [[8, old]]);
    const rec = await D.readSlot(port, 8);
    check(lib.samples.get(old).id === oldP.id && lib.bySound(oldP).number === old && rec.isId && rec.mark === oldP.id, 'once loaded it has its id, and new records carry it');

    const g = (await D.status(port)).generation;
    unit.save(3, 'KEPT');
    const saved = (await D.status(port)).generation;
    unit.newProject();
    const a = await D.readSlots(port);
    unit.newProject();
    const b = await D.readSlots(port);
    check(saved === g && a.generation !== g && b.generation !== a.generation && b.state.projectName === a.state.projectName, 'saving keeps the generation; a new project after a new project has another');

    const n1 = (await port.ask(D.CMD.PUT, D.putBody(oldP, 0), 'x')).body, n2 = await port.ask(D.CMD.PUT, D.putBody(oldP, 0), 'x'), n3 = await port.ask(D.CMD.PUT, D.putBody(p, 0), 'x');
    check(n2.status === D.ST.OK && n1[68] === n2.body[68] && n1[69] === n2.body[69] && n3.status === D.ST.BUSY, 'the very same PUT again: the same number; another one: busy');
    await D.abort(port);
    unit.faults.loseCmds.add(D.CMD.PUT);
    const puts = count(unit, D.CMD.PUT), aborts = count(unit, D.CMD.ABORT);
    await D.putSample(port, oldP, 0);
    check(count(unit, D.CMD.PUT) - puts === 2 && count(unit, D.CMD.ABORT) === aborts, 'PUT\'s answer lost: asked again, nothing cancelled');

    // answers about something else, once each: asked again; for ever: an error
    let wrong = new Set([D.CMD.OUTLINE, D.CMD.SLOTS, D.CMD.READ]), always = false;
    const link = unit.link(), liar = new D.Port({ send: link.send, receive: async ms => { const x = await link.receive(ms), c = x && x[5] & 63; if (x && wrong.has(c)) { if (!always) wrong.delete(c); x[9] ^= 1; } return x; } }, { now: link.now, sleep: link.sleep });
    check(same(await D.readOutline(liar, r.number), back.outline) && same(await D.readFrames(liar, r), back.frames) && (await D.readSlots(liar)).slots.length === 1152 && !wrong.size,
          'an answer about another sample or slot: not believed, asked again');
    wrong = new Set([D.CMD.OUTLINE]); always = true;
    check((await thrown(D.readOutline(liar, r.number))).code === 'mixed', 'nothing but wrong answers: an error');
    const shorts = [1, 3].map(n => { try { D.prepare({ channels: [new Float32Array(n).fill(0.5)], rate: 48000 }); return ''; } catch (x) { return x.message; } });
    check(shorts.every(m => /too short/.test(m)) && prep(4, 'FOUR', 9000).frames.length === 4, 'fewer than 4 frames: refused in plain words', shorts);
}

// ---- refusals ----
{
    const { unit, port } = setup({ totalBytes: 100 * 8192 });
    check((await thrown(D.putSample(port, prep(500000), 0))).status === D.ST.ROOM && !unit.put, 'no room on the +Drive: said so, nothing open');
    const big = unit.addSample({ name: 'HUGE', count: 200e6 }), big2 = unit.addSample({ name: 'HUGE 2', count: 100e6 });
    const e = await thrown(D.assign(port, [[1, big], [2, big2]]));
    check(e.status === D.ST.ROOM && /sound memory/.test(e.message) && !unit.list[1], 'more than the sound memory: refused, no slot changed');
    check((await thrown(D.assign(port, [[1, 999]]))).status === D.ST.NONE, 'a sample that is not there: refused');
    check((await thrown(D.putSample(port, prep(100), 77))).status === D.ST.BAD, 'into a folder that is gone: refused');
    for (let i = unit.folders.size; i < 511; i++) unit.addFolder(`F${i}`);
    check(/511/.test((await thrown(D.mkdir(port, 0, 'ONE MORE'))).message) && (await D.readFolders(port)).size === 511, '511 folders read; one more refused');
    let quiet = null;
    try { D.prepare({ channels: [new Float32Array(100)], rate: 48000 }); } catch (x) { quiet = x; }
    check(quiet && quiet.code === 'format', 'a silent file: refused before sending');
}

// ---- faults ----
for (const [what, faults] of [['every 3rd answer lost', { loseAnswers: 3 }], ['every 4th message lost', { loseRequests: 4 }], ['every 7th answer lost', { loseAnswers: 7 }]]) {
    const { unit, port } = setup({ faults });
    const f = await D.mkdir(port, 0, 'ONE'), g = await D.mkdir(port, 0, 'TWO');
    const p = prep(6144 * 5 + 9, 'LOSSY'), q = prep(3000, 'OTHER', 200);
    const ep = await D.putSample(port, p, f), eq = await D.putSample(port, q, g);
    await D.assign(port, [[5, ep.number], [6, eq.number]]);
    for (let i = 0; i < 5; i++) await D.swap(port, 5, 6);
    check(unit.samples.size === 2 && unit.folders.size === 2 && exact(unit, ep.number, p) && exact(unit, eq.number, q) && unit.list[5].number === eq.number && !unit.put,
          `${what}: two folders, two samples, five swaps, each done once`, [unit.samples.size, unit.folders.size]);
    await D.remove(port, [ep.number]);
    await D.rmdir(port, f);
    const r = await D.readLibrary(port);
    check(r.samples.size === 1 && r.folders.size === 1, `${what}: deleting ends well, the library read whole`);
}
{
    const { unit, port } = setup();
    const a = unit.addSample({ name: 'A', frames: prep(1000, 'A', 100).frames }), b = unit.addSample({ name: 'B', frames: prep(1000, 'B', 5000).frames });
    unit.faults.lateCmds.add(D.CMD.OUTLINE);
    const oa = await D.readOutline(port, a), ob = await D.readOutline(port, b);
    check(same(oa, unit.samples.get(a).outline) && same(ob, unit.samples.get(b).outline), 'an answer that comes too late is not taken for the next question\'s');
}
{
    const { unit, port } = setup({ faults: { driveErrors: 2 } });
    const p = prep(6144 * 2 + 5, 'DRIVE'), e = await D.putSample(port, p, 0);
    check(exact(unit, e.number, p) && count(unit, D.CMD.WRITE) === 5, 'pieces the +Drive refused are sent again');
    unit.faults.finishErrors = 1;
    const q = prep(700, 'LAST STEP', 99), eq = await D.putSample(port, q, 0);
    check(exact(unit, eq.number, q), 'the last step refused once: asked again');
    unit.faults.driveErrors = 1e9;
    const x = await thrown(D.putSample(port, prep(700, 'NEVER', 70), 0));
    check(x.code === 'drive' && !unit.put, 'a +Drive that keeps refusing: an error, nothing left open', x);
}
{
    const { unit, port } = setup({ faults: { corruptOnce: true } });
    const p = prep(5000, 'DAMAGED'), e = await D.putSample(port, p, 0);
    check(exact(unit, e.number, p) && count(unit, D.CMD.PUT) === 2 && unit.samples.size === 1, 'a damaged arrival: sent again from the start, no leftover');
    unit.onMessage = cmd => { if (cmd === D.CMD.WRITE) unit.faults.corruptOnce = true; };
    check((await thrown(D.putSample(port, prep(900, 'X', 77), 0))).code === 'damaged' && !unit.put && unit.samples.size === 1, 'damaged twice: an error that says to check the cable');
}
{
    const { unit, port } = setup({ faults: { busy: 3 } });
    const p = prep(3000, 'BUSY'), e = await D.putSample(port, p, 0);
    check(exact(unit, e.number, p), 'busy: asked again, then sent');
}
{
    // cancel in the middle; a send left open by a page that went away; the Digitone gone in the middle, then back
    const { unit, port } = setup();
    const ac = new AbortController(), big = prep(6144 * 8, 'BIG');
    let pieces = 0;
    unit.onMessage = cmd => { if (cmd === D.CMD.WRITE && ++pieces === 3) ac.abort(); };
    const free = unit.usedBytes, e = await thrown(D.putSample(port, big, 0, () => {}, { signal: ac.signal }));
    check(e.code === 'cancel' && !unit.put && !unit.samples.size && unit.usedBytes === free, 'cancel: nothing open, nothing kept, the room back');
    unit.onMessage = null;
    await port.ask(D.CMD.PUT, D.putBody(prep(999), 0), 'x');
    const ok = await D.putSample(port, prep(1000, 'AFTER', 220), 0);
    check(unit.samples.size === 1 && ok.name === 'AFTER', 'a send another page left open is closed first');

    let gone = false, number = 0;
    const link = unit.link(), cut = { send: b => { if (!gone) link.send(b); }, receive: ms => gone ? (unit.t += ms, Promise.resolve(null)) : link.receive(ms) };
    const p2 = new D.Port(cut, { now: link.now, sleep: link.sleep });
    pieces = 0;
    unit.onMessage = cmd => { if (cmd === D.CMD.WRITE && ++pieces === 5) gone = true; };
    const s = await thrown(D.putSample(p2, big, 0, () => {}, { onOpen: n => { number = n; } }));
    gone = false;
    unit.onMessage = null;
    const w0 = count(unit, D.CMD.WRITE), r = await D.putSample(new D.Port(link, { now: link.now, sleep: link.sleep }), big, 0, () => {}, { resume: { number } });
    check(s.code === 'silent' && r.number === number && exact(unit, number, big) && count(unit, D.CMD.WRITE) - w0 <= 4, 'the cable out and in again: it goes on where it was');
    const twice = await D.putSample(port, big, 0, () => {}, { resume: { number } });
    check(twice.number === number && unit.samples.size === 2, 'taken up again when it had arrived: found, not sent twice');
    // power off in the middle
    unit.onMessage = cmd => { if (cmd === D.CMD.WRITE && unit.put && unit.put.received > 30000) { unit.onMessage = null; unit.powerOn(); } };
    const re = await D.putSample(port, prep(6144 * 6, 'AGAIN', 330), 0);
    check(exact(unit, re.number, prep(6144 * 6, 'AGAIN', 330)), 'a send the Digitone closed is started again');
}
{
    // all at once on one port: a long send, waveforms, a rename, slots, states
    const { unit, port } = setup({ unit: demoDrive({}) });
    let inFlight = 0, most = 0;
    const l = port.link, send = l.send.bind(l), receive = l.receive.bind(l);
    port.link = { send: b => { most = Math.max(most, ++inFlight); send(b); }, receive: async ms => { const a = await receive(ms); if (a) inFlight--; return a; } };
    const p = prep(6144 * 30, 'LONG ONE'), nums = [...unit.samples.keys()];
    let sending = true, during = 0;
    const put = D.putSample(port, p, 0).then(e => { sending = false; return e; });
    const others = Promise.all([(async () => { for (const n of nums) { const o = await D.readOutline(port, n); if (sending) during++; if (!same(o, unit.outline(unit.samples.get(n)))) throw new Error('mixed up'); } })(),
        D.rename(port, nums[0], 'MEANWHILE'), D.readSlots(port), D.assign(port, [[600, nums[1]]])]);
    await others;
    const e = await put;
    check(most === 1 && during >= nums.length - 1 && exact(unit, e.number, p) && unit.samples.get(nums[0]).name === 'MEANWHILE' && unit.list[600].number === nums[1],
          `one message in flight while sending; ${during} waveforms read meanwhile`, [most, during]);
}
{
    // held, a sample whose check fails, load again
    const { unit, port } = setup({ unit: demoDrive({ held: true }) });
    const s = await D.status(port);
    check(s.held && (await D.readSlots(port)).slots[1].state === D.SLOT.WAITING, 'held: said so, the slots wait');
    unit.faults.failAtLoad.add(unit.list[1].number);
    await D.loadNow(port);
    const seen = new Set(), t = await D.untilIdle(port, x => { if (x.busy) seen.add(x.step); });
    const slots = (await D.readSlots(port)).slots;
    check(!t.held && slots[1].state === D.SLOT.BAD && slots[2].state === D.SLOT.LOADED && seen.has(D.STEP.LOADING) && t.done === t.total, 'LOAD: loads, with progress; the damaged one marked');
    unit.faults.failAtLoad.clear();
    await D.loadNow(port);
    await D.untilIdle(port);
    check((await D.readSlots(port)).slots[1].state === D.SLOT.LOADED, 'LOAD again: the damaged one tried again');
}

// ---- the model ----
{
    const lib = new D.Library(), mk = (number, folder, name, frames = 1000) => ({ number, kind: 1, folder, name, frames, sum: number, hz: 48000 });
    lib.setLibrary({ samples: new Map([mk(1, 0, 'KICK 10'), mk(2, 0, 'KICK 9'), mk(3, 2, 'DEEP'), mk(4, 1, 'IN ONE')].map(e => [e.number, e])),
        folders: new Map([[1, { number: 1, parent: 0, name: 'ONE' }], [2, { number: 2, parent: 1, name: 'TWO' }], [3, { number: 3, parent: 44, name: 'ORPHAN' }]]), revLib: 7 });
    check(lib.sorted(0).samples.map(e => e.number).join() === '2,1' && lib.sorted(0).folders.map(f => f.name).join() === 'ONE,ORPHAN', 'model: sorted by name with numbers in order; an orphan folder at the top');
    const u = lib.under(1);
    check(u.folders.join() === '2,1' && u.samples.sort().join() === '3,4' && lib.pathName(2) === 'ONE / TWO', 'model: what a folder holds, its deepest folders first');
    lib.folders.set(1, { number: 1, parent: 2, name: 'ONE' });
    lib.touch();
    check(lib.path(2).length <= 3 && lib.under(1).folders.length === 2, 'model: folders in a ring do not hang it');
    lib.slots[1] = { n: 1, used: true, number: 1, state: 3 }; lib.slots[130] = { n: 130, used: true, number: 2, state: 3 }; lib.where = null;
    check(lib.freeSlots(1, 3).join() === '2,3,4' && lib.freeSlots(1, 2, new Set([3]), true).join() === '1,2' && lib.freeSlots(127, 3).join() === '127,129,131' &&
          lib.freeSlots(1023, 2).join() === '1023,2' && lib.freeSlots(1, 5000).length === 1014, 'model: free slots from one on, over the banks\' ends and round, a used one only to replace');
    check(lib.soundBytes() === 2048 * 2 && lib.soundBytes([[5, 1], [130, 0]]) === 2048, 'model: the sound memory a change would take');
    const all = lib.slots, only = used => { lib.slots = all.map((x, n) => ({ n, used: used(n), number: 0, state: 0 })); };
    only(n => n < 1024 && [1, 2, 5, 9].includes(n));
    check(lib.freeRun(1, 1).join() === '3' && lib.freeRun(1, 3).join() === '6,7,8' && lib.freeRun(1, 4).join() === '10,11,12,13' && lib.freeRun(120, 9).join() === '129,130,131,132,133,134,135,136,137' &&
          lib.freeRun(1, 3, new Set([7])).join() === '10,11,12' && lib.freeRun(1025, 2).join() === '1025,1026', 'model: several side by side in a bank');
    only(n => n % 2 === 0);
    check(lib.freeRun(1, 3).join() === '1,3,5' && lib.freeRun(1, 200).length === 200, 'model: without such a run, the next free ones');
    only(n => n > 1026 || (n < 1024 && n !== 3));
    check(lib.freeRun(1, 2).join() === '3' && lib.freeRun(1025, 2).join() === '1025,1026' && lib.freeRun(1026, 2).join() === '1025,1026', 'model: a run before the first one asked for, and too few');
    lib.slots = all;
}

// ---- multi-samples (version 11) ----
{
    const { unit, port } = setup({ unit: demoDrive() });
    await D.untilIdle(port);
    const lib = new D.Library(), read = async () => { lib.setLibrary(await D.readLibrary(port)); lib.setSlots(await D.readSlots(port)); };
    await read();
    const [strings, kit] = [...lib.samples.values()].filter(e => e.kind === D.MULTI);
    check(lib.count(D.MULTI) === 2 && strings.hz === 22 && lib.slotsOf(strings.number).map(D.slotName).join() === 'M001' && lib.slots[1026].state === D.SLOT.LOADED && lib.bankUsed(8) === 2, 'the library\'s multi-samples, their zones and slots', strings);
    const z = await D.readZones(port, kit), part = await D.readFrames(port, kit, () => {}, { from: z[2].at / 2, most: 1000 });
    check(z.length === 9 && z[0].lo === 36 && z[8].hi === 44 && same(part, unit.samples.get(kit.number).data.subarray(z[2].at / 2, z[2].at / 2 + 1000)), 'its zones read back, and a part of one\'s sound', z.length);
    const tone = (n, f) => ({ mono: Float32Array.from({ length: n }, (_, i) => 0.7 * Math.sin(2 * Math.PI * f * i / 48000)), hz: 48000 });
    const names = ['PAD C2.wav', 'PAD C3.wav', 'PAD C4.wav'], pack = buildPack('PAD', zonesOfNames(names).zones, new Map(names.map((n, i) => [n, tone(9000 + i, 65 * 2 ** i)])));
    const m = D.preparePack(pack, 'warm pad (2)'), e = await D.putSample(port, m, 0);
    check(e.kind === D.MULTI && e.name === 'WARM PAD 2' && e.hz === 3 && e.id === m.id && same(unit.samples.get(e.number).data, pack.words), 'one sent: whole, its zones where a sample has its rate', e);
    await read();
    check(lib.bySound(m) === lib.samples.get(e.number) && !lib.bySound({ ...m, kind: 1 }), 'the same pack again: known, and never taken for a sample');
    const keys = await D.readOutline(port, e.number);
    check(keys[2 * 36] === 1 && keys[2 * 36 + 1] === 1 && keys[2 * 48 + 1] === 1 && keys[1] === 2 && keys[2 * 50 + 1] === 0, 'its keys, in the waveform\'s place');
    check(lib.freeSlots(1025, 3).join() === '1027,1028,1029' && lib.freeSlots(1151, 2).join() === '1151,1027' && lib.freeSlots(1025, 200).length === 125 && lib.freeSlots(1, 5000).every(n => n < 1024), 'free slots: each kind among its own');
    await D.assign(port, [[1030, e.number]]);
    await D.untilIdle(port);
    const s = (await D.readSlots(port)).slots;
    const no = [await thrown(D.assign(port, [[5, e.number]])), await thrown(D.assign(port, [[1031, 1]])), await thrown(D.swap(port, 1, 1030))];
    check(s[1030].state === D.SLOT.LOADED && no.every(x => x && x.code === 'status'), 'put into a slot of its kind, loaded; into the other kind\'s: refused', no.map(x => x && x.message));
    await D.swap(port, 1030, 1151);
    check((await D.readSlots(port)).slots[1151].number === e.number, 'swapped with an empty one');
    const bad = await thrown(D.putSample(port, { ...m, frames: Int16Array.from(m.frames, (x, i) => i ? x : 1), id: 1, sum: 1 }, 0));
    check(bad instanceof D.LibError && !(await D.status(port)).putOpen, 'something else said to be one: refused, nothing stays open', bad && bad.message);
}
{   // a Digitone with 0.6.1's store: everything but multi-samples
    const { unit, port } = setup({ unit: demoDrive({ version: 10 }) });
    const s = await D.hello(port);
    await D.untilIdle(port);
    const r = await D.readSlots(port);
    check(s.version === 10 && !s.multi && r.slots.length === 1152 && r.slots[1].state === D.SLOT.LOADED && r.slots.slice(1024).every(x => !x.used) && ![...unit.samples.values()].some(e => e.kind === 2), 'version 10: served, without multi-samples');
}

// ---- 16,000 samples, 500 folders ----
{
    const { unit, port } = setup({ unit: demoDrive({ big: true }) });
    await D.untilIdle(port);
    const lib = new D.Library(), t0 = performance.now(), m0 = unit.requests;
    lib.setLibrary(await D.readLibrary(port));
    const t1 = performance.now();
    check(lib.samples.size === 16000 && lib.folders.size === unit.folders.size && unit.requests - m0 < 1200, `16,000 samples and ${lib.folders.size} folders read in ${unit.requests - m0} messages (${Math.round(t1 - t0)} ms here)`);
    const s = (() => { const t = performance.now(); const r = lib.search('bass 12'); lib.sorted(0); lib.under(lib.sorted(0).folders[5].number); return { ms: performance.now() - t, n: r.samples.length }; })();
    check(s.n > 0 && s.ms < 150, `a search, a sorted folder and its contents: ${s.ms.toFixed(1)} ms`, s);
}

{   // a single cycle: never trimmed, and its picture is one line without gaps
    const cyc = Float32Array.from({ length: 168 }, (_, i) => 0.8 * Math.sin(2 * Math.PI * i / 168));
    const p = D.prepare({ channels: [cyc], rate: 44100 }, { name: 'SINE', trim: true });
    const long = D.prepare({ channels: [Float32Array.from({ length: 9600 }, (_, i) => i < 2000 || i > 7000 ? 0 : 0.5 * Math.sin(i))], rate: 48000 }, { name: 'L', trim: true });
    check(p.frames.length === 168 && !p.notes.trimmed && long.frames.length < 5100 && long.notes.trimmed, 'Trim silence leaves a file under 4,800 frames whole', [p.frames.length, long.frames.length]);
    let gaps = 0, wrong = 0;
    for (const n of [4, 16, 64, 100, 168, 600, 1023, 1024, 2048]) {
        const f = Int16Array.from({ length: n }, (_, i) => Math.round(30000 * Math.sin(2 * Math.PI * i / n))), c = D.outlineColumns(D.outlineOf(f));
        for (let i = 1; i < c.length; i++) if (n < 1024 && (c[i][0] > c[i - 1][1] + 1 || c[i][1] < c[i - 1][0] - 1)) gaps++;
        if (c.length !== 128 || c.some(([a, b]) => a > b) || Math.max(...c.map(x => x[1])) > 117 || (n >= 64 && Math.max(...c.map(x => x[1])) < 115)) wrong++;
    }
    check(!gaps && !wrong, 'the outline of a few frames is a line without gaps', [gaps, wrong]);
}

// ---- one try is one message; a port that was closed sends none ----
{
    let t = 0; const out = [], dump = Uint8Array.from([0xF0, 0x00, 0x20, 0x3C, 0x7F, 0x01, 0xF7]);          // the Digitone sends a dump of its own, and its answers are lost in it
    const link = { send: b => { out.push(b[5]); }, receive: async ms => { t += ms / 2 + 1; return dump; } }, port = new D.Port(link, { now: () => t, sleep: async ms => { t += ms; }, tries: 3 });
    const e = await thrown(port.ask(D.CMD.SWAP, [0, 1, 0, 2], 'swapping', { tries: 1 }));
    check(e && e.code === 'silent' && out.length === 1, 'a message that is to go out once goes out once, whatever else comes in', out);
    out.length = 0; let n = 0; const late = new D.Port({ send: b => { out.push(b[5]); if (++n === 1) late.close(); }, receive: async ms => { t += ms; return null; } }, { now: () => t, sleep: async ms => { t += ms; } });
    const f = await thrown(D.assign(late, [[1, 1]])); check(f && f.code === 'silent' && out.length === 1, 'closed while it waited: not once more', out);
}

console.log(`\n${passed} passed, ${failed} failed`);
process.exit(failed ? 1 : 0);
