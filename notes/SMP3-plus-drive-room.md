# SMP3: room on the +Drive for a 400 MB sample pool (study, 2026-12-16)

The question: does Elektron's stock main OS 1.12 ever read, write or erase eMMC sectors at or above
0x458000 (2,224 MiB)? How large is the card as the OS sees it? Where does a 0x100000-sector area
(512 MiB) sit most safely?

Method: stock 1.12 main OS (out/FUS1/stock112.s3.bin, base 0x40000400), m68k-elf-objdump, ColdFire V4e.
A byte scan of the whole image found every reference to the driver's routines (absolute jsr/jmp, lea into
any address register, pc-relative jsr/lea/bsr, raw 32-bit words) and every reference to the eSDHC register
block (0xfc0cc004-0xfc0cc044). Each site was then read. Read-only; no build.

Grades: **[V]** = I read the instructions or bytes myself, at the address given. **[I]** = inferred, from
what is stated. Sectors are 512 bytes. All addresses are OS 1.12.

## 1. Verdict

- **In normal use, stock 1.12 writes and erases nothing at or above sector 0x458000.** The call graph down to
  the eMMC is closed: every write, every TRIM and every direct eSDHC access is listed below with its sector
  range. The highest sector any normal-use write or TRIM can reach is 0x457fff. [V, sections 3-5]
- **One write reaches 0x458000 and up: the factory service command `#RECEIVE_AUDIO`.** It writes a received
  buffer from 0x458000 upward in 64 KiB steps (0x400cd6be). It runs only in the factory test console. [V for
  the code; the reach is [I], section 5]
- **Reads above 0x458000:** only the service command `#MMCDUMP`, which reads whatever sector the command
  names (0x400ce2d8). Reads change nothing. [V]
- **The card, as the OS sees it, is 48,340,992 sectors (0x2E1A000, 23.05 GiB)** on the Kingston 32 GB part,
  once reconfigured. The capacity comes from EXT_CSD SEC_COUNT; a boot check compares it with the part
  table and complains on a mismatch. [V for code and table; that the owner's unit holds exactly this value is
  [I], section 6]
- **A 0x100000-sector area at 0x7C0000-0x8BFFFF (the base the test build already uses) is untouched by stock.**
  Nothing stock can clobber it in normal use, in FORMAT +DRIVE or in factory reset. What could: section 7.

## 2. The block driver and its guards

| address | what | bound on the sector | evidence |
|---|---|---|---|
| 0x4012c87a | read (sector, bytes, buf), CMD18, 64 KiB pieces, driver lock 0x4667bd00 | refuses sector < 0 or sector >= capacity (0x4461c6b0) | [V] 0x4012c8f0-0x4012c8fa |
| 0x4012ca60 | write (sector, bytes, buf), CMD23 (bit 31 set: reliable write, a block count, no pre-erase) then CMD25 | refuses sector < 0, sector >= capacity, and sector + blocks > capacity; 0 bytes is refused (no I/O) | [V] 0x4012cad6-0x4012cb0a, 0x4012cb0e-0x4012cb1a |
| 0x4012c792 | TRIM (sector, count): CMD35 sector, CMD36 sector+count-1, CMD38 arg 1 | **none**: no capacity check, no range check | [V] 0x4012c792-0x4012c80a |
| 0x4012bd8c | send one command (index, argument) | used only inside the driver: card init 0x4012bfb6, reconfigure 0x4012c6ac, TRIM 0x4012c7c4, write 0x4012cb1a | [V], reference scan |
| 0x4012e866 | the MmcFs guarded write | refuses sector > 0x457fff and sector x 512 + bytes > 0x8b000000; sector 0 only with a flag | [V] 0x4012e8a0-0x4012e8c4 |
| 0x4012d394 | the MmcFs read | no bound of its own | [V] |
| 0x4012d41e | the MmcFs TRIM | no bound of its own; sector 0 only with a flag | [V] 0x4012d44c-0x4012d45a |

Commands the driver sends, from its constants [V, 0x4012bc00-0x4012cc80]: CMD0, 1, 2, 3, 7, 9, 10, 16, 8
(EXT_CSD), 14/19 (bus test), 6 SWITCH (HS_TIMING 185, BUS_WIDTH 183, ERASE_GROUP_DEF 175; the reconfigure's
bytes 140, 141, 155, 156), 18, 23, 25, 35, 36, 38 (argument 1 only, TRIM). No full ERASE (CMD38 arg 0), no
SANITIZE, no secure erase.

