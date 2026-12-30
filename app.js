// SPDX-License-Identifier: GPL-2.0-or-later
// app.js - the web patcher's page for Digiwerk's one build (0.4): a header bar; the start-up animation and what the
// build is; the feature tour (tour.js: the Digitone's own screens from the emulator, screens.json, played in turn,
// with the knob being turned and a diagram where one helps); the four steps (get Elektron's file, drop it, send the
// result) with the status line; where each part comes from. Everything runs here: Elektron's file is read, unzipped
// (unzip.js) and patched (dn2patch.js) on the user's computer, and only our pack is fetched. Step 03 sends the result, or
// Elektron's own file for the way back, to the Digitone over USB (osupdate.js); Elektron Transfer is the other way.
import * as core from './dn2patch.js';
import { extract, isZip } from './unzip.js';
import * as art from './art.js';
import { Lcd, Player, Bits, unpack, xover, charLine, wowLine, sprdLine, usbMap, oneHalf, frameSend, hz, value }
    from './lcd.js';
import { CHAPTERS, SOURCES, INSPIRED, PLATFORM } from './tour.js';
import { Update, sealed, words } from './osupdate.js';

const ZIP = 'Digitone_II_OS1.12_dist.zip', STOCK = core.STOCK_NAME, MAX_IN = 64 << 20;
const ELEKTRON_PAGE = 'https://elektron.se/support-downloads/digitone-ii';
const TRANSFER_PAGE = 'https://www.elektron.se/support-downloads/transfer';
const GUIDE = 'https://github.com/naturarum/dn2-cfw/blob/main/tools/patcher/README.md';
const SOURCE = 'https://github.com/naturarum/dn2-cfw';
const CREDITS = 'https://github.com/naturarum/dn2-cfw/blob/main/CREDITS.md';
const WHITE = '#f2f2f2', GREY = '#8e8e8e';

let pack = null, screens = {};
const st = {
    back: false,
    line: '', detail: '', failed: false, busy: false, checked: false,
    made: null,                     // { url, name, file } of the build, once made: ready to send and to download
    stock: null,                    // Elektron's own file, checked: the way back
    saved: false,                   // the user has downloaded it
};
let packBytes = null;
const canSend = !!navigator.requestMIDIAccess;                      // Chrome, Edge, Brave
const usb = new Update({ changed: s => renderSend(s) });            // step 03 over USB

// ---- small DOM helpers ----

function h(tag, attrs = {}, ...kids) {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
        if (v === null || v === undefined || v === false)
            continue;
        if (k === 'class')
            e.className = v;
        else if (k.startsWith('on'))
            e.addEventListener(k.slice(2), v);
        else if (k === 'text')
            e.textContent = v;
        else
            e.setAttribute(k, v === true ? '' : v);
    }
    for (const kid of kids.flat())
        if (kid !== null && kid !== undefined && kid !== false)
            e.append(kid);
    return e;
}

const caps = (text, cls = '') => h('span', { class: `caps ${cls}`, text });
const marker = (pt, fg) => art.canvas(art.Glyph.marker, pt, fg);
const tick = pt => art.canvas(art.Glyph.tick, pt, WHITE, 'done');
const ink = node => h('span', { class: 'ink' }, node);           // drawn white, shown in the text colour
const keys = list => h('span', { class: 'keys' }, list.map(k => k === '+' || k === '>' || k === ','
    ? h('span', { class: 'op', text: k === '>' ? '›' : k }) : h('kbd', { text: k })));
const checkedWord = p => p.record.includes('tested on a Digitone') ? 'tested' : 'checked';
const record = p => {
    const parts = p.record.split(' · ');
    return parts.length === 2 ? [parts[0].replace(' of ', '/'), parts[1]] : [p.record, ''];
};

// ---- start ----

async function boot() {
    const json = async p => {
        const r = await fetch(p);
        if (!r.ok)
            throw new Error(`${p}: HTTP ${r.status}`);
        return r.json();
    };
    let index;
    try {
        [index, screens] = await Promise.all([json('packs/index.json'), json('screens.json')]);
        pack = index.packs[0];
        if (!pack)
            throw new Error('packs/index.json lists no build');
    } catch (e) {
        document.getElementById('page').append(h('p', { class: 'noscript',
            text: `This page couldn't load its build. Reload it. (${e.message})` }));
        return;
    }
    const input = document.getElementById('file');
    input.addEventListener('change', () => {
        if (input.files[0])
            processFile(input.files[0]);
        input.value = '';
    });
    renderBar();
    document.getElementById('page').append(hero(), index_(), tour(), get(), sources());
    renderGet();
    renderFoot();
    wireDrop();
    window.addEventListener('beforeunload', e => {
        if (usb.s.at === 'sending')
            e.preventDefault();                     // the browser asks before the page goes
    });
    if (location.hash)                              // once the screens have their size
        setTimeout(() => document.getElementById(location.hash.slice(1))?.scrollIntoView({ behavior: 'instant' }), 150);
}

