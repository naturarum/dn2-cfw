// SPDX-License-Identifier: GPL-2.0-or-later
// multiedit.js - the multi-sample editor of the Sample Library page (dn2-cfw notes/MSM1 section 12): the keys from left to right, soft at the
// bottom and hard at the top, a sound a block; sounds to add below on the left, the chosen one's settings on the right. What a change does to the
// zones is packedit.js's; how sounds are fetched and where a finished one goes is the page's (drive.js, the hooks).
import { $, h, setText, num, many } from './dom.js';
import { List } from './drivelist.js';
import { keyName, pickZone, noteInName } from './msmsfz.js';
import { zoneSpeed } from './packfiles.js';
import * as D from './drivelib.js';

const BLACK = new Set([1, 3, 6, 8, 10]), MAP = 262, KEYS = 66, FOOT = 18, LARGEST = 60;
const clamp = (x, a, b) => Math.max(a, Math.min(b, x));
const INK = { back: '#060606', block: '#8a8a8a', wave: '#6d6d6d', on: '#f2f2f2', onWave: '#c6c6c6', wait: '#4a4a4a', mark: '#ff781f', text: '#060606', key: '#f2f2f2', keyOff: '#5a5a5a', black: '#1d1d1d', tint: '#ffc29a', tintBlack: '#7a3a10' };

// a sound's loudness over its length, 96 steps of 0..1 of its own loudest
const shapes = new WeakMap();
export function shapeOf(pcm) {
    let p = shapes.get(pcm);
    if (p) return p;
    p = new Float32Array(96);
    let most = 1;
    for (let c = 0; c < 96; c++) {
        const a = Math.floor(c * pcm.length / 96), z = Math.max(a + 1, Math.floor((c + 1) * pcm.length / 96)), step = Math.max(1, (z - a) >> 9);
        let m = 0;
        for (let i = a; i < z && i < pcm.length; i += step) m = Math.max(m, Math.abs(pcm[i]));
        p[c] = m;
        most = Math.max(most, m);
    }
    for (let c = 0; c < 96; c++) p[c] /= most;
    shapes.set(pcm, p);
    return p;
}

export class Editor {
    // hooks: { audio() -> AudioContext, note(text, opt), say(text) for screen readers, ask({ title, body, ok }) -> bool, samples(query) -> the library's samples,
    //   outline(number) -> its 256 bytes or undefined, want(numbers), playSample(entry), stop(), fetch(sound, signal, onProgress) -> Int16Array,
    //   read(files) -> { sounds: [{ name, pcm, hz, loop }], problems: [text] }, save({ edit, name, old, changed }) -> bool, ready() -> bool, shown(on) }
    constructor(hooks) {
        this.k = hooks;
        this.on = false;
        this.scroll = $('ed-scroll');
        this.canvas = $('ed-canvas');
        this.tab = 'drive';
        const keys = Array.from({ length: 128 }, (_, k) => k), pick = id => $(id).append(...keys.map(k => h('option', { value: k, text: keyName(k) })));
        for (const id of ['set-lo', 'set-hi', 'set-root']) pick(id);
        this.tray = new List($('tray'), { id: 'tr', label: 'Sounds to add', height: () => 41, open: () => 38, make: i => this.trayRow(i), sig: i => `${i.key}/${i.name}/${i.on}/${i.wait}`,
            acts: items => this.trayActs(items), actsSig: () => `${this.k.playing()}`, enter: i => this.addNext(i), play: i => this.hearItem(i), gone: () => {}, rename: () => {}, up: () => {}, moved: () => {}, seen: n => { if (this.on) this.k.want(n); } });
        this.wire();
    }

    // o: { edit, old (the library's entry it changes, or null), where ('MULTI, MULT 4'), lines: [{ text, bad }], arrange }
    open(o) {
        this.stopSound();
        if (this.ctl) this.ctl.abort();
        Object.assign(this, { on: true, edit: o.edit, old: o.old || null, sel: -1, ghost: null, drag: null, dragged: null, lit: null, saving: false, sending: false, unsaved: false, ctl: new AbortController(), urgent: -1, hearing: null, turns: new Map(), firstName: o.edit.name, first: o.edit.state, trayQuery: '', next: 0 });
        $('ed-name').value = o.edit.name;
        setText($('ed-where'), o.where);
        $('ed-lines').replaceChildren(...(o.lines || []).map(l => h('li', { text: l.text, class: l.bad ? 'bad' : null })));
        $('ed-keep').hidden = !this.old;
        $('tray-find').value = '';
        this.arrange = !!o.arrange;
        this.k.shown(true);
        this.setTab((o.edit.sounds.length && !this.old) || !this.k.samples('').length ? 'here' : 'drive');
        this.fit();
        this.refresh();
        window.scrollTo({ top: 0 });
        (o.edit.zones.length ? $('ed-scroll') : $('ed-name')).focus({ preventScroll: true });
        this.fetchAll();
    }
    close() {
        this.stopSound();
        this.on = false;
        if (this.ctl) this.ctl.abort();
        this.edit = null;
        this.k.shown(false);
    }
    // other keys, sounds or settings than it was opened with; for a new one: anything on the keys at all. unsaved: it was made before and never arrived
    get different() { return this.unsaved || this.edit.state !== this.first; }
    get changed() { return this.on && (this.different || D.cleanName($('ed-name').value).trim() !== this.firstName); }