Nothing outside the driver calls into it except the routines named in this note. A scan for every
absolute and pc-relative reference into 0x4012bc00-0x4012cc80 from outside found only: read, write and TRIM
(below), card power and init (0x400cf09a, 0x400cf0a8, the boot init), the interrupt install 0x4012c438,
EXT_CSD and CID getters, the part lookup 0x4012c3cc, the capacity check 0x4012c620, the reconfigure
0x4012c640, and 0x4012cc62/0x4012cc70 (helpers of the power-off routine). No pointer table holds the
driver's addresses. [V]

## 3. Every path that reaches the eMMC

### 3.1 Direct callers of the read 0x4012c87a (7)

| site | what it is | sectors it can pass | evidence |
|---|---|---|---|
| 0x4012d3c0 | MmcFs read (0x4012d394) | the MmcFs callers' sectors, section 4 | [V] |
| 0x400f02d8, 0x400f05ec | MmcStreamReader (read_impl and buffered read) | offset field +44 >> 9; the offset is set once by the constructor | [V] 0x400f02d0, 0x400f05e0, ctor 0x400f0396 |
| 0x400f0a2c | MmcStreamWriter's read-modify-write of a partial sector | offset field +48 >> 9 | [V] 0x400f0a1c |
| 0x400f17e2 | 32 KiB read wrapper 0x400f17ce | working state: 0x40000 / 0x48000 (callers below) | [V] |
| 0x400f20fe | boot migration of the working state | 0x48000, 4 bytes | [V] |
| 0x400ce2d8 | service `#MMCDUMP` | any sector the command names | [V] |

### 3.2 Direct callers of the write 0x4012ca60 (8)

| site | what it is | sectors it can pass | evidence |
|---|---|---|---|
| 0x4012e8ce | MmcFs guarded write 0x4012e866 | 0x000000-0x457fff (guard) | [V] |
| 0x400f077c | MmcStreamWriter write_impl | offset field +48 >> 9 | [V] 0x400f0774 |
| 0x400f0ab2 | MmcStreamWriter partial-sector write back | offset field +48 >> 9 | [V] |
| 0x400f1834 | 32 KiB write wrapper 0x400f1820 | 0x40000 / 0x48000 (callers below) | [V] |
| 0x400f2096, 0x400f20e0 | boot migration of the working state (old `COKi` copy in serial flash to the eMMC) | 0x40000 + 0 .. 0x6259 (12,890,388 bytes), then 0x40000 | [V] 0x400f209c-0x400f20e0 |
| 0x400cd68c | service console, `#RECEIVE_AUDIO` state machine | sector 0, **0 bytes**: refused by the driver, no I/O | [V] |
| 0x400cd6c4 | service `#RECEIVE_AUDIO` | 0x458000 upward, 128 sectors a step, for the received buffer's length | [V] 0x400cd6be-0x400cd704 |

### 3.3 Direct callers of the TRIM 0x4012c792 (4)

| site | what it is | sectors | evidence |
|---|---|---|---|
| 0x4012d45a | MmcFs TRIM 0x4012d41e | section 4 | [V] |
| 0x400ea612 | route layer, kind-2 slot (a DNX delete or overwrite, name [I]) | 1 sector at FileStorageInfo offset >> 9 | [V] 0x400ea5f0-0x400ea612 |
| 0x400f0e54 | SafeMmcStreamWriter: erases its first sector before writing | 1 sector at its offset >> 9 | [V] 0x400f0e3a-0x400f0e54 |
| 0x400f208a | boot migration | 1 sector at 0x40000, and at 0x48000 (0x400f211e) | [V] |

### 3.4 Code that drives the eSDHC without the driver

| site | what it is | sectors | evidence |
|---|---|---|---|
| 0x400f19b4 (its address is passed to 0x40001ce0 at 0x400f2224; a power-off handler [I] from what it does) | the power-fail save: re-inits the card with its own command sender 0x401b4326, then writes the working state | table 0x401ffb08 = {0x40000, 0x48000}, index 0x40296048 checked <= 1; 12,890,388 bytes, 64 sectors a step: up to 0x46259 or 0x4e259 | [V] 0x400f1ca0-0x400f1cf4 |
| 0x400f1892 | its raw 32 KiB write (CMD23 0x80000040, CMD25) | the sector it is given (only from 0x400f19b4) | [V] |
| 0x400f1d04-0x400f1e0e | same handler: reads 32 KiB of the other bank (CMD18), clears byte 0, writes it back | index 0x4029604c checked <= 1: 0x40000 or 0x48000 | [V] |
| 0x401b4326 | command sender used only by the power-off handler: CMD0, 1, 2, 3, 7, 6 (bytes 185, 183, 175), 16 | no data sectors | [V] 0x400f1a8a-0x400f1bc8 |

