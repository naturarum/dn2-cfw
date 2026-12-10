// SPDX-License-Identifier: GPL-2.0-or-later
// lcd.js - the Digitone's panel on the page: a 1-bit bitmap (128 x 64 for the panel, any size for a diagram) drawn
// as an OLED, each pixel a lit or unlit square on whole device pixels; a player that steps through screens (the
// emulator's, screens.json) with a caption and the knob being turned; and the tour's diagrams, drawn in the same
// pixels with a small 3 x 5 font. Nothing here is the Digitone's own drawing but the screens themselves.

const ON = '#f2f2f2', UNLIT = '#171717', BEZEL = '#060606';

/** base64 of rows of bits (the left pixel the high bit) -> one byte a pixel */
export function unpack(b64, w = 128, h = 64) {
    const raw = atob(b64), out = new Uint8Array(w * h);
    for (let i = 0; i < out.length; i++)
        out[i] = raw.charCodeAt(i >> 3) >> (7 - (i & 7)) & 1;
    return out;
}

/** an OLED of w x h pixels that fills its box's width, at a whole number of device pixels a pixel */
export class Lcd {
    constructor(w = 128, h = 64, label = '') {
        this.w = w;
        this.h = h;
        this.bits = new Uint8Array(w * h);
        this.el = document.createElement('div');
        this.el.className = 'lcd';
        this.canvas = document.createElement('canvas');
        this.canvas.setAttribute('role', 'img');
        if (label)
            this.canvas.setAttribute('aria-label', label);
        this.el.append(this.canvas);
        this.el.style.aspectRatio = `${w} / ${h}`;
        new ResizeObserver(() => this.paint()).observe(this.el);
    }

    set(bits, label) {
        this.bits = bits;
        if (label !== undefined)
            this.canvas.setAttribute('aria-label', label);
        this.paint();
    }

    paint() {
        const cs = getComputedStyle(this.el), dpr = window.devicePixelRatio || 1;
        const box = this.el.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
        if (!(box > 0))
            return;
        // the panel fills the box: each pixel spans round(x * cell) to round((x + 1) * cell) device pixels, less a
        // one-pixel gap once a pixel is four or more wide, so the pixels stay crisp at any size
        const c = this.canvas, W = Math.floor(box * dpr), cell = W / this.w, H = Math.round(cell * this.h);
        const gap = cell >= 4 ? 1 : 0;
        if (c.width !== W || c.height !== H) {
            c.width = W;
            c.height = H;
            c.style.width = `${W / dpr}px`;
            c.style.height = `${H / dpr}px`;
            this.xs = Array.from({ length: this.w + 1 }, (_, i) => Math.round(i * cell));
            this.ys = Array.from({ length: this.h + 1 }, (_, i) => Math.round(i * cell));
        }
        const x = c.getContext('2d'), xs = this.xs, ys = this.ys, b = this.bits;
        x.fillStyle = BEZEL;
        x.fillRect(0, 0, W, H);
        for (const lit of [0, 1]) {
            x.fillStyle = lit ? ON : UNLIT;
            for (let y = 0, i = 0; y < this.h; y++)
                for (let xx = 0; xx < this.w; xx++, i++)
                    if (b[i] === lit)
                        x.fillRect(xs[xx], ys[y], xs[xx + 1] - xs[xx] - gap, ys[y + 1] - ys[y] - gap);
        }
    }
}

// ---- a 1-bit drawing surface and the diagrams' 3 x 5 font ----

// rows of three, top first, '#' lit
const FONT = {
    A: '.#. #.# ### #.# #.#', B: '##. #.# ##. #.# ##.', C: '.## #.. #.. #.. .##', D: '##. #.# #.# #.# ##.',
    E: '### #.. ##. #.. ###', F: '### #.. ##. #.. #..', G: '.## #.. #.# #.# .##', H: '#.# #.# ### #.# #.#',
    I: '### .#. .#. .#. ###', J: '..# ..# ..# #.# .#.', K: '#.# #.# ##. #.# #.#', L: '#.. #.. #.. #.. ###',
    M: '#.# ### ### #.# #.#', N: '##. #.# #.# #.# #.#', O: '.#. #.# #.# #.# .#.', P: '##. #.# ##. #.. #..',
    Q: '.#. #.# #.# ##. .##', R: '##. #.# ##. #.# #.#', S: '.## #.. .#. ..# ##.', T: '### .#. .#. .#. .#.',
    U: '#.# #.# #.# #.# ###', V: '#.# #.# #.# #.# .#.', W: '#.# #.# ### ### #.#', X: '#.# #.# .#. #.# #.#',
    Y: '#.# #.# .#. .#. .#.', Z: '### ..# .#. #.. ###', '0': '### #.# #.# #.# ###', '1': '.#. ##. .#. .#. ###',
    '2': '##. ..# .#. #.. ###', '3': '##. ..# .#. ..# ##.', '4': '#.# #.# ### ..# ..#', '5': '### #.. ##. ..# ##.',
    '6': '.## #.. ### #.# ###', '7': '### ..# .#. .#. .#.', '8': '### #.# ### #.# ###', '9': '### #.# ### ..# ##.',
    '.': '... ... ... ... .#.', '%': '#.# ..# .#. #.. #.#', '/': '..# ..# .#. #.. #..', '-': '... ... ### ... ...',
    '+': '... .#. ### .#. ...', ':': '... .#. ... .#. ...', ' ': '... ... ... ... ...', '<': '..# .#. #.. .#. ..#',
    '>': '#.. .#. ..# .#. #..',
};
for (const k of Object.keys(FONT))
    FONT[k] = FONT[k].replace(/ /g, '');

