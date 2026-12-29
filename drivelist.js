// SPDX-License-Identifier: GPL-2.0-or-later
// drivelist.js - the Sample Library's lists and slot maps (drive.js). A List draws only the rows in view, so that a +Drive with 16,000
// samples scrolls as one with ten; the row chosen last opens and shows what can be done with the selection. A SlotMap shows every
// slot of some banks as a small square: used, free, waiting, in trouble, new.
import { h } from './dom.js';

export class List {
    // box: the element that scrolls. o: { id, label, height(item), open(item) (what the open row has more), make(item) -> { el, foot (where its buttons go,
    // else el), draw() }, sig(item), acts(items) -> [elements], actsSig(), enter(item), play(item, event), gone(items) (Delete), rename(), up(), moved()
    // (the selection changed), seen(numbers) (the samples in view) }
    constructor(box, o) {
        Object.assign(this, { box, o, items: [], y: [0], at: new Map(), sel: new Set(), cursor: '', anchor: '', els: new Map(), typed: '', typedAt: 0 });
        this.inner = h('div', { class: 'vl-in', role: 'rowgroup' });
        box.append(this.inner);
        box.tabIndex = 0;
        box.setAttribute('role', 'grid');
        box.setAttribute('aria-multiselectable', 'true');
        box.setAttribute('aria-label', o.label);
        box.addEventListener('scroll', () => this.render(), { passive: true });
        this.inner.addEventListener('click', e => this.click(e));
        this.inner.addEventListener('dblclick', e => { const i = this.of(e.target); if (i && !e.target.closest('button, input, .vl-acts')) o.enter(i); });
        box.addEventListener('keydown', e => this.key(e));
        new ResizeObserver(() => { this.render(); if (box.clientWidth && box.clientWidth !== this.w) { this.w = box.clientWidth; for (const r of this.els.values()) if (r.draw) r.draw(); } }).observe(box);     // (shown again, or wider: the pictures anew)
    }
    item(key) { return this.items[this.at.get(key)]; }
    chosen() { return this.items.filter(i => this.sel.has(i.key)); }
    of(el) { const r = el && el.closest && el.closest('.vl-row'); return r && this.inner.contains(r) ? this.item(r.dataset.key) : null; }
    set(items) {
        this.items = items;
        this.at = new Map(items.map((i, k) => [i.key, k]));
        this.y = [0];
        for (const i of items) this.y.push(this.y.at(-1) + this.o.height(i));
        const had = this.sel.size;
        for (const k of [...this.sel]) if (!this.at.has(k)) this.sel.delete(k);
        if (!this.at.has(this.cursor)) this.cursor = items.length ? items[0].key : '';
        if (!this.at.has(this.anchor)) this.anchor = this.cursor;
        this.box.setAttribute('aria-rowcount', items.length);
        this.render();
        if (had !== this.sel.size) this.o.moved();
    }
    clear() { if (!this.sel.size) return; this.sel.clear(); this.render(); this.o.moved(); }
    // the row that is open: the one chosen last
    opened() { if (!this.sel.size) return -1; const k = this.at.get(this.sel.has(this.cursor) ? this.cursor : [...this.sel].at(-1)); return k === undefined ? -1 : k; }
    extra(o = this.opened()) { return o < 0 ? 0 : this.o.open(this.items[o]); }
    top(k, o = this.opened()) { return this.y[k] + (o >= 0 && k > o ? this.extra(o) : 0); }
    // the row at a height
    row(y) { let a = 0, z = this.items.length; while (a < z) { const m = (a + z) >> 1; if (this.y[m + 1] <= y) a = m + 1; else z = m; } return a; }

