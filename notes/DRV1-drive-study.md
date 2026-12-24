# DRV1: the two overdrives (track OVER k 98, master k 68), offline study

2026-12-11. Read-only study for a later release: (a) more range or a harsher overdrive, or (b) a switch between
the stock drive and a wavefolder, one at a time. Stock DN2 OS 1.12 DSP image in sharcvm (`out/T3.2/mem`). Scripts,
listings and measurements are in `out/DRV1/`. Marks: **[verified]** ran in sharcvm or read in the listing;
**[inferred]** not checked.

## Summary

- **The track overdrive is `0x1cdb56`** (not located before; dnfw saw the call but couldn't name it). It is
  memoryless, with no oversampling and no filters: `y = x + w·(p(p(p(clip(g·x, ±1)))) − x)`, `p(u) = u·(2 − |u|)`.
  Gain `g = 0.1534 + 0.8466·r²` (r = OVER/128, clamped to ≤ 1). Wet `w = min(8r, 1)`. Small-signal gain 8g, at
  most 7.9x (18 dB). Output ≤ 1.0. **[verified]**: the routine run on a ramp matches this formula to 1.8e-7.
- **It runs for all 16 voice slots in every block**, at OVER 0 too and with no note playing. That is 504
  instructions a call, **8,064 a block** (about 1.2 % of an assumed 667k-cycle block). POST routing adds about 1,640 a
  block for the ×16 / ×1/16 loops around it. **[verified]**
- **The master overdrive is the same law and the same polynomial, but with 4 stages** (small-signal 16g, at most
  15x / 23.5 dB). It runs at 2x: upsampler `0x1c6664` → saturator `0x1cdc30` (64 samples) → decimator `0xb82728`.
  That costs **5,732 instructions a block** for both channels, unconditionally. After it, the pattern volume stage
  applies a level compensation `× (1 − m/2)`. **[verified]**
- **Our code already runs inside the voice render.** DW01's DSP (section 7 = SFGC's) retargets the post-filter
  overdrive call at `0x1c9935` to our stub `sfh_late1` (`0x189337`; it runs `sf_late` and then jumps on to `0x1cdb56`),
  and it hooks the filter, amp and set-up calls around it. **[verified]** from `out/SFGC/SFGC-dsp/build.json`
  and `out/DW01/build-DW01.json`. The pre-filter call `0x1c95c9` is not hooked.

## 1. Track overdrive (FX page B "OVER", k 98; "OD.RT" k 99)

### 1.1 Path [verified]

- **Frame to the voice record.** Row r's OVER word is at frame `0xda + 0x92r + 0x8e`, DSP image `0x25c5f4 + 0x92r`.
  The render's per-row unpack (`0x1c2c01`) converts it with `float_by(.., -15)` into voice record `+0x1c0`
  (`0x2554b8 + 0x234v + 0x1c0`), so the record holds OVER/128. OD.RT is stored at record `+0x1c4` and becomes a flag
  byte at engine `+0x1381c + v` (`0x254ab4 + v`, written at `0x1c9118`). The DSP turns any non-zero OD.RT into 1:
  OD.RT 2 and 3 behave exactly like 1 (`out/DRV1/prof_track_odrt23.txt`).
- **Set-up, once per block per voice** (`0x1c90d4`-`0x1c90f9`, in `0x1c8ef1`). It writes the state
  (stride `0x60`, voice 0 at `0x24fa20` = engine `+0xe788 + 0x60v`):
  - `s0 = 0.1534 + 0.8466·r²`: the constants `0x3e1d14e4` at `0x1c90eb` and `0x3f58b439` at `0x1c90dd`.
  - `s2 = 8r`: `0x41000000` at `0x1c90e8`, stored unclamped (7.94 at 127).
  - `s1 = 0.125893` (10^-0.9) is set at init by `0x1cdac1` (`powf(10, -0.9)`).
- **Sweep** (`out/DRV1/watch_over.txt`): s0 is 0.1534 at OVER 0, 0.2063 at 32, 0.3650 at 64, 0.6296 at 96,
  0.9867 at 127. s2 goes 0, 0.0625, …, 7.94.
- **Two call sites**, picked by the flag. The chain is per stage over all 16 slots (`0x1c9448` on):
  - **pre-filter**: render → `0xb8251b` → ×1.585 (`0x3fcade01`) → **`0x1cdb56` (call `0x1c95c9`)** when flag = 0
    → DC blocker `0xb80c39` (whose coefficients include ×1/16) → `0xb8265b` → base-width `0xb81368` → filter.
  - **post-filter**: filter → ×16 (`0x1c990b`) → **`0x1cdb56` (call `0x1c9935`)** → ×1/16 (`0x1c995a`) when
    flag = 1 → amp `0xb80345`.

  Both routes therefore feed the drive at the same internal level. In dnfw's trace of the init sound, about 0.88 peak
  reaches the pre-filter drive.
