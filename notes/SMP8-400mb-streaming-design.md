# SMP8: samples from the +Drive to the DSP over the fast link, up to 400 MB (design, 2026-12-17)

The owner, after the fast link held on the unit (notes/SMP7 section 9): "the +drive should read fast enough, since
digitakt loads the samples from there. we should try that now." [V] = read in a listing, a reference or on the unit;
[I] = inferred; THEIRS = a third party's finding.

## 1. What is known

- The fast link works. ColdFire Rapid GPIO feeds the DSP's link port 0, with DMA channel 30 writing to DDR: 1 MB at
  2.9 MB/s, every checked word right, no waits. 2.9 MB/s is our sender's cap (512 words a frame from the frame
  interrupt), not the link's. [V, SMP7 9]
- The DSP's DDR is 512 MB. Our pool range, 0x84000000-0x9D000000 (400 MB), passed SM02's memory check. [V]
- USB carries about 0.9 MB/s in 16 KB messages. Sending 400 MB once takes about 7.5 min. [V, SMP6 7]
- The +Drive has about 19 GiB from our area (sector 0x7C0000) to its end. [V]
- **The DSP's data cache is write-back** (PRM 8: "If the write access is a miss, the write becomes a through access";
  hits are written back later). Stock turns on only the DM cache: SHL1C_CFG = 0x4100, that is DMCAEN plus DMCAINV
  at enable (THEIRS: dn2mk2's static read; the bit meanings are PRM table 33-1 [V]). The I-cache and PM cache are
  off. A DMA into DDR therefore leaves stale lines in the DM cache. A dirty line of the pool, from a core write
  such as the reset's, could also be written back over new data. [V reference, I for our case]

## 2. Storage: 'DWS3' on the +Drive, streamed both ways

- Sector 0x7C0000 holds the header: 'DWS3', version 3, image words (32 bits; at most 0x0C800000 16-bit words, 400 MB),
  the sum of the image's words, and a count of samples. It is written last; BEGIN clears it first.
- From sector 0x7C0001: the image, the pool's bytes in order, as today: a 'DWS2'-style directory of 64 entries (1,028
  16-bit words), then the frames. The directory format stays as SM04's. The engine's code is unchanged.
- **USB to the +Drive, streamed.** The page sends 6,144-word pieces (12,288 bytes: 24 whole sectors, about 14 KB on
  the wire). Each WRITE goes straight to its sectors with fw_card_write, in the SysEx handler (the MIDI task), and
  is answered after the write. The running sum is kept, and END checks it and writes the header. The ColdFire keeps
  only the directory in RAM (0x46800000, for the SAMP knob's names). Nothing else is held, so the 16 MB limit of
  sample-store 0.4 goes.
- The directory stays at 64 entries: 400 MB over 64 samples is about 6 MB (65 s) each. More samples is library
  work, for later.

## 3. Loading into the DSP

The load runs at power-on and after a transfer:

1. **Reset**, as today: a link frame. The DSP clears the pool's magic and stops the engine's voices.
2. **LP on**, for the whole image: the destination is word 0 of the pool, the count is the image's 32-bit words.
   The DSP first writes back and invalidates the whole DM cache (SHL1C_CFG |= DMCAWB | DMCAINV, PRM 8-11 "full-cache
   write-back invalidation"). That leaves no dirty pool line to be written back later. Then it arms DMA 30 in stop
   mode and enables the port, as SM05 does. SMP_LP_MAX grows from 1 MB to the pool's size.
3. **The stream.** The ColdFire reads the image from the +Drive in pieces into a buffer and sends each over the
   link. The image's first two 32-bit words (magic, count) go as zeros, so the engine keeps refusing notes while
   the samples arrive.
4. **LP done**, a new command. The DSP checks DMA 30's count is 0, turns the port off, and writes back and
   invalidates the whole DM cache again: the engine's next read of any pool address comes from DDR.
5. **Magic.** A link data frame writes the directory's first two words. The engine plays from the next note.
6. **Verify, in the background.** A new DSP state sums the pool, 4,096 words a block (16 KB, about 24 MB/s, 17 s
   for 400 MB). The ColdFire compares the sum with the header's. A mismatch is shown on the page and the screen;
   play is not held back meanwhile.

Rate: 2.9 MB/s from the frame interrupt today, so 400 MB in about 2.3 min. A sender in a task, not the interrupt,
may well go faster: the link never asked the sender to wait. The +Drive's own read speed is to be measured (the
Digitakt reads its samples from the same kind of drive).

## 4. Where the stream runs on the ColdFire (study pending)

The card driver blocks, so the stream cannot run in the frame interrupt. It needs a task context that may block
for minutes without holding up the UI, the sequencer or the audio. That is the research agent's question (section
5). The sender itself can then run in that task: a loop on the Rapid GPIO, as stock's 0x400cf2dc, with our bounded
wait.

