<!-- SPDX-License-Identifier: GPL-2.0-or-later -->
# SMP17: Digiwerk in the part of the +Drive that dn2mk2, RIFT and Wishes share (0.7.1, 29 December 2026)

dn2mk2, RIFT and Wishes keep their samples in one library of one format. 0.6.0 and 0.7.0 put ours into the same sectors without telling them, and without looking for theirs. Marks: [V] read in the code of all three, or run
here; [I] inferred; [U] only the unit can show it. Their code is AGPL: read for the format, nothing taken.

## 1. Their library, `DN2L` [V: `csrc/sampler/lib.c` of dn2mk2 and RIFT at their main branches of 29 Dec, Wishes 36f3351: the same checks in all three]

| sectors | what |
|---|---|
| 0x700000 | the superblock: four big-endian words `DN2L`, 1, 2048, check = ~w0 ^ w1 ^ w2 ^ 0x5AA5C33C |
| 0x700001 .. 0x700100 | entries 0 to 2,047, eight a sector |
| 0x700101 .. 0x700104 | folders 0 to 63, sixteen a sector: a name, byte 31 the parent (0: at the top); 0 is INCOMING, 1 RECORDED |
| 0x700105 .. | the samples, each in whole sectors, the first free place from the start |
| 0x6F0000, 0x6F0001 .. 0x6F0700 | entries 2,048 to 16,383, made when they are needed: a header `DN2X`, 1, 16384, check ^ 0xA55AC33C, written last |
| 0x6FF800, 0x6FF808 | headers of the folders 64 to 127 and 128 to 223 (`DN2F`) |

