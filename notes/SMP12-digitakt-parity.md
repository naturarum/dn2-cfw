<!-- SPDX-License-Identifier: GPL-2.0-or-later -->
# SMP12: SM10, the rest of the Digitakt's Oneshot page

The owner, 2026-12-22, on SM09's list of what the Digitakt still had: "i want feature parity." Read here as parity
with the Digitakt II's Oneshot SRC page (OS 1.17, notes/SMP11): fine steps, the playhead, the sample list.

## 1. Fine steps

A knob's step comes from its row's display entry (0x44 bytes, 0x400c257c): two factors (turned, pushed) and a pointer
to an acceleration record, used by 0x4011364e. The Digitakt's STRT, LEN and LOOP have the factors 1 and 12 and the
record {18, 1, 1, 2, 3, 1}; the Digitone's filter FREQ row (0x24) has the same ones, byte for byte [V, both read from
booted machines]. So the three rows borrow row 0x24's entry and its text routine 0x400e305a (two decimals). The values
were 8.8 before and the engine uses them whole (a step of 1/256 of a 120th): a sound saved by SM09 plays as it did.

## 2. The playhead

- On the Digitakt the DSP's SPI reply carries a position a track at +0xa9c, 16 halfwords, negative when silent [V,
  0x400cd88a and 0x400cd8c8]. On the Digitone those 32 bytes are unused by stock; our link has the first 16.
- DSP recipe SM9A (-DSMP_HEADS, SM8A otherwise): the engine writes the other 16 (0xaac to 0xabb, both reply pages) at
  the end of each block: two voices a block, two words each (smp_eng.c): the voice, whether it plays, its position / 2;
  the voice again, a check byte, its sample's sector. All sixteen voices in eight blocks. It is in the engine's place C
  (2,214 B left there); **code5 is SM8A's, 638 B left**.
- sample-store 0.9 takes a pair when its voice numbers and check byte fit, and keeps the 16 voices at 0x46801080.
- The page shows a voice when it plays the shown sample (the sector) on the shown track (the allocator's record,
  0x40288305 + 0x14 v [V in the decompile, writes at 0x4002a6a2]). So a chord shows a line a note. The Digitakt has one
  line a track.
- A redraw is asked for when a line reaches another column, at most once a UI tick.

## 3. The list

Turning SAMP on the Digitakt opens a list; more turns and UP and DOWN move in it, YES takes, NO closes, nothing changes
before YES. With a trig held it has no YES or NO: each move locks the sample to the step at once, and letting go of the
trig closes the list [V in the emulator, both]. Ours does the same over our 64 slots (LEFT and RIGHT six at a time).

- Hooks: the SYN view's key handler (vtable slot 2, 0x401d4db8) and its knob handler (slot 17, 0x401d4df4, and the
  thunk pointer 0x401d4eb0 of the view's second base, by which knob turns really arrive).
- YES, or a move with a trig held, gives stock's own knob handler one turn whose size is the whole change (the call of
  0x4011364e at 0x400675be goes through smp_steps). So stock decides, as for any knob, whether it changes the sound or
  a held trig's lock.
- With a trig held stock keeps the YES key for itself: it never reaches the page's key handler [V].
- The list belongs to the track and the trig it was opened on: it closes when either changes, when another knob turns
  and when another page is opened.

## 4. Where the Digitakt still differs

- The list's banks (A to H, 1,024 slots; ours has 64) and its FUNC + YES.
- Its other machines (Werp, Stretch, Repitch, Grid, Slice), stereo samples, and sampling on the unit itself.

## 5. Checked offline (2026-12-22; SM10 af2f24d2...)

| check | result |
|---|---|
| verify_smp6 and verify_smp9 on SM9A | PASS: the sound bit for bit SM8A's; 24 reported positions equal to the engine's; a voice's end reported |
| scripts/sma_unit.py with SMC and SM9A | PASS, 20 of 20 (new: `heads`, the DSP's code reporting and the store's code collecting) |
| pack checks, quick brick check | all ok; 7 PASS, 0 FAIL, 5 SKIP |
| sm10-list.script and sm10-fine.script on SM10's own cold boot | the list, YES, NO, the lock, hundredths, FM Tone on track 2 as in stock |

