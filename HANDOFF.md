# Digitone II OS 1.12 firmware notes

> **Start with `ROADMAP.md`** (goals, tasks, who is doing what), then `FIRMWARE.md` (the firmware archive) and
> `VENDOR.md` (the upstream clones). This file is a chronological log: **later sections supersede earlier ones**.
> The "Next actions" under START HERE are out of date; the newest entries are at the bottom. Reports for each task
> are in `notes/`, bulky data in `out/` (ignored by git), tools in `tools/` and `scripts/`.
> **Moved 2026-10-05:** the project folder was renamed from `El-Fw` to `Elektron-CFW` (older notes
> say El-Fw). pi and opencode no longer work on it.

Working from `elektron-firmware/Digitone_II_OS1_12.syx` (moved there from the project root on 2026-10-05; older notes still say `Digitone_II_OS1_12.syx`), unpacked with `ele3_unpack.py` into `ele3_out/`.
Goal: find bugs/issues that hinder live performance, for personal use on this self-owned
device. Each finding below is marked **verified** (reproduced/computed and checked against
the real file) or **inferred** (reasoned from code shape, not independently confirmed).

## Ultimate project goal

To create a platform to build new instruments, effects and machines for the user’s Digitone II. The platform could take any form, but it should likely involve AI-assisted coding. Some long term feature ideas, any can be picked as a starting point to verify that the project is viable : 

**SCOPE REVISED 2026-10-08 (see "Scope revision" section below).** Original long-term
feature ideas, any can be picked as a starting point to verify that the project is viable :
- A CPU monitor
- New reverb machines (swappable - only 1 loaded at a time)
- New delay machines (swappable, same)
- New chorus/3rd fx slot machines  (swappable, same) (think flanger, spectral fx, etc) 
## Project state / handoff (as of 2026-10-05; scope revised 2026-10-08)

A resuming session should read this section first.

**Tooling already set up** (don't redo from scratch):
- `ele3_unpack.py` → `ele3_out/` (image.bin, per-section `.bin`/`.unpacked.bin`, manifest.json).
  Fully reproducible; every per-section byte-sum and NRV2B decompression verifies.
- Homebrew: `ghidra` 12.1.4 (`/opt/homebrew/opt/ghidra/libexec`), `m68k-elf-binutils`
  (ColdFire via `m68k-elf-objdump -m m68k:cfv4e`), `openjdk@21`.
- PyGhidra driver: `scripts/gh.py` (preserved) — a generic helper: `open_project()`,
  `import_raw(base,…)`, `seed_functions()`, `analyze()`, `decompile_all()`. It hardcodes the
  persistent project dir and the Homebrew Ghidra/JDK paths, so it runs as-is once a venv
  exists. The venv itself was session-temp and is gone — recreate: `python3 -m venv venv &&
  venv/bin/pip install jpype1 pyghidra`, then `venv/bin/python scripts/gh.py`-style scripts.
- The Ghidra *project* persists: `ghidra/` → project `dn2`,
  programs `upgrader` (@0x80000400) and `main_os` (@0x40000400), both imported + analyzed.
- `analysis/` holds the Task 2 outputs (`class_hierarchy.md`, `rtti_classes.json`).

**Done:** Task 1 (framing + both checksums verified against the real file, gating control
flow mapped), Task 2 (full RTTI hierarchy rebuilt + demangled, 858 classes, 100% demangle),
Task 3 *identification* (SHARC section = ADSP-2156x / SHARC+ running FreeRTOS; chip-role
question answered). Details in the per-task sections below.

**Open — legitimate next steps:**
- Task 3 disassembly proper: still need an **ADSP-2156x (SHARC+)** SLEIGH/disassembler — the
  only public Ghidra SHARC module is ADSP-214xx (wrong core). Not yet searched for one.
- Section **type 8** (i.MX RT-style, 159,948 B unpacked) was never examined past the
  unpacker's heuristic ID. Untouched.
- Type-5 build-timestamp encoding is still just string inference.

## Format (verified)

Confirmed by running `ele3_unpack.py` end to end — all per-section byte-sums and NRV2B
decompressions check out (`bytesum_ok: true`, `consumed_all: true` for every packed section).

- SysEx: Elektron ID (`00 20 3C`), device `0x15`. 18,674 data blocks (`7E`), block numbers
  242–18915 contiguous, framed by `7F 01`/`7F 02` begin/end markers.
- Image `image.bin`: `ELE3` magic, id `40062`, version `1.12`, built `260930 10:59:50`
  (type-5 section, plain text, not yet confirmed as a real timestamp encoding vs. just
  `YYMMDD HH:MM:SS` text — **inferred** format, string value itself is verified).
- Sections:
  | type | load addr | packed len | unpacked len | content |
  |---|---|---|---|---|
  | 5 | — | 15 | — | build timestamp string |
  | 2 | 0x02010000 | 16,176 | 30,302 | bootstrap upgrader (68k/ColdFire) |
  | 3 | 0x40000400 | 1,131,348 | 3,196,288 | main OS (68k/ColdFire, RTTI intact) |
  | 4 | 0x80000400 | 32,776 (raw) | — | uncompressed loader, holds NRV2B decompressor |
  | 7 | — | 602,076 | 836,956 | Analog Devices SHARC boot stream (**inferred** ID) |
  | 8 | — | 103,416 | 159,948 | i.MX RT-style image, IVT at offset 0x1000 (**inferred** ID) |
  | tail | — | 40 bytes after last section | — | `00×8 + 32-byte blob` (see below) |

## Task 1 — CRC CHECK / VERSION CHECK / block checksum (verified formulas; see note on scope below)

All reverse-engineered from `ele3_out/01_type2.unpacked.bin`, the bootstrap upgrader, loaded
at `0x80000400` (not `0x02010000` as the section header load-address field says — the string
table and absolute JSR targets only line up self-consistently at `0x80000400`; **verified**
by cross-matching 10 known UI strings against pointer references, all resolving to one
consistent base). Disassembled with `m68k-elf-objdump -m m68k:cfv4e`, decompiled with Ghidra
12.1.4 headless (PyGhidra) using `68000:BE:32:Coldfire`.

### Per-SysEx-block extra byte — verified
```
K = 0x10                      # from the "7F 01 10 ..." BEGIN marker, byte 3
extra = (K + sum((block[i] ^ (K+i)) for i in range(0x77))) & 0x7F
```
Matches the trailing byte of all 18,674 data blocks exactly. Found by decompiling
`FUN_800036f6` in the upgrader (the SysEx receive handler) — not purely inferred.

### Whole-image checksum (header field, `0x07a3d265` for this build) — verified
```
checksum = sum((i+1) ^ word[i] for i, word in enumerate(image_as_u32be)) & 0xFFFFFFFF
```
Computed directly over `image.bin` (471,504 big-endian 32-bit words, image length divides
evenly by 4) and matches the stored header value exactly. Source: `FUN_80003c9c` in the
upgrader, which recomputes this over the received image and compares to the stored value
before proceeding.

### Control flow / gating — verified from decompilation
`FUN_80003c9c`: recomputes the rolling checksum above; if it doesn't match the stored value,
falls into a loop that calls a 32-byte-tail check (`FUN_80005e3a`) and, on failure, calls
`FUN_80003bfc` (prints `UPGRADE ABORTED` / `PLEASE REBOOT`, then an unconditional infinite
loop — no auto-recovery, needs a power cycle / reflash attempt). Only when the tail check
succeeds does it fall through to `UPGRADING... / DO NOT TURN OFF` and commit the image to
flash. So **both** the rolling checksum and the 32-byte tail must validate before a received
image is ever written.

### 32-byte tail — inferred (algorithm family only, intentionally not fully extracted)
The tail-check routine (`FUN_80005e3a` → `FUN_80005c5c` → `FUN_80005bfc`/`FUN_8000595e`) has
the structural shape of an HMAC-style construction over a SHA-256-shaped compression function
(inner/outer `0x36`/`0x5c` pad bytes, standard SHA-2 round constants and working-variable
rotations), with key material sourced from constants embedded in this same upgrader binary
rather than anything device-unique or server-held.


## Task 2 — main OS RTTI / class hierarchy (verified)

`02_type3.unpacked.bin`, loads at `0x40000400`, ColdFire, 3,196,288 bytes. Imported and
auto-analyzed in headless Ghidra 12.1.4 (10,390 functions found) via PyGhidra — used mainly
to confirm there's no live code calling `dynamic_cast`/`typeid` anywhere (every reference to
the RTTI support structures is a data reference, i.e. this firmware has RTTI metadata from
compiling with it enabled, but doesn't exercise it at runtime itself).

The class hierarchy itself was reconstructed by direct byte-level Itanium-ABI RTTI parsing
(script in `analysis/`, not checked in — results are in `analysis/rtti_classes.json` and
`analysis/class_hierarchy.md`). Method:
1. Found the 3 special support-class mangled names (`N10__cxxabiv117__class_type_infoE` etc.)
   exactly once each — gives the 3 reference typeinfo struct addresses.
2. **Note on the vtable-identity approach (the textbook technique) — didn't work here and I
   stopped relying on it**: normally you classify a typeinfo struct's shape (0/1/N bases) by
   which of the 3 support vtables its first word points to. Here, `class_type_info`'s and
   `si_class_type_info`'s own typeinfo structs resolve to the *same* vtable address — they
   appear to be identically folded by the linker (plausible on a `-fno-exceptions` embedded
   build, where their virtual methods are likely trivial/unreachable stubs and thus byte-
   identical). That removes the one signal the standard technique depends on, and there's no
   live `dynamic_cast` code to use as a tiebreaker (see above). I didn't try to force a
   classification out of this.
3. Used structural self-consistency instead, independent of vtable-constant identity: a
   candidate struct is accepted as having a base only if the pointer at its own `+8` offset
   itself resolves to *another* well-formed candidate struct (valid name pointer at its `+4`).
   vmi-shaped structs (flags/base-count/base-list at a fixed layout) were validated the same
   way, keyed off `vmi_class_type_info`'s own vtable value, which *is* distinct.
4. Every resolved name was run through `c++filt`: **100% (858/858) demangled as valid Itanium
   C++ names** — mangled-name grammar is specific enough that this is a strong correctness
   check on the whole method, not just on individual entries. All 433 app-level base pointers
   resolved with no dangling references.

Results: 858 classes with RTTI (730 single-base, 128 multi/virtual-base), 433 of them
application-level (the rest are libstdc++/`__gnu_cxx` internals, mostly `shared_ptr`
machinery). Clear, coherent architecture, e.g.:
- `View` / `Observer` / `LedHandler` / `Timer` / `GlobalInstances` as the common UI mixins;
  dozens of `*MenuView`/`*Window` classes building on them.
- `Value<T>` / `ValueWithMirror<T,Storage>` / `ArrayValueWithMirror<T,Storage,N>` — a
  parameter data-binding layer over versioned storage structs (`Digitone::patternStorage_v1_t`
  … `v11`, `Digisharc::kitStorage_v1_t`…`v4`, `BOB::bobConfigStorage_v0_t`, etc. — i.e. the OS's
  on-disk pattern/kit formats have been revised at least 11 times).
- `ClipboardData` base under ~15 `*Copy` classes — copy/paste for patterns, kits, FX setups,
  chord slots, etc.
- `StaticSingleton<T>` / `DynamicSingleton<T>` CRTP singletons (`Brain`, `LedManager`,
  `MidiAsyncWorker`, `Clipboard`, `MainScreenView`, …).
- `StreamReader`/`StreamWriter` with `Lz4StreamCompressor`/`Lz4StreamDecompressor` — so LZ4 is
  used for some on-device data path, separate from the NRV2B used for OS update compression.
- An `elektron::MidiRpc*Request`/`*Response` namespace (126 classes) — a full file-system RPC
  protocol over MIDI SysEx (enumerate/open/read/write/rename/move/swap/delete files and dirs,
  device-UID query, tag setting, partial reads/writes). This is almost certainly the protocol
  a companion desktop app uses to browse/manage patterns, kits and samples over USB-MIDI.

Full list with resolved base classes: `analysis/class_hierarchy.md`. Raw structured data
(addresses, mangled + demangled names, resolved bases): `analysis/rtti_classes.json`.

## Task 3 — SHARC boot stream

### Chip identification — now verified (was inferred)
`04_type7.unpacked.bin` (836,956 bytes) contains literal embedded path strings, not just the
earlier byte-level heuristic:
- `..\..\..\..\lib\freertos-sharc\portable\CCES\SHARC_215xx\port.c` (+ `event_groups.c`,
  `queue.c`, `stream_buffer.c`, `tasks.c`, `timers.c`, `heap_4.c` — the rest of a FreeRTOS port)
- `C:\temp\win32\kit\SHARC\lib\src\services\Source\{gpio\adi_gpio.c, pcg\adi_pcg_v1.c,
  spu\adi_spu_v2.c}` — Analog Devices' own CCES services library asserts.

This confirms it's a genuine ADI SHARC image, running FreeRTOS (a scheduled, task-based RTOS,
not just a flat DSP algorithm blob) — **and** pins down the exact sub-family: **ADSP-2156x
("SHARC+"), not the older ADSP-214xx family**. That resolves why the one public Ghidra SHARC
extension I found/tried (see below) couldn't parse this boot stream: it targets ADSP-214xx
specifically, a different, incompatible core generation, not a bug in that tool.

Also now verified, answering the original "which chip runs the synth engines" open question:
the main OS (ColdFire) contains `../../../firmware/digisharc/cf/intro/intro_dither.cpp` — the
"Digisharc" codebase (the same namespace seen throughout the RTTI class hierarchy: the
`Digisharc::` storage/parameter types from task 2) has a ColdFire (`cf`) build target, but only
for what looks like a small "intro" dither utility, alongside a separate `lib/shared/sm/fade.c`
shared DSP-utility path. Given the SHARC+ chip is a dedicated FreeRTOS coprocessor while this
is the only piece of "Digisharc" found compiled for ColdFire, the working read is: **SHARC+
is the dedicated audio/synth-engine DSP core; ColdFire is UI/sequencer/control, with a few
small shared DSP utility routines (dither, fade) also built for it** — not independently
confirmed which exact routines run where beyond that, so treat the division of labor as
inferred, the chip identity and codebase name as verified.

### Disassembler search
Tried `roblg/ghidra-sharc` (github.com/roblg/ghidra-sharc, v0.0.6) — a Ghidra processor
extension with SLEIGH for ADSP-214xx SHARC (ISA+VISA) plus an `.ldr` boot-stream loader.
Installed cleanly into Ghidra 12.1.4. Result:
- Its boot-stream loader correctly rejects our file (`findSupportedLoadSpecs` returns no
  match) — confirmed by reimplementing its exact tag/count/address block-walk logic in Python
  and brute-forcing every offset/endianness: nothing reaches end-of-buffer, the handful of
  partial "matches" are just zero-padding runs coincidentally satisfying the loosest tags. So
  this isn't the ADSP-214xx `.ldr` block format, consistent with the 2156x finding above.
  MULTI_PROC streams aren't supported, and it's not a stream the loader confirmed as this at
  all. (The field layout is sane and worth keeping in mind in general: 3×little-endian-u32
  header `[tag][count][address]`, tag ≤10 or `0x2000`=zlib-compressed — see
  `SharcLdrLoader.java` in the extension's source if revisiting this format question for a
  214xx-family target.)
- Raw-binary import forcing its `SHARC:BE:32:214xx` language hits what looks like an
  extension/environment bug unrelated to our data (fails identically, same internal
  `EOFException`, for every file ≳16KB regardless of content — even disjoint prefixes of our
  real file and synthetic padding fail the same way at the same spot) — not pursued further
  since it's the wrong sub-family for this chip anyway.

**Next step, if/when resumed**: need a disassembler/SLEIGH spec for **ADSP-2156x (SHARC+)**
specifically, not 214xx — haven't yet looked for one. Mapping the boot stream into memory also
needs the SHARC+ boot-stream format (likely similar tag/count/address shape per the VisualDSP++
manual family, but not assumed without checking — 2156x is a newer core and CCES-era tooling,
so the on-wire format may differ from the 214xx one above).

---

# Session log — 2026-10-08: viability assessment, tooling breakthrough, scope revision

## Viability verdict

Original goal ("platform to build new instruments/effects/machines") assessed as a
multi-year moonshot. **Revised goal is viable** — see Scope revision.

## Breakthrough: SHARC+ toolchain now exists (NEW — closes Task 3's stated blocker)