**An entry**, 64 bytes, little-endian: +0 first sector, +4 frames, +8 rate / 48,000 as a float, +12 format (0 float, 1 16-bit mono, 2 16-bit stereo, 0x4C Wishes' lamps), +13 folder (below 128), +14 a Wishes folder past 127, +16 Adler-32 of the
frames, +20 sectors, +24 name (36), +60 check = Adler-32 of bytes 0 to 59, ^ 0x4C494245. An entry counts when its check holds, its first sector is 0x700105 or more and its folder below 128; its format is not asked. **A new sample goes round every entry that
counts, whatever its format.** Wishes places nothing in the card's last GiB (`CEIL` = sectors - 0x200000, rounded down to 0x800). The audio is 16-bit, low byte first, as ours.

## 2. What 0.7.1 does (sample-store 1.4, `shared.c`)

Our library stays what it is (notes/SMP16): our index, folders, slots, journal, numbers, the page. New is that it lives in their list:

1. **Everything of ours has an entry there**: each sample, each multi-sample, and our tables (0x5000 sectors, `DIGIWERK LIBRARY - DO NOT DELETE`). So all versions of the three that are out go round it. Format 1, in the folders `DIGIWERK` and `DIGIWERK MULTI`. A multi-sample is its
   16-bit words, as it lies: over there it is one long sample, its table a crackle at the start.
2. **Everything of theirs is taken** when we look for a place: read at power-on, a bit a unit of 16 sectors (`FBITS`), never freed by us. Ours still go to 0x8C0000 and up, and no longer into the last GiB.
3. **Their library is made** when the card has none, as they make it, so that one that comes later finds ours. "None" is a superblock that is blank or not theirs, with no entry that counts behind it (those past 2,047 too) and not their first folder, `INCOMING`.
   When every entry behind it is ours or our tables', or there is only that folder, the superblock alone is written again.
4. **A list we do not know** (`DN2L` with another version, size or a wrong check, another name that begins with `DN`, entries that count behind another head): **nothing at all is written**, neither there nor into our own tables (`cardw` refuses). What our library holds plays, nothing new is taken, a change lasts until the next power-on, and where there is no library of ours none is made.
   STATUS then gives -20 as the +Drive's last result, and the page says that switching off and on does not help, and not to send with another firmware: it may start an empty list there.
   A blank or spoiled `DN2X` header with entries behind it is less than that: a write cut short, or what an older library left (they and we blank only that header when a library is made). The library stays open; where such an entry lies that none of the first 2,048 touches counts as
   taken, and nothing is written behind that header, so there are 2,048 entries until it is there again.
5. **Our tables** lie at 0x888000, as in 0.7.0. If a sample of theirs is there: right below the card's last GiB (0x2C15000), which first fit reaches last; if that is taken too, in the first free place. They are found by an entry of their size whose first sector is our
   superblock (`DWS5`), whatever its name; without one, at 0x2C15000, then at 0x888000. Up there their sectors count as taken whether they have an entry or not.
6. **A sample of ours without an entry gets one at power-on**, all of them at once, before anything else: 0.7.0's, 0.6's, those of a new list of theirs, one that was deleted over there. Its Adler-32 is 0 until the loader has read it whole, one after another when it has nothing else to do.
   So a sample that was deleted over there comes back as long as its place has not been used. A damaged one stays, and says so, as before.
7. **Two on one place** (0.7.0 beside a large library of theirs): ours is read at once. Whole: it stays. Not whole: theirs lies there now, ours goes. If both superblocks of our tables are gone (theirs covers them, or did until it was deleted), each entry of the index still speaks for itself; what is left of the
   journal is not replayed then, it may be the older half.
8. **An entry at our sample's place, as long, under another name** (deleted over there, and theirs put there): the frames are read and their CRC compared with ours. The same: ours, renamed over there. Others, and their sum fits them or is 0: theirs, and ours goes. Neither, or not readable:
   nobody knows, so ours stays in the list, gets no entry, and its place is never freed. What came out is kept in our tables' sector 0x2C0 (`DWSN`, up to 63 pairs of our entry's CRC and their entry's check), so it is read once. Under the same name it is taken for ours without a look.

**The order, for power cuts.** Their index is not in our journal: that is replayed at every power-on, and would undo what another firmware did since. Each change there is one sector, written from the copy in RAM that was read at this power-on.
Adding: our entry first, saved, then theirs; cut in between: entered at the next start. Removing: theirs first, then ours, and the place is used again only after both; cut in between: it is still there.

**Room:** 18,979,225,600 bytes (the page: "19.0 GB"), 0.7.0 had 20,052,967,424: the card's last GiB is left free. Theirs count as used, so the page works as it is (`test_drive_unit.mjs` on this store, 37 of 37). For 0.7.1 it also says "with other firmwares' samples" when more is in use than our own
sounds take (`driveBytes` in drivelib.js, `others` in drive.js), and that they stay when our library is emptied. Not with samples from 0.6 in the library: those lie outside the counted room, so the line may be missing then.

**Not in 0.7.1:** their samples in our lists (their folders, stereo, their longer names), our folders over there. Projects: a project belongs to the firmware it was made with, as before.

**Going back to 0.7.0 or 0.6.0:** they do not know the list and may write over samples of the others again. 0.7.0 reads our library as before, unless the tables had to move.

**Limits.** When the header of their second part was lost and comes back later, one sample of ours can have two entries; its place then stays taken after a REMOVE. Nothing is lost. Two entries on one place stay possible where 0.7.0 and theirs already had collided. 0.6's own list (0x7C0000, 88 sectors) has no entry: a short sample of theirs may lie on it; from 1.4 on an older copy of it is never taken for a newer one.

## 3. Checks [V]

- `scripts/shared_unit.py`: 17 cases. The mod's real code in the emulator and, between its power-ons, a model of the other firmware written from section 1 alone. Among them a power cut at every write, whole and torn, of a first start, a session, an upgrade and a move of the tables; the +Drive refusing reads and
  writes at every place; two firmwares by turns at random; every write of ours checked against everything of theirs.
- `scripts/sme_unit.py` (27) and `scripts/mu_unit.py` (19) on the same build.
- **RAM:** their entries at 0x47400000 (1 MB), folders 0x47500000, our numbers' entries 0x47501000, `FBITS` 0x47510000 to 0x4755AB44.
- **The second review** (one reviewer, with the rig) found nine things, and in the corrections three more (a covering sample that is deleted before our first start; our tables up there without an entry counted as free; writes into our tables beside an unknown list). In a third look the repairs held; left was one harmless case (0.6 changes its own list beside an unknown one: our library did not come up), mended too. Known and left: a rename cut between our save and their entry keeps the old name over there. Two would have cost samples: a flag "was in their list" that dropped all of ours after a new list of theirs and a power cut (the flag is gone: rule 6), and tables whose head was covered being made anew over the samples (rule 7). Each is a case of
  `shared_unit.py` now (`covered`, `away`, `strange`).
- GCC made `FF1` out of a shift loop in `l_work`: an instruction digikit does not have. Written bit by bit.
- **A FAIL that was the emulator's** (`mu_unit.py listen`): digikit's Unicorn loses the flags of a bit test that is the last instruction before the last 32 bytes of a 4 KB page, when it runs under an instruction limit, as the rig's slices do; the branch behind it goes wrong. The chip has no such thing.
  `scripts/emu_flags_check.py BUILD` names such places.
- **Played on a Digitone II** on 29 Dec 2026 (DW71). **Open:** the same card in Wishes, dn2mk2 or RIFT on a real unit.

