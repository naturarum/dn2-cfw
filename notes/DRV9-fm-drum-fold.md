# DRV9: the track drive's FOLD is FM Drum's own fold (recipe DRFM, build T016)

2026-12-17. The owner played T015: the stock overdrive "does have about the same amount of aliasing" as T015's tube;
the folder "doesn't really sound as good as the one on the FM drum machine"; "let's use Elektron's folder routine for
the folder and keep the drive like I just tested". Marks: **[verified]** ran in sharcvm, the ColdFire emulator or a
listing; **[model]** a host model. Nothing here ran on the unit.

## 1. What was built

- **TUBE**: `drv_tube2.s`, T015's file, unchanged.
- **FOLD**: `tools/dspsplice/src/drv_fmfold.s` (drv_pre and an adapter of 58 instructions) calls the stock routine
  `0x1c8832` (DRV3) on the voice's buffer. The fold's code, its tanh table (`0x267428`) and its scratch buffer
  (`0x2673a8`) are Elektron's, in their places. Our Buchla-style folder (`drv_fold2.s`) is not in the build.
- **The state**: the fold is lent the voice's drive state for the call. It reads s0, s1, s3, s10 and writes s2, s3,
  s4, s9, s10, s11. The adapter fills what it reads before the call and puts s0, s1 and s4 (the tube's previous
  sample) back after it. s3, s9 and s10 were never used by the drive, and nothing reads them: with those (and every
  other spare word of the record) overwritten with garbage at every block start and after every drive call, DR2P's
  output is the same bits (`out/DRV8/poison_fold_words.txt`) **[verified]**.
- **The knob**: OVER is FM Drum's FOLD. Gain target `0.07 + (OVER/127)^2`, worked out from the drive's own gain
  target (`s0 = 0.1534 + 0.8466 (OVER/128)^2`), 1.07 at 127 as FOLD 127. The wet is the drive's own (it fades in over
  OVER 1 to 16; FM Drum's over FOLD 1 to 8) and is shared with the tube, as is the gain's position, so a change of
  type between blocks carries on from where the other type was.
- **OVER 0**: the fold is not called (28 instructions).
- **No oversampling**: the routine is Elektron's as it is.
- The main OS is T015's (drive-type 0.3: FOLD's picture the folded wave).

## 2. Checks [verified]

- **Against Elektron's routine** (`out/DRV9/run_drv9.py`, the adapter called in the built image): its output and
  every state word are the same bits as `0x1c8832` called in the stock image on the state the adapter prepares, over
  78 knob-stepping blocks on three signals; the wet 0 returns the input; kept registers unchanged; a run changing
  type between blocks (28 blocks) equals the two references.
- **Build DRFM**: no layout problem, 0 shift immediates; code5 holds 686 B (3,010 left). **Audit**: no findings.
- **Image** (`out/DRV9/verify_drv9.py`, 40 blocks of a 13-voice chord against SFGC = DW01's DSP): OVER 0 with either
  type bit for bit DW01's; every tube and fold call equals its reference; the stereo filter's counters equal.
- **M4**: the fold leaves M4 changed (scratch in the C convention; the stock tube did not change it). With M4 put
  back after every fold call, the block's output is the same bits, so the stock voice loop does not rely on it.
- **MODE1 and stack** (`out/DRV9/probe_modes.py`, row 0 an FM Drum machine): the fold is entered with the same MODE1
  (0x1011800) from FM Drum's own render and from our adapter, and our call enters it 9 words higher on the stack
  than FM Drum's own does.
- **Pack T016**: 18 checks ok. **Quick brick check**: 7 PASS, 0 FAIL, 5 SKIP.
- **Emulator**: the complete T016 boots; the FX page's TUBE and FOLD screens are the same files as T015's.

## 3. Cost [verified]

| | instructions a call | the whole block against DW01 |
|---|---:|---:|
| stock tube | 526 | |
| T016 tube (T015's) | 1,068 | all 16 on TUBE, OVER 64 / 127: +8,853 / +9,328 (+2.2 % / +2.3 %) |
| T016 fold | 2,434 (the fold 2,376) | all 16 on FOLD, OVER 127: +29,895 (+7.3 %; T015: +4.0 %) |
| either, OVER 0 | 46 / 28 | every voice at OVER 0: -1.9 % |

## 4. Open

- **How it sounds against the FM Drum machine's own FOLD is by ear.** I did not compare the level a track sends
  into the drive with the level FM Drum sends into its fold, so the same knob value may fold more or less.
- **High notes alias** as FM Drum's fold does (model, `out/DRV8/fmdrum_fold.txt`: about -11 dB at 1760 Hz at the top
  of the knob, against T015's folder's -20 dB; far cleaner than it on low notes).
- An FM Drum voice with FOLD up and the track's FOLD type on runs the routine twice in a row.
- All 16 voices on FOLD cost 7.3 % of the block over DW01.
- The branch predictor is on in this code, as in T012 to T015.