function wireDrop() {
    let depth = 0;
    const zone = () => document.querySelector('.drop');
    const files = e => e.dataTransfer && [...e.dataTransfer.types].includes('Files');
    window.addEventListener('dragenter', e => {
        if (!files(e))
            return;
        e.preventDefault();
        depth++;
        if (zone())
            zone().classList.add('hover');
    });
    window.addEventListener('dragleave', () => {
        if (--depth <= 0) {
            depth = 0;
            if (zone())
                zone().classList.remove('hover');
        }
    });
    window.addEventListener('dragover', e => { if (files(e)) e.preventDefault(); });
    window.addEventListener('drop', e => {
        if (!files(e))
            return;
        e.preventDefault();                         // a file dropped anywhere on the page counts as dropped in 02
        depth = 0;
        if (zone())
            zone().classList.remove('hover');
        const f = e.dataTransfer.files[0];
        if (f && !st.busy) {
            document.getElementById('get').scrollIntoView({ behavior: 'smooth' });
            processFile(f);
        }
    });
}

// ---- the build: Elektron's file in, our build out ----

function clearMade() {
    if (st.made)
        URL.revokeObjectURL(st.made.url);
    st.made = null;
    st.saved = false;
}

function finish(line, detail, failed = false) {
    Object.assign(st, { line, detail, failed, busy: false });
    renderGet();
}

const nextFrame = () => new Promise(r => requestAnimationFrame(() => setTimeout(r, 0)));

/** our pack, fetched once and checked against the index (its own sha256 and the build it makes) */
async function loadPack(p) {
    if (packBytes)
        return packBytes;
    const r = await fetch(`packs/${p.id}.dn2p`);
    if (!r.ok)
        throw new Error(`packs/${p.id}.dn2p: HTTP ${r.status}`);
    const b = new Uint8Array(await r.arrayBuffer()), i = core.info(b);
    if (core.hex(core.sha256(b)) !== p.pack_sha256 || !i || i.build_sha256 !== p.build_sha256)
        throw new Error(`packs/${p.id}.dn2p is not the pack this page lists`);
    packBytes = b;
    return b;
}

async function processFile(file) {
    if (st.busy)
        return;
    const p = pack;
    clearMade();
    Object.assign(st, { busy: true, failed: false, line: `Checking the file and making ${p.id}.syx...`, detail: '' });
    renderGet();
    await nextFrame();
    try {
        if (file.size > MAX_IN)
            return finish(`That's not Elektron's Digitone II OS 1.12 file. Use the ${STOCK} file from Elektron's ` +
                `download (${ZIP}).`, `${file.name}: ${file.size} bytes`, true);
        let bytes = new Uint8Array(await file.arrayBuffer());
        if (isZip(bytes)) {
            if (typeof DecompressionStream === 'undefined')
                return finish(`This browser can't unzip files. Unzip ${ZIP} first, then drop the ${STOCK} inside it.`,
                    'no DecompressionStream in this browser', true);
            const syx = await extract(bytes, STOCK);
            if (!syx)
                return finish(`That .zip doesn't have ${STOCK} in it. Use ${ZIP} from Elektron's download page.`,
                    `no ${STOCK} in ${file.name}`, true);
            bytes = syx;
        }
        const r = core.run(await loadPack(p), bytes);
        const [text, ...rest] = r.msg.split('\n');
        if (r.status !== core.OK)
            return finish(text, rest.join(' '), true);
        const name = `${p.id}.syx`;
        st.stock = sealed("Elektron's OS 1.12", bytes, p.stock_sha256, false);
        st.made = { url: URL.createObjectURL(new Blob([r.out], { type: 'application/octet-stream' })), name,
                    file: sealed(name, r.out, p.build_sha256, true) };
        st.checked = true;
        finish(`Checked: this is Elektron's original OS 1.12 file.\n${name} (${p.title}) is ready, exactly the build we ` +
            `${checkedWord(p)}. Now send it to your Digitone: 03.`,
            `${name}: ${r.out.length} bytes, sha256 ${p.build_sha256.slice(0, 16)}...`);
    } catch (e) {
        finish(`Something went wrong, so nothing was saved. Please report this.`, String(e && e.message || e), true);
    }
}

/** the download, only when the user asks for it */
function save() {
    if (!st.made)
        return;
    const a = h('a', { href: st.made.url, download: st.made.name });
    document.body.append(a);
    a.click();
    a.remove();
    st.saved = true;
    st.line = `Downloaded ${st.made.name}. Send it to your Digitone with Elektron Transfer: 03.`;
    renderGet();
}

// ---- the header bar and the footer ----