`js216/selache` — https://github.com/js216/selache — open-source SHARC+ toolchain, targets
**ADSP-21569** (= the Digitone II's ADSP-2156x family). GPLv3 tools, MIT runtime lib.
- `selinstr` — SHARC+ instruction **encoder/disassembler + VISA decompression**
- `selload` — generates 2156x **boot stream (LDR)** from ELF (=> the LDR format we need is
  implemented in open source; read its source to write a parser)
- `selcc` / `selas` / `seld` — working **C99 compiler, assembler, linker** for the target
- `seldump`, `selmem`, `selpatch`, `selsyms` — inspection/patching utilities

This retires the handoff's #1 open blocker ("need an ADSP-2156x disassembler; none found").
Note: VISA compression is very likely why the roblg/ghidra-sharc ADSP-214xx SLEIGH failed
to parse our stream. There is still **no Ghidra SLEIGH/decompiler for SHARC+** — selinstr
gives disassembly only, so SHARC RE is assembly-level.

## Scope revision (user-directed)

Goal narrowed from "invent new instruments" to:
1. **Swap delay / reverb / chorus** implementations (SHARC+ DSP side)
2. **MIDI machine (track slot) mods** (ColdFire side):
   - send the DN2 arpeggiator out over MIDI
   - >4 note polyphony

### Why this reframing is structurally better (verified by string analysis of `02_type3.unpacked.bin`)

The features split across TWO independent domains, and only one is hard:

| Feature | Domain | Difficulty |
|---|---|---|
| MIDI-track polyphony >4 | **ColdFire** (`SMVoiceStates`, `patternNotePool_t`) | Easy — pool/voice-sizing constant |
| Arp → MIDI out | **ColdFire** (`ArpSetupMenuView`, `ArpPatternCopy`, "Arpeggiator ON/OFF") | Moderate — routing/gate change |
| Delay/reverb/chorus swap | **SHARC+ DSP** | Hard — separate RE domain |

**Key finding: the arpeggiator is ColdFire code, not SHARC.** Both MIDI-machine asks are
therefore pure ColdFire work, in a binary we already decompile cleanly. The SHARC domain is
needed ONLY for the three FX swaps, and is fully independent of the MIDI work.
=> A large part of the revised goal needs no SHARC RE at all.

### Verified strings/classes supporting this (from `02_type3.unpacked.bin`)
- `13SMVoiceStates`, `StaticSingletonI13SMVoiceStatesE`, `8NotePool`, `Digisharc::patternNotePool_t`
  / `patternNotePoolStorage_v0_t` — the voice/note pool; the >4 limit is very likely a pool-size
  or voice-array dimension here. **NOT YET located — next step.**
- `16ArpSetupMenuView`, `14ArpPatternCopy`, `ARP`, `Arpeggiator ON/OFF`, `CLEAR/COPY/PASTE ARP`
  — arp logic lives on ColdFire.
- `MidiEvent` / `ViewController::handleMidiEvent`, `MidiAsyncWorker`, `MidiRpcDispatcher` — MIDI I/O.
- `N/A FOR MIDI TRACKS`, `NO MIDI PRESETS IN POOL` — MIDI tracks are already a special-cased path;
  the arp may be **gated off for MIDI tracks by an explicit check** (to be confirmed in Ghidra).

## Revised milestone order (each ends in a working, flashed device)

1. **Resign/flash pipeline** (prereq) + **verify recovery path** from upgrader commit logic.
2. **MIDI polyphony bump** — one-constant ColdFire patch; proves the whole edit→flash loop
   with minimal blast radius. *Start here.*
3. **Arp → MIDI out** — ColdFire only; trace the MIDI-track gate; likely small-to-medium patch.
4. **FX swap: chorus** (simplest DSP) — first SHARC excursion: compile with `selcc`, splice,
   verify audio.
5. **FX swap: delay, reverb** — repeat once the splice pattern is proven.

Steps 1–3 are entirely ColdFire (the well-mapped half). Steps 4–5 are the real SHARC project,
segregated so failure can't endanger the MIDI work.

## SHARC image recon (this session, `04_type7.unpacked.bin`)

- Assert strings: **only 3**, all from ADI's service library (`adi_gpio.c:226`,
  `adi_pcg.c:178`, `adi_spu.c:147`). Format: `ASSERT [expr] fails at "file":line`.
  => **No function-name symbol map recoverable from asserts.** (Checked; it's absent.)
- FreeRTOS task-name string: **`"Audio Task"`** present => the audio thread is findable by
  xref to this string (name passed to `xTaskCreate`). This is the primary entry point into the
  audio path.
- No `digisharc`/`engine`/`voice` strings in the SHARC image (unlike the ColdFire side) =>
  the DSP code is compiled without its own assert/name footprint; expect stripped, asm-only RE.

## Concrete plan to RE the SHARC+ audio path (answer to "what's the plan for the 800KB")

Goal is NOT full comprehension — it's locating 3 effect entry points + their parameter
structs, then splicing replacements. Stages:

1. **Tooling + container** — build selache; read `selload` source for the 2156x LDR grammar;
   write a Python parser to turn `04_type7.unpacked.bin` into a memory image + segment map.
   (The 214xx loader's `[tag][count][addr]` logic does NOT match — already brute-forced.)
2. **Map to memory, find entry** — VISA-decompress (selinstr), disassemble at load addresses;
   locate reset/boot entry (boot kernel or first task).
3. **Thread map via FreeRTOS** — xref the `"Audio Task"` string -> `xTaskCreate` call ->
   **audio task function pointer** = entry into the audio path. Neighbors give the rest.
4. **Peripheral + callback map** — ADI asserts name SPU (DMA) / PCG (clock) / GPIO. Find the
   SPU service/ISR callback that owns buffer transfer => the render callback that drives the
   graph.
5. **Find the 3 effects** — follow the render callback into the mix/FX chain; identify
   delay/reverb/chorus by structure (FIR/comb tables, delay-line state in .rodata/.bss) and
   by param-struct layout. **Leverage:** the ColdFire side documents the FX parameter IDs
   (readable in Ghidra today) => use it as the spec for the SHARC-side struct layout.
6. **Splice** — write replacement in C, `selcc`+`seld` => .dxe, inspect w/ `seldump`; place by
   overwrite (must fit) or a jump stub; patch call site(s) + init fn + param scaling.
7. **Validate incrementally** — first a no-op/passthrough swap (audio still works), then real.

## Notes / caveats
- Custom FX DSP via selcc is allowed (GPLv3 tools, MIT runtime => distributable binaries OK).
- Verify the flash recovery path before first flash (SEPARATE from any legal question — this is
  pure engineering risk management).

---

# Session log — 2026-10-08 (2nd entry): **octabam found — viability is settled**

## `sambanks/octabam` — community firmware remixer for the Elektron Octatrack

https://github.com/sambanks/octabam — MIT. This is the precedent that answers "is this
viable": **yes, proven, on the same vendor's hardware.** ~50 modules, most verified on
hardware by multiple authors. Read its docs; they are a complete RE of a sibling Elektron
device and the methodology transfers almost wholesale.

### Why it transfers (same vendor, same CPU family)

| | Octatrack (octabam) | Digitone II (this project) |
|---|---|---|
| Main CPU | ColdFire **MCF5445AVR266**, 68k big-endian, 266 MHz | ColdFire, 68k big-endian, OS loaded at **`0x40000400`** — same map convention |
| DSP | 2x Freescale **DSP5636x** (DSP56721) | 1x ADI **SHARC+ ADSP-21569** (FreeRTOS) |
| Storage/UI | ColdFire + microkernel, producer/consumer buffers | same Elektron patterns |
| OS signature | **none** ("No cryptographic signature in any layer") | **32-byte HMAC-style tail** — the one gap octabam didn't have |

DN2 CPU model string not found in the binary (no `MCF*` strings) — **unverified whether
DN2 is also MCF5445x. High value to confirm**: if it is, octabam's ColdFire addresses,
hook points and even its m68k patch source apply nearly directly.

### What octabam already built (i.e. the effects we wanted, done)

- **DELAY SERVER** — CLEAN / pitched granular GRAIN / REVERSE + tape wow
- **REVERB SERVER** — 8-line FDN, ROOM/PLATE/BIG, shimmer, gate, mid/side width
- CHARACTER, SPECTRUM, MODULATION, TAPE ECHO, EUCLID, SIDECHAIN_COMPRESSOR,
  **WAVE (4-voice wavetable synth)**, TRANSIENT, TESTGEN
- **CF METER / WAVE LOAD** — a *frame-interrupt / CPU-load meter*: frame-interrupt
  duration, idle time, per-frame voice-engine cost in us. => our "CPU monitor" idea,
  already solved in shape.
- MIDI: SCENES, CC MAP, CC FEEDBACK, USB MIDI, USB AUDIO IN/OUT (4-24ch).

Their DSP is written in **DSP56300 asm**, placed as "modules" into payload slots by a
hand-written assembler/linker. For DN2 we get a **better** toolchain: `selcc`/`seld`
(C99 -> SHARC+). The *algorithms* (FDN reverb, granular delay) port; the *asm* does not
(DSP5636x != SHARC+).

### Their DSP RE — the template for our SHARC work

`docs/firmware/DSP.md` fully reverse-engineers the Octatrack DSP payload: 24-bit LE words,
records of `{space P/X/Y, load address, count}` (98 modules in payload A, 91 in B),
giving a **load map with per-module address + size**. Code lands in unused payload
slots; a ledger refuses two modules claiming one address/hook/id/buffer.

=> This is exactly our SHARC Stage 4-6, already done for a sibling DSP. Our SHARC boot
stream (836KB, FreeRTOS, ADSP-2156x) is harder (boot-stream container + RTOS, not a flat
payload), but the *method* is proven and `selload` gives us the container grammar.

### Verification without hardware — adopt this

- **Unicorn** emulation of the ColdFire to run test gates (no unit needed)
- offline **DSP render host** comparing output against a float reference, bit-identical
  gates; "predict the arithmetic, assert to the LSB"
- a "ColdFire port" that runs the OS image against emulated cores and lands every byte
- every module carries a README with Knobs / Measured / On the unit / Open / Gates

### Module shape (directly matches our ColdFire MIDI work)

```
modules/<name>/manifest.py   declaration (knobs, ids, ModeViews)
            <engine>.asm    DSP56300 source, if it has any
            <patch>.s       m68k source, if it patches the ColdFire
```
A **ColdFire module** "changes what the firmware does (parts, kits, menus, MIDI, bug
fixes) and touches no audio" — that is precisely the shape of our arp->MIDI and
MIDI-polyphony work. They wire hooks "by symbol" and refuse collisions by name.

### Revised conclusion

ColdFire half: **routine** (octabam is the working template; MIDI features are m68k
patches). SHARC half: **real but now templated work** — no longer open-ended RE.
The only genuine gap vs octabam is the DN2 signature (resign pipeline). See milestone
list above; ordering is unchanged, confidence is much higher.

---

# START HERE — cold-start orientation (written for the next session/agent)

Read top-to-bottom: `## Project state / handoff` (line 18) -> Task 1/2/3 sections ->
the two 2026-10-08 session logs (lines 223, 332). This block is the map of all of it.

## The goal, concretely

Build flashable custom firmware for **your own** Digitone II. Current scope (2026-10-08):
1. **MIDI machine (track slot) mods** — send the DN2 arpeggiator out over MIDI; raise
   >4 note polyphony. **ColdFire side.**
2. **Swap delay / reverb / chorus implementations** with your own DSP. **SHARC+ side.**
Feasibility is settled: see the octabam log. ColdFire half is routine; SHARC half is real
but templated work.

## Files / layout

- `HANDOFF.md` — this file (note: macOS case-insensitive FS; `handoff.md` == `HANDOFF.md`).
- `ele3_unpack.py` -> `ele3_out/` — the unpacked firmware image. **Do not redo; verified.**
  - `00_type5` build-ts · `01_type2` upgrader · `02_type3` MAIN OS (ColdFire) ·
    `03_type4` loader/NRV2B · `04_type7` SHARC+ · `05_type8` i.MX RT · `image.bin`
- `analysis/` — `class_hierarchy.md`, `rtti_classes.json` (Task 2 output). **Do not redo.**
- `ghidra/` — persistent Ghidra project `dn2`: programs `upgrader` (@0x80000400) and
  `main_os` (@0x40000400). **Already imported + analyzed; just reopen.**
- `scripts/gh.py` — PyGhidra helper (open_project/import_raw/seed_functions/analyze/decompile_all).
- `elektron-firmware/Digitone_II_OS1_12.syx` — the source firmware (read-only; it lives in the archive folder).

## Environment recreate (venv is gone; it was session-temp)

```
python3 -m venv venv && venv/bin/pip install jpype1 pyghidra
brew install ghidra m68k-elf-binutils openjdk@21   # already present
# ghidra: /opt/homebrew/opt/ghidra/libexec   ·  ColdFire language: 68000:BE:32:Coldfire
# disasm a raw section:  m68k-elf-objdump -D -b binary -m m68k:cfv4e -EB <file>
#   (file_offset = vaddr - 0x40000400  for the main OS)
```

## Do NOT redo

- SysEx unpacking / NRV2B decompress / per-section checksums — done & verified.
- Whole-image rolling checksum formula — done & verified (see Task 1).
- RTTI class hierarchy, 858 classes — done & verified (`analysis/`).
- SHARC chip ID (ADSP-2156x / SHARC+), FreeRTOS — done & verified (Task 3).
- Retrying `roblg/ghidra-sharc` (ADSP-214xx SLEIGH): **it cannot work on this file** —
  wrong core generation, and VISA-compressed. Already proven by brute force. Use selache.

## Next actions, in priority order

1. **Confirm the DN2 ColdFire part** (is it MCF5445x like the Octatrack?). No `MCF*` string
   in the binary. Resolve via ColdFire CPUID/MMU register read in `main_os`, or the DSP
   wire/handshake code. **If it matches, octabam's ColdFire addresses/hooks/patch source
   transfer nearly directly.**
2. **Ghidra on `main_os` (no flashing needed, pure analysis) — de-risks milestones 2+3:**
   - `SMVoiceStates` / `patternNotePool_t` -> find where the voice/polyphony cap is set (the >4 limit).
   - arp code (`ArpSetupMenuView`, `ARP`, "Arpeggiator ON/OFF") -> find the **gate that disables
     it for MIDI tracks** (strings "N/A FOR MIDI TRACKS" suggest MIDI tracks are special-cased).
     Report the concrete patch size for each.
3. **Type-8 (i.MX RT) analysis** — cheap win, ARM disassembles in Ghidra out of the box;
   completes the 3-core map (likely Overbridge/USB-audio path). Never examined.
4. **Build selache** (`cargo build --release`; target `-proc ADSP-21569`), **read `selload`
   source** for the 2156x LDR grammar -> write a Python parser for `04_type7.unpacked.bin`
   into a memory image. Then VISA-decompress + disassemble with `selinstr`.
5. **Verify the flash recovery path** from the upgrader's commit logic — BEFORE any first
   flash (pure engineering risk, not policy).
6. **Build the resign/repack tool** -> then start milestone 2 (MIDI polyphony, one-constant
   ColdFire patch) as the pipeline proof.

## Cheatsheet of verified facts

- Main OS is ColdFire, big-endian, at `0x40000400`; RTTI intact; **Ghidra decompiles it cleanly.**
- The **arpeggiator is ColdFire**, not SHARC (`ArpSetupMenuView`, `ArpPatternCopy`, `ARP`).
- Voice/note pool symbols: `13SMVoiceStates` (singleton), `8NotePool`,
  `Digisharc::patternNotePool_t` / `patternNotePoolStorage_v0_t`.
- SHARC image `04_type7.unpacked.bin` (836,956 B): FreeRTOS + ADI services; only **3 asserts**
  (no function-name symbol map recoverable). FreeRTOS task string **`"Audio Task"`** present
  -> xref it to `xTaskCreate` to get the audio task entry point (main SHARC foothold).
- selache (https://github.com/js216/selache): SHARC+ assembler/compiler/linker + `selinstr`
  disassembler (incl. VISA) + `selload` boot-stream generator, targets **ADSP-21569**. Our DSP.
- octabam (https://github.com/sambanks/octabam): Elektron Octatrack firmware remixer, MIT.
  Read `docs/firmware/DSP.md` (DSP payload RE + load map) and `docs/contributing/MODULES.md`
  (module/patch shape). **Its DSP is Freescale DSP5636x, NOT SHARC+** — port the algorithms,
  not the code; compile with selcc. Its Octatrack OS has **no signature**; the DN2 tail is the
  one gate octabam didn't have to face.

## Traps

- Case-insensitive FS: `HANDOFF.md` is the real filename.
- DN2 SHARC is a *FreeRTOS boot stream*, harder to map than the Octatrack's flat DSP payload;
  don't assume octabam's payload-record format applies — it won't. Use `selload`'s grammar.
- Don't trust string hits as code references; confirm via Ghidra xrefs/analysis.
- Custom DSP written for selcc is distributable (GPLv3 tools, MIT runtime), but per octabam's
  own norm: build images only from your own OS, never share a built image.

---

# Session log — 2026-10-05 (dn2-fw session): prior art, safety facts verified on 1.12

**Read this before "Next actions" above; it supersedes several of them.** Dates: today is
2026-10-05. The two logs above dated 2026-10-08 were written on or before 2026-10-05 (file
timestamps); their date is wrong.

**The project folder is now a git repo.** `.gitignore` keeps out firmware, `ele3_out/`, `ghidra/` and
`vendor/`. Commit your work, and check `git status` shows no firmware before you do.

## Superseded next actions
- **#1 (which ColdFire part):** an MCF5441x, not the Octatrack's MCF5445x. elekloader and
  digikit say so for the Digitakt II, and the 1.12 bootstrap's register use fits the
  MCF5441x map (UART8/9 at `0xEC070000`/`0xEC074000`, DSPI0/1, PIT1, crossbar). **inferred**
  for DN2 from the register map. octabam's addresses would not transfer anyway: different OS.
- **#5 (recovery path):** verified statically, below.
- **#6 (resign/repack tool):** already exists. Do not build it.

## Prior art (cloned in `vendor/`, commits pinned in `VENDOR.md`)
- **elektron-firmware-tool:** on 1.12, `-r` rebuilds byte for byte (sha256 `7e5b8a73…`) and
  the HMAC verifies. `-c 3` with an unchanged main OS passes every check, `ele3_unpack.py`
  decodes all sections identical to stock, and sections 2/4/7/8 are copied verbatim. **verified**
- **digikit:** ColdFire emulator that boots DN2 1.10E/1.11 (not 1.12 yet), SHARC+ database,
  and a partial SHARC p-code emulator (`tools/sharcemu.py`).
- **elekloader:** mod loader. Digitakt II 1.17 profile plus a core with a hook bus; a build
  ran on a real unit 2026-10-04. No DN2 profile yet.
- **modwerk.app:** DN2 page is "research" (format started, rebuild open, boot started, core
  open, mods open).

## Verified on DN2 1.12 this session
- **HMAC key:** seed string `"Multiplier"` in section 2 (DT2's is `"Master Overdrive"`).
  key = C ^ sha256(seed) ^ sha256(reversed seed), C = the 32 bytes after the seed's NUL.
  Device code: key derivation `0x80005da4`, trailer compare `0x80005e3a`.
- **Section 2 addresses:** file offset 0 maps to `0x800003FC` (a 4-byte header precedes the
  code). With objdump use `--adjust-vma=0x800003fc`; `0x80000400` is 4 bytes off.
  `0x80000408` holds the bootstrap version, `0x0201`.
- **Bootstrap self-upgrade gate:** `0x80001c72` (`bcc`, runs only when incoming > running).
  The unit is on 1.12 (user, 2026-10-05), so no 1.12-based build can trigger it.
- **No USB in the bootstrap:** zero references to the USB OTG block (`0xFC0B0000`–`0xFC0B3FFF`)
  in any encoding (the main OS has 156); it drives UART8/UART9. So STARTUP-menu recovery
  needs **DIN MIDI**. The user has no DIN interface yet (2026-10-05).
- Bootstrap menu strings: STARTUP MENU, TEST MODE, EMPTY RESET, FACTORY RESET, OS UPGRADE,
  READY TO RECEIVE, UPGRADE ABORTED.

## Not yet verified on DN2 (verified on DT2 by elekloader/digikit)
Flash map (container at `0x80000`, settings store `0x380000`–`0x400000`), every flash writer
in the main OS, free memory, the staging address, the device's own depacker accepting
rebuilt streams. Unproven on any device: the STARTUP menu still comes up when the main OS is broken.

## Plan (user agreed 2026-10-05)
1. digikit's emulator on 1.12. 2. elekloader DN2 1.12 profile and tests (per
`vendor/elekloader/AGENTS.md` and `docs/DEVICES.md`). 3. Brick checks: flash-writer audit,
device depacker and validator in the emulator, emulated boot, STARTUP menu reachable.
4. Port elekloader's core to DN2. Then hardware (needs a DIN MIDI interface), then the MIDI
machine. Contributions go upstream through forks of the `vendor/` projects.

**Tasks, priorities and owners now live in `ROADMAP.md`** (task ids T0.1 to T9.1, C0 to C7). Claim a task there before starting it.

**2026-10-05, user:** STARTUP-menu recovery tested on the unit (stock 1.12 over DIN via a MOTU M2): it works, and the unit is unchanged on 1.12. Commits are authored as naturarum, with no AI attribution. Nothing is pushed or posted publicly until there are actual results.

---

# Session log — 2026-10-05, run 1 results (T1.1, T1.2, T1.4, T2.1, T2.2, T3.1)

Details are in `notes/<task>.md`, plus `-verify-N.md` from independent checkers. Bulky data is in `out/` (ignored).

## Emulator: 1.12 boots (T1.1) [verified]
digikit's emulator boots 1.12 to the real main screen (`out/T1.1/main-screen.png`, first frame at instruction
741,578,400). The only digikit change needed was 1.12's hash in `devices/digitone-ii.toml`. The patched Unicorn
builds on this Mac with `PKG_CONFIG=/usr/bin/false`. Reproduce with `scripts/dn2-emu-112.sh all`. The digikit
changes are on local branch `dn2-1.12` in `vendor/digikit`.

## Device code accepts rebuilt files (T1.2) [verified]
- **Boot path:** the bootstrap loader `0x80000596` reads section 3 from flash `0x80000`+offset to stage
  `0x40400000`, and the depacker `0x80000432` unpacks it to `0x40000400`. Stock, `-r` and recompressed rebuilds
  all produce the stock main OS (sha256 `a098f620…`). A cold boot of a recompressed build in the emulator is
  identical to stock.
- **Validators:** the bootstrap's `0x80003c9c` (checksum, then HMAC `0x80005e3a`) and the main OS's
  `0x400dbdb0` pass on all three. **No build floor on DN2 1.12:** "Unsupported downgrade" is unreachable.
- **SAFETY 1:** section 4 is a factory board-test program, not an "updater". It has a **second main-OS loader**,
  `0x8000357c`, that stages at `0x40200000` and **unpacks in place**. The bootstrap takes that path when the
  power-on panel key read times out (boot flag bit 6). In-place margin there: stock +31,182 bytes;
  elektron-firmware-tool `-l 0` +4,791; default `-l 3` **−39,318, which corrupts the image and the depacker spins**.
  Never flash a default-level recompressed build. Every build must keep a non-negative margin at both stages.
  elekloader's Digitakt II builds may have the same issue (unchecked; T1.11).
- **SAFETY 2:** nothing on the device checks the *unpacked* image. A resealed but corrupt stream boots into
  garbage. The brick checker must compare the unpacked output itself.

## Flash writers (T1.4), corrected by two verifiers
- **Flash layout:** bootstrap at `0x40000`–`0x80000`. Container from `0x80000`. Test-flag record at `0x380000`,
  serial-number record at `0x3c0000`. Persistence at `0x400000`+. One DSPI0 NOR driver, with no chip-erase opcode.
- **Normal upgrade writer `FUN_40139104`:** erases and programs upward from `0x80000`. **But** there is no length
  clamp, and addresses are sent as 24 bits, so they wrap. Above `0x300000` it reaches the `0x380000` records;
  above `0xF80000` it wraps onto the bootstrap. It ignores flash errors and always prints "Success!". The
  **2 MiB receive buffer** (`0x4038bee0`) is the practical limit. Stock container is `0x1CC740`, leaving 211 KB
  of headroom.
- **Bootstrap self-upgrade `FUN_80001c48` runs on every boot.** It reads section 2's table entry from the stored
  container and re-flashes `0x40000` if that version exceeds `0x0201`. Section 2 and its table entry must stay stock.
- **Factory console** (`#UPGRADE`, `#FULL_UPGRADE`, which can write the bootstrap; no HMAC): only in maintenance
  mode (boot flag bit 5). That is set by holding 5 specific keys at power-on, by a console `#REBOOT` magic
  (`0xB0B0DADA` at `0x48000000`), or by a panel key-read timeout.
- **Panel MCU firmware updater `FUN_400dbbd8` runs on every normal boot.** It reprograms the front-panel MCU from
  the blob at `0x402F7D40` if the panel reports a version below `0x15`. The STARTUP menu needs the panel, so a mod
  must never touch that blob, its version word `0x402f7d44`, or the updater.
- **Section 8 is firmware for an external accessory** (breakout box; "OUTBOX 8 UPDATE REQUIRED"). The OS sends it
  over USB when the accessory reports an older release. Keep it stock.
- **Hardware backstop:** the bootstrap DYB-locks sectors `0x0` and `0x40000` on every boot, but only on one
  Spansion part. Don't count on it.

## Brick-checker requirements (T1.7), from T1.2 and T1.4
Refuse unless all of these hold:
1. The input is pinned stock 1.12.
2. Sections 2, 4 and 8 are byte-identical to stock, and section 2's table entry (`0x02010000`) is unchanged.
3. The container is at most `0x200000` bytes.
4. Seal and checksum pass the device's own code.
5. The device depacker gives exactly the intended image at **both** stages (`0x40400000`, and in place at `0x40200000`).
6. The panel blob, version word and updater are unchanged.
7. The static diff adds no references to the flash primitives, no new DSPI PUSHR command immediates, and no `0xB0B0DADA` stores.
8. The build boots to the main screen in the emulator.
9. The STARTUP menu is still reachable (T1.5).
10. It writes a byte diff report.

## MIDI machine voices (T2.1) [verified, with verifier corrections]
- **Not an engine limit:** the 4 is not in the MIDI engine or the pattern format. Notes are a flat pool of 8192
  six-byte entries (track, step, note, …). The MIDI task sends every note of a step's chain, and stock already
  allows 16 per step via NOTE EDIT and recording.
- **Where the 4 comes from:** the MIDI TRIG page's NOTE/NOT2–NOT4 rows (editing NOT2–4 forces the chain to exactly
  4, `FUN_40055606`), the 4-byte track default chord, and the 4-note keyboard SHAPE chords. So N>4 is code-only,
  and the project format stays stock-compatible.
- **Traps:** the lock-clear path writes −1 to notes 1–4. The 8-bit MIDI output counter `0x44600ca0` can wrap on big
  note-off bursts, causing stuck notes. Chains must stay sorted by micro-timing.
- **Test on the unit, no flash needed:** does stock NOTE EDIT already send more than 4 notes from a MIDI trig?

## Arp on MIDI tracks (T2.2) — partial
Both UI checks and engine structure keep the arp off MIDI tracks. The arp is self-clocked in the voice interrupt
(type-9 events) and drives internal voices only. MIDI-track trigs go to `FUN_400d8cbe`, and several functions read
the MIDI-track mask directly. The write-up was cut off; it is being finished.

## DSP (T3.1) [verified]
- **1.12's SHARC program is byte-identical to 1.11's** (sha256 `336e340a…`), so all of digikit's DN2 1.11 DSP
  knowledge applies.
- **Database:** `vendor/digikit/out/sharcdb/dn2-1.12.sqlite` has 1,157 functions. Tasks: "Audio Task"
  `0x1c9fe7`, IDLE, Tmr Svc. The Audio Task's block handler `0x1c9d6b` reads the cycle counter (EMUCLK) on
  entry, which is the lead for the CPU monitor.
- **Effects:** nobody has located chorus, delay, reverb or the master compressor yet, on either device.
- **selache:** builds at `2b26d3b`. The boot stream parses fully (95 blocks, 2 applications; `scripts/sharc_ldr_parse.py`).
  selload reproduces stock blocks byte for byte, and splicing new blocks parses clean. Its disassembler has
  width bugs in a few classes, so use digikit's decoder alongside it.
- **Free DSP memory candidates:** L1 block 2 (never written) and the L2 tail (unverified at run time).

## Static base for all agents
`out/decomp/` (rebuild: `scripts/decompile_dump.py`, ~8 min) has 14,742 main-OS functions as decompiled C and
disassembly, plus calls, strings, MMIO refs, 1,913 vtables, and `xrefs.sqlite`. Start there; see
`out/decomp/README.md`. Ghidra improvements are in `out/ghidra-copy/` (open it with `decompile_dump.open_copy`).

## Run 2, part 1 (T1.11), 2026-10-05 [verified, notes/T1.11-dt2-inplace.md]
- **Same loader on the Digitakt II:** Digitakt II 1.17's section 4 is byte-identical to DN2 1.12's apart from the
  product-word compare at `0x80003d30`. Same in-place loader `0x8000357c`, stage `0x40200000`.
- **Elektron's own stock DT2 1.17 file fails that path:** margin −31,912. The unit's section-4 loader corrupts
  it and never reaches the main OS. So the panel-timeout boot path doesn't work with stock firmware on a Digitakt
  II, which suggests Elektron doesn't rely on it.
- **elekloader's DT2 builds pass it:** its looser packer leaves +205,910 to +206,092. But elekloader's
  `syx.verify` checks only the `0x40400000` stage, so a synthetic mod can pass verify and still fail at
  `0x40200000`. That's a gap in the check, not a live problem.
- **Correction to T1.2:** the DT2 stream sizes were swapped. 1,147,584 is Elektron's stream and 1,385,586 is
  elekloader's.
- **For us:** DN2 stock passes that path (+31,182). Keep the rule that every build needs a margin of at least 0
  at both stages; it's cheap.
- Run 2's other agents (T1.5, T1.3/T1.6, T2.2, T1.7, T1.8) hit the session limit before reporting. Their partial
  work: `vendor/digikit/tools/recovery_harness.py`, `scripts/t1.3_*`, `out/T1.3/` (write-watch sessions),
  `vendor/elekloader/elekloader/codec/dense.py`, `scripts/t22_v2_checks.py`, `out/T2.2-v2/`. They are being rerun.

## Firmware archive (2026-10-05)
**`elektron-firmware/` is the user's archive: precious and read-only.** Never modify, move or delete anything in
it; extract copies to `out/firmware/`. It holds 45 files, including **Digitone II 1.00A, 1.10A, 1.10B, 1.10C,
1.10E, 1.11 and 1.12**, plus Digitakt, Digitone mk1, Octatrack, Syntakt, Rytm, A4, Heat, Model:Cycles/Samples and
Tonverk. All 39 `.syx` pass their checksums. Catalogue: `FIRMWARE.md`.

---

# Session log — 2026-10-05, run 2b results (T1.3, T1.5, T1.6, T1.7, T1.8, T2.2)

Details are in `notes/<task>.md`. Stock 1.12 now lives at `elektron-firmware/Digitone_II_OS1_12.syx` (read-only).

## STARTUP-menu recovery (T1.5) [verified; independent check: holds with corrections]
The menu, its FUNC test and the OS UPGRADE receiver all live in the bootstrap and read nothing from the stored
container. 15 emulated boots from the reset entry (`vendor/digikit/tools/recovery_harness.py`): with FUNC held the
menu appeared for a stock, a corrupted-OS, an all-0xFF and a truncated (power cut) container. A silent panel takes the
section-4 path, as expected. Corrections from the checker: the claim about how the menu's font is built was wrong in
detail, and "reset selector = 0 on a cold boot" is assumed [inferred], because the earliest startup code lies below
flash `0x40000`, outside the image. The conclusions stand. The must-never-change list is in `notes/T1.5-recovery-path.md`.

## Digitone II in elekloader (T1.3, T1.6) [verified]
Local branch `vendor/elekloader` `dn2-1.12`: profile `digitone_mk2.py`, tests `tests/test_digitone2.py`, and three new
profile fields: `more_stages` (check the in-place margin at both loader stages), `receive_max` (the OS's 2 MiB receive
buffer) and `packer`. **elekloader's normal packer makes a Digitone II container too big for the receive buffer**
(2,146,960 B), so the device uses a tighter packer, `codec/dense.py`. It keeps a margin of at least 1 byte at
`0x40200000` and was checked against the unit's own depacker. Free memory: DDR `0x46800000`–`0x47F00000` (23 MB) and
SRAM `0x8000F980`–`0x80010000` (1,664 B). A build can grow by about 164 KB of data that does not pack. A Digitone II
core (T1.9) does not exist yet. The Digitakt II profile does not yet use `more_stages`.

## Arp on MIDI tracks (T2.2) [design only; checker found corrections]
`notes/T2.2-arp-midi-v2.md` has four options, smallest first, none built. `notes/T2.2b-verify-1.md` lists the
corrections to make before building one (first-note timing with the sequencer stopped, the load on the MIDI queue,
related-track triggering). Free memory for the new code is now known (see above).

## Brick checker (T1.7) and the first flash candidate (T1.8)
- **Checker:** `tools/brickcheck/brickcheck <candidate.syx>`, ten checks, about 14 min for a full run (about 2.5 min
  without the emulated boot). Self-test: stock, `-r` and `-l 0` builds are accepted, the default `-l 3` build is refused
  on check 5, and 15 other cases behave as expected.
- **Red team:** `notes/T1.7-redteam.md`. It found gaps in the checker (details there). None of them can affect a file
  that changes no code. **Until they are closed (T1.7b), treat the checker as a reliable gate for version-name and repack
  changes only, not yet for code changes.** The agent assigned to close them was halted by an automated safety classifier
  before changing anything; T1.7b waits for the user.
- **EF01 (`out/T1.8/EF01.syx`):** stock 1.12 with the 4-character version name changed to EF01. An independent
  container diff shows exactly 36 bytes differ from stock: the 4 name bytes and the 32-byte seal. The checker accepts it
  (10 of 10). Guide for the user: `out/T1.8/FLASH-EF01.md`. Not flashed. The name shows on the power-on screen and in
  TEST MODE; the OS itself has no version page.
- elektron-firmware-tool's `-V` writes a file even when the name is longer than 4 characters (it keeps 1.12). Always
  rebuild from stock and check the "set to" line.

## Safety classifier halts, 2026-10-05
Output was halted three times: the first T2.2 write-up (run 1), the T1.7b hardening agent, and the main session's
summary of run 2b. No cause was given. If you work on T1.7b, write reports in small pieces and expect possible halts.

## Release history (2026-10-05, `notes/dn2-release-history.md`) [verified]
Compared all seven Digitone II releases from the archive. **1.11 to 1.12 changes only the main OS (+4,096 B):** the
bootstrap, board-test program, DSP program and section 8 are byte-identical, so DSP knowledge carries over between the
two. **Section 8 is the Outbox 8 accessory firmware** (added in 1.11). The bootstrap version was 0x0107, 0x0108,
0x0200, then 0x0201 from 1.11. Elektron's 1.12 notes give the STARTUP-menu steps: Transfer, CONNECTION page, "LEGACY OS
UPGRADE mode". How many main-OS addresses move between 1.11 and 1.12 is not measured yet.

---

# Session log — 2026-10-05, live control and the effects (T2.4a, T3.3, T3.4)

## Live keyboard control (T2.4a) [verified; independent tester fixed real-window bugs]
`scripts/dn2-live.sh` opens the emulator window in about 1 s, playable from the Mac keyboard. Key map: `vendor/digikit/docs/LIVE.md`
(US key positions); the user's layout is Swiss French, and their key map is in the vault (`Emulator keys.md`). Code: `vendor/digikit/emu/live.py`.
- **Speed:** skipping the RTOS idle loop (`bra.s *` at `0x400cf246`) took the main screen from 0.22x to 1.95x real time.
  The window paces to 1.00x. This covers most of T2.4b.
- **Encoders:** the firmware filters encoder counts (`FUN_4011364e`), so one key press now sends one detent's worth of counts.
- **DTIM0:** nothing in the firmware starts it. It now counts with emulated time (rate 132 MHz guessed; only tap tempo uses it).
- **Panel map** re-measured on 1.12; it matches digikit's.
- **Limits:** PLAY doesn't run the sequencer, probably because the SSI0/eDMA audio clock isn't modelled. That blocks
  testing the arp in the emulator; it's the next emulator task. No sound, no LEDs, no MIDI.

## Effects found on the DSP (T3.3, T3.4) [verified; independent check: holds with corrections]
- **Frame:** all send-FX, compressor and master parameters sit at TX frame offsets `0x9fa`–`0xa53`, one word each
  (offset = `0x9fa + 2*(k-25)`, k = mirror index; values v<<8). Compressor routing is at `0xd4`/`0xd6`, tempo at `0xd8`.
- **DSP side:** the render `0x1c2712` unpacks the frame into float structs: reverb `0x257918`, delay `0x257934`, chorus
  `0x257950`, compressor `0x257964`. Then the FX bus `0x1c1738` calls the **chorus `0xb84d5c`, delay `0xb8482c` and
  reverb `0xb836bc`**, and the master stage `0x1c1f1e` calls the **compressor `0xb8541d`**. All of them run every block.
- **Shapes:**
  - chorus: 2 x 512-sample modulated rings, a one-pole HPF and 6 biquads
  - delay: 2 x 2^19-sample rings in DDR, tempo-synced, 8 s maximum
  - reverb: a 16,384-sample pre-delay, 8 x 1,024 and 8 x 8,192 lines, 8 damping filters
  - compressor: a ratio table of 1.5, 2, 3, 4, 6, 8, 16 and 20, plus a gain-reduction readout at `0xb8552b`
- **Traps:** digikit's reach table misses the delay and reverb (their functions are mis-split). selache has a
  load/store direction bug at a few sites.
- **Unicorn's EMAC fractional mode is wrong,** so the emulator's smoothed frame values are off. Worth reporting to digikit later.

## Goal correction (user, 2026-10-05)
G10 means **more voices (for example 32 instead of 16), not more tracks.** More tracks isn't wanted.

---

# Session log — 2026-10-05, DSP memory map (T3.2)

## The DSP boot stream in memory (T3.2) [verified static; run time inferred], `notes/T3.2-sharc-memmap.md`
- **Loader:** `scripts/t32_load.py` writes flat images of the four L1 blocks, L2 and DDR plus `memmap.json` to
  `out/T3.2/mem/`. 36 self-checks pass, including all 65,372 sharcdb instructions byte for byte.
- **Layout:** IVT, C data/BSS, system stack `0x26f000-0x26f7f0` and a 2 KB C heap in L1 block 0; driver memory,
  every DMA buffer, constant tables and the 50 KB FreeRTOS heap (`0x2d08b8-0x2dd0b8`) in L1 block 1; code in L1
  block 3 and L2 `0x20000000-0x2001e880`; reverb, delay and chorus state, then 330 KB of 16-bit sample data, in DDR.
- **Free (no loader write, no static reference):** all of L1 block 2 (128 KB, SW `0x180000`), L1 block 1 tail
  `0x2dd52c-0x2effff`, L1 block 3 tail `0x39bffc-0x39ffff`, L2 `0x2008823c-0x200f9fff` (466 KB). Not yet confirmed
  at run time. `0x200fa000-0x200fffff` is reserved (cache code names it). DDR above the image is used at
  `0x8052fbe0`.
- **Audio pacing:** SPORT4 A/B is the codec (one DMA buffer = 32 frames x 2 slots); its callback `0x1ca136`
  notifies the Audio Task, so one SPORT4 DMA completion = one block (1,500/s). SPORT0 A/B is a 16-slot TDM link
  (to the ColdFire). The ColdFire frame arrives on **SPI2** (slave, DMA ping-pong at `0x2c29d0`/`0x2c39d0`); the
  block handler takes the last completed half. Output = negated Q31 of the floats at `0x268438`.
- **For G6:** the block handler already measures each block with EMUCLK and puts the cycle count in the first word
  of the frame it sends back to the ColdFire (`0x1c9e62`).
- **Offline rendering needs no peripherals:** fill the frame and inputs, call `0x1c9d6b`, read `0x268438`.
- **sharcemu.py is not usable as is for T3.6:** 48.7% of instructions have no p-code semantics (moves, basic loads,
  stack frames, DO loops), so every routine faults at its first instruction; ~2.7k insn/s (an eager big-integer
  shift; ~49k after a small fix). A dedicated interpreter on digikit's decoder is the better base.

---

# Session log — 2026-10-05, audio clock (T2.4b)

## PLAY runs the sequencer in the emulator [verified], `notes/T2.4b-audio-clock.md`
- `scripts/dn2-live.sh --ssi0-hz --ips 150e6`: digikit's SSI0/eDMA model at 96,000 requests/s (= 1,500 blocks/s),
  the SHARC's sync word `0x007fffff` planted in the RX banks, software-forced interrupts modelled (new
  `emu/intfrc.py`), and BITREV/BYTEREV added to the harness. digikit `dn2-1.12` commit `c9ca85b`.
