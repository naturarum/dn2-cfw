/* SPDX-License-Identifier: GPL-2.0-or-later */
/* mrb2_note.c - a test build's list of the illegal-opcode alarms that were held back (mrb2_mask_probe.s; 28 Dec 2026, notes/MR04-new-mrb.md
 * section 15). The log, words from 0x2e5d50: 0 blocks with an alarm in the reverb, 1 the last, 2 the first; 5, 6, 7 the same for its twin;
 * 16 to 31 eight places with how often each (bit 31: in the twin). The last one also goes into the reply (+8). */
#include <stdint.h>

#define LOG_AT 0x2e5d50u

void mrb2_note(uint32_t at, int who);
void mrb2_note(uint32_t at, int who)
{
    volatile uint32_t *q = (volatile uint32_t *)LOG_AT;
    int i;
    if (who != 0) q = q + 5;
    if (*q == 0u) *(q + 2) = at;
    *q = *q + 1u;
    *(q + 1) = at;
    *(volatile uint32_t *)0x2c49d8u = at;
    *(volatile uint32_t *)0x2c59d8u = at;
    if (who != 0) at = at | 0x80000000u;
    q = (volatile uint32_t *)(LOG_AT + 64u);
    for (i = 0; i < 8; i++) {
        if (*q == 0u) *q = at;
        if (*q == at) {
            *(q + 1) = *(q + 1) + 1u;
            return;
        }
        q = q + 2;
    }
}