function renderBar() {
    const bar = document.getElementById('bar');
    const go = (id, title) => h('a', { class: 'navlink caps hide-narrow', href: `#${id}` }, title);
    bar.replaceChildren(...[
        h('a', { class: 'home', href: '#top', 'aria-label': 'Digiwerk' },
            art.named('mark', 2.5, WHITE, 'Digiwerk'), art.named('wordmark', 3, WHITE, 'DIGIWERK')),
        h('div', { class: 'spacer' }),
        go('tour', 'Tour'), go('get', 'Get it'),
        h('a', { class: 'navlink caps', href: 'library.html' }, 'Sample Library'), go('sources', 'Sources'),
        h('a', { class: 'navlink caps hide-narrow', href: GUIDE, target: '_blank', rel: 'noopener' },
            art.canvas(art.Glyph.help, 1.5, GREY), 'Help'),
        h('button', { class: 'navlink caps back', 'aria-expanded': String(st.back),
            onclick: () => { st.back = !st.back; renderBar(); } },
            art.canvas(art.Glyph.back, 1.5, GREY), "Back to Elektron's OS"),
        st.back ? backPop() : null].filter(Boolean));
}

function backPop() {
    return h('div', { class: 'pop', role: 'dialog', 'aria-label': "Back to Elektron's OS" },
        h('div', { class: 'head' }, ink(marker(2)), caps("Back to Elektron's OS")),
        h('p', { text: `Drop Elektron's ${ZIP} in 02, then choose “Send Elektron's OS 1.12” in 03. Or send the ${STOCK} ` +
            'inside the .zip with Transfer.' }),
        h('p', { text: "If the Digitone doesn't start: hold FUNC while you switch it on, press TRIG 4 (OS UPGRADE), " +
            "then send Elektron's .syx with Transfer over a DIN MIDI cable. The startup menu has no USB." }),
        h('a', { class: 'btn', href: `${GUIDE}#if-your-digitone-doesnt-start`, target: '_blank', rel: 'noopener' },
            'Open the guide'));
}

function renderFoot() {
    document.getElementById('foot').replaceChildren(
        h('span', { text: 'Not made or supported by Elektron. Elektron and Digitone are trademarks of Elektron ' +
            'Music Machines.' }),
        h('span', {}, 'Digiwerk · custom firmware for the Digitone II · GPL-2.0-or-later · ',
            h('a', { href: SOURCE, target: '_blank', rel: 'noopener' }, 'Source')));
}

// ---- the start: the start-up animation and the build ----

const NAMED = 120;                          // the start-up animation's frame with everything on it, the build's name too

function hero() {
    const lcd = new Lcd(128, 64, 'The start-up animation: DIGI over WERK, the version line, a wave');
    const frames = screens.boot.frames.map(b => unpack(b));
    let k = 0, timer = 0, seen = true;
    const run = () => {
        clearTimeout(timer);
        if (!seen)
            return;
        lcd.set(frames[k]);
        const last = k === frames.length - 1;
        k = (k + 1) % frames.length;
        timer = setTimeout(run, last ? 1200 : reduce() ? 0 : 40);
    };
    if (reduce())
        lcd.set(frames[NAMED]);
    else {
        new IntersectionObserver(es => { seen = es.some(e => e.isIntersecting); run(); }).observe(lcd.el);
    }
    const [a, b] = record(pack);
    return h('section', { class: 'hero', id: 'top' },
        h('div', { class: 'device hero-device' }, lcd.el,
            h('div', { class: 'caption caps', text: 'Power-on: the start-up animation' })),
        h('div', { class: 'hero-text' },
            h('div', { class: 'kicker caps' }, marker(2, '#ff781f'), 'Custom firmware for the Digitone II'),
            h('h1', { text: `Digiwerk ${screens.version.replace(/\.0$/, '')}` }),
            h('p', { class: 'sub', text: 'New: MULTI plays multi-samples.' }),
            h('p', { class: 'lede' }, 'A piano, a drum kit, a choir: many recordings on one keyboard, as a machine for any synth ' +
                'track. Use an SFZ pack, or build your own in the browser with ', h('a', { href: 'library.html' }, 'Sample Library'), '.'),
            h('p', { class: 'lede', text: 'Also new: a sample library on the +Drive with 1,016 slots for every project, and three ' +
                'new reverbs: a room, a hall and a spring.' }),
            h('p', { class: 'lede' }, h('a', { href: '#usb' }, 'Every track has its own channels over USB'), ': 42 inputs on the computer, ' +
                'class-compliant, no driver.'),
            h('p', { class: 'lede', text: "One build with everything below in it, the one I play every day. It's " +
                "made in your browser from Elektron's own OS 1.12 file, and nothing is uploaded." }),
            h('div', { class: 'buildline' },
                h('span', { class: 'id', text: `${pack.id}.syx` }),
                h('span', { class: 'rec caps' }, h('span', { class: 'grey', text: a }),
                    b ? h('span', { class: b.includes('not yet') ? 'yellow' : '', text: b }) : null)),
            h('div', { class: 'buttons' },
                h('a', { class: 'btn primary', href: '#get' }, 'Get it'),
                h('a', { class: 'btn', href: 'library.html' }, 'Sample Library'),
                h('a', { class: 'btn', href: '#tour' }, "What's in it"))));
}

