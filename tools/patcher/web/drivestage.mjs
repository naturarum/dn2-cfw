// SPDX-License-Identifier: GPL-2.0-or-later
// drivestage.mjs - the Sample Library page of 0.7 (dn2-cfw notes/SMP16, notes/MSM1 section 11) staged as a folder a static server can serve, beside the 0.6
// site and without touching it:   node tools/patcher/web/drivestage.mjs
// -> out/patcher/web-ms02/ (index.html is the page; library.html, which it links to for a Digitone with 0.6, is 0.6's; identity/*.svg from
// docs/identity). build.mjs takes the new page in when 0.7 is released. out/patcher/web-sm12/ is the page before multi-samples (SM12, DW08, RV06).
import { mkdirSync, rmSync, copyFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const HERE = dirname(fileURLToPath(import.meta.url)), ROOT = join(HERE, '..', '..', '..');
const OUT = join(ROOT, 'out', 'patcher', 'web-ms02');
const FILES = ['drive.html', 'drive.css', 'drive.js', 'drivelib.js', 'drivefast.js', 'drivefake.js', 'packfiles.js', 'msmsfz.js', 'dom.js', 'drivelist.js', 'packedit.js', 'multiedit.js', 'style.css', 'library.html', 'library.css', 'library.js',
               'look.js', 'lcd.js', 'art.js', 'smplib.js', 'smpimage.js', 'fakeunit.js'];
rmSync(OUT, { recursive: true, force: true });
mkdirSync(join(OUT, 'identity'), { recursive: true });
for (const f of FILES)
    copyFileSync(join(HERE, f), join(OUT, f));
copyFileSync(join(HERE, 'drive.html'), join(OUT, 'index.html'));
for (const a of ['mark', 'wordmark', 'smpl'])
    copyFileSync(join(ROOT, 'docs', 'identity', `${a}.svg`), join(OUT, 'identity', `${a}.svg`));
copyFileSync(join(HERE, 'test_drive_page.js'), join(OUT, 'test_drive_page.js'));        // for trying the page (never in the release)
console.log(`staged ${FILES.length} files in out/patcher/web-ms02/`);
