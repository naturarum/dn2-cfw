# SF01: a stereo filter on every track (study)

2026-11-18. The owner's number one request: "the same multi-mode filter that you have on the digitone but made
stereo", as a filter machine on every track. A study: reading and sharcvm only, nothing built, nothing on the unit.
Marks: **[verified]** run or read here; **[inferred]**; **[digikit]** a fact from upstream digikit's finding 96
(docs/findings/96-stereo-machine-processing.md, commit 0db5b63; AGPL, facts only, none of its code).

## 1. Answer

Feasible, and light on the DSP: about **+2.5 to 4 %** of a block for all 16 voices [inferred from the measured
stages], the way it is built below. The work is not the filter's math but the voice path: every voice is mono until
Elektron's pan split, so the right channel needs its own copy of the stages after the filter, and the split must take
two inputs. Nobody has stereo voices on the DN2 in a build yet; digikit has a proof on a test rig only.

**Owner's answer (2026-11-18)**: the target is what the Tonverk's dual filter does on its stereo tracks; how the
signal flow is built doesn't matter, as long as **pan at the end behaves the same**. The design below keeps Elektron's
two pan gain streams as they are and only feeds the right plane from the right filter, so the pan law is stock, and
at SPREAD 0 the output is stock bit for bit. The Slink-like bank waits for a concept study (section 8); the stereo
filter comes first.

## 2. The voice path after the oscillator [digikit, checked against the image where marked]

One mono buffer per voice slot (16 slots, 32 samples, buffers from `0x804acf90`, stride 0x80), processed in place, in
this order (the chain `0x1c9448-0x1c9c5d`):

1. a constant gain; a conditional shaper `0x1cdb56` (early placement);
2. a first-order stage `0xb80c39 -> 0xb809f2`; conditional `0xb8265b`; the U/Y stage `0xb81368`;
3. **the filter machine**: a seven-entry dispatch table at `0x8052dbc0`, case 0 skip, cases 1-6 the stock filters
   (`0xb82342`, `0xb81a16`, `0xb80f2e`, `0xb806f5` for 4 and 6, `0xb81526` for 5). Each case has its own state per
   slot. Its setup (coefficients from the cutoff, envelope and key tracking) runs before, from a setup table at
   `0x8052dba4` (upstream elekloader's filter doc);
4. late conditional placements (the shaper, `0xb8265b`), the amp envelope `0xb80345`, a gain ramp, a fade;
5. **the pan split** `0x1c9aea-0x1c9b30`: each mono sample times the track's two gain streams into two planes
   (`0x257ee8 + 0x100*v`, the second at +0x80). Pan is per track, not per slot.

**Case 1 is the Multimode filter** [inferred]: with every per-voice frame word 0 (the default sound), all 16 slots run
case 1, and upstream elekloader says internal type 0 is used only by custom filters, so machine 0 of the FLTR list
(MULTIMODE) maps to case 1. Not yet checked by selecting each filter in an emulator.

## 3. Measured [verified: sharcvm, stock section 7, 40 blocks after 20, every voice idle on the default sound]

Idle voices run the whole chain every block, so these costs are paid whether notes play or not.

| stage | instructions a block, 16 voices | a voice |
|---|---:|---:|
| the Multimode filter (case 1, `0xb82342`) | 9,728 | 608 (19 a sample) |
| the amp envelope `0xb80345` | 3,472 | 217 |
| the shaper `0x1cdb56` (placement not separated) | 8,132 | 508 |
| `0xb8265b` | 1,264 | 79 |
| the pan split `0x1c9aea-0x1c9b30` | 5,264 | 329 |
| the rest of the chain before the split | 4,511 | |
| the whole block | 320,269 | (stock 48.0 %) |

## 4. How it would work

- **The right channel**: after the stages before the filter (still mono, shared), copy the buffer; run the Multimode
  filter a second time on the copy, with its own state (16 x 0xcc bytes) and coefficients set up from a different
  cutoff: the left at FREQ, the right offset by a **SPREAD** amount (and maybe a resonance offset). Elektron's own
  filter code, run twice: no new filter maths.
- **After the filter**, the stages with audio history or control that advances (the amp envelope, the late shaper,
  the ramp, the fade) run on the right buffer from a snapshot of their state taken before the left ran, so the right
  sees the same envelope and gains; the snapshot is then dropped. digikit's finding 96 audits these stages' state
  words and warns that a copied record must not share the comb filters' 32 KiB rings (cases 4 and 6: not touched
  here, Multimode only).
