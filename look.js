// SPDX-License-Identifier: GPL-2.0-or-later
// look.js - the Sample Library's look: the header's pixel art, the panel that shows what the library is doing (the
// folding sine while no Digitone is connected, the slots lighting up as they are read, a sample drawing itself as it is
// sent, the playhead while it plays), the 64 slots as four pages of sixteen, and the slots' waveforms in the panel's
// pixels. It only draws: library.js tells it what is true.
import { Lcd, Bits } from './lcd.js';
import * as art from './art.js';

const WHITE = '#f2f2f2', GREY = '#8e8e8e';
const reduce = window.matchMedia('(prefers-reduced-motion: reduce)');
const $ = id => document.getElementById(id);

export function header() {
    $('home').replaceChildren(art.named('mark', 2.5, WHITE, 'Digiwerk'), art.named('wordmark', 3, WHITE, 'DIGIWERK'));
    $('help-link').prepend(art.canvas(art.Glyph.help, 1.5, GREY));
    $('kicker').prepend(art.canvas(art.Glyph.marker, 2, '#ff781f'));
}

/** columns [lo, hi] (-127..127) into d, mid row y, half height hh; `upto` columns solid, the rest every third pixel */
function wave(d, cols, y, hh, upto = cols.length) {
    cols.forEach(([lo, hi], c) => {
        const top = Math.round(y - hi / 127 * hh), bot = Math.round(y - lo / 127 * hh);
        if (c < upto)
            d.vline(c, Math.min(top, y), Math.max(bot, y));
        else {
            if (c % 3 === 0) d.set(c, y);
            if (c % 3 === 0) { d.set(c, top); d.set(c, bot); }
        }
    });
}

// the screensaver's idea: a sine whose gain grows and folds back at the edges, while the wave drifts
function foldingSine(d, t) {
    const env = (1 - Math.cos(t / 11 * 2 * Math.PI)) / 2, gain = 1 + 3.2 * env, bias = 0.7 * env * Math.sin(t / 7);
    let last = -1;
    for (let i = 0; i < 256; i++) {
        const v = gain * Math.sin((i - 128) / 128 * Math.PI * 1.5 + t * 0.9) + bias;
        let k = ((v + 1) % 4 + 4) % 4;
        k = (k > 2 ? 4 - k : k) - 1;
        const y = Math.round(32 - 24 * k);
        d.vline(i >> 1, last < 0 ? y : last, y);
        last = y;
    }
}

const secs = s => s < 60 ? `${s.toFixed(s < 10 ? 2 : 1)}S` : `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`;
const two = n => String(n).padStart(2, '0');

export class Panel {
    constructor(host, caption) {
        this.lcd = new Lcd(128, 64, 'The library');
        this.caption = caption;
        host.prepend(this.lcd.el);
        this.s = { mode: 'off' };       // off | read | busy | slot | send | empty
        this.t0 = performance.now();
        this.seen = true;
        this.shown = null;
        new IntersectionObserver(es => { this.seen = es.some(e => e.isIntersecting); if (this.seen) this.tick(); }).observe(this.lcd.el);
        this.tick();
    }

    set(s) {
        const was = this.s;
        this.s = s;
        if (was.mode !== s.mode || was.slot !== s.slot)
            this.t0 = performance.now();
        this.caption.textContent = s.caption || '';
        this.draw();
    }

    tick() {
        clearTimeout(this.timer);
        if (!this.seen) return;
        this.draw();
        if (!reduce.matches && ['off', 'slot', 'busy'].includes(this.s.mode))
            this.timer = setTimeout(() => this.tick(), 40);
        else
            this.timer = setTimeout(() => this.tick(), 200);
    }

    draw() {
        const d = new Bits(128, 64), s = this.s, t = (performance.now() - this.t0) / 1000;
        if (s.mode === 'off')
            foldingSine(d, reduce.matches ? 2.5 : t);
        else if (s.mode === 'read' || s.mode === 'empty') {
            for (let n = 0; n < 64; n++) {
                const x = 8 + (n % 16) * 7, y = 12 + (n >> 4) * 11, on = s.used && s.used.has(n + 1);
                for (let i = 0; i < 5; i++) { d.set(x + i, y); d.set(x + i, y + 7); }
                for (let i = 0; i < 8; i++) { d.set(x, y + i); d.set(x + 4, y + i); }
                if (on || (s.mode === 'read' && n < s.frac * 64))
                    for (let j = 0; j < 8; j++) d.hline(x, x + 4, y + j);
            }
        } else if (s.mode === 'busy') {
            d.text(s.title || 'LOADING', 64, 18, 'center');
            d.hline(14, 113, 30); d.hline(14, 113, 38); d.vline(14, 30, 38); d.vline(113, 30, 38);
            const w = s.frac === null || s.frac === undefined ? 0 : Math.round(96 * s.frac);
            for (let y = 32; y <= 36; y++) d.hline(16, 15 + w, y);
            if (s.foot) d.text(s.foot, 64, 46, 'center');
        } else {                                                // a slot, or a sample on its way into one
            const sending = s.mode === 'send', open = sending ? 1 : Math.min(1, t / 0.45);
            d.text(two(s.slot), 1, 1);
            d.text(s.name || '', 64, 1, 'center');
            d.text(sending ? `${Math.round(100 * s.frac)}%` : s.right || secs(s.seconds), 127, 1, 'right');
            d.hline(0, 127, 8, 2);
            if (s.keys)
                keys(d, s.keys, sending ? Math.round(128 * s.frac) : Math.round(128 * open), s.lit);
            if (s.cols)
                wave(d, s.cols.map(c => c.map(v => v * (reduce.matches ? 1 : open))), 35, 22, sending ? Math.round(128 * s.frac) : 128);
            if (sending)
                d.vline(Math.min(127, Math.round(128 * s.frac)), 12, 58);
            if (s.head !== undefined && s.head !== null) {
                const x = Math.min(127, Math.round(127 * s.head()));
                for (let y = 11; y < 60; y++) { d.set(x - 1, y, 0); d.set(x + 1, y, 0); d.set(x, y); }
            }
        }
        this.lcd.set(d.b, s.caption);
    }
}

/** a multi-sample's keys (drivelib.js, keysOf) as MULTI's page draws its zones: a pixel a key, the velocity layers from the bottom up,
 *  a root as a dotted line; the key that sounds filled */
function keys(d, b, upto, lit) {
    const top = 14, bottom = 57;
    for (let k = 0; k < 128; k++) {
        const n = b[2 * k];
        if (!n || k >= upto) continue;
        for (let i = 0; i <= n; i++) d.set(k, Math.round(bottom - i * (bottom - top) / n));
        if (b[2 * k + 1] & 2 || !k || !b[2 * k - 2]) d.vline(k, top, bottom);
        else if (b[2 * k + 1] & 1) d.vline(k, top, bottom, 3);
        if (k === 127 || !b[2 * k + 2]) d.vline(k, top, bottom);
        if (lit !== undefined && lit !== null && lit === k) d.vline(k, top, bottom);
    }
}

/** a slot's waveform as a strip of the same pixels */
export function strip(cols) {
    const lcd = new Lcd(128, 22, ''), d = new Bits(128, 22);
    if (cols)
        wave(d, cols, 11, 10);
    lcd.bits = d.b;
    lcd.canvas.setAttribute('aria-hidden', 'true');
    lcd.canvas.removeAttribute('role');
    return lcd.el;
}
