# Digiwerk Patcher

Digiwerk is custom firmware for the Elektron Digitone II. It is not made or supported by Elektron.

**Digiwerk Patcher** is a web page that makes the Digiwerk OS file from Elektron's own OS 1.12 file. We are not
allowed to share Elektron's firmware, so you download it from Elektron and the page turns it into ours, in your
browser. Nothing is uploaded and nothing is installed on your computer. The page can send the result to your Digitone
over USB, when you press the button for it, or you send it with Elektron Transfer.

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
   Elektron's original OS 1.12 file** and the build is ready.
3. **Send it to your Digitone**, in Chrome, Edge or Brave on a computer.
   1. Back up your projects with Elektron Transfer, then close Transfer.
   2. Connect the Digitone over USB and switch it on.
   3. Click **Send over USB**, and **Yes** when the page asks whether your projects are backed up. If the browser asks,
      let the page use MIDI devices. The page finds the Digitone, says which OS it runs and sends the build.
   4. The Digitone asks **UPGRADE OS NOW?**. Press **YES** on it. Until then nothing is written, and **NO** keeps the OS
      it has. Then leave it alone until it has restarted by itself: don't switch it off, and don't send another file
      meanwhile. The page tells you when it answers again.

**Or with Elektron Transfer**, from any browser: click **Download** in 02, connect the Digitone over USB and open
Transfer. Drag the build, for example `DW70.syx`, onto **Drop files here**. Answer **YES** on the Digitone, then wait for
**SUCCESS! REBOOTING**.

The Digitone's start-up animation shows Digiwerk's version and the build's name. Its power-on screen says 1.12, as with
Elektron's OS.

**What "Brick check 12/12" means.** Before a build goes into the patcher, it must pass all twelve checks of our
brick checker. That's an automatic test in an emulator of the Digitone II: among other things, the build starts up
to the main screen and writes nothing to the unit's memory that it shouldn't. "Tested on a Digitone II" with a date
means we also ran it on a real unit. "Not yet tested on a unit" means only the brick checker has run it so far.

## How do I go back to Elektron's OS?

Drop `Digitone_II_OS1.12_dist.zip` in 02, then choose **Send Elektron's OS 1.12 instead** in 03. Or send the
`Digitone_II_OS1.12.syx` inside the .zip with Transfer: double-click the .zip to get it. The page's **Back to Elektron's
OS** link (top right) says the same.

## If sending over USB stops

Until you press YES on the Digitone, nothing is written: whatever happens on the way, it keeps the OS it has. Send it
again. The page clears what an earlier try left on the Digitone. If you don't want to try again and its screen still
shows OS UPGRADE, press **NO** on it, then **YES**.

**If it stays on SUCCESS! REBOOTING** and nothing responds, wait ten seconds, then switch it off and on. The new OS is
written by then.

## If your Digitone doesn't start

Hold **FUNC** while you switch the Digitone on. The STARTUP menu appears. Press **TRIG 4** (OS UPGRADE). In Transfer,
use **LEGACY OS UPGRADE mode** and send Elektron's `Digitone_II_OS1.12.syx` over a **DIN MIDI** cable (you need a MIDI
interface with a DIN out). USB doesn't work in the STARTUP menu. It takes about 13 minutes.

## What the messages mean

Under each message there's a small grey line with the exact details. If something goes wrong, copy that line into
your report.

| The page says | What to do |
|---|---|
| Checked: this is Elektron's original OS 1.12 file. DW70.syx (...) is ready ... | Go on with step 3. |
| That's Digitone II OS 1.11. This needs OS 1.12 ... (or another version) | Download OS 1.12 from Elektron's page (step 1). |
| That file says OS 1.12, but it isn't Elektron's original. ... | Download Elektron's file again. |
| That's not Elektron's Digitone II OS 1.12 file. | You used another file. Use `Digitone_II_OS1.12_dist.zip` from Elektron. |
| That .zip doesn't have Digitone_II_OS1.12.syx in it. | Use the .zip from Elektron's page. |
| This browser can't unzip files. | Unzip the .zip first, then drop the `Digitone_II_OS1.12.syx` inside it. |
| That's DW72.syx already, the file this makes. | You used the page's result. Use Elektron's file. |
| That's DW71, a custom OS, not Elektron's OS 1.12 file. | You used an older build of ours. Use Elektron's file. |
| This copy of the patcher is damaged. Reload the page. | Reload the page. |
| Something went wrong ... nothing was saved. | Please report it, with the grey line. The page never offers a file it can't vouch for. |

While it sends over USB:

