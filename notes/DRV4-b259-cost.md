# DRV4: a Buchla 259-style folder in SHARC+ assembly, and what it costs

2026-12-11. A cost experiment, not a build for the unit. Files are in `out/DRV4/`. Marks: **[verified]** ran in sharcvm
or read in the listing, **[inferred]** not checked.

## Summary

| routine | instructions a call (32 samples) | in the loop |
|---|---:|---:|
| stock tube `0x1cdb56` (DRV1) | 504 | 13 a sample |
| **b259 (this note)** | **385** [verified] | **10 a sample** (20 per SIMD pair) |
| FM Drum fold `0x1c8832` (DRV3) | 2,376 | about 74 a sample |

- **Accuracy**: max error 3.6e-6 against `out/DRV2/buchla.py`'s `b259` (corrected R3), scaled the same way, over 30
  cases. With the ±1 output clamp active (scale ×1.6) the max error is 4.3e-6. With w = 0 the output equals the input
  bit for bit in every case. **[verified]**
- **Two selas problems found** (section 3):
  - selas silently drops a MIN paired with a multiply.
  - The audit reports 5 instruction forms that the stock image never uses.

## 1. The routine (`out/DRV4/b259.s`)

- **Interface**: the stock drive's. R4 is the state, R8 the input, R12 the output; selcc/stock frame (CJUMP in, RFRAME
  out). The block is fixed at 32: the stock stack word is not read, but the voice path always passes 32.
- **What it computes**:
  - `v = g·x`, `a = |v|`.
  - `s = cd·a + Σ c_k·max(a, t_k) − K`, where `K = Σ c_k·t_k`. This equals `Σ c_k·max(a − t_k, 0)` and needs no zero
    register. c and cd already include the output scale.
  - `s = clamp(s, ±1)`.
  - `s = −s if v < 0`.
  - `y = s·w + x·(1 − w)`.
- **Speed**: SIMD (PEx/PEy) does two samples an iteration, 16 iterations of 20 instructions. Mostly multifunction
  instructions (multiply and add) with parallel loads. The loop has no branches.
- **Sign**: the multiplier flag of `v·w` with `IF MS F9 = -F9`. When w = 0 the term is 0 anyway, so the exactness at
  w = 0 holds.
- **Constants**: a 28-word table `b259_tab` in a data section, every value twice for the two PEs:
  - C0..C4 are read with post-modify (M4 = 2; the last read uses M3 = −8 to wrap);
  - T0..T4, cd, −K, +1, −1 are read with immediate offsets.

  The state holds only st[0] g and st[1] w. The test harness fills the table from `buchla.py` (TH, GK[k]·AK[k], GD) and
  the scale 1/peak.
- **Registers**:
  - Saved in its frame: R3, R5, R6, R7, R9, R10, R11, R13, R14, R15, and I1, I2, I3, I5, M3 (moved through R2).
  - Written: R0-R2, R4, R8, R12, I4, M4, all of S0-S15, the loop stack. MODE1's SIMD bit is set and then cleared.
- **No shift by an immediate.**
- **Size**: 384 bytes of code (`b259_listing.txt`).

## 2. Run in sharcvm [verified]