## 5. The OS study (a research agent's reading of stock 1.12, spot-checked here)

**The kernel is Elektron's own, not FreeRTOS.** [V; the create call and its start spot-checked at 0x4012bb5a-0x4012bb82]
- Task creation: 0x400012c8(tcb, entry, prio, stack, size) prepares the task, and 0x40001314(tcb) makes it ready.
  The TCB is 0x54 bytes, the stack is a static array the caller provides, and the entry takes no argument and must
  never return.
- Priorities: a higher number runs first, 0-15. Equal priorities take turns about every 10 ms.
- Semaphores: init 0x40001398. Take 0x400013a6 (counting) or 0x4000141a (binary), with no timeout and one waiter
  each. Gives that are safe from an interrupt: 0x4000148c and 0x4000155c.
- Mutexes 0x400015a0 / 0x400016d2; queues 0x40001834 / 0x40001896 / 0x40001928; yield is `trap #0`.
- No tick-based delay. The only sleep, 0x4013492c(µs), uses one shared timer under a mutex.
- A task switch saves d0-a7 only: no EMAC state.

**Stock tasks.** [V]
- 0: boot.
- 1: init, which ends in the idle spin at 0x400cf246 [spot-checked].
- 2: BgWorker.
- 3: SampleLoaderBgWorker. The Digitakt's loader worker: its class name is in the Digitone's image [spot-checked],
  like the sender 0x400cfb0e.
- 4-5: queue workers.
- 6: UI, event-driven.
- 7: MIDI in, where our SysEx hook runs [I].
- 8: MIDI and sequencer out.
- 9: deferred calls.
- 10: a 120 Hz task.

**The card driver blocks; it does not busy-wait.** [V]
- A read takes the driver lock 0x4667bd00 and a second lock 0x446244b8, shared with the serial flash. It then waits
  on semaphores the card's interrupts give, so the CPU is free while the transfer runs.
- The lock is released after every 64 KiB piece and passes to waiters first come, first served: our reads and
  stock saves take turns.
- No timeout anywhere.
- Zero-copy needs a 16-byte-aligned buffer and a multiple of 512 bytes; otherwise a 64 KiB bounce buffer is used.
- The bus is 4-bit, high-speed timing, card clock = base clock / 2. The base clock was not found: 10-20 MB/s is a
  guess [I], above the link's 2.9 MB/s.

**Writes.** [V]
- Each fw_card_write is CMD23 (reliable write) then CMD25 by DMA. No erase, trim or flush.
- Pad every piece to a multiple of 512 bytes.
- The caller (the MIDI task, for us) blocks during each piece. MIDI input queues have no overflow check, so pieces
  should stay short (12 KB) [I].

**The Digitakt II (CC0 docs).** It sends from a priority-2 task under a lock: a five-word descriptor, then 4 KiB
pages, paced only by the per-dword ready poll.

**The plan for SM06.**
- **The loader task.** Our own task at priority 2, created in smps_card_ready, where stock creates its own tasks,
  with a static 8 KB stack in our region.
  - It blocks on a semaphore until the frame hook sees the DSP answer.
  - It then reads the +Drive in 64 KiB pieces into an aligned buffer and sends each piece itself over the Rapid GPIO
    with the bounded ready wait. It never runs in an interrupt, and it gives way to every stock task above it.
  - The frame hook keeps the link frames: reset, LP on, LP done, magic, and the verify's sums.
- **Writes.** fw_card_write from the SysEx handler, 24 sectors a WRITE, as section 2 says.
- **Open until the unit shows it:** the +Drive's real read rate, and how fast the task's sender goes. SM06 times
  both and shows them on the page.

