<!-- SPDX-License-Identifier: GPL-2.0-or-later -->
# SMP16: 0.6.1's sampler: the +Drive library, 1,016 slots a project, samples that follow presets and kits (design, 2026-12-25)

**State (29 December 2026): released in 0.7.0 (DW70), as sample-store 1.3 and sample-machine 1.3;** the version 0.6.1 it was made for was never published.

The owner, 25 Dec, after notes/SMP15: "Build all three". This note is the contract between the unit's store (sample-store 1.1), the unit's pages
(sample-machine 1.1), the sound engine (recipe RC7A) and the web page. [V] read in the code, the image or run in the emulator, [I] inferred, [U] only the unit
can show it.

## 1. What the study of the OS changed (against SMP15)

- **A project carries its own list of samples, inside its own file.** Every kit in a saved project ends 337 bytes before its 10,752 are full; the OS
  never writes or reads that rest [V: 0x400ddfa8, 0x400dddb6; a project saved in the emulator has 129 zero tails]. 129 tails of 336 bytes hold the
  whole list. So COPY, PASTE, RENAME, SAVE TO, LOAD FROM and a backup with Elektron Transfer take the list along, with no hook in the project manager.
- **A preset and a kit's sounds carry their sample's identity**, in eight words of a stored sound that the OS zeroes when it saves and drops when it
  loads (storage words 4, 8, ... 32) [V: the tables 0x401fd330 and 0x401fd4c0]. No notes on the side.