- **Not skipped at OVER 0.** Every block calls it 16 times, either at the pre site or at the post site
  (`prof_track.txt`: 16.0 calls at every OVER and OD.RT, chord dump with 13 voices sounding). Inside, it only returns
  early when the block length is 0.

### 1.2 Algorithm [verified]

`0x1cdb56(R4 state, R8 in, R12 out, stack: n)`. It reads the old state (s5 = current gain, s12 = current wet) and the
new targets: gain `min(max(s0, s1), 1)`, wet `min(max(s2, 0), 1)`. It ramps both linearly over the n samples (it calls
the reciprocal helper `0x1c06ba` for 1/n). Per sample:

```
u = clip(g * x, -1, 1);  u = u*(2-|u|);  u = u*(2-|u|);  u = u*(2-|u|);   y = x + w*(u - x)
```

The inner loop (`0x1cdbe1`-`0x1cdc07`) is 13 instructions a sample. There is no filter, no oversampling and no table.
Each stage `p` has slope 2 at 0 and maps ±1 to ±1, so three stages give a smooth, rounded curve with slope 8 at 0 that
reaches exactly ±1 at |g·x| ≥ 1. At OVER 0 the routine outputs x exactly (w = 0). Between OVER 1 and 16 it fades from
dry to wet. Above 16 only the gain grows.

**Measured static curve** (`out/DRV1/curve_track.py`: the stock routine called on a ramp, states set as the set-up
sets them; the full curve is in `curve_track.tsv`; max |error| against the formula 1.8e-7):

| OVER | g | w | slope at 0 | y(0.1) | y(0.3) | y(0.5) | y(1.0) |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 | 0.153 | 0 | 1.00 | 0.101 | 0.301 | 0.500 | 0.999 |
| 16 | 0.167 | 1 | 1.33 | 0.127 | 0.337 | 0.501 | 0.767 |
| 32 | 0.206 | 1 | 1.65 | 0.155 | 0.401 | 0.581 | 0.842 |
| 64 | 0.365 | 1 | 2.92 | 0.260 | 0.605 | 0.801 | 0.973 |
| 96 | 0.630 | 1 | 5.04 | 0.409 | 0.813 | 0.951 | 1.000 |
| 127 | 0.987 | 1 | 7.90 | 0.569 | 0.940 | 0.996 | 1.000 |

### 1.3 Cost [verified]

- 504 instructions a call in the handler, 526 called alone (with the call overhead).
- 16 calls a block whatever the settings: **8,064 instructions a block**, about 2.4 % of the handler's 332k with
  13 voices sounding.
- The POST route adds about 1,640 a block (333.6k against 332.0k), for the ×16 / ×1/16 loops.

## 2. Master overdrive (k 68, FX Mixer page H "MOVD")

### 2.1 Path and law [verified in the listing]

The master `0x1c1f1e` runs this after the compressor, with no branch between `0x1c21c6` and `0x1c2274`:

- It sets m = k 68 from `0x257a74`. m = v/127 by T3.4's scale (**[inferred]** there).
- It writes `0.1534 + 0.8466·m²` to `0x257c28`/`0x257c88` (L/R gain) and `min(max(8m, 0), 1)` to `0x257c30`/`0x257c90`
  (wet). These are the same constants as the track drive, in separate copies at `0x1c21d8`, `0x1c21d2` and
  `0x1c21c9`.
- Per channel it runs `0x1c6664` (2x upsampler, 32 → 64, state `0x257ce8`/`0x257d20`, into `0x25d0b8`/`0x25d1b8`),
  then `0x1cdc30` (the saturator in place on 64 samples, the state above), then `0xb82728` (2x decimator, 64 → 32,
  state `0x257d58`/`0x257dd0`, coefficients from `0x26edd0`-`0x26eddc`, ×0.5).
- `0xb82728` is a generic decimator: the FM Tone render uses it too.
- The pattern volume stage applies `vol² · 1.6384 · (1 − m/2)`, ramped over the block (`0x1c2274`-`0x1c22c5`). Full
  drive is therefore compensated by −6 dB. At vol 100 and m = 0 the gain is about 1.0.

