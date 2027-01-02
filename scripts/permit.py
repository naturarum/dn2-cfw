# SPDX-License-Identifier: GPL-2.0-or-later
"""REMOTE CONTROL in the rig of sme_rig.py: remote-dn2's rm_remote, a word with the address of the function multitone-dn2 asks (elekloader's
examples/multitone-dn2/allow.h), is pointed at a few instructions that answer .on. Without remote-dn2 in the build there is no such word, and .there is
False. The function itself (.real) runs in remote_unit.py."""
import struct

AT, ON = 0x47ecf000, 0x47ecf100
CODE = bytes.fromhex('2039%08x' '4e75' % ON)                     # move.l ON,d0; rts


class Permit:
    def __init__(self, cf):
        self.uc, self.there = cf.uc, 'rm_remote' in cf.mp
        if self.there:
            self.real = cf.rd32(cf.mp['rm_remote'])
            self.uc.mem_write(AT, CODE)
            self.uc.mem_write(cf.mp['rm_remote'], struct.pack('>I', AT))
            self.on = 1

    @property
    def on(self):
        return struct.unpack('>I', self.uc.mem_read(ON, 4))[0] if self.there else 1

    @on.setter
    def on(self, n):
        if self.there:
            self.uc.mem_write(ON, struct.pack('>I', n))