export class Bits {
    constructor(w, h) {
        this.w = w;
        this.h = h;
        this.b = new Uint8Array(w * h);
    }

    clear() { this.b.fill(0); return this; }

    set(x, y, v = 1) {
        x = Math.round(x);
        y = Math.round(y);
        if (x >= 0 && y >= 0 && x < this.w && y < this.h)
            this.b[y * this.w + x] = v;
    }

    hline(x0, x1, y, step = 1) { for (let x = Math.round(x0); x <= Math.round(x1); x += step) this.set(x, y); }

    vline(x, y0, y1, step = 1) {
        for (let y = Math.round(Math.min(y0, y1)); y <= Math.round(Math.max(y0, y1)); y += step) this.set(x, y);
    }

    rect(x0, y0, x1, y1, fill = false) {
        for (let y = y0; y <= y1; y++)
            for (let x = x0; x <= x1; x++)
                if (fill || y === y0 || y === y1 || x === x0 || x === x1)
                    this.set(x, y);
    }

    /** a dither inside a box: 'solid', 'half' (checker), 'dots' (one in four) */
    fill(x0, y0, x1, y1, how) {
        for (let y = Math.round(y0); y <= Math.round(y1); y++)
            for (let x = Math.round(x0); x <= Math.round(x1); x++)
                if (how === 'solid' || (how === 'half' && (x + y) % 2 === 0) || (how === 'dots' && x % 2 === 0 && y % 2 === 0))
                    this.set(x, y);
    }

    /** a curve through y(x) for every column, the columns joined */
    plot(x0, x1, f) {
        let prev = null;
        for (let x = x0; x <= x1; x++) {
            const y = Math.round(f(x));
            if (prev !== null)
                this.vline(x, prev + Math.sign(y - prev) * (prev === y ? 0 : 1), y);
            this.set(x, y);
            prev = y;
        }
    }

    text(s, x, y, align = 'left') {
        s = String(s).toUpperCase();
        const width = s.length * 4 - 1;
        if (align === 'center')
            x -= Math.floor(width / 2);
        else if (align === 'right')
            x -= width;
        for (const ch of s) {
            const g = FONT[ch] || FONT[' '];
            for (let i = 0; i < 15; i++)
                if (g[i] === '#')
                    this.set(x + i % 3, y + Math.floor(i / 3));
            x += 4;
        }
    }
}

// ---- the player: screens in turn, with a caption and the knob that turns ----

const reduce = window.matchMedia('(prefers-reduced-motion: reduce)');

/** frames: [{ s: 'run/name', ms, k: 'F', say: 'caption' }]; screens: screens.json's; onFrame(frame, i) */
export class Player {
    constructor(frames, screens, { onFrame = null, key = 0, label = '' } = {}) {
        this.frames = frames.filter(f => screens[f.s]);
        this.screens = screens;
        this.onFrame = onFrame;
        this.key = Math.min(key, this.frames.length - 1);
        this.i = this.key;
        this.lcd = new Lcd(128, 64, label);
        this.timer = 0;
        this.seen = false;
        this.paused = reduce.matches;
        this.cache = new Map();
        this.show(this.i);
        new IntersectionObserver(es => {
            this.seen = es.some(e => e.isIntersecting);
            this.schedule();
        }, { threshold: 0.35 }).observe(this.lcd.el);
    }

    bits(name) {
        if (!this.cache.has(name))
            this.cache.set(name, unpack(this.screens[name].b));
        return this.cache.get(name);
    }