### 2.2 Algorithm [verified]

`0x1cdc30` is the same algorithm as the track drive, software-pipelined for a fixed 64 samples (two samples per
iteration, 30 + 2), with **four** `p` stages and no gain floor:

```
y = x + w * (p(p(p(p(clip(g*x, ±1))))) - x)
```

The model matches the measured DC table to 1.3e-4 (the table is printed to 4 decimals), and a 3-stage model misses by
0.25 (`master_model_check.txt`). The up- and down-samplers have unity DC gain (`up_gain.txt`). Measured through the
whole chain (`master_od.txt`, DC held):

| k 68 | slope at 0 | y(0.1) | y(0.3) | y(0.5) | y(1.0) | 1 kHz sine 0.5 peak |
|---:|---:|---:|---:|---:|---:|---:|
| 0 | 1.00 | 0.100 | 0.300 | 0.500 | 1.000 | 0.499 |
| 16 | 2.64 | 0.236 | 0.560 | 0.752 | 0.946 | 0.751 |
| 64 | 5.73 | 0.452 | 0.847 | 0.962 | 0.999 | 0.961 |
| 127 | 14.9 | 0.815 | 0.997 | 1.000 | 1.000 | 1.000 |

The output ceiling is 1.0, plus up to 0.4 % overshoot from the filters, before the pattern volume. The 0.693 ceiling
seen in T3.6's renders is **not** this stage at k 68 = 0 (wet 0 passes x exactly). Its cause is still open.

### 2.3 Cost [verified]

- 5,732 instructions a block for both channels, in the handler (`0x1c21c6`-`0x1c2274`).
- Per channel: upsampler 934, saturator 1,020, decimator 879.
- It always runs, at k 68 = 0 too.

## 3. Prior art

- **dnfw** (`vendor/dn2_firmware_explore/docs/waverider-feasibility.md` ~1007) traced `0x1cdb56` as "flagged per
  track; no effect here", and its OVER was 0. Nobody had named the overdrive.
- **RingTone's digifold** (`vendor/RingTone/mods/digifold/fold.c`, GPL-2.0-or-later, Digitone I OS 1.43):
  - It is a master triangle folder on the integer output (threshold 2^22), with gain 1x..~5x and an optional hard-clip
    drive.
  - It hooks the render-out event and processes the stereo output buffer in place.
  - No oversampling, no cost figure anywhere in the repo. Its licence is compatible with ours. Its fold is a sharp
    triangle, which aliases more than a smooth fold.

## 4. Change options

The constant addresses are the instruction addresses of the immediates.

### A. More range or a harsher character

**A1. Track law constants only** (`0x1c90dd` 0.8466, `0x1c90eb` 0.1534, `0x1c90e8` 8.0):
- What it does: reshapes how fast the drive grows over the knob, e.g. more drive at mid values. No new code. Our code
  isn't involved.
- What it can't do: give more range. The gain is clamped to ≤ 1 inside `0x1cdb56` (`fmin` with R10 = 1.0 at `0x1cdb8d`),
  so the top stays 7.9x.
- R10 is shared by the gain clamp, the wet clamp and the input clip. Raising it (e.g. to 2.0) would also turn the clip
  into a fold-to-zero above |g·x| = 1 and push the wet above 1. That is a crude hack, not measured.
- Size: 1-3 data words. Cost 0. **Yes, for the shape only; no, for more range.**

**A2. More range or a harsher curve: our routine in place of `0x1cdb56`**. Examples: a 4th `p` stage (16x, like the
master), a pre-gain into a harder knee, or an asymmetric term. It needs code called from inside the voice render, at
two sites:
- **post `0x1c9935`**: already our stub in DW01. Change `sfh_late1`'s tail target. No new site.
- **pre `0x1c95c9`**: a new hook site in the voice render. Our code would stay in the proven regions, but the site is
  new, so it needs a probe build (the SF01 rule).

Cost: one more `p` stage is 3 operations a sample. Written like the stock loop that is about +100 instructions a call,
+1.6k a block (**[inferred]**, to be measured once written). The routine can read the stock state as it is (s0/s5
gain, s2/s12 wet, s2 holds 8r unclamped), so the knob and the set-up stay stock.

Size: one routine (~40-60 lines of C/asm), the post stub's target, and one new hook for pre. **Yes. Small for POST
only; medium with PRE** (probe build).

