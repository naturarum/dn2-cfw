# DRV3: FM Drum's wave fold, and whether the track folder can borrow it

2026-12-11. Read-only study for DRV2's choice: OD.RT on = a folder at the POST call `0x1c9935`, reached through our
stub `sfh_late1`. The question is whether that folder can be the stock FM Drum FOLD instead of our own. Stock 1.12
DSP in sharcvm. Files are in `out/DRV3/`. Marks: **[verified]** ran or read in the listing, **[inferred]** not checked.

## Summary

- **FM Drum's FOLD ("Wave Fold", machine knob k 28) is a separate, callable C routine, `0x1c8832`**, with its set-up at
  `0x1c87d4`. **[verified]**
  - Its register convention is the same as the track drive `0x1cdb56`: R4 state, R8 in, R12 out, the block length on
    the stack.
  - Its state is laid out differently.
- **What it does**: a smooth multi-fold. Four table stages of `y ← k·y − 0.672·tanh(4y)` with k = 1.12, 1.12, 2.24,
  1.12, then output = `x + w·(14·y − x)`. Gain `g = 0.07 + (FOLD/127)²`, wet `w = min(16·FOLD/127, 1)`. **[verified]**:
  the stock routine run on a ramp matches the model to 6.6e-6, and the table matches 0.672·tanh(4u) to 1.3e-6.
- **Cost**: 2,376 instructions a 32-sample call, about 74 a sample. That is 4.7 times the tube (504). **[verified]**
- **Reuse verdict: a direct call is possible.**
  - What it takes: a small adapter in `sfh_late1`, which hosts the fold in the voice's stock drive state and puts the
    wet target in s1 for the call, restoring s1 after it.
  - No loop copy is needed. It only reads stock data in its place (a table) and a stock scratch buffer.
- **The gain range is not large**:
  - The input is clipped to ±1 after the gain, because that is the table's domain.
  - So the fold depth tops out at g ≈ 1.07: small-signal 1.7x to 26x, and at most 5 zero crossings over an input of
    0..1.
  - More folds would need more stages, which means our own code.

## 1. Where it is [verified]

- **Parameter**: FM Drum's machine knob k 28, per-row slot `+0x06` (row 0 frame `0xe0`), encoded `v<<8`. Setting
  every slot of row 0 to 100 in turn, with the row's machine word `0x94` = 2, changed the fold state only for this one
  slot (`find_fold.txt`). Its UI name is "Wave Fold": it sits in the main OS string table between OP.AB and Decay A.
- **Set-up `0x1c87d4(R4 state, F8 f)`**, called from FM Drum's set-up at `0x1c762c` and from its init `0x1c87f0`
  (via `0x1c87fa`):
  - s0 (gain target) = `0.07 + f²`, constant `0x3d8f5c29` at `0x1c87e4`.
  - s1 (wet target) = `clip(16·f, 0, 1)`, constant `0x41800000` at `0x1c87d7`.
  - f = FOLD/127: s0 = 0.690 at FOLD 100.
- **Render `0x1c8832(R4 state, R8 in, R12 out, stack n)`**, called once a block from the FM Drum render `0x1c778b` at
  `0x1c7977`, unconditionally (at FOLD 0 too).
  - Its state is FM Drum voice block `+0x22c` (engine `+0x54c8 + 0x2e8·v + 0x22c`; voice 0 at `0x24698c`).
  - Those are the only direct calls in the image: an absolute-CALL search over every stock memory dump found 1 caller
    of `0x1c8832` and 2 of `0x1c87d4` (`callsearch.txt`). Indirect calls are not covered.
- It is a C routine: it saves R3, R5-R7, R9-R11, R13-R15 and I0-I3, I5, and clobbers R0-R2, R4, R8, R12, I4, I12, M4.

## 2. Algorithm [verified]

Per block, gain and wet ramp linearly from current (s3, s10) to target (s0, s1). Per sample:

```
u  = clip(g * x, -1, 1)
y  = 1.12*u - T(u);  y = 1.12*y - T(y);  y = 2.24*y - T(y);  y = 1.12*y - T(y)
out = x + w * (14*y - x)
T(y) = table 0x267428 at index y*511.5 + 511.5, linear interpolation;  T(u) = 0.672 * tanh(4u)
```

- Each stage is non-monotonic (slope −1.57 at 0, rising for large y), so the chain folds.
- The chain's slope at 0 is (−1.568)³ × (−0.448) × 14 ≈ 24.2, times g.
- It is odd-symmetric, so it adds no DC.
- No oversampling, no filters.
- Output peak about ±0.67.
- Stage 1 writes the stock scratch buffer `0x2673a8`, 32 floats, so n ≤ 32. Stages 2-4 work in place there.
- The input clip keeps every table index within 0..1023. That the later stages stay within ±1 is **[inferred]** from
  their bounds (|y| ≲ 0.5).