- Checked against the screen: project at 81.0 BPM, sequencer advances 5.4 steps per emulated second = 81 BPM.
- Chain: vector 170 `0x400d55d4` (sync, handover after 64 blocks) -> channel-50 ISR `0x40025386` -> vector 191
  `0x40025e36` (frame) -> vector 108 `0x400d79c8` (clock) -> vector 121 `0x400d99de` (step).
- Cost 0.1-0.2x real time with the clock on; not profiled. Next: MIDI out of the emulator (T2.4 part two).

## FX plans and A/B (user, 2026-10-05)
The user's effect designs and the decision to listen through a Mac-native C workbench are in ROADMAP.md, "FX designs"
and T3.11. The user will send notes on Max/MSP's yflanger before the flanger is designed.

---

# Session log — 2026-10-06, FX workbench (T3.11)

## Tape delay and 3-band compressor on the Mac [verified by tests; sound not yet judged], `notes/T3.11-fx-workbench.md`
- `fx/`: portable C99 (float only, no libc, no malloc, state in one struct) for a **tape delay** (wow, flutter,
  crackle, up to 2 extra heads, tone and soft clip in the loop, tape-like TIME glide) and a **3-band master
  compressor** (LR4 crossovers that sum flat, per-band threshold/ratio/attack/release/gain/mode, soft knee, global
  sidechain with filter, dry/wet in phase). The flanger has a pass-through slot only (waits for yflanger notes).
- `make test`: 76 checks pass. Band sum flat to 0.0003 dB; static curve to 0.0001 dB; attack/release to 1 sample;
  delay time exact to 0.0001 sample; 32-sample blocks bit-identical to any other cut; 420 s of extreme settings,
  no NaN/Inf/denormal.
- Proposed pages: delay TIME, FDBK, TONE, WOW, FLUT, CRKL, TAPS, REV (fits the stock delay's 9 frame words, `k` 40
  is unread); compressor 3 band pages (THR, RAT, ATK, REL, GAIN, MODE, band edges) + a global page (THR offset,
  KNEE, TIME, OUT, LSTN, SCS, SCF, MIX), 28 values vs 8 stock frame words (open for T6.2).
- **Cost:** hand count ~5.5-7k instructions per block (delay, stock ~6.3k) and ~11-13.5k (compressor, stock ~18.7k).
  **selcc's output is 59k and 137k** (same static method as T3.4): it inlines nothing (`-O` flags change nothing) and
  keeps every value in memory. A 32-sample loop with locals halves it (`fx/sharc_svf_block.c`). Restructure or hand
  assembly needed before the unit.
- Listen: `cd fx && make renders && make listen`, then http://127.0.0.1:8711/ab.html (41 files, 8 groups).
- For the owner: `notes/T3.5-recording-plan.md` (27 takes through the M2, file names, settings as on screen); the
  open questions in section 8 of the T3.11 note.

---

# Session log — 2026-10-06, emulator MIDI, LEDs, speed (T2.4c)

Full note: `notes/T2.4c-midi-leds-speed.md`. digikit changes on `dn2-1.12`, not committed; suite 1003 passed, 99 skipped.
- **DIN MIDI = UART9** (31,250 baud): out by eDMA 37 (ring 0x4e6c9000, vector 157) and PIO for realtime bytes
  (vector 181), in by eDMA 36 (ring 0x4e6c0000, vector 156). New `emu/midi.py`; `emu.live --midi-log/--midi-file/
  --midi-port/--midi-in` (ports are virtual CoreMIDI via `uv run --with python-rtmidi`, or `DN2_RTMIDI=1
  scripts/dn2-live.sh`). [verified]
- **Proof:** CLOCK/TRANSPORT SEND on + track 1 = MIDI machine (CHAN enabled with FUNC + encoder A push) + trigs
  1 5 9 13: `FA`, clock at 80.9 BPM (project 81.0), `90 3C 64` every 4.000 sixteenths, `FC` on STOP
  (`out/T2.4c/proof/`). MIDI in: `FA` + clock run the sequencer on external clock. `out/T2.4c/saved/midi-ready.snap`
  starts with all that set up. [verified]
- **LEDs:** `B9 index palette-entry` / `B5 entry r g b` on UART8; index -> key from the factory UI test tables
  (0x401f37b0/0x401f3628). New `emu/leds.py`; drawn on the window's keys, saved next to headless PNGs. [verified]
- **Speed:** C block counter (`emu/nativehook.py`) + batched SSI minors: playing with the clock 0.10x -> 0.82x real
  time, main screen without the clock 1.95x -> 8.0x. Real time with the clock is not reached (guest work). [verified]
- **Bug fixed:** with `--ssi0-hz --ips 150e6` nearly every PIT/DTIM tick was dropped (SSI events fell just before
  the timer deadlines), so the UI loop barely ran; the SSI clock now starts half a period out of phase. [verified]
- Open: someone should play the window and a synth from the virtual port; USB MIDI not modelled; the warm
  project's pattern is 128 steps (trigs on page 1 repeat every 23.7 s).

---

# Session log — 2026-10-06, SHARC+ interpreter (T3.6)

Full note: `notes/T3.6-sharc-interpreter.md`. Code in `tools/sharcvm/` (C core `sharcvm.c`, Python driver `vm.py`);
outputs in `out/T3.6/`. Nothing in `vendor/` or `elektron-firmware/` was changed; no hardware used.
- **Design:** C core with lazily predecoded instructions; decoding stays in digikit (`sharc_disasm.py`), two counted
  overrides (16-bit IDLE, short compute 0xC0xx read as "2b"); anything without semantics traps when executed.
- **Oracle 1:** selache's 2,039 C cases built with selcc, run from `start`: **2,036 pass**; the 3 failures are csmith
  programs whose selcc assembly overwrites a pointer's stack slot (visible in the `.s`). [verified]
- **Oracle 2:** the DN2's own divide (1,992/2,000 bit-exact, rest 1 ulp), log10 (<= 2 ulp) and powf (<= 3 ulp) vs the
  Mac's libm; compute semantics agree with digikit's tracer on all 70,112 comparisons it models, apart from
  denormal/NaN inputs and FLOAT's 40-bit rounding (both per the PGR). [verified]
- **Renders** (`render_fx.py`, WAVs in `out/T3.6/wav/`): delay 5.3x real time, chorus 2.5x, reverb 2.3x, compressor
  2.2x. Checks: compressor -6 dBFS in -> -24.0 dBFS out at THR -30 dB 4:1 (exact static curve); delay time = 1/128
  bar steps; chorus delay 292-314 samples on noise. [verified]
