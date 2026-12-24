<!-- SPDX-License-Identifier: GPL-2.0-or-later -->
# SMP10: SM08, the sampler as a product: a sample library, the waveform page, the final format

The owner, 2026-12-21: 0.7 is the simple sampler. "Spare no expense in the next test build", "build everything
that the user might need", "very stable and very easy to use", "make the whole thing look as much like the
digitakt as possible"; sample management on the web, as part of the Digiwerk site. 0.6 goes out on its own.

SM08 is the first build of that product. This note is the contract between its three parts: the unit's store
(sample-store 0.8), the unit's page (sample-machine 0.3) and the web library (tools/patcher/web/library.*).

## 1. What changes from SM07

- **A library of 64 slots instead of one image.** A sample is put into a slot, replaced, renamed, moved to
  another slot or removed, one at a time. Nothing else is sent again. Slot n is SAMP's value n.
- **The format on the +Drive is final ('DWS4')**: two copies of a catalog, written in turn, so a power cut during
  a change leaves the last good catalog. SM06's and SM07's samples are not read: send them once more.
- **The DSP plays the whole pool.** SM6A refused any sample at or beyond 16 MB (SMP2_POOL_BYTES, left from
  SM04) [V in smp_eng.c; not noticed on the unit]. Recipe SM8A lifts the bound to the link's span.
- **A waveform page** on the unit (SYN page 2 of SAMPLE), from outlines the web library computes.
- **A load takes as long as the samples held**, not the pool's size, and a sample that fails its check is left
  out by itself instead of failing the whole load.
- The test commands of SM02-SM07 that are no longer needed are gone (memory check, link test, sink, the whole-
  image BEGIN/END). CFPEEK, CARD, PROF and X peek stay for now, compiled in by SMP_TEST: a public build drops them.

## 2. The +Drive

Sectors of 512 bytes from S0 = 0x7c0000 (as before; stock never writes there, notes/SMP3).

| sectors | what |
|---|---|
| S0 + 0 .. 39 | catalog copy A (20,480 bytes) |
| S0 + 48 .. 87 | catalog copy B |
| S0 + 96 | the mark sector |
| S0 + 128 .. | sample data: pool byte offset X is sector S0 + 128 + (X − 0x10000) / 512 |

**The pool** is the DSP's sample memory, 0x19000000 bytes (419,430,400) from DSP address 0x84000000. Its first
2,056 bytes hold the DSP's own directory ('DWS2', built by the unit, never on the +Drive). Sample data live at
pool offsets 0x10000 and up. A sample's offset is a multiple of 512; it occupies frames × 2 bytes, rounded up to
512 (the rest zero). Room for data: 0x19000000 − 0x10000 = 419,364,864 bytes.

**The catalog**, 20,480 bytes, every field big-endian:

