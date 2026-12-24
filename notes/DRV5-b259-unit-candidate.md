# DRV5: the Buchla folder on OD.RT, the unit candidate (recipes DRVN and DRVP)

2026-12-11. The track drive's folder as a DSP build candidate: SFGC (DW01's DSP) with the post-filter overdrive call
(0x1c9935, through the stereo filter's stub `sfh_late1`) ending in our Buchla 259-style folder instead of the stock
tube. The pre-filter tube (0x1c95c9) is untouched. Nothing was packed and nothing ran on the unit. Marks:
**[verified]** ran in sharcvm or read in the listing or audit, **[inferred]** not checked.

## Summary

All of these hold for both shapes **[verified]**:

- **Law**: the routine equals its float32 reference bit for bit. That covers 40 knob-stepping blocks on a ramp and a
  sine, and the 39 in-image calls on real voice audio.
- **Drive state**: the state words after each call equal what the stock tube 0x1cdb56 leaves for the same input.
- **w = 0**: the output equals the input bit for bit.
- **Encodings**: zero UNSEEN, zero selcc-only forms.
- **OD.RT off**: the image is bit-identical to SFGC (OVER 0, 64, 127).
- **OD.RT on**: the folder voice matches the reference, the other 15 voices are bit-identical, and the stereo filter's
  counters are equal to SFGC's.

| cost (instructions) | stock tube | drv_b259 |
|---|---:|---:|
| a call, called directly | 504 (DRV1, in-handler) | 788 |
| a call inside the image (entry to return, rows 0-3 on POST) | 526 (with its reciprocal call) | 788 |
| the loop, a sample | 13 | 22 |
| whole block, 4 voices on the folder, against SFGC | | +1,878 (N) / +2,101 (P) over 40 blocks |

So each voice on the folder costs +262 a block over the tube. If all 16 voices were on POST, that is about +4.2k a
block, 0.6 % of an assumed 667k-cycle block. The whole-block difference is larger than 4 × 262. The likely reason is
that the changed voice audio takes other data-dependent paths downstream (compressor, effects) **[inferred]**.

## 1. The routine (`tools/dspsplice/src/drv_b259.s`)

The decided conservative choices all hold:

1. **No SIMD.** One sample an iteration. PEy is never enabled and no S register is touched.
2. **Encodings.** Every instruction is exact or shape in the audit. I checked every multifunction and parallel-move
   line selas emitted against the source (`out/DRV5/drv_b259_{N,P}_listing.txt`). No shift instructions at all.
3. **No new memory.** The constants are immediates. The per-call products (C'k, CD', 1, −1, dw, dgv) live in the
   routine's own frame (I6 − 14 .. − 23) and are read in the loop with immediate-offset loads.
4. **Stock state semantics.**
   - It reads G1 = min(max(s0, s1), 1), W1 = min(max(s2, 0), 1), G0 = s5, W0 = s12.
   - It writes s5 = G1, s4 = G0, s11 = W0, s12 = W1, s6 = (G1 − G0)/32, s13 = (W1 − W0)/32, with the stock's own
     operations.
   - The wet ramps from W0 by repeated addition, as the tube's does.
   - The drive is gv = A0 + A1·gt, ramped from A0 + A1·G0 by A1·dg a sample. The reference does the same operations in
     the same order.
   - One difference in form: max(s0, s1) is `fmax` where the stock uses `fcomp` plus `IF LT R2 = R1`. The result
     differs only for NaN or for +0 against −0, which the set-up never writes. The state words matched in every test.
5. **The sample law**:
   - `v = gv·x`, `a = |v|`.
   - `s = CD'·a + Σ C'k·max(a, Tk) + NEGK'`. The scale sc is folded into C', CD' and NEGK' once per call.
   - `s = clip(s, ±1)`.
   - The sign of v is restored with an integer `PASS R3` followed by `IF LT F9 = F9 * −1`.
   - `y = (s − x)·w + x`, which is the stock's exact-at-0 form.
   - Per call: `sc = max(SCLO, min(SCHI, SC0 − SC1·gv_end))`, from the block's end gain.
6. **Literal sets.** Both sets sit on two header lines at the top of the file (`// SHAPE_N:`, `// SHAPE_P:`, generated
   by `out/DRV5/literals.py`). build.py substitutes the `$NAME$` placeholders from the chosen line; selas has no
   preprocessor. The values are the ones specified:
   - **N**: R3 = 100k in every cell, 0.6..12 V, sc 1/3 falling to 1/6 over gv 0.6..1.2 (SC0 0.5, SC1 0.2778).
   - **P**: the paper's per-cell R3, 0.6..9 V, sc fixed 0.3125.
7. **Interface**: as 0x1cdb56. R4 is the state, R8 the input, R12 the output.
   - **It relies on n = 32**: the loop count and 1/32 are literals, and the stack word is not read. Every call in the
     voice path passes 32 (R9, the block length).
   - It saves only the registers it uses among those 0x1cdb56 keeps: R3, R5, R6, R7, R9, R10, R11, R13, R14, R15, I3.
   - It writes only what 0x1cdb56 writes: R0, R1, R2, R4, R8, R12, I4, I12, ASTAT, the loop stack.
   - The sharcvm check confirmed every kept register is unchanged after the call.
   - Size: 107 instructions, about 520 bytes in the image.

## 2. Offline checks (`out/DRV5/run_drv5.py`, `run_drv5.txt`) [verified]

The routine was built standalone (selas/seld with libsel) and run in a fresh VM. The stock tube ran in the stock
image on a copy of the same state. The test was 20 blocks per signal with the knob stepping (0, 0, 0, 10, 40, 40, 80,
127, 127, 100, 60, 16, 4, 0, 0, 0, 127, 0, 0, 64), so s0 and s2 change as the set-up writes them; ramp and sine; both
shapes.

| shape | max \|y − reference\| | state = stock tube's | w = 0 bit-exact | registers kept | a call |
|---|---:|---|---|---|---:|
| N | 0 | yes, every block | yes (12 blocks) | yes | 788 |
| P | 0 | yes | yes (12 blocks) | yes | 788 |

The audit of the standalone builds (`audit_N.txt`, `audit_P.txt`): 107 instructions, 60 exact and 47 shape, no
findings.

## 3. The recipes

**DRVN and DRVP** in `tools/dspsplice/build.py` (`drv_recipe`) are SFGC deep-copied, with two changes:
- `drv_b259.s` is added as the last `asm_tail` file (after `btb_guard.s`) with section `seg_t38c2`, so it lands at the
  end of code2 and nothing linked before it moves.
- `sfh_late1`'s tail goes to `drv_b259.` instead of `0x1CDB56`.

Supporting changes, all additive:
- `stub.py`: a `("tail", "<label>")` step emits `JUMP <label>;`.
- `build.py`: a new key `asm_tail_subst` (counted exact swaps, like `asm2_subst`), used by the assembly, the
  shift-immediate count and the function map.
- SFGC rebuilt after these edits is bit-identical (`out/DRV5/sfgc_rebuild/section7.bin`, sha256 `62eac896…`, = DW01's).

Build results (`out/DRV5/build_DRVN.log`, `build_DRVP.log`):

| | DRVN | DRVP |
|---|---|---|
| section 7 | 920,652 B, sha256 `67c69f91…ee5` | sha256 `f94ef4d4…7a6` |
| DSP .syx | `out/DRVN/DRVN-dsp/DRVN-dsp.syx` (`eba43c7e…`) | `out/DRVP/DRVP-dsp/DRVP-dsp.syx` (`eed06eab…`) |
| fit | code2 0x310000-0x315cca, **38 B left** | code2 to 0x315cc8, **40 B left** |
| layout check | 19 blocks, no problems | same |
| shift immediates | 0 | 0 |
| symbols vs SFGC | only `drv_b259` added (SW 0x18ad56); every other symbol at SFGC's address; stock hooks equal | same |
| audit (whole image) | no findings; ours 19,618 (SFGC 19,511): exact +60, shape +47, selcc levels unchanged | same |

## 4. Image checks (`out/DRV5/verify_drv5.py`, `verify_DRVN.json`, `verify_DRVP.json`) [verified]

The checks use the SF01 chord dump (13 voices on track 1), SPRD 32 on every row, and 40 blocks per case. Each case is
run on SFGC and on the candidate.

- **(a) OD.RT off, OVER 0 / 64 / 127 on every row**: every output sample bit-identical to SFGC, with equal instruction
  counts.
- **(b) OVER 100, OD.RT on for row 0 only**:
  - 39 calls; the first block has none, because the frame is used one block late.
  - Every call was on voice 0's buffer, and its output and state equal the reference bit for bit. The peak folder
    input was 0.99, inside the ×16 wrap.
  - Voices 1-15 are bit-identical to SFGC after every block. Voice 0 differs in all 39 blocks.
  - The stereo filter's counters are equal to SFGC's: stereo voice-blocks 601, bad 0, late stage with voice found 39,
    not found 0. So the late-stage bookkeeping and the folder voice's mono are as before.
- **(c) OD.RT on rows 0-3**: +1,878 (N) / +2,101 (P) instructions a block. `call_cost.py`: 788 inside each folder call
  against the tube's 526 in SFGC.

Both PASS.

## 5. Before packing

- **n = 32 is assumed** (section 1, point 7).
- **A folder voice is mono** under the stereo filter. This is the existing `sf_late` behaviour for post-filter stages,
  unchanged and verified equal.
- **Old projects**: a sound with OD.RT on POST gets the folder.
- **The ColdFire's OD.RT texts** (PRE/POST → e.g. TUBE/FOLD) are not part of this DSP build.
- **First block after a voice's drive init**: s5 starts at 0, so gv starts at A0 (−1.47 V for N, −0.92 V for P) and
  ramps up within that block. The sign follows v, as specified, so the polarity is briefly inverted there. Before this
  only the tube ever ran in that block.
- **Room**: code2 has 38 / 40 bytes left after this.
- **Not run**: the brick checker. On the unit, open: real cycles (stalls, DDR voice buffers), and the BTB lesson (one
  hardware DO loop, no other branch).
- **Sound**: N is the shape the owner liked in the DRV2 renders; P is paper-exact.

## 6. Files

- `tools/dspsplice/src/drv_b259.s`
- `tools/dspsplice/build.py`: `DRV_SRC`, `asm_tail_text`, `drv_literals`, `drv_recipe`, `RECIPES["DRVN"/"DRVP"]`, and
  `asm_tail_subst` in the three asm_tail consumers.
- `tools/dspsplice/stub.py`: label tails.
- `out/DRV5/`: `literals.py`, `run_drv5.py` (`run_drv5.txt`, `sa_N/`, `sa_P/`, listings, `audit_*`), `trace_diff.py`
  (the reference-rounding debug), `verify_drv5.py` (`verify_DRVN/P.txt/.json`), `call_cost.py`/`.txt`,
  `build_DRVN/P.log`, `audit_DRVN-dsp.txt`, `audit_DRVP-dsp.txt`, `audit_SFGC-dsp.txt`, `sfgc_rebuild/`.
- `out/DRVN/DRVN-dsp/` and `out/DRVP/DRVP-dsp/` (the builds).