- **The pan split** gets a second input: left plane = left buffer x gain A, right plane = right buffer x gain B.
  One more load a sample; the loop is about 25 instructions, replaced as a whole by ours.
- **SPREAD 0 = stock**: the right channel skipped, the split as Elektron's. So the cost is only paid on tracks that
  use it, if the skip works per slot.
- **The knob: open.** Upstream elekloader's custom-filter G is not a free knob: it is sound slot 66, the stock
  filters' third knob, MULTI-MODE's TYPE (their MACHINES-DN2-FILTER.md), so it can't carry SPREAD for Multimode.
  SPREAD needs a new parameter row in an empty FLTR cell (our param-grow route), a free sound slot to save it in (k 100
  is our trig-slide's), and a way to the DSP per voice (the frame's per-track part: T3.3 to read for a spare word).

## 5. Cost estimate

| part | instructions a block (16 voices) |
|---|---:|
| the second Multimode | 9,728 |
| the amp envelope again | 3,472 |
| the late stages again (only where placed late) | 0 to 9,400 |
| snapshots and the copy | about 2,000 |
| the split's second input | 500 to 1,000 |
| **total** | **about 16,000 to 26,000 = 2.4 to 3.9 %** |

On CFEM (56 % worst in sharcvm) that is about 59-60 %, below CFTE's 63 % (in 0.3.0). With SPREAD 0 skipped, a build
pays almost nothing until a track uses it.

Memory: code about 2-3 KB in the proven regions (fits every MRB build's spare room except perhaps CFEM, 0.5-1.6 KB
left in each region: to check); data about 6 KB (right states, right buffers, snapshots), which wants L1 for speed:
**open**, the free L1 data map (T3.2) must give 6 KB outside the flanger's slot.

## 6. Risks and open points

1. **New code in the voice path**, where our code has never run (our effects are all on the buses). Under the
   placement rule our code still lives in the proven regions; the hooks are new sites. A probe build on the unit first.
2. ~~Our checks can't play notes~~: done in stage 1 (section 8a), from emulator dumps.
3. ~~Case 1 = Multimode to confirm~~: frame value 0 -> case 1 (section 8a). The shaper's and `0xb8265b`'s placement
   flags still to read.
4. Bit-exactness: SPREAD 0 must give stock's output bit for bit (lockstep against EEEE with notes playing).
5. Polyphony and the voice allocator are untouched (no voice pairing; digikit rejected that route: it halves
   polyphony).
6. Whether the right filter's coefficients can be set up by calling the stock setup a second time with an offset
   cutoff, or must be computed by us from the left's.

## 7. Proposed stages

1. **Notes in sharcvm** (or the coupled emulator): play a note per track with the default sound, select filters;
   confirm case 1, measure with notes. No unit.
2. **SFP1, a probe build**: the stereo path with a fixed spread (no knob), every check incl. SPREAD 0 = stock bit for
   bit. On the unit: does the voice path take our hooks.
3. **SF1**: the SPRD knob (a new row on the FLTR page, saved per sound, sent per voice), then into the packs.

## 8a. Stage 1 result: notes in sharcvm (2026-11-18) [verified]

- **sharcvm plays notes.** digikit's coupled emulator (rebuilt on the new Mac, `out/spring-stop-investigation/emu`)
  ran a 1.6 s version of its `kb-chord16` scenario on stock 1.12 (keyboard mode, 16 trig keys held; 13 voices
  sound) and dumped the DSP at the end (`runs/sf-sf-chord-short.dsp`). `tools/sharcvm/emudump.py` loads the dump's
  memory and frame into FullDSP; replaying that frame holds the chord: RMS 0.10-0.11 in 50 ms windows over 0.2 s,
  the emulator's own output 0.10-0.12.
