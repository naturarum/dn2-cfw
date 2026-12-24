# JN1: the drive, the new WOW and the sampler in one build, a study (2026-12-22)

The owner: 0.6 waits for the basic sampler, "we're definitely merging these two for 0.6". This note: do DW06 (0.6's
drive and WOW) and SM09 (the sampler) go into one build, and what is in the way. **A trial build exists, out/JN1A/JN1A.syx
(000b9af6...). It is not for the unit**: nothing shared was edited, and the sampler's public hardening is not in it.

Marks: [verified] = seen in a run or in the bytes; [inferred]; [unit] = only the unit can show it.

## 1. The sound engine (section 7) [verified]

JN1A = SM8A (SM08's and SM09's DSP) + DRFM's drive (drv_fmfold.s, drv_tube2.s, the hook 0x1c95c9, the two JUMPs).
`out/JN1/join_dsp.py` runs build.py with one more recipe, from a copy of the smp sources.

- **Room.** The two share code5. As they stand they are 48 B short (686 B needed, 638 free). The SAMPLE engine's state
  `SmpEng` moved from 0x2e5a00 to **0x2e5ac0** (656 B of its 1,024 B were used) makes code5 0x2e4f48-0x2e5a78:
  2,722 B used, **142 B left**; the state keeps 176 B. Both ranges held our code or state on the unit in SM01.
- Links with no layout problem; every code section where our code already ran on the unit; 0 shift immediates.
- `SMP_ENG_AT` is read by smp_eng.c, smp_link.c (the header) and by the tools that read the unit (proto.py, client.py, web/app.js,
  README) and verify_smp4.py. No main OS mod names it.

## 2. Checks in sharcvm (out/JN1/join_check.py, join_parts.py; 10 to 60 blocks each) [verified]

| check | result |
|---|---|
| verify_smp6 on JN1A, the reference DRFM (DW06's DSP) instead of DW01's | PASS: boot, 0 memory words differ, pool, play forward and reverse, link, verify |
| verify_smp8's samples 288 MB into the pool and at its end | 0 blocks differ |
| OVER 0, TUBE and FOLD | every output bit DW01's |
| OVER 64 / 127 TUBE; 100 FOLD on one row; 127 FOLD on all | every call equal to its reference (Elektron's own routine for FOLD); the stereo filter's counters equal |
| SAMPLE through TUBE and FOLD, one voice and sixteen (new) | SAMPLE's voices bit for bit the model; a fixed gain of 1.5849 (4 dB, stock code between 0x1c9448 and 0x1c95c9); then every drive call equal to its reference |

Instructions a block (not cycles, and no memory waits: a comparison, not a load reading):

| | instructions |
|---|---|
| DW01, the 13-voice FM chord | 409,000 to 410,000 |
| JN1A, the chord, OVER 127 FOLD on all | 439,000 |
| JN1A, 16 SAMPLE voices, OVER 0 / TUBE 127 / FOLD 127 | 287,000 / 304,000 / 327,000 |

So 16 driven SAMPLE voices run fewer instructions than the plain FM chord. What this cannot show is the time spent
waiting for sample data in the DDR [unit].

## 3. The main OS [verified]

SM09's 22 mods with delay-wow 0.2 (DW2) for 0.1 and drive-type 0.3 (DT3) added: 23 mods, linted and linked, no site
taken twice; 19 of 19 pack checks. 974,868 B of the mods' 1 MB left. pack_build.py needs one correction for a real
build: its count of the SAMPLE voice's patches also takes the drive's two JUMPs ("JUMP at SW ... : always ->").

The static brick check: 6 PASS, 0 FAIL, 6 SKIP (the emulated and device-code checks, left out for a trial).

**In the ColdFire emulator** (no DSP runs there) [verified]: it boots to the main screen. The FX page's TUBE and FOLD
are T016's (DW06's) pixel for pixel, on an FM track and FOLD on a SAMPLE track; WOW is on the delay page and turns;
SAMPLE is in MACHINE SEL. The sampler session's two walks (scripts/sm9_walk.py, a sample put into the library's
memory): 8 of 9 screens are SM09's pixel for pixel; the ninth differs only in the header's scroll, caught a row apart,
and is the same 0.4 s later (out/JN1/jn1-samp2.script on both). The boot must run with DIGIKIT_UNBLOCK_EXCEPT = the
map's `ld_sem`: without it (out/JN1A/emu) the loader task spins, the CPU load is 100 % and pictures come late. The good
boot is out/JN1B/emu, the same file under another name.

