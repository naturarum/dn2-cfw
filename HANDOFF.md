# Digiwerk: the running log

> **Start with `CLAUDE.md`** (the project in one page), then **`ROADMAP.md`, "Now"**. This file is the log since December
> 2026, oldest first: later entries win over earlier ones. October and November, with the file format and the memory maps,
> are in `HANDOFF-archive.md`. Reports are in `notes/`, build files in `out/` (not in git).

## 2026-12-03: DWK1, the single daily build; a week of use, no new features

The owner asked for one build they use every day, then a week of testing and fixing only ("try and escape the
permanent improvement loop"). **DWK1** (scripts/pack_build.py `STAB['DWK1']`, first built as D04B): EFEM's DSP with the
stereo filter (SF1F: SfSlot at 0x308400 and the filter's code in code3, as the flanger takes their SF1M places;
sharcvm: SPRD 0 = EFEM bit for bit, spread exact, worst block 59.6 % against EFEM's 52.5 %) and every base mod:
stability 0.1, lfo-dejavu 0.3, arp-modes 0.4 (ARP OFS IN SCALE), arp-midi, BLOCKS / POOL / MIDI LFO3 (vitel2),
delay-wow 0.1 (WOW on the delay's G, notes/WOW01), filter-spread, the flanger's and MRB's names, usb-multi. **D04A** is
the same without the stereo filter, the fallback. Both brick checker ACCEPT 12/12; out/device-tests-dwk1/ and the
vault's "DWK1 - the daily build, a week of use". The test-guide session holds the week's list. Open issues to read the
week's answers against: the old busy project that stopped SF1M's DSP at load (load it on D04A first), the OS UPGRADE
freeze when the cable is plugged in after entering it, POOL's missing highlight in the DEST list. Parked until the owner
asks: degree transpose, direct jump, keyboard hold, the sequencer study, the 6-op FM machine. The boot-screen session's
boot-mark 0.3 (BMEM) comes after the week, as DWK2.

## 2026-12-03: BM01, Digiwerk's own start-up animation (boot-mark 0.3, BMEM)

The owner asked to personalize the boot screen further. The power-on screen is the bootloader's (only its 4-letter
version field is ours, already the build name). The main OS has **five** start-up animations (tunnel, boombox, MORE IS
MORE, portrait, dither; lists at 0x4028c694..c6d4); nothing seeds the random generator, so only the tunnel ever plays.
All five rendered offline and shown with three mockups; the owner picked **scan and wave with a version line** (vault
code/Digitone2/Boot screen/). **boot-mark 0.3** (fork examples/boot-mark-dn2, generator scripts/bm1_make_boot.py, link
record scripts/bm1_build.py -> out/BM1): the first list's pointer -> bm_intro, which calls the stock tunnel every frame
(so the boot keeps its stock timeline) and draws over it; 175 frames; the line shows "0.4" and the build's name from the
header cache. A first draft that replaced the tunnel was **refused by the brick checker** (check 8: the UI task started
early and parked before the 400M rung; the harness never released it; out/BMEM-draft150/, notes/BM01 section 5).
**BMEM** (pack_build.py `STAB['BMEM']` = VTEM's mods + `['BM1']`): offline frames = the model's; real boot in the
emulator: the animation the right way up, "0.4  BMEM"; brick checker **ACCEPT 12/12**; out/device-tests-bmem/, vault
"Boot animation test (BMEM)". For DWK2: add `'BM1'` to its STAB link records (boot-mark 0.3 wins over 0.2 by id).
Nothing committed.

## 2026-12-08: DW03, the daily build's third version (DW02 + the BW.RT fix)

The owner, five days into the DWK1 week: "testing is going well ... stable as heck so far!" Builds are named **DW + two
digits** from now on (the owner; DWK1 counts as DW01). Their asks and what came of them:
- **SPRD's picture** ("just the peaks drifting apart", like the Tonverk's): filter-spread 0.2 (link record SF2,
  `scripts/sf2_build.py`), two data sites in FLTR 2's draw and our own glyph invoker; notes/SF01 section 8e.
- **The start-up animation** in the next build: boot-mark 0.3 (BM1, the boot session's BMEM, 12/12).
- **The reverb's CHAR confined to character** ("size needs to be one parameter ... same goes for decay time"): MRB 0.2,
  tables only (every character the hall's mean line length, one pre-delay and early-tap span, decay scale 1, the
  output gains rebalanced); mrbcheck 39/39 bit-identical, cost unchanged; renders out/morph/char-only/; notes/MR02.
- **"stereo gone after switching filters"**: not reproduced (sharcvm, the ColdFire emulator, digikit's coupled emulator
  with DWK1 registered locally, all five filters and back). A cause that fits, verified: BW.RT on POST on one voice made
  every voice mono (SF1's whole-block `late`). **SF2F** keeps only that voice mono (`SF_LATE_PER_VOICE`,
  `verify_sf_bwrt.py`); the owner said do it for DW03.
- "a few points above stock" was a guide for live stability, not a hard rule (memory updated).
- Explained: MRB's knobs, WOW's rates (0.55 + 0.13 Hz, picked, not a standard; depth on purpose above a real deck's).
**DW02** (`STAB['DW02']`, SF1F rebuilt with MRB 0.2) was built and brick-checked (ACCEPT 12/12) but superseded before handover by
**DW03** (`STAB['DW03']` = SF2F, the same main OS byte for byte; brick checker ACCEPT 12/12, sha256 6c0f9c7c...): out/device-tests-dw03/ (TESTS.md, SHA256SUMS,
preview/ the SPRD pictures). pack_build all ok. Next: the owner flashes DW03; then the commit and, after DW03 has run on
the unit, the announcement of the direction (one build instead of picking effects) with the patcher reduced to it.

**Later the same day, DW04** (the owner: "the base firmware needs to have the multi-band compressor. That's why I was
looking to do something lighter with the delay and the reverb"): **SF3C** (`build.py sf_recipe_cf`, CFEM + the stereo
filter): CFEM's code3 holds the compressor and part of MRB, so sf_glue.c, sf_loops.s (substituted to seg_t38c2) and the
SF stubs (stubs3_seg seg_t38c2) go to code2 (23,224 of 24,460 B; the function table learned code2's asm and stubs), and
SfSlot to DDR at 0x80050000 (6,424 B in an 8 KB slot, in the stock reverb's state past MrbSlot, which ends at
0x8001983c, and before MRB's constant data at 0x80058000; key ddr_slot2 checks it; verify_sfp1's slot_of/ours read it).
verify_sf1 SF3C **PASS** (SPRD 0 = CFEM bit for bit, output and memory; the spread exact with the right records in DDR;
worst block 63.2 %, CFEM 56.2 %, CFTE 62.8 %); verify_sf_bwrt SF3C PASS; verify_sf3_fx PASS (the chord sent to the
chorus, delay and reverb: SF3C = CFEM bit for bit; the compressor's, flanger's and stubs' 79 functions at CFEM's
addresses, MRB's code2 functions moved, same sizes). CFEM's DSP rebuilt with MRB 0.2 for the reference. **DW04**
(`STAB['DW04']`, adds comp-ui, param-grow, param-rows, comp-link): pack_build all ok; the emulator: SPRD's picture,
WOW on the delay page and the compressor's pages drawn; brick checker ACCEPT 12/12 (sha256 e257adb0...); out/device-tests-dw04/, vault "DW04 - the daily build on the 3-band compressor". Unknown offline: the DDR latency of
SfSlot (sharcvm counts instructions only): TESTS.md test 3 asks for a busy pattern with SPRD up on several tracks.

**DW04 failed on the unit** (the owner, 12-08: "dw04 crashes on boot with a loud beep"): a fault tone at start-up;
withdrawn (out/device-tests-dw04/ renamed, TESTS.md and the vault copy marked). Not yet known which: (a) SfSlot in DDR
(new: no stock routine had worked on DDR state before; the stock Multimode filter, coefficient routine and amp
envelope touch the right records and buffers every sample for 16 voices, about ten times MRB's DDR traffic, and
sharcvm counts no memory wait; strict alignment in sharcvm runs clean), or (b) CFEM itself (the compressor with MRB),
which never ran on the unit (the 0.4 device round was not played). **T001** = DW04 without the stereo filter (CFEM's
DSP, `STAB['T001']`; test builds are T + three digits from now on, the owner's naming) tells them apart. If (a): an all-L1 SfSlot needs about 5.7 KB in proven places next to the
compressor; the free pieces are 1.9 to 2 KB each (data region, hook save area, code2 tail, CmpTail, FlgSlot's 736 B
tail; the flanger needs its whole ring, 77 ms); a design with one L1 work record swapped per call and only the record
words the stock routines write kept per voice is the candidate.

**T001 ran on the unit** (the owner: "t001 looks ok"), so DW04's fault was SfSlot in DDR. Test builds are named T + three
digits (the owner; DW numbers only for daily builds; the brick checker's quick mode, `scripts/pack_brickcheck.sh -q`,
for builds for the owner's unit, the full run before a public release). **SF4C** (`build.py sf_recipe_cf_l1`, `SF4`,
sf_glue.c `SF_SCATTER`): every piece of the filter's state in L1, in the gaps of the compressor build, per voice a
332 B chunk (its right record and channel): voices 0-4 and the spare record at 0x2e6080 (the data block's tail),
the scratch channel at 0x2e6870 and the head (76 B) at 0x2e6900 behind the stubs' save area, voices 5-9 at 0x2e6950,
voices 10-11 at 0x315cf0 (code2's tail; code2 now ends there), voices 12-13 and the amp record copy at 0x2e2500
(CmpTail's slot tail), voices 14-15 at 0x308140 (FlgSlot's tail; its fill 0x8140). Layout check: 19 blocks, no overlap.
verify_sf1 SF4C PASS (worst block 64.0 %), verify_sf_bwrt SF4C PASS, verify_sf3_fx SF4C PASS. **T002** = DW04's main OS
on SF4C: pack_build all ok, quick brick check 7 PASS 0 FAIL; out/device-tests-t002/.
**T002 on the unit (12-08):** the owner: "t002 boots fine, stereo works, playing it seems stable!!" The compressor
daily build with the stereo filter works with its state in L1 gaps (SF4). Next daily build DW05 = T002's content (after
more playing), then the one-build announcement.

**Project change (12-08):** the owner: loading a project while running "crashes the DSP", starting on a project (even
the busy one) works; no OS UPGRADE freeze since the single build. T001 (no stereo filter): no crash on project change,
so the stereo filter. Suspect: sf_post wrote plane B for every voice with has_r, gated by one global flag (the last
voice's split gate), at the address from the split's table (0x258ee8 + 8 v): during a project change a voice's entry
can be stale or its split skipped. **SF5C** (`SF_POST_GUARD`, recipe SF5C, also `SF_LATE_R8_ONLY` to fit code2: the
late stages' buffer is always in R8): plane B written only for voices whose split ran this block (gate_bits from
sf_amp_post) and only to the voice's own plane B (0x257f68 + 0x100 v, as the table holds in play); skips counted
(post_skip). verify_sf1 / verify_sf_bwrt / verify_sf3_fx SF5C PASS (worst 64.1 %), verify_sf5_guard PASS (voice 3's
entry pointed elsewhere: skipped 20/20, 15 voices stereo; put back: 16). **T003** = T002's main OS on SF5C, quick brick
check 7 PASS 0 FAIL; out/device-tests-t003/. Not reproduced offline: a real project change.
**T003 crashes on a project change too** (the owner, 12-09): the plane-B guard was not it (or not all of it). Ruled
out or weak: the output write (guarded in T003), hook nesting (digikit finding 96: the hooked sites run inside the one
AudioTask, serialised), the effect init's cost (sharcvm: the same on every build). Open hypotheses: (a) a stack
overflow on the voice constructor path (0x1c8c02..0x1c8d51, which a project change runs and which has our sfh_init
and sfh_reset stubs and their C calls; the AudioTask stack is 4,000 B, finding 96; the abort two-tone would say so);
(b) a memory fault in the stock filter routines on a right record in a state a project change produces (a single
tone). Asked the owner for the tone (one tone or two) and for when it crashes (at the load, or at the first note).
**T003's tone** (the owner): one tone, at the load (a memory/instruction fault, before any note: the voice set-up
path). **SF6C / T004**: no C there: the four sfh_reset hooks dropped (0xb82440 resets the 5-word records at
0x250160 + 0x14 v, digikit finding 96; sf_reset always returned), sfh_init a stub.py "setword" step (pending = 0xffff,
then the stock init 0xb81fa4); sf_reset/sf_init left out under SF_SETUP_ASM. pack_build counts the recipe's own SF hooks.
All checks pass (sf1, bwrt, fx, guard; the stub called directly: pending 0xffff, the left record set up, every right
record re-copied after). T004 = T003's main OS on SF6C, quick brick check 0 FAIL; out/device-tests-t004/.
**T004 crashes on a project change too** (12-09). **T005**: a diagnostic: SF7C = SF6C with `faulttone_rep.s` (the fault
tone, then the fault's code and Elektron's fault-record address into reply half-words 8..11 of both reply pages:
code, marker 0xfa17, address low, high; sharcvm with a made-up record: both pages written, tone kept) and
**dsp-fault-dn2 0.1** (ColdFire, ev_draw: once half-word 9 is 0xfa17, latches and draws "DSP <code>" and the address in
its own 3x5 hex digits at 2x; link record DX1, `scripts/dx1_build.py`; emulator with `--poke 80001a30=0507fa179abc001c`:
latched and drawn). pack_build `STAB['T005']`, quick brick check 0 FAIL; out/device-tests-t005/ (sha256 f57e4564...).

**T005 on the unit** (12-09): `DSP 0507 0018AC42` at a project load and when C, D and B were turned together (no
single knob). Elektron's slot-0 ("EMUI") handler 0xb8b546 records DM(I6-1)+1, the active C frame's return address, not
the PC (PARI records PCSTK, ILOPI SHDBG_DBGREG_ILLOP): 0x18ac42 = mrb_set called for knob 4. Two read-only agents: no
stock code or boot block writes block 2 near our code; no BRKCTL/breakpoint set-up; the boot ROM writes code2 as built.
**T006** = SF8C: SF7C + `ft_capture.s` (code2's end, recipe key `asm_tail`, linked after the split objects so nothing
moves; the handlers' park now jumps there, then to ft_fault): PCSTK, PCSTKP, IMASKP, IRPTL, I12, I7, I6, mrb_set's
frame words, SHDBG_BRKSTAT/BRKCTL, SHBTB_CFG, SHDBG_EMUN, MODE1, IMASK into reply words from half-word 12 (marker
0xca970012); dsp-fault 0.2 (DX2). Its screen ran the last two rows together and never turned its page (the DN2 draws on
request): **T007** = SF8C + dsp-fault 0.3 (DX3: four rows, three pages every 3 s by ev_tick setting ctrl+0x20; the
emulator preview shows all three). **T007 on the unit**: frame = mrb_set for knob 3 (SIZE), I12 = mrb_knob's return
(normal), I7 = I6-0x20 (frame live), **PCSTKP 0, IMASKP 0, BRKSTAT 0, BRKCTL 0**: no interrupt and no breakpoint, the
code jumped to IVT slot 0 inside mrb_set's compare chain; SHBTB_CFG 0x8 (Elektron's reset 0x1c135e: DIS 0, INVAL,
SRETDIS). Only with several reverb knobs changed in one block. **Cause: the branch predictor** (rarely taken,
direction-changing code at some addresses; T001's 0x312768 never failed; every-block code is fine anywhere).
**T008** = SF9C: the reverb hook's stub calls `mrb_glue_guarded` (`btb_guard.s`, code2's end): SHBTB_CFG.DIS set, 12
48-bit non-branch instructions (PRM 4-13), mrb_glue_process, DIS cleared; MRB and the glue byte for byte SF8C's.
**T008 held on the unit** (the exact pattern, project loads). Cost (sharcvm, worst 11 cycles a branch): MRB 0.5 % of
a 667k-cycle block (compressor 2.8 %, flanger 1.2 %, stereo filter 4.3 % if they were guarded too). Also found: the
harness verify_sfp1.make kept MRB's DDR for listed names only, so SF7C+ read the stock reverb's state there (NaN):
the names added, fx check PASS for SF8C, SF9C, SFGC. build.py's reach check now reads asm_tail files and counts parks
as entries. Restriction checked and not the cause: PRM 4-14 (1) twelve valid 48-bit instructions after a branch
(T002 had a 124-byte gap and crashed, CETE 16 bytes and ran for hours).
**DW01** (12-09, the owner: MRB only, the first published build is DW01): SFGC = SF9C without ft_capture (the wrapper
at 0x3159d8, the park to ft_fault again), T004's mods (no dsp-fault); main OS = DW04's byte for byte (7a2018ca...);
pack checks ok; out/device-tests-dw01/ (sha256 e28a3515...). Release 0.5.0 prep: docs/release/digiwerk-0.5.0.md
(draft), README draft (one build from 0.5, Marbles linked), the web patcher's branch (worktree .claude/worktrees/wp05:
release.json DW01 0.5.0, packs/DW01.json, Marbles in Sources), uncommitted. **The SPRD lock display "bug" was the test**: sprd-plock.script took its
picture 0.5 s after `down q`, before the emulated OS registered the hold (0.5-1 s, varying, on DW02 too; DEL
failed the same way in DW04's run). Held 2 s, DW04's main OS (= DW01's) shows DEL 9 and SPRD 19, both inverted
(scripts/sprd-lock-hold.script: screens at 0.5, 1 and 2 s). No fix needed.
**DW01 on the unit** (12-10, the owner: "looks very stable") -> **Digiwerk 0.5.0** on the owner's go: one build,
DW01 (played 10 Dec 2026, brick check 12/12). The release notes, the README (one build from 0.5, the tape echo out,
Marbles linked), the web patcher's branch web-patcher-0.4 merged (release.json DW01 0.5.0, packs/DW01.json with the
date, the placeholder DW05.json removed, `make web` all passed), gh-pages replaced with out/patcher/web, tag v0.5.0, a
GitHub release with no files (the web page is the only patcher). The fork: dsp-fault-dn2 0.3 (T006-T008's
diagnostic screen). The patcher on naturarum.dev: handed to the website's session (naturarum.dev/digiwerk/ mirrored
from gh-pages, or digiwerk.naturarum.dev; the owner picks there).
**After 0.5.0 (12-10): the road to 1.0** (the owner; vault "Digiwerk road to 1.0" and "Digiwerk 0.6 ideas"): 0.6
housekeeping = WOW in two halves + a sidechain source per compressor band + the drive; 0.7 microtonal; 0.8 trig
slides; 0.9 leftovers; 1.0 after a stability round. **T009** = DW01 + delay-wow 0.2 (DW2, scripts/dw2_build.py):
up to 64 the wave is 0.1's bit for bit (host test against 0.1, frame for frame), from 64 to 127 it cross-fades to a
slewed random source (rs_run: a target every 600..1799 frames, half-cosine), same depth law; emulator
(dw1_unit.py on DW2): 0 and 1 untouched, 0x4000 +-36, 0x7f00 bounded, registers kept; sha256 b2c489f9...; quick
brick check 7 PASS 5 SKIP; out/device-tests-t009/. Uncommitted. **Trig slides shelved**: BLOCKS holds live sound
word k 100 / stored id 107 that TS01/TS02 used, and delay-wow shares the smoother call 0x4002717e; no second free
live word found; needs its own study. **Sidechain per band, first look**: the master hands cmp_glue one sc pointer
pair (fxio.h; in[2], in[3]); the buses are fixed (out/T6.4/stockcomp/scs_map.txt: track t at 0x258f68 + 0x100 t,
R +0x80), so the glue could pick per band; open: room for 2 more FX values (fx-k 70-96 used, comp-link's tail and
record), G per page, the DSP code's placement. The drive: not located yet.

### 0.6 studies (12-11): per-band sidechain and the drive (nothing built)

- **Sidechain per band: yes, medium.** notes/SCB1-per-band-sidechain.md. k 90..92 (already in comp-link's tail and
  kit words) carry the sources; rows from 0x158 (six, DUAL pairs); comp-ui knob G per page + the DUAL swap; comp-link:
  k 93 as a "valid" flag, old kits seeded from k 65 (storage: second reviewer); DSP: glue picks the bus per band by the
  stock rule (DUAL byte DM 0x257aa4), mbcomp step 2 reads the band or its bus with the band's own filter state. Worst
  case = today's self mode.
- **Drive: located and measured.** notes/DRV1-drive-study.md, out/DRV1/. Track OVER = 0x1cdb56 (setup 0x1c90d4, calls
  0x1c95c9 PRE / 0x1c9935 POST, the latter already our sfh_late1): clip(g x) then three u(2-|u|), wet = min(8r, 1),
  g = 0.1534 + 0.8466 r^2 capped at 1; runs for 16 voices always, 8,064 instr/block. Master: four stages at 2x
  (0x1c6664 -> 0x1cdc30 -> 0xb82728), 5,732 instr/block. The 0.693 ceiling is not the master drive at k 68 = 0 (open).
  Options and sizes in the note; the open design question is the tube/folder selector (no spare per-track value).
- Awaiting the owner: which drive (track or master), which selector; T009 listening.
- **Track drive (12-11, owner's choices):** OD.RT off = stock tube PRE, on = a wavefolder at the POST call (our
  sfh_late1), mono under the stereo filter accepted. notes/DRV2-track-folder-design.md, renders out/DRV2/ab/. Folder
  candidates: FM Drum's stock fold 0x1c8832 by direct call (notes/DRV3-fm-drum-fold.md; 2,376 instr/call) or our own
  (soft triangle, Buchla 259 cells). Awaiting the owner's pick by ear. Nothing built.
- **T010 / T011 built (12-11):** T009 + the Buchla 259-style folder at the POST overdrive call (DSP recipes DRVN: the
  shape the owner liked, R3 = 100k in all cells; DRVP: the paper's values; tools/dspsplice/src/drv_b259.s, non-SIMD,
  audit clean, constants as literals, stock drive state kept; notes/DRV5-b259-unit-candidate.md) + drive-type 0.1
  (DT1, scripts/dt1_build.py: row 0x131 named Drive Type / OD.TY, TUBE / FOLD; emulator-checked). pack_build: PROBES
  and STAB entries, WHERE + DT1. Quick brick check 7/0/5 on both. out/device-tests-t010/, vault note. code2 has 38-40
  bytes left. Known: first-block polarity (gv starts at A0 < 0 when s5 = 0), OVER range untuned. Awaiting the unit.
  All uncommitted.

### Tidy-up (12-12)

- The hand-over folders `out/device-tests-NAME/` moved to `out/device-tests/{0.6,release,daily,crash-hunt,features}/name/`
  with an `INDEX.md`; older entries above still name the old paths. `out/NAME/` build folders did not move.
- The vault folder `code/Digitone2/` is sorted into Releases, Test builds, Studies, Community, Patcher, Boot screen,
  Reference, with `Start here.md` as its index; current notes stay at its top level. Nothing deleted.

### The drive before the filter (12-15)

- The owner on T010: the folder "sounds great", the switch works, but the drive should be pre-filter.
- **T012 / T013** (out/device-tests/0.6/t012/, vault note, notes/DRV6-drive-pre-filter.md): DSP recipes DRQN / DRQP.
  Every voice takes the pre-filter drive call (0x1c94dd made an unconditional JUMP), no voice the post-filter one
  (0x1c98e8), the call 0x1c95c9 hooked to `drv_pre` (tools/dspsplice/src/drv_b259p.s): SV (the stock loop's LEFTZ of
  the OD.RT byte) -> the stock tube, else the folder. A folder voice keeps its stereo filter. Main OS = T010's.
- **The 72-byte rule was broken by DRVN / DRVP** (38 / 40 B between code2's end and the voice data at 0x315cf0;
  btb_guard.s, PRM 4-14). drv_b259p.s is shorter (pushes, one buffer, no SCHI clamp): 100 / 102 B. build.py: recipe
  key `code2_gap` refuses less than 72; key `always` (a stock conditional JUMP -> the stock absolute JUMP); the reach
  check takes hook labels as entries. pack_build.py: PROBES, STAB T012 / T013, the hook count with drv_pre, a check
  of the `always` patches.
- selas: `IF cc JUMP (PC,.label)` assembles with offset 0 (a jump to itself) and passes the audit; use a number.
  A conditional JUMP to a label or address is the absolute form (not stock's for SV).
- Checks: standalone and image bit for bit (out/DRV6/), audit clean, pack ok, quick brick check 7/0/5.
- Open: the knob's picture still says PRE FLTR / POST FLTR (needs drive-type 0.2); OVER's range; first-block
  polarity. All uncommitted; the sample-machine session edits build.py and pack_build.py in the same checkout.

### T014: the tube rewritten, the folder shape chosen, the knob's picture (12-15)

- The owner on T013: prefers the 2nd folder shape (P), keep it; then "for T014 ... also rewrite the tube drive ...
  more analog ... a bit more range", lean, no more memory or DSP.
- **T014** (out/device-tests/0.6/t014/, vault note, notes/DRV7-tube.md) = DSP **DRTP** + main OS with **drive-type
  0.2** (link record DT2, scripts/dt2_build.py, scripts/dt2-ui.script).
  - DRTP = DRQP with drv_pre's JUMP to `drv_tube` (tools/dspsplice/src/drv_tube.s): gv = G (2 + K2 G), u = clip(gv x
    + B), s = p(p(u)) - SB, the stock wet and state. 526 instr/call (= stock), 266 B in **L1 block 1 after code4
    (0x2e4f48, build.py key code5 / asm5: the SAMPLE voice's room in SM1C/SM2A)**: a build with both needs a new
    home for one. Standalone and image checks bit for bit (out/DRV7/), audit clean.
  - drive-type 0.2: row 0x131's display-entry invoker (0x400bc6e0, shared with BW.RT and SR.RT) -> drvt_glyph on the
    first tick: TUBE / FOLD and a curve, at stock's own place (rows y+1..y+15, columns x+2..x+16). Emulator: DT2 and
    the complete T014.
- pack_build.py: PROBES DRTP, STAB T014, WHERE + DT2. Quick brick check 7/0/5.
- A/B renders of the candidates and the built law: out/DRV7/ab/, out/DRV7/ab_tube.py.
- All uncommitted (main checkout and the elekloader fork).

## T015 (12-17): the drive twice a sample, after T014 on the unit (notes/DRV8-drive-2x.md)

The owner played T014: the tube "sounds great" (keep its volume at the stock tube's), the folder harsh in the last
fifth of OVER, aliasing on high notes in both, FOLD's zigzag reads as a triangle wave, **the WOW in two halves is
approved**. Asked about running the curves twice a sample: "With 2x".

- **T015** (out/device-tests/0.6/t015/, vault note) = DSP **DR2P** + main OS with **drive-type 0.3** (link record DT3,
  scripts/dt3_build.py). sha256 57c37962...0704e. Not run on the unit by me.
- DR2P = SFGC + `drv_fold2.s` (drv_pre, the folder) and `drv_tube2.s`, both in code5; code2 is SFGC's again. Each
  curve at the midpoint and at the sample, weights 1/4, 1/2, 1/4; the previous sample across calls in the drive
  state's word s4 (nothing reads it: out/DRV8/poison.txt). Tube: level trim 0.80 + 0.13 G. Folder: 6.5 V at the top,
  G0' = max(G0, s1) (no polarity flip in a voice's first block). Both return early when the wet is 0 for the block.
- Cost: tube 1,068 a call, folder 1,568, either 46-48 at OVER 0 (stock 526). Block against DW01: -1.9 % at OVER 0,
  +2.3 % all on TUBE, +4.0 % all on FOLD.
- Checks: standalone and image bit for bit (out/DRV8/run_drv8.py, verify_drv8.py), audit no findings, pack 18 ok,
  quick brick check 7/0/5.
- selas: the early return's `IF EQ JUMP (PC,n)` carries a number; `out/DRV8/out_offsets.py` works it out from the
  listing after any change to the lines between the jump and the way out.
- **A mistake to know of**: out/DRV8/measure.py's folder model rectified the curve (copysign) until it was checked
  against the routine's reference. Folder figures given to the owner before the build were from the wrong curve;
  notes/DRV8 has the corrected ones.
- All uncommitted (dn2-cfw and the elekloader fork), with the rest of the 0.6 drive work.

## T016 (12-17): FOLD is FM Drum's own fold (notes/DRV9-fm-drum-fold.md)

The owner played T015: Elektron's overdrive "does have about the same amount of aliasing", so **the tube stays as
T015's**; the folder "doesn't really sound as good as the one on the FM drum machine ... let's use Elektron's folder
routine for the folder".

- **T016** (out/device-tests/0.6/t016/, vault note) = DSP **DRFM** + T015's main OS (drive-type 0.3, DT3). sha256
  4e2d8521...8979. Not run on the unit by me.
- DRFM = DR2P with `drv_fold2.s` replaced by `drv_fmfold.s`: drv_pre, and for OD.RT 1 an adapter (58 instructions)
  that lends the voice's drive state to the stock fold `0x1c8832` (DRV3) and calls it as C does. Gain target 0.07 +
  (OVER/127)^2 from the drive's s0; the wet and the gain's position shared with the tube; s0, s1, s4 put back after
  the call; OVER 0 returns in 28 instructions.
- Checks: the adapter against Elektron's routine in the stock image, bit for bit (out/DRV9/run_drv9.py); image
  check (verify_drv9.py: (a)-(e) pass; its (f) found no FM Drum call with row 1 as the machine, so
  out/DRV9/probe_modes.py does it with row 0: same MODE1, our call no deeper on the stack); the spare state words
  unread (out/DRV8/poison_fold_words.txt); M4 changed by the fold and not relied on by the voice loop; audit no
  findings; pack 18 ok; quick brick check 7/0/5.
- Cost: fold 2,434 a call; all 16 on FOLD +7.3 % of the block over DW01.
- Open: the level into the fold against FM Drum's own was not compared. All uncommitted.

## DW06 (12-21): the 0.6 release candidate

The owner played T016: FOLD sounds as the FM Drum machine's with a little more range, the aliasing is the stock
fold's, TUBE as before; a busy patch with p-locks on OD.TY and OVER; eight tracks on full FOLD for two to three
minutes, nothing slowed or stopped. "Do we have a Release candidate then?"

- **DW06** (out/device-tests/release/dw06/, vault note) = T016 under its release name: pack_build `STAB['DW06']`, the
  same DSP section (DRFM) and the same main OS (build records equal but for the name and the container). sha256
  8efd4c63...5749. DW02 to DW05 were taken by the daily builds before 0.5.0.
- 0.6 = 0.5.0 + the track drive's two types before the filter (TUBE ours, FOLD = FM Drum's fold) + WOW in two
  halves. Not in: the per-band sidechain (notes/SCB1).
- Left before a release, all on the owner's word: playing time; the release notes (docs/release/), the README and
  the web patcher's page for DW06; committing the 0.6 work (dn2-cfw and the elekloader fork, all uncommitted);
  publishing.
- Full brick check on DW06 (12-21): ACCEPT, 12 PASS, 0 FAIL, 0 SKIP (out/DW06/brickcheck.log).

**SPRD press-to-flip, study only (12-21, notes/SF02-sprd-flip-study.md).** **Dropped by the owner 12-22; nothing to
build, SPRD stays as in 0.5.0.** The owner: no range change; clockwise
widens, a press on knob B swaps the sides, "otherwise I wanna drop this idea". Emulator (out/SFN, stock DSP): key id
0x2a = B's push (flags 1 / 9 / 0x10), encoder B = 2; every track-level set goes through FUN_40037326 and takes
negative values; the rule tried at its entry works (5 -> press -> -5 -> clockwise -6, -7 -> counter-clockwise stops at
0). **Elektron's lock store 0x4003ceee refuses negative values**, so a lock cannot carry the side. Save/load and the
smoother's sign are unit-only. Two routes in the note: A the sign of SPRD (per sound, hooks around the lock code), B
a 0/1 parameter of its own in sound slot k 65 (sent per voice, never read by the stock DSP, not saved by stock:
needs a row and a stored id; lockable per step). Nothing built for a unit; DW06 unchanged.

## The sampler, SM01 to SM10 (12-12 to 12-22; each build's evidence is in its note)

| build | what it proved | on the unit | note |
|---|---|---|---|
| SM01 | the whole chain: computer, +Drive, DSP, a SAMPLE voice; 2.4 s of samples | held 12-15 | SMP1 |
| SM02, SM03 | probes: the DSP's upper memory, six new places for DSP code | their probes ran on SM04 12-16 | SMP2 |
| SM04 | one page like the Digitakt's, the engine in places B, C and D, a 16 MB pool | held 12-16, places C and D with 16 voices | SMP6 |
| SM05 | the engine in place C (0x20088400) from power-on; the Digitakt's fast link works here: 2.9 MB/s | held 12-17 | SMP7 |
| SM06 | up to 400 MB on the +Drive, loaded by a task of our own: 99 MB in 20 to 23 s; the boot guard | held 12-17, sending lagged the unit | SMP8 |
| SM07 | a send that gives way; LFOs on SAMPLE's knobs | held 12-21 | SMP9 |
| SM08 | the 64-slot library and its web page; the final format 'DWS4'; the whole 400 MB playable | with SM10 | SMP10 |
| SM09 | SAMPLE on one page over its waveform | with SM10 | SMP11 |
| SM10 | hundredths on STRT, LEN and LOOP, playheads, the sample list, sample locks | **held 12-22, its whole test list** | SMP12 |

DSP recipes: SM5A, SM6A, SM8A (SM08, SM09), SM9A (SM10). Main OS: sample-machine-dn2 and sample-store-dn2 in the elekloader
fork. Left for the next build: the page says so when LEN is at 0.

## 0.6 waits for the basic sampler (12-22, the owner)

"maybe we could wait until the basic sampler is ready and put it in 0.6, otherwise it's a bit small", then "Wait for
the sampler". So 0.6 = DW06's drive and WOW + the mono single-sample sampler, one build. DW06 is not released by itself
and stays unchanged. docs/release/digiwerk-0.6.0.md is a draft on hold (no sampler section; DW06's name and sha256
are placeholders for the joined build's). The vault plan named "Digiwerk 0.7 - the sampler" is now 0.6's.

**Where the two DSPs meet (read from the build records of DRFM and SM8A = SM08's and SM09's DSP; nothing built).**
The SAMPLE engine is in place C since SM05, so the note in DRV7 ("fills that room to within 14 bytes") is out of date:
what shares code5 with the drive today is the sample link's code.
- code5 in SM8A: 0x2e4f48-0x2e59b8 = 2,672 B, 2,034 used, 638 left; the engine's state is above it at 0x2e5a00.
- the drive (drv_fmfold.s + drv_tube2.s, all of DRFM's code5): 686 B. **48 B short as both stand.**
- The public build drops test commands from the link (plan item 6), which frees code5; by how much is not measured.
- Hooks differ: the drive at 0x1c95c9, SAMPLE at the voice dispatch and the machine lookup's entry 5.
- Not looked at: the main OS side (DW2 + DT3 beside the sample mods, which are linked on DW1), DSP load with both.

## The one build for 0.6, and a screensaver: two studies (12-22)

- **notes/JN1-one-build-study.md.** The owner: "we're definitely merging these two for 0.6". A trial build JN1A (out/JN1,
  out/JN1A; nothing shared edited, never for the unit) links DW06's drive and WOW with SM09's sampler. The 48 B shortage
  goes away by moving SmpEng from 0x2e5a00 to 0x2e5ac0. The sampler's and the drive's sharcvm checks pass on it, and
  SAMPLE through TUBE and FOLD; it boots in the emulator with DW06's and SM09's screens. SM10's sampler links and passes too (JN2A).
  SM10 held on the
  unit the same day, so the real join is next.
- **notes/SCR1-screensaver-study.md.** The owner's idea. Elektron dims the panel after 5 minutes and draws black after 60
  (`TimeoutView`); two vtable pointers would put a drawing there. The owner's pick: a sine that
  folds and unfolds (note, section 4; out/SCR1/wavefold.html). Nothing built.
- **The screensaver's look is settled** (12-22, the owner on the preview: "love the wavefolding sine! perfect").

## The project's guide files put in order (12-22)

The owner asked whether the guides still capture the project. They did not: no CLAUDE.md, a roadmap that stopped on
11-17, and a handoff whose "start here" was from October. Now: `CLAUDE.md` (what, where, rules, commands, traps), `ROADMAP.md`
with a current "Now", the road to 1.0, releases and dropped ideas on top of the October and November record, and this log
starting in December. The first half of the log is `HANDOFF-archive.md`, word for word.

## DW07, the 0.6 release candidate, and its twin DW7T (12-22)

The owner: "sample version is done, we are about ready to build 0.6"; the machine is called SAMPLER. The join is in the shared
scripts (notes/JN1 section 5): DSP RC6A, packs DW07 (public) and DW7T (the same with the sampler's test commands, never
published). In it: DW06's drive and WOW, the sampler's 1.0 mods (notes/SMP13, the sampler session's), the folding-sine
screensaver (notes/SCR1 section 5; the owner: "Yes, in 0.6") and a start-up animation that says 0.6.
README, CREDITS, VENDOR, the release notes, the patcher's tour and release.json are written for 0.6 and uncommitted.
Nothing of DW07 has run on a unit yet.

## DW07 and DW7T handed over (12-22, evening)

The first DW07 (`01339d1d...`) had a fault of SM04 to SM11: SAMPLER's rows took over seven of WAVETONE's slots (wrong starting values for a
WAVETONE chosen afresh, SAMPLER's names in its LFO destinations). Found on the screen walks, fixed in sample-machine 1.0
`0cc9c1af...` (notes/SMP13 section 6). Rebuilt: **DW07 `7014b16e2652...`, DW7T `9336249e4066...`**, every offline check repeated (notes/JN1
section 5). In `out/device-tests/release/dw07/`; DW7T is flashed first. Not yet on the unit. Nothing
committed or pushed. Naming: the owner wants one code per release candidate from the next release on; not decided how.

## 2026-12-23: DW07 on the unit, and the Sample Library page's new look

DW07 plays on the owner's Digitone: samples load, the screensaver is good, new samples sent from the new page play, and the library filled
as far as it goes (scripts/full_library.py, files in out/device-tests/release/dw07/full-library/) still plays fine. "I think we have a
very good fw". Left: the full library loading at power-on. The pack and the page now say played 23 Dec 2026. The Sample Library page has the site's
look (look.js: the panel, the 64 slots as squares, pixel waveforms); the patcher's page has a menu entry and a fourth step for it.
Tests: test.mjs and test_library.mjs pass, the page's actions tried by hand in the demo. State: ROADMAP "Now".

## 2026-12-24: Digiwerk 0.6.0 published

The last check: the library, filled as far as it goes, loaded at power-on on the owner's Digitone ("albeit slowly") and plays. The owner:
"publish 0.6!!!". Published: the elekloader fork's branch `dn2-1.12` (cc78cbc), this repository from a release branch on the public `main`, the tag and release v0.6.0 without files, and the patcher with the
Sample Library page on gh-pages (naturarum.dev/digiwerk passes it through).

## 2026-12-25 to 29 Dec 2026: 0.7.0

- **The storage** (25 to 27 Dec, notes/SMP16): samples on the +Drive in folders, 1,016 slots for every project in its own file, a journal for power cuts, 0.6's library taken over where it lies. Test builds SM12 and DW08.
- **The reverb** (27 to 29 Dec, notes/MR04): the owner wanted a bigger change. Three reverbs on a switch, written by hand for the sound processor. RV02 to RV05 and MS02 stopped or raised alarms on the unit, MS04 crackled. The cause,
  found by taking a recording of the reverb's own USB channels apart: our code lay in L1 blocks that hold the data caches. The manual forbids it (PRM 8-2); an instruction gets lost behind a cache miss. With the loops in L2 (MS05)
  it is clean: two copies side by side, 421,712 blocks, not one sample different. Every test build's story is in the note.
- **MULTI** (24 to 28 Dec, notes/MSM1): the multi-sample machine, first on 0.6's storage (MS01, never played), then on the new one (MS02 to MS05). On the unit since 28 Dec.
- **The library page** (28 and 29 Dec, notes/MSM1 section 12): samples and multi-samples side by side, the project's slots as maps, where a sound is on the Digitone, an editor for multi-samples. A second reviewer went over everything it writes.
- **DW70** (29 Dec 2026): the release candidate, played and released. Tests: `tools/patcher/web/test_*.mjs`, `test_drive_page.js` in a browser, `scripts/mu_unit.py`, `sme_unit.py`, `tools/dspsplice/verify_join.py MS5A`, `verify_mrb2.py RC9G`, `blockrule.py MS5A`.

## 2026-12-29: 0.7.1

- **Why:** dn2mk2, RIFT and Wishes keep their samples in one library on the +Drive. 0.6.0's and 0.7.0's samples lay in the same range without an entry in it, so the two sides could overwrite each other.
- **The storage** (sample-store 1.4, notes/SMP17): every sample of ours and our tables have an entry there now, which all versions of the three go round; what is in the list is never written over. A power cut at every single write is part of the tests (`scripts/shared_unit.py`).
- **A sample lock** set with a single move in the list kept the track's own sample (sample-machine 1.4, notes/SMP16 section 16).
- **The KEY wave** took its root by SCALE's per-track switch (lfo-dejavu 0.4). Found by the port of the wave to Wishes.
- **The library page** says when samples of other firmwares count as used.
- **DW71**: the full brick check, 12 of 12; played on a Digitone II on 29 Dec 2026. The sound engine is DW70's. `scripts/emu_flags_check.py` names places where the emulator works out a wrong flag.

## 2026-12-30: 0.7.2

- **Why:** Multitone starts firmwares from the +Drive and keeps 0x47800000 to 0x47F10000 for itself. 0.6.0 to 0.7.1 have a table and all their code there (notes/FB01).
- **The memory:** builds are linked in a lower window now (`ELEKLOADER_DN2_WINDOW=low`, `LOW` in scripts/pack_build.py), param-grow's table and sample-store's claim moved with it. Not one byte of the store's code changed.
- **The header says 1.12**, all of it Elektron's own (issue 7). The build's name is in the mod build-name, which the start-up animation shows.
- **A good start is reported** to Multitone once the screen and the sound engine have run for half a minute (guest-ok, after the MIT kit). It has not run in a slot yet.
- **The patcher sends over USB:** the build or Elektron's own file, in Chrome, Edge and Brave (`tools/patcher/web/osupdate.js`, notes/FT01). Rule for everyone who sends updates: nothing is started between YES on the Digitone and its restart.
- **DW72**: the full brick check, 12 of 12; played on a Digitone II on 30 Dec 2026. The sound engine is 0.7.1's, byte for byte.
