// SPDX-License-Identifier: GPL-2.0-or-later
// build.mjs - the web patcher as a static site, for Digiwerk's one build (0.4): node tools/patcher/web/build.mjs [NAME]
// -> out/patcher/web/, or out/patcher/web-NAME/ for a draft beside it. The build is release.json's ("build": the one place to change it; `make web` in tools/patcher
// makes its pack, the screens and the site, then runs test.mjs). It stages:
//   index.html, style.css and the scripts (app.js, art.js, lcd.js, tour.js, dn2patch.js, unzip.js, osupdate.js);
//   the Sample Library page of 0.7 (drive.html and its scripts, served as library.html, the address it always had) and 0.6's (library.html and its
//   scripts, as library-0.6.html), which the first one links to for a Digitone that still runs 0.6;
//   identity/*.svg (docs/identity: the mark, the wordmark, the icons the page shows);
//   packs/ID.dn2p (out/patcher/ID/patch.bin, as `make` makes it) and packs/index.json: the pack's fields, read from the
//   pack by dn2patch.js, with the pack's own sha256 (the page refuses a pack that isn't);
//   screens.json: the screens tour.js names and those of an update, from out/patcher/web-screens/screens.json (screens.py), and the start-up
//   animation with the build's name.
// Nothing is written unless the pack parses and rebuilds its tested build from the stock file here (the same core the
// page runs), the screens are for this build's main OS, and every screen tour.js names is there. No Elektron bytes go
// into the site: a pack holds only ours (stockcheck.py), and the screens are the emulator's drawing of the panel.
import { readFileSync, writeFileSync, mkdirSync, rmSync, copyFileSync, existsSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import * as core from './dn2patch.js';
import { CHAPTERS } from './tour.js';

const HERE = dirname(fileURLToPath(import.meta.url)), ROOT = join(HERE, '..', '..', '..');
const DIR = /^[a-z0-9]+$/.test(process.argv[2] || '') ? `web-${process.argv[2]}` : 'web', OUT = join(ROOT, 'out', 'patcher', DIR);
const { build: id, version } = JSON.parse(readFileSync(join(HERE, 'release.json'), 'utf8'));
const FILES = ['index.html', 'style.css', 'app.js', 'art.js', 'lcd.js', 'tour.js', 'dn2patch.js', 'unzip.js', 'osupdate.js',
               'drive.css', 'drive.js', 'drivelib.js', 'drivefast.js', 'drivefake.js', 'drivelist.js', 'dom.js', 'multiedit.js', 'packedit.js', 'packfiles.js', 'msmsfz.js',
               'library.css', 'library.js', 'look.js', 'smplib.js', 'smpimage.js', 'fakeunit.js'];
const PAGES = [['drive.html', 'library.html', [['href="library.html"', 'href="library-0.6.html"'], ['href="drive.html"', 'href="library.html"']]],
               ['library.html', 'library-0.6.html', [['href="drive.html"', 'href="library.html"']]]];        // [the file, its name on the site, its links]
const ART = ['mark', 'wordmark', 'mult', 'smpl', 'odrv', 'cmp3', 'flng', 'mrb', 'wow', 'sprd', 'arp', 'djvu', 'usb'];
const sha = b => createHash('sha256').update(b).digest('hex');
const die = msg => { console.error(`build.mjs: ${msg}; nothing written`); process.exit(1); };

// the pack
const stockPath = join(ROOT, 'elektron-firmware', 'Digitone_II_OS1_12.syx');
const stock = existsSync(stockPath) ? new Uint8Array(readFileSync(stockPath)) : null;
const f = join(ROOT, 'out', 'patcher', id, 'patch.bin');
if (!existsSync(f))
    die(`no ${f} (run make web in tools/patcher)`);
const blob = new Uint8Array(readFileSync(f)), i = core.info(blob);
if (!i || i.id !== id)
    die(`${id}: the pack doesn't parse`);
if (stock) {
    const r = core.run(blob, stock);
    if (r.status !== core.OK)
        die(`${id}: ${r.msg.split('\n')[0]}`);
}
const pack = { id, title: i.title, description: i.description, record: i.record, tested_on_unit: i.tested_on_unit,
               effects: i.effects ? i.effects.split(' ') : [], base: i.base ? i.base.split(' ') : [],
               build_sha256: i.build_sha256, stock_sha256: i.stock_sha256, pack_sha256: sha(blob),
               pack_bytes: blob.length, dsp_code_bytes: i.dsp_code_bytes };

// the screens
const sp = join(ROOT, 'out', 'patcher', 'web-screens', 'screens.json');
if (!existsSync(sp))
    die(`no ${sp} (python3 tools/patcher/web/screens.py)`);
const all = JSON.parse(readFileSync(sp, 'utf8'));
const main = join(ROOT, 'out', id, `${id}.main.bin`);
if (all.build !== id || all.version !== version || !existsSync(main) || sha(readFileSync(main)) !== all.main_sha256)
    die(`the screens are for ${all.build} ${all.version}, not ${id} ${version}'s main OS (run screens.py again)`);
const named = [...new Set([...CHAPTERS.flatMap(c => (c.frames || []).map(fr => fr.s)), ...['receiving', 'asks', 'success'].map(n => `os-update/${n}`)])];
const missing = named.filter(n => !all.screens[n]);
if (missing.length)
    die(`the page names screens screens.json doesn't have: ${missing.join(', ')}`);
const screens = { build: id, version, source: all.source, main_sha256: all.main_sha256,
                  screens: Object.fromEntries(named.map(n => [n, all.screens[n]])), boot: all.boot };

// the pages under their names on the site
const pages = PAGES.map(([file, name, links]) => {
    let html = readFileSync(join(HERE, file), 'utf8');
    for (const [a, b] of links) {
        if (!html.includes(a))
            die(`${file} has no ${a}`);
        html = html.replaceAll(a, b);
    }
    return [file, name, html];
});

rmSync(OUT, { recursive: true, force: true });
mkdirSync(join(OUT, 'packs'), { recursive: true });
mkdirSync(join(OUT, 'identity'), { recursive: true });
for (const file of FILES)
    copyFileSync(join(HERE, file), join(OUT, file));
for (const [file, name, html] of pages)
    writeFileSync(join(OUT, name), html);
for (const a of ART)
    copyFileSync(join(ROOT, 'docs', 'identity', `${a}.svg`), join(OUT, 'identity', `${a}.svg`));
writeFileSync(join(OUT, 'packs', `${id}.dn2p`), blob);
writeFileSync(join(OUT, 'packs', 'index.json'), JSON.stringify({ packs: [pack] }, null, 1) + '\n');
writeFileSync(join(OUT, 'screens.json'), JSON.stringify(screens));
writeFileSync(join(OUT, '.nojekyll'), '');          // GitHub Pages: serve the files as they are
console.log(`out/patcher/${DIR}: ${id} (${(blob.length / 1e6).toFixed(1)} MB${stock ? ', rebuilt here' : ''}), ` +
            `${named.length} screens from ${all.source} and ${all.boot.frames.length} start-up frames, ` +
            `${FILES.length + pages.length} files, ${ART.length} pictures`);
