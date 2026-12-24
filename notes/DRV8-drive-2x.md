# DRV8: the track drive run twice a sample, the tube trimmed, the folder's top lowered (recipe DR2P, build T015)

2026-12-17. The owner played T014: the tube "sounds great" but its volume should match the stock tube's; the folder
"sounds a bit harsh at the top end, like the last 20% of the knob's range"; "a bunch of aliasing coming in high
notes in the overdrive and the fold"; FOLD's picture "is just like a triangle wave"; the WOW in two halves is
approved. Asked whether T015 should run the curves twice a sample: "With 2x". Marks: **[verified]** ran in sharcvm,
the ColdFire emulator or a listing; **[model]** a host model of the law. Nothing here ran on the unit.

## 1. What was measured first [model] (`out/DRV8/measure.py`, `fold_fixed.py`, `asbuilt.py`)

- **The stock tube has no protection against aliasing**: a memoryless curve at 48 kHz (DRV1). Its gain of at most 1
  keeps the aliasing low: -37 dB at 1760 Hz with OVER 127.
- **T014's tube**: 0.3 to 1.5 dB above the stock tube on a loud voice, up to 3 dB on a quiet one; about 14 dB more
  aliasing than stock at OVER 127.
- **T014's folder**: at 880 Hz the aliasing is -22 dB from OVER 96 on; at 1760 Hz it goes from -20 dB (OVER 96) to
  -4 dB (127).
- **A mistake of mine, found while checking the new routine against its reference**: `measure.py`'s folder used
  `copysign`, which rectified the curve. The folder figures and the three folder WAVs given to the owner before the
  build came from that wrong curve. Corrected in `measure.py`; the figures here are the corrected ones. The firmware's
  folder was never affected: it is checked against its own float32 reference.

## 2. What was built

Both types, `tools/dspsplice/src/drv_tube2.s` and `drv_fold2.s`, in code5 (0x2e4f48-0x2e53d6, 2,530 B left). code2 is
SFGC's again (582 B left; the rule is 72).

- **Twice a sample.** With `h = (drive / 2) x`: the curve at the midpoint `f(h1 + h)` and at the sample `f(2 h)`, then
  `(f1 + 2 f(mid) + f(sample)) / 4`, f1 being the previous sample's value. It is linear interpolation up and a
  1/4, 1/2, 1/4 filter down. The driven signal loses 2 dB at 10 kHz and 5 dB at 15 kHz, and is half a sample late.
- **The previous sample across calls** is the block's last input, kept in the drive state's word s4. The stock tube
  wrote G0 there and nothing reads it: with s4 (and s6, s11, s13) overwritten with garbage in all 16 voices at every
  block start and after every drive call, DRTP's output is bit for bit the same (`out/DRV8/poison.txt`, three
  settings, 24 blocks each) **[verified]**. At a call's start the routine works out f1 from that sample again.
