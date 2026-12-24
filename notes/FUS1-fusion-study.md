# FUS1: Digiwerk's effects and dn2mk2's machines in one firmware, a study (2026-12-12)

Offline and read-only. Nothing built for the unit, nothing committed, nobody contacted, nothing published.
Starts from the vault's "Fused firmware - first look" and notes/CS02-community-sweep.md.

Marks: **[V]** read in code or measured here, **[I]** inferred, **[open]** not checked. No size of work is given
anywhere: only measured bytes, sites and line counts.

## 0. Verdict

| road | answer |
|---|---|
| (a) Digiwerk's effects into dn2mk2 (contribution or fork) | **Yes, possible.** No hard blocker found. Three unknowns stand before any size (U1, U2, U3 below). The result is AGPL-3.0 and on OS 1.11. |
| (b) dn2mk2's sample machines into Digiwerk | **No, not into this repository as it stands** (AGPL code cannot come into a GPL-2.0-or-later tree). As an AGPL fork built with our tools it is possible, but it holds every work item of (a) plus their 1.12 port and their build chain: the larger road. |

Either way the two cannot be merged by applying one tool to the other's image (section 4), the DSP's fast memory
has to be laid out anew (section 1), and one of the two reverbs goes.

First proof (emulator only, section 6.3): our flanger alone, relinked into L1 block 2, spliced into dn2mk2 v0.96's
published DSP image, run in our SHARC VM: stock voices and the flanger render as before, their added blocks untouched.

## What was compared

- **dn2mk2**: vendor/dn2mk2-firmware (github.com/De-Pattern/dn2mk2-firmware, AGPL-3.0), main at `bd96621a`
  (2026-12-11), VERSION 0.96. Its published build, taken from the clone's `builds` branch:
  `v0.96-RECCLEAR/DN2mod_v0.96_RECCLEAR_OS1.11.syx`, sha256 `d33c2b10...c25ff`, the same as its gate record. Also
  its pulled 1.12 test build `test/v0.73-t1-OS112/...OS1.12.syx` (sha256 `48711167...d235`).