- **Stretch done:** the whole block handler 0x1c9d6b runs (`fullblock.py`, `render_full.py`): codec input through
  the FX bus and master, 320k instructions/block (the handler's own EMUCLK agrees), 0.11x real time. No voices.
- **Rules found from DN2 evidence, not documents** [inferred]: Type 7 MODIFY bit 39 = (NW), bit 23 = short-word
  scaling; Type 4b width table differs from 3b; SIMD stores of I/M registers write both words; SIMD sub-word
  implicit = next element; misaligned word accesses byte-exact. Details in note section 2.2.
- Open: voices (need T3.3's per-track frame and main's other inits); RECIPS/RSQRTS ROM seeds unknown; odd-address
  short stores in the voice code unexplained; validation against the unit waits for T3.5 recordings (T3.7).
- **Later the same night (T3.6):** speed now 77-93M instructions/s (delay 8.1x, chorus 3.5x, reverb 3.3x, compressor
  2.9x real time; whole block 0.19x), fast paths bit-identical to the generic path. `tools/sharcvm/selftest.py`
  runs 8 regression checks in ~12 s (all pass). **For T3.11:** selcc miscompiles `fx_exp2`/`fx_log2` in
  `fx/fxmath.h` at every -O level (drops `u.f = p`, returns p without the exponent): `fx_exp2(7.6f)` = 1.516.
  Bit casts through pointers work; with that, the selcc tape delay and 3-band compressor match the native builds
  (max differences -166 dB and -123 dB). Boot from reset reaches main's driver set-up (561.7M instructions) and
  stops in the SPORT driver (needs a peripheral model; not needed for rendering). Owner-facing page in the vault:
  `code/Digitone2/T3.6 stock effects offline.md`.

# Session log — 2026-10-06, T3.11 stock vs new, SHARC cost (background agent)

Full write-up: `notes/T3.11-fx-workbench.md` sections 10-11 (T3.6 note updated where used). Nothing in `vendor/` or
`elektron-firmware/` changed; no hardware; nothing committed.
- **A/B page with the stock effects, emulated:** `make stock` in `fx/` (then `make listen`). Every group now has Dry,
  **Stock DN2 (emulated)** and New rows; keys d/s/n jump dry/stock pair/new. "Stock" = the DN2's own delay,
  compressor, chorus and reverb code in the T3.6 interpreter at the closest stock knobs (`fx/stock_renders.py`,
  mapping in section 10.2), not a recording; T3.7 checks it. Compressor groups are level-matched (stock MUP set for
  equal RMS, capped below clipping; page "match loudness" on by default). [verified: renders, page loads, keys]
- **Stock behaviour measured in the emulator** (10.1): delay time (TIME+1) x 750 + 24 samples; FDBK loop gain v/64
  (127 = 198 %); HPF/LPF first-order and in the loop; the stock delay also glides on TIME changes (2x speed at first);
  with X on, WID 0 on screen gives centred echoes (relevant to T3.5 take delay_04); compressor ATK 0.1-100 ms and REL
  10-2000 ms like the new one, MUP 0..+24 dB, SCF 64 neutral; MIX 32/96 2.3 dB dip (check on the unit).
- **T3.7 script:** `scripts/t37_compare.py` (lag, drift, gain vs path takes, residual, third-octave spectrum per take,
  `takes.txt` overrides), `--selftest` passes (self, delayed -3 dB copy, low-passed copy). Waits for recordings.
- **SHARC cost** (exact, interpreter): delay 44.5k -> **18.6k**, compressor 102.3k -> **47.7k** instructions/block
  (stock 5.4k / 16.6k); all 33 Mac renders bit-identical old vs new; SHARC-vs-Mac figures unchanged (-166.5 / -122.7
  dB). Mac build now `-ffp-contract=off` (matches the SHARC; changes renders at rounding level, -33 dB only inside
  the TIME glide, a sub-sample drift). Below stock needs hand assembly of 5 loops (11.4).
- **New selcc bug:** a local initialised with a comparison is re-evaluated at each use (11.3); worth reporting
  upstream with the union bug.

# Session log — 2026-10-06, Digitone II core (T1.9, background agent)

Full note: `notes/T1.9-dn2-core.md`. elekloader changes on its local branch `dn2-1.12`, uncommitted. Emulator only:
nothing flashed, no hardware, nothing committed in the project.
- **core-dn2 0.1** (`vendor/elekloader/mods/core-dn2`): core-dt2's design and shared sources with 1.12 addresses.
  Boot site `0x40000538` (copies the run image to DDR `0x47E00000-0x47F00000`, the top MB of T1.3's free DDR;
  `.fast` to SRAM `0x8000F980`), `ev_tick` `0x4002e464`, `ev_draw` `0x4002e4ca`, `ev_key` `0x4002f20c`, `ev_enc`
  `0x4002f256`, `ev_settings` `0x4009ff88`, `ev_personalize` `0x400987a2`: each found from Digitakt II 1.17 by masked
  code match (unique), every routine core calls identical to the DT2's whole (`scripts/t19_sites.py --verify`). [verified]
- **Two new MIDI events** for the tier-1 mods: `ev_midi_step(vev, track, step, pattern, kit)` where the sequencer
  builds a MIDI-machine trig (`0x400da0b2` step handler, `0x400d9230` pending-step pass; interrupt level) and
  `ev_midi_note(n)` in the MIDI task just before each note-on (`0x4012b490`; the handler's note/vel/len go out, and
  the booked off uses the same note). No branch or switch case lands inside any site. [verified]
- **Test mod** `examples/midi-hooktest-dn2`: sequencer notes +12, velocity = step + 1. Cold-booted in digikit, MIDI
  proof script: stock `90 3C 64` x4 became `90 48 01/05/09/0D`, offs `90 48 00`, same tempo (80.87 vs 80.88 BPM),
  every message within one audio block of stock; core alone gives stock's MIDI byte for byte; all 24 screens of both
  scripts pixel-identical to stock. [verified]
- **Brick checker: ACCEPT 10/10** for both builds (`out/T1.9/build/core-DC01.syx`, `hooktest-DH01.syx`); margins
  +54,790 / +54,751 at `0x40200000`. Still: the checker is fully trusted only for name/repack changes until T1.7b.
- **digikit trap:** `emu.live` identifies the panel by the .syx sha256, so it silently drops all keys for a modded
  file; `scripts/t19_live.py --identify-as STOCK.syx` works around it (digikit unchanged).
- **Before a flash** (note's last section): T1.8 first, then T1.7b, then core-DC01 alone, then the test mod.

# Session log — 2026-10-06, prior-art survey (background agent)

Full note: `notes/prior-art-2026-10.md` (urgent items at the top, ranked next steps in section 8). Read-only: 25
shallow clones added to `vendor/` (listed in `VENDOR.md`), nothing from them run, nobody contacted, no hardware,
nothing committed.
- **Another DN2 project, DSP included:** `angellinares/dn2_firmware_explore` (AGPL-3.0-or-later, OS 1.11) has
  hardware-confirmed mods (midiarp = our T2.6 design option 2, layermidi, lfo4, fxmod, transients, ...) and new SHARC
  code in section 7 that runs on a unit. Its splice code checks for our exact section-7 sha256 (`336e340a...`).
  Nobody has a 1.12 port. Owner's call whether to contact them. [verified]
- **For T3.8, from them** [verified in their code/docs]: append blocks before FINAL; section 7 must stay < 1 MiB
  (ColdFire loader refuses more and the DSP never boots); code in L1 block 1 `0x2dd600-0x2e7000`; **selas mis-encodes
  negative shift immediates** (silicon raises ILOPI and parks the core; every emulator accepted it); **the start-up
  enables all three L1 caches**, so `0x39c000-0x39ffff`, `0x2ec000-0x2effff` and `0x31c000-0x31ffff` are cache, not
  free (T3.2 needs correcting); SHARC clock 1 GHz; a crashed DSP = silence or a stuck ~750 Hz tone, no sequencer.
- **For G6:** reply word 0's EMUCLK count is one handler's span, not the load; idle-task time is the meter; stock
  DN2 is 63-65 % loaded whatever plays (theirs, on a unit).
- **For T5.0** [1.12 addresses verified here]: chorus page = RAM descriptor 19 (`0x42433F44`), knobs A-D, G, H, col 8 =
  records 105-110, 112 (E and F empty); short-name pointers at record `+0x30` (`0x401f83a4 + 60*e`); relabel by pointer,
  never edit shared strings. DN2 graphics routines by masked match with DT2 1.17: frameRect `0x40114906`, vline
  `0x401141bc`, pixel `0x40113e70`, textf `0x401156f8` (and TEXT `0x4011573c`), blit `0x40115adc`, icon picker
  `0x40115f88`, View::invalidate `0x4011ca9a`.
- **Our table vs theirs:** the DSP's own transient index at `0x266d08` has 32 variable-length entries (2,400/4,800/7,200
  samples); dnfw assumes 34 x 4,800. [verified: our image]
- **Also:** digikit's `work/sharc-emulator` branch couples a SHARC emulator to the ColdFire and renders DN2 1.11 voices
  (~1.22x slower than real time; T9.1); capicola has no Elektron link (no DT2 time-stretcher exists in public);
  elekloader is GPL-2.0-or-later and now needs TypeScript twins for engine changes (C2); no public DSP-section
  format (C4); the DT2 knowledge base's recovery keys (Trig 3 then 4) would pick FACTORY RESET on a DN2: ignore them.
- `VENDOR.md`: elekloader and digikit licences corrected to GPL-2.0-or-later; new clones table. ROADMAP: facts added
  under "Upstream contributions" only.

# Session log — 2026-10-06, FX parameter room (T6.0, background agent; paused)

Full note: `notes/T6.0-fx-params-room.md` (answer at the top, overlap with dn2_firmware_explore in section 6).
Emulator and interpreter only: nothing flashed, no hardware, nothing committed; `tools/sharcvm` and `vendor/` not
changed (the read watch is a private build under `out/T6.0/`). Paused at the owner's request.
- **Frame room [verified]:** the DSPI2 driver `FUN_400cf922` always sends `0xabc` bytes but fills only the first
  `0xa80`; the data halves of the last 30 PUSHR entries (`0x80003a12 + 4j`) are never written, and the DSP never
  reads frame bytes `0xa80..0xabb` (read census, 2,247 blocks, all machines and filters). Also unused on both
  sides: `0x2a` and `0xa18` (k 40). 32 words per frame; hook site: the 6-byte `jsr` at `0x40025e9e`.
- **Proof [verified]:** 68k test code in the emulator copies FX k 70..99 (set through the stock setter and glided
  by the stock smoother, exactly like k 27) into the tail; the wire frame, fed to the T3.6 interpreter, leaves
  the stock block handler's output bit-identical, and selcc-built DSP code reads the 30 values exactly.
- **Storage:** each kit's FX record (`fxSetupStorage_v0_t`, stored kit `+0x16ac`, `0xa0` B) has 28 words
  (`+0x60..+0x97`) that the stock serializer `FUN_400dcf34` never writes and the loader `FUN_400dcef0` never reads
  [verified static; zero in emulator RAM and in DNX's 2,176 kits]. Stock in-place saves keep them [inferred];
  exports into fresh buffers drop them. A modded OS needs hooks on `FUN_400dce5e`, `FUN_400dcf34`, `FUN_400dcef0`
  [design]. Kit padding `+0x28af..+0x29ff` (337 B) is a further candidate [inferred].
- **Answer:** 8 extra values each for chorus, delay and reverb plus 4 for the compressor fit in the 28 stored
  words; the 3-band compressor's other 16 need more storage, not more frame room.

# Session log: 2026-10-06, flanger page UI (T5.0, background agent): paused

The full note is `notes/T5.0-flanger-page-ui.md`. Work stopped at the coordinator's request
(overlap with dn2_firmware_explore). Emulator only: nothing flashed, nothing committed, and no
process is left running.

- **Drawing** [verified]:
  - Pages draw into a column-major 1 bpp Bitmap, with y = 0 at the bottom.
  - Primitives: blit `0x40115adc` (mask), text `0x401153f8`, printf text `0x40115948`/`0x4011573c`,
    fillRect `0x40114b22`.
  - **17 fonts**, each a 20-byte record (`0x401ba106` registers them), with glyph columns MSB at the
    bottom. Knob labels use `0x40291ca0` (4x5); the title and value bubble use `0x40290dd0`.
  - Every glyph is a frame of a `std::vector<Bitmap>` **strip**. The strips are built at boot by
    `0x40151b94`, and `0x40115e3e` picks the frame from the value.
- **Tables:**
  - the page table in RAM, `0x42433c00 + 0x2c*id`, gives the rows on the knobs and the title;
  - the descriptor table, `0x401f83a4 + 0x3c*row` (`+0x28` long name, `+0x2c` group, `+0x30`
    label, `+0x34` formatter);
  - the display table in RAM, `0x4243425c + 0x44*row`, gives the glyph `std::function` and so the
    strip.
  - **Chorus send glyph:** strip `0x44646bdc`, shared with the external-input sends.
- **Extracted:** 17 fonts, 142 strips and 513 icons, in `out/T5.0/atlas/`. Contact sheet:
  `out/T5.0/index.html`.
- **Mods** (uncommitted, `vendor/elekloader/examples/`):
  - `flanger-ui-dn2`: `ptr`/`keep2` sites for the names and title, plus run-time repointing of 3
    strip vectors to new art. The art is the send, FDBK and TIME (`scripts/t50_flanger_art.py`).
  - `fx-page2-dn2`: a 4th SEND FX page.
  - Candidate `out/T5.0/build/flanger-FP01.syx` (core + both).
  - Hot-patched into stock's snapshot, it shows FLG, "Flanger Send", FDBK and TIME with the new
    glyphs (`out/T5.0/before-after.png`).
  - Brick checker: 9 of 10 PASS. Check 8 (the cold boot) was stopped, so the title change and the
    second page have not been seen yet.
- **Owner's question, 2 pages per send effect: yes on the UI side.**
  - The view's pages are a list `{17,18,19}` (count at `0x40061616`, array at `0x40061624`). A new
    id needs the record accessor `0x400c25d8` patched, and 3 page-id tests in FxPageView remapped.
  - dnfw ran the same mechanism on the unit on 1.11 (LFO4).
  - The real cost is 8 parameter rows per page. There are no spare rows: the proof borrows "Error"
    rows that carry MIDI CCs, so a real build needs grown tables.
  - FX-setup words k 0-24 and 70-100 are unused and zero in the kit, and the frame carries only
    k 25-69.

# Session log — 2026-10-06 (later), T3.11/T5.1 FX revisions after the owner's listening (background agent)

Full write-up: `notes/T3.11-fx-workbench.md` section 12 (12.9: questions for the owner). Nothing in `vendor/` or
`elektron-firmware/` changed; no hardware; nothing committed.
- **Tape delay** (`fx/tapedelay.c`): one head (TAPS gone); CRKL -> **AGE** (hiss, sparse soft ticks and top-end
  loss that follow the echoes; AGE 127: hiss 50 dB, loudest tick 35 dB under the echoes; 0 = clean, bit-identical);
  **resonant loop filters** HPF/LPF/RES (Q to 5, passband trim, sings from ~44 % FDBK, held by the saturator);
  **WID** mono/stereo/ping-pong; DRIV on a knob; TONE and W&F macros for a 1-page layout. [verified by tests]
- **Compressor** (`fx/mbcomp.c`): the stock master compressor characterised in the emulator
  (`tools/sharcvm/tests/comp_model.py`: peak detector, hard knee, "smooth decoupled" smoothing, ATK 0.1+99.9x^2 ms,
  REL 10+1990x^2.5 ms, MUP +24.08 dB, a dB-shaped MIX table; model within 0.02-0.16 dB of the stock code) and each
  band rebuilt on it; MUP replaces GAIN; RAT = 1:1 + the stock 8 ratios; one sidechain for all bands; KNEE/OUT/TIME/
  GTHR gone. [verified]
- **Flanger** (`fx/flanger.c`, was a stub): 0.05-77 ms (MAN = 1 semitone per step, 66 = A4), damped feedback that
  rings as a Karplus-Strong string (pitch within 1.6 cents), 6 LFO shapes + slew, tempo sync, stereo phase + time
  offset, polarity, HPF; 33 KB (needs a home: more than the stock chorus's 4.9 KB). [verified by tests]
- **155 tests pass**; SHARC (selcc) = Mac in 10 configurations (flanger bit-identical, others -117..-128 dB). Cost per
  block: delay 19-24k, compressor 35-52k, flanger 16-18k (stock 5.4k / 16.6k / 14.5k): ~7 % of a block in all, inside
  the ~35 % the unit leaves free. **Two more selcc bugs** (table index clobbered; `float a = X, b = a;` drops `a`),
  worked around. selcc emits no immediate-count shifts (0 in all files; `make sharc` counts them).
- **A/B page** redone: `make stock` then `make listen` (17 groups, 105 files; per-band levels vs dry under each
  compressor render; old renders removed; earlier dry files byte-identical).
- 1-page and 2-page layouts proposed for all three effects (12.3, 12.4, 12.5).

# Session log — 2026-10-07, T1.7b: hardening the brick checker (background agent)

Full write-up: `notes/T1.7b-hardening.md`. Nothing in `vendor/` or `elektron-firmware/` was changed; no
hardware; nothing committed. The four red-team gaps are closed:
- **Gap 1 (validator):** check 6 now pins the in-OS upgrade validator `FUN_400dbdb0` and its crypto callee
  closure (content checksum, HMAC, SHA-256, the "Multiplier" seed, the key mask, the round constants). The
  red-team `danger-validator` is now **refused** (check 6).
- **Gap 2 (DSP):** new **check 11** (`tools/brickcheck/bc_dsp.py`). A changed section 7 must equal
  `--intended-dsp` exactly (no intended image -> "incomplete", never accept), then: stored <= 1 MiB and boot
  stream <= 1 MiB - 1 (ColdFire loader `0x400cf710`/`0x400cf748`), the boot stream parses with a FINAL block,
  no load block into an L1/L2 cache range, no mis-encoded negative-immediate shift (selas's silicon-parking
  form) in changed code, and a `tools/sharcvm` dynamic run (effect init + the whole block handler `0x1c9d6b`
  for a few hundred blocks) that refuses on trap / unimplemented stop / NaN or Inf / a loudness ceiling and
  reports instructions/block vs stock. `danger-dsp` is now **incomplete** (changed DSP, no `--intended-dsp`).
- **Gap 3 (tripwire + gate):** check 7 is labelled a tripwire and now also catches the `danger-computed`
  computed-address idiom (`movea.l #base; adda.l #disp; jsr (a0)` into the driver) -> **refused**; check 6
  states the NOR driver + `FUN_40139104` byte-identity as the real flash gate; new **check 12** drives the
  real in-OS upgrade writer in the emulator over the candidate container and watches every erase/program wire
  address against `[0x80000,0x380000)` (`scripts/t17b_flashwatch.py`, `bc_upgrade.py`; ~3 s from the stock warm
  snapshot, faithful because check 6 pins the writer+driver). An oversized-length demo wraps to the bootstrap
  and is refused.
- **Gap 4 (window):** check 12 adds the upgrade-writer session to the cold-boot watch; scripted menu/key
  sessions are not driven (stated as a limit, with the reason).
- **Verified:** 6 new DSP self-test cases (over-size, cache-range block, bad shift, trap, NaN, changed DSP
  with no intended image) each refused/incomplete by check 11 with the right reason; the 3 red-team files that
  used to pass are now refuse/incomplete/refuse; checks 6/7/11/12 pass stock, EF01 and the T1.9 cores
  (nothing that should pass now fails). Check 12 accepts stock/EF01/DC01/DH01 (all erase/program addresses in
  window). Self-test files and the dynamic watch outputs are under `out/brickcheck/` and `out/T1.7b/emu/`.

---

# 2026-10-12: EF01 on the unit (T1.8)

The user flashed `out/T1.8/EF01.syx` (sha256 `babb1291...41a5`, brickcheck ACCEPT 10/10 in
`out/brickcheck/EF01-2026-10-06/`) over USB with Transfer and reports success. That is the first hardware
result: our rebuild, seal and flash path works on a real unit. Next: prepare the public repo
(GPL-2.0-or-later, fresh history, README with an AI-use section, no personal paths).

# 2026-10-12: T3.8, our code in the DSP section (background agent)

Full note: `notes/T3.8-dsp-splice.md` (10-line summary at its end). Emulators and sharcvm only: nothing
flashed, no hardware, nothing committed; `vendor/`, `elektron-firmware/`, `fx/`, `tools/brickcheck/` and
`tools/sharcvm/` unchanged.
- **Pipeline** `tools/dspsplice/` (`build.py NAME`, `ldr.py`, `stub.py`, `audit.py`, `vmrun.py`, `verify_*.py`):
  selcc -> selas -> seld at fixed addresses -> new blocks before FINAL, the FX bus's CJUMP targets rewritten in
  place (block 83), FIRST argument recomputed -> `elektron-firmware-tool -c 7 -V NAME`. The unit's own depacker
  (acceptoracle, run read-only) gives exactly the intended stream for all three candidates. [verified]
- **selcc and ADI's compiler disagree on preserved registers** (selcc keeps R8-R15, stock code R3, R5-R7,
  R9-R11, R13-R15; measured with random registers). Every hook goes through a generated stub that saves R0-R15,
  I0-I5, M1-M4 and MODE1 with stock-exact absolute stores. Encoding audit: no instruction that neither the stock
  image nor selcc's hardware-validated output uses. Worth reporting to selache (owner's call). [verified]
- **Memory:** code and save area in L1 block 1 `0x2dd600-0x2e7000` (dnfw's proven range); flanger state 33 KB at
  `0x300000` (L1 block 2, FILL-zeroed); FTD1's tape code at `0x310000`, its state in the stock delay's DDR.
- **CG01** (stock chorus, wet x0.5): chorus output exactly half; wet in the output -6.021 dB; rest bit-identical;
  +1,195 instructions/block. **FLG1** (flanger in the chorus slot): SHARC = Mac bit for bit (768,000 samples);
  sends at 0 -> output bit-identical to stock; +2,434 instructions/block (+0.4 % of a 1 GHz block), stack
  +404 B. Knobs: DPTH, SPD, HPF, WDTH drive the flanger's own; FDBK +68 % and MAN 0.9 ms fixed; swelly default
  DPTH 96 SPD 30 HPF 32 WDTH 48; louder than the stock chorus (2.5-6.7 dB). **FTD1** (+ tape delay): SHARC vs
  Mac -103.8 dB; +18,707 instructions/block (+2.8 %).
- **Brick checker** (full runs, `--intended-dsp`): CG01, FLG1, FTD1 all **ACCEPT 12/12**.
- **For the owner:** `out/T3.8/FLASH-FLG1.md` (vault copy `code/Digitone2/T3.8/`); CG01 is an optional smaller
  first step, FTD1 comes after FLG1 works. T3.9 row updated.
- **Suggestion (not done, it changes the gate):** check 11's dynamic run feeds only the reverb; adding chorus
  and delay sends would make a replaced effect run on signal inside the gate too.

# 2026-10-12: FLG1 on the unit (T3.9, M3)

The user flashed `out/T3.8/FLG1/FLG1.syx` (sha256 `72c2690c...efed6`; brickcheck ACCEPT 12/12 with the
strengthened DSP gate, `out/brickcheck/FLG1-2026-10-12/`) over USB and reports: "IT WORKS PERFECTLY". The first
new code running on the Digitone II's SHARC: the flanger from `fx/flanger.c` in the chorus slot, spliced by
`tools/dspsplice/`. Milestone M3 reached. The splice method (selcc, fixed-address link, blocks before FINAL,
register-saving stubs) is now proven on silicon, so FTD1 and later effects reuse it unchanged.
Next: FTD1 (flanger + tape delay) re-checked with the strengthened gate (its earlier ACCEPT ran the delay slot on
silence); then the user's listening notes decide the flanger's fixed knobs and FLG2.

# 2026-10-12: FTD1 cleared; dnfw's reply

- **FTD1** (`out/T3.8/FTD1/FTD1.syx`, sha256 `14123a67...8f88`) rerun with the strengthened DSP gate:
  **ACCEPT 12/12** (`out/brickcheck/FTD1-2026-10-12/`; dynamic run 1,500 blocks with all three sends at full
  volume, peak 0.683, 341,040 instructions/block vs stock 320,281). Its earlier ACCEPT had run the delay slot on
  silence. Guide `out/T3.8/FLASH-FTD1.md` (vault copy `code/Digitone2/T3.8/`).
- **dnfw replied** on angellinares/dn2_firmware_explore#49: busy shipping their wavetable machine beta, wants to
  watch our progress for a few weeks before collaborating, and asked us to "check the licensing in your files".
  Read-only audit: `notes/license-audit-2026-10-12.md` (no dnfw code or prose copied; missing SPDX/NOTICE, two
  uncredited GPL-2.0+ adaptations from digikit and elekloader, one README sentence close to theirs, two notes
  worded like licence avoidance). Fixes wait for the user's go.

# 2026-10-12: licence notices and credits

After dnfw's "check the licensing in your files", a read-only audit (kept out of the repo, `out/license-audit-2026-10-12.md`,
vault copy) found no dnfw code or prose copied, but no licence lines, no named copyright holder, two uncredited
GPL-2.0+ adaptations and some bad wording. Fixed with the user's go:
- `NOTICE`: copyright (naturarum and contributors), the GPL-2.0-or-later grant, code adapted from other projects
  (digikit, elekloader, selache MIT with its licence text, UCL, octabam) and the findings we build on, per task.
- `SPDX-License-Identifier: GPL-2.0-or-later` in all 150 code files; origin lines in the adapted files
  (`scripts/decompile_dump.py`, `tools/brickcheck/bc_syx.py`, `t33_frame.py`, `t60_cf_frame.py`, `t32_emu_probe.py`,
  `t37_compare.py`, `ele3_unpack.py`, `tools/dspsplice/audit.py`, `hmain.c`, `t60_probe.ldf`).
- Our own wording for the README's firmware sentence (it was close to dnfw's); the README's credits now say what we
  build on; `notes/prior-art-2026-10.md` no longer reads like licence avoidance; T5.0's wrong "dnfw relocated the
  table" fixed inline; FIRMWARE.md says the 1.12 file is Elektron's own download.
