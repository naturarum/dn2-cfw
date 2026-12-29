/* SPDX-License-Identifier: GPL-2.0-or-later */
/* cycles.h - a cycle model on top of the interpreter (cycles.py puts it into a copy of sharcvm.c; 28 Dec 2026).
 *
 * One cycle an instruction plus the waits of the SHARC+ Core Programming Reference (rev. 1.5): tables 4-4 (branches with the
 * predictor, 2 x 128 entries, 2-bit counters) and 4-35 to 4-43 (data hazards, address registers, loop ends), and chapter 8 (three caches
 * of 16 KB, two ways, 64-byte lines, as Elektron's start-up sets them). What a miss costs is documented nowhere: misses are counted,
 * not charged. Against the unit (DW7T, 22 Dec): 60.6 % for sixteen SAMPLER voices with FOLD where it read 60.1 %, 52.8 % for the same
 * tracks silent where it read 49 to 50 %. Not modelled: DMA on the same memory block, interrupts, the tasks outside the block handler. */
enum { S_FP = 0, S_DAG, S_I6, S_BRANCH, S_LOOP, S_BANK, S_N };
enum { E_IMISS = 0, E_ISEQ, E_DRMISS, E_DRSEQ, E_DWMISS, E_DWSEQ, E_L2RMISS, E_L2RSEQ, E_L2WMISS, E_L2WSEQ, E_WB, E_CC, E_UNCACHED, E_EXTACC, E_N };
#define LO1 0x120000u
#define HI1 0x1d0000u
#define LO2 0xb80000u
#define HI2 0xc00000u
#define NPC ((HI1 - LO1) + (HI2 - LO2))
typedef struct { uint32_t tag[128][2]; uint8_t v[128][2], d[128][2], lru[128]; } cache_t;
typedef struct { uint32_t pc[128][2], tgt[128][2]; uint8_t v[128][2], ctr[128][2], lru[128]; } btb_t;
static int cy_on; static uint64_t cy_now, cy_ins; static uint64_t cy_rdyI[16], cy_rdyM[16], cy_rdyL[16];
static int cy_fpd[2][4], cy_nfp[2];  /* results of floating or multiplier computes of the last two instructions */
static cache_t cy_ic, cy_dm, cy_pm; static btb_t cy_btb; static uint32_t cy_lastline, cy_lasti, cy_lastd[2];
static struct { uint32_t b, n; uint8_t w, bus; } cy_acc[8]; static int cy_nacc, cy_bus;
static uint32_t (*cy_cnt)[1 + S_N + E_N];
static struct { uint32_t start_ins; int fast; } cy_loop[16];
static inline int cy_idx(uint32_t pc) { return pc >= LO1 && pc < HI1 ? (int)(pc - LO1) : pc >= LO2 && pc < HI2 ? (int)(pc - LO2 + (HI1 - LO1)) : 0; }
static inline void cy_note(uint32_t b, uint32_t n, int w) { if (cy_on && cy_nacc < 8) { cy_acc[cy_nacc].b = b; cy_acc[cy_nacc].n = n; cy_acc[cy_nacc].w = (uint8_t)w; cy_acc[cy_nacc].bus = (uint8_t)cy_bus; cy_nacc++; } }
static int cy_look(cache_t *c, uint32_t line, int w, int fill, int *wb) {
    uint32_t s = line & 127; for (int k = 0; k < 2; k++) if (c->v[s][k] && c->tag[s][k] == line) { c->lru[s] = (uint8_t)!k; if (w) c->d[s][k] = 1; return 1; }
    if (fill) { int k = !c->v[s][0] ? 0 : !c->v[s][1] ? 1 : c->lru[s]; *wb = c->v[s][k] && c->d[s][k]; c->v[s][k] = 1; c->tag[s][k] = line; c->d[s][k] = (uint8_t)w; c->lru[s] = (uint8_t)!k; }
    return 0; }