- **Digiwerk**: out/DW01/DW01.syx (MAIN OS sha256 `7a2018ca...`), its DSP section the SFGC recipe's
  (out/SFGC/SFGC-dsp/section7.bin, sha256 `62eac896...`, the same bytes as DW01's section 7) [V].
- Sections 3 and 7 of the five images (stock 1.11, stock 1.12, the two dn2mk2 builds, DW01) were unpacked with
  dn2mk2's own loader, run as a tool, into out/FUS1/ (git-ignored). The diffs are our scripts' (scratch, not kept);
  their results are out/FUS1/cf-diff.json and out/FUS1/*.dsp-diff.json. No AGPL code was copied into this
  repository.
- Stock section 7 is byte-identical in 1.11 and 1.12 (sha256 `336e340a...15e2`) [V].

## 1. DSP memory

Addresses are SHARC byte addresses (the boot stream loads them at +0x28000000 for L1).

### 1.1 What each build loads or fills beyond stock [V, from the two boot streams]

| region | dn2mk2 v0.96 | Digiwerk DW01 | collide? |
|---|---|---|---|
| **L1 block 1 tail, 0x2dd600-0x2e7000** | all of it written (0x2dd600-0x2e7000, 39,424 B): 684 B of code and tables (idle timer 0x2dea00, block count 0x2dec00, entry mark 0x2ded00, the 16-entry machine lookup 0x2dee00, a shared tail 0x2e0500), the rest zero fills for state | 0x2dd600-0x2e6fdc: code 0x2dd600-0x2e1c0a (17,930 B) and 0x2e2900-0x2e4eea (9,706 B), data 0x2e6000, compressor state, 10 of the stereo filter's voices, the hooks' save area | **Yes, the whole range** |
| **L1 block 2, 0x300000-0x315f8c** | nothing | flanger state 0x300000 (33,088 B), code 0x308400-0x30ff62 (31,586 B) and 0x310000-0x315aaa (23,210 B), 4 filter voices | No |
| **L2 above the stock image** (stock ends 0x2008823c) | 0x200a0000-0x200a9200 state and tables, 0x200a9400-0x200aac14 the Digitakt reader's coefficients, 0x200ab000-0x200abf80 plate code, 0x200c0000-0x200e4000 PERC/Machinedrum/Monomachine code (142,752 B), 0x200e4000-0x200ea000 the sample machines' code (21,736 B) and the preview mixer. At run time also 0x20098400-0x2009c400 (plate lines) and 0x200aff00 (plate's saved registers) [V in src/dnfw/waverider/dsp.py, not in the stream] | nothing | No |
| **DDR inside stock's claim** (to 0x8052fbe0) | writes 0x800587f8-0x800588f8, the stock FX function's mix-stage input (their memmap.json) | MRB's state in the stock reverb's own state 0x80000018-0x8001983c (run time), constants 0x80058000-0x8005812c (the page to 0x80059000 reserved) | **The reverb only**: see 1.3 |
| **DDR above stock** | 0x81212000 and 0x81216000 tables, 0x82000000-0x82062000 Machinedrum tables, 0x82200000-0x82220000 delay lines, 0x82690000-0x826ce100 plate, **0x84000000 the sample pool** (directory, then frames) | nothing | No |
| **eMMC** | sectors 0x600000 and up (3 GiB): pool image, per-project lists, tunings, banks, settings sector 0x6ff000, the +Drive library from 0x700000 (their docs/memory-map.md) | none of ours [I: no mod of ours calls the block driver] | No |

- The pool: their docs give 400 MB from 0x84000000 (`POOL_BYTES`; a probe in their source reaches 0x9cf00000) [V in
  docs and src/dnfw/sampler/machines.py; the pool's end not recomputed].
- Not all of their L1 fill is in use. Their own layout file marks 0x2e0500-0x2e5400 as the former PING, GRAN and
  SHFT rooms, with PING "removed (v0.45)" and its state "no longer loaded or read by anything shipped" [V, comments
  in dsp.py]. **U1 [open]: which words of 0x2e05b8-0x2e5400 v0.96 still reads or writes.** Their
  scripts/sharc_memmap.py traces exactly that; it was not run (it needs their runner and the other OS files).

### 1.2 Patched stock sites [V]

| | sites (software address) |
|---|---|
| dn2mk2 | 6: 0x1c9448 (entry to their voices, after the Swarmer loop), 0x1c2958 (the machine lookup's base, moved to 0x2dee04), 0x1c9fb9 and 0x1c9fd2 (the per-block driver: entry mark, preview mix), 0xb88abb (the idle task's back edge), 0xb8370c (inside the stock reverb function: the plate) |
| Digiwerk | 18: the FX calls 0x1c1be1, 0x1c1695, 0x1c215c, 0x1c16bb, 0x1c1d11, 0x1c1643; the stereo filter's ten 0x1c9268, 0x1c98af, 0x1c99cc, 0x1c3054, 0x1c8d2b, 0x1c964b, 0x1c9716, 0x1c9935, 0x1c9b7a, 0x1c9b8f; the fault tones 0x1c07c7, 0x1c1431 |

No byte is patched by both. The nearest pair: their 0x1c9448 and our 0x1c9269 / 0x1c964c, in the same voice routine.

### 1.3 Functional clashes (no shared byte, still a clash)

- **The reverb.** We redirect the caller's jump to the stock reverb (0x1c1d11 -> our stub; MRB runs in its place and
  keeps its state in the stock reverb's DDR). They patch inside that stock function (0xb8370c) to run their plate
  and write its 64 samples at 0x800587f8. With both, the plate is never reached unless our stub calls the stock
  function [I; whether our stub ever calls 0xb836bc was not checked]. One reverb per build.
- **The stereo filter and their voices.** Our ten filter hooks sit on the stock voice path. Their voices write the
  track buffers (0x804acf90 + 0x80 t) from their own loop. Whether our filter touches a track that plays one of
  their machines, and what the frame tells it then: **[open]**.
- **The machine lookup.** Their 16-entry table at 0x2dee04 lies inside our first code region.
- **DSP reply bytes.** Their idle timer writes reply words 1, 3 and 4 (bytes 4-7, 0xc-0x13) and their block counter
  word 2 (bytes 8-0xb) of both reply pages [V, idle_load.asm and block_count.asm comments]. Our compressor's
  gain-reduction meters are reply bytes 0x10-0x15 [V, comp-ui]. **Bytes 0x10-0x13 are claimed by both.**
  Their status block uses reply bytes 0xa9c-0xabb; our comp-link uses the other direction's tail (ColdFire to DSP,
  frame bytes 0xa80-0xabb): no clash there [V on both texts; I that the two directions do not share a buffer].

### 1.4 Can the code move?

- **Ours: relinkable** [V]. C compiled with selcc, stubs and assembly with selas, linked by seld from a generated
  LDF at fixed addresses; functions are fitted to four code regions by the build (tools/dspsplice/build.py). Moving
  a region is a recipe change and a rebuild, then our project's rule applies: code and hot data only where ours has
  already run on the unit. L2 has never held our code; build.py even lists 0x200918c0-0x200c2000 as forbidden for
  data (dnfw's finding of live pointers there).
- **Theirs: not position-independent, but regenerable** [V in part]. Their DSP code is assembly generated from a
  Python description, with data addresses written in as absolute literals (e.g. `DM(0x2dde00)`) taken from the
  layout constants in src/dnfw/waverider/dsp.py; the committed objects carry a fixed load address and their reader
  refuses relocations. Changing a constant and regenerating moves a region [I: not tried]. They use the same
  assembler as we do: selache at commit 2b26d3b, our pin [V].
- A conflict of evidence to settle: we keep data out of L2 0x200918c0-0x200c2000; they run state at 0x200a0000 and
  plate lines at 0x20098400 on testers' units, and cite complex-ping's mods as proof of L2 to 0x200b0000 on units.
- L1 block 2: they once put code there and the instrument went silent (their docs/waverider-dsp-silence.md; the
  note rules out "block 2 cannot hold code" and points at the cache carved from block 2's top). Ours has run there
  on the unit since the tape delay. Their layout leaves block 2 empty [V].

### 1.5 What a fused layout needs

Block 2 is ours and full (regions left: 14 to 556 B [V, build.json]). Block 1's tail cannot hold both. So one of:
their state leaves block 1 (they moved it there from L2 and DDR for speed: an L2 access costs them about 4
instruction times, a DDR one about 10, their docs/dsp-cost.md); or our two block-1 code regions (27,636 B) and
their state share it after U1 shows how much of their fill is dead; or our code goes to L2 (new ground for us).
Nobody has such a layout. No number until U1 is answered.

## 2. ColdFire

### 2.1 Patch sites [V]

| | edited runs below the stock image's end | bytes |
|---|---|---|
| dn2mk2 v0.96 against stock 1.11 | 189 | 1,221 |
| DW01 against stock 1.12 | 306 | 1,068 |

Their 189 runs were moved to 1.12 addresses with their own address map (41 matched runs; all 189 placed) and
checked a second way against their 1.12 test build (188 runs): the same ten overlaps both ways.

| site (1.12) | Digiwerk | dn2mk2 | kind |
|---|---|---|---|
| 0x400187f6, 0x4005f9c2, 0x400d91bc-c8, 0x400da040 | arp-midi (the arp on MIDI tracks) | their arp on MIDI tracks | the same feature twice |
| 0x4002a390 | arp-modes (ARP OFS IN SCALE) | arpscale | the same feature twice |
| 0x4012b490 | core's MIDI note event (the MIDI task's note loop) | degreetranspose | different features, one site |
| 0x4002717e | delay-wow (the frame handler's FX smoother call) | a `jsr` into their code at 0x46ae1fe6 | one shared call |
| 0x400272d4 | lfo-dejavu's frame hook | a `jsr` to 0x46ac7c40 | one shared call |
| 0x4002e464, 0x4002e4ca | core's `ev_tick` and `ev_draw` | their UI tick and screen draw | both platforms' hook points |

Near misses (within 16 bytes, no shared byte): the start-up calls at 0x4000053c (our boot copier) and 0x40000540
(their loader); the PERSONALIZE menu routine (ours 0x400987a2, theirs 0x40098795); the sound-slot routine (vitel2's
POOL at 0x400dc18e, their slot hook at 0x400dc196).

Not colliding: param-grow's 149 sites (v0.96 does not move the parameter table; an older mod of that line, lfo4,
did), their two caves in MAIN OS's padding (0x4028da70 loader, 0x402d0664-0x402d0872 stubs) [V].

### 2.2 RAM and the appended image [V]

| | dn2mk2 v0.96 | DW01 |
|---|---|---|
| MAIN OS grows by | 279,068 B | 27,364 B |
| run-time code and data | 0x46708000, 0x4670c000, 0x4670f800, 0x467a8000, 0x467b8000, 0x46ac0000-0x46ae3246, 0x46af0000-0x46af1aac, a chunk at 0x47000000 (their gate record) | 0x47d00000-0x47d10000 (the grown parameter table), 0x47e00000-0x47e08e80 |

The RAM ranges do not overlap. Both append to the image at the same place (the stock image's end) and each has its
own start-up loader: one of the two loaders has to carry both, or one side moves onto the other's platform.

**Upgrade size.** The OS UPGRADE buffer takes 2 MiB (0x200000) of decoded image (their docs/usb-upgrade-limit.md;
our pack record's `receive_headroom` is counted against the same figure). Stored sections, summed: stock 1.12 1,885,807 B,
DW01 1,937,446 B, dn2mk2 v0.96 2,027,911 B [V]. Theirs is about 69 KB under the limit, ours about 160 KB. Added
together the two additions would leave under 20 KB [I: plain addition of stored sizes; a fused image is not their
sum]. A fused build will sit close to the limit.

### 2.3 Rows, pages, frame bytes, storage, machine slots

| resource | Digiwerk | dn2mk2 | status |
|---|---|---|---|
| parameter table | relocated and grown (param-grow, rows 0x141-0x154) | read in place; their pages use ids inside the stock table (e.g. the recorder's 243-259) | **[open]** whether their C reads the stock table by address (it would read the old copy) |
| pages | ids 38, 40-42 through core's page records | their own renderer over the draw hook; sample pages as WaveTone clones | **[open]** page ids not compared |
| frame, ColdFire to DSP | tail 0xa80-0xabb (comp-link), FX record words | the frame's own fields (type word 148 + 2t, BPM at 216) | no clash found [I] |
| DSP to ColdFire reply | bytes 0x10-0x15 | bytes 4-0x13 and 0xa9c-0xabb | **clash at 0x10-0x13** (1.3) |
| fast sample link | none | 8 TDM slots ColdFire to DSP, 2 back; a hook in the SSI interrupt (0x40026098) | no shared site [V]; our usb-multi also lives on the audio path: **[open]** |
| kit storage | 28 words of the kit's FX record; BLOCKS' row (stored id 107); POOL's sound slot 65 | **[open]**: where each of their machines keeps its values in the kit was not traced | open |
| settings | bytes at 0x405ce940 in the settings record's tail | a settings sector on the eMMC (0x6ff000) | no clash [I] |
| machine slots | none added | types grown past 8 (lookup of 16 and more on the DSP, list bounds on the ColdFire) | theirs only; the DSP table sits in our code region (1.3) |

## 3. OS version

- Theirs is built on 1.11; every source address is a 1.11 address (their docs count 1,370 literals in about 100
  files) [V].
- Their port tool (src/dnfw/osport) does not port sources. It moves a finished, gated 1.11 build to 1.12: each
  edited run to its 1.12 place, each address operand found by disassembly and translated, data copied with
  reported pointers, the DSP section kept (identical stock DSP) [V, docs/os112-port.md and the code].
- Where it stands: v0.72 was ported with nothing refused and passed their full gate on 1.12; the test build
  v0.73-t1 (2026-11-25) **crashed at start-up on a unit and was pulled the same day** (their FIRMWARE.md: the
  start-up animation's code was not in RAM). The `os112` branch ends there; no commit to the port tool since [V].
  Releases to v0.96 are 1.11 only; their README sends a 1.12 unit back to 1.11.
- Their own measure of the difference: MAIN OS only, +4,096 B, code shifts of 0 to +1,344, BSS +4,096 [V in their
  doc; the 41 matched runs reproduced here].
- For us it runs the other way too: our mods are in 1.12 addresses. Going to 1.11 needs each site translated back
  (the same matching works in both directions [I]) and a 1.11 emulator baseline, which the project has (1.11 boots
  in our emulator, VENDOR.md).

## 4. Tool chains

| question | answer |
|---|---|
| Their image as the base for our **dspsplice** | **Closest to working** [I]. dspsplice adds blocks and rewrites call sites after checking the old bytes; all 18 of our sites are still stock in their image [V]. It would need their ranges in its forbidden list, a recipe that keeps out of block 1, and it checks the stock section's hash today. |
| Their image as the base for our **elekloader mods** | **No, as they are.** Their release image is 1.11, our mods are linked for 1.12; their only 1.12 image is the pulled v0.73-t1. The image is also already extended past the stock end, where our boot copier goes, and ten sites are taken (2.1). |
| Our image as the base for **their tool** | **No.** Their DSP step checks the stock section 7's sha256 and that every span it adds lies outside the stock stream; every ColdFire mod checks the stock bytes it replaces and refuses otherwise [V in dsp.py's text and docs/mods-compatibility.md; not run]. Our image fails at section 7 and at the ten sites. |
| One tool builds both | Neither does today. Their tree builds from source with their inputs (Digitone II 1.11, Digitakt II 1.17, Machinedrum UW 1.63, Monomachine 1.32B OS files; a patched emulator; their gate's paths are a Linux/WSL machine's) [V]. **U2 [open]: whether their tree builds here.** Of those files only the Monomachine's and the Digitone's are in elektron-firmware/ [V]. |

## 5. DSP time

The two projects measure differently, so the figures below do not add up into one load.

**Theirs** (docs/dsp-cost.md, docs/guardrail.md, docs/guard-cushion.md; their runner, cycles = instructions + 4 x
L2 + 10 x DDR accesses, a frame of 666,667 cycles):

- Stock engines and a silent frame: about 416,000. Their code with nothing sounding: 11,413 instructions a block
  (v0.87).
- One voice a block, as their kit guard weighs it: ONESHOT, WERP, REPITCH, GRID, SLICE, FLEX 28,800-29,400;
  STRETCH 11,278; a Machinedrum voice 45,035; VO-6 41,000; DPRO DENS 58,339; SID 18,915.
- Two guards. The kit guard refuses a machine in MACHINE SEL once the kit's weights pass 320,000 (eleven sample
  tracks fit). The frame guard lets their voices run until min(0.6 P, max(P - TAIL - P/8, P/4)), where TAIL is the
  measured time of the stock work after their voices (FX and mix), held at its peak; past it the oldest voices are
  left out.
- Their plate reverb: about 20,000 cycles a block lighter than the stock reverb core by their estimate.

**Ours** (instructions a block in our interpreter; MR02 counts load as instructions / 499k):

- Stock reverb 14,563, MRB 19,016 (still) to 20,880 (knobs moving). Stock compressor 16,560, our 3-band
  compressor 47,718 (T3.6's figure for the restructured C; later builds not re-measured here). Flanger about
  16,800-18,800 against the stock chorus's 14,457. Stock delay 5,424.
- Whole DSP in the brick checker's run: CMP4 at most 362,808 a block, mean 339,435-361,743; FL02 340,789.
- The stereo filter: SF01 estimated +2.5 to 4 % of a block for 16 voices [I there].

**What follows** [I]: our effects sit in the part their frame guard calls TAIL. A heavier compressor and reverb
raise TAIL, so their guard would give their voices less time and drop voices sooner; nothing would overrun by
design. Their kit guard's 320,000 is a constant worked out with the stock tail and would be too generous.
The owner's policy (a few points above Elektron's load, never near 90 %) and their testers' reports of dropped
voices pull the same way: a fused build has less room for both than either has alone. **U3 [open]: the load of one
build with both, measured on one clock.** Neither emulator charges memory stalls as the unit does; their own docs
say the unit's meter is the measure.

## 6. The two roads

### 6.1 (a) Digiwerk's effects into dn2mk2

Work items, in order:

1. Build their tree as it is and reproduce v0.96's sha256. *Blocked by U2 (inputs and environment).*
2. A DSP layout with both: our code and state out of L1 block 1's tail or beside theirs. *Blocked by U1.*
3. Choose the reverb (MRB or their plate) and the compressor's place; move our meters off reply bytes 0x10-0x13.
4. Relink our DSP (C and stubs) for that layout; first new placement probed on the unit (our rule).
5. Our ColdFire side on 1.11 and on their loader: the FX mods (comp-ui, comp-link, param-grow, param-rows, the
   names, flanger-sync, filter-spread, delay-wow) re-hosted as their chunks, sites translated to 1.11; our core's
   hooks replaced by theirs at the four shared hook points. *Open: param-grow against their table reads (2.3).*
6. Drop or merge the doubled features: MIDI arp, arp in scale, degree transpose.
7. Their guards told about our costs (kit guard's constant; the frame guard already measures).
8. Their gate (about an hour a build by their notes) extended with our checks; the upgrade size watched (2.2).
9. Stereo filter with their machines. *Open (1.3).*

As a contribution it also needs De-Pattern's agreement and their owner's release process; as a fork it needs
neither but follows a tree that changes almost daily (v0.88 on 12-07, v0.96 on 12-11 [V, tags]).

### 6.2 (b) dn2mk2's sample machines into Digiwerk

1. A licence decision first (section 7): their code cannot enter this repository.
2. Their sample side is not one module: the DSP voices and reader (src/dnfw/sampler, 4,417 lines of generator;
   smp.asm 168 KB generated), the ColdFire side (csrc/sampler and csrc/waverider, 17,888 lines of C and assembly:
   link, pool, +Drive library, pages, recorder, slices), the machine-slot growth, the fast link, the eMMC regions,
   their loader [V, line counts]. It needs the Digitakt II 1.17 OS file at build time for the reader's tables.
3. Their ColdFire code on 1.12: their port tool, whose only 1.12 build crashed at start-up on a unit (section 3).
4. Items 2, 3, 6, 7 and 9 of road (a), unchanged.
5. Their build chain run from ours, or ours from theirs (section 4): neither exists.

Every item of (a) is in (b), and (b) adds 1, 3 and 5.

### 6.3 The first small proof (emulator only)

**P1, for both roads:** can their DSP image and one of our effects live in one section 7?

- Input: dn2mk2 v0.96's section 7 as published (out/FUS1/mk2-096.s7.bin), read only.
- A recipe with the flanger alone, code and state in L1 block 2 only (where ours already runs), nothing in block 1,
  spliced with dspsplice onto that image (the stock-hash check relaxed for this run, their ranges forbidden).
- Run in tools/sharcvm: the stock machines' output bit-identical to the same image without the flanger when the
  flanger is off; the flanger's output as in our FL builds when on; no store into any of their ranges.
- It answers: do the two splices coexist at all, do our hooks and their six sites stay out of each other's way at
  run time. It does not answer U1, U2 or U3, and their voices are not exercised (their pool and frames need their
  ColdFire side).
- Cost to quote before starting: one recipe, one splice, VM runs. No unit, no AGPL code in the repository (their
  image is an input file in out/, as stock firmware is).

**P2, next, road (a) only:** U2, building their tree here to v0.96's sha256. It needs the owner's Digitakt II 1.17
and Machinedrum UW 1.63 OS files.

## 7. Licence, for the owner to decide

Facts:

- dn2mk2 is AGPL-3.0 (its LICENSE; its pyproject says "or later"). This repository is GPL-2.0-or-later. vitel2's
  mods and upstream elekloader code in our build are GPL-2.0-or-later; the Beads-derived reverb comes from MIT
  code.
- GPL-2.0-or-later code may be used under GPL-3.0, and GPL-3.0 code may be combined with AGPL-3.0 code into one
  work; that work as a whole is then distributed under AGPL-3.0. So our code can go into a fused firmware with
  theirs. The other direction does not exist: AGPL-3.0 code cannot be released under GPL-2.0.
- A fused firmware is therefore AGPL-3.0 as a whole, whichever road. Its source (ours included) must be offered
  under those terms to whoever gets the firmware. Our own files can stay GPL-2.0-or-later in this repository and be
  reused elsewhere under that licence; only the fused whole is AGPL.
- The project's rule so far: AGPL work is read for facts and ideas, its code never copied into this repository.
  Road (a) keeps the rule (the fused work lives in their tree or a fork of it; this repository stays as it is).
  Road (b) cannot be done under the rule: it means a second, AGPL repository, or this one changing licence.
- Both projects ship patchers that need the user's own OS files. Their `builds` branch also carries built firmware
  files in public; ours publishes none. Which practice a fused build would follow is part of the decision.

To decide: whether a fused firmware under AGPL-3.0 is wanted at all; if so, in whose tree; and whether the
"AGPL as inspiration only" rule stays for this repository.

## 8. Open unknowns

| | unknown | how to close it |
|---|---|---|
| U1 | how much of their L1 block 1 fill (0x2e05b8-0x2e5400) v0.96 still uses | their scripts/sharc_memmap.py, or a watch in our SHARC VM once their voices can be driven |
| U2 | whether their tree builds here, to the published sha256 | the two missing OS files, then their build |
| U3 | DSP load with both, on one clock | after P1, in one emulator; then the unit's meter |
| U4 | our stereo filter on tracks that play their machines | read their voice loop against our ten hooks; P1 extended |
| U5 | param-grow against their reads of the parameter table; page ids | read csrc/waverider and csrc/sampler for table and page-record use |
| U6 | where their machines keep kit values, against our FX-record words and BLOCKS/POOL slots | read their SAVE/LOAD path |
| U7 | whether our reverb stub ever calls the stock reverb (the plate's hook is inside it); stubs can call stock routines, the SFGC recipe's reverb steps were not read | read the recipe's reverb stub steps in tools/dspsplice/build.py |
| U8 | why their 1.12 build crashed at start-up, and whether the port tool has been fixed since | their branch history only shows it pulled; ask, if the owner wants contact |
| U9 | our usb-multi and their fast link on the same audio interrupt | read both hooks |
| U10 | the L2 range we forbid against their use of it on units | our PB01/SC01 notes against their link-research and others-dn2-research docs |

## 9. The +Drive: their two key facts, checked in stock 1.12 (2026-12-12)

dn2mk2's docs/drive-storage-research.md (written on 1.11) says the Digitone's own store ends at 2,224 MiB and its
file layer refuses writes above it. Both were read here in stock OS 1.12's MAIN OS (out/FUS1/stock112.s3.bin,
m68k-elf-objdump, ColdFire V4e). Their 1.11 addresses sit +736 bytes later in 1.12.

| claim | in 1.12 | result |
|---|---|---|
| the file layer's write refuses a sector above 0x457fff and a range ending past 2,224 MiB | 0x4012e866: `cmpi.l #0x457fff,d2 ; bhi` (refuse), then 0x8b000000 (2,224 MiB in bytes) minus sector x 512 compared with the byte count, `bcs` (refuse) | **[V]** |
| project p is at sector ((p + 11) << 24) >> 9, p clamped to 0..127; slot 128 (the temporary project) at 0x50000 | 0x4012daa2, exactly that | **[V]**: projects take 0x058000-0x457fff, 176 to 2,224 MiB, 16 MiB each |
| presets at (i + 2,048) x 2, i clamped to 0..2,047 | 0x4012e146 | **[V]** |
| 7 read and 8 write call sites of the block driver in the whole image | 7 and 8 (0x4012c87a read, 0x4012ca60 write) | **[V]**, byte search |
| no Digitakt sample filesystem on the Digitone | `ekFS` and `MaGj`: 0 occurrences | **[V]** |
| sector 0x458000 is named once, on the factory path | once, at 0x400cd6c0, in the service-command code, as the sector of a block write | **[V]** |

Not checked here: the kit routine; the callers that reach the block driver without the file layer's guard (five
write and four read sites at 0x400f0xxx-0x400f2xxx: the stream layer and the working-state code; one read in the
service-command code that takes its sector from the command). The stream layer turns a 32-bit byte offset into
a sector (0x400f02d0: `lsr.l #9`), so it cannot reach past 4 GiB [V]; which offsets its users pass was not traced.
So "nothing of stock's reads or writes between 2,224 MiB and 4 GiB in normal use" stays their finding [D by their
own grade], supported by dn2mk2's samples living from 3 GiB on testers' units. Above 4 GiB only the two
service-command sites and the guarded file layer could reach, and the file layer refuses.

For a sample store of ours: the first 2,224 MiB are Elektron's; the Digitakt's layout starts its sample
filesystem at 2,992 MiB (their reading of Digitakt II 1.17, not checked here).