- **All words of a sound are copied bit for bit**, no limit applied on the way in or out [V: 0x400dd80a, 0x400dd34e]. So the bank may lie in the low byte.
- SMP15 took 0x400f6cc4 for the delete: it is the copy. A project is deleted by 0x4012ec16. Neither needs a hook now.
- Loading a project ends every note itself (0x40027c60 on all tracks) and runs on the OS's background task [V, emulator].
- The emulator can save and load real projects now (scripts/emu_card.py: digikit gives the card's size in the wrong byte order).

## 2. SAMP's value

A 16-bit word, saved with the sound and locked per step as in 0.6. High byte h, low byte l.

| l | meaning |
|---|---|
| 0 to 7 | **slot h of bank l** (A to H); h 1..127. h 0 with l 0 is OFF. Every 0.6 sound has l 0: bank A |
| 0x80 to 0xff | **library sample h x 128 + (l - 0x80)**, 1..16,255: a sample that has no slot in this project yet. h 0 with l 0x80: a sample that is not in the library |

A slot's index is n = bank x 128 + h, 1..1023, never a multiple of 128. The LFO moves h inside the bank; a library value is not modulated.
A library value is what a preset or kit that is only looked at holds. **When the sound is put on a track or into the pool, it gets a slot** (the one that has
the sample, else the first free one). Should one stay in a kit, it plays all the same (section 6, guests).

## 3. The +Drive

Sectors of 512 bytes. S5 = 0x888000. Numbers are big-endian. 0.6's area (0x7c0000 to 0x887fff) is only read.

| sectors | what |
|---|---|
| S5 + 0, S5 + 8 | the superblock, two copies |
| S5 + 0x10, S5 + 0x90 | the journal's two places, 128 sectors each |
| S5 + 0x200 .. 0x21f | folders: 512 of 32 bytes |
| S5 + 0x240 | the active project's header |
| S5 + 0x248 .. 0x28f | the active project's list: 1,152 records of 32 bytes; 1..1023 samples by n, **1024 to 1151 kept for multi-samples** |
| S5 + 0x2a0 | the mark (the boot guard) |
| S5 + 0x400 .. 0xbff | the index: 16,384 entries of 64 bytes |
| S5 + 0x1000 .. 0x4fff | a sector for each library number: its outline (256 bytes), then 256 bytes kept |
| 0x8c0000 .. the card's end | the samples' data, each from a multiple of 16 sectors. 20.05 GB |

**Index entry**, 64 bytes: u16 kind (0 unused, 1 sample, 2 multi-sample, others for later firmwares: section 9), u16 folder, u32 first sector, u32 frames (a multi-sample: its 16-bit words),
u32 rate / 48000 as a float, u32 sum (the frames as unsigned 16-bit words, mod 2^32), 24 bytes name, u32 hz, u32 birth (counts up with every sample
sent), u16 beats (0: not set; for the stretch machine), 2 bytes 0, u32 id, u32 CRC-32 of the 60 bytes before. A number is given again only when all have
been used.

**id**: CRC-32 of the sample's words, low byte first. The sum does not see order: a sample and its reverse have the same. 0.6's samples come in without an id
(0); the unit works them out in the background, soon after the first start.

**Folder**, 32 bytes: u16 1 when used, u16 parent (0: the top), 24 bytes name, u32 CRC-32 of the 28 before. Its number is its place, 1..511.

**List record**, 32 bytes: u16 library number (0: none, or not in the library any more), u16 flags (bit 0 the slot is used, bit 1 the next field is the
sample's id, else its sum), u32 id or sum, u32 frames, u32 hz, 16 bytes name. The id and the frames find the sample when the number does not (another unit,
a sample sent again).

**Superblock**: 'DWS5', u32 5, u32 the sequence number of 0.6's catalog last taken over (0 none), u32 0, 64 x u16 the library numbers of 0.6's
slots 1..64, ..., u32 CRC-32 at 508.

**Active header**: 'DWSA', u32 generation, i32 the project's slot (-1 not saved), 16 bytes its name, ..., CRC-32 at 508.

**The journal.** Every change of the tables above goes through it: header 'DWSJ', u32 sequence, u32 count (1..100), u32 CRC-32 of the data, count x u32 sectors,
CRC-32 of the header at 508; then the sectors' contents. It is written whole, then the sectors in their places. The next change uses the other place.
At power-on (a tenth of a second after the sound engine runs, not during the OS's own start) the valid one with the higher sequence is written to its places again. So a power cut leaves the state before or after a change, never between.
A sample's data and its outline are written before the change that names them.

## 4. The project's file

Each of the 129 stored kits has 336 unused bytes at its end (file offset 0xae0200 + 0x2a00 k + 0x28b0, all in the kit's last sector). Kit k's hold, on their
own and with their own checksum, so that nothing the OS does to one kit touches the others':

| byte | |
|---|---|
| 0 | the list records of n = 10 k + 1 to 10 k + 10 (k to 115), zero for an empty slot. The ends of kits 116 to 128 have none: **they say that the list is whole**. Without a valid one of them there is no list |
| 320 | 'DWSL' |
| 324 | u32 CRC-32 of the byte k and the 320 bytes before |
| 328 | u32 a hash of the kit's own bytes (0 to 0x28ab) |
| 332 | u32 CRC-32 of the project's name (16 bytes at +8 in the file) |

A kit whose own hash does not fit was saved by a firmware that does not know the list. The list still counts if the name is the project's; under another name
it is what that firmware left there from the project before, and does not. (So a project renamed on 0.6.1, not saved again there, and then saved by 0.6 loses its
list.)

- **Written** at 0x4004023e, right after the OS has packed the project, before it writes it.
- **A single kit or pattern saved to the project** (0x4003ffca, 0x40044192; SAVE KIT, SAVE PATTERN ... TO PROJ): the file's list gets the slots as they are now, so
  that what is saved plays after a load as it did; slots only the file has stay. Written before the kit or pattern, a sector at a time through the OS's own
  routine, with its lock held. A file without a list gets a whole one: old marks (kits 116 to 128) are taken out first and the new ones written last, so a power
  cut leaves the file as it was or with all of it. A read that fails: the OS says Save Error and writes nothing.
- **Read** at 0x400f6c98 and 0x400e2c38, when the OS unpacks one. No valid list: a project that uses SAMPLER is one of 0.6's and gets 0.6's 64 samples; any
  other starts empty. A new project (0x40042968) starts empty.
- **Working project:** every change goes to the active list on the +Drive at once. At power-on that list counts if its header names the project the OS has.

## 5. Presets and kits

In a stored sound (0x167 bytes) of type 5, at 0x1c + 2w: w 4 0x4458 (0x4457 when 12 and 16 are the sum), 8 the library number, 12 and 16 the id, 20 and 24 the
frames, 28 the inverted sum of the six. All zero but the mark: saved with an empty slot.

| | site | |
|---|---|---|
| preset saved | 0x40130180 | stamped |
| preset read | 0x4012f4b4 | SAMP set to the slot that holds the sample, else to its library value. No stamp: 0.6's sample h |
| kit saved | 0x401316b6 | its 16 sounds stamped |
| kit read | 0x40131590 | as a preset |
| a sound onto a track | 0x40031ba4 | a library value gets a slot |
| a sound into the pool | 0x4004ddf0 | the same |
| a kit into the pattern, into all | 0x40031cd6, 0x4008474c | the same for its 16 |

## 6. Samples in the sound memory

- The DSP's directory: 'DWS3', u32 1024, then 1,024 entries of four words by n: byte offset, frames, rate, 0. n = 128, 256, ... 896 are seven **guests**:
  samples heard without a slot.
- The pool from 0x10000 is no picture of the +Drive any more: the unit places samples as they are needed and drops those nothing names. A sample's place is a
  multiple of 512 bytes and one piece. Bytes 0x4008 to 0xffff of the pool's head are unused; 0x4008 to 0x4807 are kept for entries 1024 to 1151.
- The loader brings the DSP to what the list says, always the same way, whatever changed: entries that no longer fit are taken out first (their voices fade out), then
  missing samples come in, the current kit's first, a few MB at a time, each checked by its sum before its entry counts.
- A project change: what both projects use stays. If the free memory is in too many pieces, everything is placed anew.
- **Hearing a sample before choosing it** (the list and the +Drive on the unit): while the bar is on it, the shown track's notes play it; one that has no slot
  is a guest, its first ten seconds.

## 7. The USB messages (version 10; 11 since 1.3: section 15)

As version 8 (notes/SMP10 4): `F0 7D 44 57 53 cmd [packed body] F7`, answered by `cmd | 0x40`, a status byte and a packed body, USB only. Status 0 to 7 as there;
8 the folder is not empty; 9 no number or slot left.

**The state**, 68 bytes, the body of every answer unless said otherwise:

| byte | field |
|---|---|
| 0 | 10 |
| 1 | flags: 0x01 a put is open, 0x02 a piece is being written, 0x04 the loader works, 0x08 held (the boot guard), 0x10 a +Drive error, 0x20 the library is not read yet |
| 2 | step: 0 idle, 1 waiting for the DSP, 2 loading, 3 checking, 4 the directory, 5 saving |
| 3 | the +Drive's last result (signed) |
| 4, 8 | u32 revision of the library (index and folders), of the slots: a change of either means read again |
| 12, 16 | u32 free sectors, sectors in all |
| 20, 22 | u16 samples in the library, folders |
| 24 | u32 the open put: bytes on the +Drive |
| 28, 32 | u32 loading: bytes done, in all |
| 36, 40 | u32 sound memory the project's samples take, in all (bytes) |
| 44, 46 | i16 the project's slot (-1 not saved), u16 its used slots |
| 48 | its name, 16 bytes |
| 64 | u32 its generation: another number, another project was loaded or made |

| cmd | name | body | answer, what it does |
|---|---|---|---|
| 1, 5 | HELLO, STATUS | none | the state |
| 32 | LIB | u16 first number, u8 at most (1..14) | u16 the next first (0: the end), u8 count, count x 60 bytes: u16 number, u16 kind, u16 folder, u32 sector, u32 frames, u32 rate, u32 sum, 24 name, u32 hz, u32 birth, u16 beats, u32 id (0: not known yet) |
| 33 | FOLDERS | u16 first | u16 next, u8 count, count x 28: u16 number, u16 parent, 24 name |
| 34 | SLOTS | u16 first n, u8 count (1..128) | u16 first n, count x 4: u16 number, u8 state, u8 used |
| 35 | SLOT | u16 n | the 32-byte record, u8 state |
| 17 | OUTLINE | u16 number | u16 number, 256 bytes |
| 18 | PUT | u16 kind (1), u16 folder, u32 frames, u32 rate, u32 sum, u32 hz, 24 name, u16 beats, 256 outline, u32 id (306 bytes) | the state, u16 the number it will have. At least 4 frames. The very same PUT again before its first piece: the same number |
| 3, 19, 20 | WRITE, END, ABORT | as version 8 | the state. END puts the sample into the library, not into a slot; status 3 when the sum or the id is not what came |
| 36 | ASSIGN | up to 64 x (u16 n, u16 number; 0 empties the slot) | the state |
| 37 | SWAP | u16 n, u16 n | the state: two slots exchanged |
| 22 | RENAME | u16 number, 24 name | |
| 38 | FILE | u16 folder, up to 128 x u16 number | moved into the folder |
| 39 | MKDIR | u16 parent, 24 name | the state, u16 its number |
| 40, 42, 41 | RENDIR, MVDIR, RMDIR | u16 folder, 24 name; u16 folder, u16 parent; u16 folder | RMDIR only when empty |
| 21 | REMOVE | up to 128 x u16 number | out of the library. Slots that had it say so |
| 43 | READ | u16 number, u32 first word, u16 words (1..384) | u16 number, u32 first word, the sample's words, low byte first |
| 6 | CLEAR | 'C' 'L' 'R' '5' | an empty library |
| 13 | LOAD | none, or 1 | 1: load after "held", or what failed again |

Slot states: 0 empty, 1 waiting, 2 loading, 3 loaded, 4 its sum was wrong, 5 not in the library, 6 no room in the sound memory.
Test builds only: 8 X, 10 CFPEEK, 11 CARD, 14 PROF as in version 8.

A change is taken at once and saved in the background (flag 0x04). WRITE's piece as in version 8: 6,144 words, asked again until flag 0x02 clears.

## 8. From 0.6 and back

- **First start:** 0.6's catalog is read; its samples become library entries **where they lie**, in a folder FROM 0.6; the active project gets them in the same slots. The
  superblock is written last, so a power cut before it starts the takeover again.
- **Back on 0.6:** its catalog and data were never written, so it finds its library. Projects saved by 0.6.1 play 0.6's slots there.
- **Then forward again:** the catalog's sequence number shows whether 0.6 changed it. If so it is taken over again: what is the same stays, what is gone is taken out.

## 9. What 0.7 has to know

MULTI: an entry of kind 2 with its own header in its data, records 1024 to 1151 of the list for its slots, the same PUT, WRITE and END. 0.6.1 refuses to take one in
(PUT of kind 2, a slot above 1023), but keeps what a later firmware left: its sectors, its place in LIB, the records in a project. STRETCH: `beats` in the entry;
the directory is indexed by n and has four words an entry. MS01's and TT01's stores (catalog 'DWS4', message version 9) move onto this one.

**New kinds (from sample-store 1.2 on, DW08):** a firmware may give an entry any kind from 3 up. The entry keeps this layout (sector and frames say which sectors are its own; frames in 16-bit words, 4 to 0x7fffff00;
the checksum; birth counts on), its data begins on a unit in the new area, never in 0.6's, and ends before the card does. **No two entries share a unit**, whatever their kinds: of two that do, the store keeps the one with the higher birth.
Numbers stay within 1 to 16,255 and a folder's `used` is 1: anything else counts as unused. An entry whose folder is missing or damaged, and a folder whose parent is, go to the top and are saved so. An older firmware from 1.2 on keeps such an entry byte for byte, its data, its extra sector and its folder, lists it in LIB, and lets the user move, rename and remove it; no slot takes it and
nothing plays it. sample-store 1.1 (SM12, never published) forgot them at power-on.

## 10. Built (25 December 2026)

| part | where |
|---|---|
| the store: library, journal, slots, loader, messages | `sample-store-dn2` 1.1 in the fork: `store.c`, `store.h`, `hooks.s`; 17 sites, each checked against Elektron's bytes |
| the page on the Digitone: slot list with banks, +Drive browser, listening | `sample-machine-dn2` 1.1: `page.c` |
| the sound processor: a directory of 1,024 entries, voices that fade when their entry goes | recipe RC7A = RC6A with `SMP_DIR1K`; place C holds 6,142 of 8,192 B (164 more than RC6A) |
| the web page | `tools/patcher/web/drive.*`, `drivelib.js`; `drivestage.mjs` puts it beside 0.6's for a test |
| the builds | `scripts/sme_build.py`: SME (public), SMET (with the test messages), SMEU (1 MB of sample memory, for the tests). SM12 in `scripts/pack_build.py` = DW7T with SMET and RC7A |

**On the Digitone:** turning SAMP opens the list at the track's slot. LEFT and RIGHT jump six, with FUNC a bank. YES selects, NO leaves. FUNC + NO empties the slot. FUNC + YES
opens the +Drive: YES goes into a folder, or puts a sample into the slot and selects it, RIGHT gives a sample a slot and stays, LEFT or NO goes up. The track's notes play what
the bar is on.

**Checked on the Mac**

- `scripts/sme_unit.py`, 25 cases on the store's own code (`scripts/sme_rig.py`: its loader as a task that is stopped at every wait and +Drive access, a +Drive, a sound processor): a
  power cut at each write of a long session, whole and torn, of the takeover from 0.6, of a removal with a send, and of a list's first way into a project's file; three
  random runs with several seeds, the loader stopped anywhere (slots, swaps, names, projects, samples removed and sent again, listening); 1,900 different samples in one session; reads and writes that fail; the real sound processor's image in
  sharcvm playing slots of three banks bit for bit like the engine's model, and one voice going on while 100 slots are filled.
- `scripts/sme_page.py`: the page's drawing and keys with the store behind it. `test_drivelib.mjs` (84) and `test_drive_unit.mjs` (28, the page's code against the store's).
- The real OS in digikit (`scripts/sme_hot.py`, `emu_card.py`: a +Drive of the real size): the list, the browser, presets saved, browsed and loaded, a project saved, SAVE TO PROJ, loading.
- A cold start in digikit: the build one line before the final one to the main screen and through the walks; the final file (`1943d1d4...`, where the store also waits for the sound engine) for
  80 million instructions, in step with it, and its walks on 0.6's booted machine. The quick brick check: 7 PASS, 0 FAIL.
- `verify_join.py RC7A` (11 parts) and the encoding audit; the stock machines keep their rows (`smd_rows.py`). 0.6's two files still build byte for byte.

**What the second reviewer and the tests found, all repaired before any flash:** more than 1,100 different samples in a session ran over a table; SAVE KIT and SAVE PATTERN ... TO PROJ
wiped a project's list (it was one stream with one checksum then); a failed read of 0.6's catalog emptied its part of the library; a sample removed while it loaded shifted its neighbours; a
removed sample's place could be written over before the removal was saved; a sample and its reverse counted as the same (the id is new since); the directory's copy in RAM, 16 KB now, lay
over the voices' positions, so slots C7 to C15 got garbage while notes played (the region has compile-time checks since).

**Known limits:** a pattern copied in one project and pasted in another keeps its slot numbers. A project renamed, not saved again, and then saved by 0.6 loses its list. Samples deleted from the
+Drive are missing in every project that used them; the page can only name the slots of the open one.
**[unit]** Still open: how long a project's samples take when it is loaded, whether 129 short reads are felt at SAVE TO PROJ, the takeover of 0.6's samples (the library was empty, section 11), and all that
needs the panel, a project or a power cut.

## 11. SM12 on the unit, over USB (25 December 2026) [verified]

the page's own `drivelib.js` over USB, nothing played by hand; the figures in out/device-tests/sampler/sm12/unit/unit-run.json (git-ignored).

| part | result |
|---|---|
| state | version 10, no +Drive error, 20.1 GB, DSP fault record empty before, between and after; question and answer 0.66 ms (longest of 200: 5.9) |
| `send` | four samples (24,000 frames at 48 kHz to 60 s; 44.1 and 32 kHz): READ gives them back (of the long one its first 400,000 frames), the outlines too; the directory and 24 places each read in the DSP's memory: right |
| send rate | 242 to 261 kB/s: a piece of 12 kB takes 25.4 ms over USB and 15 ms on the +Drive, one after the other |
| load rate | 4.2 MB in 1.04 s: 5.0 MB/s while loading, 170 ms to check. The first load after power-on (6.2 MB, with the DSP's reset): 3.2 s. A slot for a sample still in the pool: 66 ms |
| `slots`, `faults` | swaps, a deleted sample and the same sound sent again, refusals, wrong order of words, a repeated PUT, cancel, every 5th answer lost: as designed |
| `many` | 300 short samples 59 ms each; 254 into two banks in 4.7 s; deleted in 0.17 s |
| `play` | 16 SAMPLER voices through a send and a load: each kept its speed, no look more than 25 ms off; the DSP 63 % before, 69 % typical and 72.4 % highest while they play (project DIGIWERK, A10: not the project of DW7T's 60 %) |

**The takeover was not tried:** 0.6's list was already empty. Copy A (sequence 48) is valid with no entry, copy B (47) has 45 samples, 419 MB. One step from 45 to none is 0.6's CLEAR. The owner did it, on purpose; at DW07's
last start (21:03) nothing was loaded any more. Three of the 45 fit their sums on the +Drive. SM12 left 0.6's area as it was (both copies byte for byte).

**Played by the owner, round 1 (27 December 2026): "round 1 is fine".** [unit] The start; the page in Brave: connect, send, slots filled while a pattern plays; the SAMP list with the TRIG key; the +Drive browser with RIGHT; a sample
of bank B locked on a step; off and on. Read over USB afterwards: 7 samples, 4 slots used, 614 kB in the sound memory, no +Drive error, the DSP's fault record empty.

**Wording (the owner, 27 December):** no "take" in texts for users. YES **selects** a sample; the page **receives**, **undoes**, **needs**. The Digitone's screens never had the word, so SM12 did not change.

**Round 2 (27 December 2026): "Round 2 is fine".** [unit] Projects saved, new, loaded back and forth and copied; SAVE TO PROJ, WHOLE PATTERN; a preset and a kit in another project. Read over USB afterwards: project 9 SMPTESTING, 3 slots
used, 7 samples, no +Drive error, the DSP's fault record empty. Open: power cuts, a long run, 0.6's samples carried over.

## 12. DW08, the release candidate for 0.6.1 (27 December 2026)

`STAB['DW08']` in `scripts/pack_build.py`, sha256 `c2e13fb2dbb92e0ca749bbb7224a773b2c03ee13443c2d2178bf64feb053667a`: SM12's DSP (RC7A) and sample-machine 1.1 (the same file), sample-store **1.2** from `scripts/sme_build.py`
(SMF, public; SMFT, SMFU for the tests), boot-mark 0.5 (`scripts/bm3_build.py`, "0.6.1"). SM12 still builds byte for byte: its files stay in out/SME, out/SMET, out/BM2; 1.1's sources are in out/SMET/src.

**sample-store 1.2, all [verified] in the ColdFire emulator (`later`, `repair` in `scripts/sme_unit.py`; 27 cases):**

- Entries of a kind from 3 up are kept (section 9). 1.1 read them as unused.
- **A fault of 1.1, for ordinary samples too:** an entry whose folder is missing or damaged got folder 0 in RAM without a new checksum. The next change to one of the seven entries beside it saved it so, and the
  power-on after that dropped it. It is saved right now, and a folder whose parent is missing goes to the top as well.
- The superblock (which state of 0.6's list is in the library) is written with the last of the entries, not the first: with more than about 97 index sectors to save, a cut could leave 0.6's new samples out for good.
- At power-on each of 0.6's 64 slots has to name a sample in 0.6's area, else it is emptied: a number left there by a cut could have been given to a new sample.
- An entry's first sector has to lie on the card (a sum past 2^32 passed the check).

The first point was the task; the second came from the second reader , the third and fourth from the same reader's look at the fixes. Each has a test that fails on the code before it.

**Checked:** the public store refuses X, CFPEEK, CARD and PROF; `test_drive_unit.mjs` 28 of 28, `test_drivelib.mjs` 84 of 84, `sme_page.py`; the pack's 19 checks; quick brick check 7 PASS, 0 FAIL, 5 SKIP. A cold start in digikit from a
+Drive with a 0.6 library (`scripts/sme_boot.py`), no faults; the store itself does not start there (digikit's card reports status 7, not 0), so the first screens were walked with the store started as at power-on
(`HOT=DW08`, `scripts/dw08-first.script`, `--ssi0-hz --ips 150e6`): KICK, SNARE and FAR in FROM 0.6 and in slots 1, 3 and 64, 0.6's sectors as they were. `bm_intro` draws the model's frames with "0.6.1  DW08".

**[unit]** Open: 0.6's samples carried over on the unit. There the library exists already, so it runs the "then forward again" way of section 8: the same routine (`takeover`) as at a first start, entered from another place. Power cuts by
hand, a long run. The full brick check.

## 13. DW08 on the unit, and the loop (27 December 2026, evening)

**The owner:** "dw07-dw08 worked fine. for some reason the same pattern sounded different though and the waveform on display also looked slightly different! but it was clearly the same sample. also: it should not be possible to get to 0
length I think. single cycle should be possible for pseudo-wavetables (looping single cycle like on digitakt)."

**Carried over [unit]:** three samples sent on DW07 (21:44) are in DW08's library after its first start: 7 samples and no folder before, 10 and one folder after, no +Drive error (read over USB).

**Why the pattern sounded different: other samples, not another sound.**

- The project open on DW08 was SMPTESTING, slot 9 (the store reports the OS's own slot and name), from the first start (21:50) to 21:58. The slots' revision still had its power-on value then, so no other project had been opened and no slot changed. [unit]
- Its three slots hold 197,632 bytes, SM12's three as they were after round 2. The three samples sent on DW07 are 32,256, 80,896 and 37,888 bytes, 151,040 together. [unit]
- So on DW07 the pattern played 0.6's slots 1 to 3, on DW08 SMPTESTING's own: a project that has a list keeps it (section 4). That SMPTESTING was the project on DW07 as well is [inferred]: DW07 does not report it.
- Compared on the way, and the same in both builds: the engine's step, start and render code (RC6A, RC7A), the knobs' words, the outline's bytes and its drawing. A sample's data are checked by their sum after each load. [read]
- Nobody who comes from 0.6 meets this: they have no 0.6.1 list. Somebody who goes back to 0.6, sends samples there and returns finds them in FROM 0.6, not in the slots of a project that 0.6.1 had saved.

**Still open from part A:** a project made and saved on 0.6 (FROM06) opened on 0.6.1 with the same slots.

**The loop is too short, a fault since SM04 (0.6.0 has it).** `scripts/smp_cycles.py`, on the engine's bit-exact model [verified there, not in sharcvm]:

- `hi` is the end less two, so that a frame always has a successor; the loop then runs from `hi` to its start and is one frame short. At LEN 120 the end itself is rounded down by one frame for two thirds of all lengths. A long loop hides
  it; a single cycle plays sharp: 600 frames +6 cents, 256 +14, 168 +21, 100 +35, 64 +55, 32 +112. There is also a small step at the seam.
- LEN 0 plays nothing, by the engine's own rule (fewer than two frames); the page says so.

**The repair, in the model only:** the loop is [loop, end), its last frame runs into its first; STRT + LEN at 120 is the sample's true end; never fewer than 32 frames (0.7 ms at 48 kHz), or the whole sample if it is shorter, and STRT stops
that far before the end. Every cycle from 32 to 2,048 frames is then within 0.4 cents, forward and in reverse, at notes 48, 60 and 72, and LEN 0 sounds.

**Built the same evening (the owner: "build it then we will do the tests again"): the second DW08, `02-DW08.syx`.**

- **The engine:** recipe **RC8A** = RC7A with the cdef `SMP_CYCLE`: place C holds 6,584 of 8,192 B (442 more than RC7A). A step is 65 frames at most and a loop 32 at least, so two subtractions and a clamp are enough: no loop in the loop. RC6A and
  RC7A still build byte for byte.
- **Rounding, found while testing a row of cycles in one sample:** STRT, LEN and LOOP were rounded down to a frame. At STRT = c x 120 / n and LEN = 120 / n, 98 % of 14,808 cycles tried (n from 4 to 256, 64 to 2,048 frames each) then start or end a frame off. To
  the nearest frame none does.
- **The page:** sample-machine **1.2**: no message at LEN 0, the marks stand where the engine's 32 frames lie. sample-store 1.2 is the same file. Mods SMG (public), SMGT and SMGU (tests).
- **The web page:** files under 4,800 frames are never trimmed (a cycle that loses a frame is out of tune), and the picture of fewer than 1,024 frames is the line between them.
- **STRT + LEN past 120:** the loop ends with the sample, so a cycle there is cut short and its pitch rises. LEN is 120 by default, so STRT cannot be held back instead.
- A loop in an existing project plays one or two frames longer: the release notes say so. The copies of the engine in src/msm still have the short loop, and src/str was not looked at. STRT is read when a note starts, as on the Digitakt by its
  users' reports (Elektronauts), so a row of cycles is stepped through note by note.

**Checked [verified]:** `verify_join.py RC8A`, 12 parts, with the new `cycle` (`verify_cycle.py`: 54 single cycles, 6 rows, 60 cases of the shortest part, 84 very short samples or extreme steps, bit for bit the model; without a loop bit for bit RC7A;
instructions a block +1.0 to 1.9 % with sixteen voices); the encoding audit, no findings; `scripts/sme_unit.py` 27 of 27; `sme_page.py`; `test_drivelib.mjs` 86, `test_library.mjs` 85, `test_drive_unit.mjs` 28; the public store refuses the five test
messages; the pack's 19 checks; quick brick check 7 PASS, 0 FAIL, 5 SKIP; `dw08-first.script` draws the first DW08's screens. A cold start in digikit of its main OS (out/DW8C, with a 0.6 library on the +Drive): the main screen, no faults, the same card traffic as the first DW08. The hand-over's test sounds (`scripts/smp_cycles_tune.py`): 0.21 cents at most, notes 36 to 84.

DW08's sha256: `8fdbe594c79f2cc58a16b8f506312bd47bf548a72765993287e7c5b62269a47e`. **[unit]** Open: all of it on the unit; a project made on 0.6; power cuts; a long run.

**Not the last file of 0.6.1:** a change to the MRB reverb goes in as well (the owner to the DIGIWERK session, 27 Dec), on top of RC8A, and both go out in one file. The full brick check runs on that one, not on `02-DW08.syx`.

## 14. DW09: the sampler and the new reverb in one file (27 December 2026, night)

The owner, through the DIGIWERK session: "can you tell the sampler session to build dw09 with the reverb and latest fixes". `STAB['DW09']` in `scripts/pack_build.py`, sha256 `7868889ab8e9874a8ab72489b08205a39f9fbe3cd724b25afbe8588170abeba3`.

- **DW09 = 02-DW08 with two things changed:** the sound engine RC9A (RC8A with MRB 2, notes/MR04 section 6) and morph-names 0.2 (CHAR a switch: ROOM, HALL, SPRING). It is RV01 without the test messages (SMG for SMGT). All 24 mods were compared by their sha256. [verified]
- So the reverb's load cannot be read on DW09. RV01 has the same section 7, byte for byte, and answers.

**Checked [verified]:** RC9A rebuilds to the same section 7 (`7beb07576f65...`); `verify_join.py` 12 of 12 on it; the encoding audit, no findings; the pack's 19 checks; quick brick check 7 PASS, 0 FAIL, 5 SKIP.
The reverb: `verify_mrb2.py RC9A RC8A` 21 of 21, `mrb2check.py` 40 of 40 cases bit for bit.
A cold start in digikit from a +Drive with a 0.6 library (`scripts/sme_boot.py`): no faults. `rv01-char.script` draws RV01's eleven screens, `dw08-first.script` those of 02-DW08.

**[unit]** Open: whether the new reverb holds (October's spring stopped the DSP after a pattern stop and on OS UPGRADE) and its load; the loops and LEN 0; a project made on 0.6; power cuts; a long run. The full brick check runs when it has been played.

**Played: it does not start [unit], 27 December, 23:41.** The owner: "no sound, sequencer is not even running". Over USB: the main OS runs and has project 9 open; sample-store's task had not got past its first `wait_frames(150)` some 90 seconds after the restart, so the sound
engine sent fewer than 150 frames. Neither RC8A nor RC9A had run on the unit before; RC7A had. The owner takes it to be the reverb, which is likely [inferred: it is by far the larger change, and its loops are new code by hand]. `02-DW08.syx` (RC8A alone) tells.

**`02-DW08.syx` starts and plays [unit], the same night** (the owner: "Yes, it plays"). So RC8A runs on the unit, and DW09's fault is in what RC9A adds: MRB 2. The sampler's sitting goes on with 02-DW08.

**The likely cause, found by the DIGIWERK session:** MRB 2's nested hardware loops break a rule of the chip that the simulators do not check (13 places in RC9A, `tools/dspsplice/legal.py`; one is in the reverb's start, before any audio). RC8A has none. Not proven until a repaired build plays. From now on `legal.py NAME` belongs to the checks of
every changed sound engine, beside `audit.py`.

**Single cycles and LEN 0 on `02-DW08.syx` [unit], the same night:** the owner, asked how they sound: "In tune, all fine". Left for the sampler: a project made on 0.6, power cuts, a long run.

## 15. sample-store 1.3: multi-samples (28 December 2026)

For MULTI (notes/MSM1 section 11); in the test build MS02. What changed against the sections above, all in `vendor/elekloader/examples/sample-store-dn2/` (1.2's sources: `out/SMG/src/`):

| | 1.2 | 1.3 |
|---|---|---|
| message version (byte 0 of the state) | 10 | **11**. The page serves both; to a version 10 unit it shows no multi-samples |
| entry kinds | 1 played; others kept as they are | 1 a sample, **2 a multi-sample**: `frames` its 16-bit words, `hz` the number of its zones, `rate` 1.0, `sum` and `id` over the whole piece. 3 and up are kept as they are |
| slots, n | 1 to 1023, seven of them no slots | and **1025 to 1151**, MULTI's 127. ASSIGN and SWAP keep each kind to its own (status 7, 1); SLOTS and SLOT answer for them. The records lay in a project's file since 1.1 |
| the DSP's directory | 1,024 entries | 1,152 |
| MULT's word | | the slot in the high byte, bank 8 (bit 3); a library number with bit 7 as SAMP's. A word left from the other machine is read as a slot of one's own |
| loading | a guest first, always | section "What is loaded when" of MSM1 11: guests, slots, multi-samples to be heard; nothing of the project is moved or dropped for a guest |
| during a long load | pieces of a transfer were written | and its end, names, slots, the journal, waveforms |
| the project a list is saved under | looked at between loads | before every transaction and all through a load: the OS names a project's slot only some time after it has given us its list [verified in digikit]; until then it is saved as no project's (slot -2), and a power-on then reads the list from the project's file |

**[inferred]** 1.1 and 1.2 have that last gap as well, but small: a slot changed while a project loads came back to the look between two loads. No loss was seen on the unit.

## 16. The list with a trig held: the first move locked the old sample (29 December 2026) [verified in digikit]

In 0.6.0 and 0.7.0; mended in sample-machine 1.4 (0.7.1), for SAMPLER and MULTI.

- **What happened:** a trig held on a step without a SAMP lock, one move in the list (a click of the knob, or an arrow key). The list said "LOCKED TO THE STEP" with the bar on the next slot, but the step had a lock with the track's own sample. The second move put it right.
- **Why:** Elektron's handler of a turn, on a step without the lock, only makes it, with the value the track has (notes/SF02 section 1, "Lock set"). `smp_set` gave it one turn; now it turns a second time if the shown value is not the wanted one yet.
- **Still open:** several trigs held, some with a lock and some without. The value shown is the locked step's, so the second turn is not made, and those without get the track's sample.
- **The tests had missed it:** the stand-in for Elektron's turn in `scripts/sme_page.py` set the lock at once. It does as Elektron's now: `sme_page.py` and `mu_page.py` fail on 1.3 and pass on 1.4. In the whole OS: `CLOCK= scripts/hot_walk.sh NAME smp-lock` and `smp-lock-multi`.