const reduce = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches;

function index_() {
    return h('nav', { class: 'index', 'aria-label': "What's in it" },
        CHAPTERS.map(c => h('a', { class: `tile${c.star ? ' star' : ''}`, href: `#${c.id}` },
            h('span', { class: 'num', text: c.n }),
            h('span', { class: 'art' }, c.icon ? ink(art.named(c.icon, c.star ? 3 : 2, WHITE))
                : ink(art.canvas(art.Glyph[c.glyph] || art.Glyph.marker, 2, WHITE))),
            h('span', { class: 'name', text: c.short || c.title }),
            h('span', { class: 'one', text: c.one }),
            c.star && c.facts ? h('span', { class: 'facts' }, c.facts.map(t => h('span', { text: t }))) : null)),
        h('a', { class: 'tile cta', href: '#get' }, h('span', { class: 'num', text: 'Get it' }),
            h('span', { class: 'name', text: "Drop Elektron's OS 1.12 file, get the build." }),
            h('span', { class: 'one', text: 'Step by step, in this page.' })));
}

// ---- the tour ----

const DIAGRAMS = {
    xover: { w: 160, h: 56, label: 'The three bands and the two crossovers', make(d) {
        let low = 71, mid = 1500, page = 'LOW';
        return (f, i, s) => {
            const t = s.t || '';
            const page2 = /High/.test(t) && !/Mid\/High/.test(t) ? 'HIGH' : /Mid/.test(t) && !/Low\/Mid/.test(t) ? 'MID'
                : /Low/.test(t) ? 'LOW' : page;
            if (/Low\/Mid/.test(t))
                low = hz(t) ?? low;
            if (/Mid\/High/.test(t))
                mid = hz(t) ?? mid;
            page = /Mid\/High/.test(t) ? 'MID' : page2;
            xover(d, low, mid, page, f && f.k === 'F' ? page : null);
        };
    } },
    char: { w: 128, h: 24, label: 'CHAR: room, hall or spring', make(d) {
        let v = 64;
        return (f, i, s) => {
            const k = /^Character=(ROOM|HALL|SPRING)/.exec(s.t || '');
            if (k)
                v = { ROOM: 0, HALL: 64, SPRING: 127 }[k[1]];
            charLine(d, v);
        };
    } },
    wow: { w: 128, h: 40, label: 'The delay\'s pitch over time, with WOW', live: true, make(d) {
        let v = 0;
        return (f, i, s, t) => {
            if (s && /^Delay Wow=/.test(s.t || ''))
                v = value(s.t);
            else if (s && !/Wow/.test(s.t || ''))
                v = 0;
            wowLine(d, v, t || 0);
        };
    } },
    sprd: { w: 128, h: 40, label: 'The left and right cutoffs around FREQ', make(d) {
        return (f, i, s) => sprdLine(d, /^Stereo Spread=/.test(s.t || '') ? value(s.t) : 0);
    } },
    usb: { w: 176, h: 36, label: "The 42 inputs on the computer", live: true, make(d) {
        return (f, i, s, t) => usbMap(d, Math.floor((t || 0) / 1.1) % 21);
    } },
    onehalf: { w: 128, h: 40, label: 'An LFO in MODE ONE and HALF', live: true, make(d) {
        return (f, i, s, t) => {
            const k = (t || 0) / 3, mode = Math.floor(k) % 2 ? 'HALF' : 'ONE';
            oneHalf(d, mode, Math.min(1, (k % 1) * 1.4));
        };
    } },
    frames: { w: 128, h: 30, label: 'Instructions a frame send takes: Elektron\'s OS and Digiwerk', make(d) {
        return () => frameSend(d);
    } },
};

function diagram(kind) {
    const spec = DIAGRAMS[kind];
    if (!spec)
        return null;
    const bits = new Bits(spec.w, spec.h), lcd = new Lcd(spec.w, spec.h, spec.label), draw = spec.make(bits);
    let last = [null, 0, { t: '' }];
    const update = (f, i, s) => {
        last = [f, i, s];
        draw(f, i, s, performance.now() / 1000);
        lcd.set(bits.b);
    };
    if (spec.live && !reduce()) {
        let seen = false;
        const tickFn = () => {
            if (!seen)
                return;
            draw(...last, performance.now() / 1000);
            lcd.set(bits.b);
            requestAnimationFrame(tickFn);
        };
        new IntersectionObserver(es => {
            const was = seen;
            seen = es.some(e => e.isIntersecting);
            if (seen && !was)
                requestAnimationFrame(tickFn);
        }).observe(lcd.el);
    }
    update(null, 0, { t: '' });
    return { el: h('figure', { class: 'diagram' }, lcd.el, h('figcaption', { class: 'caps', text: spec.label })), update };
}