Not tried: a real sample from the +Drive (the emulated one is empty), a project save and load, p-locks of OD.TY or
OVER on a SAMPLE track.

## 4. What a real one-build needs

1. Move the change into the shared files: SMP_ENG_AT, a recipe, build.py's rule that all asm5 files name one section
   (and function_table's order), pack_build.py's count, the reading tools' address. After SM10 holds on the unit, since the
   sampler session works in the same files.
2. The public hardening (the sampler plan's item 6): the test commands out of the link, the SysEx clash. It also frees
   code5.
3. The machine's permanent number (item 8), before the release.
4. On the unit [unit]: the DSP load with 16 SAMPLE voices, FOLD and the effects; time on it; SAMPLE with OVER p-locks.
5. The full brick check, the patcher page, the README, the notes.

**With SM10 instead of SM09 (JN2A, 12-22, out/JN2, out/JN2A)** [verified]: SM9A's DSP (SMP_HEADS: the voice positions in
the SPI reply) and SMC's mods link the same way: code5 142 B left, place C 2,214 B left, 19 of 19 pack checks. In
sharcvm: verify_smp6 (reference DRFM), the far samples, verify_smp9's three cases, the drive's cases against DW01 and
SAMPLE through TUBE and FOLD all pass (8 blocks a drive case). Not booted in the emulator. SM10's four more main OS
sites (0x401d4db8, 0x401d4df4, 0x401d4eb0, 0x400675be) meet nobody else's.

## 5. The real join (12-22) [verified unless marked]

- **DSP recipe RC6A** (tools/dspsplice/build.py `join_recipe`): SM9A + the drive, `SmpEng` at 0x2e5ac0 through the cdef
  SMP_ENG_AT (0x2e5a00 stays the default, so SM8A, SM9A and DRFM rebuild to their pinned sha256). Section 7
  `a7c267904a0592e1...`, the trial JN2A's bit for bit. The encoding audit: no findings.
- **tools/dspsplice/verify_join.py RC6A**: ten parts, four at a time: all PASS (the sampler's three suites, the drive against
  DW01, SAMPLER through TUBE and FOLD, three images).
- **DW07 and DW7T** (scripts/pack_build.py): RC6A, vitel2's three, delay-wow 0.2, drive-type 0.3, the screensaver 0.1
  (notes/SCR1), boot-mark 0.4 (0.3 with "0.6" in its version line: DW01 shows "0.4", which nobody had noticed), and
  the sampler's 1.0 mods (notes/SMP13). DW07 has no test commands; DW7T is its twin with them, for the owner's unit only.
  The DSP is the same in both. 19 of 19 pack checks each; the quick brick check 7 PASS, 0 FAIL, 5 left to the full run.
- **What Elektron's OS makes of a SAMPLER sound** (out/DW07/stock_open.py, its own routine 0x400dd34e run on the stock bytes): a
  machine number above 4 becomes 0, so the sound opens as FM TONE; nothing faults. Its lookups for a number out of range
  give defaults. Saving there keeps FM TONE [inferred].
- **The load on the unit**: DW7T answers with the cycle count the DSP sends back with every block
  (notes/T3.2). Measured on 22 Dec, below.

**DW07 in the emulator** (cold boot, 20 walks) [verified]: SAMPLER in MACHINE SEL, its page and list (SM10's screens pixel for
pixel, STRT / LEN / LOOP labelled), TUBE and FOLD on a WaveTone and a SAMPLER track, WOW, the arp, the compressor, MRB, the flanger,
SPRD, USB and vitel2's pages as on DW04. Pictures that differ only show a knob caught at another value. The screensaver live
(scripts/ss1-saver.script, ss1_live.py): six pictures, each equal to a frame of the model, in order, and a key brings the page
back. sma_unit on both builds with RC6A: 19 of 20; the 20th (codegen) hits boot-mark's sine table, which is data.

**Found there, a fault in the first DW07 (`01339d1d...`) and in SM04 to SM11:** SAMPLER's rows, registered under WaveTone, took over
seven of WAVETONE's slots in the OS's start-up table. On a WAVETONE track the LFO's DEST list offered SAMPLER's knobs, a stored
TUN1 was shown as TUNE, and a WAVETONE chosen afresh began with wrong values. Fixed by the sampler session (notes/SMP13
section 6). DW07 is now `7014b16e2652...`, DW7T `9336249e4066...`.

**Both files again, with the fix** [verified, emulator]: pack checks 19 of 19, quick brick check 7 PASS / 0 FAIL / 5 SKIP, cold boots, sma_unit 19
of 20 on each (codegen: boot-mark's sine table). smd_rows.py on DW07's own boot against DW04: PASS, 3,030 answers. 24 walks on
DW07: the LFO, DEST, MIDI, arp, USB and filter screens pixel for pixel DW04's, but for SAMPLER's row in MACHINE SEL and "Drive Type" for
"OVR Routing"; a WAVETONE chosen afresh has DW04's pages. The screensaver: 9 of 9. DW7T: three walks as on DW07. Pictures taken
while a knob turns differ by the emulator's knob speed: MRB's Character after 63 steps down from 127 read 38 on DW04 on 8 Dec, 0 on
DW04 and 5 on DW07 side by side today.

**First time on the unit (22 Dec, 18:08)** [verified, read over USB]: the main OS was DW7T's, the DSP ran Elektron's stock sound engine. sample-store
gave up at power-on after 10 s without the link's answer (lib.why WAITDSP, operation 0; reply + 0xa9c all zero); what was left of the loader's heap
buffer (stream from 0x4484bbf1) ends at 0xcc55c, the stock section 7's length, with its last bytes. `out/DW7T/build/DW7T-main.syx`,
elekloader's output before the DSP is packed in, has exactly these two parts, and the owner confirmed having flashed it. Nothing of RC6A has been
tried on the unit by this. The reading tool also took version 8's "failed" flag as "receiving" and refused every read; fixed in proto.hello.

**The right DW7T on the unit (22 Dec, evening)** [verified, read over USB]: RC6A runs (SmpEng at 0x2e5ac0 armed, entry 0xbc4906), all nine samples loaded and
passed, no fault record before or after. The owner: parts A and B OK, part C without clicks or dropouts. The load
(read over USB, 76,600 blocks in 6.5 minutes): typical 50 % with up to 4 SAMPLER voices; with all 16
playing typical 60 %, highest 65.6 %; the highest of all 66.9 %; no block over 80 %. All 16 played together only in the last
50 seconds, for about ten seconds in sum. The owner: FOLD at 127 and all the effects were on. Part D (save, change project and back, power off and on)
passed as well. The engine's "refused" count (1,624) is notes with LEN at 0, which are silent by design.

**The full brick check on DW07 `7014b16e2652...`: ACCEPT, 12 of 12** (22 Dec, out/brickcheck/DW07-2026-12-22).

**DW07 on the unit (23 and 24 Dec)** [the owner]: samples load, the screensaver is good, samples sent from the page play; the library filled as far as
it goes plays, and loads at power-on (slow, as expected at about 2.8 MB/s).

## 6. Files

out/JN1/ (join_dsp.py, join_main.py, join_check.py, join_parts.py, part_*.json, smp/ = the copy), out/JN1A/.
