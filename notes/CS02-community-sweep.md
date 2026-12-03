# CS02: community sweep, 2026-11-30

What other Digitone II (and mk1) modders published since the 11-17 sweep, and what could go into Digiwerk's base. The vendor clones were fetched, not merged; the new repos were read, never built or run. Earlier sweeps: vault "Base ideas" (10-27) and the community-sync notes; UF01 for the upstream fit.

Licence rule unchanged: GPL-2-compatible code can be adopted; AGPL-3 and unlicensed repos are facts and ideas only.

## 1. New and changed projects

### Adoptable (GPL-2.0-or-later)
- **vitel2/digitone2-mods** (OS 1.12, elekloader `.elemod`, core-dn2 0.1; the four DN2 entries of the elekloader shop, marked as checked on a unit by their owner):
  - MIDI LFO run: MIDI-track LFOs no longer freeze after a new project (stability). Site 0x40137770 is also our lfo-dejavu's: merge, don't link both.
  - BLOCKS: a TRACK LAYERING page; one track's trig drops another track's trig on the same step.
  - LFO preset shuffle (POOL): an LFO destination picks a preset-pool slot per trig. 0x400dc18e sits next to machines-dn2's 0x400dc196.
  - MIDI LFO3: a third LFO on MIDI tracks. 0x400c25e4 is 12 bytes after our core's 0x400c25d8: check.
- **Upstream elekloader** (now github.com/elekloader): core-dn2 **0.5**, machines-dn2 0.5, dspbusy-dn2 0.1 (DSP load readout).
  - core 0.3-0.5 add DSP peek, `ev_midi_cc`, `ev_sysex`, project load/save events, `ev_crash`, card sector access.
  - The core's 7 base sites still match ours. Of the 9 new sites only 0x40025e9e meets ours (comp-link, known from UF01). machines-dn2 still clashes with param-grow (112 sites).
  - DSP: upstream's L1 bridge/stacks/peek 0x2dd600-0x2e0800 is still ours too; 0x2e2900+, 0x308400+, 0x310000-0x315f8c are free in their maps.
- **elekloader/telos** (flash once, mods over USB, switched on and off on a SETTINGS page, a crash-guard boot): DN2 only on a branch, emulator only, and "SHARC mods are not TELOS mods". Not for us yet.
- **Digitone mk1 / Digitakt mk1 mods** (ideas and portable C; none runs on a DN2):
  - mbaumannn/mutiny (DN1): EUCL, TURI (Turing machine), TB3P (303 acid) generators on the TRIG page; YES commits ordinary trigs, NO undoes.
  - ceredmeat/FLEXMODS (28 DT1 mods): FILL, DICE/AUTOPILOT, DENSITY, EUCLID ACCENTS, POLYMETER, MUTE SNAPSHOTS, TRACK SOLO, SCENES crossfader, KIT A/B, MULTITRIG, TRIG MODES. FREQSEQ is GPL-3 (Grids).
  - a1o1/trig-seedr (Rytm/Syntakt, "Digitone II planned"): seeds per track (random with roles, Euclid, Turing, groove tables), p-lock lanes, conditions, micro timing, written as ordinary trigs with take/keep/undo. `lib/` is portable C99; its MAP source is GPL-3 (Grids): leave out.
  - DigiFilter (BP, COMB, TRASH, OB4, OB2 modes, C DSP), Tone-FX / GESTALT (wavefolder, crush): DSP on the DN2, so SHARC work.

### Facts and ideas only (AGPL-3 or no licence)
- **dnfw** (angellinares): 1.12 builds of 16 mods, none unit-run on 1.12 yet. New:
  - sendloop: the frame-send copy loop (0x400cfa76, 24 bytes) in 4 instructions instead of 7; on a 1.11 unit the audio interrupt's load fell about 4 points (51.4 -> 47.6 %), audio identical.
  - songguard: clamps a damaged song row count that makes stock fault on project load (DS0059).
  - directjump (a cued pattern starts on the next step, like the Rytm), degreetranspose (transpose by scale degree, per pattern), arpscale (arp offsets in scale degrees). 1.11 unit reports.
- **complex-ping/overtone** (1.12): SOPHIE, MACHINEDRUM, LOOP (8 s per-track looper), THRU machines; per-track inserts; envelope followers; ARP 2 as a step modulator; **GROOVE** (per-step timing editor replacing swing); instant pattern switch; parameter slides; undo/redo. Open issues: 50-80 % DSP load idle, crash screens.
- **michaeltietjen/digiglide** (1.12, beta): one key plays a chord, voices glide to the next chord, strum/harp, bass patterns. ColdFire only: it moves each voice's note word in the frame (1/256 semitone). Port of the author's Brickglide (MIT, not yet checked).
- **w0ts/dn2-wishes** (1.12, unit builds): dn2mk2's line on 1.12: JUNO, ANALOG, TB-303, PLAITS, SOPHIE, DRONE machines, two inserts per track, mod matrix, voice budget, SAFE MODE.
- **De-Pattern/dn2mk2-firmware** (1.11; a 1.12 test pulled 11-25 after a boot crash) and **De-Pattern/DN2-Rift** (1.11): sample machines, FLEX live buffers, PERFORM macros, keyboard HOLD, microtuning, Direct Jump, slides, a DSP guard.
- **nzimas/digirust** 1.6 (1.12): patch, kit, pattern and phrase generators, macros, break/gate/shuffle gestures. Binary only, no source; only the 12 Oct build unit-tested.
- **terrain-dn2**, **armio** (1.11 only): unchanged since mid-November. **w0ts/multitone**: a multi-boot design, nothing built, no licence. **FRACTURE-OS**, **haddersbadders/Digitone-II**: empty repos.