    // ---- what it shows ----
    refresh() {
        if (!this.on) return;
        const e = this.edit, z = e.zones[this.sel];
        if (!z) this.sel = -1;
        const used = new Set(e.zones.map(x => x.s)), wait = e.missing, far = [...used].map(s => e.sounds[s]).filter(s => s.from >= 0 || s.entry), all = far.reduce((a, s) => a + 2 * s.frames, 0), got = far.reduce((a, s) => a + 2 * s.frames * (s.pcm ? 1 : s.got || 0), 0);
        setText($('ed-say'), `${many(used.size, 'sound')}, ${D.sizeText(e.bytes)}${wait.length ? `. Fetching ${D.sizeText(got)} of ${D.sizeText(all)}` : ''}`);
        $('ed-undo').disabled = !e.past.length;
        $('ed-redo').disabled = !e.ahead.length;
        $('ed-each').hidden = !this.arrange || e.sounds.length < 2;
        $('ed-names').hidden = !this.arrange || e.sounds.length < 2 || !e.sounds.every(s => noteInName(s.name) !== null);
        $('ed-save').disabled = this.saving || !e.zones.length;
        setText($('ed-save'), this.saving ? 'Fetching its sounds' : 'Save');
        setText($('set-h'), z ? e.sounds[z.s].name : e.zones.length ? 'No sound chosen' : 'No sound on the keys yet');
        for (const id of ['set', 'set-buttons']) $(id).hidden = !z;
        $('set-none').hidden = !!z;
        setText($('set-none'), e.zones.length ? 'Click a sound on the keys to hear it and to change it here.' : 'Drag one onto a key, or choose files from this computer.');
        if (z) {
            const v = (id, x) => { if (document.activeElement !== $(id) || $(id).tagName === 'SELECT') $(id).value = String(x); }, me = e.mates(this.sel), sw = (id, on, t) => { $(id).setAttribute('aria-checked', String(on)); setText($(id), t); };
            v('set-lo', z.lo); v('set-hi', z.hi); v('set-root', z.root); v('set-vlo', z.vlo); v('set-vhi', z.vhi); v('set-level', Math.round(z.volume * 10) / 10);
            sw('set-loop', z.loop, z.loop ? 'On' : 'Off');
            sw('set-track', z.track !== 0, z.track === 0 ? 'No' : 'Yes');
            $('set-next').hidden = me.length < 2;
            setText($('set-next'), `${me.indexOf(this.sel) + 1} of ${me.length} ${z.seq ? 'that take turns' : 'chosen by chance'}: next`);
        }
        this.setTray();
        this.paint();
    }
    choose(i, say = true) {
        this.sel = i;
        this.refresh();
        const z = this.edit.zones[i];
        if (z && say) this.k.say(`${this.edit.sounds[z.s].name}, ${z.lo === z.hi ? `key ${keyName(z.lo)}` : `keys ${keyName(z.lo)} to ${keyName(z.hi)}`}, loudness ${z.vlo} to ${z.vhi}`);
        if (z) this.reveal(z);
    }
    did(text) { this.refresh(); if (text) this.k.say(text); this.fetchAll(); }