- **The frame per voice v**: `0x2 + 2v` note (60-72 here), `0x34 + 2v` velocity (100), **`0xb4 + 2v` the filter
  machine**. The emulator's idle frame has ~690 nonzero words (the default sound); sharcvm's old idle runs sent zeros
  there, so section 3 measured a zero sound (same filter cost, see below).
- **The filter machine word, mapped** (all 16 voices set, notes playing; instructions a voice per block):

  | value | dispatch case | a voice | machine [inferred from the case code] |
  |---:|---|---:|---|
  | 0 (default sound) | 1 `0xb82342` | 608 | MULTI-MODE |
  | 1 | 3 `0xb80f2e` | 2,261 | LOWPASS 4 |
  | 2 | 2 `0xb81a16` | 1,304 | LEGACY LP/HP |
  | 3 | 4 `0xb806f5` (ring) | 1,648 | COMB- |
  | 4 | 5 `0xb81526` (scratch, blend) | 670 | EQUALIZER |
  | 5 | 6 `0xb806f5` (ring) | 1,648 | COMB+ |
  | 6 and up | none | 0 | |

  Case 1 for value 0 is verified; that value 0 is MULTI-MODE rests on it being the default sound's filter and the
  first in Elektron's list, and the two comb values sharing the ring code fits COMB-/COMB+. No row word (0xda + 0x92v)
  changes the case; row words 70-71 change case 1's count a little (a mode inside the filter).
- **With notes** (13 voices, default sound): the whole block 332,010 = 49.8 % (zero-frame idle 320,269); the
  Multimode filter 9,728 a block for 16 voices, the same as idle (it runs on every slot); the amp envelope 3,888
  (idle 3,472); the pan split 5,264. **The cost estimate of section 5 stands: about +2.4 to 3.9 %.**
- The other filters could be made stereo the same way later; LOWPASS 4 would cost about 3.7 times as much.

## 8b. Stage 2: SFP1 and SFPM, the probe builds (2026-11-18)

