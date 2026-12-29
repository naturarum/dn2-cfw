// SPDX-License-Identifier: GPL-2.0-or-later
// dom.js - small helpers of the Sample Library page (drive.js, drivelist.js, multiedit.js).
export const $ = id => document.getElementById(id);
export function h(tag, attrs = {}, ...kids) {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
        if (v === undefined || v === null || v === false) continue;
        if (k === 'text') e.textContent = v;
        else if (k === 'class') e.className = v;
        else if (k.startsWith('on')) e[k] = v;
        else e.setAttribute(k, v === true ? '' : v);
    }
    e.append(...kids.flat().filter(k => k !== null && k !== undefined && k !== false));
    return e;
}
export const setText = (el, t) => { if (el.textContent !== t) el.textContent = t; };
export const num = n => n.toLocaleString('en-GB');
export const many = (n, one, more = `${one}s`) => `${num(n)} ${n === 1 ? one : more}`;
export const list = (a, most = 4) => a.length <= most ? a.length > 1 ? `${a.slice(0, -1).join(', ')} and ${a.at(-1)}` : a.join('') : `${a.slice(0, most).join(', ')} and ${num(a.length - most)} more`;