The scan for GCC's bad copy (sma_unit.py, `codegen`) read the parameter rows as code once and flagged a pointer pair; it
now leaves that table out (eight rows, 0x2a0 bytes).

Only the unit can show: the playheads moving in real time (the walk's positions were written into memory by hand), and
what the redraws cost the UI.

## 6. On the unit (2026-12-22)

Read over USB (read-only). At rest, before any sample was sent: the build name SM10, no DSP fault, lookup entry
5 = 5, the engine armed, an empty library (as expected: SM06's and SM07's samples are not read). The main processor
idle in 91.2 % of the frames (SM07 at rest: 92 %) [V].

With seven samples in the library (the longest 324.7 s): all loaded, none failed, the step "done"; no fault [V]. The
page is drawn as in the emulator, the outline from the unit's own data [V: the panel read over USB].

A REV note on the 324.7 s sample with TUNE +41.7: the reported position went down by 2,612 frames a report (8 blocks),
10.20 frames an output sample; the knobs and the sample's rate give 10.21 [V]. (PLAY's values: 0 REV, 1 RLOOP, 2 FLOOP,
3 FWD.)

The owner heard nothing for a while: LEN was at 0, the engine refused the notes (9 started, 23 refused). Their words after
turning it up: "my bad. Yeah, it's looking good." **For the next build:** the page at LEN 0 looks like a whole sample with
its end line missing; it should say that nothing plays.

The library page was not opened first: the old samples.html was, whose sends SM10 refuses ("did not understand the
message"). samples.html now recognises version 8 and links to library.html.

A pattern with sample 1 (a kick, 44.1 kHz) every 0.5 s, watched for 50 s: 100 notes, handed to the 16 voices in turn, each
moving forward at 44,050 frames/s (median; 42,616 to 44,901, the spread is the reader's timing), none refused after LEN
went up; the notes played further into the sample as the owner opened LEN. Then, with a pattern running and the owner
in the list and pasting trigs: idle in 88.6 % of the frames, the UI task 11.2 % (at rest 91.2 % and 8.6 %) [V].
The page with several long playheads at once is not measured yet.
The owner on the feel, with the pattern running: "Feels quick."

Sample locks: the panel read "LOCKED TO THE STEP" with the list open on a held trig; then track 1 alone (its own SAMP 6)
played slots 6, 1 and 4 in one pattern (45, 11 and 18 notes in 10 s) [V]. Idle 88.5 % with the locks playing. No fault, no further
refused note (594 started).

The library page beside a running pattern: slots 5 and 6 swapped and one sample renamed (the catalog's seq 7 to 9) [V]; the pattern
went on, track 1 (SAMP 6) then playing the sample that is now in slot 6; no fault, no refused note (1,099 started). The
owner: "it's instant! beautiful". Adding a file while a pattern plays is not tried yet.

A file of 179.6 s (15.8 MB) sent while the pattern played: loaded, none failed; the owner: "big file added no problem". An LFO on
TUNE: "ok"; the frame's TUNE moved between 59.59 and 70.41 [V]. A held chord of open hats with the pattern: up to 12
voices at once, no fault, no new refused note (2,205 started), idle in 92.2 % of the frames with the LFO page shown [V].
Editing the chord's notes in the note edit: "no problem". A loop mode with the playheads shown: the owner, "loop: ok".

Switched off in the middle of a send, after saving the project, and on again: the owner, "worked flawlessly!" Read during
the next send: the catalog is the one from before the cut (seq 10), no slot failed its check at power-on, and the send ran at
about 425 KB/s [V].

**So the whole sitting of TESTS.md held on the unit (2026-12-22), SM08's and SM09's parts included.** What it leaves for the
next build: the page at LEN 0 should say that nothing plays.
