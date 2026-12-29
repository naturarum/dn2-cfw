// SPDX-License-Identifier: GPL-2.0-or-later
// test_drive_unit.mjs - the +Drive library page's own code (drivelib.js) against the UNIT's code: sample-store 1.3 in the
// ColdFire emulator, through scripts/sme_bridge.py (dn2-cfw notes/SMP16). Its +Drive starts with a library of 0.6.
//   node tools/patcher/web/test_drive_unit.mjs
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { createInterface } from 'node:readline';
import * as D from './drivelib.js';
import { buildPack, zonesOfNames, zonesOfSfz, parseSfz, readPack } from './msmsfz.js';
import { Edit, editOfZones, soundFrames } from './packedit.js';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..', '..');
const child = spawn('uv', ['run', 'python', '../../scripts/sme_bridge.py', '06'], { cwd: join(ROOT, 'vendor', 'digikit'), stdio: ['pipe', 'pipe', 'inherit'] });
const lines = [], waiters = [];
createInterface({ input: child.stdout }).on('line', l => { const w = waiters.shift(); if (w) w(l); else lines.push(l); });
child.on('exit', () => { while (waiters.length) waiters.shift()(null); });
const nextLine = () => new Promise(r => { if (lines.length) r(lines.shift()); else waiters.push(r); });
let chain = Promise.resolve();              // the bridge does one thing at a time
const cmd = line => { const r = chain.then(async () => { child.stdin.write(line + '\n'); const l = await nextLine(); if (l === null) throw new Error('the bridge ended'); return l; }); chain = r.catch(() => {}); return r; };
const look = async () => JSON.parse((await cmd('X')).slice(2));

const hex = b => Buffer.from(b).toString('hex'), queue = [];
let clock = 0, lose = 0, messages = 0;     // lose: every Nth answer is dropped on its way
const link = {
    send(b) { queue.length = 0; const n = ++messages; link.last = cmd('M ' + hex(b)).then(l => { if (l !== 'R -' && !(lose && n % lose === 0)) queue.push(Uint8Array.from(Buffer.from(l.slice(2), 'hex'))); }); },
    async receive(ms) { await link.last; if (queue.length) return queue.shift(); clock += ms; return null; },
};
const port = new D.Port(link, { now: () => clock, sleep: async ms => { clock += ms; await cmd('T 20'); } });

let failed = 0, passed = 0;
const check = (ok, what, extra = '') => { console.log((ok ? 'PASS  ' : 'FAIL  ') + what + (ok ? '' : '  ' + JSON.stringify(extra))); if (ok) passed++; else failed++; };
const thrown = async p => { try { await p; return null; } catch (e) { return e; } };
const same = (a, b) => a.length === b.length && a.every((x, i) => x === b[i]);
const tone = (n, f, hz = 48000) => ({ channels: [Float32Array.from({ length: n }, (_, i) => 0.8 * Math.sin(2 * Math.PI * f * i / hz) * Math.exp(-i / n * 2))], rate: hz });
const lib = new D.Library();
const read = async () => { lib.setLibrary(await D.readLibrary(port)); lib.setSlots(await D.readSlots(port)); };
const agrees = async what => {              // the page's model against the store's own tables
    const x = await look(), s = [];
    if (Object.keys(x.library).length !== lib.samples.size) s.push('count');
    for (const [n, e] of Object.entries(x.library)) { const m = lib.samples.get(+n); if (!m || ['name', 'folder', 'frames', 'sum', 'hz', 'birth', 'sector'].some(k => m[k] !== e[k])) s.push(`sample ${n}`); }
    for (const [n, [parent, name]] of Object.entries(x.folders)) { const f = lib.folders.get(+n); if (!f || f.parent !== parent || f.name !== name) s.push(`folder ${n}`); }
    if (Object.keys(x.folders).length !== lib.folders.size || x.state.rev_lib !== lib.revLib) s.push(`revision ${x.state.rev_lib} ${lib.revLib}`);
    check(!s.length, what, s);
    return x;
};

const n1024 = l => [...l.samples.values()].find(e => e.kind === 1).number;       // any sample

