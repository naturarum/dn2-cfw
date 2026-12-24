# DRV2: the track drive as tube / wavefolder on OD.RT (design, 2026-12-11)

Owner's choices 12-11: the **track** drive; **OD.RT = tube / folder**; a folder voice being mono under the stereo
filter is accepted. Nothing built. Based on notes/DRV1-drive-study.md.

## Design

- OD.RT off (PRE): the stock tube drive before the filter, untouched stock code at `0x1c95c9`.
- OD.RT on (POST): the stock routing calls the drive after the filter at `0x1c9935`, which is already our stub
  `sfh_late1` (stereo filter). Its tail jumps to `0x1cdb56` today; it would jump to our folder instead. **No new hook
  place**; the folder runs where the stereo filter's late hook already runs on the unit, on the stock drive's state
  (gain and wet set up at `0x1c90d4`), inside the stock x16 / x1/16 wrap.
- So the folder is always after the filter and the tube always before it. A folder voice is mono (the stereo filter's
  known limit for stages after the filter).
- ColdFire: OD.RT's value texts (PRE/POST -> e.g. TUBE/FOLD). Texts only [to locate].
- Old projects: a sound with OD.RT on POST gets the folder in place of the post-filter tube.

## Offline A/B (host model, 48 kHz, no oversampling): out/DRV2/ab/, script out/DRV2/ab.py

The tube is DRV1's verified formula. All folders keep the stock wet law (OVER 1-16 fades in) and are exactly dry at
OVER 0; fold gain 1x .. 8x, squared over the knob.

| candidate | what | aliased part of a 442 Hz sine at OVER 32 / 64 / 96 / 127 | SHARC cost |
|---|---|---|---|
| tube (stock) | clip, three soft stages | -89 / -82 / -73 / -66 dB | 504 instr/call (measured, DRV1) |
| foldtri | triangle fold (RingTone's digifold shape) | -60 / -45 / -38 / -33 dB | cheapest [not written] |
| foldsoft | triangle fold, then one stock soft stage | -88 / -73 / -60 / -51 dB | about the tube's [not written] |
| foldsin | sine fold | none at this pitch (rises with pitch) | dearest: a sine per sample [not written] |

## Before a unit build

1. The owner picks the shape by ear.
2. Write the routine; sharcvm: OD.RT off bit-equal to DW01; OVER 0 exactly dry; cost per call; stereo filter checks
   (`verify_sf_bwrt`-style with OD.RT) unchanged.
3. ColdFire texts in the emulator.
4. One DSP test build for the unit.

## Unknown

- Level inside the x16 wrap on real voices (how hard a typical voice hits the fold; the renders assume a 0.8 peak).
- Real cycle cost; the branch predictor on new code in the voice render (days of play).

## 12-11, later: the owner's two leads (FM Drum's fold, or a Buchla-style folder)

**FM Drum's fold** (notes/DRV3-fm-drum-fold.md, located and measured by the stock routine in sharcvm):
- Routine `0x1c8832` (setup `0x1c87d4`), same arguments as the stock drive. u = clip(g x, +-1), four stages
  y <- k y - T(y) (k = 1.12, 1.12, 2.24, 1.12; T = table `0x267428`, = 0.672 tanh(4u)), out = x + w (14 y - x).
  g = 0.07 + r^2, w = min(16 r, 1). Smooth multi-fold, five zero crossings over the input range at full FOLD, output
  peak about +-0.67. 2,376 instr per call (the tube: 504), so +1,872 per folder voice per block.
- Reuse: a direct call from `sfh_late1` with an 8-12 instruction adapter on the voice's drive state [inferred until
  written and checked bit for bit]. Uses the stock scratch buffer `0x2673a8` shared with FM Drum.
- Range: the input is clipped to the table's range; past g ~ 1.07 the output stays flat. More folds = a copy of the
  routine with more stages.

**Buchla 259-style** (out/DRV2/buchla.py; five parallel deadband cells + direct path, the DAFx-17 model's constants
from memory, to be checked against the paper): five folds with growing peaks, flat above about 5.5 V. Our own code, no
table; cost not written. Sharp corners: aliased part of a 442 Hz sine at full drive -30 dB (FM Drum's: -44 dB, soft
triangle -51 dB, tube -66 dB).

Renders of both on the same phrases: out/DRV2/ab/*_fmdrum_*.wav, *_buchla_*.wav; numbers in ab/measure.txt.