`out/DRV4/run_b259.py` builds it with selas/seld (libsel's start, plus an empty `main` in `b259_main.s`). It calls
`b259.` per 32-sample block on a ramp (−1.2..1.2) and a sine (0.9), for g = 1, 3, 6, 12, 24 V and w = 0, 0.5, 1.

| run | result |
|---|---|
| scale 1/peak (`run_b259.txt`) | max error 3.58e-6, w = 0 bit-exact in 10/10 cases, 385 instructions a call |
| scale 1.6/peak (`run_b259_scale1.6.txt`, the clamp active) | max error 4.25e-6, w = 0 bit-exact |

The errors are single-precision rounding against Python's double: the K form subtracts about 1.7-2.7. Curves are in
`b259_curve.tsv` and `b259_curve_scaled.tsv`.

## 3. What did not work, and the audit

- **selas drops a paired MIN.** `F2 = F3 * F5 , F9 = MIN(F9,F15);` assembled to only `F2 = F3 * F5`, with no error
  (`b259_listing.txt` showed it). The first test missed it, because at scale 1/peak the upper clamp never triggers.
  - The fix: split it into two instructions, at +1 instruction per pair.
  - New pitfall: **disassemble every multifunction line selas accepts**.
  - The form `F12 = F1 * F6 , F9 = MAX (F9,F14)` was also accepted in a syntax test. It wasn't used, and not checked.
- **selas syntax**:
  - `MAX(`/`MIN(` must have no space before the parenthesis, or the line is rejected ("unknown mnemonic").
  - `DM (k,Ix)=Iy` (storing an I register into the frame) is a form the stock never uses, so the saves go through R2.
- **Audit** (`tools/dspsplice/audit.py`, `audit.txt`):
  - All b259 instructions are exact or shape, except 5 UNSEEN:
    - The 4 multifunction instructions with a post-modify load `R6 = DM(I5,M4)` / `DM(I5,M3)`. The stock has this form
      only with M6 (`0x1cdc9c`: `F11 = F2 * F7, F15 = F10 + F15; R7 = DM(I5, M6)`). Ours differs in the modifier
      register.
    - `IF MS F9 = -F9`: a conditional on the multiplier sign, never used in stock.
  - Both need a look by hand before a unit build.
  - The fallbacks cost about +1 instruction per pair each [inferred]: loads in single-function instructions, and a PASS
    plus `IF LT`.
- **Not modelled**: SHARC+ stalls. That includes the load-to-use on the x pair (loaded in the last instruction of an
  iteration, used in the next) and DDR latency on the voice buffers.

## 4. What a unit candidate would still need (not done)

1. **Adapter in `sfh_late1`**. Today it is `sf_late`, then a tail jump to `0x1cdb56`, with R4 = the voice's drive
   state (stride `0x60`), R8 = R12 = the voice buffer inside the stock ×16 / ×1/16, and stack n = 32. Either:
   - b259's prologue reads the stock state itself and computes `g = g0 + g1·(s2/8)²` and `w = min(s2, 1)` from
     s2 = 8r (set up every block at `0x1c90f9`), about 5 instructions; or
   - the stub writes g and w into 2 words.

   The stock ramps gain and wet within the block; b259 holds them constant. Adding a gain ramp costs about +1-2
   instructions per pair [inferred]. Listen for zipper first.
2. **Where the gain range comes from**: g in volts (1..24 V in the tests). The knob law and top value are a sound
   choice for the owner (DRV2 A/B).
3. **The constants** (28 words, 112 bytes; 14 values, 56 bytes if not doubled, at a few instructions more):
   - DW01's stereo filter data (`SfSlot`) lives in L1 gaps: head `0x2e6900` (84 of 96 bytes used), voices at
     `0x2e6080`, `0x2e6960` (up to `0x2e6fdc`, 36 bytes free before `0x2e7000`), `0x315cf0`, `0x2e2500`, `0x308140`,
     scratch `0x2e6870`.
   - The free bytes there (12 + 36) **do not hold the table**.
   - The code regions have room: SFGC's fit report leaves code2 556 bytes, which holds b259's 384 bytes of code. That
     leaves too little for the table as well, and keeping data in a code-only place is a new use.
   - So this needs a choice, a probe build, or a smaller table. The values are fixed (the shape does not change per
     voice), so they can be build-time literals.
4. **Registers and mode**:
   - It saves what the stock C convention keeps (as stock routines do).
   - Open: does the voice loop keep anything in the S registers (PEy) across this call? Stock code there uses SIMD
     itself.
   - It leaves SIMD off on return.
5. **Encodings**: the 5 UNSEEN forms (section 3) get a hand review or the stock-form fallbacks. Then a brick-check
   audit, as for every build.
6. **Unit questions**: real cycles (stalls, DDR); whether SIMD loads from the DDR voice buffers behave as in sharcvm;
   the BTB lesson (the loop is a hardware DO loop, the only branch is the return).

## 5. Files (`out/DRV4/`)

`b259.s` (the routine), `b259_main.s` (harness `main`), `b259.dxe`, `run_b259.py` (run, compare, count; `--list`,
`--scale=`), `run_b259.txt`, `run_b259_scale1.6.txt`, `b259_curve.tsv`, `b259_curve_scaled.tsv`, `b259_listing.txt`,
`audit.txt` and `audit/` (the audit's input and `audit.json`). All runs were short, one at a time, under memguard.