## 6. What SM06 holds, and what waits

- SM06: 'DWS3' streamed from USB to the +Drive; the load over the fast link at power-on and after a transfer; the
  DM cache handled as section 3; the background verify; the page for up to 400 MB (64 samples).
- Also in SM06: the LFO on SAMPLE's knobs (SMP7 8), if the place where the OS adds modulation is found in time.
- Later: library management (add or remove one sample), the waveform view, MULTI with the SFZ converter, STRETCH,
  loading the current kit's samples first.

## 7. Built (2026-12-17)

**DSP, recipe SM6A** (-DSMP_STREAM; section 7 image built from SM5A):
- smp_link (code5) only records LP on, LP off and verify in SmpSlot. The engine's copy in place C does them later
  in the same block (smp_eng.c, smp_eng_link_pc), because code5 had no room.
- LP on and LP off write back and invalidate the whole DM cache: SHL1C_CFG |= DMCAWB | DMCAINV, then clear the two
  bits, only if DMCAEN.
- The verify sums 4,096 words a block and counts its frame when done. A reset ends it.
- Code places other than C are gone, so code5 has 638 B free.

**ColdFire, sample-store 0.6:**
- 'DWS3' on the +Drive, written by WRITE in whole sectors in the pool's byte order. The directory is kept in RAM
  for the names.
- The loader task (priority 2, created in smps_card_ready; its stack, control block, 64 KiB read buffer and write
  buffer in our region 0x46810000-0x46832060).
- The load's steps in the frame interrupt: reset, LP on, stream, drain (DMA30_XCNT_CUR read to 0), LP off, magic,
  verify.
- The boot guard (header flag bit 0).
- LOAD (13).

**The page, version 6:** 400 MB, 6,144-word pieces, the load's progress and its figures, a Load button when held
or failed.

**Checks.**

| check | result |
|---|---|
| verify_smp6.py SM6A (sharcvm) | PASS. Boot armed from the first block, outputs bit for bit DW01's with no SAMPLE slot, no memory word differs. The pool through the link and a note bit for bit the model (forward, reverse loop). LP on 'LPON' with 9 register writes, LP off, three out-of-bounds LP on answered with 0. Call and arm ignored. The verify's sum right over three ranges (under a step, over a step, the whole pool), counted when done, a block a step; out of bounds counted at once with 0; a reset ends a verify. Predictor guard in the stub. **Not shown:** the cache write-back itself. sharcvm keeps no core registers, so the SHL1C_CFG path never runs in it. |
| sm8_unit.py (the mod's code in the ColdFire emulator, SM6A in sharcvm, stand-ins for the kernel calls, the +Drive and the link port) | PASS. usb: version 6 and 400 MB; a short piece before the end refused; every piece on the card in the pool's byte order; header 'DWS3' with flags 0; the directory in RAM. load: DONE, every byte sent (the first eight as zeros), the header marked "loading" during the stream and cleared after, the DSP's pool word for word, the verify's sum equal to the header's, a SAMPLE note bit for bit the model. boot: the task created once, the directory read back, DONE. guard: a marked header gives HELD, nothing sent; LOAD 1 loads it. verify: one byte changed on the card gives FAILED at the verify, the mark left set. stall: ready never comes, so FAILED in the stream with no hang. |
| test_samples.mjs | 57 of 57 |
| the page in the browser pane against a version-6 stand-in | room for 4,369 s, "held" with a Load button, Load followed to "Loaded … checked" with the rates; no console error |
| pack_build.py SM06 | 18 checks ok |
| quick brick check | 7 PASS, 0 FAIL, 5 SKIP |

**Only the unit can show:**
- the cache write-back's effect;
- the +Drive's and the task's real rates;
- how the loader task shares the CPU with the UI and the sequencer;
- the eMMC's write time for each 12 KB piece while sending.

**The emulator and our task** (2026-12-17). The first cold boot of SM06 in digikit ran, but FUNC + SYN never opened
MACHINE SEL. The CPU was sampled in our loader task's job loop and in sem_take; in SM05 it sits in the idle spin
0x400cf246.
- The warm snapshot shows our TCB on the priority-2 ready list (0x4664bca4) and current, with ld_sem's count at 1.
- The cause is digikit's live mode: `unblock=True` "force-satisfies every sem_pend whose count is <= 0"
  (emu/longrun.py), so that tasks waiting on hardware it does not model keep running. Our task sleeps on its own
  semaphore and loops when woken, so in the emulator it spins and the UI starves.
- On the unit the wait blocks: the kernel's sem_take (0x400013a6) unlinks the caller and traps, and only our frame
  hook gives the semaphore, during a load.
- longrun already had the remedy, `unblock_except` (semaphores to leave alone). Our digikit fork's emu.live and
  emu.gui now take it from DIGIKIT_UNBLOCK_EXCEPT (uncommitted), and SM06 was booted again with ld_sem exempted.
- Booted again from cold with DIGIKIT_UNBLOCK_EXCEPT=0x47e100b4 (ld_sem; digikit's tools/guirun.py, emu/gui.py and
  emu/live.py take it): the CPU idles in 0x400cf246 as in SM05; FUNC + SYN opens MACHINE SEL with SAMPLE listed;
  scripts/sm6-page.script ends on SAMPLE's page with its seven knobs. The warm snapshot shows ld_sem = {0, our TCB
  0x46832000} (we are its waiter), the priority-2 ready slot 0x4664bca4 empty, the current task the init task:
  asleep as designed. [V in the emulator]