static inline int is_fpish(int op) { return is_alu_float(op) || is_mul(op); }
static void cy_step(vm_t *vm, const insn_t *in, uint32_t pc, int taken, int delayed, uint32_t target, int loopend_done, int loop_fast) {
    uint32_t *c = cy_cnt[cy_idx(pc)]; uint64_t t = cy_now; int k, wb = 0;
    c[0]++; cy_ins++;
    /* fetch */
    if (pc >= 0xb80000u) { uint32_t b = pc < 0xc00000u ? 0x20000000u + (pc - 0xb80000u) * 2 : pc * 2, line = b >> 6;
        if (line != cy_lastline) { if (!cy_look(&cy_ic, line, 0, 1, &wb)) { c[1 + S_N + (line == cy_lasti + 1 ? E_ISEQ : E_IMISS)]++; cy_lasti = line; } cy_lastline = line; } }
    else cy_lastline = 0;
    /* address registers in use */
    uint64_t rdy = t;
#define NEED(r) do { if ((r) > rdy) rdy = (r); } while (0)
    for (k = 0; k < 2; k++) if (in->mem[k].kind && in->mem[k].mode != AM_ABS) { NEED(cy_rdyI[in->mem[k].ireg]); if (in->mem[k].mreg != 0xff) NEED(cy_rdyM[in->mem[k].mreg]); }
    if (in->kind == K_MODIFY) { NEED(cy_rdyI[in->b & 15]); if (!(in->flags & IF_IMM)) NEED(cy_rdyM[in->c & 15]); }
    if (in->kind == K_JUMP && in->a == JT_IND) { NEED(cy_rdyI[in->b & 15]); NEED(cy_rdyM[in->c & 15]); }
    if (in->kind == K_UREG_MOVE && in->b >= 0x16 && in->b <= 0x17) NEED(cy_rdyI[in->b & 15]);
    if (rdy > t) { int i6 = 0; for (k = 0; k < 2; k++) if (in->mem[k].kind && in->mem[k].mode != AM_ABS && in->mem[k].ireg == 6) i6 = 1; if (in->kind == K_UREG_MOVE && in->b == 0x16) i6 = 1;
        c[1 + (i6 ? S_I6 : S_DAG)] += (uint32_t)(rdy - t); t = rdy; }
    /* computes that wait for a floating or multiplier result */
    int st = 0; int fpd[4], nfp = 0;
    for (k = 0; k < in->ncomp && k < 3; k++) { const cslot_t *s = &in->cs[k]; int op = s->op; if (!op) continue; int hx = 0, hy = 0, hx2 = 0, hy2 = 0;
        for (int j = 0; j < cy_nfp[0]; j++) { if (cy_fpd[0][j] == s->x) hx = 1; if (cy_fpd[0][j] == s->y) hy = 1; }
        for (int j = 0; j < cy_nfp[1]; j++) { if (cy_fpd[1][j] == s->x) hx2 = 1; if (cy_fpd[1][j] == s->y) hy2 = 1; }
        if (is_mul(op)) { if (hx && hy && s->x != s->y) { if (st < 2) st = 2; } else if (hx || hy) { if (st < 1) st = 1; } else if (hx2 && hy2 && s->x != s->y) { if (st < 1) st = 1; } }
        else if (is_alu_float(op)) { if (hx || hy) { if (st < 1) st = 1; } }
        else if (hx || hy) { /* fixed ALU, shifter: a float ALU result waits, a product does not */ }
        if (is_fpish(op) && nfp < 4) { fpd[nfp++] = s->d; if ((in->ckind == CK_DUAL || in->ckind == CK_MULDUAL) && nfp < 4) { } } }
    if (st) { c[1 + S_FP] += (uint32_t)st; t += (uint64_t)st; cy_nfp[1] = 0; }
    else { for (int j = 0; j < cy_nfp[0]; j++) cy_fpd[1][j] = cy_fpd[0][j]; cy_nfp[1] = cy_nfp[0]; }
    for (int j = 0; j < nfp; j++) cy_fpd[0][j] = fpd[j]; cy_nfp[0] = nfp;
    t += 1;
    /* memory */
    int blk[2] = {-1, -1};
    for (k = 0; k < cy_nacc; k++) { uint32_t b = cy_acc[k].b; int w = cy_acc[k].w, bus = cy_acc[k].bus;
        if (b < 0x400000u) { if (b >= 0x240000u) { int bl = (int)(b >> 17); if (blk[bus] < 0) blk[bus] = bl; } continue; }
        if (b >= 0x30000000u && b < 0x40000000u) continue;
        c[1 + S_N + E_EXTACC]++;
        if (b >= 0x200fa000u && b < 0x20100000u) { c[1 + S_N + E_UNCACHED]++; continue; }
        for (uint32_t line = b >> 6; line <= (b + cy_acc[k].n - 1) >> 6; line++) { cache_t *own = bus ? &cy_pm : &cy_dm, *oth = bus ? &cy_dm : &cy_pm; wb = 0;
            if (cy_look(own, line, w, 0, &wb)) continue;
            if (cy_look(oth, line, w, 0, &wb)) { c[1 + S_N + E_CC]++; continue; }
            cy_look(own, line, w, 1, &wb); if (wb) c[1 + S_N + E_WB]++;
            int seq = line == cy_lastd[0] + 1 || line == cy_lastd[1] + 1; cy_lastd[1] = cy_lastd[0]; cy_lastd[0] = line;
            c[1 + S_N + (b < 0x30000000u ? E_L2RMISS : E_DRMISS) + (w ? 2 : 0) + seq]++; } }
    if (blk[0] >= 0 && blk[0] == blk[1]) { c[1 + S_BANK]++; t++; }
    /* address registers written: from memory or a data register 4 cycles until use; an immediate none */
    for (k = 0; k < 2; k++) if (in->mem[k].kind && !in->mem[k].write) { int u = in->mem[k].ureg; if (u >= 0x10 && u < 0x20) cy_rdyI[u & 15] = t + 4; else if (u >= 0x20 && u < 0x30) cy_rdyM[u & 15] = t + 4; }
    if (in->kind == K_UREG_MOVE) { int u = in->a; if (u >= 0x10 && u < 0x20) cy_rdyI[u & 15] = t + 4; else if (u >= 0x20 && u < 0x30) cy_rdyM[u & 15] = t + 4; }
    if (in->kind == K_RFRAME) { cy_rdyI[6] = t + 6; cy_rdyI[7] = t + 6; }
    if (in->kind == K_JUMP && (in->flags & IF_CJUMP)) cy_rdyI[6] = t + 6;
    /* change of flow */
    if (in->kind == K_JUMP || in->kind == K_RETURN) { int cond = in->cond != 31, dis = (int)(vm->core_mmr[0x1400] & 1); uint32_t s = pc & 127; int way = -1; int cost = 0;
        if (!dis) for (k = 0; k < 2; k++) if (cy_btb.v[s][k] && cy_btb.pc[s][k] == pc) way = k;
        int pred = way >= 0 && (!cond || cy_btb.ctr[s][way] >= 2), tok = way >= 0 && (in->kind == K_RETURN || cy_btb.tgt[s][way] == target);
        if (taken) cost = pred && tok ? 2 : pred && !tok ? 6 : cond ? 11 : 6; else cost = pred ? 11 : 0;
        if (taken && delayed) cost -= 2;
        if (cost > 0) { c[1 + S_BRANCH] += (uint32_t)cost; t += (uint64_t)cost; }
        if (!dis && (taken || way >= 0)) { if (way < 0) { way = !cy_btb.v[s][0] ? 0 : !cy_btb.v[s][1] ? 1 : cy_btb.lru[s]; cy_btb.v[s][way] = 1; cy_btb.pc[s][way] = pc; cy_btb.ctr[s][way] = 1; }
            if (taken) { cy_btb.tgt[s][way] = target; if (cy_btb.ctr[s][way] < 3) cy_btb.ctr[s][way]++; } else if (cy_btb.ctr[s][way]) cy_btb.ctr[s][way]--; cy_btb.lru[s] = (uint8_t)!way; } }
    if (loopend_done && !loop_fast) { c[1 + S_LOOP] += 11; t += 11; }
    cy_now = t; cy_nacc = 0; }