    // ---- the keys ----
    fit() {             // the keys in use, with some room beside a small kit; outer zones may reach over the whole keyboard, so the roots say how far
        const z = this.edit.zones, W = Math.max(300, this.scroll.clientWidth), least = clamp(Math.floor(W / 22), 12, 36);
        let a = 36, b = 35 + least;
        if (z.length) {
            const roots = z.map(x => x.root);
            a = Math.max(Math.min(...z.map(x => x.lo)), Math.min(24, ...roots));
            b = Math.min(Math.max(...z.map(x => x.hi)), Math.max(107, ...roots));
            if (b - a + 1 < least) { b = Math.min(127, a + least - 1); a = Math.max(0, b - least + 1); }
        }
        this.zoom(W / (b - a + 1), a);
    }
    zoom(kw, first = null) {
        const W = this.scroll.clientWidth || 300, mid = (this.scroll.scrollLeft + W / 2) / (this.kw || 1);
        this.kw = clamp(kw, W / 128, LARGEST);
        $('ed-wide').style.width = `${128 * this.kw}px`;
        this.scroll.scrollLeft = first === null ? mid * this.kw - W / 2 : first * this.kw;
        this.paint();
    }
    reveal(z) {
        const W = this.scroll.clientWidth, a = z.lo * this.kw, b = (z.hi + 1) * this.kw, x = this.scroll.scrollLeft;
        if (b - a > W) { if (b < x + 40 || a > x + W - 40) this.scroll.scrollLeft = a; } else if (a < x) this.scroll.scrollLeft = a - 8; else if (b > x + W) this.scroll.scrollLeft = b - W + 8;
    }
    rect(z) { const x = z.lo * this.kw - this.scroll.scrollLeft; return { l: x, r: x + (z.hi - z.lo + 1) * this.kw, t: MAP * (127 - z.vhi) / 128, b: MAP * (128 - z.vlo) / 128 }; }
    paint() { if (this.painting || !this.on) return; this.painting = true; requestAnimationFrame(() => { this.painting = false; if (this.on) this.drawAll(); }); }
    drawAll() {
        const c = this.canvas, dpr = Math.min(2, window.devicePixelRatio || 1), W = this.scroll.clientWidth, H = MAP + KEYS + FOOT, x = c.getContext('2d'), e = this.edit, kw = this.kw, left = this.scroll.scrollLeft;
        if (!W) return;
        if (c.width !== Math.round(W * dpr) || c.height !== Math.round(H * dpr)) { c.width = Math.round(W * dpr); c.height = Math.round(H * dpr); c.style.width = `${W}px`; c.style.height = `${H}px`; }
        x.setTransform(dpr, 0, 0, dpr, 0, 0);
        x.fillStyle = INK.back;
        x.fillRect(0, 0, W, H);
        const a = Math.floor(left / kw), z = Math.min(127, Math.ceil((left + W) / kw)), used = new Set();
        for (const q of e.zones) for (let k = Math.max(a, q.lo); k <= Math.min(z, q.hi); k++) used.add(k);
        x.fillStyle = '#161616';
        for (let k = a - a % 12; k <= z; k += 12) x.fillRect(Math.round(k * kw - left), 0, 1, MAP);
        const order = e.zones.map((q, i) => i).filter(i => i !== this.sel && e.zones[i].hi >= a && e.zones[i].lo <= z);
        for (const i of order) this.drawZone(x, i, false);
        const s = e.zones[this.sel];
        if (s) this.drawZone(x, this.sel, true);
        if (this.ghost) this.drawGhost(x);
        for (let k = a; k <= z; k++) {
            const l = Math.round(k * kw - left), w = Math.max(1, Math.round((k + 1) * kw - left) - l - (kw > 6 ? 2 : 1)), black = BLACK.has(k % 12), mine = s && s.lo <= k && k <= s.hi;
            x.fillStyle = this.lit === k || (s && s.root === k) ? INK.mark : mine ? (black ? INK.tintBlack : INK.tint) : black ? INK.black : used.has(k) ? INK.key : INK.keyOff;
            x.fillRect(l, MAP + 2, w, (black ? 0.62 : 1) * (KEYS - 2));
        }
        x.font = '700 11.5px -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif';
        x.fillStyle = '#8e8e8e';
        x.textBaseline = 'alphabetic';
        for (let k = a - a % 12; k <= z; k += 12) if (k * kw - left > -10) x.fillText(keyName(k), Math.round(k * kw - left) + 2, H - 4);
    }
    drawZone(x, i, on) {
        const e = this.edit, z = e.zones[i], s = e.sounds[z.s], q = this.rect(z), l = Math.round(q.l) + 1, t = Math.round(q.t) + 1, w = Math.max(1, Math.round(q.r) - l - 1), hh = Math.max(1, Math.round(q.b) - t - 1);
        x.save();
        x.beginPath();
        x.rect(l, t, w, hh);
        x.clip();
        x.fillStyle = s.pcm ? on ? INK.on : INK.block : INK.wait;
        x.fillRect(l, t, w, hh);
        if (s.pcm) {
            const p = shapeOf(s.pcm);
            x.fillStyle = on ? INK.onWave : INK.wave;
            if (w >= 44) for (let c = 0, n = Math.min(96, Math.floor(w / 4)); c < n; c++) { const v = Math.max(...p.slice(Math.floor(c * 96 / n), Math.max(1, Math.floor((c + 1) * 96 / n)))), a = Math.max(1, v * hh * 0.36); x.fillRect(l + c * w / n, t + hh * 0.56 - a, w / n - 1.2, 2 * a); }
            else if (w > 6) for (let c = 0, n = Math.max(4, Math.min(48, Math.floor(hh / 5))); c < n; c++) { const v = Math.max(...p.slice(Math.floor(c * 96 / n), Math.max(1, Math.floor((c + 1) * 96 / n)))), a = v * w * 0.42; x.fillRect(l + w / 2 - a, t + hh - (c + 1) * hh / n, 2 * a, hh / n - 1.2); }
        } else if (s.got) { x.fillStyle = '#6d6d6d'; x.fillRect(l, t, w * s.got, hh); }
        if (z.root >= z.lo && z.root <= z.hi && z.hi > z.lo) { x.fillStyle = on ? 'rgb(255 120 31 / 32%)' : 'rgb(255 120 31 / 42%)'; x.fillRect(Math.round(z.root * this.kw - this.scroll.scrollLeft), t, Math.max(2, Math.round(this.kw)), hh); }
        const more = e.mates(i).length, name = s.name.toUpperCase() + (more > 1 ? `  ×${more}` : '');
        x.fillStyle = s.pcm ? INK.text : '#c8c8c8';
        x.font = '800 12.5px -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif';
        x.textBaseline = 'middle';
        if (w >= 64 && hh > 18) x.fillText(name, Math.max(l, 0) + 9, t + 14);
        else if (w >= 13 && hh > 30) { x.translate(l + w / 2 + 1, t + hh - 8); x.rotate(-Math.PI / 2); x.fillText(name, 0, 0); }
        x.restore();
        if (!on) return;
        x.strokeStyle = INK.mark;
        x.lineWidth = 3;
        x.strokeRect(l - 0.5, t - 0.5 + (t < 3 ? 1 : 0), w + 1, hh + 1 - (t < 3 ? 1 : 0));
        x.fillStyle = INK.mark;
        for (const [px, py] of [[l, t + hh / 2], [l + w, t + hh / 2], [l + w / 2, t + 1], [l + w / 2, t + hh - 1]]) x.fillRect(Math.round(px) - 6, Math.round(py) - 6, 13, 13);
    }
    drawGhost(x) {
        const g = this.ghost, q = this.rect(g), l = q.l + 1.5, t = q.t + 1.5, w = q.r - q.l - 3, hh = q.b - q.t - 3;
        x.fillStyle = 'rgb(255 120 31 / 22%)';
        x.fillRect(l, t, w, hh);
        x.strokeStyle = INK.mark;
        x.lineWidth = 2;
        x.setLineDash([6, 4]);
        x.strokeRect(l, t, w, hh);
        x.setLineDash([]);
    }