## 8. On the unit (2026-12-17)

Run with the owner. The figures are the unit's own: LOAD's counters, at 1,500 frames a second. The probe
readings were read over USB, saved in out/sm06-unit/ (git-ignored).

| step | result |
|---|---|
| start-up | the build name SM06 in the header cache; no fault; lookup entry 5 = 5; the engine armed; no image on the +Drive |
| small set (5.24 MB, piano notes) after its send | loaded and checked in 1.12 s (+Drive 15.2 MB/s, link 9.7 MB/s); the notes play |
| the same at power-on | 1.57 s (+Drive 12.1, link 6.3 MB/s); loaded about 2 s after the unit was back on USB; header flags 0 afterwards (the guard's mark cleared) |
| 99.1 MB after its send | 20.3 s, checked (+Drive 14.0, link 10.8 MB/s); the USB send took 173.1 s (0.57 MB/s) |
| the same at power-on | 22.9 s, checked (+Drive 13.4, link 8.8 MB/s); done 25.6 s after the unit was back on USB |
| the same again (LOAD 1 over USB) while the owner played | 21.8 s, checked (+Drive 13.2, link 9.9 MB/s); no lag felt |
| sound | no click or odd sound in any load |

**Findings.**
- The link driven from the loader task (eight RGPIO writes a word) runs at 8.8-10.8 MB/s. That is three to four
  times SM05's test, whose sender sent 512 words a frame. Every load's sum matched the +Drive's, so the DM cache
  write-back and invalidate around LP on and LP off does its job [V on the unit].
- A load is serial: read 64 KiB, then send it. So 99.1 MB takes about 21 s (4.6 MB/s overall), and 400 MB would
  take about 90 s at the same rates [I]. Reading the next piece while the CPU sends this one (two buffers; the
  read is a DMA) would bring a load close to the link's own rate [I].
- **The lag.** During the first large set, the owner found the whole Digitone a lot slower: "everything with like
  a one or two second delay", but no odd sound. The probe saw nothing of it in a load:
  - It sampled about 11 times a second: the ready lists, the +Drive driver's lock 0x4667bd00, the eSDHC/NOR bus
    lock 0x446244b8, the panel buffer pointers and USB round trips.
  - At power-on, and during a load while the owner turned knobs and pressed keys, the UI task (priority 6) was
    ready about as often as after the load (8 % and 16 %, against 11 % and 18 %).
  - Nobody waited for either lock. No other task was queued at priority 2. USB answers stayed at 1.3 ms, and the
    screen redrew 4.8 times a second against 5.6.
  - The owner felt no lag in that load.
  - So the lag belongs to the send, not the load [I: from the order of the runs, not measured during a send]. The
    MIDI-in task (priority 7, above the UI) takes the SysEx at full USB speed, unpacks it and writes each 12 KB
    piece to the +Drive.
- Next: measure a send with the probe, then pace the page's send, or hand the +Drive writes to the loader task at
  priority 2.
