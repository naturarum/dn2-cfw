# WP01: the web patcher for the one build (0.4), 2026-12-08

The owner (12-08), for the page that replaces 0.3.0's effect picker: "just make it a very simple thing that explains
all the features ... super visual, elektron style and animated ... with no options basically, none at all", screenshots
from the emulator showing where the features are, the sources (what we built and what came from other repos), the
morphing reverb and WOW explained, the 3-band compressor as the star, and its crossovers made clear ("it's just a bit
weird to use"). The Mac app is dropped: the web patcher is the only patcher.

## What the page is

`tools/patcher/web/` (served from `out/patcher/web/`, which the gh-pages branch holds):

- **Start:** the start-up animation playing on an OLED drawn in the page (boot-mark 0.3's model,
  `scripts/bm1_make_boot.py`, with the build's name), the build's file name and record line, GET IT and WHAT'S IN IT.
- **Index:** one tile per chapter, the compressor twice the size, and a GET IT tile.
- **Tour** (`tour.js`), ten chapters: the 3-band compressor, MRB, WOW, the flanger, the stereo filter, the arp (with
  ARP OFS IN SCALE and the arp on MIDI tracks), the Déjà vu LFO with KEY and ONE/HALF, multitrack USB, vitel2's
  three, the stability pack. Each plays the Digitone's own screens from the emulator in turn (the knob being turned
  lit on an A-H encoder grid, the keys pressed, a caption; play/pause and step buttons; paused under reduced motion),
  the texts beside it (the manual's entries in `catalog.json` and the notes), and where it helps a diagram in the same
  pixels (`lcd.js`): the compressor's bands and crossovers following the screens, CHAR's place between room, hall and
  spring, WOW's pitch wave (its squared depth law), SPRD's left and right cutoffs, the 42 USB inputs, ONE and HALF,
  the frame send's instruction count. The diagrams draw no numbers: the header text that comes with a screen
  (t63b.json) can lag the picture by a knob step, so the page reads from it only which page or knob it is.
- **Get it:** 0.3.0's three steps and status line, unchanged in what they check (dn2patch.js and unzip.js are
  0.3.0's, byte for byte): the stock file's sha256, the result's sha256 against the tested build, nothing uploaded,
  a download only when asked. One build, nothing to pick.
- **Sources:** per feature, whose code and whose ideas or findings (CREDITS.md and VENDOR.md as of `afa9380`); AGPL
  projects only as "inspired by research findings from"; then the tools under it.
- Dark as before, and a light page when the system asks; the screens stay an OLED in both. Phone width: one column.

## The screens

`screens.py` turns emulator PNGs (768 x 384, 6 x 6 a panel pixel) into 1-bit 128 x 64 bitmaps
(`out/patcher/web-screens/screens.json`, 249 screens from 13 runs); `build.mjs` keeps the 108 that `tour.js` names.
The runs are on DW04's warm 800M snapshot, `scripts/pack-emu.sh DW04 run t63b_live scripts/RUN.script`: T002's main OS
is DW04's byte for byte (`7a2018ca...`), and the emulator runs no DSP. screens.py refuses when the release build's main
OS differs from the screens' build's. New scripts: `web-comp` (the three band pages, each crossover swept), `web-mrb`
(CHAR swept, the other knobs), `web-flanger` (TIME swept), `web-wow` (WOW 0 to 127), `web-arp` (MODE through SHUF,
RAND, TM, the TM page). Reused as they are: `sf2-glyph`, `pt1-ui`, `ba05-midi`, `dj01-lfo`, `um03-usb`, `vt1-ui`,
`vt1-ui2`, `vt1-ui3`. A number in a screen's name counts encoder detents sent, not the value shown (fast turns
accelerate).

Seen in the screens [verified]: Low/Mid X-Over 30 Hz to 1.0k, Mid/High 1.0k to 16.0k; the HIGH page's F empty; CHAR
0-127; Delay Wow 0-127 on G; SPRD's two peaks; SHUF, RAND, TM after CYCL; ARP OFS IN SCALE in PERSONALIZE; the ARP menu
on a MIDI track; DV-F ... OCTA then KEY after RAND; USB CONFIG's fourth row USB MULTI/MIDI; TRACK LAYERING's BLOCKS
page; PRST Preset Pool in the DEST list (with the highlight on the row after it: the known cosmetic bug); LFO (3/3) on
a MIDI track.

## The build on the page

`web/release.json` names it (`"build": "T002"` now, the stand-in for DW05). `make web` in tools/patcher makes the pack
(mkpatch.py: it needs a full brick checker ACCEPT for exactly that .syx), the screens, the site, and runs test.mjs.
mkpatch.py learned the effect ids `mrb` and `sprd` (icons in docs/identity, `make_icons.py`: also `wow`, `arp`, `usb`
for the page). The pack JSONs: `tools/patcher/packs/T002.json` (tested on the unit 8 Dec 2026) and `DW05.json`
(`tested_on_unit` empty until it runs on the unit).

For DW05: `release.json` build DW05; the full brick check of `out/DW05/DW05.syx`; if DW05's main OS is not T002's,
run the scripts on DW05 (`scripts/pack-emu.sh DW05 ladder`, then each run) and `screens.py --from DW05`; `make web`.

## Open

- The Sources section follows CREDITS.md as of `afa9380`; check it against the 0.4 README's credits when that lands.
- `tools/patcher/README.md` rewritten for one build and the web only; the Mac app's sources stay in `app/`.
