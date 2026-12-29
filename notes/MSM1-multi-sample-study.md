<!-- SPDX-License-Identifier: GPL-2.0-or-later -->
# MSM1: the multi-sample machine, study and design (24 December 2026)

The owner, 24 Dec 2026: a multi-sample machine for 0.7, "with a goal to have a working syx I can flash ... Load
management likely gets trickier from here." One sound made of many samples: a piano sampled every few keys, and
equally a drum kit on one track, each key its own sample. Decided before (16 and 22 Dec, notes/SMP5): mono; put
together only in the browser; an SFZ file with its audio files is a multi-sample pack; the words are "multi-sample"
and "multi-sample pack"; the machine is called MULTI.

Marks: **[verified]** read in the bytes or run here; **[inferred]**; **[unit]** only the Digitone can show it.
Section 9 is what was built.

**State (29 December 2026): released in 0.7.0 (DW70).** The machine on 0.7's storage is section 11, the library page and its editor section 12. Sections 1 and 2 describe 0.6's catalog, which 0.7 has replaced (notes/SMP16).

**28 December 2026: the owner brought it back** ("it would actually make a lot of sense to have the multi-sampler because you know we need a lot of samples for multi-samples and we already have
that room ready") and asked which machine is the easiest for 0.7. Section 10 checks this design against today's engine and store. Building it waits for their yes.

**Status from 25 to 28 December 2026: on hold.** The owner: "let's wait for the improvements to the sampler machine before we reconsider this multisampler thing. maybe we just do timestretch for 0.7."
MS01 was never played and is not to be flashed. Nothing below is withdrawn. When the machine is taken up again: 0.6.1 replaces the
catalog this design sits on (sections 1 and 2), so the store and the page move to 0.6.1's library first (notes/SMP15 section 5); the
zone choice, the frame's words and the engine (sections 3 to 7) do not depend on the catalog; every [unit] point of section 9 is open.

## 0. Answers in short

| question | answer |
|---|---|
| 1. How the library grows | A second kind of slot: **20 multi-samples beside the 64 samples**. A multi-sample is one piece of the sample memory, its zone table in front of its sound. Costs nothing in the DSP's directory, nothing more on the +Drive than its own bytes, and loads at the speed samples load today. |
| 2. A library filled on 0.6 | **Read as it is.** The catalog keeps its place, size and version; the multi-samples use 960 bytes of it that 0.6 leaves zero. Nothing is sent again. |
| 3. Where a note picks its zone | **On the main processor**, in the frame that starts the note; the DSP plays the zone it is told. P-locks on the multi-sample, chords and voice stealing work as for SAMPLER; with portamento the zone is the target note's. |
| 4. SFZ | The Tonverk's subset and five more opcodes (table in section 5). What is left out is listed on the page before anything is sent. |
| 5. Name and page | **MULTI** in MACHINE SEL. SAMPLER's page with a map of the zones in place of the waveform. Knobs TUNE, PLAY, MULT, STRT, LEV; LEN and LOOP are left out. |
| 6. Cost | **A MULTI voice costs what a SAMPLER voice costs** (the same loop, measured). A note's start costs about 300 instructions more than a sounding block. 16 of them are 16 SAMPLER voices: 60 % typical on the unit. |

Velocity layers are in the first version, and so are round robin and random choice (section 3).

## 1. How the library grows

Today [verified, notes/SMP10]: 64 slots, a 20,480-byte catalog in two copies on the +Drive, a pool of 400 MB that
mirrors the DSP's sample memory, and a DSP directory of 8 words a slot. A 0.6 library takes one stream and one
check a sample at power-on.

| | A: more slots (say 1,024), a multi-sample is a list of slots | **B: a multi-sample is one object** | C: slots with a group and key range each |
|---|---|---|---|
| DSP directory | 32,776 bytes (8 words x 1,024); fits the pool's 64 KB head | **0 bytes** (the DSP needs no list, section 3) | as A, and the DSP must search it at every note |
| catalog on the +Drive | 311 KB a copy (48 + 256 bytes a slot): it no longer fits the 64 KB in front of the data, so the layout moves and **a 0.6 library must be converted** | **20,480 bytes, unchanged** | as A |
| a change (a commit) | 311 KB written instead of 20 KB | 20 KB, as today | as A |
| power-on | one check and one entry a sample: over a thousand steps where the plan holds 500 today; about 0.5 s of directory frames more | one stream and one check a multi-sample | as A |
| a piano of 88 samples | 88 slots, 88 sends, 88 names in SAMPLER's list; a send cut half way leaves half a piano | **one slot, one send; whole or not there** | as A |
| removing or moving it | 88 changes | one | 88 |
| limit | slots | **20 multi-samples** (the room the catalog has) | slots |

B is the design. A multi-sample is an **extent** of the pool: 64 bytes of header, 32 bytes a zone, then each zone's
frames on a 512-byte boundary (tools/dspsplice/src/msm/msm_eng.h has every field). To the store it is a sample
whose "frames" are the extent's 16-bit words: the same PUT, WRITE and END, the same sum checked by the DSP after
loading, the same MOVE. So the zone table is checked, streamed and moved with the sound it describes.

**Where the 20 come from.** The catalog's entries are 48 bytes from byte 64; slot 65 would lie at byte 3136, where
1.0 keeps 960 zero bytes up to the outlines at 4096. 960 / 48 = 20 entries, slots 65 to 84 [verified, store.c 1.0
and notes/SMP10 2]. A multi-sample has no outline in the catalog: the unit's picture of it is its zone map.

**Load time.** Unchanged: a load is its bytes. Measured on the unit (notes/SMP8 8): 99.1 MB in 20 to 23 s, the
+Drive at 13 to 14 MB/s and the link at 9 to 11 MB/s, one after the other. A piano of 60 MB adds about 13 s to
power-on, like 60 MB of samples [inferred from those figures]. Each multi-sample's header (at most 16.5 KB) is then
read once more from the +Drive into the main processor's memory: one read each [verified in the harness; the time on
the unit is [unit]].