- Kept, by the user's call: `analysis/rtti_classes.json` (class names and addresses, for interoperability).
- Checked: every .py compiles, every shell script parses, `fx` `make test` 155/155.

# 2026-10-12: T5.2, the tape echo in C (background agent)

Full note: `notes/T5.2-tape-echo.md`. The owner changed the delay's direction: an RE-201 style echo with 3 heads
picked by MODE, 8 controls (TIME, MODE, INTENSITY, AGE, CENTER, BW, WIDTH, PAN). `fx/spaceecho.c/.h`, reusing the
tape engine; `fx/tapedelay.c` (FTD1) unchanged and its renders bit-identical.
- Heads 1:2:3 (Roland GX-1/RE-202 manuals), MODE order 1, 2, 3, 1+2, 2+3, 1+3, 1+2+3 (RE-202; RE-201 [inferred]).
  INTENSITY 1.1 x^1.5 on the sum of active heads; AGE = wow, flutter, hiss, crackle, top loss, drive; BW 127 is an
  exact bypass, BW 0 a half-octave band at +6 dB; PAN MONO/ALT/RND; motor inertia on TIME glides.
- `make test` 282/282 (127 new: head positions per mode, transparency, BW bypass, no clicks on any knob, 120 s fuzz
  + 300 s silence). SHARC vs Mac: bit-identical to -108 dB (worst case, selcc's division in a runaway loop).
  Cost 18.4k (one head) to 38.0k (three) instructions/block; worst 48.6k mean, 67.9k peak; state 4,163,232 B (fits
  the stock delay's DDR with 31.6 KB spare), code ~38 KB.
- A fifth selcc bug: the preprocessor substitutes macro parameters inside number literals (`1.0f` -> `1.0x`);
  worked around, repro in the note 6.2.
- Page: 6 stock rows map (TIME, X->PAN, WID->WIDTH, FDBK->INTENSITY, HPF->CENTER, LPF->BW); MODE and AGE need 2 more.
  Open questions for the owner in the note's last section (vault: `TAPE questions.md`).

# 2026-10-12: T6.1, can the parameter table grow? (background agent)

Full note: `notes/T6.1-table-growth-study.md` (task id T6.1 reused; the old T6.1 "map the stock compressor" is now
T6.4). Emulator (hot-patched RAM) and static analysis only.
- **Answer: yes, with conditions.** High confidence for the table itself, medium for "behaves like stock
  everywhere" until a cold boot of a grown build and a session on the unit.
- **Row ids are never saved:** kits, sounds, p-locks, LFO and mod destinations are stored by slot k through fixed
  k -> stored-id tables [verified]. A new row's effect on projects depends only on its k and display flags.
- **114 sites**, all same-length operand edits: 56 base references, 58 row-count compares (55 functions; T5.0's
  "about 84" was an over-count). Relocated to our DDR with all sites patched and the boot-time maps rebuilt: 25
  screens byte-identical to stock, slot and CC/NRPN maps identical; with 8 rows added, the new knobs draw, turn,
  show value text and write the kit's FX setup through the stock setter [verified, emulator].
- **Risks found and reproduced:** (1) lockability comes from display flags (bits 0 and 3), not the group: a new FX
  row copied from a lockable template took a p-lock that was saved as a lock on sound slot 70 (filter envelope
  delay). **T5.0's `fx-page2-dn2` has this bug** (SHPE copies display row 0x63); set flag bit 3. (2)
  `ParameterUpdateCache` (MIDI CC/NRPN input, 17 lanes x 0x141) overflows for a new row: a CC corrupted the other
  bank and the flush sent bogus changes for track 1 rows 0x18/0x19. Resize it or keep new rows out before any new
  row gets a CC. (3) Per-row rules and id tests (MIDI CC out sends only rows 0x69..0x83 on the FX channel; section
  3.4's list: free surviving k, 0 = classic, no randomiser, no CC in 32..63, Overbridge id > 387).
- **Where growth matters:** new synth parameters: every machine has free k slots that survive save/load (FM Tone
  2, WaveTone 15, FM Drum 10, Swarmer 32, the unused 5th machine 40). Shared filter/amp parameters are limited by
  storage, not rows (k 65 and 100 are lost on save).
- **Cheapest extra knob per send page, no growth:** stock row 0x7a "Delay FX Routing" (k 40) on the empty delay G
  slot (one page-slot write at run time `0x42433f0c` <- 0x7a, plus name/range/formatter data); proved as "Delay
  Mode", 0..6, saved per kit (stored id 16). Reverb G: row 0x83 (k 48). The stock DSP never reads frame word
  `0xa18`, so new DSP code can. Catch: every existing kit stores 1 there, so 1 must mean the classic behaviour.
- Not established: Overbridge with unknown ids, rounded-size arrays, MIDI CC out for new rows, the randomiser,
  +Drive save/load across builds, a cold boot of a grown build, the 1.12 per-machine SYN page table.

# 2026-10-12: T5.0b, FTN1 renames the FX pages (background agent)

Full note: `notes/T5.0b-rename.md`. **FTN1** (`out/T5.0b/FTN1.syx`, sha256 `60d1cd1f...58e8`) = FTD1's section 7
byte for byte + core-dn2 0.1 (same .elemod as DC01/DH01) + `fx-rename` 0.1 (elekloader fork, `examples/fx-rename-dn2`,
pushed on `naturarum/elekloader` `dn2-1.12`). Brickcheck **ACCEPT 12/12** with both intended images
(`out/brickcheck/FTN1-2026-10-12/`); cold boot main screen identical to stock.
- 29 sites, 195 bytes of strings, all data: 23 descriptor name pointers, 6 `pea` operands (two page titles, two page
  short names, two page boxes). The titles need no boot code: the core copies the strings before the page records
  are built, which closes T5.0's open cold-boot item.
- Names: SEND FX 3 "Flanger (3/3)" box FLG; SEND FX 1 "Tape (1/3)" box TAP (TAPE is 15 px, the box holds 13);
  track FX, the flanger page's G, FX MIX and EXT MIX (LTAP/RTAP, LFLG/RFLG with DUAL), LFO DEST lists, DEST box
  "FX TAPE". Knob labels unchanged; CC numbers unchanged.
- Evidence: 28 screens, same keys on stock and FTN1: 7 identical, the other 21 differ only inside renamed words;
  LEDs identical; after 14 knob turns, an LFO destination and two p-locks, the parameter mirror and the DSP frame
  are byte-identical to stock.
- Found: the rows' group-name pointers are never read (T5.0 renamed them for nothing); an unreferenced second table
  of old names at `0x401d0f04`; the FX MIX knobs are the effect pages' VOL (k 31, 39); elektron-firmware-tool `-V`
  cannot overwrite a version field elekloader set; T3.3's frame capture refuses a modded main OS (scratch copy used).
- Note for later sessions: in `vendor/elekloader`, `origin` is irpina's upstream; our fork's remote is `naturarum`.

# 2026-10-12: FTD1 on the unit

The user flashed FTD1 (flanger + one-head tape delay) over USB: it works. Their verdict on the delay: "sounds not
amazing, but that's not an issue"; the repitch on TIME changes is "very interesting" (the delay-time glide, tau
0.12 s, playback speed held within 0.5x..1.5x). The tape echo (T5.2) is the delay's next design. Next on the unit:
DH01, then FTN1.

# 2026-10-12: T6.5, the parameter table grows (background agent)

Full note: `notes/T6.5-table-growth.md`. Mods on our elekloader fork (`dn2-1.12`, pushed to the `naturarum` remote):
`examples/param-grow-dn2`, `param-rows-dn2`, `param-test-dn2` (emulator only, never flash). Tests: 25/25 with
`ELEKLOADER_CROSS=m68k-elf- ELEKLOADER_DN2_SYX=<stock .syx> uv run --with pytest python -m pytest tests/test_digitone2.py`
(without ELEKLOADER_CROSS the tests "fail" with a Skip).
- **GT00** (`out/T6.5/GT00.syx`, `4cfe8056...d13d`) = FTN1 + param-grow: the table is copied at boot (from the C start
  call at `0x40000568`, before any OS code) to `0x47D00000-0x47D10000` (inside the DDR stock never touches, T1.3/T1.9),
  room for 0x180 rows (ceiling 0x1e0 with same-length edits). 149 sites: 56 address operands, 57 bounds + the display
  accessor's head, 33 `ParameterUpdateCache` constants (incl. a hidden `move.b #-0x14`); the 5 look-alikes untouched.
  The display table stays; its reader `0x400c257c` jumps to code giving new rows their own entries. Static table
  impossible (no room; the image's tail is cleared at boot by `0x400004b2`).
- **GT01** (`4c64c5dc...e41e`) = GT00 + 17 inert rows for the compressor (not lockable, no CC, on no page; FX slots
  70..86). Both **ACCEPT 12/12** (`out/brickcheck/GT00-2026-10-12/`, `GT01-2026-10-12/`).
- Evidence vs FTN1: boot order by read/write watches from reset (first OS reader at 109.4M, after the copy at 26.2M);
  the same tasks and main screen; boot maps and rows 0..0x140 field by field; p-lock records; LFO list (67 screens);
  randomisers; copy/paste; MIDI out; a 7,100-message CC/NRPN flood (the same 991 cache writes, none outside it); the
  12.9 MB working project image byte-identical. Screen tours (218) differ only by emulator timing noise, as FTN1 vs its
  own rerun.
- **Storage for the compressor:** a kit save/reload keeps exactly k 25..69 (stored ids 1..45); k 70..100 are not saved
  (written into stored id 0, the fold sink). The FX record's 28 words +0x60..+0x97 are never read or written: the
  compressor's ~20 values go there through hooks (T6.0). The DSP frame carries k 25..69 only.
- **Left for the unit:** Overbridge with ids 0x400+, a real +Drive save/load (digikit cannot: SAVE ERROR, FORMAT writes
  nothing), a power cycle, MIDI CC out of new FX rows (goes out on the set's channel), the heap (+12.8 KB, free space
  not measured).

# 2026-10-13: DH01 on the unit

The user flashed DH01 (core-dn2 + midi-hooktest): it boots and works, so our core's boot path runs on the unit
without harm. The MIDI test was read on the DN2's TRIG page (held trigs), which shows the pattern's stored data:
the hooktest never changes that, only the bytes leaving the MIDI port, so the test is not done yet (M1 stays open
until MIDI OUT is watched). A background investigation was started on the wrong premise and stopped. FLASH-DH01.md
now says to watch MIDI OUT, not the screen. Next: FTN1, whose page titles come from the core's RAM image, so
"Flanger (3/3)" on screen also proves the boot copy on the unit.

# 2026-10-13: FTN1 on the unit

The user flashed FTN1 (FTD1's DSP + core-dn2 + fx-rename): "tape and flanger + test all looking good. no bugs. all
text display good". The page titles come from the core's RAM image, so the core's boot copy works on the unit, and
data-only mods through the core are proven. Next: GT00 (table moved), then GT01.

# 2026-10-13: GT00 on the unit

The user flashed GT00 (FTN1 + param-grow: the 321-row table copied at boot to 0x47D00000 with room for 0x180 rows,
149 sites patched): "all good. saved and loaded fine. looks good". So the relocation works on the unit, including a
+Drive save and load (the emulator could not test that). Not yet reported: Overbridge, a cold power cycle. Next: GT01.
- 2026-10-13, later: GT00 also passes a cold start (unit off for a while, then on). The user is flashing GT01.

# 2026-10-13: GT01 on the unit

The user flashed GT01 (GT00 + param-rows: 17 inert rows, 0x141 -> 0x152 in use, room for 0x180): "all good". The
grown table runs on the unit. Next: the 3-band compressor (map and plan running: notes/T6.4-compressor-map-and-plan.md).

# 2026-10-13: correction, dnfw grew the parameter table first

Wrong since 2026-10-06 (main session): the claim that dn2_firmware_explore never grew the descriptor table. Their
lfo4 mod moves it and adds ten rows on 1.11 (`docs/lfo4-build-plan.md` 2026-09-21, `src/dnfw/patch/paramtable.py`;
on their unit that day; `lfo4` "confirmed on hardware" in their README). Our own survey had recorded it
(notes/prior-art-2026-10.md: "a relocated parameter table `0x46900000`"); the 2026-10-06 "correction" in T5.0, the
2026-10-12 inline fix, T6.1's and T6.5's overlap sections and our README ("as far as we know, the first time anyone
has grown this table", pushed in bdf85c9) carried the error. Caught by the fact-check of the public write-up.
Fixed in README, NOTICE, T5.0, T6.1, T6.5. Rule from their work, kept by ours: we raise the map builder's bound,
which is safe only while every new row keeps k <= 100.
- New: `docs/parameter-table-growth.md`, the public write-up (drafted, fact-checked and reader-checked by a workflow),
  and a "Latest" section in the README.

# 2026-10-13: T6.0c, dnfw's frame census checked (workflow)

Full note: `notes/T6.0c-frame-census-dnfw.md`. dn2_firmware_explore re-ran our frame census on 1.11 with a stricter
rule (a word counts only if flipping it changes DSP memory). Our check in sharcvm, with that rule, agrees [verified]:
the 30 tail words, `0x2a`, `0xa18` and slot +0x50/+0x6e change no DSP memory, MMR store or instruction count (48
valid scenarios, 12 with random voices, a separate re-run; controls detect one-word changes). So the tape echo's AGE
in `0xa18` and the compressor's values in the tail are safe. Two words to avoid: `0xa28` (k 48) is kept as a flag byte
`0x2579d4 = (value != 0)`, so T6.1's "k 48 on reverb G" needs a range that never sends 0; `0x9a8` is row 15 slot +0x40
(k 57), a real dependence for machine type 0. Their open questions answered: I0 comes from the owner word `0xa5a+2r`
(`0x1c293e` -> DM `0x257898+2r` at `0x1c2992`; I0 = `0x258f68 + (sext16(2*owner) << 7)`, I1 = `0x259f68` + the same,
one block late, no clamp: mods must keep owner words in 0..15); their runner's stops are owners whose row lands in
core MMR space `0x30068..0x3ff68` (mechanism verified, 227 stops in 2,000 variants; that their three frames are these
is [inferred]). Notes to update later: T6.0 1.2, T6.1 4.3 (listed in the note's section 7).

# 2026-10-13: T6.4, the compressor mapped and planned (workflow)

Full note: `notes/T6.4-compressor-map-and-plan.md` (five lenses, each checked by a skeptic; section 7 lists what
they changed). The stock master compressor (`0xb8541d`, called at `0x1c215c`) is mapped end to end: k 60-67 with
their laws (THR 60v-60 dB; ATK/REL tables; MUP 0..24 dB; RAT 1.5..20; SCS 0..18; SCF table; MIX tables; VOL after the
overdrive), rows `0x96`-`0x9f` (group 0x14, never lockable), sidechain sources, and MIX 0 = pass-through at gain
0.99999404 [verified]. The plan: three band pages (ids 40-42) replace the Compressor page in the MIXER list; band rows
are GT01's k 70-86; SCS, MIX and VOL shared; SCF to the FX Mixer page's empty knob D; one gain-reduction meter per band
from DSP reply half-words 8-10 (11 = deepest band, for Overbridge); a page-record collection in core-dn2 0.2 so all
new page ids have one owner. Stages CMP0-CMP3, each flashable. Risks: a NaN latching the master silent (guard and
reset mandatory), the tape echo competing for the same DSP memory block, no load meter on the unit yet (G6).
Owner questions in the note's 6.3 (vault: `Compressor questions.md`).
- 2026-10-13, owner answers to T6.4's questions: SCF dropped (each band's detector sees its own band; detectors at
  neutral SCF 64; FX Mixer page stays stock; old full-band kits let slightly more bass into the detector than stock's
  default SCF 80); crossover ranges OK; ratio 1.00 per band added; old projects open full-band. Reply to dnfw #49
  (census answers + table news + apology for our README's "first") posted with the owner's go.

# 2026-10-13: T5.3, SE01 (the tape echo for the unit) built (workflow)

Full note: `notes/T5.3-tape-echo-on-the-unit.md`. **SE01** (`out/T5.3/SE01.syx`, `760ff3f8...c538`) = GT01's main OS +
`fx-echo-dn2` (elekloader fork, pushed) + section 7 = FLG1's flanger + the tape echo in the delay slot (recipe SE01 in
`tools/dspsplice/build.py`; glue `src/se_glue.c`; `verify_se.py` PASS). Brickcheck ACCEPT 12/12
(`out/brickcheck/SE01b-2026-10-13`). Built in parallel (DSP, ColdFire), combined, reviewed by two adversarial reviewers,
then fixed:
- **Major, fixed:** with three heads and high FDBK the echo held a wet level of 4.24 (stock's runaway: 0.53). A
  memoryless ceiling on the wet output (linear to 0.5, knee to 0.70 at 0.9) bounds it; below the knee the output is
  bit-identical to the first build. `make test` 287/287.
- Knob mapping verified in sharcvm: X arrives as 256 x index; AGE from frame word 0xa18 (low half of DM 0x25cea4),
  k40 <= 1 = clean (old kits); WID fold with a +-1 dead zone (64 exactly mono).
- Memory: TAPE state 4,163,304 B in the stock delay's DDR; code `0x308400-0x311c3e` (L1 block 2).
- Cost: 355k instructions/block mean (stock 320k, FTD1 341k), worst 391k: est. ~71 % typical, ~78 % worst, above the
  owner's 2026-10-13 budget in the worst case. Stack 1,672 B of 4,000.
- **A sixth selcc miscompile:** `t->last[k] = v` after a call, k a parameter, forms the address from the wrong
  register; the first glue wrote knob values into the tape. Avoided (constant indices; the whole tape checked in
  verify_se.py); 9-line repro in se_glue.c's header (for the selache report). Also: `se_run` made non-static (selcc
  inlining deepened the stack past sharcvm's 2,032 B).
- Minor, open: AGE label doesn't show its value while turning; WID's centre step changes an existing tail by 6 dB;
  TIME capped below 68 BPM (head 3 must fit); selcc accepts the negative-size typedef slot guards (add a size check
  to build.py).

# 2026-10-13: T6.3a, CMP0 built (workflows)

Full note: `notes/T6.3-cmp0.md`. **CMP0** (`out/T6.3/CMP0.syx`, `03598e3f...`) = GT01's main OS (relinked by
`scripts/t63_combine.py` with version CMP0) + section 7 `dd78e1d8...` (905,988 B) = FTD1 + the 3-band compressor at
`0x1c215c` (code `0x308400`, state `0x2e1c40`), on the stock Compressor knobs (all bands from struct `0x257964`; SCF
dropped, detectors at 64; crossovers 196 Hz / 2.61 kHz). Brickcheck ACCEPT 12/12. The first build run was cut off by a
usage limit after the DSP work; a second run confirmed it, combined, reviewed and fixed.
- `verify_cmp.py` PASS: (a) one band vs stock 0xb8541d within 0.0011 dB static, p99 0.0014 dB on program; (b) SHARC vs Mac
  -115..-124 dB, bit-identical at MIX 0; (c) MIX 0 output bit-identical to FTD1 over 2,000 blocks (reply differs only
  at word 0 = cycle count and half-words 8-11 = band meters); (e) 18/18 NaN/inf injections: one silent block, then
  finite, master never latched; (f) SCS 0-20, DUAL on/off; (g) image diff, encoding audit, depacker. Stack 1,700 B.
- `tools/dspsplice/build.py` now runs a real layout/overlap check for every recipe (SE01's review: selcc accepts the
  negative-size typedef guards); four bad layouts refused; CG01, FLG1, FTD1, SE01 rebuild byte-identical.
- Cost (calibrated estimate): typical 71.6 % (MIX 0) to 73.3 % (MIX 39); worst 75.8 % (W5: self-detection, MIX 0<->64,
  RAT moving, noise, FX fuzz). Over the owner's targets; hand-written crossover/gain loops are worth ~5 points.
- Reviews: proof (d) had measured the worst case only on the cheap key path (fixed: 12 configurations); loudness
  claims were too low: at the same knobs CMP0 is up to +5.2 dB RMS / +8.0 dB peak louder than stock on sustained sounds
  (three bands each with full makeup), -3 to +2 dB on mix and drums; guide and listening page corrected (chords and pad
  groups added). Open, minor: the guard doesn't reset derived control state; a trip at heavy settings gives a loud
  50-80 ms burst (envelopes restart at no gain reduction with full makeup); no SHARC-vs-Mac check of the dry-crossfade
  branch taken on kit changes.

## CMP1 and CMP2 (T6.3b, T6.3c), `notes/T6.3-cmp1.md`, `notes/T6.3-cmp2.md`

CMP1 (the Low/Mid/High pages with meters) works on the unit (2026-10-14). CMP2 (band knobs live through the SPI frame
tail, comp-link-dn2 0.1) built 2026-10-17 by one agent, reviewed by one: `out/T6.3/CMP2.syx` `d8551470...`, ACCEPT 12/12.
The review found the flashed CMP1's compressor missing from the tree (guard 2^16, no #16 check): now frozen in
`tools/dspsplice/src/cmp1/`, recipe CMP1 rebuilds `ee82aa7c` again. CMP2 injection 0/14,762 failed. Guide fixed for the
power-on state (all band values 0). Next: CMP3 (kit storage). Owner, 2026-10-17: Beads (granular only) in the chorus
slot; CPU judged by ear; the weekly usage limit is tight (one agent + one reviewer per build).

**2026-10-18, CMP2 stops the DSP (paused until Tuesday 2026-10-20).** LOW MUP (sometimes LOW ATK/REL) stops the DSP for good on the unit. Diagnostic builds CP2D (load meter: ~50-60 %, so not CPU) and CP2E (heartbeat, breadcrumbs, probe switch) showed: the stop is in `cmp_tail_apply`, only when the LOW MUP block runs, and that block differs from MID/HIGH only by address (~0x3166a6 in L1 block 2, first used for code by CMP2). Next: CMP2F (move cmp_tail to code4, watermark free L1, per-page code checks), started in `tools/dspsplice/src/cmp2f/` and unfinished; notes/T6.3-cmp2d.md, notes/T6.3-cmp2e.md. CMP3 is on hold (same code layout question; re-check its placement). The sharcvm leak that froze the Mac is fixed (`VM.__del__`, tools/sharcvm/memguard.py); `tools/memwatch.py` is a repo-only memory watchdog for unattended runs.

**2026-10-21, the compressor is done: CMP3 on the unit.** CP2F (cmp_tail moved to code4) fixed CMP2's LOW MUP stop; its watermark scanner stayed empty, so nothing writes `0x315f8c-0x318000`: code there fails on the chip (cause unknown); build.py's `forbid` key refuses it. CMP3 (`out/T6.3/CMP3.syx` `28f10cba...`, 12/12) = CMP3A's features (storage per kit, per-band MIX, seeding) on CP2F's layout + GR meters (2 px/dB, 0.5 s hold, 20 dB/s fall). Owner 2026-10-21: works well, LOW MUP fine, old projects sound about the same; wants the meter to **breathe like the stock one** (follow the gain at the band's REL, keep dB), next build. Storage review (notes/T6.3-cmp3-review.md): OK; fix in comp-link 0.3: read `live` before the stock call in `compl_update`, restore id 0 unless k 0..24 named. Next: the merged line CMP3 + TAPE (FDBK stock law, T5.4), a layout study first (block 2 is tight). Owner idea: a spring reverb as an optional reverb (a build-time choice).

**2026-10-21/22, SC01 stops the DSP; CMP4 is the stable base.** SC01 (CMP3 + TAPE, notes/SC01.md) on the unit: DSP stops on echo knob turns (most with CNTR/BW), on FDBK, and at random while idle; UI fine. Every echo knob turn and every crackle/RND jump runs code SC01 placed in L2 (A: the echo's knob code and its fxmath copies; B: crackle, mb_restart), where none of our code had run. sharcvm soak (`tools/dspsplice/soak_sc01.py`, notes/SC01-soak.md): 74.4 min of audio on the crash recipes, 0 faults, so the code itself is unlikely. SC02 plan (notes/SC02-plan.md): the proven code map is 83,838 B; with the flanger kept, SC02 is 13,054 B short (5,752 B of same-sound savings measured; selcc ignores -O). Owner 2026-10-22: park the echo, stock delay back, keep the compressor and flanger. **CMP4** (`out/CMP4/CMP4.syx` `c1df74aa...`, 12/12, notes/T6.3-cmp4.md): CMP3 + stock delay (hooks restored, code2 not loaded) + breathing meters + comp-link 0.3 + flanger-names-dn2 0.1; lockstep with CMP3 8.87M/8.87M samples (meters aside), delay bit-exact to stock on 9 cases, soak 990k blocks clean; build.py checks every code section against the proven map. **Owner 2026-10-22: "cmp4 looking very stable!"** Rule from now on (memory dsp-code-placement-rule): our DSP code only where ours already ran on the unit; probe new places first. FDBK normalised by the number of heads is done in `fx/` (SC01's echo frozen in `src/sc01/`). Next: Overbridge fix, flanger retune (same memory and load, no new code), terminal macOS patcher, release candidate.

**2026-10-22/23, Overbridge, the flanger retune, the patcher and Digiwerk.** **OB01** = CMP4 + os-version-dn2 0.1 (the version replies say 1.12; notes/OB01-overbridge.md): owner "overbridge works fine". **FL01** = OB01 + the flanger retune (knob C is TIME, 0.05 ms phaser-like, 32 = CMP4, 127 chorus; WDTH 127 wide; notes/T5.6 6): owner 2026-10-23 "seems to be working very well". **FL02** (built, brick check running at commit time) = FL01 + the stock compressor glyphs on the band rows + flanger tempo sync with FUNC + turn on SPD (notes/FL02.md, notes/T5.6 7). **Digiwerk Patcher** (tools/patcher/, notes/R1.1-patcher.md): macOS app + Terminal tool that rebuilds a tested build from the user's own Elektron 1.12 file (no Elektron bytes shipped, output hash-gated), packs, the pixel identity (docs/identity/: CMP3, FLNG, TAPE, SPNG; never the tape echo's trademarked name in public), Elektron-site styling; team naturarum CTWUYGFLF6, not notarized yet. Public name **Digiwerk** (repo stays dn2-cfw). ROADMAP "Release: Digiwerk" R1.1-R1.7. The memory probe PB01 (notes/PB01-findings.md) was halted twice by a safety classifier before writing anything; the owner decides. Ideas: USB class-compliant multitrack (notes/USB01-...), Windows patcher, a bigger patcher with the full brick check.

**2026-10-24/26, SP01, the compiler fix, and the docs out.** **SP01** = DJ01 + SPNG in the reverb slot (notes/SP01-spring-pack.md, 12/12): on the unit 2026-10-26 stable, the sound "not there yet, but promising" (the tail cycles: the springs' round trips near 1 : 7/6 : 7/5 pile up every ~380 ms; 1.5-5.5 dB under the stock reverb). **SPNG v2** on the Mac (notes/T5.5 section 9, `fx/proto/spng-v2/`, A/B `out/T3.11/spng-v2.html`): ratios 1 : 1.21 : 1.32, a 30-degree rotation cross-feed, a 0.25 ms random wobble with cubic reads, +4.7 dB; repeat score 0.52 -> 0.12 (stock 0.14). Waits for the owner's listen and their MODE/DWEL redesign; then SP02 = DC02 + v2 (freeze SP01's spring sources first). **DC02** = DJ01 with the peephole pass on selcc's output (tools/dspsplice/peephole.py, -5.3 KB, bit for bit; notes/DC01-compiler-fix.md): on the unit 2026-10-26 "seems stable and sounds identical"; the base for the next packs. The flanger's new-kit TIME is 32 since FL01 (flanger-names-dn2 0.2). Owner 2026-10-26: release without waiting for the spring; README, CREDITS and docs/DEVELOPERS.md published (minimal, nothing promised); docs/release/digiwerk-0.1.0.md stays local until the release.

**2026-10-26, Digiwerk 0.1.0 out, and SP02.** Digiwerk 0.1.0 published (tag v0.1.0: the base + DJ01, the notarized
patcher; docs/release/digiwerk-0.1.0.md). The Déjà vu LFO's credit is now on the LFO itself (Kári Garðarsson's design
from the Digitakt II, after Bezronczek's original on the Syntakt); Overbridge is compatibility, not a feature. SPNG's
knob D is **DIRT** (owner: DWEL was unclear and faint): the soft clip on the wet output, drive 36 dB x (knob/127)^1.06,
made up as measured with 5.5 dB left (about +6 dB at 127), 0 a bypass. **SP02** = DC02 + SPNG v2 with DIRT
(notes/SP02-spring-pack.md): `out/SP02/SP02.syx` `4dc2d221...`, ACCEPT 12/12, every check of SP01's redone on DC02;
the guide `out/SP02/FLASH-SP02.md` (also in the vault, code/Digitone2/SP02/). SP01 keeps v1 in
tools/dspsplice/src/sp01/ and spring-names 0.1 in scripts/sp01/ (both rebuild byte for byte). Old kits bring D = 50
(GAIN's stock default): DIRT 50 on old projects (owner chose the full knob). Next: the owner flashes SP02.


**2026-10-27, base 0.2 (BA02).** The owner picked light features for the base (vault Base ideas.md): the LFO
ONE/HALF fix, Déjà vu in the track's key, the arp's SHUF and RAND (a Turing mode to design: vault Turing arp.md, the
owner's idea: the loop's live values where the arp's offset steps are drawn, ARP LENGTH as its length; four questions
to the owner there), a Digiwerk boot mark; later the arp on MIDI tracks (without CC p-locks first) and readable values
(per pack). **BA02** = DC02 + lfo-dejavu 0.2 (ONE/HALF from the start phase then hold, both evaluators; WAVE 16 KEY,
the track's own KEYBOARD SETUP scale and root) + arp-modes 0.1 (SHUF, RAND) + boot-mark 0.1 (DIGI over WERK in the
intro's tunnel, the owner's pick B of three): notes/BA02-base-0.2.md, `scripts/ba02_build.py` 31/31; harnesses
`ba02_lfocheck.py` (with the EMAC done as the chip does it: digikit halves fractional products), `ba02_arpcheck.py`,
`ba02_bootmark.py` (the stock intro run offline). `out/BA02/BA02.syx` `a3fefcaf...`, brick checker ACCEPT 12/12; the
emulator's cold boot reaches the main screen, mark B in the intro. lfo-dejavu 0.1 frozen in scripts/dj01/ (DJ01
rebuilds byte for byte). CREDITS.md: the dnfw/DNX entries say "Inspired by their research" (the owner's wording), and
dnfw's list names the ONE/HALF, arp and intro findings. The guide `out/BA02/FLASH-BA02.md` (also in the vault,
code/Digitone2/BA02/). Next: the owner flashes BA02 (SP02 also waits; either first); the Turing mode in a later build
once its design is agreed.

**2026-10-28, BA02 on the unit.** ONE/HALF "great improvement", KEY "works flawlessly" (DEP's whole range stays in the
scale), SHUF and RAND "work amazingly well"; the start-up animation "upside down. but works, albeit a bit slow".
Upside down it is: the panel's rows run up (setPixel's y = 0 is the bottom row, digikit's emu/panel.py) and bm_draw
wrote the picture top-down; first read wrongly as upright from digikit's setPixel capture (y 0 at the top). Fixed in
BA03's boot-mark 0.2 (row r at y = 63 - r). My first previews were also wrong after frame 65 (frame 0, the tunnel
table's build, was capped at 50M instructions). The cost per frame is the same with Elektron's emblem: the speed is
stock. `ba02_bootmark.py` fixed (notes/BA02 section 6). SP02 still waits for its flash.

**2026-10-28, BA03: the Turing arp and the boot mark the right way up.** The owner: "turing arp: GO!" (the vault's
Turing arp.md as proposed); the arp on MIDI tracks next, "without cc plocks, but ideally with shuf, rand and TM"; then
the patcher made modular (mockup and questions: vault Patcher modules.md). BA03 = BA02 + arp-modes 0.2 (TM: MODE
7..107 with LOOP CHANGE = MODE - 7; a 16-bit loop per track moving at every step, rests too through a hook on the
step's rest test 0x4002a108; the ARP menu: TM's name in CHRD's slot, knob A holding at TM and bringing back the
track's LOOP CHANGE, knob E LOOP CHANGE, the step graph as the loop's bars, live through the menu's tick) + boot-mark 0.2
(row r at y = 63 - r: the panel's rows run up). notes/BA03-turing-arp.md; `scripts/ba03_build.py` 31/31;
`ba03_arpcheck.py` all pass (2,400 TM steps; every other mode BA02's note for note); the emulator shows the menu and,
with the audio clock, the arp running in TM. BA02's arp-modes 0.1 and boot-mark 0.1 frozen in scripts/ba02/ (BA02
rebuilds byte for byte). Emulator note: late in a long run with `--ssi0-hz` knob turns are lost on any menu (BA02's
too). Beads (owner asked): not started; the agreed first step is still the Mac-only study.

**2026-10-28, the patcher's modules: decided.** Slots as in the mockup (out/patcher/mockup/, vault Patcher
modules.md); brick-check-only builds shown; combinations that fit shown greyed and built and checked here before
they're offered (local checks on the user's Mac stay an idea, R1.4); a manual in the patcher: a MANUAL page in the same
window, one entry per base feature and effect (from the release notes and README), the base strip's chips and the
effect tiles open their entries; Overbridge out of the strip. Order: BA03 on the unit; the patcher (Mac only); the
MIDI arp (BA04); every fitting combination built on the final base and checked; release 0.2.0. The patcher work is a
big stage: start it in a fresh session from this entry.

**2026-10-28, BA03 on the unit: TM not what was meant.** The owner: a change alters several notes, and TM needs a
chord held for several notes; wanted: hold one note and the loop makes a melody from it, a change altering one note.
BA03's TM is the module's shift register (one flipped bit passes through 8 notes; notes picked among those held). Not
committed or pushed (the owner: "we're not totally clear what the Turing machine is"). TM v2 proposal and four
questions in the vault's Turing arp.md (root = the held note, the track's scale over RANGE, a loop of ARP LENGTH
notes, LOOP CHANGE = the chance a step's note is replaced). Everything of BA03 stays local: fork arp-modes 0.2 and
boot-mark 0.2, scripts/ba03_*, scripts/ba02/ (the freeze), notes/BA03, the corrected BA02 notes. The boot mark's fix
(boot-mark 0.2) is independent of TM; its result on the unit not reported yet.

**2026-10-28, TM v2 (BA04) and the patcher's slots and manual.** The owner's answers (vault Turing arp.md): the
lowest note held is the root, the others ignored; the track's KEYBOARD SETUP scale; LOOP CHANGE 100 fully random
(every note changed to another); no offsets. The boot mark was right on the unit (BA03). **BA04** = BA02 + arp-modes
0.3 (TM v2: per track 16 values put on the pool, the scale's notes from the lowest held note over RANGE + 1 octaves;
a step takes another note with the chance LOOP CHANGE / 100, that step only; the rest test's hook gone, 12 sites) +
boot-mark 0.2: notes/BA04-turing-arp-v2.md, `scripts/ba04_build.py` 31/31, `ba04_arpcheck.py` all six checks
(4,608 TM steps over 40 scale setups); `out/BA04/BA04.syx` `75dcd637...`, brick checker ACCEPT 12/12, the emulator's
ARP menu with one note held as specified (`out/BA04/emu/ba04-ui-sheet.png`); guide `out/BA04/FLASH-BA04.md` (vault
code/Digitone2/BA04/). BA03's arp-modes 0.2 frozen in scripts/ba03/ (BA03 rebuilds `3f123216...`). The MIDI arp moves
to BA05. **Patcher** (tools/patcher/app): the slots, the base strip (from the packs' base ids; Overbridge not shown),
the pick's status with the DSP bar, the MANUAL page (Sources/Catalog.swift, ManualView.swift; texts and slots in
tools/patcher/catalog.json, the DSP code of all 15 combinations in tools/patcher/dsp-budget.json from
`scripts/patcher_budget.py`: 13 fit, CMP3 + TAPE + SPNG and all four don't; SPNG v2 makes CMP3 + FLNG + SPNG 67.0 KB).
Not-built combinations are pickable to look at (greyed tiles, NOT BUILT YET); WON'T FIT tiles can't be picked.
`app/test.sh` (three sets, catalog checks), `app/screens.sh` (out/patcher/screens/), `app/build.sh DJ01 SP02` builds.
mkpatch's BASE has base 0.2's ids (key, onehalf, arp, intro). The README and tools/patcher/README.md still describe
0.1.0's window: update them with the 0.2.0 release. Nothing committed (BA03's and BA04's work, the patcher).

**2026-10-28, BA04 on the unit.** The owner: "new tm works exactly as expected!" TM v2 is base 0.2's Turing arp.
The in-app brick checker: skipped for now (owner; vault Patcher modules.md). Not committed yet: BA03's and BA04's
work, the patcher's slots and manual (commit and push wait for the owner's word). Next: the arp on MIDI tracks with
SHUF, RAND and TM (BA05, notes/T2.2-arp-midi-v2.md option 2).

**2026-10-28, BA05: the arp on MIDI tracks.** The owner: "commit and push, then go BA05" (BA03, BA04 and the patcher
pushed: main 46338f6, fork 4887834). **BA05** = BA04 + arp-midi-dn2 0.1 (notes/T2.2-arp-midi-v2.md option 2: the ARP
key, menu and LED on MIDI tracks; an arp-on MIDI track's trigs and live keys through the stock arp; `ami_sink` turns
its notes into MIDI events on the list the voice interrupt posts to the MIDI task; the trig's MIDI p-locks aren't sent
while the arp is on): notes/BA05-arp-midi.md, `scripts/ba05_make_midi.py` (11 sites), `scripts/ba05_build.py` 32/32;
`out/BA05/BA05.syx` `1a345a94...`, brick checker ACCEPT 12/12. The emulator, with the audio clock and DIN MIDI out
logged (`scripts/ba05-midi.script`, `ba05-tm.script`, `ba05_midicheck.py`; track 1 made a MIDI track by keys): live and
sequenced arp notes right on channel 1, the stock trig with the arp off, TM's locked loop in the project's scale. It
found one bug, fixed: a live key's first note ended at once (its "play at once" bucket's time field isn't the time;
the sink now dates such notes by the pass's end). Guide `out/BA05/FLASH-BA05.md` (vault code/Digitone2/BA05/). The
patcher's catalog has the MIDI arp's manual entry and mkpatch the base id `midiarp`. Not committed: BA05's work.
Next: the owner flashes BA05.

**2026-10-29, BA05 on the unit.** The owner: "ba05 works flawlessly! omg". The arp on MIDI tracks (arp-midi-dn2 0.1)
is base 0.2's, and base 0.2 is complete: the LFO's ONE and HALF, KEY, the arp's SHUF, RAND and TM, the Digiwerk intro,
the arp on MIDI tracks, all played on the unit. BA05 is the final base for 0.2.0. BA05's work committed and pushed at
the owner's word (2026-10-29), with the fork's arp-midi-dn2 0.1. Next, the patcher plan's step 4 (vault Patcher
modules.md): every combination that fits built on BA05's base and brick-checked, then played on the unit; then the
README and the patcher's guide for 0.2.0; release 0.2.0. **The owner (2026-10-29): the tape echo goes into 0.2.0**
("for sure"), so 14 builds: the base alone and the 13 combinations that fit. The echo comes back on the bench first:
it has never run cleanly on the unit (SC01 stopped the DSP on echo knob turns, on FDBK and at random when idle; its
new code places the prime suspect, notes/SC02-plan.md). So: a test build of CMP3 + FLNG + TAPE, the echo's heaviest
combination (79.9 KB of the 83.8 KB proven room with DC02's compiler), on BA05, every byte of our DSP code where ours
already ran on the unit, brick-checked; the owner plays it (SC01's failures first, then a stress test by ear for the
load); then the 14 builds. SPNG v2 (SP02) hasn't been on the unit yet. A big stage: start it in a fresh session from
this entry.

**2026-10-29, the 0.2.0 packs, in progress (the owner: "naming is fine, go ahead. run until we are ready to publicly
release 0.2.0").** Builds are named by the four FX slots (compressor, chorus, delay, reverb): C/F/T/S ours, E
Elektron's. **TE01** (= CFTE): `tools/dspsplice/build.py` recipe TE01 (key `fit`: the echo's functions placed one by
one, best fit, into the room DC02 leaves in the four proven regions; split files linked last so DC02's bytes stay;
alignment-aware), `scripts/te01_make_echo.py` (echo-names-dn2 0.1 = fx-echo 0.2 without its 13 flanger sites, which
flanger-names also writes), `scripts/te01_build.py` (all checks pass): `out/TE01/TE01.syx` `723ac590...`, DSP
`48993b82...` = DC02's but the four regions' tails and the two delay CJUMPs. Guide draft `out/TE01/FLASH-TE01.md`.
Running at this entry: TE01's brick check, its emulator ladder (`scripts/te01-emu.sh`, `te01-echo.script`), a helper
agent (Opus, high) writing and running `tools/dspsplice/verify_te01.py` and `soak_te01.py` (DSP lockstep against DC02,
the echo against SC01, whole mix, stores, soak). **The packs:** build.py `pack_recipe` + `PACKS` (ten new DSP
sections; share mode "first": every fxmath helper two files have in one copy), CFEE/CFTE/CFES reuse DC02/TE01/SP02's
DSP; `scripts/pack_build.py` (main OS = base mods + each effect's, generic checks; CFEE = BA05 and CFTE = TE01 byte
for byte but the name): all 14 built (`out/NAME/NAME.syx`); `scripts/pack_brickcheck.sh` running all 14, two at a
time (`out/pack-brickcheck.log`). Patcher: `tools/patcher/packs/NAME.json` (14), catalog's tape entry, dsp-budget.json
from the built sizes, app 0.2.0, test.sh and screens.sh on the 14. Docs drafted locally, NOT to be pushed before the
release: README (0.2.0 sections; the builds table by `scripts/release_tables.py`; the install screenshot is still
0.1.0's), docs/release/digiwerk-0.2.0.md (zip hashes PATCHER_ZIP_SHA256 / PATCH_ZIP_SHA256 to fill), CREDITS (TM,
the MIDI arp's dnfw credit). Open: Roland's manuals as a credited source for the echo (1:2:3 heads, MODE order)?
Ask the owner. To do before the release: DSP smoke runs of the ten new layouts (sharcvm), emulator UI checks (EEEE,
EETS, CEEE), the owner plays TE01 (gates the tape) and ideally CFES and EFTS, then `make PACKS=...` (mkpatch needs
each ACCEPT), app build + tests + screens, tools/patcher/README.md for the new window, notarize, the owner's go.
Later the same day: **TE01 ready to flash** (sent to the owner): brick checker ACCEPT 12/12 (373,653 instructions per
block in its DSP run), the agent's DSP proofs all pass (`tools/dspsplice/verify_te01.py`, `soak_te01.py`; numbers in
notes/TE01-tape-echo.md 3: lockstep with DC02 bit for bit, the echo SC01's bit for bit for one head and exactly at half
FDBK for two, worst case about +17 % instructions over DC02, 20 minutes of soak on SC01's crash recipes, no fault), the
emulator's Echo page as specified (`out/TE01/emu/te01-echo-sheet.png`). EEEE in the emulator: WAVE to KEY and TM work
without param-grow, stock names on the three FX pages (`out/EEEE/emu/pack-ui-sheet.png`). The agent now runs
`tools/dspsplice/verify_packs.py` on the ten new layouts.

**2026-10-29, evening: 0.2.0 ready but notarization and the owner's go.** TE01 on the unit: "seems stable! been
torturing it for 5min, turning every knob incl. the compressor knobs, no crash!" -> the tape echo is in; CFTE marked
played (`tools/patcher/packs/CFTE.json`). All fourteen builds brick-checked ACCEPT 12/12 (notes/R1.12-packs-0.2.md 5).
Patcher (notes/R1.12 6): the fourteen packs, the app 0.2.0 (CFEE first), `app/test.sh` and `make test` pass (Tests/main.swift reads a
0.2.0 pack's effects from its name; test.sh's stale "not yet tested" check dropped), the 14-pack Terminal tool every
pack byte for byte (cli.c: the base features' names, Overbridge left out as in the app); screens in
`docs/images/patcher-0.2.0-*.png`, the README's install picture; `scripts/release_tables.py` filled both tables.
`out/release/0.2.0/`: app and tool signed (Developer ID), `notarize-app.zip` and `digiwerk-patch-0.2.0.zip` made;
**notarytool couldn't find the keychain profile redeemer-notary from this session** (it worked on 10-26): the owner
submits both, then staple the app, zip it as `Digiwerk-Patcher-0.2.0.zip`, fill the two hashes in
docs/release/digiwerk-0.2.0.md. Open: TE01 idle test (asked), Roland credit (asked), the drafts' review, the go
(tag v0.2.0, GitHub release with both zips, push README/docs/CREDITS/patcher/scripts/packs; fork: echo-names-dn2).
"Everything in one build" (owner): not yet, 15.5 KB over the proven room; CETS 1.9 KB over; a 0.3 goal.

**2026-10-29, night: Digiwerk 0.2.0 released (the owner's go).** TE01 idle and in a whole patch for 15+ minutes: "seems
very very stable". The owner notarized both zips (keychain); the app stapled ("Notarized Developer ID"),
`out/release/0.2.0/Digiwerk-Patcher-0.2.0.zip` `31f55595...`. **Only the app is released**: the owner asked whether to
ship the Terminal tool at all; 0.1.0's one download of it was our own check, and it is 30 MB zipped now (README,
release notes and tools/patcher/README.md changed; `make` still builds it). The tape echo's MODE shows the mode's number
in its box and the heads under it (23, 123): as designed, the README spells it out (notes/R1.12-packs-0.2.md 8). No
Roland credit (the owner). Fork: echo-names-dn2 0.1 committed (b8a688e). Tag v0.2.0 on this commit, the GitHub release
with the app's zip; the body is docs/release/digiwerk-0.2.0.md.

**2026-10-30: the spring builds stop the DSP on the unit; Digiwerk 0.2.1 withdraws them (the owner: "can we correct
the 0.2.0 release? it's a big problem").** The device-test round (vault "Digiwerk 0.2 device tests.md"; the twelve
untested builds made from the packs by the web core, each = its build_sha256, the brick-checked out/ID/ID.syx and the
0.2.0 table, in `out/device-tests-0.2/`): **CFES and EFTS stop the DSP within a fraction of a second, even on an empty
pattern**; the UI keeps running; silence, or a buzz if sound was playing (the owner: "the same crash as before when we
had the dsp overflow issues", i.e. the CMP2/SC01 DSP stops). Their only common new part is SPNG v2 (SP02's DSP code,
never flashed; v1 ran on the unit in SP01, 2026-10-26) and spring-names 0.2. Ruled out offline so far: encodings
(`tools/dspsplice/audit.py` on SP01, SP02, EFTS, EEES, TE01, EETE: no findings), hardware stack depths (the reverb call
1 PC / 1 loop level in v1 and v2; scratch probe), the register census (the same registers as v1 and the proven
effects, no M, L or B), long-word, SIMD or short accesses (none), placement (inside the proven ranges; SpgSlot in the
stock reverb's DDR region, which only init and the call setup address). Cause open. **0.2.0's release page** carries
a warning (edited 30 Oct). **0.2.1** = the app with the eight other builds (`app/build.sh CFEE CFTE CETE EFTE CEEE EFEE
EETE EEEE`; MARKETING_VERSION 0.2.1, build 3; test.sh: the 0.2.1 set as the release set, the fourteen kept as a test
set; all pass, `make test` 45/45); the catalog unchanged, so the spring tile says "Not built yet" (screens checked).
Signed Developer ID, **notarized from this session** (`notarytool --keychain-profile redeemer-notary` worked again),
stapled, `out/release/0.2.1/Digiwerk-Patcher-0.2.1.zip` `2d6ae183...`. README, tools/patcher/README.md and
docs/release (0.2.0 synced with its page, 0.2.1 new) changed.

**2026-10-31, night: 0.2.0's download removed; diagnostics for the morning.** The owner: "Remove the 0.2.0 download"
(asset deleted, the old link 404; the page says so; `out/release/0.2.0/Digiwerk-Patcher-0.2.0.zip` `31f55595...` kept).
The owner flashes in the morning, from `out/spring-diagnostics/`: **SX01** (CFEE's main OS + SP02's DSP, `06c7432b...`)
and **SX02** (CFES's main OS + DC02's DSP, `9dd481cf...`), then **SX03** if SX01 stops and SX02 doesn't: CFES's main OS +
SP02 with SPNG v2's additions gated by a stage on G (`tools/dspsplice/src/sx03/`, recipe SX03, `scripts/sx_build.py`;
G 0-15 off (and until G has been below 16), 16 v2 without its additions, 32 + Catmull-Rom, 48 + cross-feed, 64 +
wobble, 80 + DIRT 64), `1eb164a6...`. All three ACCEPT 12/12. SX03 in sharcvm: stage 5 = SP02 (DIRT 64, WDTH 96) bit
for bit over 1,500 blocks (reverb output and mix); a G sweep 96 -> 0 -> 127 -> 0 steps 0, 1..5, 4..0 with nothing
non-finite. Also ruled out offline since 10-30: the DDR load (memory accesses counted with sharcvm's fast path off:
the spring v2 call 1,267 reads + 794 writes in DDR per block, the stock reverb's 4,087 + 2,776), the C stack (spring
656 B, tape 1,104 B), uninitialized DDR before the init (garbage or NaN fill: outputs finite in v1 and v2). The web
patcher (unpublished) carries 0.2.1's eight (build.mjs; test-model.mjs passes; test.mjs still all fourteen).

**2026-10-31: UM01, the 42-channel USB test build** (owner: "You can start the test build for usb"; stereo pairs).
CFTE + usb-multi-dn2 0.1 (notes/USB01 "UM01"): USB AUDIO/MIDI becomes a class-compliant 42-input device, 24-bit 48 kHz,
tracks 1-16 on 1-32. The first build patched the descriptors in the stored image and the brick checker refused it
(check 6, the tail after the panel MCU firmware); the descriptors are now written at run time by um_desc from
0x4000677a's tail, as the stock writes its lengths there. `out/UM01/UM01.syx` `40ed9d0c...`, ACCEPT 12/12; host test
scripts/um01/test_um.c all pass (ASan/UBSan). Guide out/UM01/FLASH-UM01.md (vault "UM01 USB multitrack test"). Trig
slides: asked the owner whether a slide arrives at its step or starts there; study next.

**2026-10-31: TS01, trig slides v1** (owner: "keep working on trig slides"; SLIDE on RTRG's E; slides start at the
previous gate-off, across empty steps). CFTE + trig-slide-dn2 0.1 (notes/T2.9 "TS01"), eleven sites: the scheduler's
queue call and play start's two (publish each trig, look ahead with the stock builder on a supplied event, the
generator and preview PRE state put back), the five gate-off loads (a slide starts from the voice's row), the
smoothing call (every slide written into row word and smoothing state, landing the block before its trig is taken),
and SLIDE's storage (live k 100 <-> stored id 107). The emulator found two bugs the host model could not: the stock
0x4002b1b6 is not the track's held voices (now the voice records' track bytes), and play start queues each track's
first trig through its own loop (now hooked). `out/TS01/TS01.syx` `3d032cd2...`, ACCEPT 12/12 (out/brickcheck/
TS01-2026-10-31); host test scripts/ts01/test_ts.c 14 scenarios (ASan/UBSan); emulator: scripts/ts01-ui.script
(knob), ts01-setup + ts01-play with ts01_live.py and ts01_emucheck.py (two slides, 8,333 blocks, 0 problems),
ts01_store.py (kit serializer and loader, 9/9). Guide out/TS01/FLASH-TS01.md (vault TS01/FLASH-TS01.md). Nothing
committed (with 0.3.0).

**2026-10-31 (later): UM01 tested, UM02; TS02.** The owner: SX01 doesn't work, SX02 works, SX03 no crash but no
reverb heard (asked: was G taken above 16, up through the bands?): the crash is in the spring v2 DSP code. UM01: the
42 channels arrive on the Mac, but the sequencer lags until unusable. Cause: OS 1.12 runs with the data cache off
(CACR 0x000cc100 from the bootstrap; memory dn2-data-cache-off) and UM01 read every sample byte from DDR. UM02
(usb-multi 0.2): 14 DDR reads a frame instead of 84, the same stream (`scripts/um01/test_um.c` passes),
`out/UM02/UM02.syx` `780be2d3...`, brick check running, guide out/UM02/FLASH-UM02.md (vault UM02/). TS02 (trig-slide
0.2, per-step SLIDE, its pattern locks stored as id 107: the stock serializer's map ends at k 99 and would store
them as id 0): host 18 scenarios, emulator: one slide into the locked step only (8,345 blocks, 0 problems), kit
storage, lock storage 6/6; brick check running. The owner: trig slides likely not in 0.3.0; asked whether a lean USB
stream can be: likely, if UM02 is light enough; else measure, then eDMA. Nothing committed.
**2026-10-31: UM02 on the unit: no lag** ("seems to handle anything without lag! even busy sequences with chords and
more involved synthesis"). SX03: the stop at exactly G 16 (stage 1, v2's engine with no addition); SX04 built (SX03
with DC02's peephole not over spring.c), brick check running.

2026-10-31, evening: **correction**: the main OS does not run with the data cache off. Its start-up at 0x40000554
(OS 1.11 and 1.12) writes CACR 0xa50ce100 and ACR0 0x4007e020: 0x40000000-0x47ffffff cached copyback, the rest
(the SSI DMA buffers at 0x4e6e7100) uncached. I had checked only the bootstrap's CACR. UM01's lag stays explained (it
read the uncached DMA buffers byte by byte; UM02 reads each slot once as a word). Corrected: memory dn2-cache-map
(dn2-data-cache-off removed), notes/USB01, notes/T2.9, ROADMAP R1.14, um.c's comment (usb-multi 0.3's code and UM03.syx
unchanged, 55fbd95f; the elemod's recorded um.c hash changed, so UM03's manifest pins the new one).

**2026-11-04: 0.3.0 as eight builds.** The second set (usb-multi 0.4): CFTE 42 inputs, recording clean; EFES locks
the DSP twice (UI alive, silence or a buzz; a pattern change, then 30-60 s of play with a feedback building). Offline:
ring indexes masked, every feedback loop clipped; a latent selcc frame defect in fx_sin_q/fx_cos_q (a store one word
below the frame), harmless as the code stands, to fix in the next DSP rebuild. The owner, worn out by the round, asked
for "something that's cool and stable": **0.3.0 = 0.2.1's eight builds + usb-multi 0.4** (each one's DSP section is
0.2.0's byte for byte, one mod added), the spring shelved. Release set switched (release_tables, app test/screens,
web build/tests), notes and README without the spring; all tests pass. The owner's round: out/device-tests-0.3c/
(CFTE a long session, the seven others a minute each). Details: notes/R1.17 section 7. Nothing committed.

**2026-11-04, evening: Digiwerk 0.3.0 published** (the owner: "go, publish it all"). The owner played all eight
(CFTE an hour with USB MULTI/MIDI on, no lock; the seven others a minute each), so every pack says "tested on a
Digitone II, 4 Nov 2026" and the catalog's NOT YET TESTED sentence went. One transfer (to CFEE) stopped on Elektron's
SUCCESS! REBOOTING: the stock restart spins, interrupts masked, on UART8's output counters (R1.17 section 7); a line in
the README's recovery list and the release notes. App notarized, zip `79a28f4a...`; the web patcher live at
https://naturarum.github.io/dn2-cfw/ (gh-pages). Details: notes/R1.17 section 8. Next: the out/ cleanup.


**2026-11-06 to 11-08: the spring's stop.** EFES locked again on the unit, then EEES (the spring alone, only its own
code): the sound stops for good one or two minutes after a pattern stop, and in OS UPGRADE (and stays gone on SYN).
SX05 (a -240 dB floor in the spring) was silent from power-on; SX06 built, not sent. The owner: no more blind device
tests. The offline investigation (out/spring-stop-investigation/SUMMARY.md) found no cause and ruled out a long list
(illegal instructions and accesses, parity, FP exceptions, the stack, the anomaly list, Elektron's code, timing in
digikit's coupled emulator). `tools/dspsplice/legal.py` checks digikit's silicon rules on every build (no hit). The
one lead: the spring's output is exactly 0 from 1.4 s into FX kill and 78 s after a stop, as at both unit stops
[inferred]. Details: notes/SP02-spring-pack.md sections 7 and 8.

**2026-11-09: MR01 and MR02, the owner's Beads morph reverb.** The full port (fx/morph.c, notes/MR01) matches the
original but costs 87k-158k instructions a block. The owner: "aim to build a reverb that is around the stock reverb in
cpu use". **MRB** (fx/mrb.c, notes/MR02): a 24 kHz tank, mono in, 4 lines, 6-stage dispersion on 2; 19.0k still,
20.6-20.9k moving (stock 14.6k); sharcvm = Mac on 39 cases. A/B page out/morph/ab/index.html. Three more selcc
miscompiles found and fixed: a stack float argument used in a loop, `p + a + (b & m)` unscaled, and a void function
ending in a switch with no return. The owner: "it does sound good. we could try it. let's go".

**2026-11-10: MR03, EEEM, the unit test build** (notes/MR03-eeem.md). Elektron's compressor, chorus and delay + MRB
in the reverb slot, morph-names-dn2 0.1 (C CHAR, D SIZE, F TONE; new kit 0/64/64/64/0/70), and fault tones: the
stock DSP parks (IDLE at 0x1c07c7 and 0x1c1431) now jump to faulttone.s, which fills the codec buffers with a square
whose pitch names the fault. 1500 Hz is an illegal instruction, 3000 Hz parity, 6000 Hz EMUI or the default handler,
1500 + 6000 Hz the abort or stack check. A ~750 Hz buzz or silence is a hang, not a park. `out/EEEM/EEEM.syx`
`6133d6c5...`, ACCEPT 12/12. sharcvm: bit for bit the Mac, no store outside the slot, silence and FX kill clean, every
fault path's tone checked. Coupled emulator: sound back after 90 s of exact-zero output. Worst block 49.4 % (EEEE
48.1, EEES 51.1). The patcher makes it byte for byte. Guide out/EEEM/FLASH-EEEM.md (vault Digitone2/EEEM). It cost
26 % -> 54 % of the weekly limit (quoted 8-12 %). **Next: the owner flashes EEEM and reports.** If it runs, MRB
replaces the spring; a beep pitch names the fault.

**2026-11-10: moving to another Mac.** Git carries the code and notes only. Copy these by hand, to the same path
(`~/Developer/Elektron-CFW`, user `naturarum`, so the Claude memory folder keeps its name):
- the whole project folder, best as one copy (`rsync -a` or an external disk). Untracked and needed: `out/` (14 GB;
  builds, brick-check reports, the sharcvm snapshots, the coupled emulator in out/spring-stop-investigation/emu,
  out/native), `vendor/` (the forks, with uncommitted local bits), `elektron-firmware/`, `private/` (its own
  local repo, no remote: never push it), `ghidra/`, `PB01-Sub-Research/`, `video/`, `photos/`. `ele3_out/` is made
  again by `ele3_unpack.py`. `venv/` is better made again (docs/DEVELOPERS.md, Getting started);
- `~/.claude/CLAUDE.md` and `~/.claude/projects/-Users-naturarum-Documents-Claude-Elektron-CFW/` (the memory and the
  session transcripts);
- tools: Homebrew `ghidra`, `m68k-elf-binutils`, `openjdk@21`, the Xcode command line tools; the Developer ID
  certificate (team CTWUYGFLF6) only for signing the patcher app.
A fresh session starts from this file's last entries, ROADMAP.md (R1.18) and the memory.

**2026-11-16: the new Mac's tools, and UF01, the upstream fit check** (notes/UF01-upstream-fit.md). Homebrew `rust`
and `m68k-elf-gcc` 16.2.0 installed, selache built; `build.py EEEM --outdir` gives section 7 `61c0e921...` bit for
bit, sharcvm self-test 8/8, fx 861/861. The owner (11-15): the goal is "to get my dn2 to a place where im happy with
it and share that with people", and a 6-operator FM machine that takes DX7 presets. Upstream elekloader now has
`machines-dn2` 0.5 on OS 1.12 (SHARC synths and filters in the machine selector, core 0.4); dnfw is moving to 1.12.
UF01, a paper check of upstream against ours: three clashes, the rest disjoint. (1) the core's 7 shared sites;
(2) DSP memory, both from L1 `0x2dd600` (their bridge, stacks and peek to `0x2e0800`); (3) the parameter table,
machines-dn2 against param-grow (112 sites, rows from 321), which only our compressor builds use. MRB alone can clear
(2) inside the proven map: its 15,014 B fit the tape delay's home `0x310000-0x315f8c` [inferred]. **Next: the owner
flashes EEEM; then the owner's call on a combined build** (upstream core + machines-dn2 + base mods + MRB).

**2026-11-17: EEEM on the unit: "works fine over 15min of building a track. sounds quite good too!"** MRB replaces
the spring. Fit dry-run of every MRB combination (build.py's pack recipe, PACKS widened in a temporary copy, nothing
kept): CFEM 72,342 B, CEEM 58,758, EFEM 39,458, EETM 58,338, EFTM 71,608 all fit the proven regions; CETM (the tape's
`se_crackle_plan` 724 B, 452 B left) and CFTM (`se_mix_targets` 1,684 B) don't, as with the spring. DSP load not
measured for the five. Next: the owner picks what goes in 0.4.0.

**2026-11-17: the five other MRB builds for 0.4.0** (owner: "as many reverb builds as possible"; the tape combinations
matter less to them). CFEM `8ff0e5f2...`, EFEM `f443d749...`, CEEM `059ac630...`, EFTM `66a2003d...`, EETM
`4daa0577...`: build.py and pack_build.py PACKS widened, every pack_build check ok, **brickcheck ACCEPT 12/12 each**
(EEEM rerun as a control: ACCEPT). verify_packs.py learned M (MRB locked against EEEM, MrbSlot's magic, its stores, a
soak walking its six knobs): **PASS** on all five, every MRB lockstep case nonzero and bit for bit (76,800 samples
each). Worst block: EFEM 341,057 (51.2 %), CEEM 368,517 (55.3 %), CFEM 373,917 (56.1 %), EETM 390,920 (58.6 %),
EFTM 392,926 (58.9 %); CFTE, shipped, 418,507. The new Mac needed digikit's patched Unicorn
(`vendor/digikit/tools/install-patched-unicorn.sh`): without it the brick checker refuses at checks 4, 5, 8, 9 and 12.
Device-test files out/device-tests-0.4/ (01-CFEM ... 05-EETM, SHA256SUMS); guide in the vault, "Digiwerk 0.4 device
tests". **Next: the owner plays them**; then 0.4.0 (packs, the patcher and web patcher, notes).

**2026-11-18: UF01 section 7, digikit's module system** (notes/UF01-upstream-fit.md 7; upstream ElekLabs/digikit
`0db5b63`, paper only). Its runtime's 17 hooks and 125 writes meet ours at 1 site in a base + MRB build (the SETTINGS
tail `0x4009ff88`), plus the frame call and the parameter table in compressor builds; its DSP code is L2-only and its
DSP sites (`0x1c244d`, `0x1c1f1e`, `0x1c9e5f`, the voice pipeline) miss ours, so our DSP code stays put. Open: RAM
(its `cf.expansion` covers our core at `0x47e00000`), USB (usb-bulk-audio vs usb-multi), no DN2 unit run in its docs
(DT2 only), AGPL-3 + UI attribution. Its effects are post-master inserts or one send bus, not the stock FX slots.

**2026-11-18: SF01, the stereo filter study** (notes/SF01-stereo-filter-study.md; the owner's number one request: the
Multimode filter made stereo, on every track). Feasible and light: about +2.4-3.9 % DSP for 16 voices [inferred from
measured stages]. sharcvm, stock, idle default voices: the Multimode filter (dispatch case 1, `0xb82342`) 9,728
instructions a block (608 a voice), the amp envelope 3,472, the pan split `0x1c9aea-0x1c9b30` 5,264. Design: the
filter run twice (Elektron's code, a right state with an offset cutoff), the stages after it replayed on the right
from state snapshots (digikit finding 96's inventory, facts only), the split given a second input; SPREAD 0 = stock.
Open: the knob's row, sound slot and per-voice transport (upstream's G is slot 66 = MULTI-MODE's TYPE, not free),
6 KB of L1 data, and notes in sharcvm (it runs voices idle only). Next: the owner's call on stage 1 (notes in the
simulator), then a probe build. The Slink-like bank: about 2 % as a bus effect, a third of the DSP per voice.

**2026-11-18: SF01 stage 1, notes in sharcvm** (notes/SF01 section 8a). The owner: the target is the Tonverk's dual
filter; the signal flow is free as long as pan at the end behaves the same; the Slink-like bank waits for a concept
study, the stereo filter first. digikit's coupled emulator rebuilt on the new Mac (`out/spring-stop-investigation/
emu`; brew cargo, `--features coupled-audio`, 50 s; its firmware link repointed to elektron-firmware/; runs at 0.03x
real time, no fast tier). A 1.6 s 16-trig chord on stock, dumped (`runs/sf-sf-chord-short.dsp`), replays in sharcvm
through the new `tools/sharcvm/emudump.py`: the chord holds, RMS 0.10-0.11 (the emulator 0.10-0.12). Frame per voice:
note `0x2+2v`, velocity `0x34+2v`, **filter machine `0xb4+2v`** (0 -> case 1 = MULTI-MODE, 608 a voice; 1 -> case 3,
2,261; 2 -> case 2, 1,304; 3/5 -> the comb code, 1,648; 4 -> case 5, 670). With notes: 332,010 a block (49.8 %),
filter cost unchanged, so the +2.4-3.9 % estimate stands. Next: SFP1, the probe build (fixed spread), after the
owner's call on what 0.4.0 holds.

**2026-11-18: SF01 stage 2, SFP1 and SFPM, the stereo filter probe** (notes/SF01 section 8b). The owner: "we can test
it now". The MULTI-MODE filter stereo on every voice, right cutoff fixed 16 knob steps below the left, no knob: Elektron's
coefficient routine, filter and amp envelope run a second time on our records (stub.py step `stockargs`: the caller's
stack words pushed again), the ramp and kill fade repeated in C and assembly, plane B rewritten after the voice chain;
hooks also on Elektron's record reset, init and smoother snap (0xb81d6d, found when SFP0 drifted 5e-5 after note-ons),
and the late stages (block mono). src/sf_glue.c, src/sf_loops.s, build.py `sf_recipe` (SFP1 on EEEE, SFPM on EEEM,
SFP0 = SFP1 with spread 0, emulator only), pack_build.py PROBES, verify_sfp1.py, tools/sharcvm/{emudump,stops,
listing}.py. Checked: spread 0 = stock bit for bit in sharcvm (outputs and memory) and in the coupled emulator through a
note scenario (chords, 16 voices, retriggers; stock CF + our DSP, ready/SFP0); spread on: the left stock's bit for bit
(sharcvm and emulator), the right converging to stock at FREQ - 16; worst block SFP1 56.7 % (stock 49.8), SFPM 58.6 % (EEEM 51.7); brickcheck ACCEPT 12/12 both; audit no
findings. selcc: integer multiplies use MRF (not saved by the stubs) and `(v << 7) != off` was miscompiled (worked
around). Device files out/device-tests-sf/, vault "Stereo filter probe tests (SFPM, SFP1)". Next: the owner's round.

**2026-11-18: SF01 stage 3, SF1M and SF1E: the SPRD knob** (the owner on SFPM/SFP1: "both sound and play right. we
need to add stereo control for the filter now"). notes/SF01 section 8c. SPRD = FLTR 2 knob B, the hidden stock row 0x3d
("Delay Time", sound slot k 80: stored as id 86, sent in every voice row's frame word 55, never read by the stock DSP),
placed and named by filter-spread-dn2 0.1 (vendor/elekloader/examples, scripts/sf1_make_mod.py, sf1_names_build.py ->
out/SF1). DSP: sf_glue.c reads each voice's SPRD; left cutoff + SPRD/256, right - SPRD/256 (sf_cuts in sf_loops.s:
selcc miscompiled the float); recipes SF1E/SF1M replace SFP1/SFPM/SFP0. Checked: SPRD 0 = reference bit for bit
(outputs, memory); SPRD 32 = stock at FREQ +16 left / -16 right bit for bit (verify_sf1.py); extremes finite; worst
block SF1E 56.8 %, SF1M 58.8 %; audit no findings; pack_build ok; emulator: knob on the page, value in all 16 voice
rows, smoothed into frame word 55 like FREQ (t60_cf_frame.py --any-main); brickcheck ACCEPT 12/12 both. Knob shows no
picture (cosmetic). Device files out/device-tests-sf1/ (01-SF1M 78098ce2..., 02-SF1E c99ba6fb...), vault "Stereo filter
SPRD tests (SF1M, SF1E)". Nothing committed. Next: the owner's round.

## 2026-12-03: DWK1, the single daily build; a week of use, no new features

The owner asked for one build they use every day, then a week of testing and fixing only ("try and escape the
permanent improvement loop"). **DWK1** (scripts/pack_build.py `STAB['DWK1']`, first built as D04B): EFEM's DSP with the
stereo filter (SF1F: SfSlot at 0x308400 and the filter's code in code3, as the flanger takes their SF1M places;
sharcvm: SPRD 0 = EFEM bit for bit, spread exact, worst block 59.6 % against EFEM's 52.5 %) and every base mod:
stability 0.1, lfo-dejavu 0.3, arp-modes 0.4 (ARP OFS IN SCALE), arp-midi, BLOCKS / POOL / MIDI LFO3 (vitel2),
delay-wow 0.1 (WOW on the delay's G, notes/WOW01), filter-spread, the flanger's and MRB's names, usb-multi. **D04A** is
the same without the stereo filter, the fallback. Both brick checker ACCEPT 12/12; out/device-tests-dwk1/ and the
vault's "DWK1 - the daily build, a week of use". The test-guide session holds the week's list. Open issues to read the
week's answers against: the old busy project that stopped SF1M's DSP at load (load it on D04A first), the OS UPGRADE
freeze when the cable is plugged in after entering it, POOL's missing highlight in the DEST list. Parked until the owner
asks: degree transpose, direct jump, keyboard hold, the sequencer study, the 6-op FM machine. The boot-screen session's
boot-mark 0.3 (BMEM) comes after the week, as DWK2.

## 2026-12-03: BM01, Digiwerk's own start-up animation (boot-mark 0.3, BMEM)

The owner asked to personalize the boot screen further. The power-on screen is the bootloader's (only its 4-letter
version field is ours, already the build name). The main OS has **five** start-up animations (tunnel, boombox, MORE IS
MORE, portrait, dither; lists at 0x4028c694..c6d4); nothing seeds the random generator, so only the tunnel ever plays.
All five rendered offline and shown with three mockups; the owner picked **scan and wave with a version line** (vault
code/Digitone2/Boot screen/). **boot-mark 0.3** (fork examples/boot-mark-dn2, generator scripts/bm1_make_boot.py, link
record scripts/bm1_build.py -> out/BM1): the first list's pointer -> bm_intro, which calls the stock tunnel every frame
(so the boot keeps its stock timeline) and draws over it; 175 frames; the line shows "0.4" and the build's name from the
header cache. A first draft that replaced the tunnel was **refused by the brick checker** (check 8: the UI task started
early and parked before the 400M rung; the harness never released it; out/BMEM-draft150/, notes/BM01 section 5).
**BMEM** (pack_build.py `STAB['BMEM']` = VTEM's mods + `['BM1']`): offline frames = the model's; real boot in the
emulator: the animation the right way up, "0.4  BMEM"; brick checker **ACCEPT 12/12**; out/device-tests-bmem/, vault
"Boot animation test (BMEM)". For DWK2: add `'BM1'` to its STAB link records (boot-mark 0.3 wins over 0.2 by id).
Nothing committed.

## 2026-12-08: DW03, the daily build's third version (DW02 + the BW.RT fix)

The owner, five days into the DWK1 week: "testing is going well ... stable as heck so far!" Builds are named **DW + two
digits** from now on (the owner; DWK1 counts as DW01). Their asks and what came of them:
- **SPRD's picture** ("just the peaks drifting apart", like the Tonverk's): filter-spread 0.2 (link record SF2,
  `scripts/sf2_build.py`), two data sites in FLTR 2's draw and our own glyph invoker; notes/SF01 section 8e.
- **The start-up animation** in the next build: boot-mark 0.3 (BM1, the boot session's BMEM, 12/12).
- **The reverb's CHAR confined to character** ("size needs to be one parameter ... same goes for decay time"): MRB 0.2,
  tables only (every character the hall's mean line length, one pre-delay and early-tap span, decay scale 1, the
  output gains rebalanced); mrbcheck 39/39 bit-identical, cost unchanged; renders out/morph/char-only/; notes/MR02.
- **"stereo gone after switching filters"**: not reproduced (sharcvm, the ColdFire emulator, digikit's coupled emulator
  with DWK1 registered locally, all five filters and back). A cause that fits, verified: BW.RT on POST on one voice made
  every voice mono (SF1's whole-block `late`). **SF2F** keeps only that voice mono (`SF_LATE_PER_VOICE`,
  `verify_sf_bwrt.py`); the owner said do it for DW03.
- "a few points above stock" was a guide for live stability, not a hard rule (memory updated).
- Explained: MRB's knobs, WOW's rates (0.55 + 0.13 Hz, picked, not a standard; depth on purpose above a real deck's).
**DW02** (`STAB['DW02']`, SF1F rebuilt with MRB 0.2) was built and brick-checked (ACCEPT 12/12) but superseded before handover by
**DW03** (`STAB['DW03']` = SF2F, the same main OS byte for byte; brick checker ACCEPT 12/12, sha256 6c0f9c7c...): out/device-tests-dw03/ (TESTS.md, SHA256SUMS,
preview/ the SPRD pictures). pack_build all ok. Next: the owner flashes DW03; then the commit and, after DW03 has run on
the unit, the announcement of the direction (one build instead of picking effects) with the patcher reduced to it.

**Later the same day, DW04** (the owner: "the base firmware needs to have the multi-band compressor. That's why I was
looking to do something lighter with the delay and the reverb"): **SF3C** (`build.py sf_recipe_cf`, CFEM + the stereo
filter): CFEM's code3 holds the compressor and part of MRB, so sf_glue.c, sf_loops.s (substituted to seg_t38c2) and the
SF stubs (stubs3_seg seg_t38c2) go to code2 (23,224 of 24,460 B; the function table learned code2's asm and stubs), and
SfSlot to DDR at 0x80050000 (6,424 B in an 8 KB slot, in the stock reverb's state past MrbSlot, which ends at
0x8001983c, and before MRB's constant data at 0x80058000; key ddr_slot2 checks it; verify_sfp1's slot_of/ours read it).
verify_sf1 SF3C **PASS** (SPRD 0 = CFEM bit for bit, output and memory; the spread exact with the right records in DDR;
worst block 63.2 %, CFEM 56.2 %, CFTE 62.8 %); verify_sf_bwrt SF3C PASS; verify_sf3_fx PASS (the chord sent to the
chorus, delay and reverb: SF3C = CFEM bit for bit; the compressor's, flanger's and stubs' 79 functions at CFEM's
addresses, MRB's code2 functions moved, same sizes). CFEM's DSP rebuilt with MRB 0.2 for the reference. **DW04**
(`STAB['DW04']`, adds comp-ui, param-grow, param-rows, comp-link): pack_build all ok; the emulator: SPRD's picture,
WOW on the delay page and the compressor's pages drawn; brick checker ACCEPT 12/12 (sha256 e257adb0...); out/device-tests-dw04/, vault "DW04 - the daily build on the 3-band compressor". Unknown offline: the DDR latency of
SfSlot (sharcvm counts instructions only): TESTS.md test 3 asks for a busy pattern with SPRD up on several tracks.

**DW04 failed on the unit** (the owner, 12-08: "dw04 crashes on boot with a loud beep"): a fault tone at start-up;
withdrawn (out/device-tests-dw04/ renamed, TESTS.md and the vault copy marked). Not yet known which: (a) SfSlot in DDR
(new: no stock routine had worked on DDR state before; the stock Multimode filter, coefficient routine and amp
envelope touch the right records and buffers every sample for 16 voices, about ten times MRB's DDR traffic, and
sharcvm counts no memory wait; strict alignment in sharcvm runs clean), or (b) CFEM itself (the compressor with MRB),
which never ran on the unit (the 0.4 device round was not played). **T001** = DW04 without the stereo filter (CFEM's
DSP, `STAB['T001']`; test builds are T + three digits from now on, the owner's naming) tells them apart. If (a): an all-L1 SfSlot needs about 5.7 KB in proven places next to the
compressor; the free pieces are 1.9 to 2 KB each (data region, hook save area, code2 tail, CmpTail, FlgSlot's 736 B
tail; the flanger needs its whole ring, 77 ms); a design with one L1 work record swapped per call and only the record
words the stock routines write kept per voice is the candidate.

**T001 ran on the unit** (the owner: "t001 looks ok"), so DW04's fault was SfSlot in DDR. Test builds are named T + three
digits (the owner; DW numbers only for daily builds; the brick checker's quick mode, `scripts/pack_brickcheck.sh -q`,
for builds for the owner's unit, the full run before a public release). **SF4C** (`build.py sf_recipe_cf_l1`, `SF4`,
sf_glue.c `SF_SCATTER`): every piece of the filter's state in L1, in the gaps of the compressor build, per voice a
332 B chunk (its right record and channel): voices 0-4 and the spare record at 0x2e6080 (the data block's tail),
the scratch channel at 0x2e6870 and the head (76 B) at 0x2e6900 behind the stubs' save area, voices 5-9 at 0x2e6950,
voices 10-11 at 0x315cf0 (code2's tail; code2 now ends there), voices 12-13 and the amp record copy at 0x2e2500
(CmpTail's slot tail), voices 14-15 at 0x308140 (FlgSlot's tail; its fill 0x8140). Layout check: 19 blocks, no overlap.
verify_sf1 SF4C PASS (worst block 64.0 %), verify_sf_bwrt SF4C PASS, verify_sf3_fx SF4C PASS. **T002** = DW04's main OS
on SF4C: pack_build all ok, quick brick check 7 PASS 0 FAIL; out/device-tests-t002/.
**T002 on the unit (12-08):** the owner: "t002 boots fine, stereo works, playing it seems stable!!" The compressor
daily build with the stereo filter works with its state in L1 gaps (SF4). Next daily build DW05 = T002's content (after
more playing), then the one-build announcement.

**Project change (12-08):** the owner: loading a project while running "crashes the DSP", starting on a project (even
the busy one) works; no OS UPGRADE freeze since the single build. T001 (no stereo filter): no crash on project change,
so the stereo filter. Suspect: sf_post wrote plane B for every voice with has_r, gated by one global flag (the last
voice's split gate), at the address from the split's table (0x258ee8 + 8 v): during a project change a voice's entry
can be stale or its split skipped. **SF5C** (`SF_POST_GUARD`, recipe SF5C, also `SF_LATE_R8_ONLY` to fit code2: the
late stages' buffer is always in R8): plane B written only for voices whose split ran this block (gate_bits from
sf_amp_post) and only to the voice's own plane B (0x257f68 + 0x100 v, as the table holds in play); skips counted
(post_skip). verify_sf1 / verify_sf_bwrt / verify_sf3_fx SF5C PASS (worst 64.1 %), verify_sf5_guard PASS (voice 3's
entry pointed elsewhere: skipped 20/20, 15 voices stereo; put back: 16). **T003** = T002's main OS on SF5C, quick brick
check 7 PASS 0 FAIL; out/device-tests-t003/. Not reproduced offline: a real project change.
**T003 crashes on a project change too** (the owner, 12-09): the plane-B guard was not it (or not all of it). Ruled
out or weak: the output write (guarded in T003), hook nesting (digikit finding 96: the hooked sites run inside the one
AudioTask, serialised), the effect init's cost (sharcvm: the same on every build). Open hypotheses: (a) a stack
overflow on the voice constructor path (0x1c8c02..0x1c8d51, which a project change runs and which has our sfh_init
and sfh_reset stubs and their C calls; the AudioTask stack is 4,000 B, finding 96; the abort two-tone would say so);
(b) a memory fault in the stock filter routines on a right record in a state a project change produces (a single
tone). Asked the owner for the tone (one tone or two) and for when it crashes (at the load, or at the first note).
**T003's tone** (the owner): one tone, at the load (a memory/instruction fault, before any note: the voice set-up
path). **SF6C / T004**: no C there: the four sfh_reset hooks dropped (0xb82440 resets the 5-word records at
0x250160 + 0x14 v, digikit finding 96; sf_reset always returned), sfh_init a stub.py "setword" step (pending = 0xffff,
then the stock init 0xb81fa4); sf_reset/sf_init left out under SF_SETUP_ASM. pack_build counts the recipe's own SF hooks.
All checks pass (sf1, bwrt, fx, guard; the stub called directly: pending 0xffff, the left record set up, every right
record re-copied after). T004 = T003's main OS on SF6C, quick brick check 0 FAIL; out/device-tests-t004/.
**T004 crashes on a project change too** (12-09). **T005**: a diagnostic: SF7C = SF6C with `faulttone_rep.s` (the fault
tone, then the fault's code and Elektron's fault-record address into reply half-words 8..11 of both reply pages:
code, marker 0xfa17, address low, high; sharcvm with a made-up record: both pages written, tone kept) and
**dsp-fault-dn2 0.1** (ColdFire, ev_draw: once half-word 9 is 0xfa17, latches and draws "DSP <code>" and the address in
its own 3x5 hex digits at 2x; link record DX1, `scripts/dx1_build.py`; emulator with `--poke 80001a30=0507fa179abc001c`:
latched and drawn). pack_build `STAB['T005']`, quick brick check 0 FAIL; out/device-tests-t005/ (sha256 f57e4564...).

**T005 on the unit** (12-09): `DSP 0507 0018AC42` at a project load and when C, D and B were turned together (no
single knob). Elektron's slot-0 ("EMUI") handler 0xb8b546 records DM(I6-1)+1, the active C frame's return address, not
the PC (PARI records PCSTK, ILOPI SHDBG_DBGREG_ILLOP): 0x18ac42 = mrb_set called for knob 4. Two read-only agents: no
stock code or boot block writes block 2 near our code; no BRKCTL/breakpoint set-up; the boot ROM writes code2 as built.
**T006** = SF8C: SF7C + `ft_capture.s` (code2's end, recipe key `asm_tail`, linked after the split objects so nothing
moves; the handlers' park now jumps there, then to ft_fault): PCSTK, PCSTKP, IMASKP, IRPTL, I12, I7, I6, mrb_set's
frame words, SHDBG_BRKSTAT/BRKCTL, SHBTB_CFG, SHDBG_EMUN, MODE1, IMASK into reply words from half-word 12 (marker
0xca970012); dsp-fault 0.2 (DX2). Its screen ran the last two rows together and never turned its page (the DN2 draws on
request): **T007** = SF8C + dsp-fault 0.3 (DX3: four rows, three pages every 3 s by ev_tick setting ctrl+0x20; the
emulator preview shows all three). **T007 on the unit**: frame = mrb_set for knob 3 (SIZE), I12 = mrb_knob's return
(normal), I7 = I6-0x20 (frame live), **PCSTKP 0, IMASKP 0, BRKSTAT 0, BRKCTL 0**: no interrupt and no breakpoint, the
code jumped to IVT slot 0 inside mrb_set's compare chain; SHBTB_CFG 0x8 (Elektron's reset 0x1c135e: DIS 0, INVAL,
SRETDIS). Only with several reverb knobs changed in one block. **Cause: the branch predictor** (rarely taken,
direction-changing code at some addresses; T001's 0x312768 never failed; every-block code is fine anywhere).
**T008** = SF9C: the reverb hook's stub calls `mrb_glue_guarded` (`btb_guard.s`, code2's end): SHBTB_CFG.DIS set, 12
48-bit non-branch instructions (PRM 4-13), mrb_glue_process, DIS cleared; MRB and the glue byte for byte SF8C's.
**T008 held on the unit** (the exact pattern, project loads). Cost (sharcvm, worst 11 cycles a branch): MRB 0.5 % of
a 667k-cycle block (compressor 2.8 %, flanger 1.2 %, stereo filter 4.3 % if they were guarded too). Also found: the
harness verify_sfp1.make kept MRB's DDR for listed names only, so SF7C+ read the stock reverb's state there (NaN):
the names added, fx check PASS for SF8C, SF9C, SFGC. build.py's reach check now reads asm_tail files and counts parks
as entries. Restriction checked and not the cause: PRM 4-14 (1) twelve valid 48-bit instructions after a branch
(T002 had a 124-byte gap and crashed, CETE 16 bytes and ran for hours).
**DW01** (12-09, the owner: MRB only, the first published build is DW01): SFGC = SF9C without ft_capture (the wrapper
at 0x3159d8, the park to ft_fault again), T004's mods (no dsp-fault); main OS = DW04's byte for byte (7a2018ca...);
pack checks ok; out/device-tests-dw01/ (sha256 e28a3515...). Release 0.5.0 prep: docs/release/digiwerk-0.5.0.md
(draft), README draft (one build from 0.5, Marbles linked), the web patcher's branch (worktree .claude/worktrees/wp05:
release.json DW01 0.5.0, packs/DW01.json, Marbles in Sources), uncommitted. **The SPRD lock display "bug" was the test**: sprd-plock.script took its
picture 0.5 s after `down q`, before the emulated OS registered the hold (0.5-1 s, varying, on DW02 too; DEL
failed the same way in DW04's run). Held 2 s, DW04's main OS (= DW01's) shows DEL 9 and SPRD 19, both inverted
(scripts/sprd-lock-hold.script: screens at 0.5, 1 and 2 s). No fix needed.
**DW01 on the unit** (12-10, the owner: "looks very stable") -> **Digiwerk 0.5.0** on the owner's go: one build,
DW01 (played 10 Dec 2026, brick check 12/12). The release notes, the README (one build from 0.5, the tape echo out,
Marbles linked), the web patcher's branch web-patcher-0.4 merged (release.json DW01 0.5.0, packs/DW01.json with the
date, the placeholder DW05.json removed, `make web` all passed), gh-pages replaced with out/patcher/web, tag v0.5.0, a
GitHub release with no files (the web page is the only patcher). The fork: dsp-fault-dn2 0.3 (T006-T008's
diagnostic screen). The patcher on naturarum.dev: handed to the website's session (naturarum.dev/digiwerk/ mirrored
from gh-pages, or digiwerk.naturarum.dev; the owner picks there).