function knobGrid(c) {
    const cells = {};
    const grid = h('div', { class: 'encoders', 'aria-hidden': 'true' }, 'ABCDEFGH'.split('').map(k => {
        const name = (c.knobs || []).find(x => x[0] === k);
        cells[k] = h('div', { class: `enc${name ? '' : ' empty'}` }, h('i'), h('b', { text: k }),
            h('span', { text: name ? name[1] : '' }));
        return cells[k];
    }));
    return { el: grid, set: k => Object.entries(cells).forEach(([x, e]) => e.classList.toggle('on', x === k)) };
}

function chapter(c) {
    const enc = knobGrid(c), dia = c.diagram ? diagram(c.diagram) : null;
    const say = h('div', { class: 'say' }), count = h('span', { class: 'count' });
    let player = null;
    if (c.frames && c.frames.length) {
        player = new Player(c.frames, screens.screens, {
            key: c.key || 0, label: c.title,
            onFrame: (f, i, s) => {
                enc.set(f.k || null);
                say.textContent = f.say || '';
                count.textContent = `${String(i + 1).padStart(2, '0')}/${String(player ? player.frames.length : 0)
                    .padStart(2, '0')}`;
                if (dia)
                    dia.update(f, i, s);
            },
        });
        player.show(player.i);
    }
    const ctl = (glyph, label, fn) => h('button', { class: 'ctl', 'aria-label': label, title: label, onclick: fn },
        art.canvas(art.Glyph[glyph], 1.5, GREY));
    let playBtn;
    const device = player ? h('div', { class: 'device' },
        h('div', { class: 'screen-row' }, player.lcd.el, enc.el),
        h('div', { class: 'under' },
            c.keys ? keys(c.keys) : null,
            h('div', { class: 'transport' },
                ctl('prev', 'Previous screen', () => { player.paused = true; setPlay(); player.step(-1); }),
                playBtn = ctl(player.paused ? 'play' : 'pause', player.paused ? 'Play' : 'Pause', () => {
                    player.toggle();
                    setPlay();
                }),
                ctl('next', 'Next screen', () => { player.paused = true; setPlay(); player.step(1); }),
                count)),
        say) : null;
    function setPlay() {
        playBtn.replaceChildren(art.canvas(art.Glyph[player.paused ? 'play' : 'pause'], 1.5, GREY));
        playBtn.setAttribute('aria-label', player.paused ? 'Play' : 'Pause');
        player.schedule();
    }
    const knobs = c.knobs && c.knobs.length ? h('div', { class: 'knobs' }, c.knobs.map(k =>
        h('div', { class: 'knob' }, h('span', { class: 'k', text: k[0] }), h('span', { class: 'n', text: k[1] }),
            h('span', { class: 'd', text: k[2] })))) : null;
    const blocks = (c.blocks || []).map(b => h('div', { class: `block${b.steps ? ' steps-block' : ''}` },
        h('h4', { class: 'caps' }, marker(1.5, '#ff781f'), b.title),
        (b.text || []).map(t => h('p', { text: t })),
        b.steps ? h('ol', {}, b.steps.map((s, i) => h('li', {}, h('b', { text: String(i + 1) }), h('span', { text: s }))))
            : null,
        b.keys ? h('p', { class: 'where' }, keys(b.keys)) : null,
        b.link ? h('p', { class: 'where' }, h('a', { href: b.link[1], text: b.link[0] })) : null));
    const text = h('div', { class: 'text' },
        h('div', { class: 'kicker caps' }, h('span', { class: 'num', text: c.n }), c.kicker),
        h('h2', {}, c.icon ? ink(art.named(c.icon, 2, WHITE)) : null, c.title),
        (c.text || []).map(t => h('p', { text: t })),
        c.where ? h('p', { class: 'where' }, caps('Where', 'label'), ' ', c.where) : null,
        knobs, blocks,
        c.notes && c.notes.length ? h('ul', { class: 'notes' }, c.notes.map(n => h('li', { text: n }))) : null,
        c.from ? h('p', { class: 'from' }, caps('From', 'label'), ' ', c.from) : null);
    return h('section', { class: `chapter${c.star ? ' star' : ''}${dia ? ' has-diagram' : ''}`, id: c.id },
        h('div', { class: 'left' }, device, dia ? dia.el : null), text);
}

function tour() {
    return h('section', { class: 'tour', id: 'tour', 'aria-label': 'The tour' },
        h('div', { class: 'section-head' }, h('h2', { class: 'caps' }, ink(marker(2)), "What's in it"),
            h('p', { text: "Every screen here is the Digitone II's own, drawn by this build in an emulator, with the " +
                'keys pressed and the knobs turned as each caption says. The diagrams are ours, to show what the knobs ' +
                'do.' })),
        CHAPTERS.map(chapter));
}

// ---- get it: the four steps and the status line ----

function get() {
    return h('section', { class: 'get', id: 'get', 'aria-label': 'Get it' },
        h('div', { class: 'section-head' }, h('h2', { class: 'caps' }, ink(marker(2)), 'Get it'),
            h('p', { text: "Four steps. Your copy of Elektron's file stays on your computer: the page checks it is " +
                "Elektron's original, makes the build here, and checks the result is exactly the build we " +
                `${checkedWord(pack)} before it offers it.` })),
        h('div', { class: 'steps' }),
        h('section', { id: 'status', 'aria-live': 'polite' }));
}