    show(i) {
        const f = this.frames[i];
        if (!f)
            return;
        this.i = i;
        this.lcd.set(this.bits(f.s), f.say || this.screens[f.s].t || '');
        if (this.onFrame)
            this.onFrame(f, i, this.screens[f.s]);
    }

    step(d) {
        this.show((this.i + d + this.frames.length) % this.frames.length);
    }

    schedule() {
        clearTimeout(this.timer);
        if (!this.seen || this.paused || this.frames.length < 2)
            return;
        this.timer = setTimeout(() => {
            this.step(1);
            this.schedule();
        }, this.frames[this.i].ms || 600);
    }

    toggle() {
        this.paused = !this.paused;
        this.schedule();
        return this.paused;
    }
}

// ---- the diagrams ----

/** "Low/Mid X-Over=305Hz" -> 305, "1.5k" -> 1500 */
export function hz(text) {
    const m = /=([\d.]+)(k|Hz)/.exec(text || '');
    return m ? parseFloat(m[1]) * (m[2] === 'k' ? 1000 : 1) : null;
}

/** "Character=65" -> 65 */
export function value(text) {
    const m = /=(-?\d+)\s*$/.exec(text || '');
    return m ? parseInt(m[1], 10) : null;
}

/** the 3-band compressor's split: the bands on a log axis, 20 Hz to 20 kHz, the two crossovers, the page's band lit */
export function xover(d, lowMid, midHigh, page, moving) {
    const x0 = 6, x1 = d.w - 7, top = 9, bot = d.h - 12;
    const X = f => x0 + (x1 - x0) * Math.log(f / 20) / Math.log(1000);
    d.clear();
    const bands = [['LOW', 20, lowMid], ['MID', lowMid, midHigh], ['HIGH', midHigh, 20000]];
    bands.forEach(([name, a, b]) => {
        const xa = X(a), xb = X(b), lit = page === name;
        d.fill(xa + 1, top + 8, xb - 1, bot - 1, lit ? 'half' : 'dots');
        if (xb - xa > 14)
            d.text(name, (xa + xb) / 2, top, 'center');
    });
    d.hline(x0, x1, bot);
    for (const f of [20, 100, 1000, 10000, 20000])
        d.vline(X(f), bot, bot + 2);
    d.text('20', X(20), bot + 4, 'left');
    d.text('100', X(100), bot + 4, 'center');
    d.text('1K', X(1000), bot + 4, 'center');
    d.text('10K', X(10000), bot + 4, 'center');
    for (const [f, who] of [[lowMid, 'LOW'], [midHigh, 'MID']]) {
        const x = X(f), on = moving === who;
        d.vline(x, top + 6, bot, on ? 1 : 2);
        d.vline(x + 1, top + 6, bot, on ? 1 : 99);
        d.rect(x - 2, top + 5, x + 3, top + 7, true);
    }
}

/** MRB's CHAR: room (0), hall (64), spring (127); the knob's place on the line (no number: the screen shows it,
    and the header text a screen comes with can lag it by a step) */
export function charLine(d, v) {
    d.clear();
    const x0 = 8, x1 = d.w - 9, y = 14, X = k => x0 + (x1 - x0) * k / 127;
    d.hline(x0, x1, y);
    for (const [k, name, al] of [[0, 'ROOM', 'left'], [64, 'HALL', 'center'], [127, 'SPRING', 'right']]) {
        d.vline(X(k), y - 3, y + 3);
        d.text(name, al === 'left' ? X(k) - 1 : al === 'right' ? X(k) + 1 : X(k), y + 6, al);
    }
    if (v !== null) {
        const x = X(v);
        d.rect(x - 2, y - 7, x + 2, y - 3, true);
        d.vline(x, y - 3, y);
    }
}

/** WOW: the delay's pitch over time, its depth growing with the knob as the mod's law, (WOW / 127)^2 */
export function wowLine(d, v, t) {
    d.clear();
    const mid = Math.round(d.h / 2) - 2, amp = (d.h / 2 - 6) * Math.pow(Math.max(0, v || 0) / 127, 2);
    d.hline(0, d.w - 1, mid, 3);
    d.plot(0, d.w - 1, x => {
        const s = t + x / 40;                       // 0.55 Hz and 0.45 x 0.13 Hz, as the mod's wave
        const w = (Math.sin(2 * Math.PI * 0.55 * s) + 0.45 * Math.sin(2 * Math.PI * 0.13 * s + 1)) / 1.45;
        return mid - amp * w;
    });
    d.text('PITCH', 1, 1);
    d.text(v ? 'WOW' : 'WOW 0: OFF', d.w - 2, d.h - 6, 'right');
}