The owner: "we can test it now". Two builds: **SFP1** (Digiwerk base 0.3's main OS, Elektron's four effects) and
**SFPM** (EEEM: MRB and its names, the fault tones), each with the stereo filter at a **fixed spread: the right
side's cutoff 16 knob steps below the left's** (0.125 on the coefficient routine's 0..1 scale). No knob yet.

**How it works** (src/sf_glue.c, src/sf_loops.s, build.py `sf_recipe`; all addresses read in sharcvm with notes):

| hook (CJUMP retargeted) | Elektron's routine | what the stub does |
|---|---|---|
| `0x1c9268` | `0xb82096` Multimode coefficients (R4 record, R8 cutoff 0..1, R12 resonance, 2 stack words) | runs it for the left, then again on our right record with cutoff - 0.125 |
| `0x1c98af` | `0xb82342` the Multimode filter (R4 record, R8 = R12 voice buffer `0x804acf90 + 0x80v`, 2 stack words) | copies the input, runs it for the left, then on our record and copy |
| `0x1c99cc` | `0xb80345` the amp envelope (R4 record `0x2547a0 + 0x2c v`, 4 stack words) | copies the record, runs it for the left, then on the copies; then the gain ramp (`0x254bf4 + 0x1c v`) and the kill fade (flag bytes `0x254b94`, step -1/31) on the right, as Elektron's inline loops do them |
| `0x1c3054` | `0x1c1738` (the FX bus, right after the voice chain) | rewrites plane B of each stereo voice: pan gain B (`0x254db4 + 0x1c v` +0x1c0, step +0x1c8) x the right channel, as the split does; plane A stays Elektron's |
| `0x1c8d07`, `0x1c8d10`, `0x1c91c5`, `0x1c96a3` | `0xb82440` record reset (words 0-4 to 0) | zeroes the right record's words 0-4 too |
| `0x1c8d2b` | `0xb81fa4` record init | the right record is copied from the left at its next use |
| `0x1c964b`, `0x1c9716` | `0xb81d6d` smoother snap (a new note) | runs it for the left, then on our record (to the right's own targets) |
| `0x1c9935`, `0x1c9b7a`, `0x1c9b8f` | stages placed after the filter | the block stays mono (SFP1 doesn't copy those stages) |

stub.py got a step `stockargs`: call a stock routine again with its caller's stack words pushed again. Pan is
Elektron's: the split's own gains, only plane B's input changes. SfSlot (6.4 KB) at `0x300000` (where the flanger's
state ran on the unit; free without the flanger). Two selcc problems met: integer multiplies use MRF (the stubs
don't save it: shifts instead) and `(v << 7) != off` compared `v << 7` with `v` (rewritten); the loops are in
assembly (2-3 instructions a sample, every form found in Elektron's image).

**Checked** (tools/dspsplice/verify_sfp1.py; the 13-note chord from the emulator dump):
- spread 0: every output sample and every memory word outside our ranges equals stock's (SFP1, 300 blocks) [verified];
- spread 0.125: the left output stock's bit for bit; the right different, finite; 4,800 voice-blocks in stereo, no
  call outside the tables [verified];
- filter closed (FREQ 48, RESO 64): the same; and the right side converges to stock at FREQ 32 (the difference
  0.013 at the start of the glide from 127, 0.001 after 80 blocks; the cutoff exactly 0.25 after 150) [verified];
- DSP load, worst block: SFP1 378,084 = **56.7 %** (stock 49.8 %); first version 63.7 % before the loops moved to
  assembly;
- encoding audit: no findings; pack_build: every check ok; brick checker: see HANDOFF.
- the coupled emulator (stock main OS + our DSP, ready/SFP0 and ready/SFP1; scenario sf-notes.json: keyboard mode,
  a chord on and off, a short note, all 16 keys, 8 released and pressed again while releasing, two taps; 1.6 s):
  SFP0 (spread 0) = stock **bit for bit, left and right, all 76,800 samples**; SFP1: the left stock's bit for bit,
  no halt. The first SFP0 drifted (5.4e-5, from 170 samples after the first note-on): the right record missed
  Elektron's smoother snap 0xb81d6d at a new note (the record's history words 3, 49, 50 differed); hooked, exact since
  [verified];
- Not covered offline: the late stages, other filter machines next to Multimode, whether the scenario stole a voice
  (the kill fade), hours of play.

**On the unit (2026-11-18), the owner: SFPM and SFP1 "both sound and play right"; next, the stereo control.**

## 8c. Stage 3: SF1E and SF1M, the SPRD knob (2026-11-18)

**The knob** (`vendor/elekloader/examples/filter-spread-dn2` 0.1, written by `scripts/sf1_make_mod.py`, built and pinned
by `scripts/sf1_names_build.py` into `out/SF1/`): **SPRD on FLTR 2, knob B** (empty in stock), "Stereo Spread",
0..127, default 0. It is the stock row `0x3d`, "Delay Time" of the amp group: sound slot **k 80**, on no page in
stock, no CC, no LFO destination (mask 0), display flags 0 (p-lockable), a plain 0..127 knob. Elektron's code already
**stores it as id 86** of the stored sound (the map `0x401fd330`: its own id, nothing else maps there) and sends it in
**every voice's frame row, word 55** (`+0x6e`), which the stock DSP never reads (T6.0c). So save, load, copy and
p-locks are stock behaviour. The mod: three data sites (long name "Stereo Spread", group name "Filter", label "SPRD")
and `fsp_tick` on ev_tick (echo-names' route, T6.1 4.3): once the tables are built and stock, row `0x3d`'s display
entry `+0x04..+0x23` <- the amp page's VOL (row `0x48`: a plain knob picture; first tried WDTH's, which is row
`0x3d`'s own and draws nothing on FLTR 2, BASE's band picture draws WDTH), then page 13's knob B <- `0x3d`; anything
not stock: nothing written, `fsp_state` -1. No LFO destination and no MIDI CC in 0.1 (a CC can be added by data
later).
- **The emulator** (ColdFire only, no DSP: `scripts/pack-emu.sh SF1M` + `scripts/sf1-knob.script`, read by
  `scripts/sf1_emucheck.py`): `fsp_state` 1 on the first tick; FLTR 2 reads DEL SPRD [empty] KEY.T / BASE WDTH BW.RT
  RSET; turning B shows "Stereo Spread=24"; the value lands at k 80 of all 16 voice rows of the parameter mirror
  (`0x80003b12 + 0xca v`, the rows the frame is built from; all 16 voices were track 1's). The frame buffer itself is
  not refreshed by that run (no DSP); `scripts/t60_cf_frame.py --any-main` (Elektron's frame handler run by hand, 600
  passes, on the run's end snapshot) built it: **every voice row's word 55 = 0x77, k 80 smoothed toward 0x1000 at the
  same 2.9 % as FREQ (0x2d4 toward 0x6117)**, the median ratio of all 944 nonzero row words (the smoother's clock
  barely advances in that set-up). So SPRD reaches the DSP through Elektron's smoother, as FREQ does [verified].
- Brick checker: ACCEPT 12/12, SF1E and SF1M (`out/device-tests-sf1/`, SHA256SUMS, TESTS.md; vault "Stereo filter
  SPRD tests (SF1M, SF1E)"). Not on the unit yet. Knob B shows its label and value but no picture (VOL's entry
  copied; this page view draws only its own pictures): cosmetic.

**The DSP** (`src/sf_glue.c`, `sf_loops.s`; recipes SF1E on EEEE, SF1M on EEEM; the stage-2 recipes SFP1/SFPM/SFP0
removed, their outputs kept): `sf_setup_pre` reads voice v's SPRD word from the DSP's frame image (`0x25c48c + 0x148 +
0x92 v`, the aligned 32-bit word and its half) and, when it is not 0, `sf_cuts` (assembly: selcc computed the float
from the wrong register) sets **left = min(cut + SPRD/256, 1)** into `SfSlot.largs[1]` (the left call's arguments,
`0x300038`; stub `sfh_setup`'s first `stockargs` now reads them) and **right = max(cut - SPRD/256, 0)**: the two
cutoffs spread SPRD/2 knob steps each way around the voice's own. SPRD 0: both calls get Elektron's cutoff unchanged.
Per voice, so a p-lock or another track's sound has its own spread.

**Checked** (`tools/dspsplice/verify_sf1.py`, the stock chord dump; FREQ 48 RESO 64 unless said):
- SPRD 0: every output sample and every memory word outside our ranges equals the reference's (SF1E vs stock, SF1M vs
  EEEM, 120 blocks) [verified];
- SPRD 32 from the second block: **the left output is the reference's at FREQ 64, the right the reference's at FREQ
  32, bit for bit** (both builds); SF1E at FREQ 64 RESO 100 SPRD 48: the same, exact [verified]. SPRD from the first
  block differs by a block: the stock filter takes FREQ and RESO from the frame a block late (the coefficient routine
  got the dump's 0.992 in block 0), sf_glue.c reads SPRD from the frame image as it is, so a step in SPRD lands one
  block (0.67 ms) before a step in FREQ. Inaudible; with RESO high the right filter rings on that first block's
  difference for a while, which is why stage 2's "converges to FREQ - 16" looked slow;
- extremes (SF1M; FREQ/RESO/SPRD 120/127/127, 4/127/127, 0/0/127, 127/64/127, 64/127/127): finite, peak 0.69,
  n_bad 0;
- DSP load, worst block with notes: **SF1E 56.8 %** (stock 49.8), **SF1M 58.8 %** (EEEM 51.7), the same at SPRD 0
  (both sides always run);
- encoding audit: no findings (both); pack_build: every check ok (`out/SF1E/SF1E.syx`, `out/SF1M/SF1M.syx`).

## 8. The Slink-like filter bank (for the record)

32 bandpass filters split between left and right, their amplitudes rippled by a slow wave (the owner's reference:
the Slink Filter, a commercial Max for Live device by Hypnus Records; no DSP details published). At about 7
instructions a band a sample [inferred], per voice that is 32 x 2 x 512 x 7 = about 229,000 a block, a third of the
DSP: not per track. On one bus, as an effect: 32 x 2 x 32 x 7 = about 14,000, **about 2 %**. Ours would be our own
design, never called Slink in public.

## 8d. SF1M/SF1E on the unit (3 Dec 2026)

SF1E: all good. SF1M: tests 1-6, 8, 9 ok (the owner: "panning behavior is perfect", "plock works great"); the knob has no picture (known). **Test 7 failed:** loading one old, very busy project (made on stock, before Digiwerk; "many full banks and patterns") stopped the DSP **during loading** with a very high tone (a fault tone; 6 kHz is "any other interrupt", e.g. a float error, or the abort's 1.5 + 6 kHz); a restart recovered, projects made on Digiwerk load fine. Not yet known: whether the same project loads on VTEM (EEEM's DSP, no stereo filter), which decides between the stereo filter and the base/MRB; a SysEx dump of the project is asked for. Candidates [inferred]: the old project's sounds carry nonzero k 80 (stored id 86, the old hidden "Delay Time") or other values that drive the new path into an untested state during the load's parameter changes; or a load-time transient MRB never met.

## 8e. DW02 and DW03: SPRD's picture, the filter-switch report, BW.RT (2026-12-08)

**The owner's report on DWK1:** "If I switch to a non-stereo filter on a track and switch back to the multi-mode, then
it's lost its stereo. It doesn't come back."
- **Not reproduced.** In sharcvm (the chord, `verify_sf_switch.py`: every voice's machine word 0 -> 1..5 -> 0) the
  stereo comes back after each filter [verified]. In the ColdFire emulator (DWK1, `scripts/dw02-switch.script`):
  SPRD 24, MACHINE SEL (FUNC + SYN on the FLTR page) LOWPASS 4, then MULTI-MODE: k 80 stays 24 in every voice row of
  the parameter mirror, and no other mirror word differs [verified]. In digikit's coupled emulator (DWK1 registered
  locally in its `devices/digitone-ii.toml`, ready state built with its existing binaries, `out/spring-stop-
  investigation/emu/dw02-cycle.json`): SPRD set, a note, each of the five other filters with a note, MULTI-MODE again
  with a note: left - right after every return the same as before (rms 0.00327 on rms 0.032), 0 on the others
  [verified].
- **A cause that fits: BW.RT on POST.** `sf_late` (the hooks at the three stages placed after the filter) kept the
  whole block mono: one voice with its base-width filter after the filter (BW.RT, FLTR 2 knob G, k 78, row word 53,
  0x100 = POST) made every voice of every track mono for as long as it sounded (`verify_sf_bwrt.py SF1F`: POST on voice
  row 0 alone -> 16 stereo voice-blocks of 960, left = right) [verified]. The owner is asked whether a track had POST.
- **The fix, SF2F** (`SF_LATE_PER_VOICE`, recipe SF2F): the late stubs pass R8, R4, R12; `sf_late` finds the voice
  from its buffer (0x804acf90 + 0x80 v) and marks only that voice mono (bit v of `late`; bit 16, the whole block, when
  no register holds a voice buffer, as SF1). `verify_sf_bwrt.py SF2F`: POST on voice row 0 -> 901 stereo voice-blocks,
  left/right 0.47, every late stage's voice found (59 found, 0 not); POST everywhere -> mono, as it must (the right
  channel does not get the stages after the filter) [verified]. `verify_sf1.py SF2F` PASS (SPRD 0 bit-exact against
  EFEM, the spread exact, worst block 59.6 %). Known limit kept: on a voice with BW.RT on POST, SPRD does nothing.

**SPRD's picture (filter-spread 0.2, SF2 link record `scripts/sf2_build.py`):** FLTR 2's own draw (FilterPageView
vslot04 0x4006ef2a -> page 13's routine 0x4006e7d4) asks ParameterPageView's knob cell (0x4006448a) to skip the picture
for every row except 44, 50, 51 and 60 (the mask 0x100c1 over rows 44..60); two data sites widen it to rows 44..61 and
row 61 (0x3d). Row 0x3d's display entry's invoker (+0x20) is `fsp_glyph(functor, value 0..0x7f00, bmp, x, y, flag)`:
two peaks (a 17-wide shape table), 0..5 px each way from the middle. Drawn on the real page in the emulator at SPRD 0,
8, 32, 64, 127 (`out/SF2/emu/sf2-glyph/`; value, x 50, y 34 as read back) [verified]; the shape then made symmetric.

**DW02** (DWK1 + boot-mark 0.3 + filter-spread 0.2 + MRB 0.2 on SF1F's rebuilt DSP) and **DW03** (the same on SF2F)
were built by `pack_build.py`; their brick checks: see HANDOFF.