Measured on a ramp (`curve_fold.py`, curve in `curve_fold.tsv`):

| FOLD | gain | wet | y(0.1) | y(0.2) | y(0.5) | y(1.0) | zero crossings on x 0..1 |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 | 0.070 | 0 | 0.101 | 0.201 | 0.500 | 0.999 | 0 |
| 8 | 0.074 | 1 | 0.179 | 0.341 | 0.653 | 0.506 | 0 |
| 32 | 0.134 | 1 | 0.313 | 0.549 | 0.583 | −0.248 | 1 |
| 64 | 0.324 | 1 | 0.618 | 0.599 | −0.453 | −0.541 | 1 |
| 96 | 0.641 | 1 | 0.600 | −0.204 | −0.547 | −0.633 | 3 |
| 127 | 1.070 | 1 | 0.038 | −0.592 | 0.639 | −0.635 | 5 |

## 3. Cost [verified]

- 2,376 instructions a 32-sample call, called directly, 32 calls averaged.
- In FM Drum this is paid by every FM Drum voice, every block.
- As the track folder it would be paid by each voice with OD.RT on, in place of the tube's 504: +1,872 a voice a
  block. If all 16 voices were on POST: about 38k a block, about 5.7 % of an assumed 667k-cycle block, against the
  tube's 8k.

## 4. Reuse for `sfh_late1`

**A direct call works, with an adapter.** At the POST site `sfh_late1` gets R4 = the voice's drive state (stride
`0x60`), R8 = R12 = the voice buffer (inside the stock ×16 / ×1/16), and the stack word n = 32: the same convention as
`0x1c8832`.

The state layouts differ:

| word | the drive `0x1cdb56` | the fold `0x1c8832` |
|---|---|---|
| s0 | gain target (set-up, every block) | gain target, read |
| s1 | gain floor 0.125893 (init only) | wet target, read |
| s2 | wet target 8r (set-up, every block) | written (old current gain) |
| s3 | not used | current gain, read and written |
| s4, s11 | written, never read | written |
| s5, s12 | current gain, current wet | not used |
| s9, s10 | not used | old / current wet |

So the fold can live in the voice's drive state:
- Before the call: save s1 and set s1 = min(s2, 1).
- Call `0x1c8832`.
- After the call: put s1 back. Otherwise a later PRE tube would take `max(s0, s1)` = the wet as its gain.
- The fold's s2 write is harmless, because the set-up rewrites s2 every block before the voices.
- About 8-12 stub instructions. **[inferred]** until written and checked bit for bit in sharcvm.

The gain input can be the drive's own s0:
- s0 runs 0.1534..0.987, giving 3.7x..24x small signal.
- Alternatively, the adapter can compute FM Drum's law from s2 = 8r: `g = 0.07 + (s2/8)²`, which gives 1.7x..26x.
- The wet can stay the drive's (OVER 1-16 fades in), and OVER 0 is exactly dry.

**Do not use the FM Drum voice block as the state** (`+0x22c`). On an FM Drum voice the machine's own fold runs on it
every block, so our call would break its ramps.

**Copying instead**: 248 instructions (4 unrolled stages). It would still read the stock table `0x267428` (1,025
floats, 4.1 KB, L1) and need the scratch `0x2673a8` or our own. That only pays if we change the shape, for example
more stages for more folds, at about 13 instructions a sample per extra stage **[inferred]**.

**Gain range**: limited by design. Above g ≈ 1, |g·x| saturates at the table's ±1 edge, and the output sits at
S(±1) ≈ ±0.64. "Lots of gain range" needs more stages, i.e. a copy or our own routine.

Placement:
- Our code (the stub) runs where `sfh_late1` already runs.
- The table and scratch are stock data, read in place.
- The fold routine itself is stock code at its own address.

So, per the placement rule, nothing new. One thing is new: the stock scratch `0x2673a8` would be shared with FM
Drum's renders. That is safe, because the voices are processed one after another **[inferred]**.

## 5. Other stock folds

The main OS has only one fold parameter name, "Wave Fold" (FM Drum). Other stock shapers seen:
- the tube polynomial of both drives (DRV1);
- the LOWPASS 4 filter's tanh table `0x26b3a8`, inside a filter;
- the delay's `x(2−|x|)` feedback clip.

None of these is a fold. dnfw's Waverider FOLD is theirs, not stock.

## 6. Files (`out/DRV3/`)

`find_fold.py`/`.txt` (parameter search), `curve_fold.py`/`.txt`/`.tsv` (curve, model, cost), `table.py`/`.txt`/`.tsv`
and `table_fit.txt` (the table, tanh fit), `callsearch.txt`, `lst_fmdrum_region.txt`, `lst_1c87d4.txt`. All runs were
short, one at a time, under memguard.