/** the stereo filter: one cutoff, split into the left one up and the right one down by SPRD / 2 knob steps */
export function sprdLine(d, v) {
    d.clear();
    const x0 = 4, x1 = d.w - 5, top = 8, bot = d.h - 9, freq = 64, half = (v || 0) / 2;
    const X = k => x0 + (x1 - x0) * k / 127;
    const lp = (cut, x) => {                         // a resonant low-pass's outline, in knob steps
        const k = (x - x0) / (x1 - x0) * 127, dk = k - cut;
        const g = dk < 0 ? 0 : -dk * 0.9;
        const peak = 7 * Math.exp(-Math.pow(dk / 4, 2));
        return Math.min(bot, Math.max(top, top + 10 - peak - g));
    };
    const L = Math.min(127, freq + half), R = Math.max(0, freq - half);
    d.plot(x0, x1, x => lp(L, x));
    d.plot(x0, x1, x => lp(R, x));
    d.hline(x0, x1, bot);
    d.vline(X(freq), bot - 2, bot + 2);
    d.text('FREQ', X(freq), bot + 3, 'center');
    if (half >= 3) {
        d.text('R', X(R), top - 7, 'center');
        d.text('L', X(L), top - 7, 'center');
    } else
        d.text('L R', X(freq), top - 7, 'center');
}

/** multitrack USB audio's 42 inputs: tracks 1-16 as pairs, the main mix, the three FX returns, the inputs */
export function usbMap(d, lit) {
    d.clear();
    const groups = [];
    for (let t = 1; t <= 16; t++)
        groups.push({ ch: [2 * t - 1, 2 * t], label: String(t) });
    groups.push({ ch: [33, 34], label: 'MAIN' }, { ch: [35, 36], label: 'DEL' }, { ch: [37, 38], label: 'REV' },
                { ch: [39, 40], label: 'CHO' }, { ch: [41, 42], label: 'IN' });
    const cw = 4, x0 = Math.floor((d.w - 42 * cw) / 2), y0 = 10, h = 14;
    groups.forEach((g, i) => {
        const xa = x0 + (g.ch[0] - 1) * cw, xb = x0 + g.ch[1] * cw - 2, on = i === lit;
        d.rect(xa, y0, xb, y0 + h, on);
        if (!on)
            d.fill(xa + 2, y0 + 2, xb - 2, y0 + h - 2, i >= 16 ? 'half' : 'dots');
    });
    const g = groups[lit];
    if (g) {
        d.text(`${g.ch[0]}-${g.ch[1]}`, x0 + (g.ch[0] - 1) * cw + cw - 1, 2, 'center');
        d.text(lit < 16 ? `TRACK ${g.label}` : g.label === 'MAIN' ? 'MAIN MIX' : g.label === 'IN' ? 'AUDIO IN'
            : `${g.label} RETURN`, d.w / 2, y0 + h + 5, 'center');
    }
}

/** an LFO in MODE ONE or HALF: one cycle (or half) from SPH, then held; stock 1.12 cut short (dotted) */
export function oneHalf(d, mode, t) {
    d.clear();
    const x0 = 2, x1 = d.w - 3, mid = Math.round(d.h / 2) + 1, a = d.h / 2 - 7;
    const len = (x1 - x0) * 0.62 * (mode === 'HALF' ? 0.5 : 1), drawn = Math.min(x1 - x0, t * (x1 - x0));
    d.hline(x0, x1, mid, 4);
    let last = mid;
    d.plot(x0, x0 + drawn, x => {
        const p = Math.min(1, (x - x0) / len) * (mode === 'HALF' ? 0.5 : 1);
        last = mid - a * Math.sin(2 * Math.PI * p);
        return last;
    });
    d.vline(x0, mid - a - 2, mid + a + 2, 2);
    d.text(`MODE ${mode}`, d.w - 2, 1, 'right');
    d.text('TRIG', x0 + 2, d.h - 5);
}

/** the stability pack's faster frame send: instructions a full frame takes on the main processor (notes/CS02) */
export function frameSend(d) {
    d.clear();
    const rows = [['OS 1.12', 9412], ['DIGIWERK', 3377]], max = 9412, x0 = 2, x1 = d.w - 3;
    rows.forEach(([name, n], i) => {
        const y = 2 + i * 14, w = Math.round((x1 - x0) * n / max);
        d.text(name, x0, y);
        d.text(String(n), x1, y, 'right');
        d.fill(x0, y + 7, x0 + w, y + 10, i ? 'solid' : 'half');
    });
}