try {
    const st = await D.hello(port);
    await D.untilRead(port);
    check(st.version === 11 && st.multi && st.soundTotal === D.SOUND_BYTES && st.projectSlot === -1 && st.projectName === 'NEW PROJECT', 'hello: version 11, a project not saved yet', st);
    await D.untilIdle(port);
    await read();
    check([...lib.samples.values()].every(e => e.id !== 0) && (await D.readFrames(port, lib.samples.get(1))).length === 9000 &&
          D.idOf(await D.readFrames(port, lib.samples.get(1))) === lib.samples.get(1).id, 'loaded once, 0.6\'s samples have their ids', [...lib.samples.values()]);
    const [k] = lib.search('kick').samples;
    check(lib.samples.size === 3 && lib.pathName(k.folder) === 'FROM 0.6' && lib.slotsOf(k.number).join() === '1' && lib.slots[64].used, '0.6\'s three samples in their folder and slots');
    await agrees('the model holds what the store does');

    // folders and samples
    const drums = await D.mkdir(port, 0, 'DRUMS'); lib.folderSet({ number: drums, parent: 0, name: 'DRUMS' });
    const snares = await D.mkdir(port, drums, 'SNARES'); lib.folderSet({ number: snares, parent: drums, name: 'SNARES' });
    const pa = D.prepare(tone(9000, 220), { name: D.nameFromFile('My kick (1).wav') }), pb = D.prepare(tone(6144 * 2 + 100, 440, 44100), { name: 'A NAME OF 24 CHARACTERS!' }),
        pc = D.prepare(tone(20000, 110, 32000), { name: 'LONG PAD' });
    const prog = [], sent = [];
    for (const [p, f] of [[pa, drums], [pb, snares], [pc, 0]]) { const e = await D.putSample(port, p, f, x => prog.push(x.done)); lib.added(e); sent.push(e); }
    const [ea, eb, ec] = sent;
    await agrees('three sent: the model follows without reading again, the revision too');
    check(eb.name === pb.name && eb.hz === 44100 && prog.includes(2 * pc.frames.length), 'a name of 24 characters, the rate, the progress');
    check(same(await D.readFrames(port, eb), pb.frames) && same(await D.readFrames(port, ea, () => {}, { most: 777 }), pa.frames.subarray(0, 777)) &&
          same(await D.readOutline(port, ec.number), pc.outline), 'READ and OUTLINE give back what was sent');

    const rev = { ...pc, frames: pc.frames.slice().reverse(), name: 'REVERSED' };
    rev.id = D.idOf(rev.frames); rev.outline = D.outlineOf(rev.frames);
    check(rev.sum === pc.sum && lib.bySound(pc).number === ec.number && lib.bySound(rev) === null, 'a reversed sample is not taken for the one it was');
    const er = await D.putSample(port, rev, 0); lib.added(er);
    check(er.id === rev.id && er.number !== ec.number && same(await D.readFrames(port, er), rev.frames), 'it is sent, with its own id', er);
    const mixed = await thrown(D.putSample(port, { ...rev, id: pc.id, name: 'MIXED UP' }, 0));
    check(mixed && mixed.code === 'damaged' && !(await D.status(port)).putOpen, 'words in the wrong order (the sum right, the id not): refused', mixed && mixed.message);
    const twice = [];
    for (const q of [pa, pa, pb]) twice.push(await port.ask(D.CMD.PUT, D.putBody(q, 0), 'x'));
    check(twice.map(r => r.status).join() === '0,0,5' && twice[0].body[68] === twice[1].body[68] && twice[0].body[69] === twice[1].body[69], 'the very same PUT again: the same number; another one: busy', twice.map(r => r.status));
    await D.abort(port);

    // slots
    await D.assign(port, [[1, eb.number], [D.slotIndex(7, 127), ec.number], [140, ea.number]]);
    await D.untilIdle(port);
    lib.setSlots(await D.readSlots(port));
    let x = await look();
    check(lib.slots[1023].state === D.SLOT.LOADED && lib.slots[140].state === D.SLOT.LOADED && x.held[1] && x.held[140] && x.held[1023] && x.state.need === lib.soundBytes(),
          'put into A001, B012 and H127: loaded, the sound engine holds their sound, the memory they take', [x.slots, x.state, lib.soundBytes()]);
    const rec = await D.readSlot(port, 140);
    check(rec.isId && rec.mark === ea.id && rec.frames === 9000, 'a slot\'s record names the sample by its id', rec);
    await D.swap(port, 140, 200);
    await D.swap(port, 1, 1023);
    await D.assign(port, [[64, 0]]);
    await D.untilIdle(port);
    lib.setSlots(await D.readSlots(port));
    x = await look();
    check(!lib.slots[140].used && lib.slots[200].number === ea.number && lib.slots[1].number === ec.number && lib.slots[1023].number === eb.number && !lib.slots[64].used && x.held[1] && x.held[200],
          'swapped with an empty slot and with a used one, one emptied', x.slots);

    // the library's changes
    await D.rename(port, ea.number, 'KICK RENAMED'); lib.renamed(ea.number, 'KICK RENAMED');
    await D.file(port, snares, [ea.number, ec.number]); lib.filed(snares, [ea.number, ec.number]);
    await D.rendir(port, snares, 'ALL OF THEM'); lib.folderSet({ number: snares, parent: drums, name: 'ALL OF THEM' });
    await D.mvdir(port, snares, 0); lib.folderSet({ number: snares, parent: 0, name: 'ALL OF THEM' });
    await agrees('rename, move, a folder renamed and moved: the model follows');
    const refused = [await thrown(D.rmdir(port, snares)), await thrown(D.mvdir(port, drums, drums)), await thrown(D.assign(port, [[5, 9999]])), await thrown(D.putSample(port, pa, 400))];
    check(refused.map(e => e && e.status).join() === [D.ST.NOTEMPTY, D.ST.BAD, D.ST.NONE, D.ST.BAD].join(), 'refused as the note says', refused.map(e => e && e.message));
    await D.rmdir(port, drums); lib.folderGone(drums);
    await D.remove(port, [ea.number]); lib.removed([ea.number]);
    await agrees('a folder and a sample deleted: the model follows');
    lib.setSlots(await D.readSlots(port));
    check(lib.slots[200].state === D.SLOT.MISSING && lib.slotLabel(200) === 'KICK RENAMED', 'its slot: not in the library, the name kept', lib.slots[200]);
    const back = await D.putSample(port, { ...pa, name: 'SENT AGAIN' }, 0); lib.added(back);
    await D.untilIdle(port);
    lib.setSlots(await D.readSlots(port));
    check(lib.slots[200].number === back.number && lib.slots[200].state === D.SLOT.LOADED, 'the same file sent again: the slot has it back', lib.slots[200]);

    // faults: the +Drive refuses a piece; answers are lost; cancel; an open send
    let trip = 0;
    const send = link.send;
    link.send = b => { if (b[5] === D.CMD.WRITE && ++trip === 1) { cmd('FAIL 1'); send(b); cmd('T 30'); cmd('FAIL 0'); } else send(b); };
    const pd = D.prepare(tone(6144 + 3000, 330), { name: 'RETRIED' }), ed = await D.putSample(port, pd, 0); lib.added(ed);
    link.send = send;
    check(trip === 3 && same(await D.readFrames(port, ed), pd.frames), 'a piece the +Drive refused: sent again, the sample whole', trip);
    lose = 5;
    const f2 = await D.mkdir(port, 0, 'LOSSY'); lib.folderSet({ number: f2, parent: 0, name: 'LOSSY' });
    const pe = D.prepare(tone(6144 * 3, 550), { name: 'LOSSY ONE' }), ee = await D.putSample(port, pe, f2); lib.added(ee);
    await D.assign(port, [[300, ee.number], [301, ed.number]]);
    for (let i = 0; i < 3; i++) await D.swap(port, 300, 301);
    lose = 0;
    lib.setSlots(await D.readSlots(port));
    check(lib.slots[300].number === ed.number && lib.slots[301].number === ee.number && same(await D.readFrames(port, ee), pe.frames), 'every 5th answer lost: a folder, a sample, three swaps, each done once');
    await agrees('and nothing twice');
    const ac = new AbortController(), free = (await D.status(port)).freeBytes;
    const c = await thrown(D.putSample(port, D.prepare(tone(6144 * 5, 660), { name: 'NEVER' }), 0, p => { if (p.done > 20000) ac.abort(); }, { signal: ac.signal }));
    const s2 = await D.status(port);
    check(c && c.code === 'cancel' && !s2.putOpen && s2.freeBytes === free, 'cancel: nothing open, the room back', [c && c.message, s2]);
    await port.ask(D.CMD.PUT, D.putBody(pd, 0), 'x');
    const ef = await D.putSample(port, D.prepare(tone(500, 770), { name: 'AFTER' }), 0); lib.added(ef);
    await agrees('a send left open is closed before the next');

    // projects: the page follows the unit
    await D.assign(port, [[150, ef.number]]);
    await D.untilIdle(port);
    await cmd('SAVE');
    const was = await D.readSlots(port);
    await cmd('NEW');
    const fresh = await D.readSlots(port);
    check(fresh.revSlots !== was.revSlots && fresh.generation !== was.generation && fresh.slots.every(q => !q.used) && fresh.state.projectSlot === -1, 'a new project on the unit: another generation, empty slots');
    await cmd('LOAD');
    await D.untilIdle(port);
    const again = await D.readSlots(port);
    check(again.generation !== fresh.generation && again.state.projectSlot === 2 && again.state.projectName === 'SAVED ONE' && again.slots.every((q, n) => q.used === was.slots[n].used && q.number === was.slots[n].number) &&
          again.slots[150].state === D.SLOT.LOADED, 'the saved one loaded: its name and its slots again', again.state);

    {
    // multi-samples: an SFZ pack with velocity layers and a loop, and a drum kit of plain files, by the page's own code into the unit's
    const mono = (n, f, a = 0.7) => ({ mono: Float32Array.from({ length: n }, (_, i) => a * Math.sin(2 * Math.PI * f * i / 48000) * Math.exp(-i / n)), hz: 48000 });
    const sfz = parseSfz('<control> default_path=Samples/\n<group> hikey=59 pitch_keycenter=48\n<region> sample=lo soft.wav hivel=70\n<region> sample=lo hard.wav lovel=71\n' +
        '<group> lokey=60 pitch_keycenter=72 loop_mode=loop_continuous loop_start=1000 loop_end=4999\n<region> sample=hi.wav volume=-6 cutoff=2000');
    const audio = new Map([['Samples/lo soft.wav', mono(7000, 130)], ['Samples/lo hard.wav', mono(9000, 130, 0.9)], ['Samples/hi.wav', mono(8000, 523)]]);
    const keys = D.preparePack(buildPack('KEYS', zonesOfSfz(sfz).zones, audio), 'KEYS');
    const names = ['KICK', 'SNARE', 'HAT', 'CLAP'], kit = D.preparePack(buildPack('KIT', zonesOfNames(names).zones, new Map(names.map((n, i) => [n, mono(3000 + 700 * i, 90 * (i + 1))]))), 'KIT 4');
    const packs = await D.mkdir(port, 0, 'PACKS');
    lose = 5;                                   // every fifth answer lost
    const ek = await D.putSample(port, keys, packs), ed = await D.putSample(port, kit, packs);
    lose = 0;
    await D.assign(port, [[1025, ek.number], [1151, ed.number]]);
    await D.untilIdle(port);
    await read();
    const px = await look();
    check(ek.kind === 2 && ek.hz === 3 && ed.hz === 4 && px.held[1025] && px.held[1151] && lib.slots[1025].state === D.SLOT.LOADED && lib.slotsOf(ed.number).map(D.slotName).join() === 'M127', 'two multi-samples sent over a bad cable, in slots 1 and 127, whole in the sound memory',
        [ek, ed, px.held]);
    const words = await D.readFrames(port, ek), head = readPack(new Uint8Array(words.buffer));
    check(same(words, keys.frames) && head.zones.map(q => `${q.lo}-${q.hi} ${q.vlo}-${q.vhi} ${q.loop}`).join('; ') === '0-59 0-70 false; 0-59 71-127 false; 60-127 0-127 true', 'read back: the same, its zones as the SFZ says', head && head.zones);
    const wrong = [await thrown(D.assign(port, [[1, ek.number]])), await thrown(D.assign(port, [[1026, n1024(lib)]])), await thrown(D.swap(port, 1025, 1))];
    check(wrong.every(q => q && q.code === 'status') && lib.bySound(keys).number === ek.number, 'into the other kind\'s slots: refused; the pack is known when it comes again', wrong.map(q => q && q.message));
    // one made in the page's editor: its sounds' names lie in the pack; fetched back, changed, and put in the place of the one before
    const mine = new Edit('MY KIT'), pcm = (n, f) => Int16Array.from(mono(n, f).mono, v => Math.round(v * 32767));
    names.forEach((n, i) => mine.place(mine.addSound({ name: `${n} file`, pcm: pcm(2000 + 517 * i, 100 * (i + 1)), hz: i ? 48000 : 44100, loop: i === 3 ? [500, 3000] : null }), 36 + i));
    const p1 = D.preparePack(mine.pack(), 'MY KIT'), e1 = await D.putSample(port, p1, packs);
    await D.assign(port, [[1030, e1.number], [1031, e1.number]]);
    await D.untilIdle(port);
    const h1 = await D.readHead(port, e1), again1 = editOfZones(h1.zones, 'MY KIT', h1.about);
    for (const q of again1.sounds) q.pcm = soundFrames(q, await D.readFrames(port, e1, () => {}, { from: q.from / 2, most: q.take }));
    const same1 = D.preparePack(again1.pack(), 'MY KIT').id === p1.id;
    again1.set(0, { volume: -6 });
    const p2 = D.preparePack(again1.pack(), 'MY KIT'), e2 = await D.putSample(port, p2, packs);
    await D.assign(port, [[1030, e2.number], [1031, e2.number]]);
    await D.remove(port, [e1.number]);
    await D.untilIdle(port);
    await read();
    const pz = await look(), h2 = await D.readHead(port, e2);
    check(same1 && h1.about.map(q => q.name).join() === 'KICK file,SNARE file,HAT file,CLAP file' && again1.zones[3].loop, 'one from the editor: fetched back with its sounds\' names, and unchanged it is the very same', h1.about);
    check(!lib.samples.has(e1.number) && lib.slots[1030].number === e2.number && lib.slots[1031].number === e2.number && lib.slots[1030].state === D.SLOT.LOADED && pz.held[1030] && Math.abs(h2.zones[0].gain - 10 ** -0.3) < 1e-6 &&
          h2.about.length === 4, 'changed: in both slots of the one before, which is deleted, and loaded', [lib.slots[1030], h2.zones[0]]);
    await cmd('SAVE');
    await cmd('NEW');
    await D.untilIdle(port);
    check((await D.readSlots(port)).slots.slice(1024).every(q => !q.used), 'a new project has none');
    await cmd('LOAD');
    await D.untilIdle(port);
    check((await D.readSlots(port)).slots[1151].number === ed.number && (await look()).held[1151], 'the saved one brings them back');
    await D.rename(port, ek.number, 'GRAND');
    await D.remove(port, [ed.number]);
    await D.untilIdle(port);
    await read();
    check(lib.samples.get(ek.number).name === 'GRAND' && lib.slots[1151].state === D.SLOT.MISSING && lib.slotLabel(1151) === 'KIT 4', 'renamed; one deleted: its slot says which is missing');
    await agrees('the model holds what the store does, multi-samples included');
    }

    // power off and on, then everything out
    await cmd('BOOT');
    await D.hello(port);
    await D.untilRead(port);
    await D.untilIdle(port);
    await read();
    await agrees('after a power cycle the library is as it was');
    await D.loadNow(port);
    await D.clearAll(port);
    await D.untilIdle(port);
    await read();
    check(!lib.samples.size && !lib.folders.size && (await D.status(port)).samples === 0, 'emptied: no sample, no folder');
} catch (e) {
    check(false, 'no exception', e && (e.stack || e.message));
}
child.stdin.write('Q\n');
child.stdin.end();
console.log(`\n${passed} passed, ${failed} failed (${messages} messages)`);
process.exit(failed ? 1 : 0);