The eSDHC registers are named only in the driver (0x4012bc88-0x4012cbfc), the power-off code
(0x400f18b2-0x400f1e28) and the sender 0x401b4326-0x401b4354. No code loads the block's base 0xfc0cc000. [V]

The other storage routine at 0x401360a2 (serial NOR flash, byte addresses 0x400000/0x800000/0xc00000 from
table 0x401ffafc) is not the eMMC; it touches no eSDHC register. [V; notes/T1.4-flash-writers.md agrees]

## 4. Where the stream layer and MmcFs get their sectors

### 4.1 The stream layer

The three stream classes take (offset in bytes, length) once, in their constructors; the offset is a 32-bit
byte count, shifted right by 9 at each call, so they cannot pass 4 GiB. [V: reader ctor 0x400f0396 sets +44
offset and +40 length; writer ctor 0x400f0856 sets +48 offset; safe writer ctor 0x400f0cc8 sets +12/+16]

| who makes a stream | site | where the offset comes from | evidence |
|---|---|---|---|
| reader, project route | 0x400e9fe2 | FileStorageInfo +12 / +16 | [V] |
| reader, preset route (364-byte buffer) | 0x400ece7e | a copied FileStorageInfo | [V] call; source [I] from the 364-byte size |
| reader, kit route (10,752-byte buffer) | 0x400ee426 | a copied FileStorageInfo | [V] call; source [I] from the 10,752-byte size |
| safe writer, DNX upload | 0x400ea2e0 | FileStorageInfo +12 / +16, kind 2 | [V] |
| writer, 4-byte `DN1P` magic | 0x4002b61a, 0x4002b6f8 | the storage object's +12 (kind 3, preset) | [V] |
| writer, inside the safe writer | 0x400f0d78, 0x400f0ee2, 0x400f111a | the safe writer's own offset | [V] |

The FileStorageInfo builders (route layer, DNX paths):

| kind | builder | offset (bytes) | index bound | evidence |
|---|---|---|---|---|
| project | 0x400eb8da-0x400eb922 | (n + 10) << 24 for /projects/n, so (p + 11) << 24; length 12,890,116 | n = 1..128 (0x400eb87a `cmp #128; bcc`, n = 0 refused at 0x400eb89c) | [V] |
| preset | 0x400ed40c-0x400ed456 | ((bank << 8) + slot) << 10 + 2 MiB; length 364 | slot <= 255 (0x400ed3d0); bank from one letter | [V] slot; bank [I] from the kit parser |
| kit | 0x400ee9ba-0x400eea04 | index << 15 + 4 MiB | slot <= 127 (0x400ee97e); bank letter A..P, 0..15 (0x400edfdc-0x400edfe6) | [V] |

Highest stream offset: project 127 at 0x8a000000 + 12,890,116 bytes, below 0x8b000000 (sector 0x458000). Even
an out-of-range bank letter keeps presets below 6 MiB and kits below 70 MiB. [V for the arithmetic; the
preset bank bound [I]]

### 4.2 MmcFs (the slot store)

Sector functions, each clamps its index [V]:

| function | sector | clamp |
|---|---|---|
| 0x4012daa2 project | ((p + 11) << 24) >> 9; slot 128 = 0x50000 | p < 0 -> 0, p > 127 -> 127 (0x4012dad0-0x4012dae6) |
| 0x4012e146 preset | (i + 2048) x 2 | 0..2047 (0x4012e172-0x4012e180) |
| 0x40130b8c kit | (i << 15 + 4 MiB) >> 9 | 0..1023 (0x40130bb8-0x40130bc6) |

MmcFs read callers (0x4012d394, 10 sites) [V]: sector 0 (header, 8 bytes; 0x4012d52c), 0x800 (bitmap, 400
bytes; 0x4012d5dc), project slot headers and images (0x4012dc54, 0x4012de16, 0x4012f080), preset slots
(0x4012e1f8, 0x4012e34c), kit slots (0x40130c44, 0x40130d42), and the project part read 0x4012db0e
(0x4012db98), which adds a caller's sector offset to the project's slot. Its five callers
(0x400409d8, 0x40044458, 0x4004475e, 0x40044b26, 0x40044cb2) pass offsets built as 512 + i x 89,088 or
0xae0200 + i x 10,752 bytes, which stay inside a 16 MiB slot for i <= 127. [V for the code; i <= 127 is [I],
not traced]

MmcFs TRIM callers (0x4012d41e, 6 sites) [V]:

| site | what | sectors |
|---|---|---|
| 0x4012e72a | delete a preset | 2 at the preset's sector |
| 0x4012ec86 | delete a project | 32,768 (16 MiB) at the project's sector, slot 128 included: 0x50000-0x457fff at most |
| 0x40131146 | delete a kit | 64 at the kit's sector |
| 0x4012f6ea, 0x4012f768, 0x4012f7da (via a5) | FORMAT (0x4012f612) | below |
| 0x4012fbe2 (via d7) | factory install: 1 sector at each kit's sector | kits only |

MmcFs guarded-write callers (0x4012e866, 8 sites including the pointer at 0x4012fab2) all go through the guard,
so none can write at or above 0x458000. [V]

## 5. The large and the dangerous actions

| action | path | what it erases or writes | evidence |
|---|---|---|---|
| FORMAT +DRIVE (system menu, PlusDriveFormatMenuView) | 0x40098f62 -> 0x4012f612 | TRIM 0x58000-0x457fff (0x400000 sectors), 0x1000-0x1fff (presets), 0x2000-0x11fff (kits), 2,048 sectors a call; then header (sector 0, magic 0xBEEFBACE) and bitmap (0x800) through the guarded write | [V] 0x4012f612-0x4012f810 |
| Factory reset (startup menu) | 0x4002eb40 -> 0x4012f612, then the factory install (the routine around 0x4012fab2) | the format above, then presets (437,248 bytes) and kits (458,752 bytes) through the guarded write, 1-sector TRIMs at kit sectors | [V] the call and 0x4012fab2-0x4012fbe2; the menu names are dn2mk2's [I] |
| "ERASE SELECTED DATA" | not traced to its code | every MmcFs and route-layer delete is a per-slot TRIM (sections 3.3, 4.2) | [I] |
| Copy sounds / kits MMC->MMC | not traced | MmcFs symbols only; MmcFs writes are guarded | [I] |
| Update MMC Caches (startup menu; name [I] from dn2mk2's 1.11 address) | 0x4002ee54 -> 0x400f1f28 | 512 bytes at 0x40000 or 0x48000 (index <= 1) | [V] |
| Power-fail save | 0x400f19b4 | 0x40000-0x4e259 | [V] |
| RECONF. +DRIVE / `#MMC_RECONFIGURE` | 0x4010c1c6, 0x400ce1c0 -> 0x4012c640 | four CMD6 writes to the partition setup, only when PARTITION_SETTING_COMPLETED is not 1 (0x4012c68e-0x4012c6a0); on a configured card it only compares the size | [V] |
| `#RECEIVE_AUDIO` (factory console) | 0x400cd6b6-0x400cd704 | from 0x458000 up, the received buffer's length (0x403063d0 +12) | [V]; the length's bound is [I]: a RAM buffer on a unit with 128 MB of DDR, so under 0x40000 sectors, ending below 0x498000 |
| `#MMCDUMP` | 0x400ce2d8 | read only | [V] |

The constant 0x458000 appears once as an instruction immediate in the image (0x400cd6be); 0x8b000000 once
(0x4012e8ba, the guard). [V, byte scan; other hits sit at odd addresses in data]

No stock path walks the whole card. Nothing reads SEC_COUNT to size a format or an erase. [V]

## 6. The card's size as the OS sees it

- At card init, 0x4012c366 stores the EXT_CSD word at buffer 0x4e6f91d4 (SEC_COUNT) in 0x4461c6b0; if it is
  0, it computes a size from the CSD instead. [V]
- The capacity is used only by the read and write bounds (0x4012c8f4, 0x4012cade) and by the size check
  0x4012c580 through the getter 0x4012c49a (one caller, 0x4012c5cc). [V, reference scan]
- The size check looks up the card's CID in the part table at 0x4029fa94 (7 x 32 bytes; 1.11 had it at
  0x4029f554) and requires capacity == entry +24 if PARTITION_SETTING_COMPLETED is 0, or entry +28 if it is
  1; else -4. [V] 0x4012c580-0x4012c60c
- Kingston entries (0x4029fb34, 0x4029fb54, manufacturer 0x70): +24 = 0x3A4A000 (61,120,512), +28 =
  0x2E1A000 (48,340,992 sectors, 23.05 GiB). [V, bytes]
- At boot, 0x4002f03e prints "MMC NOT IN SLC MODE" if the partition is not completed, and 0x4002f054 prints
  "TURN UNIT OFF FOR 30s" (0x4021fb09) on -4. [V] So a unit that boots without those messages has exactly
  48,340,992 sectors. [I]
