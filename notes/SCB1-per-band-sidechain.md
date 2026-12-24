# SCB1: a sidechain source per compressor band (study, 2026-12-11)

Offline study for 0.6. Nothing built. Labels: [verified] = read in the code or listings today, [design] = proposed,
[unknown] = not checked.

## Answer

**Yes, it fits, and it is a medium job**: three small ColdFire mod updates and one DSP change inside code that
already runs on the unit. No new transport, no new storage room, no new DSP memory, no higher worst-case DSP load.
It needs one DSP test build on the unit and a second reviewer for the storage part.

## What exists [verified]

- The stock master picks one key bus from SCS (k 65, DSP word `0x257980`) at `0x1c1fef`..`0x1c2448` and hands it to
  the compressor as sc L/R. The buses are fixed addresses, all built before the compressor call in the same block:
  0 = the comp input, 1 = bypass `0x25bb68`, 2..17 = track `0x258f68 + 0x100 (n - 2)`, 18 = `0x25bc68` (In LR / In L),
  19 = `0x25bd68` only when the DUAL byte `DM(0x257aa4)` is set (else In L), 20 with DUAL = the comp input. R is +0x80.
  (`out/T6.4/stockcomp/scs_map.txt`, `lst_master*.txt`.)
- Our glue (`tools/dspsplice/src/cmp_glue.c`, line 430) only compares pointers: sc != comp in → `mbcomp_process` gets
  the key. In `fx/mbcomp.c` (`mb_run`, step 2) a key is filtered once (the SCF one-pole at neutral) into `buf_key` and
  all three gain computers read it; without a key each band filters its own band signal with its own state
  (`bd->hx`, `bd->hy`) into `buf_g[b]`.
- comp-link 0.3 already sends **k 70..96** to the DSP in every frame tail (27 smoothed words) and saves the same 27
  words with the kit (`fx-record:0x60-0x97`, check word `0xC3B1`). k 90..96 are spare: no row, load as 0, kept as
  stored. `cmp_tail.c` on the DSP holds all 27.
- param-grow has room to row `0x180`; param-rows uses `0x141..0x154`. In the current build (DW01/T009) nothing claims
  `0x155` and up (trig-slide, which wanted `0x155`, is not in the build).
- The band pages show the stock SCS row `0x9b` on knob G; `MasterPageView::vslot47` swaps it for `0x9c` in DUAL mode
  (comp-ui's `compui_baseid` makes pages 40..42 count as the Compressor page for that test).

## Design [design]

| part | change | size |
|---|---|---|
| param-rows 0.5 | Low/Mid/High SCS rows on k 90, 91, 92, copies of the stock SCS row (same texts and glyph). Six rows (a non-DUAL and a DUAL row per band, sharing the k as stock's `0x9b`/`0x9c` do), ids from `0x158` so `0x155..0x157` stay free for trig slides | small, data only |
| comp-ui 0.4 | knob G of each band page = that band's row; the DUAL swap done for our rows (in `compui_baseid`, or a second small hook in vslot47 after the stock test) | small; vslot47's DUAL test must be read first |
| comp-link 0.4 | nothing for transport. Storage: a kit saved before has 0 in k 90..92, which would mean "each band keys itself" and silently change kits that use a key today. A spare word (k 93) as a "per-band sources valid" flag: absent → the three bands are seeded from the kit's stock SCS (k 65). The check word and layout stay, so 0.5.0 still reads these kits | small code, **storage: second reviewer** |
| DSP glue | per band: the value from the tail (debounced: the tail words are smoothed, so a source is taken only once its word has stood still) → bus pointers by the stock rule above, incl. the DUAL byte; without a valid tail or flag: today's behaviour | small |
| DSP mbcomp | step 2 per band: the detector reads either the band's own signal or the band's bus, same loop, same per-band filter state; `buf_key` and the shared-key branch go | small, but it is the hot loop |

Worst-case DSP cost: three detector filters, which is today's default (every band keys itself). Today's cheapest case
(one shared key, one filter) gets slightly dearer: two more 32-sample one-poles, a few hundred instructions per block.

The stock SCS (k 65) stays in the kit untouched and is no longer shown; a stock OS loads such a kit as before.

## Checks before a unit build

- sharcvm: `verify_cmp*.py` style: all three on 0 = bit-equal to today's self mode; all three on one bus = today's
  keyed mode (to rounding, the filter runs per band now); mixed sources; DUAL 18/19; source changes while playing.
- Emulator: the six rows' texts and glyphs, DUAL swap on the three pages, save/load both ways (a 0.5.0 kit with a
  key, a 0.6 kit on 0.5.0), page copy/paste/clear.

## Unknown

- Whether a muted track still keys (stock question, T6.4 6.2; same as stock either way).
- The new DSP code sits in the compressor, which runs with the branch predictor on; only days of play on the unit
  show that it holds (the 12-09 lesson).
- Whether the owner wants a key heard band-limited (e.g. LOW keyed only by the kick's lows). Not in this design: the
  key is full-band, as stock.