| offset | field |
|---|---|
| 0 | 'D' 'W' 'S' '4' |
| 4 | u32 version = 4 |
| 8 | u32 seq: one more at every commit; the valid copy with the higher seq is the catalog |
| 12 | u32 crc: CRC-32 (IEEE 802.3, as zlib's) of the 20,480 bytes with this field as 0 |
| 16 .. 63 | 0 |
| 64 + 48 (n − 1) | the entry of slot n, n = 1..64 (below) |
| 3136 .. 4095 | 0 |
| 4096 + 256 (n − 1) | the outline of slot n: 128 columns, each two signed bytes (min, max), −127..127 of full scale |

An entry, 48 bytes:

| offset | field |
|---|---|
| 0 | u32 flags: bit 0 the slot is used |
| 4 | u32 offset: the pool byte offset of its data |
| 8 | u32 frames (2 .. ; 16-bit mono) |
| 12 | u32 rate: its sample rate / 48000 as an IEEE float's bits |
| 16 | u32 sum: the sum of its frames as unsigned 16-bit words, mod 2^32 |
| 20 | name, 16 bytes: capitals, digits, space and + - _ #, zero-padded (the unit shows 12) |
| 36 | u32 hz: the sample rate in Hz (for the library's display) |
| 40 .. 47 | 0 |

Sample data on the +Drive are 16-bit signed frames, low byte first (the DSP's order).

**The mark sector**, 512 bytes, big-endian: 'D' 'W' 'S' 'M'; u32 loading (1 while a full load runs: the boot
guard); u32 moving (1 while a move runs), u32 slot, u32 from, u32 to, u32 bytes, u32 done (bytes moved and
safe); the rest 0.

## 3. What the unit does

**At power-on:** read the mark and both catalog copies; take the valid one with the higher seq (none: an empty
library). A move that was cut off is finished first. If the mark says "loading", the load is held (as SM06) until
LOAD 1. Otherwise the full load.

**The full load:** mark loading; the DSP forgets its pool; for each run of adjacent samples, link port on, the
run streamed from the +Drive, the DMA's count read to 0, port off; then each sample's sum checked by the DSP; then
the directory entries of the samples that passed, and last the directory's magic; mark cleared. A sample whose
sum is wrong gets no entry (silent), and its slot is reported as failed.

**A change** never resets the DSP: other samples keep playing.
- put: the slot's old entry is removed first (catalog and DSP directory); the data go to the +Drive piece by
  piece (the loader task writes, as 0.7); at the end the catalog is committed, the sample streamed into the
  DSP, checked, and its directory entry written.
- remove, rename, swap: the catalog committed, the DSP's directory entries rewritten.
- move (a sample's data to another offset, to make room): copied on the +Drive by the loader task in steps no
  larger than the distance moved, the progress kept in the mark sector, so a power cut resumes; then the catalog,
  then the DSP as for a put.

The unit refuses whatever would damage the library: an extent outside the pool or over another sample's, a
change while another runs.

## 4. The USB messages (version 8)

SysEx `F0 7D 44 57 53 cmd [7-bit packed body] F7`, as before; the answer is `cmd | 0x40`, a status byte, then a
7-bit packed body. Packing: groups of seven bytes, each group preceded by a byte holding their top bits (bit 6
for the first). Numbers are big-endian. USB only.

Status: 0 ok, 1 bad message, 2 out of order, 3 sum wrong, 4 the +Drive refused, 5 busy (ask again), 6 no room /
overlap, 7 no such sample.

**The state**, 32 bytes, is the body of every answer unless said otherwise:

| byte | field |
|---|---|
| 0 | 8 (the version) |
| 1 | flags: bit 0 a put is open; 1 a piece is being written; 2 the loader is busy (a load, a commit, a move); 3 held (the boot guard); 4 the last load failed; 5 a move is running |
| 2 | step: 0 idle, 1 waiting for the DSP, 2 loading, 3 checking, 4 writing the directory, 5 done, 6 failed, 7 held, 8 moving, 9 saving |
| 3 | the +Drive's last result (signed; 0 ok) |
| 4 | u32 the pool's bytes for data (419,364,864) |
| 8 | u32 the catalog's seq (0: none yet) |
| 12 | u32 the open put: bytes received and on the +Drive |
| 16 | u32 progress: bytes done of the running step |
| 20 | u32 progress: bytes in all |
| 24 | u32 a bit for each of slots 1..32 whose check failed at the last load; 28: slots 33..64 |

| cmd | name | body | does |
|---|---|---|---|
| 1 | HELLO | none | the state |
| 5 | STATUS | none | the state |
| 16 | DIR | first slot, count (1..8) | answers count entries of 48 bytes each (not the state) |
| 17 | OUTLINE | slot | answers the slot's 256 outline bytes |
| 18 | PUT | slot, then an entry's 48 bytes (flags ignored), then 256 outline bytes | opens a put; removes the slot's old sample |
| 3 | WRITE | u32 word offset in the sample, then 16-bit words, big-endian | a piece: 6,144 words (24 sectors), the last one shorter. Answered at once with flag 1 set; ask STATUS until it clears, then bytes received have moved on |
| 19 | END | none | closes the put: the sum checked, the catalog committed, the sample loaded into the DSP. The state's step follows it to done or failed |
| 20 | ABORT | none | closes the put, the slot stays empty |
| 21 | REMOVE | slot | |
| 22 | RENAME | slot, 16 name bytes | |
| 23 | SWAP | slot, slot | exchanges two slots (either may be empty) |
| 24 | MOVE | slot, u32 new offset | moves the sample's data; the state's step is 8 until it is loaded again |
| 6 | CLEAR | 'C' 'L' 'R' | an empty library (the catalog only; the data stay until overwritten) |
| 13 | LOAD | none, or 1 | none: the state; 1: the full load now (after "held" or "failed") |

Test builds only (SMP_TEST): 10 CFPEEK, 11 CARD, 14 PROF as in 0.7; 8 X: `0, u32 address` reads a DSP word.

PUT is refused (1) if the entry makes no sense (fewer than 4 frames, an offset off a sector or outside the pool, a
rate of 0), (6) if its extent overlaps another used slot's, (5) while the loader is busy or a put is open. END with
a wrong sum (3) or missing bytes (2) leaves the put open.

**Points the first build settled** (the web library and the unit agree on them, section 7):
- A change is answered at once, with flag 2 (busy) already set when it has work to do; STATUS is then asked until
  the flag clears. Step 6, or the slot's bit in the failed slots, means it did not end well.
- A WRITE while a piece is being written is answered 5 and changes nothing. A piece the +Drive refused is not
  taken: once flag 1 clears, the bytes received have not moved and byte 3 holds the +Drive's error; the library
  sends that piece again. A WRITE of the piece just taken is answered 0 again.
- A put's sum covers the frames only, not the zero padding. The DSP checks whole 32-bit words, so the last frame
  of an odd count is checked with a zero beside it.
- DIR and OUTLINE are answered at any time, also while the loader is busy or the load is held.
- While held, every change is still taken (the +Drive part is done; nothing is loaded until LOAD 1).
- Flag 4 (the last load failed) is about a whole plan that could not end (no answer from the DSP, a +Drive
  error). One sample failing its check sets only its bit, and the load ends well.
- A move upward over the sample's own data is refused (6); downward over itself is allowed.
- The DSP's directory always counts 64 entries. An empty, failed or not yet loaded slot has no offset and no
  frames there, so the engine starts no note on it. The magic is written only when all 64 entries have been
  written since the DSP's pool was last forgotten.

## 5. The unit's screens

- SYN page 1: as SM07 (TUNE, PLAY, SAMP, STRT, LEN, LOOP, LEV). SAMP shows the slot's name; an empty slot its
  number.
- SYN page 2: the same knobs over the sample's waveform, with the played part marked (STRT, LEN) and the loop
  point (LOOP), after the Digitakt II's sample page. While the library loads it says so with the progress; a
  held or failed load says so too. Details after the drawing study (out/sm08-study/page2-study.md).

## 6. The web library

tools/patcher/web/library.html: the 64 slots with names, lengths and waveforms as the unit holds them; files
dropped in or picked (anything the browser decodes), mixed to mono 16-bit at their own rate; put, replace,
rename, reorder, remove; the room left; making room by moving samples when a new one does not fit in one piece;
progress and cancel; what to do when the load is held or a sample failed. It talks version 8 only and says so
for older builds.

## 7. Built (2026-12-21 and 22)

**The DSP, recipe SM8A.** SM6A with `-DSMP_POOL400`: the engine's pool bound is the link's span (0x19000000
bytes) instead of SM04's 16 MB. Nothing else changes; the sizes are SM6A's.

**sample-store 0.8** (elekloader fork, examples/sample-store-dn2/store.c, rewritten):
- The library as section 2 to 4 describe it. Everything on the +Drive and every stream runs on the loader task
  (priority 2). Everything with the DSP runs in the frame interrupt as a plan: a list of operations (wait for the
  DSP, reset, pool words, link port on, stream, drain, port off, verify, peek, a job for the task).
- A plan's answer from the DSP must be the same in two frames running before it counts.
- Our region: the DSP directory's copy 0x46800000, a status block for the page 0x46801000, the catalog
  0x46802000 (its outlines at 0x46803000), the plan 0x46808000, the mark sector 0x4680f000, then the buffers and
  the task as before.
- SMP_TEST keeps CFPEEK, CARD, PROF and X's peek. The memory check, the link test, SINK and the whole-image
  BEGIN/END are gone.

**sample-machine 0.3** (examples/sample-machine-dn2): two page records, the page count 2, and page 2 drawn by
our own routine (out/sm08-study/page2-study.md, a research agent's reading of the stock listing, checked here in
the emulator):
- The SYN view is a MultiSourcePageView; its draw 0x40018118 is hooked at 0x4001817c. For SAMPLE's page 2 our
  body runs and the routine's own exit follows; anything else goes on as stock.
- Its tick (vtable slot 11, 0x401d4ddc) calls ours first: while the library loads and page 2 shows, a redraw
  every tick.
- Every drawing primitive takes y 0 as the bottom row. The waveform sits right of stock's SYN tab box (x 20 to
  123), the seven values as text under it. A sample that cannot sound shows no waveform but the reason.

**The web library** (tools/patcher/web/library.html, library.js, library.css, smplib.js, fakeunit.js; built by a
subagent to this note, reviewed and run here): the 64 slots, drop or pick files (WAV and AIFF read by the page,
the rest by the browser's decoder at the file's own rate), mono 16-bit, optional normalise and trim, rename,
reorder, replace, remove, the room meter, making room with moves, progress and cancel, held and failed states.
`?demo=1` runs it on a stand-in with no Digitone. A hidden tab does not pause on timers.

**Found on the way.**
- SM6A's 16 MB bound (section 1), shown in sharcvm: the same far sample plays on SM8A and is refused by SM6A.
- m68k-elf-gcc 16.2 compiled the catalog's copy at power-on to `move.b (a0)+,(0,a0,d1.l)`, which lands every byte
  one too high (the ColdFire forms the destination from the a0 already moved on). The copy is now a routine of its
  own, and the harness scans what is built for such an instruction.
- A move finished at power-on must be followed by a load planned afterwards (the catalog's offset changes at the
  move's end): operation Q_FULL.

**Checks.**

| check | result |
|---|---|
| tools/dspsplice/verify_smp8.py (sharcvm) | PASS: verify_smp6's whole suite on SM8A; a sample 288 MB into the pool bit for bit the model, forward and reverse loop; one ending at the pool's end; an entry one frame past the end refused; the same far sample refused by SM6A |
| scripts/sma_unit.py (0.8's code in digikit's ColdFire emulator, SM8A in sharcvm) | PASS, 19 cases: the built code free of the instruction above; an empty library; three samples put (one 384 MB into the pool), on the +Drive and in the DSP, each played bit for bit; DIR and OUTLINE; 16 refusals with the catalog unchanged; a +Drive error on a piece; replace (the old entry gone first); rename, swap, remove; power-on (the mark set while loading and cleared, every sample playing); a damaged sample left out and the others loaded; the boot guard; the newer catalog copy damaged (the one before is used) and both (empty); a move apart and down over itself; a move cut after each of its 10 +Drive writes, then power-on (the sample whole each time); clear, then a put (every entry written before the magic); no DSP answer; the ready line never coming; the knobs' modulation, PROF, X's peek |
| tools/patcher/web/test_library.mjs | 82 pass (the library's code against its stand-in, every fault injected) |
| tools/patcher/web/test_library_unit.mjs (the web library's own code against the unit's code, through scripts/sma_bridge.py) | PASS, 10 steps: hello, an empty catalog, three samples placed and read back, rename, swap, remove, a gap reused, a move, a piece refused once and sent again, a power cycle, clear |
| scripts/sma_page.py (page 2's routine with stock's own primitives, pictures in out/SMA/page2/) | the waveform with its part, start, end and loop lines; loading, held, failed, empty, off |
| pack_build.py SM08 | every check ok |
| quick brick check | 7 PASS, 0 FAIL, 5 SKIP |
| digikit, cold boot with DIGIKIT_UNBLOCK_EXCEPT=0x47e113bc (ld_sem) and scripts/sm8-page.script | both snapshots reached; SAMPLE chosen; page 1 "SAMPLE (1/2)" with its seven knobs; SYN again: "SAMPLE (2/2)", stock's SYN tab box whole, our body ("SLOT 1 EMPTY", the emulator has no library), the values as text, the page dots; knobs turned there; SYN again back to page 1 |

**Only the unit can show:** real Web MIDI with the page (the permission prompt, 14 KB messages, a USB unplug),
the library's speed, a change while samples play (the link port and the cache write-back with voices running),
the waveform page on the real screen, and a real power cut.

out/device-tests/features/sm08/01-SM08.syx, sha256 da2e4ecc7bf77d328b9320e1ad149601482bc269cef637417cc452c532ac36ab, with TESTS.md.