### What can't be combined
dn2mk2, Wishes, Rift and terrain all use the same SHARC L1 as our effects (0x2dd600 and up, 0x300000 and up); overtone and digirust don't document theirs. A build with one of them and our effects needs a new DSP layout; none is planned.

## 2. Ranked for Digiwerk's base

1. **Stability pack** (ColdFire only, small): songguard (our code from dnfw's facts), sendloop (same; about 4 points of main-CPU headroom), vitel2's MIDI LFO run merged into lfo-dejavu. Emulator checks, then one unit round.
2. **vitel2's BLOCKS, POOL and MIDI LFO3** (adopt the GPL-2 code, re-link on our core; check the two neighbour sites).
3. **Performance tools** (our code from facts): direct jump, degree transpose, arp in scale, keyboard HOLD. ColdFire only; direct jump touches the sequencer tick, so it is the riskiest.
4. **Generative sequencer tools**, the "crazy sequencer" item: Euclid, Turing, acid, FILL, DICE, DENSITY, mute snapshots, from GPL-2 logic (trig-seedr `lib/`, mutiny, FLEXMODS). Needs a DN2 trig read/write layer of our own first (DN2 has no seq-events mod). The biggest payoff and the biggest job: a study first.
5. **Chord glide**: ColdFire only (the frame's note word); a port from Brickglide if its MIT licence checks out, never from digiglide.
6. **DSP load readout**: upstream dspbusy-dn2 (GPL-2), for the CPU policy.
7. **New sounds on the SHARC**: DigiFilter's comb/OB modes for the Multimode filter, a wavefolder. New DSP memory, so a unit probe first (DSP placement rule).
8. **core-dn2 0.5**: same base sites, more events, the TELOS path. One core stays the owner's call ("not now", 10-27).

## 3. ST1, the stability pack (built 2026-11-30)

- `stability-dn2` 0.1 (vendor/elekloader/examples/stability-dn2, our code):
  - song guard: 0x400dec26 (`mvs.w 2891(a3),d0 ; move.l d0,3679(a2)`) -> `jsr sg_count ; nop`. Counts 0..99 are stored as they are, others as 0. The copy loop reloads its bound from the live song (0x400dec4c), so it is bounded too.
  - frame send: 0x400cfa76..0x400cfa8e (24 bytes) -> `jmp sl_copy`: one 32-bit write per entry, four entries per pass, then back to 0x400cfa8e with a1, a0, a3 and d0 as stock leaves them (the code after reads only those and d1; d2 is restored by the routine's epilogue at 0x400cfb04).
- `lfo-dejavu` 0.3: dv_mode_b (site 0x40137770) clears the lane's stopped flags when the MODE it returns is FREE or TRIG: vitel2's midi-lfo-run lane fix. Its second site (no MIDI LFO CCs while stopped) is left out.
- Direct tests in the emulator (scripts/st1_unit.py, out/ST1/st1_unit.json): ALL OK. A full frame: 3,377 instructions against stock's 9,412.
- STEM = EEEM + both (scripts/pack_build.py `STAB`): every pack check ok, brick checker ACCEPT 12/12. out/device-tests-stem/.

## 4. VT1, vitel2's three mods (built 2026-12-03)

- Copied from github.com/vitel2/digitone2-mods (commit 3dbadf3, GPL-2.0-or-later) into vendor/elekloader/examples/{blocks,lfo-preset-shuffle,midi-lfo3}-dn2, clone in vendor/vitel2-digitone2-mods.
- Our builder takes `relocs` on `bytes` sites now (`bytes_relocs`, from upstream elekloader's sdk/build.py); mods without them build byte for byte as before (STEM rebuilds to 5dbc4861...).
- midi-lfo3 1.0-dc1: their site 0x400c25e4 sits inside PAGE_REC (0x400c25d8), which core-dn2 0.2 replaces from its entry, so it would never run. Page 38's record now goes to core_pagerecs (as comp-ui's pages 40-42), with names "LFO3" and "LFO" as COW reps of refcount -1; resource page:38.
- Storage: BLOCKS keeps its row in the live sound's k 100, saved as stored id 107: the slot notes/T2.9 planned for trig slides' SLIDE. Slides would need another free stored id. POOL is descriptor row 17 (dead in stock), sound slot 65 (shares stored slot 0 with k 0; no stored data of its own beyond the LFO's DEST value).
- Lint with all 17 mods we ship + the three: no overlaps (vitel2's 0x400dc18e is next to upstream machines-dn2's 0x400dc196, not ours). param-grow copies the descriptor table from flash, POOL's row 17 edits with it.
- Emulator (scripts/vt1-ui*.script on out/VT1): LFO (3/3) on a MIDI track, the BLOCKS page with a toggle that holds, POOL in the DEST list (27th of 56 on FM TONE, after MAST, FINE). Behaviour while playing not checked offline.
- VTEM = STEM + the three (pack_build `STAB`): every pack check ok. out/device-tests-vtem/.
- VTEM: brick checker ACCEPT 12/12 (3 Dec), sha256 59b3b96b5f00ae7d37d3b2ec08c3e5b325e9c97ece51ecf259a60878741bc3cf.
- Unit (3 Dec, test-guide's record): VTEM tests 1-5 ok (BLOCKS "a great idea"; MIDI LFO FREE runs with no trig, which also closes STEM's test 3); test 6 not reported. **POOL cosmetic bug**: in the LFO DEST list the cursor's highlight skips the POOL row (selecting it with YES works). Not diagnosed; vitel2's code (row 17's display entry is a likely place). After the tests the unit stayed on the OS UPGRADE screen (entered from SETTINGS, USB plugged in afterwards, Transfer first trying another device); fine after a restart; details asked.
- **Open issue, OS UPGRADE freeze** (VTEM, 3 Dec): entered from SETTINGS > OS UPGRADE with the USB cable unplugged, plugged in afterwards; Transfer never listed the unit, no "receiving", keys dead (frozen); fine after a restart; the next flash (SF1M, same menu) went normally. The receive buffer (0x4038bec0-0x4058bec0) is far from the mods' DDR (0x47e00000), so receiving does not overwrite our code. Suspect [inferred]: the USB attach in upgrade mode runs usb-multi's code while the audio side is stopped. Repro asked (cable in first vs plugged in after; which USB CONFIG). Workaround meanwhile: cable in before entering OS UPGRADE.

## 5. PT1, the performance tools: ARP OFS IN SCALE (arp-modes 0.4, 2026-12-03)

- Hook: the arp step's common tail 0x4002a390 (`add.l d1,d0; add.l d2,d0; bra.s 0x4002a39c`, 6 bytes) -> `jmp am_tail`; d0 the note, d1 12 x octave, d2 the step's offset, a0 the arp state (track = (a0 - 0x405994a8) / 40). SHUF/RAND reach it too; TM does not (it adds no offset).
- Rule (am_ofs, am.c): offset 0, switch off, SCALE CHROMATIC or out of range, MODE CHORD MEMORY (5) -> stock semitones; else snap to the nearest scale note (lower on a tie), then |ofs| scale steps. tm_scale reads the per-track byte's bits one by one now (bit 0 MODE, 1 ROOT, 2 SCALE; 0.3 took ROOT with SCALE) [dnfw facts].
- Switch: SETTINGS > PERSONALIZE > ARP OFS IN SCALE, through core's ev_personalize; the row is a port of upstream elekloader core-dt2 1.1's value rows (core_addrow, core_value_label, rows.c; GPL-2) with the DN2 routines its own rows call (std::string 0x401ceab8, text box 0x40115948, font 0x40294710, invalidate 0x4011ca9a). Stored as Digiwerk's settings bytes 0x405ce940 ('D' 'W' 1 flags; bit 0) in the settings record's unaddressed tail (record 0x405ce85c 'COKi', 66 bytes of settings; saved as 512 bytes to flash 0x40000/0x48000, read back as 256; no stock code names 0x405ce8ae..0x405ce95b), written through the stock writer 0x400bb67e. dnfw uses 0x405ce8ae/af/c1 in the same tail; ours is apart.
- Checks: scripts/pt1_unit.py: 51,200 cases of am_ofs against an independent Python rule from the firmware's scale table, 0 differences, registers kept, unwritten bytes read OFF. scripts/pt1-ui.script: the row on screen, ON kept after reopening, OFF, the bytes 'D' 'W' 1 1, the record's header valid. (Navigation: SETTINGS' cursor does not start at the top: DOWN to SYSTEM, then UP.)
- PTEM = VTEM with arp-modes 0.4 (pack_build `STAB` third field: link records read first). STEM and VTEM rebuild to their handed-over sha256s.
- Not done: the other three tools (degree transpose, direct jump, keyboard hold); the owner gets a cost check before each.
- PTEM: brick checker ACCEPT 12/12 (3 Dec), sha256 cc3d5b6dfa673c7874a6861765a72574d520d5359c68c6c67ce70c437c37edf7; out/device-tests-ptem/.

## 6. DWK1 (2026-12-03)

The single daily build: D04A (EFEM + the stability pack, vitel2's three, ARP OFS IN SCALE, delay WOW) with the stereo
filter (SF1F) and SPRD. Built first as D04B; the owner named it DWK1 before handover. Brick checker ACCEPT 12/12 (DWK1
and the fallback D04A). out/device-tests-dwk1/.
