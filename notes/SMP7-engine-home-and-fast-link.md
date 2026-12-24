# SMP7: the engine's home and the fast link test (SM05, 2026-12-16)

The owner, after SM04 held ("place C and D both held with 16 voices"): "build it!!" for SM05 as proposed. Their
answers: SAMPLE's knobs show in the LFO's destination list. For later: "at some point we will need sample visualizer
like on digitakt" (SMP6's option E, the waveform page; not in SM05).

[V] verified here (code, the unit's readings, Analog Devices' reference text), [I] inferred.

## 1. What SM04's sitting settled

- Places B, C and D each held SAMPLE's engine with 16 voices, loops and the effects. The engine's home is **place
  C** (0x20088400, large L2 memory): the room for MULTI and STRETCH is there, and B (fast L1) is not needed. [V on the
  unit, by ear]
- USB carries about 0.9 MB/s in messages of up to 16 KB; the +Drive has about 19 GiB above our area; the DSP's DDR is
  set up as 512 MB. (notes/SMP6 section 7)

## 2. The Digitakt's page link: both ends are set up on the Digitone

The readings, from the unit with SM04 (scripts/sm04_usb.py, read-only):

| reading | value | meaning |
|---|---|---|
| ColdFire Rapid GPIO, 0x8c000000 (direction, data, enable) | 0xFF80, 0x0000, 0xFF81 | stock's set-up 0x400cf618: bits 15-8 data out, bit 7 clock out, bit 0 ready in [V] |
| DSP PORTB_FER 0x31004080 | 0x7fd0 | pins PB4 and PB6-PB14 in peripheral mode [V] |
| DSP PORTB_MUX 0x310040b0 | 0x00000200 | PB4 on its function 2, PB6-PB14 on function 0 [V] |
| DSP LP0_CTL, LP0_STAT, LP0_DIV 0x30FFE000.. | 0, 0, 0 | link port 0 off [V] |

On the ADSP-21569, PB4's function 2 is LP0_ACK and PB6 is LP0_CLK, PB7 LP0_D0, and so on, with PB8-PB14 most likely
D1-D7. This comes from a web search summary of Analog Devices' SoM board schematic. It agrees exactly with the mux
values above (function 2 on PB4, 0 on the next nine pins). Analog Devices' datasheet table was not read: the site
did not answer. [I, strong]

So stock 1.12 puts the ten link-port pins into link-port mode at start-up, as the Digitakt's DSP does, and never
turns the port on. The ColdFire side's sender, 0x400cfb0e / 0x400cf2dc, is the Digitakt's (SMP4 section 3). The
Digitakt II research (CC0, vendor/digitakt-ii-firmware-research-public) and digikit's emulator (GPL-2.0) describe the
protocol:

- each byte goes on RGPIO15-8 with RGPIO7 high, then low;
- the receiver latches on the falling edge;
- four bytes make a word, low byte first;
- RGPIO0 is the receiver's ready, polled once a word.

Whether the board joins these pins is still not proven: the research stops at the BGA balls. [I]

## 3. SM05

**DSP, recipe SM5A** (tools/dspsplice/build.py; -DSMP_FIXED):

- **The engine.** SM4A with smp_block arming place C's copy at the first block (the same call as SM04's armed
  path), and the machine lookup's entry 5 set by the build (as SM01). SAMPLE plays from power-on.
- **No code by address.** The link's call and arm frames are not built: nothing runs code at an address a USB
  message names. Peeks stay. The other code places and copies are as SM4A's, never called.
- **Two link commands** (smp_voice.h):
  - LP on turns link port 0 on as a receiver, its DMA (channel 30) in stop mode writing to the pool's range at a
    word index, 1 to 0x40000 words, inside the link's span, or refused. The registers come from HWR chapters 14
    and 27: LP_CTL EN, TRAN 0; DMA_CFG 0x227 = EN, WNR, SYNC, PSIZE and MSIZE 4 bytes, stop, no interrupt; the DMA
    before the port.
  - LP off turns both off again.

