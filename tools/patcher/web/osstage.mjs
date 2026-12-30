// SPDX-License-Identifier: GPL-2.0-or-later
// osstage.mjs - the page with step 03 over USB, to try before it is published:   node tools/patcher/web/osstage.mjs [SITE]
// -> out/patcher/web-usb/: index.html is the page as the site would have it (build.mjs), standin.html the same page with a
// stand-in Digitone in place of the browser's MIDI ports (osfake.js, osdemo.js): it can't reach a real one.
//   SITE   a finished site (out/patcher/web-0.7.0): its Sample Library page instead of the one here, which may be in work
//   python3 -m http.server 8726 --bind 127.0.0.1 --directory out/patcher/web-usb
import { execFileSync } from 'node:child_process';
import { copyFileSync, readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const HERE = dirname(fileURLToPath(import.meta.url)), OUT = join(HERE, '..', '..', '..', 'out', 'patcher', 'web-usb');
execFileSync(process.execPath, [join(HERE, 'build.mjs'), 'usb'], { stdio: 'inherit' });
for (const f of ['osfake.js', 'osdemo.js'])
    copyFileSync(join(HERE, f), join(OUT, f));
const PATCHER = ['index.html', 'style.css', 'app.js', 'art.js', 'lcd.js', 'tour.js', 'dn2patch.js', 'unzip.js', 'osupdate.js'];
const library = process.argv[2] ? readdirSync(process.argv[2]).filter(f => /\.(html|css|js)$/.test(f) && !PATCHER.includes(f)) : [];
for (const f of library)
    copyFileSync(join(process.argv[2], f), join(OUT, f));
const html = readFileSync(join(OUT, 'index.html'), 'utf8'), app = '<script type="module" src="app.js"></script>';
if (!html.includes(app))
    throw new Error(`index.html has no ${app}`);
writeFileSync(join(OUT, 'standin.html'), html.replace('<title>', '<title>STAND-IN ')
    .replace(app, `<script type="module" src="osdemo.js"></script>\n${app}`));
console.log('out/patcher/web-usb/: index.html (a real Digitone) and standin.html (none)' +
            (library.length ? `; the Sample Library page (${library.length} files) from ${process.argv[2]}` : ''));