function renderGet() {
    const p = pack, name = `${p.id}.syx`;
    const step = (num, title, done, dim, ...content) =>
        h('div', { class: `step${dim ? ' dim' : ''}` },
            h('div', { class: 'head' }, h('span', { class: 'num', text: num }), caps(title),
                done ? h('span', { class: 'done' }, tick(2)) : null),
            content);
    const choose = () => document.getElementById('file').click();
    const busy = st.busy || usb.busy, back = usb.s.at === 'done', sent = back && usb.s.sure;
    const drop = st.made
        ? h('div', { class: 'drop ready' },                 // made: ready to send, and to download when the user wants it
            tick(3),
            h('div', { class: 'big', text: st.saved ? `${st.made.name} downloaded` : `${st.made.name} is ready` }),
            h('div', { class: 'small', text: st.saved ? 'Download it again any time.' : `Exactly the build we ${checkedWord(p)}. ` +
                (canSend ? 'Send it in 03, or download it for Elektron Transfer.' : 'Nothing is saved until you download it.') }),
            h('button', { class: `btn${st.saved || canSend ? '' : ' primary'}`, onclick: save }, `Download ${st.made.name}`),
            h('button', { class: 'link', disabled: busy, onclick: choose }, 'or use another file'))
        : h('div', { class: 'drop' },
            ink(art.canvas(art.Glyph.drop, 3, WHITE)),
            h('div', { class: 'big', text: `Drop ${ZIP} here` }),
            h('div', { class: 'small', text: `or the ${STOCK} inside it` }),
            h('button', { class: 'btn', disabled: busy, onclick: choose }, 'Choose file'));
    const list = lines => h('ol', {}, lines.map((s, i) => h('li', {}, h('b', { text: String(i + 1) }), h('span', { text: s }))));
    const transfer = h('a', { class: 'btn', href: TRANSFER_PAGE, target: '_blank', rel: 'noopener' }, 'Get Transfer');
    const samples = h('p', { text: "Samples from dn2mk2, RIFT or Wishes on this Digitone? They stay: since 0.7.1 Digiwerk's " +
        'samples lie beside them, in the library these firmwares share.' });
    const send = canSend ? [
        list(['Back up your projects with Elektron Transfer, then close Transfer.', 'Connect the Digitone over USB and switch it on.',
              'Press the button, then YES on the Digitone when it asks.']),
        h('div', { class: 'buttons' }, h('button', { class: `btn${sent ? '' : ' primary'}`, disabled: !st.made || busy,
            onclick: () => usb.ask(st.made.file) }, 'Send over USB')),
        samples,
        h('div', { class: 'grow' }),
        h('p', {}, h('b', { text: 'Or with Elektron Transfer: ' }), `download ${name} in 02, drag it onto “Drop files here”, answer YES, ` +
            'wait for SUCCESS! REBOOTING.'),
        h('div', { class: 'buttons' }, transfer),
        st.stock ? h('button', { class: 'link back', disabled: busy, onclick: () => usb.ask(st.stock) },
            "Send Elektron's OS 1.12 instead (the way back)") : null,
    ] : [
        list(['Back up your projects with Transfer first.', 'Connect over USB and open Elektron Transfer.',
              `Drag ${name} (in your downloads) onto “Drop files here”.`, 'Answer YES, wait for SUCCESS! REBOOTING.']),
        h('p', { text: 'In Chrome, Edge or Brave on a computer this page can send it over USB, without Transfer.' }),
        samples,
        h('div', { class: 'grow' }),
        h('div', { class: 'buttons' }, transfer),
    ];
    document.querySelector('#get .steps').replaceChildren(
        step('01', "Get Elektron's OS 1.12", st.checked, false,
            h('p', { text: `On Elektron's Digitone II page, download “Digitone II OS 1.12”. It arrives as ` +
                `${ZIP}. There's no need to unzip it.` }),
            h('div', { class: 'grow' }),
            h('div', { class: 'buttons' }, h('a', { class: 'btn', href: ELEKTRON_PAGE, target: '_blank', rel: 'noopener' },
                'Open download page'))),
        step('02', !st.made ? 'Drop it here' : canSend ? "It's ready" : 'Download it', canSend ? !!st.made : st.saved, false, drop),
        step('03', 'Send it to your Digitone', sent, canSend ? !st.made : !st.saved, ...send),
        sendPanel().el,                                     // under the steps; right after 03 where they stand in one column
        step('04', 'Add your sounds', false, !st.saved && !back,
            h('p', { text: 'For the machines MULTI and SAMPLER: once Digiwerk is on the Digitone, the Sample Library page sends your sound ' +
                'files to it over USB and says which knob brings them up. Close Transfer first. It needs Chrome, Edge or Brave on a computer.' }),
            h('div', { class: 'grow' }),
            h('div', { class: 'buttons' }, h('a', { class: 'btn', href: 'library.html' }, 'Open Sample Library'))));
    renderStatus();
}