    // what is under a pointer -> { area: 'map' | 'keys', key, vel, zone (or -1), edge ('lo', 'hi', 'vlo', 'vhi' or '') }
    hit(e) {
        const b = this.canvas.getBoundingClientRect(), x = e.clientX - b.left, y = e.clientY - b.top, key = clamp(Math.floor((x + this.scroll.scrollLeft) / this.kw), 0, 127);
        if (y >= MAP) return { area: 'keys', key, vel: clamp(Math.round(30 + 97 * (y - MAP) / KEYS), 1, 127), zone: -1, edge: '', x, y };
        const vel = clamp(127 - Math.floor(y / MAP * 128), 0, 127), near = (z, out, most) => {
            const q = this.rect(z), inX = Math.min(most, (q.r - q.l) / 3), inY = Math.min(most, (q.b - q.t) / 3), rows = y > q.t - out && y < q.b + out, cols = x > q.l - out && x < q.r + out;
            if (rows && x > q.l - out && x < q.l + inX) return 'lo';
            if (rows && x < q.r + out && x > q.r - inX) return 'hi';
            if (cols && y > q.t - out && y < q.t + inY) return 'vhi';
            if (cols && y < q.b + out && y > q.b - inY) return 'vlo';
            return '';
        };
        const s = this.edit.zones[this.sel];
        if (s) { const g = near(s, 8, 9); if (g) return { area: 'map', key, vel, zone: this.sel, edge: g, x, y }; }
        let i = this.edit.at(key, vel);
        if (i >= 0 && s && this.edit.mates(i).includes(this.sel)) i = this.sel;             // of those that take turns, the chosen one
        const z = this.edit.zones[i];
        return { area: 'map', key, vel, zone: i, edge: z && (z.hi - z.lo + 1) * this.kw > 40 && i !== this.sel ? near(z, 0, 6) : '', x, y };
    }

    wire() {
        const c = this.canvas, s = this.scroll;
        const CURSOR = { lo: 'ew-resize', hi: 'ew-resize', vlo: 'ns-resize', vhi: 'ns-resize' };
        s.addEventListener('scroll', () => this.paint(), { passive: true });
        s.addEventListener('wheel', e => { if (e.ctrlKey || e.metaKey) { e.preventDefault(); const b = c.getBoundingClientRect(), at = (e.clientX - b.left + s.scrollLeft) / this.kw; this.zoom(this.kw * Math.exp(-e.deltaY / 240)); s.scrollLeft = at * this.kw - (e.clientX - b.left); } }, { passive: false });
        new ResizeObserver(() => { if (this.on) this.zoom(this.kw); }).observe(s);
        c.onpointerdown = e => {
            if (e.button) return;
            const t = this.hit(e);
            s.focus({ preventScroll: true });
            c.setPointerCapture(e.pointerId);
            if (t.area === 'keys') { this.drag = { kind: 'keys', key: t.key }; return this.strike(t.key, t.vel); }
            if (t.zone < 0) { this.drag = null; return this.choose(-1); }
            this.choose(t.zone);
            const z = this.edit.zones[t.zone];
            this.drag = t.edge ? { kind: 'edge', edge: t.edge, kept: false, x: t.x, y: t.y } : { kind: 'zone', x: t.x, y: t.y, key: t.key, vel: t.vel, lo: z.lo, vlo: z.vlo, kept: false, moving: false };
            if (!t.edge) this.strike(t.key, Math.max(1, t.vel), t.zone);
        };
        c.onpointermove = e => {
            const t = this.hit(e), d = this.drag;
            if (!d || !c.hasPointerCapture(e.pointerId)) { c.style.cursor = t.area === 'keys' || t.zone < 0 ? 'default' : CURSOR[t.edge] || 'grab'; return; }
            d.last = e;
            if (d.kind === 'keys') { if (t.key !== d.key) { d.key = t.key; this.strike(t.key, t.vel); } return; }
            this.pull(t);
        };
        const up = () => {
            const d = this.drag;
            this.drag = null;
            clearInterval(this.edging);
            this.edging = 0;
            if (d && d.kind === 'keys') this.letGo();
            else if (d && d.kept) this.did(); else if (d) this.letGo();
        };
        c.onpointerup = up;
        c.onpointercancel = up;
        s.addEventListener('keydown', e => this.key(e));
        $('editor').addEventListener('keydown', e => { if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'z' && !e.target.matches('input')) { e.preventDefault(); this.step(e.shiftKey); } });

        // a sound of the list, or files, onto a key
        const has = e => e.dataTransfer && [...e.dataTransfer.types].includes('Files');
        $('editor').addEventListener('dragstart', e => {
            const r = e.target.closest && e.target.closest('.vl-row'), i = r && this.tray.of(r);
            if (!i) return;
            this.dragged = i;
            this.k.ghost(e, i.name);
            e.dataTransfer.effectAllowed = 'copy';
            e.dataTransfer.setData('text/plain', i.name);
        });
        $('editor').addEventListener('dragend', () => { this.dragged = null; this.setGhost(null); });
        s.addEventListener('dragover', e => {
            if (!this.dragged && !has(e)) return;
            e.preventDefault();
            e.stopPropagation();
            const t = this.hit(e), g = this.edit.spot(t.key, t.area === 'keys' ? 127 : t.vel);
            e.dataTransfer.dropEffect = g ? 'copy' : 'none';
            this.setGhost(g);
            const W = s.clientWidth;
            if (t.x < 30) s.scrollLeft -= 10; else if (t.x > W - 30) s.scrollLeft += 10;
        });
        s.addEventListener('dragleave', () => this.setGhost(null));
        s.addEventListener('drop', e => {
            const files = has(e), i = this.dragged;
            if (!files && !i) return;
            e.preventDefault();
            e.stopPropagation();
            const t = this.hit(e), vel = t.area === 'keys' ? 127 : t.vel;
            this.setGhost(null);
            this.dragged = null;
            document.body.classList.remove('dropping');
            if (files) this.k.dropped(e.dataTransfer).then(f => this.addFiles(f, t.key, vel)); else this.add(i, t.key, vel);
        });