**ColdFire, sample-store 0.5** (vendor/elekloader examples):

- X refuses call and arm, and gains LP on and LP off.
- LP (command 12) sends a known pattern. It runs in the frame interrupt, 512 words a frame (about 3 MB/s at most).
  - Before each word it reads the ready line a bounded number of times. If ready does not come, it tries again the
    next frame, and after 1,500 such frames in a row it stops.
  - The bytes go out as stock's sender puts them. Stock's own sender is never called: it waits for ready without
    end.
- WRITE takes pieces of up to 7,000 words.

**The page, version 5** (tools/patcher/web, not linked or published):

- Sends in 7,000-word pieces.
- No code places.
- "Test the fast link" does the whole test:
  - reads the ready line;
  - turns the port on into a fresh 1 MB area at 0x88000000 + n MB, a new one each run, so the DSP's cache can hold
    no old words for it;
  - reads the ready line again;
  - sends 1 MB with a random seed and times it;
  - reads the port's and the DMA's state and six words back;
  - turns the port off;
  - says WORKS, NOT CONNECTED or PARTLY.

## 4. Checks (2026-12-16)

| check | result |
|---|---|
| verify_smp5.py SM5A (sharcvm) | PASS. DW01's code blocks unchanged. Boot: armed with place C's copy, entry 5 = 5; with no SAMPLE slot, outputs bit for bit DW01's and no memory word differs. Peeks work. Call, arm and disarm frames change nothing. The pool goes through the link; a wrapped index is refused. All twelve play cases of SM04's check are bit for bit the float32 model, the chord's slots DW01's. LP on: nine register writes and 'LPON'; 0 words, over 1 MB, past the span and a wrapping index are refused with no write. LP off: two writes. A reset stops the voices and keeps the engine armed. The predictor guard is in the stub. |
| sm7_unit.py (the mod's code in digikit's ColdFire emulator against SM5A, and a stand-in link port) | PASS. Version 5. A 5,530-word image in one WRITE; a message over the buffer refused. The feed is DONE, the pool word for word, the engine armed from boot. Peek works; call and arm refused by the mod, nothing reaching the DSP. LP on, over-1 MB refusal and LP off answered. LP sends 3,000 words, each right, low byte first, falling-edge latch, 512 a frame. With ready low for three frames it waits and goes on. Without ready it stops at its limit. BEGIN, X and a second LP are refused while it sends; LP 2 stops it. |
| test_samples.mjs | 52 of 52: the pattern as the C computes it; 7,000-word pieces; a long WRITE fits 16 KB; the fast-link test wired, not connected, port refused, and a garbled word. |
| the page in the browser pane against a version-5 stand-in | Diagnostics shown, no code places, no scan and no "eight at a time"; SAMPLE's line for version 5; the fast-link test runs and says "WORKS" with the words checked; no console error |
| pack_build.py SM05 | 18 checks ok |
| quick brick check | 7 PASS, 0 FAIL, 5 SKIP |
| SM05 whole (its 22 mods) in the ColdFire emulator, booted cold, sm6-page.script | it boots; the SYN page is SAMPLE's with its seven knobs; each knob turns (popups "Level=104" and so on); a note played; no fault |

**Not shown by any emulator:**

