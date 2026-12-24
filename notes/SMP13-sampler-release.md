<!-- SPDX-License-Identifier: GPL-2.0-or-later -->
# SMP13: the sampler's mods for the release (sample-machine 1.0, sample-store 1.0)

The owner, 2026-12-22, after SM10 on the unit: build the 0.6 release candidate, "SAMPLE machine should be called SAMPLER
instead", then thorough testing. This note: what changed in the sampler's two mods since SM10. **The DSP code is SM10's
(SM9A), unchanged.** The joined build (the drive, WOW) is notes/JN1.

## 1. The name

SAMPLER in MACHINE SEL, in the header and on the web page. The knob stays SAMP, the track's label SMP. Earlier notes and test guides
keep the old name.

## 2. LEN at 0

The engine refuses a note with fewer than two frames to play (smp_eng.c, SMP_E_START). The page now says so in place of
the waveform: "LEN 0: NO SOUND", or "STRT AT THE END". Same rule as the engine's, from the sample's own length.

## 3. No test commands

CFPEEK, CARD, PROF and X (a DSP word) are compiled in only with SMP_TEST, which now comes from the compiler's command line, not
from the source. The public store answers them as it does any unknown command: status 1, no bytes. scripts/smd_build.py builds both:

| link record | sample-store 1.0 | for |
|---|---|---|
| out/SMD | without SMP_TEST | the release |
| out/SMDT | with it | measurements on the owner's unit; never published |