    render() {
        if (!this.box.clientWidth) this.w = 0;             // hidden: nothing can be drawn now
        const o = this.opened(), more = this.extra(o), from = this.box.scrollTop, to = from + this.box.clientHeight, n = this.items.length;
        const a = Math.max(0, this.row(from - more) - 2), z = Math.min(n, this.row(to) + 3);
        this.inner.style.height = `${this.y[n] + more}px`;
        const keep = new Set(), seen = [];
        for (let k = a; k < z; k++) {
            const i = this.items[k], sig = this.o.sig(i);
            keep.add(i.key);
            let r = this.els.get(i.key);
            if (!r || (r.sig !== sig && !r.el.classList.contains('lifted'))) {
                if (r) r.el.remove();
                r = { ...this.o.make(i), sig, item: i };
                r.el.classList.add('vl-row');
                r.el.setAttribute('role', 'row');
                r.el.id = `${this.o.id}-${i.key}`;
                r.el.dataset.key = i.key;
                this.els.set(i.key, r);
                r.fresh = true;
            }
            r.item = i;
            const t = this.top(k, o), on = this.sel.has(i.key), is = k === o, tall = this.o.height(i) + (is ? more : 0);
            if (r.t !== t || r.k !== k) { r.t = t; r.k = k; r.el.style.top = `${t}px`; r.el.setAttribute('aria-rowindex', k + 1); }
            if (r.tall !== tall) { r.tall = tall; r.el.style.height = `${tall}px`; }
            if (r.on !== on) { r.on = on; r.el.classList.toggle('sel', on); r.el.setAttribute('aria-selected', String(on)); }
            if (r.cur !== (i.key === this.cursor)) { r.cur = i.key === this.cursor; r.el.classList.toggle('cur', r.cur); }
            const acts = is ? `${this.sel.size > 1 ? [...this.sel].join() : i.key}/${this.o.actsSig(i)}` : '';
            if ((r.acts || '') !== acts) {
                const had = r.el.querySelector('.vl-acts'), at = had && [...had.children].indexOf(document.activeElement);
                if (had) had.remove();
                r.el.classList.toggle('open', is);
                if (is) {
                    const foot = h('div', { class: 'vl-acts', role: 'gridcell' }, this.o.acts(this.chosen()));
                    (r.foot || r.el).append(foot);
                    if (at !== null && at >= 0) (foot.children[at] || this.box).focus({ preventScroll: true });
                } else if (at !== null && at >= 0) this.box.focus({ preventScroll: true });
                r.acts = acts;
            }
            if (i.number && !i.folder) seen.push(i.number);
        }
        for (const [key, r] of this.els) if (!keep.has(key) && !r.el.classList.contains('lifted')) { r.el.remove(); this.els.delete(key); }
        let at = this.inner.firstChild;             // in the order they show, for screen readers
        for (let k = a; k < z; k++) { const el = this.els.get(this.items[k].key).el; if (el === at) at = at.nextSibling; else this.inner.insertBefore(el, at); }
        for (const key of keep) { const r = this.els.get(key); if (r.fresh) { r.fresh = false; if (r.draw) r.draw(); } }       // once it has a size
        if (this.cursor && keep.has(this.cursor)) this.box.setAttribute('aria-activedescendant', `${this.o.id}-${this.cursor}`); else this.box.removeAttribute('aria-activedescendant');
        this.o.seen(seen);
    }
    // every row in view that shows this sample
    rows(number) { return [...this.els.values()].filter(r => r.item.number === number && !r.item.folder); }
    reveal(key) {
        const k = this.at.get(key);
        if (k === undefined) return;
        const o = this.opened(), t = this.top(k, o), b = t + this.o.height(this.items[k]) + (k === o ? this.extra(o) : 0);
        if (t < this.box.scrollTop) this.box.scrollTop = t; else if (b > this.box.scrollTop + this.box.clientHeight) this.box.scrollTop = b - this.box.clientHeight;
    }
    // a row chosen as lists do it: alone, with the ones between (range), or added and taken away (toggle)
    pick(key, { range = false, toggle = false } = {}) {
        if (!this.at.has(key)) return;
        if (range && this.at.has(this.anchor)) {
            const [a, z] = [this.at.get(this.anchor), this.at.get(key)].sort((x, y) => x - y);
            if (!toggle) this.sel.clear();
            for (let k = a; k <= z; k++) this.sel.add(this.items[k].key);
        } else {
            if (toggle) { if (this.sel.has(key)) this.sel.delete(key); else this.sel.add(key); } else { this.sel.clear(); this.sel.add(key); }
            this.anchor = key;
        }
        this.go(key);
    }
    go(key) { this.cursor = key; this.render(); this.reveal(key); this.render(); this.o.moved(); }
    click(e) {
        const i = this.of(e.target), toggle = e.metaKey || e.ctrlKey;
        if (!i || e.target.closest('.vl-acts, .vl-own')) return;
        if (e.target.closest('.vl-wave') && !toggle && !e.shiftKey) { if (!this.sel.has(i.key)) this.pick(i.key); else this.go(i.key); return this.o.play(i, e); }
        if (e.target.closest('.vl-open') && !toggle && !e.shiftKey) return this.o.enter(i);
        if (this.sel.has(i.key) && this.sel.size === 1 && !toggle && !e.shiftKey) return this.clear();          // once more: closed again
        this.pick(i.key, { range: e.shiftKey, toggle });
    }
    key(e) {
        if (e.target !== this.box || (!this.items.length && e.key !== 'Backspace')) return;
        const cmd = e.metaKey || e.ctrlKey, at = this.at.get(this.cursor) ?? 0, last = this.items.length - 1, page = this.box.clientHeight - 60;
        const to = { ArrowDown: at + 1, ArrowUp: at - 1, Home: 0, End: last, PageDown: Math.max(at + 1, this.row(this.y[at] + page)), PageUp: Math.min(at - 1, this.row(Math.max(0, this.y[at] - page))) }[e.key], i = this.item(this.cursor);
        if (e.key === 'ArrowUp' && (e.altKey || e.metaKey)) this.o.up();
        else if (to !== undefined) this.pick(this.items[Math.max(0, Math.min(last, this.sel.size || !e.key.startsWith('Arrow') ? to : at))].key, { range: e.shiftKey });
        else if (e.key === 'Enter') this.o.enter(i);
        else if (e.key === ' ' && (!this.typed || performance.now() - this.typedAt > 900)) { if (!this.sel.has(this.cursor)) this.pick(this.cursor); this.o.play(i, null); }
        else if (cmd && e.key.toLowerCase() === 'a') { this.items.forEach(x => this.sel.add(x.key)); this.render(); this.o.moved(); }
        else if (e.key === 'Escape' && this.sel.size) this.clear();
        else if (e.key === 'F2') this.o.rename();
        else if (e.key === 'Delete') this.o.gone(this.chosen());
        else if (e.key === 'Backspace') this.o.up();
        else if (e.key.length === 1 && !cmd && !e.altKey) {         // typing goes to the next name that starts so
            this.typed = performance.now() - this.typedAt < 900 ? this.typed + e.key.toUpperCase() : e.key.toUpperCase();
            this.typedAt = performance.now();
            const n = this.items.length, from = this.typed.length > 1 ? at : at + 1;
            for (let k = 0; k < n; k++) { const x = this.items[(from + k) % n]; if ((x.name || '').toUpperCase().startsWith(this.typed)) { this.pick(x.key); break; } }
        } else return;
        e.preventDefault();
        e.stopPropagation();
    }
}

