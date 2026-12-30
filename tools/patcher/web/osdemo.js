// SPDX-License-Identifier: GPL-2.0-or-later
// osdemo.js - a stand-in Digitone for the page (standin.html, made by osstage.mjs; never part of the site): the browser's
// MIDI ports are replaced before the page asks for them, so it can't reach a real one. A box in the corner is the Digitone.
//   ?as=   digitone (the first one)  two  none  silent (the STARTUP menu)  taken (the port in use)  transfer, library (at the port)
//          hang (on SUCCESS! REBOOTING)  old (OS 1.11)  digiwerk (it runs Digiwerk already)  stuck (its upgrade screen doesn't open)
//          denied (MIDI not allowed)  lossy (every 400th block lost: a pause of three seconds each time)
import { Midi, FakeDigitone } from './osfake.js';
import { realClock, browserMemo, CMD } from './osupdate.js';

browserMemo.key += '-standin';              // what is kept in the browser, apart from the real page's
if (navigator.locks) {
    const locks = navigator.locks;
    Object.defineProperty(navigator, 'locks', { configurable: true,
        value: { request: (name, ...more) => locks.request(`${name}-standin`, ...more) } });
}
const as = new Set((new URLSearchParams(location.search).get('as') || '').split(',')), midi = new Midi(), files = new Map();
const ready = fetch('packs/index.json').then(r => r.json()).then(({ packs: [p] }) => {
    files.set(p.build_sha256, { os: '1.12', library: 11 });
    files.set(p.stock_sha256, { os: '1.12', library: null });
});
let n = 0;
const unit = as.has('none') ? null : new FakeDigitone(realClock, midi, { files,
    ...(as.has('digitone') ? { port: 'Elektron Digitone', name: 'Digitone', product: 0x14 } : {}),
    ...(as.has('old') ? { os: '1.11', build: '0059' } : {}), library: as.has('digiwerk') ? 11 : null,
    mute: as.has('silent'), taken: as.has('taken'), hang: as.has('hang'), stuck: as.has('stuck'),
    onMessage: as.has('lossy') ? (m, r) => r && r.type === CMD.WRITE && ++n % 400 === 0 ? null : m : null });
if (as.has('two'))
    new FakeDigitone(realClock, midi, { files });
if (as.has('transfer'))
    unit.transfer();
if (as.has('library'))
    unit.libraryPage();
Object.defineProperty(navigator, 'requestMIDIAccess', { configurable: true, value: async () => {
    await ready;
    if (as.has('denied'))
        throw new DOMException('Permission to use Web MIDI API was not granted.', 'NotAllowedError');
    return midi;
} });

const box = document.createElement('div'), screen = document.createElement('b');
box.style.cssText = 'position:fixed;right:12px;bottom:12px;z-index:99;padding:10px 12px;background:#3a1d00;color:#ffd9b8;' +
    'border:1px solid #ff781f;font:12px/1.5 ui-monospace,Menlo,monospace;max-width:calc(100vw - 24px)';
box.append('STAND-IN, no real Digitone. Its screen: ', screen, document.createElement('br'));
for (const [text, f] of [['YES', () => unit.press('yes')], ['NO', () => unit.press('no')],
    ['cable out / in', () => unit.ports ? unit.pull() : unit.putBack()], ['off and on', () => unit.power()], ['Transfer opens', () => unit.transfer()]]) {
    const b = document.createElement('button');
    b.textContent = text;
    b.style.cssText = 'margin:6px 6px 0 0;padding:3px 8px;background:none;color:inherit;border:1px solid #ff781f;font:inherit;cursor:pointer';
    b.onclick = () => unit && f();
    box.append(b);
}
document.body.append(box);
setInterval(() => { screen.textContent = unit ? `${unit.screen}${unit.ports ? '' : ' (not on USB)'}` : 'none'; }, 100);
window.standin = unit;