**A3. Master**: the same constants (`0x1c21d2`, `0x1c21d8`, `0x1c21c9`) reshape it. The gain is clamped ≤ 1 there too.
More range means replacing `0x1cdc30` at its two calls `0x1c2224`/`0x1c223b`. Those calls are in the master function,
the same function where our compressor hook `0x1c215c` already runs, so the context is proven. Cost: as the stock
1,020 a channel ±, **[inferred]**. **Yes, small**, but this is the master drive, not the per-track one.

### B. Switch tube / wavefolder (one at a time)

**B1. Track.** Our routine (same signature and state as `0x1cdb56`) runs either the stock polynomial or a folder.
- **Placement**: the same as A2. POST is already ours; PRE is a new site.
- **Cost**: replaces the stock 504 a call, does not add to it. A folder's per-sample work (multiply, |x|, fold or
  reflect, sign, mix) is about the size of the stock 13-instruction loop. Unmeasured until written.
- **A bit-exact saving is available**: at w = 0 (OVER 0) the stock output equals x exactly. Skipping those voices saves
  up to 8,064 a block, which pays for the folder many times over.
- **Aliasing**: no oversampling at the track level. That is true of the stock drive too, but a folder makes more
  high harmonics. Listen offline first.
- **Selector**: no spare per-track value is known.
  - OD.RT: the DSP collapses it to 0/1 **[verified]**.
  - The per-row frame slot: all 73 words are taken (T3.3 layout).
  - Choices: (i) **reuse OD.RT: PRE = tube, POST = folder**. DSP change only, in the stub we already have; the label
    strings could change on the ColdFire. It loses the pre/post choice, and a POST voice is mono under the stereo
    filter (below). (ii) Split the OVER range (0-63 tube, 64-127 folder). DSP only, but it halves the resolution and
    the screen still shows 0-127. (iii) A new per-sound parameter: storage, UI and frame transport. The biggest, and
    the frame row has no room.
- **Size**: (i) or (ii) is small to medium (one routine plus the stub). (iii) is large. **Yes**, with (i) as the
  smallest honest version.

**B2. Master.** Our folder replaces `0x1cdc30` at `0x1c2224`/`0x1c223b`.
- It runs at 2x between the stock up- and down-samplers, so it gets their anti-aliasing for free.
- Cost about the stock 1,020 a channel, **[inferred]**. The placement context is proven.
- **Selector: none known.** k 68 is the only master drive word, so a switch needs a new global parameter (a spare
  frame word and a ColdFire UI row). Splitting k 68's range is the DSP-only fallback.
- **Yes. Small for the DSP side; the selector is the open cost.**

### Interaction found

In DW01 the post site goes through `sf_late`, which marks the voice mono (the stereo filter does not copy the stages
after the filter; SF01 8b). So **a voice with OD.RT = POST is likely mono in DW01, losing SPRD**. That is
**[inferred]** from the hook table and SF01's BW.RT result; it was not run for OD.RT.

## 5. Open questions only the unit can answer

1. The real cycle cost of 16 × `0x1cdb56` and of the master chain (stalls). EMUCLK, as for the other stages.
2. Does a new hook at the pre site `0x1c95c9` run safely? Probe build: a new site in the voice render, and the
   branch-predictor lesson for rarely taken code paths (T008).
3. Does a track-level folder without oversampling sound usable, and at what level match against the stock drive?
   (Partly offline: A/B renders.)
4. Is a POST-routed voice mono in DW01 (SPRD lost)? Listen, or run `verify_sf_bwrt`-style with OD.RT.
5. The cause of the 0.693 output ceiling in T3.6's full-chain renders. That is offline, not the unit, and not the
   overdrive.

## 6. Files (`out/DRV1/`)

| file | what |
|---|---|
| `find_over.py` / `.txt` | where OVER and OD.RT land (memory diff, whole handler) |
| `watch_over.py` / `.txt` | writers of the drive state and the OVER → s0/s2 sweep |
| `prof_track.py`, `prof_track.txt`, `prof_track_odrt23.txt` | calls and instructions a block (SF01 chord dump), OD.RT 0-3 |
| `curve_track.py`, `.txt`, `.tsv` | the track drive's static curve, 8 knob values, against the formula |
| `master_od.py` / `.txt`, `master_model_check.txt`, `up_gain.py` / `.txt` | the master curve, cost, 4-stage check, filter DC gains |
| `lst_render.txt`, `lst_voices.txt`, `lst_1cda80.txt`, `lst_master.txt`, `lst_1c6664.txt`, `lst_b82728.txt` | listings |

Every interpreter run was short (under 1 min, peak RSS ~180 MB), one at a time, with `memguard.check()`.
