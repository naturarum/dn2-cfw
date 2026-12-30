# FT01: an OS sent to the Digitone II over USB (29 December 2026)

Step 03 of Digiwerk Patcher sends the build it has made, or Elektron's OS 1.12, over Web MIDI (`tools/patcher/web/osupdate.js`), with the messages the Digitone's own OS takes an update by. Which messages those are is known from elektroid (github.com/dagargo/elektroid); what the
Digitone II does with each one was read in OS 1.12 and run on its own code in the emulator. No code of others. Marks: **[verified]**, **[inferred]**, **[run]**: run on Elektron's code in the emulator.

## The OS's side, run in the emulator

`scripts/osup_bridge.py` puts the running main OS (Elektron's 1.12, or a build) behind a line protocol: SysEx in through its own USB MIDI
parser (`0x4011f3c0`), answers read where it packs them for USB (`0x40004734`), its screen, its keys, its update state. The OS takes the update
messages from USB only (`0x40120c0c`: interface 2 or 4). Two waits had to be kept from digikit's forced wake-ups: the one for the update
screen (`0x40129db8`) and the timed one it is made of (DTIM1, `0x4013492c`); without that a start fails with "Could not initiate OS upgrade".
**Checked against the unit:** its answers to ping, version, start, the first three blocks and the last one are those the owner's unit gave, byte for byte.

| message | what the OS does [verified: `FUN_40125f9e`, `40129c56`, `40129f36`, and run] |
|---|---|
| start `0x50` | u32 size, **big-endian**, "sysex", a byte: 1 = ask UPGRADE OS NOW? when the file is there. Opens the OS UPGRADE screen and waits for it, 2.5 s at most. Refused: `OS Upgrade is already in progress` (only while blocks are coming in, state 2), `Unsupported file type`, `Could not initiate OS upgrade`. only the end message looks at the size |
| write `0x51` | u32 CRC-32, u32 length, u32 place, the bytes. Answer: the bytes it holds in all (u32), 0 go on, 1 it has the whole file, 2 the CRC is wrong (**nothing else happens**), 3 an error with its text. **A block that begins below what it holds is confirmed and left out**, so a block can be sent again. A gap is not noticed as one: the file's own checksums fail (`Invalid checksum`) |
| the last write | the file's checksum and HMAC are checked before the answer; about a second later the question comes up |
| end `0x52`, 0 | cancels: the state is cleared, the question and the screen close, answer 2. After an error: answer 1 with its text, the state cleared, `UPGRADE FAILED` stays on the screen until a key |
| NO at the question | the question closes; it keeps the file in RAM until a new start. NO while it receives: CANCEL OS UPGRADE?, YES: `Upgrade canceled` is the answer to the next block |
| a write of nothing with a wrong CRC | changes nothing in any state, and its answer has the count: the page asks so whether the unit still holds the file, which is how it knows a restart from a cable that was out |

A start works from any screen, with a menu open, from the OS UPGRADE page the user opened and while the sequencer plays [run].
After the restart Elektron's OS and Digiwerk give the same version (1.12, os-version-dn2); the page tells them apart by the sample library's HELLO.
The erase starts at `0x80000` and SUCCESS! REBOOTING comes after the last page is written, three seconds before the restart (`FUN_40139104`).
After YES the flash holds exactly the file's container, from `0x80000` on [run: the emulator notes every page].

## While it writes: a new start corrupts the flash

**After YES the OS writes the flash out of the memory the file came into, and it goes on taking messages** [run on Elektron's code, twice, the
second time by the reviewer]:

| sent while it erases or writes | what happens |
|---|---|
| ping, version, the write of nothing, the last block again | answered as before the YES; the flash gets the right file |
| end `0x52`, 0 | answer 2, the flash gets the right file, but **the ERASING / WRITING screen closes: the normal screen is there while it writes on** |
| **start, then blocks of another file** | the start is let in, every block is confirmed, and **the flash gets a mixture**: 817,688 of 1,984,560 bytes wrong in our run |
| start, then the same file | the flash gets the right file, by luck: the bytes are the same |
| start of another file in the first moment, before the erase | the first file is dropped and the new one comes in; nothing is erased |

A unit in that state would most likely not start; the STARTUP menu is untouched and takes Elektron's OS over DIN MIDI [inferred]. **It holds for every program that sends an
update**, Transfer among them: nothing may be started between YES and the restart.

From outside, "it waits for YES", "NO was pressed" and "it is writing" look the same: the write of nothing answers `Data not expected` with the
whole count. Only the person sees the screen. So:

- Once the last block has gone, the page sends nothing that changes anything until the unit has restarted. Stop on the last block leaves the question
  on the Digitone too.
- When the page finds a whole file from before, it stops and asks what the screen shows. The unit's screen stays as it is.
- On "Its normal screen is there" it sends end 0 (nobody can press YES for that file any more), waits a full minute all the same (YES to restart takes
  about 25 s on the unit), asks once more what it holds, and only then starts. A wrong answer costs the true screen, never the flash.
- The time of that end 0 is kept in the browser, for a page that is opened anew meanwhile. Within a page the computer's clock isn't used: it may be set.
- `send()` refuses to start over a whole file by itself too.

## The sender

One question at a time. Every write is confirmed with the right count, or sent again (three tries, 3 s each, 12 s for the last), or the attempt
stops with end 0. After the **last** block there is no end 0, whatever happens: the Digitone may be asking or writing already, and the page doesn't say
that nothing was written. The numbers of its questions start at random, so an answer to another number is another program's: Transfer or something that
speaks like it. The backup question comes before the port is opened: on Windows only one program can have it.

## What a browser does with MIDI ports [read in Chromium's source; only the first line is tried anywhere]

- SysEx comes in whole, also in several USB packets.
- `open()` never fails, `send()` to a port that is gone is dropped without a word: only the missing answer tells.
- On Windows a port that another program has is not in the lists, until the device comes anew. And Chrome keeps the ports it has seen for as long as the page holds
  its MIDI access: hence "reload this page" when Transfer can't find the Digitone, and "pull the cable out and put it back" when the page can't.
- A device that comes back has new port objects, or the old ones.

## Tests

| test | what it does |
|---|---|
| `test_osupdate.mjs` | the stand-in, every fault by itself, and what the page says to it (in `make web`) |
| `test_osupdate_random.mjs` | forty random acts a visit; the rules that must hold at every moment (in `make web`). It found what the other one had not: untrue sentences, and YES in the same moment as a Stop on the last block |
| `test_osupdate_unit.mjs` | the page's sender on Elektron's own code, on 1.12 and on the build: whole files both ways, NO, YES with the flash compared byte for byte, faults, and another file sent while it writes (the screen stays, nothing is started). The stand-in and the OS get 37 questions and give the same answers, every byte |

## On the unit [unit]

The first send with real Web MIDI: 30 Dec 2026, Brave on a Mac. DW72 sent, YES on the Digitone, and it restarted by itself. Not tried yet: Windows, Chrome and Edge, Stop halfway, the cable out.
