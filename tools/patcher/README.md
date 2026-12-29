# Digiwerk Patcher

Digiwerk is custom firmware for the Elektron Digitone II. It is not made or supported by Elektron.

**Digiwerk Patcher** is a web page that makes the Digiwerk OS file from Elektron's own OS 1.12 file. We are not
allowed to share Elektron's firmware, so you download it from Elektron and the page turns it into ours, in your
browser. Nothing is uploaded, nothing is installed, and nothing is sent to your Digitone until you send it yourself
with Transfer.

**One build.** Since 0.5 Digiwerk is one build with everything in it: MULTI and SAMPLER with their library, the TUBE and
FOLD overdrives, the 3-band compressor, the flanger, WOW on Elektron's delay, MRB with its three reverbs, the stereo filter, the arp modes, the Déjà vu LFO waves, multitrack USB
audio and the rest. There is nothing to pick. The page shows what each part does and where it is, with the
Digitone's own screens. The examples below use `DW70.syx`; the page names the file it makes.

## Step by step

Open [Digiwerk Patcher](https://naturarum.github.io/dn2-cfw/) and go to **Get it**.

1. **Get Elektron's OS 1.12.** Click **Open download page**
   (<https://elektron.se/support-downloads/digitone-ii>) and download **Digitone II OS 1.12**. It arrives in your
   Downloads folder as `Digitone_II_OS1.12_dist.zip`. You don't need to unzip it.
2. **Drop it on the page.** Drop `Digitone_II_OS1.12_dist.zip` onto 02 (or anywhere on the page), or click
   **Choose file**. The `Digitone_II_OS1.12.syx` inside it works too. A second later the page says **Checked: this is
   Elektron's original OS 1.12 file** and the build is ready. Click **Download** to save it.
3. **Send it to your Digitone.**
   1. Back up your projects with Elektron Transfer first.
   2. Connect the Digitone over USB and open **Elektron Transfer**.
   3. Drag the build, for example `DW70.syx`, onto Transfer's **Drop files here**.
   4. Answer **YES** on the Digitone, then wait for **SUCCESS! REBOOTING**. The power-on screen shows the build's name
      at the top right.

**What "Brick check 12/12" means.** Before a build goes into the patcher, it must pass all twelve checks of our
brick checker. That's an automatic test in an emulator of the Digitone II: among other things, the build starts up
to the main screen and writes nothing to the unit's memory that it shouldn't. "Tested on a Digitone II" with a date
means we also ran it on a real unit. "Not yet tested on a unit" means only the brick checker has run it so far.

## How do I go back to Elektron's OS?

Send Elektron's `Digitone_II_OS1.12.syx` to the Digitone the same way, with Transfer. It is inside
`Digitone_II_OS1.12_dist.zip`: double-click the .zip to get it. The page's **Back to Elektron's OS** link (top right)
says the same.

## If your Digitone doesn't start

Hold **FUNC** while you switch the Digitone on. The STARTUP menu appears. Press **TRIG 4** (OS UPGRADE). In Transfer,
use **LEGACY OS UPGRADE mode** and send Elektron's `Digitone_II_OS1.12.syx` over a **DIN MIDI** cable (you need a MIDI
interface with a DIN out). USB doesn't work in the STARTUP menu. It takes about 13 minutes.

## What the messages mean

Under each message there's a small grey line with the exact details. If something goes wrong, copy that line into
your report.

| The page says | What to do |
|---|---|
| Checked: this is Elektron's original OS 1.12 file. DW70.syx (...) is ready to download ... | Click **Download**, then go on with step 3. |
| That's Digitone II OS 1.11. This needs OS 1.12 ... (or another version) | Download OS 1.12 from Elektron's page (step 1). |
| That's Elektron's OS 1.12 file, but it is damaged or incomplete. | Download it again from Elektron. |
| That's not Elektron's Digitone II OS 1.12 file. | You used another file. Use `Digitone_II_OS1.12_dist.zip` from Elektron. |
| That .zip doesn't have Digitone_II_OS1.12.syx in it. | Use the .zip from Elektron's page. |
| This browser can't unzip files. | Unzip the .zip first, then drop the `Digitone_II_OS1.12.syx` inside it. |
| That's DW70.syx already, the file this makes. | You used the page's result. Use Elektron's file. |
| That's DW04, a custom OS, not Elektron's OS 1.12 file. | You used one of our builds. Use Elektron's file. |
| This copy of the patcher is damaged. Reload the page. | Reload the page. |
| Something went wrong ... nothing was saved. | Please report it, with the grey line. The page never offers a file it can't vouch for. |

## Is any of Elektron's firmware in the patcher?

No. The page holds our own changes and instructions like "copy these bytes from your file". Every Elektron byte
in the result comes from your copy of Elektron's file. Before it starts, the page checks that your file is exactly
Elektron's original. Before it offers anything, it checks that the result is exactly the build we tested. How it
works: `notes/R1.1-patcher.md` and `notes/R1.15-web-patcher.md`.

To check Elektron's file yourself (optional), open Terminal, type `shasum -a 256 ` with a space at the end, drag
`Digitone_II_OS1.12.syx` onto the window and press Return. It must print
`7e5b8a733d4ab1fdf7e5d22757f7d8eddaa3cbf71d0858874a791844c02ceb35`.

## For the maintainer

- The page's build is `web/release.json` (`"build"` and `"version"`): the one place to change it. The build's pack
  JSON is `packs/ID.json` (or `out/ID/pack.json`), with `title`, `description`, `tested_on_unit` (a date like
  "8 Dec 2026", or "" until it ran on a unit), `effects` (ids from mkpatch.py's `EFFECTS`, each with its icon in
  `docs/identity/`) and `base` (ids from mkpatch.py's `BASE`). mkpatch.py refuses an unknown id, and a pack without a
  full brick checker ACCEPT report for exactly that file under `out/brickcheck/ID-*/` (the quick `-q` run is not
  enough).
- `make web` (in this folder) makes the pack (`out/patcher/ID/patch.bin`), the screens
  (`web/screens.py` -> `out/patcher/web-screens/screens.json`), the site (`web/build.mjs` -> `out/patcher/web/`), and
  runs `web/test.mjs` (the build from Elektron's .syx and .zip byte for byte, the refusals). The site's files are what
  the `gh-pages` branch holds.
- The tour is `web/tour.js`: its texts, and for each chapter the screens it plays (`RUN/NAME`). The screens come from the
  emulator, one run for each name in `screens.py`'s `RUNS` and `DEMO` (the scripts are `scripts/RUN.script`):
  - boot the build once (`scripts/sme_boot.py`), then `CLOCK= scripts/hot_walk.sh ID RUN` for each of `RUNS`;
  - for `DEMO`, boot it again as `IDW` with the demo +Drive that `scripts/web_card.py` makes, and walk it with
    `WALKER=web_walk` in front: it answers for the sound engine, which the emulator doesn't have.

  screens.py refuses when the main OS of the runs isn't the build's byte for byte. The start-up animation and the
  screensaver are drawn by their models (`scripts/bm1_make_boot.py`, `scripts/ss1_art.py`).
- Sample Library is `web/drive.html` with its scripts; the site serves it as `library.html`, and 0.6's page, the
  `library.html` here, as `library-0.6.html` (`PAGES` in `web/build.mjs`). To try it without a Digitone:
  `node web/drivestage.mjs`, serve `out/patcher/web-ms02/`, open `drive.html?demo`. Its tests are `web/test_*.mjs`, and
  `web/test_drive_page.js` in the browser.
- The pixel art (the mark, the wordmark, the icons) is `docs/identity/*.svg`, made by its `make_icons.py`.
- The C core and the Terminal tool (`make`, `make test`) and the Mac app (`app/`) are kept for the record; the Mac
  app is no longer released.