- The 4 GB parts in the same table end at 0x3B0000 or 0x3A4000 sectors (about 1,860-1,890 MiB), below the
  project area's end. So the Digitone II can only be the 32 GB part. [V bytes; [I] meaning]

0x7C0000 + 0x100000 = 0x8C0000, far below 0x2E1A000. [V, arithmetic]

## 7. Where to put 0x100000 sectors, and what could still clobber it

**Free of stock:** everything from 0x498000 (above the factory buffer's reach) to 0x2E19FFF. No normal-use,
format or factory-reset path writes or erases there. [V paths, [I] for the factory buffer's end]

**Recommended: keep 0x7C0000-0x8BFFFF**, the base the SM01 test build already uses. It is clear of the stock
store (below 0x458000), of the factory buffer (0x458000-0x5D7FFF, also the Digitakt II's cache), and of the
Digitakt II's ekFS superblock and metadata from 0x5D8000 to about 0x5EE980 (dn2mk2's reading of DT2 1.17 [I], not checked here). The
driver accepts it (32-bit sectors, capacity 0x2E1A000). The stock stream layer cannot even address sectors at
or above 0x800000 (4 GiB). [V]

What could still clobber it:

| risk | how | evidence |
|---|---|---|
| our own code | the driver's TRIM has no bounds; a wrong sector in our write or TRIM lands anywhere | [V] 0x4012c792 |
| RECONF. +DRIVE on an unconfigured card | repartitions; the user area changes size and content | [V] condition; effect [I] from JEDEC |
| other custom firmware on the same unit | dn2mk2: its +Drive library from 0x700000 to the device's end, and its ERASE MOD DATA TRIMs that range (vendor/dn2mk2-firmware/docs/memory-map.md, docs/erase-mod-data.md); upstream elekloader: a store from 0x800000 (notes/SMP1 section 3.3, [T] there) | [I], their docs |
| a future Elektron OS with sampling | a DT2-style ekFS from 0x5D8000 to the device's end would treat our area as its own | [I], dn2mk2's speculation |
| factory `#RECEIVE_AUDIO` | writes from 0x458000 up; reaches 0x7C0000 only with a buffer over 1.7 GB | [I] |

No range above 0x5D8000 avoids the last two rows; our header and check sum are what detect them.

## 8. Cross-check with dn2mk2's documents (OS 1.11; driver addresses + 0x2E0 in 1.12)

| their claim | 1.12 | result |
|---|---|---|
| read 0x4012c59a, write 0x4012c780, TRIM 0x4012c4b2 | 0x4012c87a, 0x4012ca60, 0x4012c792 | [V], same shape |
| capacity from SEC_COUNT at init (0x4012c086, variable 0x4461b6b0) | 0x4012c366, variable 0x4461c6b0 | [V] |
| 48,340,992 sectors after reconfigure; table at 0x4029f554 | table at 0x4029fa94, Kingston at 0x4029fb34 | [V] |
| format 0x4012f332 TRIMs 4,263,936 sectors: projects, presets, kits only | 0x4012f612, the same three ranges | [V] |
| guarded write refuses above 0x457fff (0x4012e5cc) | 0x4012e8ac | [V] |
| the stream layer's 32-bit byte offset caps it at 4 GiB | lsr #9 of a 32-bit field at five sites | [V] |
| only the factory `#RECEIVE_AUDIO` writes 0x458000 | 0x400cd6be | [V] |
| "no stock code reads anything above 2,224 MiB" | true for normal use; `#MMCDUMP` reads any sector | [V], with that exception |
| reconfigure is a no-op on a configured card | 0x4012c68e | [V] |

## 9. Not proven

- The `#RECEIVE_AUDIO` buffer's maximum length (0x403063d0 +12) was not traced; the bound above is from RAM
  size. [I]
- The preset route's bank parser (0x400ec9fa) was not read; the kit route's was (0..15). [I]
- The indices passed to the project part read 0x4012db0e by its five callers were not traced (reads only).
- The code behind "ERASE SELECTED DATA" and the Copy MMC->MMC actions was not traced to the TRIM and write
  sites; every TRIM and write site in the image is listed above, so these can only use them. [I]
- Whether the owner's unit is reconfigured (E1 in dn2mk2's doc) is not read from the unit; it follows from a
  clean boot. [I]
- Whether data from another firmware (dn2mk2, elekloader) sits in 0x7C0000-0x8BFFFF on the owner's unit is
  unknown; a `#MMCDUMP 007C0000` or our own header check would tell.
- The pSLC area's place (the first 3,120 MiB if ENH_START_ADDR is 0) is dn2mk2's speculation; 0x7C0000 would
  then sit in the slower TLC part. Not checked.