**What 20 means.** 400 MB is about 70 minutes of mono sound. A piano every three keys with three velocity layers
is 60 to 80 MB; a drum kit a few MB. The pool fills long before 20 pianos. Many small multi-samples could reach 20
first; a larger catalog would then be a format change of its own.

## 2. A library filled on 0.6

- **Up:** nothing to do. The catalog's magic, version, size, place and checksum rule are 1.0's; entries 65 to 84
  read as unused in a 0.6 library because they are zero there [verified: store.c 1.0 zeroes them at CLEAR and
  never writes them].
- **Back down to 0.6 with multi-samples on the +Drive:** 0.6's store accepts the catalog (same version, the
  checksum covers all 20,480 bytes), plays the 64 samples, and writes the multi-sample entries back unchanged at
  every commit, because it keeps the whole catalog in memory [verified in store.c 1.0: `copy8(CAT, ...,
  CAT_BYTES)` at power-on, `commit()` writes CAT whole]. 0.6 does not know their extents: a sample added there
  could be placed over a multi-sample. To make that unlikely the page puts multi-samples at the top of the pool and
  0.6's page fills from the bottom (it takes the smallest gap that fits, which is the space after the last sample
  until the pool is nearly full) [verified in smplib.js `planPlace`]. A multi-sample written over fails its sum at
  the next power-on of 0.7 and is left out, by itself; the page says so.
- **"Empty the library" on 0.6** also empties the multi-samples (it zeroes the catalog from byte 16).
- **A move of a multi-sample that a power cut interrupts** is finished by 0.7 at the next power-on, as a sample's
  is. 0.6 does not finish it (its check of the mark knows slots 1 to 64 only) and its next load clears the mark:
  that multi-sample is then lost. So a move should have ended before 0.6 is flashed back [found by the second
  reviewer, read in store.c 1.0].