function renderStatus() {
    const idle = `Drop Elektron's file in 02 to make ${pack.id}.syx.`;
    let icon;
    if (st.busy)
        icon = h('div', { class: 'spin', role: 'img', 'aria-label': 'working' });
    else if (st.failed)
        icon = art.canvas(art.Glyph.bang, 2, '#ff781f', 'refused');
    else if (st.made)
        icon = st.saved ? ink(tick(2)) : ink(art.canvas(art.Glyph.up, 2, WHITE));
    else if (st.line)
        icon = ink(art.canvas(art.Glyph.up, 2, WHITE));
    else
        icon = marker(2, '#595959');
    document.getElementById('status').replaceChildren(
        h('div', { class: 'icon' }, icon),
        h('div', {},
            h('div', { class: `line${st.line ? '' : ' idle'}${st.failed ? ' bad' : ''}`,
                       text: st.line ? st.line.replace('\n', ' ') : idle }),
            st.detail ? h('div', { class: 'detail', text: st.detail }) : null));
}

// ---- sending over USB: the panel under the steps, as Update (osupdate.js) goes on ----

const RECEIVING = { x: 60, w: 62, rows: [48, 49, 50] };             // the inside of the bar on the Digitone's own screen
const SETTLE = 400;                         // ms in which new buttons don't listen: the second half of a double click, or a
                                            // click meant for what stood there a moment ago
let panel = null;

/** the panel, made once: the Digitone's screen as it is now, what is going on, what to do */
function sendPanel() {
    if (panel)
        return panel;
    const lcd = new Lcd(128, 64, "The Digitone's screen"), icon = h('div', { class: 'icon' }), line = h('div', { class: 'line' });
    const more = h('div', { class: 'more' }), buttons = h('div', { class: 'buttons' });
    const detail = h('div', { class: 'detail' }), live = h('div', { class: 'unseen', role: 'status' });
    const caption = h('div', { class: 'caption caps' }), device = h('div', { class: 'device' }, lcd.el, caption);
    const el = h('section', { id: 'send', class: 'send', 'aria-label': 'Sending to the Digitone', tabindex: '-1', hidden: true },
        device, h('div', { class: 'text' }, h('div', { class: 'now' }, icon, line), more, buttons, detail), live);
    panel = { el, lcd, device, caption, icon, line, more, buttons, detail, live, at: null, shown: null, film: 0, labels: '' };
    return panel;
}

const screenOf = name => unpack(screens.screens[`os-update/${name}`].b);

/** what the Digitone's screen shows now (the OS's own screens, from the emulator); once it is back, how it started up */
function showScreen(s) {
    const { lcd } = panel, frames = screens.boot.frames, film = s.at === 'done' && s.sure && s.file.digiwerk;
    clearTimeout(panel.film);
    panel.caption.textContent = film ? 'Its start-up animation' : s.again || s.at === 'leftover' ? 'If it shows this'
        : s.at === 'restarting' ? 'If it stays on this screen' : "The Digitone's screen";
    if (s.at === 'sending') {
        const b = screenOf('receiving'), w = Math.floor(RECEIVING.w * s.sent / s.file.size);
        for (const y of RECEIVING.rows)
            b.fill(1, 128 * y + RECEIVING.x, 128 * y + RECEIVING.x + w);
        lcd.set(b, 'OS UPGRADE, RECEIVING');
    } else if (s.at === 'confirm' || s.at === 'leftover')
        lcd.set(screenOf('asks'), 'UPGRADE OS NOW? CONFIRM Y/N');
    else if (s.at === 'restarting')
        lcd.set(screenOf('success'), 'SUCCESS! REBOOTING');
    else if (film) {
        const play = k => {                                 // once, up to the picture with the build's name
            lcd.set(unpack(frames[k]), `The start-up animation, with the build's name: ${pack.id}`);
            if (k < NAMED)
                panel.film = setTimeout(play, 40, k + 1);
        };
        play(reduce() ? NAMED : 0);
    }
    return ['leftover', 'sending', 'confirm', 'restarting'].includes(s.at) || film;
}