The DSP link still reads a DSP word when the main processor asks: the loader needs it (the DMA's count, Q_DRAIN). No USB message
reaches it in the public store.

## 4. The SysEx clash

- The fault [V, scripts/smd_dump.py on SM10's code]: the OS's sender 0x401236d2 takes the USB output's lock (mutex 0x4664bde4) for 144
  bytes at a time. Our answers were sent from the MIDI task through it, so they could land between two pieces of a SysEx
  dump and break it.
- The OS's packet writer 0x40004734 keeps a state, 0x4058f210: 0xf0 inside a SysEx message. The OS's own sender of clock
  bytes (0x40004688) sends nothing then.
- Now (store.c, usb_send): the lock is held for the whole answer, and nothing is sent inside another message, or while more than
  0x800 packet bytes wait for a computer that is not reading (the writer would spin with the lock held). Such an answer is dropped.
- A dump broken off without F7 leaves the state set. After 2 s in which nothing moved, it no longer counts.
- The page asks again. A wait in which other SysEx arrived does not count as a try, for up to 5 minutes (15 s when it
  connects, so that a running Elektron Transfer is still named as the likely cause).

## 5. The machine's number stays 5

Upstream elekloader's machines-dn2 takes 5 to 31 for machines of this kind; its docs/MACHINES-DN2.md: "There is no global ID
allocator yet: agree IDs when combining mods." Nothing in upstream's tree at 064a4cd claims 5 for a Digitone II machine. sample-machine
claims the resource "machine-type:5", so the linker refuses a second one.
**Settled by the owner, 2026-12-22: "keep 5".**

## 6. WAVETONE's own knobs (found on DW07's walks, 2026-12-22)

**The fault, in every build with SAMPLE's own page (SM04 to SM11, the first DW07).** SAMPLER's seven rows (0x156 to 0x15c) are registered
under WaveTone. At power-on the OS builds its table (machine type, slot) -> row from every row (0x400dc634), the last one winning, so
WaveTone's slots 25, 26 and 28 to 32 pointed to SAMPLER's rows. That table serves 0x400dc18e, and through it:

- a machine's starting values (0x4004c30c, 0x400e7eb0): WAVETONE chosen in MACHINE SEL began with TUN2 "ERR", WAV1 3, WAV2 100, PD1 0 %, LEV1
  120, OFS1 -9.80 [V, emulator, beside DW04];
- the DEST lists: SAMPLER's seven names in place of Osc1 Tune, Waveform, Phase Dist, Level and so on;
- the randomiser and new sounds, by the same table [V, read].

- the name of a destination already stored: LFO2 of LIGHTHOUSE's WAVETONE track read SYN TUNE instead of SYN TUN1.

Only the name was wrong there. A destination is stored as a slot, and the engine adds the modulation to that slot of the voice
(lfo-dejavu's study of 0x40137a06), the Deja vu waves by the machine and the slot; neither reads a row. A destination chosen from the
wrong list was stored as its slot too, so "Sample" on a WAVETONE track moves OFS1. None of the routines that read the table limits a
stored value with a row's range [V, read].

A saved WAVETONE sound shows its own values (its page names its rows itself). A WAVETONE chosen afresh on one of those builds and then
saved has the wrong starting values in it.

**The fix** (sample-machine 1.0, smp.s): smp_param names WaveTone's own eight rows for its slots 25 to 32; smp_owner says that a sound of any
other type does not have SAMPLER's rows; smp_rowtype (a new site, 0x400394ca) counts them as SAMPLER's in the loop behind Reload Page.

**The check** (scripts/smd_rows.py, the OS's own routines asked in a booted machine): 3,030 answers of 0x400dc18e for the five stock machines, all
filters and all slots, equal to DW04's, which has no sampler; before the fix exactly those seven differed. FM TONE, FM DRUM, SWARMER and
MIDI were never affected. On screen (scripts/sm12-wave.script, sm12-dest.script): WAVETONE chosen afresh and its DEST list from the top, pixel
for pixel DW04's. sm12-reload.script: Reload Page on a SAMPLER track whose saved sound is WAVETONE gives SAMPLER's starting values (before: nothing).

Why the earlier checks missed it: they looked at an FM TONE track beside SAMPLER, never at a freshly chosen WAVETONE.

## 7. Checked offline (2026-12-22)

sample-machine 1.0 0cc9c1afeba9... (91f4e11c0246... before section 6), sample-store 1.0 3685b67b2d5e... (public, out/SMD) and 63c2d22a4802... (with SMP_TEST, out/SMDT).

| check | result |
|---|---|
| scripts/sma_unit.py, SMD and SMDT with SM9A | PASS, 20 of 20 each; on SMD the last case is that the four test commands are refused with no bytes |
| scripts/smd_dump.py | PASS on SMD and SMDT; on SMC (SM10) it shows the clash |
| test_library_unit.mjs (the page's code against the store's), SMD | all 10 pass |
| test_library.mjs, test_samples.mjs | 85 pass; all pass |
| scripts/smb_page.py, SMD | LEN 0, STRT at the end, 1.8 frames: the message; 2.9 frames and 466 frames: the waveform |
| pack checks SM11, SM1T; quick brick check SM11 | 18 of 18 each; 7 PASS, 0 FAIL, 5 SKIP |
| SM11's own cold boot: sm11-name, sm10-list and sm10-fine through scripts/sm10_walk.py | SAMPLER in MACHINE SEL and the header; the list, YES, NO, the lock, hundredths, the labels; FM Tone on track 2 as in stock |
| after section 6: scripts/smd_rows.py; sm12-wave, sm12-dest, sm12-reload | PASS; as DW04; right |
| after section 6: sm10-list, sm10-fine, sm11-name in a quick walk (scripts/sm10_walk.py --on, now with the new rows) | all 23 screens pixel for pixel SM11's cold boot |
| after section 6: smb_page (17 pictures), smd_dump, pack checks, quick brick check | the same pictures; PASS; 18 of 18; 7 PASS, 0 FAIL, 5 SKIP |
| after section 6: dj01-lfo and vt1-ui2 (a WAVETONE track's LFOs and DEST list) beside DW04 | all 83 screens pixel for pixel the same |
| after section 6: scripts/sma_unit.py, SMD with SM9A | 19 of 20; `codegen` read the linker's list param_rows as code (a pointer, 0x47e0289c). The scan now leaves out the linker's lists (ev_... to the .bss); that case alone run again: ok on SMD and SMDT |
| after section 6: the compiled objects of page.c and store.c (with and without SMP_TEST) scanned by themselves | no such instruction |