- **Projects are not the library.** A sound of the MULTI machine has type 6. 0.6 (and Elektron's OS) open it as FM
  TONE and nothing else changes, but a project or sound **saved** there keeps FM TONE: the track does not come
  back as MULTI on 0.7 [inferred from 0.6's load bound, notes/JN1 5].
- Both directions of the library are run in the harness with the two stores' real code (section 9, `carry`).

## 3. Where a note picks its zone

**The DSP cannot hold the choice.** The sample engines' proven code place (place C, 8,192 bytes) had 2,214 bytes
left after 0.6. A zone lookup written for the DSP in C (directory, key map, velocity scan) made the engine 9,024
bytes, and 8,632 after tightening: 440 bytes too many [verified, the linker's message]. With the choice on the
main processor the engine is 7,778 bytes, 414 left (after the second reviewer's checks; 7,630 before them). The main processor has 970 KB of room for mods and already
holds what the choice needs.

**What the main processor knows at that moment** [verified in the decompiled frame handler 0x40025e36]:

| | where |
|---|---|
| the voice's target note (before portamento, pitch bend and pitch modulation) | 0x8000dda0 + 4v, the note in the upper half, **plus the sound's own transposition** (the sound's byte 0xe5, -60 to +60, in the voice's machine record at 0x80007677 + 0x99v): stock adds the two before the glide |
| the note the DSP is sent (after them) | 0x8000dd60 + 4v, in the frame at byte 2 + 2v |
| its velocity | 0x8000dd40 + 2v, in the frame at byte 0x34 + 2v |
| which voices start a note in this frame | the frame's word at byte 0x22, a bit a voice |
| the voice's machine type, its knobs with their p-locks and modulation | as for SAMPLER (store.c `knobs`) |

**How it goes.** The store already rewrites a SAMPLER voice's eight knob words in every frame at the driver's
entry. For a voice of type 6 it writes: TUNE, STRT and LEV as SAMPLER's; and, settled in the frame that carries the
voice's trigger, the play mode, the extent's place in the pool (two words) and the zone's number. The DSP reads
those at the trigger, checks every address against the extent and the extent against the pool, and plays. The
frame's own note word keeps driving the pitch, so portamento and pitch bend sound as on any track.

The key is the note that sounds: target note and the sound's transposition together. (The first build of this
took the target note alone; the second reviewer found the transposition in the stock handler. A transposed piano
would have played the wrong zones stretched.)

**The choice** (store.c `msm_pick`): from the key map's first zone for the key, the first zone that holds the key
and the velocity, whose turn it is in its round (a counter a key and multi-sample) and whose share of a random
number it is; if none passes those two, the first that holds key and velocity, so a note is never silent because
of a pack's round-robin mistake.

| | what happens |
|---|---|
| p-lock on MULT | each voice's row has the locked value, as SAMP's has: a different multi-sample on any step [same path as SAMPLER's sample locks, held on the unit 22 Dec; MULT's own [unit]] |
| LFO on MULT, TUNE, STRT, LEV | the same sum of raw knob and stock's modulation as SAMPLER's |
| chords | each voice has its own key, so each note its own zone |
| voice stealing | a stolen voice gets a new trigger and a new choice; nothing is kept from the old note but the round-robin counter |
| portamento, slides | the zone is the target note's; the pitch glides from the old note as the frame's note word does. The zone does not change during a glide |
| the note without a new trigger (legato) | keeps its zone |
| a voice whose track changes machine while it sounds | goes on with the old zone's sound until its next trigger |

**Not there:** crossfading between two velocity layers or two zones (one voice reads one zone; two would be 1.4
points a voice), release samples, and keyswitches.

## 4. Velocity layers, round robin, random: in the first version

The frame has carried each voice's velocity since stock [verified, notes/SF01 8a and the handler]. A layer is one
more comparison at the note's start on the main processor. Without layers a piano pack with three of them would
import as three zones on every key of which only the first could play, which is the cheap version. Round robin and
random are a counter and a random number in the same routine; drum packs use them, and the Tonverk reads them.
All three are zero cost while a voice sounds.

## 5. SFZ

Read first: the Tonverk's own list (its manual's appendix E, OS 1.5.0, read on an unofficial copy of the manual at
knobwerk.com on 24 Dec 2026). A pack that loads on a Tonverk should load here.

| | read | notes |
|---|---|---|
| headers | `<control>` `<global>` `<master>` `<group>` `<region>`; `<curve>` skipped | `<effect>`, `<midi>`, `<sample>` (audio inside the file): reported, the file still loads without them |
| control | `default_path`, `note_offset`, `octave_offset`; `#define` and `#include` of a file in the pack | others reported |
| the zone | `sample`, `lokey`, `hikey`, `key`, `pitch_keycenter`, `lovel`, `hivel` | notes as numbers or names (C4 = 60). A pack with root notes and no ranges gets its ranges from the nearest root, as the Tonverk plays it |
| pitch and level | `tune`, `transpose`, `pitch_keytrack`, `volume` | more than the Tonverk reads. `pitch_keytrack` any value (0: every key the same pitch) |
| playback | `offset`, `end`, `loop_mode` (`no_loop`, `one_shot`, `loop_continuous`, `loop_sustain`), `loop_start`, `loop_end`; loop points from a WAV file's own `smpl` chunk | a loop runs until the track's amp envelope ends the note: `loop_sustain` plays as `loop_continuous`. No crossfade at the loop |
| alternation | `seq_length`, `seq_position`; `lorand`, `hirand` | |
| left out, reported | `trigger=release` and other triggers (the region is skipped), `loop_crossfade`, `pan` (mono), every envelope, filter, LFO and effect opcode (the Digitone's own do that for the whole sound), keyswitches (`sw_*`: regions that need a switch other than the default are skipped), `off_by`/`group` chokes, `xf*` crossfades | the page lists each opcode it met and did not use, with a count, before sending |

Audio: whatever the Sample Library reads; each file mixed to mono, 16-bit, at its own rate. A looped zone is cut
after its loop's last frame and that frame's successor is a copy of the loop's first, so the engine's
interpolation meets no step at the turn and the loop's length is exact.

Without an SFZ file the page builds the pack from the files' names: a note name in a name (PIANO C3, KICK_F#1) is
the zone's root and the ranges go to the nearest root; files without one get a key each from C2 up, in the order
dropped. That is the drum kit on one track.

## 6. The machine and its page

- **MACHINE SEL:** MULTI, after SAMPLER and before MIDI. The track's label MLT. Machine type 6.
- **Its page** is SAMPLER's layout [same routines, notes/SMP11]: TUNE and PLAY and MULT above, STRT and LEV below,
  the LEVEL knob at the left. Where SAMPLER shows a waveform, MULTI shows **the zones as a map**: keys from left to
  right (from the lowest key any zone has to the highest), velocity from the bottom up, a box a zone. The zones the
  shown track's voices are playing are filled. A multi-sample that cannot sound says why, as SAMPLER does.
- **Turning MULT** opens the list SAMPLER's SAMP opens, over the 20 multi-samples: YES takes, NO closes, a held
  trig locks at once.

| knob | SAMPLER | MULTI | why |
|---|---|---|---|
| TUNE | yes | **yes** | moves every zone's pitch; the zone chosen stays the key's |
| PLAY | REV, RLOOP, FLOOP, FWD | **the same and AUTO** (default) | AUTO plays each zone as its pack says: once, or round its loop. The other four force one way on every zone |
| SAMP | a sample | **MULT: a multi-sample** | by name, lockable per step |
| STRT | yes | **yes** | the same share of each zone's length |
| LEN | yes | no | every zone has its own end; the amp envelope shortens a note. It would also bring back "LEN 0: no sound" |
| LOOP | yes | no | every zone has its own loop point |
| LEV | yes | **yes** | on top of each zone's own level |

The Tonverk's Multi Player has TUNE and a vibrato (VIBR, SPD, FADE) and nothing else on its page [the same
manual, A.2.2]; the Digitone's LFOs on TUNE do the vibrato.

Five parameter rows of its own, 0x15d to 0x161 (0x162 to 0x164 kept), on sound slots 25, 26, 28, 29 and 32, under
WaveTone as SAMPLER's are; smp.s answers the same hooks for type 6. The sound's type byte holds 6; Elektron's own
OS opens such a sound as FM TONE, as it does SAMPLER's [inferred from notes/JN1 5: its bound is 4].

## 7. What a voice costs

In sharcvm (tools/dspsplice/verify_msm1.py, `cost`), 16 voices each, the same frames [verified]:

| | instructions a block |
|---|---|
| 16 SAMPLER voices sounding | 286,324 |
| 16 MULTI voices sounding | 286,423 (6 more a voice) |
| a SAMPLER note's start, more than a sounding block | 485 |
| a MULTI note's start, more than a sounding block | 306 |

(The final engine, MS1A `abedfe0b`. A start's figure moves with where the old note stood; both are a few hundred.)

A MULTI voice is SAMPLER's render loop with one more multiplication a block. The budget's light voice (1.0 point,
about 3,800 instructions a block and two new lines of sample memory) holds with room: a SAMPLER voice
measured 0.7 points on the unit. A start reads four words of the header and eight of the zone, two or three
memory lines, once a note.

On the unit that means 16 MULTI voices are 16 SAMPLER voices: 60 % typical, 66.9 % at most on 22 Dec with all
effects on [the figure is SAMPLER's; MULTI's own reading is [unit]]. What sharcvm cannot show is the wait for sample memory:
a drum kit read from sixteen far places at once reads no more bytes than sixteen samples do, so no difference is
expected [inferred].

On the main processor a note's start costs one pass over the zones of one key, at most 64 entries, in the frame
interrupt; the page refuses a pack with more candidates than that on one key (figures in section 9).

## 8. Other projects

Looked for multi-sample work on the Digitone II on 24 Dec: `vendor/dn2mk2-firmware`, `vendor/dn2_firmware_explore`
and upstream elekloader's docs and examples hold nothing on zones, key maps or SFZ [verified by search; dn2mk2 at
bd96621a]. Upstream's sample machines are on the Analog Rytm and play one span of one sample. Nothing was taken
from an AGPL project.

The owner's plan (17 Dec) is to move the sample machines onto upstream's machines-dn2 once its fit is checked.
MULTI is built the way SAMPLER is so that 0.7 is one family on one code base; the choice on the main processor
does not depend on which dispatcher calls the DSP's code.

## 9. Built: MS01 (24 December 2026)

**MS01** = DW7T's parts with MULTI: `out/MS01/MS01.syx`, sha256 `c12069eb622fee5c9653f2a0b31f180f47ed4279efc0b6bcc90998dad621a231`,
made by `scripts/pack_build.py MS01` (19 checks of 19). Handed over in `out/device-tests/sampler/ms01/`. **Not played.**

| part | what | where |
|---|---|---|
| DSP | recipe **MS1A**: RC6A with the engine's source replaced; section 7 `abedfe0b...`. Place C 7,778 B of 8,192. Lookup entry 6 = 5 | `tools/dspsplice/src/msm/` (`smp_eng.c` = 0.6's with `#ifdef MSM` parts, `msm_eng.h` the extent's format), `build.py` `msm_recipe` |
| the store | `sample-store` 1.1-ms1 (`06a69c04ce14` with the test messages, `b80bb350f5d9` without) | the fork's `examples/multi-sample-store-dn2/` |
| the machine | `sample-machine` 1.1-ms1 (`53b41e9ac412`) | the fork's `examples/multi-sample-machine-dn2/` |
| the page | Sample Library with a Multi-samples section, USB version 9, serves a version 8 unit too | `tools/patcher/web/msm*.{js,html,css}`, staged by `msmstage.mjs` into `out/patcher/web-ms01/` |
| link records | MSA (public form), MSAT (with the test messages; MS01 uses it) | `scripts/msa_build.py` |

0.6's files are untouched: RC6A, DW07 and DW7T rebuild to their sha256 (`a7c26790`, `7014b16e`, `9336249e`).

### The extent (what the page writes and the DSP reads)

16-word header (magic 'DWM1', minor version, zones, extent bytes, name), then 8 words a zone: keys and velocities
with the loop flag; the sound's offset (a multiple of 512); frames; the rate as a float (sample rate, root, fine
tuning and tracking folded in); round-robin place and length with the random share; the level as a float; the
loop's start; how far the pitch follows the key. Then the sounds. A looped zone ends one frame after its loop's
end, that frame a copy of the loop's first: the engine's interpolation reads it. `msm_eng.h` has the words.

### Checks, all on the final bytes [verified]

| check | result |
|---|---|
| `tools/dspsplice/verify_msm1.py` (the engine in sharcvm against RC6A and a float32 model) | PASS. RC6A's other code blocks the same; with no MULTI voice every output and every memory word as RC6A's; 13 play cases bit for bit (once, loop, reverse, start, fixed pitch, half tracking, moving TUNE and LEV, retrigger into another zone, three voices, two with a SAMPLER voice); at the pool's far end; 22 ways of a bad extent or zone all refused silently and counted; playheads |
| the join's own suite on MS1A, ten parts (`verify_join`) | PASS: SAMPLER, the drive, the effects as in RC6A |
| `tools/dspsplice/audit.py` | no findings (22,171 instructions of ours) |
| `scripts/msa_unit.py` (the store and the page's code in digikit's ColdFire, MS1A in sharcvm): 0.6's cases | PASS, 20 cases (the library, the loader, power cuts, the guard, knobs with p-locks and modulation), as 0.6's store |
| the same, the multi-sample cases (`SM_UNIT_ONLY=multi`) | PASS, 10: put, the choice (key, velocity, forced play mode, round robin, random, the sound's transposition, p-lock and modulation of MULT), what the DSP then plays, move, swap, rename, remove, a bad header, bad floats in a zone, a power cut in a move, the worst frame |
| `tools/patcher/web/test_msm_unit.mjs` (the page's own code against the unit's code) | all passed |
| `scripts/msa_carry.sh` (0.6's store and 0.7's on one +Drive) | six phases passed: 0.7 reads 0.6's library untouched; 0.6 keeps a multi-sample's entry and sound through its own writes; back on 0.7 it plays; 0.6 can put a sample over it; 0.7 then leaves it out by itself |
| `node test_msmsfz.mjs`, `test_msmlib.mjs`; 0.6's `test_library.mjs` | 17, 107, 85 passed |
| `scripts/msa_rows.py MS01` (the OS's own routines asked in the booted build, against DW04) | PASS: 3,030 answers for the five stock machines unchanged; SAMPLER has its seven rows, MULTI its five, neither the other's; Reload Page gives them 5 and 6 |
| emulator walks on MS01's cold boot (`scripts/ms1_walk.py`) | MULTI: MACHINE SEL, the page with its map and the playing zones, the name with SYN held, every knob, the list with YES and NO, an empty slot (21 screens), LFO DEST (Tune, Play Mode, Multi-sample, Start, Level). SAMPLER's own walks: the list 7 of 7 screens and the LFO DEST list 13 of 13 identical to DW7T's; the name walk identical but MACHINE SEL (one more entry) and one row of the header's scroll in one transient screen |
| `scripts/msa_page.py` | 16 pictures of the page's states drawn by the real code |
| quick brick check | 7 PASS, 0 FAIL, 5 skipped (the quick mode's) |
| the page in a browser against the stand-in (`?demo`) | no console error; an SFZ pack and a drum kit without SFZ imported, reviewed, sent, renamed, swapped, removed; a 0.6 stand-in served |

The main processor's work in a frame, counted in the emulator (instructions in the frame hook): no sample voice 510;
16 SAMPLER voices 3,439; 16 MULTI voices sounding 4,143; 16 MULTI notes starting in one frame, each trying the
limit of 64 zones, 27,762 (1,476 a note). A real start tries one to a handful. The frames come 1,501 a second
(notes/SMP9); what the worst case is in time is [unit], and it needs 16 voices on packs built to the limit.

### The second review

One reviewer read the store, the machine, the DSP engine and the page's writer, for the rule on what
writes the +Drive. No way to damage the +Drive or to change a stock or SAMPLER sound was found. Found and fixed:
zone floats unchecked in the DSP and the store (a NaN rate passed `>`); the zone's number unchecked against the
header; a window in SWAP where a frame could name the wrong table; the zone chosen without the sound's
transposition; `smp_owner` and `smp_rowtype` not keeping the two machines' rows apart; a header read error hidden;
the list staying open across a machine change; the map not clamped to its box; the round-robin counter 8 bits wide.
Left as they are and written down (section 2): the move cut by power and then 0.6; a MULTI sound saved on 0.6.

### Only the Digitone can show [unit]

- that it starts and that 0.6's sounds are the same by ear;
- the sound of MULTI: zone changes, loops, layers, round robin;
- the load with many MULTI voices, and a frame with many notes starting;
- the page's map lighting up in real time and what its redraws cost;
- MULT's p-locks and the LFO on it; portamento across two zones; chords from a MIDI keyboard;
- the new page over real Web MIDI; a large multi-sample's send and its load at power-on;
- a project with MULTI tracks saved and loaded; a real power cut.

### Chosen without asking (say if one is wrong)

The names MULTI and MLT, MULT for the knob; 20 slots; AUTO as PLAY's default; no LEN and LOOP; the nearest-root
rule for packs without key ranges; multi-samples at the top of the sample memory; the 64-zones-a-key limit.

### For the join with the time-stretch machine

Both sides made 1.1 variants of `sample-machine` and `sample-store`
from 1.0; mine keep every change inside `#ifdef MSM` or in functions of their own. Place C has 414 bytes left:
a later feature of the sample engines needs a new, probed code place.

## 10. 28 Dec 2026: does it fit today's base? (RV06: 0.7's storage and the new reverb)

The owner asked which of time stretch, granular and multi-samples is the easiest for 0.7. Tried, not estimated.

**The engine: fits, and plays.** A trial recipe MU0A = RC9E (RV06's engine) with MULTI, in `out/0.7/fit/` (not in `build.py`, not packed, not for the unit); section 7 `2b234f33...`. [verified, sharcvm]

| | |
|---|---|
| place C (the sample engine) | 6,882 bytes of 8,192: 298 more than RC9E. December's form, all of it in place C, would need about 190 bytes more than there is |
| place D (0x200c2000, our sample engine ran there on the unit in SM04) | 1,726 bytes of 8,192: a note's start, `msm_start`. **STRETCH's engine has 8,056 bytes in the same place**: one of the two moves when STRETCH comes |
| state | 192 bytes in SmpSlot's unused voice records (0x2e5e10), where MS01 had 128: one more word a voice, the place its directory entry named at the start, so that a voice fades out when the loader takes its multi-sample away, as SAMPLER's do |
| how the frame names it | word 3 the directory entry (1024 to 1151), word 2 the zone. MS01's pool address in words 2 and 5 is not needed any more |
| section 9's cases against the model, loops as RC8A has them | all pass: 13 plays, a multi-sample 288 MB into the pool and one at its very end, 21 refusals, playheads |
| SAMPLER on it | `verify_join` parts smp, far, heads, dir, cycle: pass. A MULTI voice costs 6 instructions a block more than a SAMPLER voice (288,538 against 288,438 for sixteen) |
| start-up code | instruction for instruction RC9E's, which starts on the unit; `legal.py` clean |

`python3 out/0.7/fit/fit.py` builds it; `mu0_play.py` and `mu0_join.py PART` are the checks.

**The store: has the room.** The index knows kind 2, a project's list keeps records 1024 to 1151 for multi-samples, the DSP's directory the places for them (notes/SMP16 sections 3, 6 and 9): **up to 128 a project** where MS01 had 20 in all. The zone tables
(20 KB each) and key maps lie in the store's own 16 MB region, which is free from 0x46e60000 on [verified in store.c].

**What has to be done**

| part | what |
|---|---|
| store | take kind 2 in (PUT, END, ASSIGN), load it as a sample is loaded, read its zone table back; `msm_pick` and the frame's words from MS01 as they are; the stamp in presets and kits for type 6, as type 5 has it. It writes to the +Drive: a second reviewer |
| the unit's pages | MULTI in MACHINE SEL, its page, MULT with the new list (banks, the +Drive); rows, names and hooks from MS01 |
| the library page | the import (SFZ, or names and keys from the file names: `msmsfz.js`, `msmlib.js` with 124 tests) in the new page's look; multi-samples in its folders |
| DSP | the trial as a recipe, the checks as a `verify_` script |
| sections 1 and 2 above | fall away: no 20 slots in 0.6's catalog, no carrying over |

Only the last step needs the Digitone. What only it can show is section 9's list.

## 11. Built again: MS02 (28 December 2026)

**MS02 stopped on the unit the same evening, in the new reverb, before MULTI had played a note** (notes/MR04 section 14). **MS03** is the same machine on DW08's engine: recipe **MS3A** = RC8A with `SMP_MULTI` and `multi_fill.s` (the reverb file's copy loop, in place D), section 7
`f387bc9febfd...`, `STAB['MS03']`, sha256 `52c9c1b6aab8276616b61d80ee63330af08303860420abdb8f42b9b04c94645b`: 14 of 14 parts against RC8A, no instruction of the start-up differs, the audit has no findings, the mods are MS02's with DW08's morph-names. On the unit since 28 Dec, 22:34: it starts, loads its samples and SAMPLER plays (the owner: "It plays"). **22:52: "talking keys works!" [unit]**: sent from the page over Web MIDI (1,468,416 bytes in five seconds), in the sound memory a second later, and the voice says the right words: zones by key and velocity, turns, chance and a loop work on the hardware.
Then KIT as a multi-sample, "voice mgmt works perfect", and STRUCK STRINGS (24.8 MB) sent at about 280 kB a second and loaded, both while a pattern played.

**The load [unit]** (28 Dec, 22:59, `out/device-tests/sampler/ms03/unit/2026-12-28-load.txt`): the owner's pattern with KIT on MULTI, fifteen of the sixteen voices MULTI's and one SAMPLER's, short drum hits: **typical 56.6 %, 95 of 100 blocks under 58.8 %, highest 62.2 %** (two readings of 4,000 blocks, the same). 0.6 with samples lay at 50 to 60 % typical and 66.9 % highest.
At 23:08, the heavier pattern (`2026-12-28-load-strings.txt`): five-note chords of STRUCK STRINGS, 18 steps long, with drums, synths, compressor and reverb,
fourteen of the sixteen voices sounding: **typical 62.1 %, 95 of 100 under 65.1 %, highest 68.8 %**. The long notes are the dear case, and it is inside the budget.
At 23:23 the owner: "this whole thing seems super stable. been jamming 1hr and using a lot of features"; the fault record was empty, 12,704 notes had started since 22:34, nothing had stopped.
At the first reading 2,363 notes had started, 122 were refused: keys the kit has nothing on, as it should be. What follows holds for both.

The owner, 28 Dec: "Build MULTI". It is 0.7's one new machine. **MS02** = RV06 (0.7's storage, the new reverb) with MULTI: `STAB['MS02']` in `scripts/pack_build.py`, sha256 `456309c71906be116704598d5512d7d34c24a73935300abb3c5a9436192ac9fe`. For the owner's unit only: it answers the test
messages. Its public twin is the same with ('SMH', SM_MODS) in place of SMHT and without the alarm log.

| part | what | made by |
|---|---|---|
| DSP | recipe **MS2A** = RC9E with `SMP_MULTI`; section 7 `03aef20ac320697d20e4fe41379c33d0e7999faabead14b4abf13f59b124f8ea`. Place C 6,882 of 8,192 bytes, `multi.c` (a note's start) in place D 2,066 of 8,192. State: 240 bytes at 0x2e5e10, in SmpSlot | `tools/dspsplice/build.py MS2A` |
| store, machine | `sample-store` **1.3**, `sample-machine` **1.3**; link records SMH (public), SMHT (test messages), SMHU (1 MB of sound memory, for the tests). 1.2's sources stay in `out/SMG/src/`, and `scripts/sme_build.py` still gives its two files byte for byte | `scripts/mu_build.py` |
| start-up | `boot-mark` 0.6: "0.7" | `scripts/bm4_build.py` |
| page | the Sample Library with multi-samples, staged into `out/patcher/web-ms02/`: `drivelib.js` (version 11; serves a version 10 unit without them), `packfiles.js` (files to a multi-sample), `msmsfz.js`, `drive.js` | `node tools/patcher/web/drivestage.mjs` |

### How it differs from MS01

- **A multi-sample is an entry of the library** (kind 2, notes/SMP16 3): in a folder, named, moved, deleted like a sample. Its frames are its 16-bit words, its `hz` the number of zones, its id the CRC-32 of all of it. One piece on the +Drive and in the
  sound memory: the table in front, the sounds behind (section 9's format, `src/smp/multi.h`; the zones' offsets are multiples of 512).
- **127 slots for each project**, beside SAMPLER's 1,016: n = 1024 + slot, records 1025 to 1151 of the project's list. They travel in the project's file, in presets and kits as SAMPLER's do; samples and multi-samples keep to their own slots.
- **MULT's word**: the slot in the high byte, bank 8 (0x0108 is slot 1); with bit 7 a library number. SAMP and MULT are the same word of a sound: each machine reads the other's as a slot of its own.
- **Directory entries** 1025 to 1151 of the DSP's 1,152 name the pieces; 1024 is the one multi-sample heard without a slot. A voice's row: the entry in word 3, the zone in word 2. A voice fades out when its entry goes, as SAMPLER's do.
- **The zone** is chosen in the frame interrupt as in MS01 (section 3), from the piece's table, which the store keeps when its first sectors go by on their way to the DSP: 128 tables of 20 KB from 0x46e80000, key maps, round-robin counters.
- STRT is to the nearest frame, and at the zone's end 32 frames are left to play (SAMPLER's rule since RC8A).

### What is loaded when

1. A sample that is listened to (under SAMPLER's browser bar: its first seconds; or named by a sound without a slot), if there is room for it. 2. The project: the playing kit's, then the slots in order. 3. A multi-sample that is listened to; it is loaded
whole, or no zone could be chosen. If 1 finds no room, or had to give way to a slot, the slots come first, once, and it has a last try after them. So each is tried a limited number of times, whatever the voices ask for meanwhile.

Listening never takes anything from the project: no sample is thrown out or moved for it ("NO ROOM TO HEAR IT"), and it gives way when a slot needs the room. The loader looks itself where the browser's bar is, and ends a load nobody waits for any more; a sound that found
no room is asked for again once a second. While a long load runs, a transfer's end, names, slots and the screen's waveforms do not wait for it.

**The list follows its project.** When a project is loaded, the OS writes its name, then calls us with its list, then writes a whole working copy, and only then its slot number [verified: digikit, `WATCHW` in `scripts/sm61_watch.py`]. A list saved under
the project before would be read from the file again after a power cut, without the slots changed since. So the store compares before every transaction and all through a load (`act_follow`). Between the list and the slot number it is saved as no project's (`act_hold`), or it could
be taken for the list of another project with the same name. The price: when the slot number stays the same (the same project loaded again), slots changed in the first ten seconds are lost if the power goes in just those.

### Keys

The Digitone calls MIDI note 60 C5 [verified, its TRIG page in the emulator]; SFZ and most packs call it C4. Files are read the packs' way ("PIANO C4" is note 60), and the page names keys the Digitone's way.

### Checks [verified, on the final files unless said]

| check | result |
|---|---|
| `verify_join.py MS2A` (sharcvm) | 14 of 14 parts: SAMPLER, drive, effects as in RC9E; MULTI's 13 plays bit for bit, 288 MB into the pool, its refusals, 120 starts at a zone's end, voices fading 25 blocks after their entry goes; a start's 15 reads of outer memory all by the hand-written copy |
| cost | 16 MULTI voices 288,541 instructions a block, 16 SAMPLER voices 288,438 (before the last change to a note's start) |
| start-up code | `startcode.py MS2A RC9E`: 0 instructions differ; `legal.py` clean; `missflow.py` clean; the audit's only two findings are the reverb's known interrupt-mask lines |
| `scripts/mu_unit.py` | 19 cases: the store's own code with a +Drive and a DSP; power cuts at every write, also in the middle of a long load; 1.2's store on the same +Drive and back; the loader stopped anywhere, and random sessions in a tiny memory (several seeds each) |
| `scripts/sme_unit.py` | SAMPLER's 27 cases |
| the frame interrupt, instructions | no sample voice 565; 16 SAMPLER notes 4,277; 16 MULTI voices sounding 4,022; 16 MULTI notes in one frame 7,442; the same, each trying 64 zones, 27,478 |
| `scripts/mu_page.py`, `sme_page.py` | the pages by their own code; SAMPLER's 31 pictures pixel for pixel 1.2's |
| `scripts/msa_rows.py MS02` | 3,030 answers of the booted OS for the five stock machines unchanged; SAMPLER has its seven rows, MULTI its five |
| the real OS in digikit, a +Drive with samples and multi-samples (`scripts/mu_card.py`, `sme_boot.py`, `hot_walk.sh`) | a cold start; `scripts/ms2-multi`, `ms2-drive`, `ms2-lfo`, `ms2-dest`, `ms2-project.script`: MACHINE SEL, the page, the knobs, the list, the browser, the LFO's destinations; a project saved, a new one (empty slots), the first loaded again |
| the page | `test_drivelib.mjs` 96, `test_packfiles.mjs` 16, `test_msmsfz.mjs` 18, `test_msmlib.mjs` 107, `test_library.mjs` 85; `test_drive_unit.mjs` 35, the page's code against the store's real code, every fifth answer lost |
| `pack_build.py`, quick brick check | every pack check; 7 PASS, 0 FAIL, 5 for the full run |

### The second review

One reviewer read the store, the machine, the engine and the page's writer, then twice more what was changed for it. Nothing was found that loses, overlaps or damages an entry on the +Drive or a project's file. Found, most of it shown by runs, and mended; each is now a
case of `mu_unit.py`:

- after 128 different multi-samples in a session every further one was called damaged (no table was given up);
- the browser's bar on a multi-sample could unload the whole project to make room, or leave slots at NO ROOM;
- a sound that names a sample that is gone, or two tracks that name two multi-samples without a slot, kept the loader starting over for ever; in the first correction so did a slot and a sample that is listened to;
- a transfer's end waited for a long load, beyond the page's patience; in the first correction the slots changed meanwhile were saved under the project before;
- older than MULTI: a power cut while a project loads that has the name of the one before could give the one before the other's list; eight voices, each with a sample of its own without a slot, kept the loader busy for ever;
- a sample listened to right after a large multi-sample could stay silent; a note just after the bar moved could play the multi-sample before; STRT at 120 was silent; a word left from the other machine was shown as its slot; a level of -800 dB made a pack the Digitone refuses.

A random session of my own (`crowd`: a sound memory of 1 MB, slots, listening, removals, new projects, voices that go on asking; at every rest every slot, table and place is checked) found one more: a sample both in a slot and listened to was crossed off for the slot as well. It fails on the
store as it was before the review, and passes with more than twenty seeds now.

### Only the Digitone can show [unit]

Section 9's list, and: how long a large multi-sample takes to be there; what a frame with many starting notes costs in time; RV06's two open readings (the alarm list, the load on HALL and SPRING); the storage's leftovers (a project made on
0.6, a real power cut, a long run).

A MULTI track on an older build (0.6, DW08, RV06): the sound keeps its type byte 6, which those builds do not know [inferred: it plays as FM TONE, and saving the project there may make that permanent]. The library, the slots and the project's list are kept [verified, `back`].

### For STRETCH

Place D now holds `multi.c` (2,066 bytes); STRETCH's engine wants 8,056 bytes of the same 8,192. One of the two moves when its turn comes.

## 12. The library page of 0.7, and the editor (29 December 2026)

The owner after sending the first packs: "my only note is the sample upload page is not super user friendly", then: "it should have a clear separation between samples and multisamples", "how does it show actual drive slots usage? also does it
let the user reconfigure multisample slots? so ppl can just create their packs on the fly". Drawn first, agreed, then built on the page of section 11, whose sending and reading are unchanged.

| part | file |
|---|---|
| the page: the link, the lane of changes, the queue, the two sides | `drive.html`, `drive.css`, `drive.js` |
| its lists (only the rows in view, one open) and the slot maps | `drivelist.js`, `dom.js` |
| the editor: keys from left to right, soft at the bottom | `multiedit.js` |
| the editor's engine: sounds, zones, undo, to a pack and back | `packedit.js` |

**What it does.** Samples on the left (machine SAMPLER), multi-samples on the right (MULTI), each with a place to drop files, a map of the project's slots, and two lists: "In this project" and "On the +Drive". The top says where a sound is: "Choose the machine MULTI and turn MULT to 3". What is dropped goes into the
project too while its list is open, and onto the +Drive only while that one is. Files dropped beside the two sides: it asks whether they are one multi-sample or samples. Buttons show on the chosen sound only.

**The editor.** A sound dropped on a key plays there; on a key that has one, the upper or lower half of its loudness (the place is shown before it falls). An edge is pulled over keys or loudness; whoever stands there gives way down to one key. Of two that share a key, the one takes the other's loudness when it is pulled back or removed,
so that no hit falls between them. Zones that take turns or are chosen by chance move together. A new version of a multi-sample goes into the slots of the one before, **which stays on the +Drive**: other projects may use it, and the page can only see the project that is loaded.

**A pack keeps the names of its sounds** in a block of text between the zone table and the first sound: `{"v":1,"s":[[name, sample rate]],"z":[[sound, root] for each zone]}`, its place in the header's word 8, its length in word 9. The Digitone reads neither (they are 0 in packs from before); without the text a pack's sample rate is guessed
from the keys its sounds lie on, which changes only how rate and root share out a zone's speed, never what plays. Zones are sorted before the sounds are laid out, so the same zones make the same bytes and the same id.

**The second review** (one reviewer, the page's code against its stand-in, twice) found eleven things, all mended, each with a test in `test_drive_node.mjs` or `test_packedit.mjs`. The ones that could have cost somebody a sound:

- a slot pointed at (a file dropped on it, the editor open for an hour) was filled even when another project had been loaded, or something else put into it, meanwhile: now a slot is remembered with its project and what it held, and a free one is used if either changed;
- the version before was deleted on request as soon as the new one was in its slots; the project as it was saved last still asks for it: now nothing is deleted by itself;
- saving without a change could make a new entry; Undo could go over newer changes; slices of one file (an SFZ file's `offset` and `end`) were each sent whole; a sound taken off its key before it was fetched could come back as another one.

**The third review** read the last corrections, with the page run in Node against its stand-in and something happening at every single message, and then the corrections to those, four times in all. Sixteen points, then eight, two and two, none that deletes a sound, all mended, each with its order of events as a test (`test_drive_node.mjs`, parts 12 to 35). The two last mends, three lines
and the comparison in `attach`, were tested with the reader's own probe and not read again. What they had in common:

- **What is done of a file is kept on its job** (`deliver`, `place` in `drive.js`): its number, what each slot held, whether it is counted and placed. One that is sent on after a lost link was counted twice before, and its Undo put back only one of two slots.
- **An Undo entry is made in the same breath as the change**, with the project it was made in and marks of the sounds it replaced: a number alone does not name a sound, the store gives it again after a deletion. Undo pressed at once waits for the change that is still on its way.
- **Work that has not arrived cannot disappear**: a message that holds a changed multi-sample stays until it is used or closed; another one that finishes loading does not take the editor; Cancel on a dead link keeps it; a zone moved in the instant after Save keeps the editor open.
- **A change of many slots that stops on its way can be undone as far as it came.** 100 slots go in two messages; before, the first 64 were changed without an Undo when the second was refused.
- **A change is never repeated blindly.** ASSIGN and SWAP go out once; before they go out again the page asks which project is loaded (`changeHere` in `drivelib.js`). A closed port sends nothing more. Before, a lost answer or a "busy" could carry a change into the project that was loaded meanwhile.

Tried afterwards with something at each of the 105 to 113 messages that a change of a multi-sample takes (another project loaded, its slot filled, Cancel, the message lost, its answer lost), with the link lost twice, every message after END refused, and more than 400 rounds of random actions side by side that were then undone: no edit lost, no wrong slot, no wrong Undo.

**What the page alone cannot close:** a project loaded in the few milliseconds between the page's last look and its ASSIGN or SWAP gets the change. The page sees that in the answer, says which slots, offers no Undo, and says to load the project again before it is saved. The cure is in the store: ASSIGN and SWAP with the
project's generation in the message, refused when it is another one. That belongs in the next message version (12).

**On the public build** (29 December): the storage's cases had run on SMHT, which answers test messages. DW70 has SMH. `SM_UNIT_BUILD=SMH`: `sme_unit.py` passes, `mu_unit.py` passes its 17 cases that take the full sound memory, the page's `test_drive_unit.mjs` passes 37 of 37; `crowd` and `listen` fill 1 MB and were run on SMH's
code compiled with that size: both pass (121 random changes, 5,693 notes, nothing wrong).

**Checks:** `test_packedit.mjs` 17 (20,000 random changes without two zones fighting for a note), `test_drive_node.mjs` 124, `test_drivelib.mjs` 101, `test_drive_unit.mjs` 37 (an edited pack against the store's real code), `test_drive_page.js` 88 in a browser: it presses, drops, types and saves as a person does. The page with the
real Digitone: below.

**On the unit, DW70** (29 December, 14:05) [verified]: the page as published, run in Node with the Digitone over USB in place of its stand-in: 20 of 20. Three samples sent and loaded into free slots; a multi-sample made of five files; read back, a level changed, saved: the same MULT number
holds the new version, the one before stays until it is deleted; a sound dropped over a slot and undone, a slot moved and moved back. STRUCK STRINGS (75 sounds, 25 MB) shows its keys after 0.02 s and has all its sounds after 68 s, 363 kB/s. Five of the library's sounds read back whole have
their ids and sums. Everything of the test was taken out again: the library, the folders, the slots and the free space as before. 33,854 messages, none lost.