        // the settings
        const set = (what, text) => { if (this.sel >= 0 && this.edit.set(this.sel, what)) this.did(text); else this.refresh(); };
        for (const [id, edge] of [['set-lo', 'lo'], ['set-hi', 'hi'], ['set-vlo', 'vlo'], ['set-vhi', 'vhi']])
            $(id).onchange = () => { const v = Number($(id).value); if (this.sel >= 0 && Number.isFinite(v)) this.edit.stretch(this.sel, edge, v); $(id).blur(); this.did(); };
        $('set-root').onchange = () => set({ root: Number($('set-root').value) });
        $('set-level').onchange = () => { const v = clamp(Number($('set-level').value) || 0, -60, 18); $('set-level').value = v; set({ volume: v }); this.strike(this.middle(), 100, this.sel); };
        $('set-loop').onclick = () => { const z = this.edit.zones[this.sel]; if (z) { set({ loop: !z.loop }); this.strike(this.middle(), 100, this.sel); } };
        $('set-track').onclick = () => { const z = this.edit.zones[this.sel]; if (z) set({ track: z.track === 0 ? 1 : 0 }); };
        $('set-play').onclick = () => { if (this.hearing) return this.stopSound(); const z = this.edit.zones[this.sel]; if (z) this.strike(this.middle(), Math.round((z.vlo + z.vhi) / 2), this.sel, true); };
        $('set-next').onclick = () => { const m = this.edit.mates(this.sel), n = m[(m.indexOf(this.sel) + 1) % m.length], z = this.edit.zones[n]; this.choose(n); this.strike(this.middle(), Math.round((z.vlo + z.vhi) / 2), n); };
        $('set-remove').onclick = () => this.remove();
        $('ed-undo').onclick = () => this.step(false);
        $('ed-redo').onclick = () => this.step(true);
        $('ed-each').onclick = () => { this.edit.arrange(false); this.sel = -1; this.fit(); this.did('One key each'); const out = this.edit.sounds.length - this.edit.zones.length; if (out > 0) this.k.note(`${many(out, 'sound')} found no key: the keys end at ${keyName(127)}. ${out === 1 ? 'It is' : 'They are'} in the list below.`, { bad: true }); };
        $('ed-names').onclick = () => { this.edit.arrange(true); this.sel = -1; this.fit(); this.did('By the notes in the names'); };
        $('ed-in').onclick = () => this.zoom(this.kw * 1.5);
        $('ed-out').onclick = () => this.zoom(this.kw / 1.5);
        $('ed-name').oninput = () => { const i = $('ed-name'), at = i.selectionStart, v = D.cleanName(i.value); if (v !== i.value) { i.value = v; i.setSelectionRange(at, at); } };
        $('ed-name').onkeydown = e => { if (e.key === 'Enter') { e.preventDefault(); $('ed-name').blur(); } };
        $('ed-cancel').onclick = () => this.leave();
        $('ed-save').onclick = () => this.save();
        $('tray-drive').onclick = () => this.setTab('drive');
        $('tray-here').onclick = () => this.setTab('here');
        $('tray-find').oninput = () => { this.trayQuery = $('tray-find').value.trim(); this.setTray(true); };
        $('tray-add').onclick = () => this.k.chooseFiles(f => this.addFiles(f));
        for (const id of ['tray-drop', 'tray']) {
            $(id).addEventListener('dragover', e => { if (has(e)) { e.preventDefault(); e.stopPropagation(); e.dataTransfer.dropEffect = 'copy'; } });
            $(id).addEventListener('drop', e => { if (has(e)) { e.preventDefault(); e.stopPropagation(); document.body.classList.remove('dropping'); this.k.dropped(e.dataTransfer).then(f => this.addFiles(f)); } });
        }
    }
    setGhost(g) { if (JSON.stringify(g) !== JSON.stringify(this.ghost)) { this.ghost = g; this.paint(); } }
    middle() { const z = this.edit.zones[this.sel]; return !z ? 60 : z.root >= z.lo && z.root <= z.hi ? z.root : Math.round((z.lo + z.hi) / 2); }

    // the pointer moved with something in its hand
    pull(t) {
        const d = this.drag, e = this.edit, kw = this.kw, W = this.scroll.clientWidth;
        if (d.kind === 'edge') {
            const x = t.x + this.scroll.scrollLeft, to = { lo: Math.round(x / kw), hi: Math.round(x / kw) - 1, vlo: 128 - Math.round(t.y / MAP * 128), vhi: 127 - Math.round(t.y / MAP * 128) }[d.edge];
            if (Math.abs(t.x - d.x) + Math.abs(t.y - d.y) < 3 && !d.kept) return;
            if (e.stretch(this.sel, d.edge, to, !d.kept)) { d.kept = true; this.hearInfo(); this.paint(); this.refreshSet(); }
        } else {
            if (!d.moving && Math.abs(t.x - d.x) < Math.max(6, kw / 2) && Math.abs(t.y - d.y) < 14) return;
            d.moving = true;
            const z = e.zones[this.sel], whole = z.vlo === 0 && z.vhi === 127, keys = d.lo + (t.key - d.key) - z.lo, vels = whole || Math.abs(t.y - d.y) < 14 ? 0 : d.vlo + (t.vel - d.vel) - z.vlo;
            this.canvas.style.cursor = 'grabbing';
            if (e.shift(this.sel, keys, vels, !d.kept) || (vels && e.shift(this.sel, keys, 0, !d.kept))) { d.kept = true; this.letGo(); this.hearInfo(); this.paint(); this.refreshSet(); }
        }
        const by = t.x < 24 ? -1 : t.x > W - 24 ? 1 : 0;            // at the side of the window it goes on
        if (by && !this.edging) this.edging = setInterval(() => { const x = this.scroll.scrollLeft; this.scroll.scrollLeft += by * Math.max(8, this.kw / 3); if (this.scroll.scrollLeft !== x && this.drag && this.drag.last) this.pull(this.hit(this.drag.last)); }, 60);
        else if (!by && this.edging) { clearInterval(this.edging); this.edging = 0; }
    }
    refreshSet() { const z = this.edit.zones[this.sel]; for (const [id, k] of [['set-lo', 'lo'], ['set-hi', 'hi'], ['set-root', 'root'], ['set-vlo', 'vlo'], ['set-vhi', 'vhi']]) $(id).value = String(z[k]); }
    hearInfo() { const z = this.edit.zones[this.sel]; setText($('ed-hear'), z ? `${this.edit.sounds[z.s].name}: ${z.lo === z.hi ? keyName(z.lo) : `${keyName(z.lo)} to ${keyName(z.hi)}`}, ${z.vlo} to ${z.vhi}` : ''); }

    key(e) {
        if (e.target !== this.scroll) return;
        const zones = this.edit.zones, z = zones[this.sel], cmd = e.metaKey || e.ctrlKey, side = { ArrowLeft: -1, ArrowRight: 1 }[e.key], updown = { ArrowUp: 1, ArrowDown: -1 }[e.key];
        if (cmd && e.key.toLowerCase() !== 'z') return;
        if (cmd) return;                                            // undo: the editor's own
        if (side && z && e.altKey) { if (this.edit.shift(this.sel, side) || this.edit.shift(this.sel, 2 * side)) this.moved(); }
        else if (side && z && e.shiftKey) { if (this.edit.stretch(this.sel, 'hi', z.hi + side)) this.moved(); }
        else if (updown && z && e.altKey) { if (this.edit.shift(this.sel, 0, 4 * updown)) this.moved(); }
        else if (updown && z && e.shiftKey) { if (this.edit.stretch(this.sel, 'vhi', z.vhi + 4 * updown)) this.moved(); }
        else if (side || updown) {
            if (!zones.length) return;
            const order = zones.map((x, i) => i), first = order.reduce((a, b) => (zones[b].lo < zones[a].lo || (zones[b].lo === zones[a].lo && zones[b].vlo < zones[a].vlo) ? b : a));
            if (!z) this.choose(first);
            else {
                const can = order.filter(i => (side ? (side > 0 ? zones[i].lo > z.hi : zones[i].hi < z.lo) : zones[i].lo <= z.hi && z.lo <= zones[i].hi && (updown > 0 ? zones[i].vlo > z.vhi : zones[i].vhi < z.vlo)));
                const far = i => (side ? 1000 * Math.min(Math.abs(zones[i].lo - z.hi), Math.abs(z.lo - zones[i].hi)) + Math.abs(zones[i].vlo - z.vlo) : 1000 * Math.min(Math.abs(zones[i].vlo - z.vhi), Math.abs(z.vlo - zones[i].vhi)) + Math.abs(zones[i].lo - z.lo));
                if (can.length) this.choose(can.reduce((a, b) => (far(b) < far(a) ? b : a)));
            }
            const n = zones[this.sel];
            if (n) this.strike(this.middle(), Math.round((n.vlo + n.vhi) / 2), this.sel);
        } else if (e.key === ' ') $('set-play').click();
        else if ((e.key === 'Delete' || e.key === 'Backspace') && z) this.remove();
        else if (e.key === 'Escape') this.choose(-1);
        else if (e.key === '+' || e.key === '=') this.zoom(this.kw * 1.5);
        else if (e.key === '-') this.zoom(this.kw / 1.5);
        else return;
        e.preventDefault();
        e.stopPropagation();
    }
    moved() { this.did(); this.choose(this.sel); }
    remove() {
        if (this.sel < 0) return;
        const name = this.edit.sounds[this.edit.zones[this.sel].s].name;
        this.stopSound();
        this.edit.remove(this.sel);
        this.sel = -1;
        this.did(`${name} is off the keys`);
    }
    step(redo) { this.stopSound(); if (redo ? this.edit.redo() : this.edit.undo()) { this.sel = -1; this.did(redo ? 'Done again' : 'Undone'); } }

    // ---- to hear ----
    // the zone a key plays (or this one), at its pitch there
    strike(key, vel, only = -1, whole = false) {
        const e = this.edit, i = only >= 0 ? only : pickZone(e.zones, key, vel, this.turns.get(key) || 0, Math.random()), z = e.zones[i];
        this.turns.set(key, (this.turns.get(key) || 0) + 1);
        this.stopSound();
        this.lit = key;
        const s = z && e.sounds[z.s];
        setText($('ed-hear'), s ? `${keyName(key)}, ${vel < 43 ? 'soft' : vel < 86 ? 'medium' : 'hard'}: ${s.name}${key === z.root || !z.track ? '' : `, recorded at ${keyName(z.root)}`}` : `${keyName(key)}: nothing here`);
        this.paint();
        if (!z) return;
        if (!s.pcm) { this.urgent = z.s; this.hearing = { waits: [key, vel, i, whole], s: z.s }; this.fetchAll(); return; }
        const audio = this.k.audio(), n = s.pcm.length, buf = audio.createBuffer(1, n, 48000), ch = buf.getChannelData(0), level = audio.createGain(), node = audio.createBufferSource();
        for (let k = 0; k < n; k++) ch[k] = s.pcm[k] / 32768;
        node.buffer = buf;
        node.playbackRate.value = zoneSpeed(z, key) * s.hz / 48000;
        if (z.loop) { node.loop = true; const l = s.loop || [0, n - 1]; node.loopStart = l[0] / 48000; node.loopEnd = (l[1] + 1) / 48000; }
        level.gain.value = Math.min(1, 10 ** (z.volume / 20));
        node.connect(level).connect(audio.destination);
        node.start();
        const me = this.hearing = { node, loop: z.loop, level, audio };
        node.onended = () => { if (this.hearing === me) this.stopSound(); };
        setText($('set-play'), 'Stop');
        if (whole && z.loop) setTimeout(() => { if (this.hearing === me) this.letGo(); }, 3000);
    }
    // the key is let go: one with a loop fades out, others play on
    letGo() {
        const p = this.hearing;
        if (!p) { this.lit = null; return this.paint(); }
        if (p.loop) { p.level.gain.setTargetAtTime(0, p.audio.currentTime, 0.04); setTimeout(() => { if (this.hearing === p) this.stopSound(); }, 220); }
    }
    stopSound() {
        const p = this.hearing;
        this.hearing = null;
        this.lit = null;
        if (p && p.node) { p.node.onended = null; try { p.node.stop(); } catch (e) { /* ended */ } }
        if (this.k) this.k.stop();
        setText($('set-play'), 'Play');
        this.paint();
    }

    // ---- sounds to add ----
    setTab(tab) {
        this.tab = tab;
        for (const t of ['drive', 'here']) $(`tray-${t}`).setAttribute('aria-selected', String(t === tab));
        $('tray-find').hidden = tab !== 'drive';
        $('tray-drop').hidden = tab !== 'here';
        this.tray.sel.clear();
        this.setTray(true);
    }
    setTray(top = false) {
        const e = this.edit, on = new Map();
        e.zones.forEach(z => { if (!on.has(z.s)) on.set(z.s, keyName(z.lo)); });
        const here = e.sounds.map((s, i) => ({ s, i })).filter(x => x.s.file || !on.has(x.i));
        setText($('tray-n'), here.length ? String(here.length) : '');
        const items = this.tab === 'here' ? here.map(x => ({ key: `x${x.i}`, i: x.i, name: x.s.name, on: on.get(x.i) || '', wait: !x.s.pcm }))
            : this.k.samples(this.trayQuery).map(x => { const i = e.sounds.findIndex(s => s.entry === x.number); return { key: `s${x.number}`, number: x.number, entry: x, name: x.name, on: i >= 0 ? on.get(i) || '' : '', wait: false }; });
        if (top) $('tray').scrollTop = 0;
        this.tray.set(items);
        const none = items.length ? '' : this.tab === 'here' ? '' : this.trayQuery ? 'No sample has this in its name.' : 'There are no samples on the +Drive yet.';
        $('tray-none').hidden = !none;
        setText($('tray-none'), none);
    }
    trayRow(i) {
        const c = h('canvas'), s = i.entry ? null : this.edit.sounds[i.i];
        const el = h('div', { class: 'row pick-row', draggable: 'true', 'aria-label': i.name }, h('span', { class: 'grip', 'aria-hidden': 'true' }, ...Array.from({ length: 6 }, () => h('i'))),
            h('span', { role: 'gridcell' }, h('button', { class: 'vl-wave', type: 'button', tabindex: '-1', 'aria-label': `Play ${i.name}` }, c)), h('span', { class: 'name', role: 'gridcell' }, h('b', { text: i.name, title: i.name })),
            h('span', { class: 's', role: 'gridcell', text: i.on ? `on ${i.on}` : s ? 'not on a key' : D.timeText(i.entry.frames / (i.entry.hz || 48000)) }));
        return { el, draw: () => { if (s) { if (s.pcm) drawShape(c, shapeOf(s.pcm)); } else drawOutline(c, this.k.outline(i.number)); }, number: i.number };
    }
    // the picture of a sample arrived
    drew(number) { if (this.on) for (const r of this.tray.rows(number)) r.draw(); }
    trayActs(items) {
        const one = items[0], b = (text, fn, first) => h('button', { class: `small${first ? ' first' : ''}`, type: 'button', text, onclick: fn });
        if (items.length > 1) return [h('span', { text: `${num(items.length)} chosen` }), b('Put them on the next keys', () => { for (const i of items) this.addNext(i, false); this.did(); }, true)];
        return [b('Put it on the next key', () => this.addNext(one), true), b(this.k.playing() ? 'Stop' : 'Play', () => this.hearItem(one))];
    }
    hearItem(i) {
        if (i.entry) { const was = this.k.playing(); this.stopSound(); if (was !== i.number) this.k.playSample(i.entry); return; }
        const s = this.edit.sounds[i.i], at = this.edit.zones.findIndex(z => z.s === i.i);
        if (at >= 0) { this.choose(at); return this.strike(this.middle(), 100, at); }
        if (s.pcm) this.k.playFrames(s.pcm, s.hz);
    }
    soundOf(i) {            // the sound of a list's row, in the edit
        if (!i.entry) return i.i;
        const at = this.edit.sounds.findIndex(s => s.entry === i.number);
        return at >= 0 ? at : this.edit.addSound({ name: i.name, pcm: null, hz: i.entry.hz || 48000, frames: i.entry.frames, take: i.entry.frames, entry: i.number, id: i.entry.id });
    }
    add(i, key, vel) {
        const s = this.soundOf(i), n = this.edit.place(s, key, vel);
        if (n < 0) return this.k.note('There are too many sounds on this key already.', { bad: true });
        this.urgent = s;
        this.choose(n);
        this.did();
        if (this.edit.sounds[s].pcm) this.strike(this.middle(), 100, n); else this.hearing = { waits: [this.middle(), 100, n], s };
    }
    addNext(i, one = true) {
        const key = this.edit.freeKey(this.next || 36);
        if (key < 0) return this.k.note('Every key has a sound. Drop it on a key to share it.', { bad: true });
        this.next = key;
        if (one) return this.add(i, key, 127);
        this.edit.place(this.soundOf(i), key, 127);
    }
    // files -> [{ file, dir }], from this computer: onto the keys from `key` up, or on the next free ones; the first ones with notes in all their names by these
    async addFiles(files, key = -1, vel = 127) {
        const e = this.edit, r = await this.k.read(files);
        if (this.edit !== e || !this.on) return;
        for (const t of r.problems) this.k.note(t, { bad: true });
        if (!r.sounds.length) return;
        const all = r.sounds.map(s => e.addSound({ ...s, file: true })), byName = !e.zones.length && key < 0 && all.length > 1 && r.sounds.every(s => noteInName(s.name) !== null) && e.sounds.length === all.length;
        this.arrange = this.arrange || !e.zones.length;
        let last = -1, out = 0;
        if (byName) e.arrange(true);
        else if (key >= 0 && all.length === 1) last = e.place(all[0], key, vel);
        else for (const s of all) { const k = e.freeKey(key >= 0 ? key : this.next || 36); if (k < 0) { out++; continue; } last = e.place(s, k, 127); if (key < 0) this.next = k; }
        if (last < 0 && !byName) out = Math.max(out, 1);
        if (out) this.k.note(`${many(out, 'sound')} found no free key. ${out === 1 ? 'It is' : 'They are'} in the list below: drop ${out === 1 ? 'it' : 'them'} on a key.`, { bad: true });
        if (all.length > 1) this.fit();
        this.setTab('here');
        this.sel = all.length === 1 ? last : -1;
        this.did(`${many(all.length, 'sound')} added`);
        if (all.length === 1 && last >= 0) this.strike(this.middle(), 100, last);
    }

    // ---- sounds that are still on the Digitone ----
    async fetchAll() {
        if (this.fetching || !this.on) return;
        this.fetching = true;
        const ctl = this.ctl, e = this.edit;
        try {
            while (this.edit === e && !ctl.signal.aborted && this.k.ready()) {
                const need = e.missing, s = need.includes(this.urgent) ? this.urgent : need[0];
                if (s === undefined) break;
                const x = e.sounds[s];
                try {
                    x.pcm = await this.k.fetch(x, ctl.signal, f => { x.got = f; if (this.edit === e) this.fetched(); });
                } catch (err) {
                    if (ctl.signal.aborted || err.code === 'cancel') return;
                    if (err.code !== 'silent') this.k.note(`${x.name}: ${err.message}`, { bad: true });
                    if (this.saving) { this.saving = false; }
                    break;
                }
                if (this.edit !== e) return;
                this.refresh();
                const w = this.hearing && this.hearing.waits;
                if (w && this.hearing.s === s) { this.hearing = null; if (e.zones[w[2]] && e.zones[w[2]].s === s) this.strike(...w); }
            }
        } finally {
            this.fetching = false;
            if (this.edit === e) this.refresh();
            if (this.edit && this.edit !== e) this.fetchAll();
        }
        if (this.saving && this.edit === e && !e.missing.length) this.finish();
    }
    fetched() { const t = performance.now(); if (t - (this.last || 0) < 120) return; this.last = t; this.refresh(); }

    // ---- done ----
    async leave() {
        if (this.changed && !(await this.k.ask({ title: 'Leave without saving?', ok: 'Leave', body: ['What you changed here is not on the Digitone yet.'] }))) return;
        this.close();
    }
    save() {
        if (this.saving || this.sending) return;
        if (!this.edit.zones.length) return this.k.note('Put a sound on a key first.', { bad: true });
        if (!this.k.ready()) return this.k.note('Connect the Digitone first. What you made stays here.', { bad: true });
        if (!this.edit.missing.length) return this.finish();
        this.saving = true;
        this.refresh();
        this.fetchAll();
    }
    async finish() {
        this.saving = false;
        this.stopSound();
        const e = this.edit, named = () => D.cleanName($('ed-name').value).trim() || 'MULTI', name = named(), was = e.state;
        let ok = false;
        this.sending = true;
        try {
            ok = await this.k.save({ edit: e, name, old: this.old, changed: this.different });
        } catch (x) {
            this.k.note(x.message, { bad: true });
            if (!x.code) console.error(x);
        }
        if (this.edit !== e) return;
        this.sending = false;
        if (ok && e.state === was && named() === name) return this.close();
        if (ok) this.k.note('What you changed in the last moment is not saved yet: press Save once more.', { bad: true });
        this.refresh();
    }
}

