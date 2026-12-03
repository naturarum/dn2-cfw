# SPDX-License-Identifier: GPL-2.0-or-later
"""Run one FullDSP block, stopping at one PC every time it is reached and calling fn(vm) there (SF01: read the voice
chain's arguments and addresses while notes play). After a hit one instruction is stepped with no stop, then the
stop is armed again. The handler is entered as FullDSP.block enters it. Returns the block's 32 L and 32 R floats."""
import struct

import vm as V
from fullblock import CODEC_IN, DMA_HALF, HANDLER, OUT_FLOATS, RX_BASE, SPI_HALF, q31

NOSTOP = 0xffffffff


def block_stop_at(d, pc, fn, L=None, R=None):
    vm = d.vm
    L = L or [0.0] * 32
    R = R or [0.0] * 32
    spi = vm.rd32(SPI_HALF)
    vm.write(RX_BASE + 0x1000 * spi, bytes(d.frame))
    h = vm.rd32(DMA_HALF)
    vm.write(CODEC_IN + 0x100 * h, struct.pack("<64I", *[q31(v) for pair in zip(L, R) for v in pair]))
    i6, i7 = vm.reg("I6"), vm.reg("I7")
    vm.set_reg("R2", i6)
    vm.set_reg("I6", i7)
    vm.wr32(vm._dm(i7), i6)
    vm.wr32(vm._dm(i7 - 4), V.STOP_PC - 1)
    vm.set_reg("I7", i7 - 8)
    vm.pc = HANDLER
    while True:
        vm.lib.vm_set_stop(vm.h, pc)
        try:
            st = vm.run(10**9)
        except V.VMError:
            if vm.pc != V.STOP_PC:          # the handler returned to the sentinel, where there is no code
                raise
            break
        if vm.pc == pc and st == V.ST_STOP:
            fn(vm)
            vm.lib.vm_set_stop(vm.h, NOSTOP)
            vm.run(1)
            continue
        break
    vm.lib.vm_clear_trap(vm.h)
    vm.lib.vm_set_stop(vm.h, V.STOP_PC)
    if vm.reg("I7") != i7 or vm.reg("I6") != i6:
        raise V.VMError("block: stack not restored")
    return vm.rdf(OUT_FLOATS, 32), vm.rdf(OUT_FLOATS + 0x80, 32)