| The page says | What to do |
|---|---|
| This browser can't send over USB. | Open the page in Chrome, Edge or Brave on a computer, or use Transfer. |
| The browser doesn't let this page use MIDI devices. | Allow it in the browser's settings for this page (the icon at the left of the address), then try again. |
| No Digitone found. | Connect it over USB and switch it on. If it is connected, another program may have it: close Transfer and whatever else uses it, then pull the USB cable out and put it back in. |
| ... another program has it ... / Another program is talking to the Digitone ... | Close Elektron Transfer, or whatever else uses the Digitone. |
| The Sample Library page is connected to the Digitone. | Close that tab. |
| Another tab of this page is busy with the Digitone. | Use that tab, or close it. |
| The Digitone doesn't answer. | It has to be on its normal screen, not in the STARTUP menu. |
| That's a Digitone. This page sends to a Digitone II only. | You have the first Digitone. Digiwerk is for the Digitone II. |
| Two Digitone II are connected. | Leave only the one you want to send to. |
| We have sent updates only to a Digitone with OS 1.12 so far. | Your Digitone runs another OS. **Send it** tries it all the same. Transfer is the other way. |
| The Digitone still has a whole file from before. | Look at its screen. **UPGRADE OS NOW?**: YES installs that file, NO lets you send the new one. If it is erasing or writing, leave it alone: it restarts by itself. Click **Its normal screen is there** only when it is. |
| This page waits ..., to be sure that the Digitone isn't writing. | Leave the Digitone switched on. The page goes on by itself. |
| The Digitone left USB: it was installing the file from before ... / The Digitone stopped answering. It was probably installing ... | Wait until its normal screen is back, then try again. If nothing on it responds after a minute, switch it off and on. |
| The Digitone didn't open its OS UPGRADE screen. | Press NO on it until its normal screen is back, then try again. |
| The Digitone was disconnected / stopped answering / refused the file / gave an answer this page doesn't know ... | The line below it says whether anything was written. Check the cable and try again. If it happens again, report it with the grey line. |
| A part of the file kept arriving damaged. | Try another cable or USB port. |
| This Digitone's OS doesn't offer updates over USB to this page. | Use Transfer. |
| It was cancelled on the Digitone. | NO and YES were pressed on it. Try again when you like. |
| Your Digitone restarted, but it runs ...: DW70.syx was not installed. | NO was pressed, or it was switched off before YES. Send it again. |
| The Digitone doesn't answer yet. | See **If it stays on SUCCESS! REBOOTING** and **If your Digitone doesn't start**, both above. |

## Is any of Elektron's firmware in the patcher?

No. The page holds our own changes and instructions like "copy these bytes from your file". Every Elektron byte
in the result comes from your copy of Elektron's file. Before it starts, the page checks that your file is exactly
Elektron's original. Before it offers anything, it checks that the result is exactly the build we tested. How it
works: `notes/R1.1-patcher.md` and `notes/R1.15-web-patcher.md`.

To check Elektron's file yourself (optional), open Terminal, type `shasum -a 256 ` with a space at the end, drag
`Digitone_II_OS1.12.syx` onto the window and press Return. It must print
`7e5b8a733d4ab1fdf7e5d22757f7d8eddaa3cbf71d0858874a791844c02ceb35`.

## What is sent over USB

The messages are Elektron's own, the ones the Digitone's OS takes an update by. The page sends the build it has just made
and checked, or Elektron's own file, and nothing else. It sends the file in blocks of 2,048 bytes and waits until the
Digitone has confirmed each one; a block that gets lost is sent again. At the end the Digitone checks the whole file, its
checksum and its signature, and asks for YES. The page starts no new send while the Digitone may still be writing a file.
After its restart the page asks it what it runs, and it says "Done" only when that answer has changed. How it works:
`notes/FT01-firmware-transfer.md`.

## For the maintainer

- The page's build is `web/release.json` (`"build"` and `"version"`): the one place to change it. The build's pack
  JSON is `packs/ID.json` (or `out/ID/pack.json`), with `title`, `description`, `tested_on_unit` (a date like
  "8 Dec 2026", or "" until it ran on a unit), `effects` (ids from mkpatch.py's `EFFECTS`, each with its icon in
  `docs/identity/`) and `base` (ids from mkpatch.py's `BASE`). mkpatch.py refuses an unknown id, and a pack without a
  full brick checker ACCEPT report for exactly that file under `out/brickcheck/ID-*/` (the quick `-q` run is not
  enough).
- `make web` (in this folder) makes the pack (`out/patcher/ID/patch.bin`), the screens
  (`web/screens.py` -> `out/patcher/web-screens/screens.json`), the site (`web/build.mjs` -> `out/patcher/web/`), and
  runs `web/test.mjs` (the build from Elektron's .syx and .zip byte for byte, the refusals), `web/test_osupdate.mjs` and
  `web/test_osupdate_random.mjs` (sending over USB). The site's files are what the `gh-pages` branch holds.
- Sending over USB is `web/osupdate.js`: the messages, the link, the steps from the question to the restart, and the
  page's words for them. `web/osfake.js` is the stand-in Digitone of its tests; it is never part of the site.
  - `node web/test_osupdate.mjs`: against the stand-in, every fault by itself, a few seconds.
  - `node web/test_osupdate_random.mjs [VISITS] [FIRST]`: the same with forty random acts a visit, a few seconds.
  - `node web/test_osupdate_unit.mjs [ID]`: against Elektron's own OS and the build's, in the emulator
    (`scripts/osup_bridge.py`), half a minute. It also checks that the stand-in answers as the OS does, and that the
    flash holds exactly the file after YES. With `--screens` it makes the screens step 03 shows
    (`out/ID/emu/os-update/`), which `screens.py` needs: once a build.
  - `node web/osstage.mjs [SITE]`, then serve `out/patcher/web-usb/`: the page to try, and `standin.html`, the same page
    with the stand-in, which can't reach a real Digitone (`?as=` picks a trouble: `web/osdemo.js`). SITE, a finished
    site's folder, gives it that site's Sample Library page.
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
