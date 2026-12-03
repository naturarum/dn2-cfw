# SPDX-License-Identifier: GPL-2.0-or-later
"""Start sharcvm from a DSP state dumped by digikit's coupled emulator (`coupled-run --dump-dsp`), so the voices
play the notes held when the dump was taken (SF01 stage 1).

The dump is a `SHRD` blob: registers, then every DSP memory range written since the image. Only the memory ranges
are used; L1 comes at its 0x28000000 alias, which the VM maps. The ranges below the L1 base (system registers) are
skipped. The ColdFire frame of the dump's SPI half becomes FullDSP's frame; replaying it every block holds the notes
(new notes are found by comparing a frame with the previous one).

Frame per voice v (verified here, 2026-11-18): 0x2 + 2v the note, 0x34 + 2v the velocity, 0xb4 + 2v the filter
machine (0 MULTI-MODE -> dispatch case 1, 1 -> case 3, 2 -> case 2, 3 and 5 -> the comb code with its ring, 4 ->
case 5, 6 and up none), rows of 73 words at 0xda + 0x92v (T3.3).
"""
import struct

from fullblock import FRAME_LEN, RX_BASE, SPI_HALF, FullDSP


def memory_ranges(blob):
    """{address: bytes} of a SHRD blob's memory ranges (format versions 1-4)."""
    if blob[:4] != b"SHRD":
        raise ValueError("not a SHRD DSP state")
    off = 12
    if blob[off]:
        off += 3 + struct.unpack_from("<H", blob, off + 1)[0]
    else:
        off += 1
    off += 128 * 9 + 7 * 21                       # registers, then the special registers
    off += 4 + 13 * struct.unpack_from("<I", blob, off)[0]       # MMRs
    off += 1 + (13 if blob[off] else 0)                           # a pending branch
    off += 2 + 16 * struct.unpack_from("<H", blob, off)[0]       # loops
    off += 2 + 4 * struct.unpack_from("<H", blob, off)[0]        # the call stack
    off += 2 + 27 * struct.unpack_from("<H", blob, off)[0]       # the status stack
    n = struct.unpack_from("<I", blob, off)[0]
    off += 4
    out = {}
    for _ in range(n):
        a, ln = struct.unpack_from("<II", blob, off)
        off += 8
        out[a] = blob[off:off + ln]
        off += ln
    return out


def from_dump(path, vm=None, keep=()):
    """A FullDSP with the dump's memory and frame. keep: (lo, hi) ranges left as they are in vm (an effect of ours whose
    state the stock dump would overwrite, e.g. MRB's in the stock reverb's DDR region). Returns (dsp, bytes loaded,
    bytes skipped)."""
    d = FullDSP(vm)
    ok = skipped = 0
    for a, data in memory_ranges(open(path, "rb").read()).items():
        for lo, hi in keep:
            if a < hi and a + len(data) > lo:
                head = data[:max(0, lo - a)]
                tail = data[max(0, hi - a):]
                if head:
                    d.vm.write(a, head)
                if tail:
                    d.vm.write(max(a, hi), tail)
                ok += len(head) + len(tail)
                skipped += len(data) - len(head) - len(tail)
                break
        else:
            try:
                d.vm.write(a, data)
                ok += len(data)
            except Exception:
                skipped += len(data)
    spi = d.vm.rd32(SPI_HALF)
    d.frame = bytearray(d.vm.read(RX_BASE + 0x1000 * spi, FRAME_LEN))
    return d, ok, skipped