- **The tube**: DRV7's law with a level trim `t = 0.80 + 0.13 G` on the driven signal, ramped with the gain.
- **The folder**: shape P as before, its top drive 6.5 V in place of 9 V (OVER 127 is about T014's 106), and the
  drive never negative: `G0' = max(G0, s1)`, so a voice's first block no longer has its polarity turned over.
- **An early return**: with the wet 0 for the whole block (OVER 0) both routines write the state and return without
  touching the buffer.
- **FOLD's picture** (drive-type 0.3, link record DT3): one cycle of a wave with its crest and trough folded back.

## 3. As built [model of the built law] (`out/DRV8/asbuilt.txt`; sine at 0.8, dB against the whole output)

| aliasing at OVER 127 | 440 Hz | 880 Hz | 1760 Hz | 3520 Hz |
|---|---:|---:|---:|---:|
| stock tube | -66 | -52 | -37 | -22 |
| T014 tube | -52 | -38 | -24 | -15 |
| T015 tube | -61 | -47 | -34 | -23 |
| T014 folder | -25 | -21 | -4 | -2 |
| T015 folder | -37 | -30 | -20 | -4 |

- The tube's aliasing equals the stock tube's at OVER 96 and is lower at OVER 64.
- The tube's level against the stock tube: within 0.7 dB at every OVER for a sine of 0.5 to 1.0; a quiet sine (0.25)
  is up to 1.9 dB above (the tube's extra drive).
- The folder above about 3 kHz at high OVER is still mostly aliasing; only a higher rate would change that.

## 4. Cost [verified] (`out/DRV8/verify_DR2P.txt`, 40 blocks of a 13-voice chord, against SFGC = DW01's DSP)

| | instructions a call | the whole block against DW01 |
|---|---:|---:|
| stock tube (and T014's) | 526 | |
| T015 tube | 1,068 | all 16 on TUBE, OVER 64 / 127: +8,853 / +9,328 (+2.2 % / +2.3 %) |
| T015 folder (T014: 782) | 1,568 | all 16 on FOLD, OVER 127: +16,463 (+4.0 %; T014: +4,265) |
| either, OVER 0 | 46 / 48 | every voice at OVER 0: -7,648 (-1.9 %) |

## 5. Checks [verified]

- **Standalone** (`out/DRV8/run_drv8.py`): both routines equal their float32 references bit for bit over 26
  knob-stepping blocks on three signals; the state words equal the references'; s5, s11, s12, s13 equal the stock
  tube's and no other word is touched; s4 is the last input; the wet 0 returns the input; kept registers unchanged;
  drv_pre takes the tube with SV set and the folder with SV clear.
- **Build DR2P**: no layout problem, 0 shift immediates. **Audit**: no findings (19,763 instructions of ours); the
  early return's `IF EQ JUMP (PC, n)` is a form the stock image uses.
- **Image** (`out/DRV8/verify_drv8.py`): every drive call tapped and compared with its reference; s4 found by each
  call is that voice's last input one block before; OVER 0 bit for bit DW01's.
- **Pack T015**: 18 checks ok.
- **Quick brick check**: 7 PASS, 0 FAIL, 5 SKIP. **Emulator**: the complete T015 boots; the FX page draws FOLD's new
  picture and TUBE's (`out/T015/emu/dt3-ui/02-fold.png`, `03-tube.png`).

## 6. Open

- Whether 6.5 V is the right top for the folder, and the tube's range, are by ear.
- A sound made on T014 sounds different: the tube is a little quieter and duller at the very top of the spectrum,
  the folder reaches less far.
- The early return is a conditional jump whose direction follows OVER being 0 or not. The code runs every block with
  the branch predictor on, as T012 to T014's did. Only playing time on the unit shows that it holds.
- The drive now takes 1,166 B of code5 (T014's tube: 266 B). The sample builds use code5 too, so a build with both
  has to divide it.

## 7. After T015 on the unit (12-17): FM Drum's fold beside ours [model] (`out/DRV8/fmdrum_fold.py`, `.txt`)

The owner: the folder "doesn't really sound as good as the one on the FM drum machine ... their wave folder on there
sounds great". FM Drum's fold is DRV3's subject (stock `0x1c8832`: four stages `y <- k y - 0.672 tanh(4y)` from a
1,024-point table, output x14, no oversampling; 2,376 instructions a call; a direct call from our code is possible).

| aliasing, top of the knob | 220 Hz | 440 Hz | 880 Hz | 1760 Hz | 3520 Hz |
|---|---:|---:|---:|---:|---:|
| FM Drum's fold | -83 | -44 | -18 | -11 | -2 |
| T015's folder | -47 | -37 | -30 | -20 | -4 |

- **The difference is the corners.** FM Drum's folds are rounded (tanh), so a low note's harmonics stop: a 220 Hz
  sine at the top of the knob has -26 dB of its energy in 8-16 kHz and -59 dB in 16-24 kHz. Our Buchla-style curve
  has sharp corners, so its harmonics run on to the top of the band (-23 dB and -38 dB) and alias even on low notes.
- **On high notes FM Drum's fold aliases more than T015's folder** (it has no oversampling). It is a drum machine's
  fold, heard mostly at low pitches.
- Not built. The track FOLD as a call of `0x1c8832` would cost 2,376 a call plus an adapter, against T015's 1,568.
