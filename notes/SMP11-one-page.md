<!-- SPDX-License-Identifier: GPL-2.0-or-later -->
# SMP11: SM09, SAMPLE on one page

The owner, 2026-12-22, with SM08 on the unit: "why didnt you copy the digitakt display where everything is on one
page?", then "One page", and "you should be able to boot up a digitakt 2 emulator and get the screen". SM09 is SM08
with that one page. The DSP (SM8A) and sample-store 0.8 are SM08's: SM08's library is read as it is.

## 1. What the Digitakt II does

Read in OS 1.17's listing and seen in its screens: digikit boots it to the main screen with one more [[firmware]]
entry (the .syx's sha256; the entry and all output are in out/dt2-117/, git-ignored). [V] unless marked.

- The SRC page is a class of its own, SourcePageView (vtable 0x401edc98; the Digitone's SYN view is
  MultiSourcePageView). Its draw 0x40016eac has two views by page index: 0 the dials, 1 the waveform.
- The waveform view (Oneshot):
  - eight cells through the same virtual slot 45 as every page, at x 24 + 26 c, y 45 (A to D) and y 0 (E to H),
    with the cell's last argument (compact) set;
  - in that form TUNE, PLAY, SAMP and LEV draw a small picture and no text; STRT, LEN and LOOP are text alone: the
    label, or the value while the knob turns or the page key is held; a locked knob is inverted; a knob that does
    not exist is a dotted box;
  - the LEVEL knob (slot 46) at the left;
  - the waveform (0x4010ee64) at x 25, y 8, 96 by 32: a solid column per pixel; the start and the end as dotted
    inverse lines with an arrow, the loop point as a dashed one, a playhead as an inverse line (positions: STRT, LEN
    and LOOP x 96 / 30720).
- The header says "Start=0.03" while a knob turns, and "ONE: <sample>" while the page key is held. Turning SAMP
  opens a list of the samples.
- Its STRT, LEN and LOOP move in hundredths (0.03 after six steps). Ours move in whole steps of 120.

## 2. What the Digitone's OS already has

The knob cell 0x4006448a is the Digitakt's 0x40069b8e instruction for instruction, the compact form included (189 of
189, addresses aside [V]), and so is the dotted line (0x40114346, the Digitakt's 0x401129d2; 90 of 90 [V]). The
dotted box 0x40114aa2 is found by the same distance and drawn as expected [V in the emulator]. So the page uses the OS's own cells and lines; nothing of the Digitakt's OS is copied.

## 3. The page (sample-machine 0.4)

- One page record; smp_pagecount answers 1. The view's draw hook 0x4001817c runs smp_draw for every SAMPLE sound.
- The layout of section 1. STRT, LEN and LOOP are stock's cells. The pictures for TUNE, PLAY, SAMP and LEV are our
  own drawings in the same places: TUNE in semitones (the header has the exact value), PLAY as an arrow or a loop
  with F or R, SAMP the slot's number, LEV a bar.
- The page key held, or a held trig that locks SAMP: the sample's name in place of its number.
- The loop line shows in the two loop modes only.
- A sample that is not in the DSP shows the reason instead of a waveform, as in SM08.
- The outline has 128 columns (SMP10 2); each of the 96 shows the extremes of the ones it covers.

The parameter rows are SM08's, so sounds are saved and played as before.

## 4. Not in SM09

- The playhead: the DSP has to report where a voice is.
- The sample list while SAMP turns.
- STRT, LEN and LOOP in hundredths. In a sample of a minute, one step of ours is half a second.

## 5. Built (2026-12-22)

sample-machine 0.4 and sample-store 0.8 linked by scripts/smb_build.py (out/SMB); pack_build.py SM09 with SM8A.

| check | result |
|---|---|
| scripts/smb_page.py (smp_draw with the OS's own lines and text; the view's cell and LEVEL knob only record their calls) | 12 states: whole, a part with a loop, reverse, reverse loop, SYN held, locks, loading, held, failed, empty, off, no store |
| digikit, cold boot with DIGIKIT_UNBLOCK_EXCEPT=0x47e11974 (ld_sem), then scripts/sm9_walk.py with a sample written into the library's memory | sm9-page.script: the page with its waveform; STRT turned (the line, the label's value, the header "Start=4"); a loop mode; SYN again stays; SYN held (100, 4, 120, 3 and the name); an empty slot. sm9-locks.script: TUNE, PLAY and STRT locked and inverted under a held trig, normal after it; FM Tone's page on track 2 as stock |
| the same with --audio | sample-store's own code publishes the library's state and the waveform shows. The emulator loses the knob turns in this mode, so the two runs share the work |
| scripts/sma_unit.py on SMB | PASS, 19 cases (SM08's library code, linked anew; the scan for the bad instruction included) |
| pack_build.py SM09, quick brick check | every check ok; 7 PASS, 0 FAIL, 5 SKIP |

out/device-tests/features/sm09/01-SM09.syx, sha256 b58dd2d90fc34651686278aa1c19220438138cdc58a98a6a16ab6031a1620870.

SM08 on the unit so far (the owner, 22 Dec): flashed and started; the unit stopped on "SUCCESS! REBOOTING" and was
fine after that (seen once before, notes/R1.17 section 7).