const PAINT = { free: '--map-free', used: '--map-used', wait: '--dim', bad: '--accent', new: '--accent' };
export class SlotMap {
    // slots first .. first + count - 1, cols a row; state(n) -> 'free' | 'used' | 'wait' | 'bad' | 'new'
    constructor(first, count, cols, state) {
        Object.assign(this, { first, count, cols, rows: Math.ceil(count / cols), state, aim: 0, over: 0, sig: '' });
        this.canvas = h('canvas', { class: 'sm', 'aria-hidden': 'true', 'data-map': first });
        this.canvas.map = this;
        new ResizeObserver(() => this.draw(true)).observe(this.canvas);
    }
    draw(always = false) {
        const c = this.canvas, dpr = Math.min(3, Math.ceil(window.devicePixelRatio || 1)), W = Math.round(c.clientWidth * dpr), H = Math.round(c.clientHeight * dpr);
        if (!W) return;
        const states = Array.from({ length: this.count }, (_, i) => this.state(this.first + i)), sig = `${states}/${this.aim}/${this.over}/${W}/${H}`;
        if (sig === this.sig && !always) return;
        this.sig = sig;
        if (c.width !== W || c.height !== H) { c.width = W; c.height = H; }
        const x = c.getContext('2d'), css = getComputedStyle(c), col = {}, gap = dpr;
        for (const [k, v] of Object.entries(PAINT)) col[k] = css.getPropertyValue(v).trim() || '#888';
        x.clearRect(0, 0, W, H);
        states.forEach((s, i) => {
            const a = i % this.cols, b = Math.floor(i / this.cols), l = Math.round(a * W / this.cols), t = Math.round(b * H / this.rows), w = Math.round((a + 1) * W / this.cols) - l - gap, y = Math.round((b + 1) * H / this.rows) - t - gap, n = this.first + i;
            x.fillStyle = n === this.over || n === this.aim ? col.new : col[s];
            x.fillRect(l, t, w, y);
            if (n === this.aim && s === 'free' && w > 4 * dpr) { x.fillStyle = css.getPropertyValue('--panel').trim(); x.fillRect(l + dpr, t + dpr, w - 2 * dpr, y - 2 * dpr); }
        });
    }
    // the slot under a pointer, or 0
    at(e) {
        const b = this.canvas.getBoundingClientRect(), a = Math.floor((e.clientX - b.left) / b.width * this.cols), r = Math.floor((e.clientY - b.top) / b.height * this.rows), i = r * this.cols + a;
        return a >= 0 && a < this.cols && r >= 0 && i >= 0 && i < this.count ? this.first + i : 0;
    }
}