// a waveform for a row: from a shape (96 steps) or from the Digitone's outline (256 bytes)
export function drawShape(c, shape) {
    bars(c, shape.length, k => [-shape[k], shape[k]]);
}
export function drawOutline(c, bytes, upto = 1, head = null) {
    if (!bytes) { const x = c.getContext('2d'); x.clearRect(0, 0, c.width, c.height); return; }
    bars(c, 128, k => [(bytes[2 * k] << 24 >> 24) / 127, (bytes[2 * k + 1] << 24 >> 24) / 127], upto, head);
}
function bars(c, n, at, upto = 1, head = null) {
    const dpr = Math.min(3, Math.ceil(window.devicePixelRatio || 1)), W = Math.round(c.clientWidth * dpr), H = Math.round(c.clientHeight * dpr), x = c.getContext('2d');
    if (!W) return;
    if (c.width !== W || c.height !== H) { c.width = W; c.height = H; }
    x.clearRect(0, 0, W, H);
    const step = Math.max(1, Math.ceil(n * dpr / W)), m = Math.floor(n / step), pad = 2 * dpr, w = (W - 2 * pad) / m, mid = H / 2, hh = H / 2 - 2 * dpr;
    for (let k = 0; k < m; k++) {
        let lo = 0, hi = 0;
        for (let q = 0; q < step; q++) { const v = at(k * step + q); lo = Math.min(lo, v[0]); hi = Math.max(hi, v[1]); }
        x.fillStyle = k / m < upto ? '#f2f2f2' : '#5a5a5a';
        const t = Math.round(mid - hi * hh), l = Math.round(pad + k * w);
        x.fillRect(l, t, Math.max(1, Math.round(pad + (k + 1) * w) - l), Math.max(dpr, Math.round(mid - lo * hh) - t));
    }
    if (head !== null) { x.fillStyle = '#ff781f'; x.fillRect(Math.round(pad + head * (W - 2 * pad)) - dpr, 0, 2 * dpr, H); }
}
