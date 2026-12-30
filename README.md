<p align="center">
  <img src="docs/identity/mark.svg" width="72" height="72" alt="">
  &nbsp;&nbsp;
  <img src="docs/identity/wordmark.svg" width="360" height="72" alt="DIGIWERK">
</p>

**Digiwerk** is custom firmware for the Elektron Digitone II, for OS 1.12. **New in 0.7: it plays multi-samples.**

**MULTI** is a machine for any synth track: many recordings spread over the keyboard, one for soft notes and another for
hard ones. A piano, a drum kit, a choir. It runs through the track's filter, overdrive, envelopes, LFOs and sends like any
other machine, and the SYN page shows which recordings sound. Use an SFZ pack, or build your own in the browser:
**[Sample Library](https://naturarum.github.io/dn2-cfw/library.html)** puts your sound files on the keys and sends them to
the Digitone over USB.

Also new in 0.7: samples lie on the +Drive in folders, and every project has 1,016 slots for them, for **SAMPLER**, the
machine that plays your own samples; and three new reverbs, a room, a hall and a spring.

**Multitrack USB audio:** every track comes out on its own pair of channels, together with the main mix, the effects'
returns and the audio inputs, 42 inputs on the computer in all. The Digitone is a class-compliant audio device then: no
driver to install.

The rest of the build: two track overdrives, TUBE and FOLD (Elektron's FM Drum wavefolder, for any track), a 3-band master
compressor, a flanger that reaches from a phaser-like sweep to a chorus, a tape-like WOW on Elektron's delay, a stereo
version of the MULTI-MODE filter, LFO waves that play looping random melodies (one of them in the track's key), more
arpeggiator modes, among them a Turing Machine loop, and the arpeggiator on MIDI tracks.

You make it yourself: Digiwerk Patcher turns Elektron's own OS 1.12 file into Digiwerk in your browser and sends it to
the Digitone over USB. You can also send it with Elektron Transfer. No Elektron firmware is shared here.

<h3 align="center"><a href="https://naturarum.github.io/dn2-cfw/">Make Digiwerk in the browser →</a></h3>
<p align="center">Nothing to install, and nothing is uploaded. Then follow the <a href="#install">install steps</a>.</p>
<h3 align="center"><a href="https://naturarum.github.io/dn2-cfw/library.html">Fill your sample library →</a></h3>
<p align="center">Samples and multi-samples, over USB, in Chrome, Edge or Brave on a computer.</p>

Digiwerk is a separate project from [Modwerk](https://modwerk.app), the community hub for Elektron firmware mods, and a contributor to it.

**A personal build.** I make Digiwerk for my own Digitone II: it's the instrument I want to play. It's built from my
own ideas and from what other people have found and shared: research findings from other firmware projects, and in
places their code, credited and under compatible licences. So it's a patchwork. Modding these instruments is spread
over many projects right now, and Digiwerk doesn't try to bring them together. I share it as it is, in case it's
useful to someone else.

**One build.** Up to 0.3, Digiwerk was a menu: in each of the four FX slots you picked Elektron's effect or ours, and
the patcher made one of eight builds. Carrying all those combinations in the patcher had become too complex, so from
0.5 there's one Digiwerk build, the one I play every day, and the patcher makes just that one. The tape echo isn't in
it; its code stays in this repository.

**Not made or supported by Elektron.**

- [What's in it](#whats-in-it)
- [Install](#install)
- [Going back, and recovery](#going-back-and-recovery)
- [Safety](#safety)
- [Compatibility](#compatibility)
- [Known limitations](#known-limitations)
- [Credits](#credits) and [licence](#licence)
- For developers: [docs/DEVELOPERS.md](docs/DEVELOPERS.md)

## What's in it

### Your own sounds

Two machines for synth tracks, in MACHINE SEL (FUNC + SYN) after SWARMER. Both play through the track's filter, overdrive,
envelopes, LFOs and sends like any other machine, and their knobs take p-locks and LFOs.

**MULTI** plays a multi-sample: many recordings on one keyboard, chosen by the key and by how hard it is played.

- **The page.** SYN shows the recordings as a map, low keys at the left, soft notes at the bottom, and the ones that sound
  light up. A **TUNE**, B **PLAY** (AUTO plays each recording as its pack says, once or with its loop; FWD, FLOOP, RLOOP
  and REV play all of them that way), D **MULT** the multi-sample, E **STRT**, H **LEV**. Turning MULT opens the list: YES
  selects one, NO closes it.
- **What it holds:** up to 512 recordings with velocity layers, round robin, choice by chance, and loops.

**SAMPLER** plays one mono sample per sound.

- **The page.** SYN shows the sample's waveform with its start, end and loop point, and a playhead for each voice that
  plays. A **TUNE**, B **PLAY** (forward, reverse, forward loop, reverse loop), D **SAMP** the sample, E **STRT**, F **LEN**,
  G **LOOP**, H **LEV**. Turning SAMP opens the list of the project's samples: YES selects one, NO closes the list.
- **Another sample on a step:** hold a trig and turn SAMP.

**The library** lies on the +Drive, in folders, with room for 16,255 samples and multi-samples. Every project has its own
slots: 1,016 for samples, in the banks A to H, and 127 for multi-samples. In the list of SAMP or MULT, **FUNC + YES** opens
the +Drive: YES opens a folder, or puts what is under the bar into the slot; play the track to hear it first.

**[Sample Library](https://naturarum.github.io/dn2-cfw/library.html)** fills it, a page for Chrome, Edge or Brave on a
computer. Drop sound files on it, and it mixes them to mono, 16-bit at their own sample rate, sends them over USB, and says
which knob brings them up. Drop a folder or an SFZ pack for a multi-sample, or build one: put sounds on the keys, pull
their edges over more keys, put a soft and a hard one on the same key. Your files don't leave your computer except to go to
the Digitone.

### Multitrack USB audio

Record all 16 tracks at once, each on its own channels. **USB MULTI/MIDI**, a fourth USB CONFIG choice (SETTINGS > SYSTEM >
USB CONFIG), makes the Digitone a class-compliant USB audio device (USB Audio Class 2.0) with 42 inputs at 48 kHz and
24 bits, no driver needed. We've used it with a Mac and with AUM on an iPhone. USB AUDIO/MIDI stays Elektron's stereo mode,
and OVERBRIDGE and USB MIDI are unchanged.

| USB MULTI/MIDI's inputs | what |
|---|---|
| 1-32 | the 16 tracks as stereo pairs: track 1 on 1-2, track 2 on 3-4, and so on to track 16 on 31-32 |
| 33-34 | the main mix |
| 35-36 | the delay slot's return |
| 37-38 | the reverb slot's return |
| 39-40 | the chorus slot's return |
| 41-42 | the Digitone's audio inputs |

### The track overdrive

**OD.TY** on the FX page picks the type, in place of Elektron's OD.RT, and **OVER** is the amount. Both types run before
the filter.

- **TUBE** is ours, in place of Elektron's overdrive.
- **FOLD** is Elektron's own FM Drum wavefolder, for any track.

### The effects

| | | |
|---|---|---|
| <img src="docs/identity/cmp3.svg" width="104" alt="CMP3 icon"> | **CMP3**<br>3-band master compressor | Elektron's master compressor, split into three bands at two crossovers. Each band follows the stock compressor's design (its detector, curve, attack and release, makeup). The MIXER has a page per band, **Compressor Low, Mid and High**: A **THR**, B **ATK**, C **REL**, D **MUP**, E **RAT** (1.00 turns the band off, then the stock ratios 1.50 to 20.00), F the crossover, G **SCS**, the sidechain source shared by the bands, and H the band's own **MIX** (dry/wet). Each page has a meter for its band's gain reduction. The settings are saved with the kit. A new kit starts with every MIX at 0, so you hear no compression until you raise one. |
| <img src="docs/identity/flng.svg" width="104" alt="FLNG icon"> | **FLNG**<br>flanger | In the chorus slot, on the Flanger page. A **DPTH** sweep depth, B **SPD** sweep speed, C **TIME** the delay the sweep moves around, D **WDTH** the angle between the left and right sweeps (0 to 180 degrees). TIME sets the character: near 0 a subtle, phaser-like sweep, around 32 the classic flanger (a new kit's default), and from 64 up the feedback fades out and the sweep narrows until, by 100 to 127, FLNG is a chorus. For a flanger, keep TIME in the lower half. **FUNC + turn on SPD** steps through speeds in time with the tempo, from one sweep in 16 bars (16/1) to 1/32, as FUNC + turn does on the delay's TIME. Turning SPD without FUNC gives a free speed again. |
| <img src="docs/identity/wow.svg" width="104" alt="WOW icon"> | **WOW**<br>on Elektron's delay | Elektron's delay, with **WOW** on its page's knob G: a slow, wandering bend in the echoes' pitch, like a worn tape. The main processor moves the delay's TIME by a little, all the time, and Elektron's delay glides to it, so it costs the sound engine nothing. 0 and 1 leave the delay exactly as Elektron's. Up to 64 the wobble is two slow waves, and 64 is a clear tape wobble (about ±0.6 % pitch). From 64 up it turns random, all of it at 127, which is the deepest (about ±2 %). The depth is the same at any tempo and TIME. Only the echoes wobble, never the dry sound, and with feedback each repeat drifts a little further. Saved with the kit. |
| <img src="docs/identity/mrb.svg" width="104" alt="MRB icon"> | **MRB**<br>three reverbs | In the reverb slot, on the Reverb page. C **CHAR** picks one of three: **ROOM**, **HALL** or **SPRING**. On ROOM and HALL, D **SIZE** is the size of the space, whatever the decay; on SPRING it is the spring, from short and taut to long and slack. B **DEC** is the decay time (0.3 s to 36 s), A **PRE** the pre-delay (up to 120 ms). **E HPF** keeps the lows out of the tail and **F TONE** goes from dark to bright. Turning CHAR ends the tail and starts the other reverb. |
| <img src="docs/identity/sprd.svg" width="104" alt="SPRD icon"> | **SPRD**<br>stereo filter | The MULTI-MODE filter in stereo. **SPRD** on the second filter page (FLTR 2), knob B, moves the left side's cutoff up and the right side's down, around FREQ; its picture shows the two peaks moving apart. At 0 the filter is Elektron's, mono, as always. SPRD is saved with the sound and takes p-locks. It works on MULTI-MODE only. |

<details>
<summary>Starting points for the flanger</summary>

| sound | DPTH | SPD | TIME | WDTH |
|---|---:|---:|---:|---:|
| phaser-like | 45 | 50 | 8 | 64 |
| jet | 100 | 30 | 20 | 48 |
| flanger | 96 | 30 | 32 | 48 |
| long flanger | 70 | 40 | 56 | 90 |
| flange-chorus | 60 | 60 | 82 | 100 |
| chorus | 50 | 70 | 110 | 127 |
| wide chorus | 100 | 80 | 127 | 127 |

</details>

<details>
<summary>The compressor's crossovers</summary>

The two crossovers split the sound into the three bands: below the **Low/Mid** crossover (F on the LOW page, 30 Hz to
1 kHz) is the LOW band, above the **Mid/High** crossover (F on the MID page, 1 to 16 kHz) the HIGH band, and between
them the MID band. Each band has its own THR, ATK, REL, MUP, RAT and MIX. To compress only the lows, set Low/Mid where
the lows should end and raise only LOW's MIX; to tame a harsh top, set Mid/High low enough and raise only HIGH's MIX. A
kit from Elektron's OS opens with the crossovers at 30 Hz and 16 kHz: one full-band compressor in the MID band.

</details>

### The base

| | | |
|---|---|---|
| <img src="docs/identity/djvu.svg" width="104" alt="DJVU icon"> | **DJVU**<br>Déjà vu LFO | Nine new LFO waves after RAND. **DV-F** is a loop of random values. **DV-T** is the same loop, started again from its first value by every trig with LFO.T on. **PMAJ PMIN HIRA WTON DORI LYDI OCTA** play the DV-F loop, and when DEST is the machine's tuning they snap it to a scale: major and minor pentatonic, hirajoshi, whole-tone, dorian, lydian, octatonic. On these waves **MODE** (G) sets the loop's length (FREE 2, TRIG 4, HOLD 8, ONE 16, HALF 32 values) and **SPH** (F) how much it changes: 0 gives a new value at every step, 64 repeats the loop exactly, above 64 values swap places, and 127 swaps at every step. SPD, MULT, FADE and DEP work as always.<br><br>**Credit:** this is **Kári Garðarsson's Déjà vu LFO** from the Digitakt II ([digitakt-ii-research](https://github.com/karigardarsson/digitakt-ii-research)), brought to the Digitone II. The waves, their names and how they behave are Kári's design; Digiwerk's code is written anew for the Digitone II's LFOs. Kári's DV-F and DV-T follow the original Déjà vu LFO, **Bezronczek's** on the Syntakt ([Syntakt Firmware Workbench](https://github.com/Bezronczek/syntakt-firmware-workbench)). |
| <img src="docs/identity/arp.svg" width="104" alt="ARP icon"> | **ARP**<br>arpeggiator modes | Three more modes after CYCL. **SHUF** plays every held note, in every octave of RANGE, once per cycle, in a new order each time. **RAND** plays a random one at each step. **TM** is a Turing Machine loop: hold one note and the arp plays a melody from it, one note per step of ARP LENGTH (1 to 16), from the notes of the track's scale (KEYBOARD SETUP) over the octaves of RANGE. **LOOP CHANGE** (E) sets how often a step takes a new note when the loop comes round to it: 0 locks the melody, 100 changes every step every time. In TM the step graph shows the loop's notes.<br><br>**ARP OFS IN SCALE** (SETTINGS > PERSONALIZE): ON makes the arp's step offsets move in steps of the track's scale instead of semitones, so an offset never leaves the key. |

- **KEY, the LFO in the track's key.** A Déjà vu wave in the track's own key: the DV-F loop, snapped to the scale and
  root of the track's KEYBOARD SETUP. Whatever note the trig plays, the note you hear stays in the key, over the whole
  range of DEP. It's on an LFO's WAVE, past OCTA, with DEST on the machine's tuning (TUNE, TUN1, TUN2, MAST or PITCH);
  MODE and SPH work as on the other Déjà vu waves, and DEP sets how far the melody reaches.
- **LFO ONE and HALF.** An LFO in MODE ONE runs one whole cycle from where SPH starts it, then holds where it ended;
  HALF runs half a cycle. Elektron's OS 1.12 cuts them short. On synth and MIDI tracks.
- **The arp on MIDI tracks.** The ARP key and menu work on MIDI-machine tracks. A MIDI track whose arp is on plays its
  trigs and the keys you play through the arp, out on the track's MIDI channel; SHUF, RAND and TM work there too.
- **BLOCKS** (by vitel2): SETUP (FUNC + FLTR) > TRACK LAYERING, press DOWN twice for the **TRACK n BLOCKS…** page. Light a
  track's key there and the current track blocks it: when the current track plays a sequencer trig, the blocked
  track's trig on the same step is dropped. For linear grooves where only one of two sounds plays on any step. Saved
  with the pattern's kit.
- **POOL** (by vitel2): a new LFO destination on synth tracks, **PRST › Preset Pool**. Each sequencer trig without a
  preset lock plays a preset-pool slot chosen by the LFO's wave; DEP sets how many of the filled slots are used, and
  the middle of the swing plays the track's own sound.
- **MIDI LFO3** (by vitel2): a third LFO on MIDI tracks, **LFO (3/3)**, with the same controls as LFO1 and LFO2.

## Install

You need a Digitone II, a USB cable, a computer with Chrome, Edge or Brave, and
[Elektron Transfer](https://www.elektron.se/support-downloads/transfer) for the backup. With another browser, Transfer
also sends Digiwerk to the Digitone.

1. **Back up** your projects and the +Drive with Elektron Transfer. Then close Transfer.
2. **Open [Digiwerk Patcher](https://naturarum.github.io/dn2-cfw/)** in your browser. Nothing to install.
3. **Get Elektron's OS 1.12.** On [Elektron's download page](https://elektron.se/support-downloads/digitone-ii)
   (the patcher's **OPEN DOWNLOAD PAGE** button opens it), download **Digitone II OS 1.12**. It arrives as
   `Digitone_II_OS1.12_dist.zip`. You don't need to unzip it. **Keep this .zip:** Elektron's page lists only the
   current OS, and you need this file to go back.
4. **Drop the file** on the patcher (or click **CHOOSE FILE**). The patcher checks that it's Elektron's original file and
   makes Digiwerk.
5. **Send it to the Digitone.** Connect it over USB, switch it on and click **SEND OVER USB**. The patcher asks whether
   your projects are backed up, finds the Digitone and sends Digiwerk to it. The Digitone then asks **UPGRADE OS NOW?**:
   press **YES** on the Digitone. Nothing is written before that. Then leave it alone until it has restarted by itself:
   don't switch it off, and don't send another file meanwhile. The patcher tells you when it answers again. The start-up
   animation shows Digiwerk's version. (The power-on screen says 1.12, as with Elektron's OS.)

   **Or with Elektron Transfer:** click **DOWNLOAD** in the patcher, open Transfer, drag the file onto **Drop files here**,
   answer **YES** on the Digitone and wait for **SUCCESS! REBOOTING**.

Keep the volume down the first time Digiwerk plays.

The full guide, with what every message means: [tools/patcher/README.md](tools/patcher/README.md).

## Going back, and recovery

- **Back to Elektron's OS:** drop Elektron's .zip on the patcher and choose **Send Elektron's OS 1.12 instead**, or send
  the `Digitone_II_OS1.12.syx` inside the .zip with Transfer. If USB CONFIG is on USB MULTI/MIDI, pick one of Elektron's
  three choices first: Elektron's OS reads a saved USB MULTI/MIDI as USB MIDI.
- **If the Digitone doesn't start:** hold **FUNC** while you switch it on. The STARTUP menu appears. Press **TRIG 4**
  (OS UPGRADE). In Transfer, use **LEGACY OS UPGRADE mode** and send Elektron's `Digitone_II_OS1.12.syx` over a
  **DIN MIDI** cable (you need a MIDI interface with a DIN out). USB doesn't work in the STARTUP menu. It takes about
  13 minutes. We tested this on our own unit.
- **If it stays on SUCCESS! REBOOTING** and nothing responds, wait ten seconds, then switch it off and on: by then the new
  OS is already written.
- **If sending over USB stops** (the cable came out, the page was closed) before you pressed YES: nothing was written, and
  the Digitone keeps the OS it has. Send it again. If its screen still shows OS UPGRADE, press **NO** on it, then **YES**.
- **A loud, steady tone** means Digiwerk's sound-engine code stopped. Switch off and on; if it comes back, send
  Elektron's OS and tell us what you were doing.
- The STARTUP menu lives in the bootstrap, a part of the Digitone that Digiwerk never changes.

## Safety

Custom firmware is at your own risk. This is what we do to keep that risk low:

- **A brick checker with 12 checks.** The build in the patcher passed all twelve. Among other things: only the main OS
  and the DSP program differ from Elektron's file, and everything else, including the bootstrap that holds the STARTUP
  menu, is Elektron's, byte for byte; the Digitone's own code accepts the build's seal and unpacks exactly the intended
  OS; the build starts up to the main screen in an emulator without writing to the flash; the STARTUP menu is still
  reachable; the DSP program runs in a simulator without a fault; the OS's updater writes only where it should. The
  details: [tools/brickcheck/README.md](tools/brickcheck/README.md).
- **Played on a real Digitone II.** The build in the patcher is the one I play on my own unit.
- **The patcher writes only the tested build.** It checks that your file is Elektron's original OS 1.12, by its
  sha256. It offers the build only if the result is, byte for byte, the build we tested. Otherwise it offers nothing.
- **It sends only that build, or Elektron's own file.** The Digitone checks the whole file again and asks before it writes
  anything.
- **No Elektron firmware is distributed.** The patcher holds our changes and instructions like "copy these bytes from
  your file". A check makes sure no 16-byte run from Elektron's file is in it.

## Compatibility

- **Digitone II on OS 1.12 only.** The patcher refuses any other file.
- **Projects and kits** stay in Elektron's format. Digiwerk's settings live in the kit's and sound's existing values and
  in spare bytes the stock OS doesn't use.
- **From Digiwerk 0.6:** the samples stay, in the folder FROM 0.6, and projects, kits and presets find them in the same
  slots. Kits that use the reverb sound different, because the reverb is a new one.
- **A sound that uses SAMPLER, opened on Elektron's OS 1.12,** becomes an FM TONE sound. MULTI sounds need Digiwerk 0.7 or
  later.
- **A kit saved on Digiwerk, opened on Elektron's OS 1.12:**
  - The overdrive is Elektron's: TUBE is OD.RT on PRE and FOLD is POST.
  - Déjà vu waves play as RAND and show "ERR". The value stays in the kit, so back on Digiwerk the wave comes back.
  - The stock OS ignores the compressor's band settings and plays Elektron's one-band compressor with the kit's hidden
    stock compressor settings, which Digiwerk leaves as they were. A project save on the stock OS keeps the band
    settings. A Save Kit, a +Drive library save or an export on the stock OS drops them, and back on Digiwerk that
    kit opens as an older kit does (below).
  - The stock OS plays Elektron's chorus with the flanger's four values (TIME is the chorus's HPF again), and Elektron's
    reverb with MRB's values (CHAR is FREQ, SIZE is GAIN, TONE is LPF).
  - WOW and SPRD are kept in values the stock OS saves and Elektron's sound engine doesn't read: the delay and the
    filter sound as Elektron's.
  - A track whose arp is set to SHUF, RAND or TM opens with its arp off.
- **A kit from Elektron's OS, opened on Digiwerk:**
  - OD.RT on PRE becomes TUBE, and POST becomes FOLD, before the filter.
  - The compressor opens as one full-band compressor with the kit's old settings (crossovers at 30 Hz and 16 kHz). In
    our tests that sounds within about a dB of the stock compressor.
  - The chorus values drive the flanger. HPF at its default 0 becomes TIME 0, the shortest, phaser-like end: set TIME
    to 32 for the classic flanger. WDTH 127, the default, sweeps the two sides 180 degrees apart.
  - The reverb values drive MRB: FREQ becomes CHAR (0 to 42 ROOM, 43 to 84 HALL, from 85 SPRING), GAIN SIZE, LPF TONE;
    PRE, DEC and HPF stay PRE, DEC and HPF.
  - WOW starts at 1 (off) and SPRD at 0 (mono): the delay and the filter sound as Elektron's.
- **Overbridge** connects as with OS 1.12. **Transfer** works as usual.
- **The screen:** after 15 minutes without input, with the sequencer stopped, a moving wave takes the place of Elektron's
  dimmed page. Any key or knob brings the page back. After 60 minutes the screen goes black, as on Elektron's OS.
- **Fixed in Elektron's OS:** MIDI-track LFOs in FRE and TRG run after a new project without waiting for a note trig (vitel2's
  fix), and a song with a damaged row count no longer stops the Digitone when its project loads.
- **USB CONFIG:** OVERBRIDGE, USB MIDI and USB AUDIO/MIDI work as on OS 1.12. USB MULTI/MIDI is saved as a fourth
  value, which Elektron's OS reads as USB MIDI.
- **MIDI:** CC 106 (LFO 1 WAVE) values 7 to 16 pick the new waves (16 is KEY), and higher values give KEY (on stock
  they give RAND).
- **dn2_firmware_explore's lfowaves mod** (OS 1.11) uses the same WAVE values for other waves, so a project made with
  one doesn't carry over to the other.
- **dn2mk2, RIFT and Wishes:** since 0.7.1 Digiwerk's samples lie in the library that these firmwares share on the +Drive.
  None writes over another's samples, and yours show up over there in the folder DIGIWERK. Theirs don't show up in Digiwerk.
  Delete Digiwerk's samples in Digiwerk: one that you delete over there comes back, as long as nothing else was stored in
  its place. Erasing the mod data in dn2mk2 or RIFT, or the samples in Multitone, erases Digiwerk's library too. 0.6.0 and
  0.7.0 don't know the shared library: don't go back to them on such a Digitone.

## Known limitations

- **SAMPLER and MULTI:** a backup made with Transfer doesn't hold the library, so keep the sound files. The sounds of one
  project share 419 MB of memory. After power-on, and after loading a project, these tracks stay silent until the sounds
  have loaded. Mono only, no MIDI CCs, and no sampling on the Digitone itself. Of an SFZ file, MULTI uses the keys,
  velocities, roots, tuning, volume, loops, round robin and random ranges, not its envelopes, filters or effects. With
  several trigs held, some with a sample lock and some without, those without get the track's own sample.
- **The Overbridge plugin knows only Elektron's names and ranges.** It offers LFO WAVE only up to RAND (don't
  automate WAVE from the plugin on a track that uses a new wave). It most likely calls the flanger's TIME "HPF" and
  MRB's knobs by the reverb's names, and shows a synced flanger speed as a plain number. The compressor's band knobs,
  WOW and SPRD haven't been tried with the plugin.
- **Stereo filter:** MULTI-MODE only; on the other filters SPRD shows but does nothing. A track whose BW.RT (FLTR 2,
  knob G) is on POST stays mono: the right side doesn't get the stages after the filter. SPRD has no MIDI CC and isn't
  an LFO destination. It costs DSP time on every voice, even at 0.
- **WOW:** wow only, no flutter: Elektron's delay smooths out anything faster than about a wobble a second. No MIDI CC.
- **MRB:** DEC is a plain number (no INF).
- **Flanger:** in sync, the sweep follows the tempo but doesn't restart at the bar. The picture above TIME is still
  the stock HPF curve.
- **Déjà vu:** the loops aren't saved. WAVE, MODE and SPH are, and p-locks on WAVE work, but each power-on makes a new
  melody. On FM TONE's PITCH and WAVETONE's MAST, the scale snapping assumes semitones; that isn't checked on a unit
  yet.
- **Compressor:** the band knobs can't be p-locked (the stock compressor's can't either) and have no MIDI CC. The
  stock compressor's CCs for THR, ATK, REL, MUP, RAT and MIX (111 to 115, 118) now change only its hidden settings.
  The meters show the band's gain reduction before its MIX and makeup.
- **USB MULTI/MIDI:** 48 kHz and 24 bits only. All 42 inputs are always sent, whatever USB OUT is set to. The inputs
  have numbers, not names.
- **Arp:** TM plays from the lowest note held. The shuffle order and TM's loop aren't saved: each power-on makes new
  ones. While a MIDI track's arp is on, its trigs' MIDI p-locks (CC, pitch bend, aftertouch, program change) aren't
  sent.
- **POOL:** the DEST list doesn't highlight POOL when it's selected.

## Credits

Digiwerk builds on other people's work: [elekloader](https://github.com/irpina/elekloader) (irpina),
[digikit](https://github.com/m-dwyer/digikit) (Em D, now ElekLabs), [selache](https://github.com/js216/selache)
(Jakob Kastelic), [elektron-firmware-tool](https://github.com/mischa85/elektron-firmware-tool) (Marcel Bierling),
[octabam](https://github.com/sambanks/octabam) (Sam Banks), vitel2's [digitone2-mods](https://github.com/vitel2/digitone2-mods)
(BLOCKS, POOL and MIDI LFO3, and their MIDI LFO fix), and the findings of
[dn2_firmware_explore](https://github.com/angellinares/dn2_firmware_explore) (angellinares). The Déjà vu LFO follows
Kári Garðarsson's design for the Digitakt II, after Bezronczek's Syntakt Firmware Workbench and the déjà vu of Émilie
Gillet's [Marbles](https://github.com/pichenettes/eurorack). The arpeggiator's TM takes its idea from Tom Whitwell's Turing Machine. Everyone, with licences and what we use: [CREDITS.md](CREDITS.md). Code adapted from other projects
is listed in [NOTICE](NOTICE).

Digiwerk is made by naturarum with Claude, Anthropic's AI model, in Claude Code. How we work:
[docs/DEVELOPERS.md](docs/DEVELOPERS.md#how-this-is-made).

## Licence

GPL-2.0-or-later, Copyright (C) 2026 naturarum and contributors. See [LICENSE](LICENSE) and [NOTICE](NOTICE).

Elektron and Digitone are trademarks of Elektron Music Machines. Digiwerk is not made or supported by Elektron, and
not affiliated with or endorsed by it.