function renderSend(s) {
    const p = sendPanel(), w = words(s), fresh = s.at !== p.at || s.late || s.again;
    p.line.textContent = w.line;
    if (s.at === 'waiting' && !fresh)                       // only the seconds go
        return;
    if (s.at === 'sending' && !fresh) {                     // only the bar moves
        const now = Math.floor(RECEIVING.w * s.sent / s.file.size);
        if (now !== p.shown)
            showScreen(s);
        p.shown = now;
        return;
    }
    const had = p.el.contains(document.activeElement) || document.activeElement === document.body || p.at === 'idle';
    p.icon.replaceChildren(['asking', 'looking', 'waiting', 'sending', 'restarting'].includes(s.at) ? h('div', { class: 'spin' })
        : s.at === 'stopped' ? art.canvas(art.Glyph.bang, 2, '#ff781f') : s.sure ? ink(tick(2)) : marker(2, '#ff781f'));
    p.line.classList.toggle('bad', s.at === 'stopped');
    const trouble = w.late || (s.why && ['kept', 'installed', 'hangs'].includes(s.why.code));
    p.more.replaceChildren(...w.more.map(text => h('p', { text })), ...(trouble ? [h('p', {}, "If it doesn't start: ",
        h('a', { href: `${GUIDE}#if-your-digitone-doesnt-start`, target: '_blank', rel: 'noopener' }, 'the guide'), '.')] : []));
    const leave = text => [text, () => usb.forget()], yes = text => [text, () => usb.yes(), true];
    const buttons = {                                       // [text, what it does, the main one]
        backup: [yes(`Yes, send ${s.file && s.file.name}`), leave('Not yet')],
        leftover: [['Its normal screen is there', () => usb.yes()], leave('Cancel')],       // to be said only when it is so
        ready: s.at === 'ready' && s.unit.os !== '1.12' ? [yes('Send it'), leave('Cancel')] : [],
        sending: [['Stop', e => { e.target.disabled = true; usb.cancel(); }]],
        confirm: [leave('I pressed NO')],
        restarting: [leave('Stop waiting')],
        done: [...(s.file && s.file.digiwerk ? [['Open Sample Library', 'library.html', true]] : []), leave('Close')],
        stopped: [yes('Try again'), leave('Close')],
    }[s.at] || (s.at === 'idle' ? [] : [leave('Cancel')]);
    const labels = buttons.map(b => b[0]).join('|');
    if (labels !== p.labels) {                              // else the one that is there stays, in the middle of a click too
        const since = performance.now(), early = () => performance.now() - since < SETTLE;
        p.labels = labels;
        p.buttons.replaceChildren(...buttons.map(([text, act, main]) => typeof act === 'string'
            ? h('a', { class: 'btn primary', href: act, onclick: e => early() && e.preventDefault() }, text)
            : h('button', { class: `btn${main ? ' primary' : ''}`, onclick: e => early() || act(e) }, text)));
    }
    p.detail.textContent = w.detail || '';
    p.device.hidden = !showScreen(s);
    p.el.classList.toggle('plain', p.device.hidden);
    p.el.hidden = s.at === 'idle';
    p.live.textContent = [w.line, ...w.more].join(' ');
    p.at = s.at;
    p.shown = null;
    renderGet();                                            // the steps' buttons and ticks go with it
    if (s.at === 'idle')
        return;
    if (had && !p.el.contains(document.activeElement))
        p.el.focus({ preventScroll: true });
    p.el.scrollIntoView({ block: 'nearest', behavior: reduce() ? 'instant' : 'smooth' });      // it grows with what it has to say
}

// ---- sources ----

function sources() {
    const link = (text, href) => href ? h('a', { href, target: '_blank', rel: 'noopener', text }) : text;
    const joined = what => !what ? '' : /^['’:]/.test(what) ? what : ` ${what}`;
    return h('section', { class: 'sources', id: 'sources', 'aria-label': 'Sources' },
        h('div', { class: 'section-head' }, h('h2', { class: 'caps' }, ink(marker(2)), 'Where it comes from'),
            h('p', {}, 'What Digiwerk wrote itself, what it took from other projects, and whose findings it built on. ' +
                'The full list, with licences: ', link('CREDITS.md', CREDITS), '.')),
        h('div', { class: 'map' },
            h('div', { class: 'map-head' }, caps('Feature'), caps('Code'), caps('Ideas and findings')),
            SOURCES.map(s => h('div', { class: 'map-row' },
                h('a', { class: 'feat', href: `#${s.id}` }, s.icon ? ink(art.named(s.icon, 1, WHITE)) : h('i'), s.title),
                h('div', { class: 'code' }, s.code.map(([who, what, href]) =>
                    h('span', { class: `tag ${who === 'Digiwerk' ? 'ours' : 'theirs'}` },
                        h('b', {}, link(who, href)), joined(what)))),
                h('div', { class: 'ideas' }, (s.ideas || []).map(([who, what, href]) =>
                    h('span', { class: 'tag idea' }, h('b', {}, link(who, href)), joined(what))))))),
        h('div', { class: 'cols' },
            h('div', {}, h('h4', { class: 'caps' }, marker(1.5, '#ff781f'), 'Inspired by research findings from'),
                h('ul', {}, INSPIRED.map(([who, href, what]) => h('li', {}, h('b', {}, link(who, href)), ` ${what}`)))),
            h('div', {}, h('h4', { class: 'caps' }, marker(1.5, '#ff781f'), 'The tools under it'),
                h('ul', {}, PLATFORM.map(([who, href, what]) => h('li', {}, h('b', {}, link(who, href)), ` ${what}`))))));
}

boot();