- whether the lines are joined on the board;
- how fast the port takes bytes that the ColdFire bit-bangs (no rate is set by the receiver: HWR 14, "the receiver
  can operate at any asynchronous frequency up to the maximum");
- whether the DMA's writes land as the reference says. sharcvm keeps no peripheral registers: the check counts the
  writes, not their effect.

## 5. What the result decides

- **WORKS:** SM06 loads the pool through the link: the feed's pieces go over Rapid GPIO into DMA at their pool
  addresses. The cache needs care: the engine reads the pool through the DSP's data cache, so a load must invalidate
  the lines it replaces. At the test's rate, 16 MB would load in seconds, and 400 MB becomes a question of the
  +Drive's read speed.
- **NOT CONNECTED:** the board does not join the lines (or the port needs more than the reference's receive steps).
  The way then is the audio link's spare slots, as dn2mk2 does (SMP4 section 2, about 0.7 MB/s).
- **PARTLY:** the words that came back show the wiring or the byte order. One more probe build decides.

## 6. Owner's list, still open

Waveform page (the Digitakt's sample view), library management, MULTI with the SFZ converter in the browser,
STRETCH, MIDI CC for SAMPLE's knobs, a DSP load figure.

## 7. Readings on the unit with SM05 (2026-12-16, read-only, out/sm05-survey/survey-1.json)

Read over USB through the sample store's peeks. Only configuration and
status registers were read, never a data register.

**The engine.** After the samples had loaded: armed with place C's copy (entry 0xbc4906), the machine lookup's
entry 5 = 5, fault record empty. Nothing armed it: SM05's design holds on the unit. [V]

**Clocks.**
- CGU0: MSEL 100, DF 0; CSEL 2, SYSSEL 4, S0SEL 4, S1SEL 2, DSEL 3.
- CGU1: MSEL 60, DSEL 3.

The input clock cannot be read. Twenty MHz fits everything: the 1 GHz part, and DDR at no more than 400 MHz through
CGU1. With 20 MHz:
- the core runs at 1 GHz, so a 32-sample block is 667k cycles;
- SYSCLK is 500 MHz, SCLK0 125 MHz and SCLK1 250 MHz;
- DCLK is 400 MHz.
[I]

**The DSP's audio links.**
- **SPORT0** (A transmits, the DSP to the ColdFire; B receives):
  - multichannel, 16 channels (WSIZE 15), all 16 on (CS0 0xffff), 32-bit words;
  - clock and frame sync come from outside (ICLK 0, IFS 0);
  - DMA 0 and 1 move 512 words a block (16 × 32).

  This is the TDM link to the ColdFire. Its raw room is 16 × 4 bytes × 48 kHz = 3 MB/s each way. dn2mk2 uses
  the ColdFire-to-DSP slots 8-15 (THEIRS). [V registers; I its use]
- **SPORT4** A and B: two channels, 32-bit, OPMODE 1, outside clocks, DMA 10 and 11 at 64 words a block: the
  codec. [I]

**DMA.**
- Running:
  - 0 and 1 (SPORT0);
  - 10 and 11 (SPORT4);
  - 26 and 27 (SPI2: 1,374 16-bit words a frame = 0xabc bytes, the SPI frame with its tail).
- Configured but off: MDMA2 and MDMA3.
- Free: DMA30 (LP0), DMA36 (LP1), MDMA0 and MDMA1.

[V]

**The ColdFire's DSPI2** (the SPI link to the DSP): master, 16-bit frames, CTAR0 with PBR 3, BR 2 and DBR 1, so
SCK = bus clock / 3. MCF54415's bus clock is half its 250 MHz core [I], which gives about 41.7 Mbit/s. At that rate
the 2,748-byte frame takes about 0.53 ms of each 0.667 ms block: the SPI link is about 80 % busy, and the tail's
24 bytes a frame has little room to grow. [I]

**Pins.** PORTA FER 0x1c13 MUX 0x01500000; PORTB FER 0x7fd0 MUX 0x200 (the LP0 pins); PORTC all GPIO. RGPIO as
SM04 read it. [V]

**Not read: the DSP's cache set-up.** SHL1C_CFG is a core register (core address 0x3E000). A read from C is not
certain to reach it, and a wrong read risks the DSP. dn2mk2 reads stock's start-up as enabling the caches (0x4100)
with all of L1 and a small L2 window non-cacheable (THEIRS). That leaves the DDR pool cacheable, so a fast loader
must invalidate the lines it replaces, or the engine may play stale words.

**A MIDI note over USB** (C4, channel 1, to track 1 with SAMPLE's page on screen) started no voice at all.
Before, during and after the note:
- the 16 voice owners (0x80005308) read 0;
- the voice records' type bytes (0x8000487c + 153 v) read 0;
- the frame's 16 types read 0.

So this run says nothing about SAMPLE and live notes (still open). The voice's type byte is copied
with 0x99 bytes from the sound (+0xde) by two routines:
- 0x4002549c (sound, voice), after the permission test 0x400dc2fe;
- 0x4002591e, which updates every voice of a track.

Our permission hook passes SAMPLE as WaveTone, which is allowed. [V]

## 8. The LFO on SAMPLE's knobs does not reach the DSP (2026-12-17, the owner at the unit, the readings over USB)

The owner put LFO 1 on TUNE with a large depth and a slow speed, and heard nothing of it ("i dont think the lfo
does anyting at all"). Over 5 s at 187 reads a second (out/sm05-survey/lfo-tune-1.json):
- the raw row's TUNE held still at 17376 (67.9) on four voices;
- the frame's TUNE word, as the stock builder leaves it, swept from 15746 down to 0 and back (232 values). [V]

So the OS computes the LFO into the frame. Since sample-store 0.4 (SM04), knobs() then rewrites SYN slots 25-32
of every type-5 voice from the raw row before the driver sends the frame, which throws the LFO away. The rewrite was
added so that SAMP and STRT jump instead of gliding (stock smooths 3 % a block). [I, strong: the owner's ear plus
the two readings]

**For SM06.** Send the raw knob plus the LFO's share, not the raw knob alone. That needs the place where the OS adds
modulation, after or inside the smoothing (0x400db28e: raw 0x80003af0, state 0x8000de60, out 0x800068e4). It is to
be found in the listing first. A simpler fallback: rewrite only PLAY and SAMP (discrete) and latch STRT, LEN and
LOOP at the note, leaving TUNE and LEV to the stock path, where a glide does no harm. Parameter locks should work
already, since a lock changes the raw row; that is the next reading.

**Parameter locks work** (2026-12-17). The owner locked SAMP on some trigs. The note log read over USB shows the engine
starting notes alternately with samples "49" and "31" from the first locked bar on: 91 notes of 49 and 15 of 31
over the minute logged. A lock changes the raw row, which is what SM05 sends. [V]

## 9. The fast link WORKS (2026-12-17, the owner's run of "Test the fast link")

    Fast link: WORKS. 262144 words (1024 KB) in 0.35 s: 2901 KB/s, 6 of 6 words checked right.
    details: seed 0xF5924B35, area 0x89400000; before: port 0x00000000, DMA 0x00006200, 262144 words left, at
    0x89400000; after: port 0x00000000, DMA 0x00006000, 0 words left, at 0x89500000; frames 512, waits 0; port off yes

What it proves:
- **The board joins the ColdFire's Rapid GPIO lines to the DSP's link port 0.** The Digitakt's own sample link
  works on the Digitone with stock pin set-up and our receiver.
- **The pattern arrives exactly.** The words were sent low byte first, latched on the falling edge, and the six
  checked words (first four, middle, last) were right.
- **The DMA wrote the whole 1 MB.** It ended idle with 0 words left at the area's end.

The receiver never once held the sender back: no waits. The 2.9 MB/s equals the sender's own cap (512 words a frame
at about 1,500 frames a second), so the link itself can probably go faster with larger pieces a frame, as far as the
ColdFire's time in the frame interrupt allows. [V the rate and the words; I the headroom]

What it changes:
- Loading 16 MB into the DSP: about 5.5 s instead of about 7.5 min through the SPI frame's tail.
- 400 MB at this rate: about 2.3 min, so the +Drive's read speed and the ColdFire's RAM become the next limits.
- The loader for SM06: the feed's pieces go over this link into DMA at their pool addresses, and the engine's view
  of the pool must stay coherent with the DSP's data cache (section 7).
