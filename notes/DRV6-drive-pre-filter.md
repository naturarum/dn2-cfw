# DRV6: tube and folder both before the filter (recipes DRQN and DRQP, builds T012 and T013)

2026-12-15. The owner on T010: "The wave folder sounds great and the switch also works ... I think I want it to be
pre-filter. Because we are trading the switch I think the most popular option is to have the drive/fold pre-filter."
Marks: **[verified]** ran in sharcvm or read in a listing or audit, **[inferred]** not checked. Nothing here ran on
the unit.

## 1. The change

OD.RT no longer routes. Every voice takes the pre-filter drive call; OD.RT picks tube (0) or folder (1). Three stock
sites change; the stereo filter's stubs are SFGC's.

| site | stock | now |
|---|---|---|
| 0x1c94dd | `JUMP IF SV 0x1c95c2` (the pre loop: only voices with OD.RT 0 take the call) | `JUMP 0x1c95c2`, the stock absolute form |
| 0x1c95c9 | `CJUMP 0x1cdb56` | `CJUMP drv_pre` (drv_b259p.s) |
| 0x1c98e8 | `JUMP IF NOT SZ 0x1c997e` (the post loop: voices with OD.RT 1 go on to x16, the call, x1/16) | `JUMP 0x1c997e`: no voice takes the post-filter drive |

- `drv_pre` begins `IF NOT SV JUMP (PC,6); JUMP 0x1CDB56;`. SV is the stock loop's own `LEFTZ` of the voice's OD.RT
  byte (0x1c94db: 32 and SV for 0). Between it and the call are two `PASS`, which are ALU operations and leave the
  shifter's flags, and the CJUMP. **[verified]** in sharcvm (which keeps ALU, multiplier and shifter flags apart, as
  the processor's reference describes); the unit is the first run on silicon.
- The post-filter call's stub `sfh_late1` is never reached, so `sf_late` no longer marks a drive voice mono: **a
  folder voice keeps its stereo filter** [verified, section 3].
- The post loop's x16 and x1/16 passes no longer run for any voice.

## 2. The routine (`tools/dspsplice/src/drv_b259p.s`)

drv_b259.s's law and state handling, made shorter. Why: btb_guard.s (T008) states that code2 must end at least 72
bytes before the stereo filter's voice data at 0x315cf0 (PRM 4-14, restriction 1). **DRVN and DRVP (T010, T011) left
38 and 40 bytes; that was missed when they were built.** DRQN and DRQP leave 100 and 102, and build.py now refuses a
DRQ recipe under 72 (key `code2_gap`).

Changes against drv_b259.s:
- The ten saved R are pushed (`DM (I7,M7)`, 2 bytes each) under a nine-word frame and read back through I4 with
  post-increment reads. I7 does not move between; one read touches the free word under them, its value unused.
- One buffer: the call passes R8 = R12 (0x1c95c6), so y is stored behind the read pointer, `DM (-2,I4)`. I3 and I12
  are not used for the audio. **The routine relies on R8 = R12** [verified at every call in section 3].
- dg is kept in F3; the sign is restored with `IF LT F9 = -F9` (no -1.0 in the frame).
- sc has no upper clamp (`max(SCLO, SC0 - SC1 gv_end)`): gv_end is 0.6 V or more, so the sum is SCHI or less but
  for rounding at OVER 0, where the wet is 0. Shape P has SC1 = 0. This is the only change to the law, and it is
  at rounding level.
- 782 instructions a call (788 before).

Assembler notes (selas):
- `IF SV JUMP 0x1CDB56` and `IF NOT SV JUMP .label` assemble as a conditional *absolute* JUMP, a form the stock image
  never uses with SV. The audit flags it.
- **`IF NOT SV JUMP (PC,.label)` assembles with the offset 0, a jump to itself, and the audit passes it** (the form is
  stock's). The standalone run caught it (the call never returned). `(PC,0x6)`, a number, assembles correctly:
  `2e07 0000 0600`, the stock's own byte form.

## 3. Checks [verified]

- **Standalone** (`out/DRV6/run_drv6.py`, both shapes, one buffer): output equals the float32 reference bit for bit
  over 40 knob-stepping blocks (ramp and sine); state words equal the stock tube's; w = 0 returns the input bit for
  bit; every kept register unchanged.
- **Build**: no layout problem, 0 shift immediates, audit with no findings (19,613 instructions of ours, none UNSEEN).
  SFGC, DRVN, DRVP and SM1C rebuild to their known section-7 hashes after the build.py edits.
- **Image** (`out/DRV6/verify_drv6.py`, 40 blocks, SF01 chord dump, SPRD 32), DRQN and DRQP:
  - OD.RT off, OVER 0 / 64 / 127: every output sample bit for bit SFGC's; no folder call; +32 instructions a block.
  - OVER 100, OD.RT on for row 0: one folder call a block, always on voice 0's buffer with R8 = R12 and SV clear;
    output and state equal the reference; voices 1-15 bit for bit those of SFGC with OD.RT off; the stereo filter's
    counters equal SFGC's with OD.RT off (640 stereo voice-blocks, no late stage). Peak folder input 0.994.
  - OD.RT on rows 0-3: +2,038 instructions a block against the tube at the same call.
  - OD.RT on all 16 rows, OVER 127: +4,611 a block (1.1 % of the 408.7k measured), 16 folder calls a block.
- **Pack**: T012 and T013, every check ok (18), with a new check for the two unconditional JUMPs and the hook.
  Quick brick check 7 PASS, 0 FAIL, 5 SKIP on both.

| | DRQN (T012) | DRQP (T013) |
|---|---|---|
| section 7 sha256 | `ba1cc950…` | `a42c53fb…` |
| code2 | to 0x315c8c, 100 B before the data | to 0x315c8a, 102 B |
| .syx sha256 | `0fb8f812…` | `356c4605…` |

## 4. Open

- **The knob's picture** still reads PRE FLTR (TUBE) and POST FLTR (FOLD); the main OS is T010's. A picture of our
  own needs drive-type 0.2: the display table's entry for row 0x131 (as filter-spread 0.2 did for SPRD).
- OVER's range for the folder: untuned. The folder now sees the pre-filter level (x1.585 before the call; 0.994
  peak in the chord dump).
- The first-block polarity (DRV5 section 5): unchanged.
- The branch predictor is on in this code.
- Old sounds with OD.RT on POST get the folder, before the filter.
