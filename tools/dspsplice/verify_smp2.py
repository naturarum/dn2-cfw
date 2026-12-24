# SPDX-License-Identifier: GPL-2.0-or-later
"""SMP1 step 2: check SM1B's sample link (src/smp/smp_link.c: sample data from the ColdFire into the pool through the
SPI frame's tail) in sharcvm, the harness playing the ColdFire. The 13-note chord of verify_sfp1.py plays throughout.

  code      code2's bytes up to DW01's end of it and every other DW01 block unchanged (the image against SFGC's);
  identity  no link frame, no SAMPLE slot: every output sample bit for bit SFGC's, every memory word outside our
            ranges and the reply's 16 answer bytes equal;
  load      a reset, then a pool of two test samples sent one frame a block, the directory last: the pool in the
            DSP's memory word for word the pool sent, nothing else in the pool's region changed; the answer in both
            reply pages (sequence, frames, sum) as computed here; frames taken = frames sent;
  faults    a frame with a wrong check word, a repeated sequence, a word index past the pool and a count of 13: not
            taken, taken once, refused, refused; no pool word changed by them;
  mixed     compressor tails (comp-link's magic) on the even blocks and link frames on the odd ones, against the same
            run with compressor tails only: the main output bit for bit the same (the compressor keeps its values
            through a link frame), the compressor's reader took every one of its tails, the link every one of its own;
  play      after the load a SAMPLE slot is triggered: its buffer bit for bit the float32 model reading the loaded pool;
  reset     a reset while it plays: the voice stops, the next trigger is refused;
  cost      instructions a block in our code with a link frame.
usage: verify_smp2.py [SM1B]
"""
import argparse
import json
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
import verify_smp1 as S  # noqa: E402

P = S.P
REF = "SFGC"
LK_MAGIC, LK_REPLY, LK_MAX, CMP_MAGIC = 0xD5A1, 0xD5A2, 12, 0xC3B1
TAIL = 0xa80
REPLY = (0x2c49d0 + 0xa9c, 0x2c59d0 + 0xa9c)
LINK_AT = S.SLOT_AT + 16 + 24 * 16          # SmpSlot.link: seq, frames, sum, refused, t[15]
CT_STATE = 0x2e2400                         # CmpTail: have, seq, accepted, same, none, calls


def tail(words, check=True):
    """30 16-bit words (29 given) -> the frame's 60 tail bytes"""
    w = list(words) + [0] * (29 - len(words))
    c = (~sum(w)) & 0xffff
    return struct.pack("<30H", *w, c if check else (c ^ 0x0101))


def link_frame(seq, idx, longs, check=True, n=None, read=0):
    """SMP2 (SM2A): idx may be wider than 16 bits (its high part in word 28); read: a read frame of that many words"""
    data = []
    for x in longs:
        data += [x & 0xffff, x >> 16]
    data += [0] * (24 - len(data))
    cnt = (read | 0x8000) if read else (len(longs) if n is None else n)
    return tail([LK_MAGIC, seq & 0xffff, idx & 0xffff, cnt] + data + [idx >> 16], check)


def reset_frame(seq):
    return tail([LK_MAGIC, seq & 0xffff, 0, 0, 1])


def cmp_frame(seq, values=None):
    return tail([CMP_MAGIC, seq & 0xffff] + list(values or [64 << 8] * 27))


def pool_frames(pool, seq0):
    """the pool as link frames: a reset, the data from the directory's end on, the directory last. -> (frames, sum)"""
    longs = list(struct.unpack(f"<{len(pool) // 4}I", pool + b"\0" * (-len(pool) % 4)))
    nd = 2 + 3 * S.SMP_MAX
    seq = seq0
    out = [reset_frame(seq)]
    total = 0
    order = list(range(nd, len(longs), LK_MAX)) + list(range(0, nd, LK_MAX))
    for i in order:
        hi = min(i + LK_MAX, nd if i < nd else len(longs))
        seq += 1
        out.append(link_frame(seq, i, longs[i:hi]))
        total = (total + i + sum(longs[i:hi])) & 0xffffffff
    return out, total, seq


def set_tail(d, t):
    d.frame[TAIL:TAIL + 60] = t


def link_state(vm):
    seq, frames, sm, refused = struct.unpack("<4I", vm.read(LINK_AT, 16))
    return dict(seq=seq, frames=frames, sum=sm, refused=refused)


def replies(vm):
    return [struct.unpack("<4I", vm.read(a, 16)) for a in REPLY]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name", nargs="?", default="SM1B")
    a = ap.parse_args()
    big = a.name in S.BIG
    if big:
        S.POOL = 0x84000000
    span = (0x9D000000 - S.POOL) >> 2 if big else S.POOL_BYTES >> 2      # the link's reach, in words
    res = {"name": a.name, "ref": REF, "pool": hex(S.POOL)}
    pool = S.pool_bytes(S.test_samples())
    frames, want_sum, last_seq = pool_frames(pool, 1)
    zero_tail = bytes(60)

    # code: DW01's blocks unchanged
    d, info = S.make(a.name)
    r, rinfo = S.make(REF)
    sym = {k: int(v, 16) for k, v in info["symbols"].items()}
    same = {}
    for row in rinfo["layout_check"]["rows"]:
        if "(sw_code)" in row["what"] or "(data)" in row["what"]:
            lo, hi = (int(x, 16) for x in row["core"].split("-"))
            same[row["what"]] = d.vm.read(lo, hi - lo) == r.vm.read(lo, hi - lo) if "t38_data" not in row["what"] else \
                d.vm.read(lo, hi - lo) == r.vm.read(lo, hi - lo)
    res["code"] = same
    print("code:", same, flush=True)

    # identity
    nb = 60
    do, _ = P.run(d, nb)
    ro, _ = P.run(r, nb)
    out_eq = all(S.bits(x[0]) == S.bits(y[0]) and S.bits(x[1]) == S.bits(y[1]) for x, y in zip(do, ro))
    sp = d.vm._dm(d.vm.reg("I7"))
    skip = (P.ours(info) + [P.STACK, (sp - 0x20000, sp), (0x2c49d0, 0x2c49d4), (0x2c59d0, 0x2c59d4)] + P.ours(rinfo)
            + [(x, x + 16) for x in REPLY])
    md = P.mem_diff(d.vm, r.vm, skip)
    res["identity"] = dict(outputs_bit_exact=out_eq, mem_words_differ=len(md), mem_first=[hex(x) for x in md[:8]],
                           link=link_state(d.vm), reply=[list(x) for x in replies(d.vm)])
    print("identity:", res["identity"], flush=True)
    del r

    # load: one frame a block
    before = d.vm.read(S.POOL, S.POOL_BYTES)
    cost = []
    mark = {}
    for t in frames:
        set_tail(d, t)
        S.block_probed(d, [(sym["smph_entry"], lambda: mark.update(a=d.vm.icount)),
                           (sym["smp_resume"], lambda: mark.update(b=d.vm.icount))])
        cost.append(mark["b"] - mark["a"])
    set_tail(d, zero_tail)
    got = d.vm.read(S.POOL, S.POOL_BYTES)
    want = pool + before[len(pool):]
    st = link_state(d.vm)
    rep = replies(d.vm)
    want_rep = (LK_REPLY | (last_seq << 16), len(frames) - 1, want_sum, 0)
    res["load"] = dict(frames_sent=len(frames) - 1, pool_bytes=len(pool), pool_equal=got == want,
                       first_diff=next((i for i in range(len(got)) if got[i] != want[i]), None), link=st,
                       reply=[list(x) for x in rep], reply_ok=all(x == want_rep for x in rep), want_sum=want_sum,
                       cost_mean=sum(cost) / len(cost), cost_worst=max(cost))
    print("load:", res["load"], flush=True)

    # faults
    snap = d.vm.read(S.POOL, S.POOL_BYTES)
    seq = last_seq
    log = {}
    set_tail(d, link_frame(seq + 1, 100, [0xdeadbeef] * 4, check=False))
    P.run(d, 1)
    log["bad_check"] = link_state(d.vm)
    set_tail(d, link_frame(seq, 100, [0xdeadbeef] * 4))                    # the sequence already taken
    P.run(d, 2)
    log["repeat"] = link_state(d.vm)
    set_tail(d, link_frame(seq + 1, span - 2, [0xdeadbeef] * 4))
    P.run(d, 1)
    log["past_pool"] = link_state(d.vm)
    set_tail(d, link_frame(seq + 2, 100, [0xdeadbeef] * 12, n=13))
    P.run(d, 1)
    log["count_13"] = link_state(d.vm)
    set_tail(d, zero_tail)
    after = d.vm.read(S.POOL, 0x40000) if big else d.vm.read(S.POOL - 64, S.POOL_BYTES + 128)
    res["faults"] = dict(log=log, pool_unchanged=d.vm.read(S.POOL, S.POOL_BYTES) == snap)
    f_ok = (log["bad_check"]["frames"] == st["frames"] and log["bad_check"]["seq"] == last_seq
            and log["repeat"] == log["bad_check"] and log["past_pool"]["refused"] == 1
            and log["past_pool"]["frames"] == st["frames"] and log["count_13"]["refused"] == 2
            and res["faults"]["pool_unchanged"] and b"\xef\xbe\xad\xde" not in after)
    res["faults"]["ok"] = f_ok
    print("faults:", res["faults"], flush=True)

    # play the loaded pool
    v = 13
    m = S.Model(pool)
    bad = 0
    peak = 0.0
    taps = {}
    for b in range(90):
        S.set_voice(d.frame, v, note=60, sel=0, trig=b == 0)
        S.block_probed(d, [(sym["smp_resume"], lambda: taps.update(x=d.vm.rdf(S.BUF0 + 0x80 * v, 32)))])
        if b == 0:
            m.start(0, 60.0)
        w = m.render()
        bad += S.bits(taps["x"]) != S.bits(w)
        peak = max(peak, max(abs(x) for x in taps["x"]))
    res["play"] = dict(tap_mismatches=bad, tap_peak=peak, notes=d.vm.rd32(S.SLOT_AT + 4))
    print("play:", res["play"], flush=True)

    # reset while it plays
    S.set_voice(d.frame, v, note=60, sel=0, trig=True)
    P.run(d, 1)
    S.set_voice(d.frame, v, note=60, sel=0, trig=False)
    P.run(d, 3)
    on_before = d.vm.rd32(S.SLOT_AT + 16 + 24 * v)
    set_tail(d, reset_frame(last_seq + 10))
    P.run(d, 1)
    set_tail(d, zero_tail)
    on_after = d.vm.rd32(S.SLOT_AT + 16 + 24 * v)
    refused0 = d.vm.rd32(S.SLOT_AT + 8)
    S.set_voice(d.frame, v, note=60, sel=0, trig=True)
    P.run(d, 1)
    S.set_voice(d.frame, v, note=60, sel=0, trig=False)
    res["reset"] = dict(on_before=on_before, on_after=on_after, magic_after=d.vm.rd32(S.POOL),
                        refused_after_trigger=d.vm.rd32(S.SLOT_AT + 8) - refused0, link=link_state(d.vm),
                        on_after_trigger=d.vm.rd32(S.SLOT_AT + 16 + 24 * v))
    print("reset:", res["reset"], flush=True)

    # SMP2: far writes and read frames. An area near the range's top: written through the link, then read back by a
    # read frame (the sum takes what the memory holds: one word is changed behind the DSP's back first)
    far_ok = True
    if big:
        far = 0x9D000000 - 0x4000
        S.map_big(d.vm, [far])
        idx = (far - S.POOL) >> 2
        words = [(0x9E3779B1 * (i + 1)) & 0xffffffff for i in range(12)]
        st0 = link_state(d.vm)
        sq = st0["seq"] + 1
        set_tail(d, link_frame(sq, idx + 5, words))
        P.run(d, 1)
        st1 = link_state(d.vm)
        wrote = list(struct.unpack("<12I", d.vm.read(far + 20, 48))) == words
        set_tail(d, link_frame(sq + 1, idx + 5, [], read=12))
        P.run(d, 1)
        st2 = link_state(d.vm)
        d.vm.wr32(far + 20 + 4 * 7, words[7] ^ 0x00010000)
        set_tail(d, link_frame(sq + 2, idx + 5, [], read=12))
        P.run(d, 1)
        st3 = link_state(d.vm)
        set_tail(d, zero_tail)
        add = (idx + 5 + sum(words)) & 0xffffffff
        res["far"] = dict(at=hex(far + 20), wrote=wrote, sums=[st0["sum"], st1["sum"], st2["sum"], st3["sum"]],
                          frames=[st0["frames"], st1["frames"], st2["frames"], st3["frames"]],
                          refused=st3["refused"] - st0["refused"],
                          memory_after_reads_as_changed=list(struct.unpack("<12I", d.vm.read(far + 20, 48))) == [
                              w ^ (0x00010000 if i == 7 else 0) for i, w in enumerate(words)])
        far_ok = (wrote and (st1["sum"] - st0["sum"]) & 0xffffffff == add and (st2["sum"] - st1["sum"]) & 0xffffffff == add
                  and (st3["sum"] - st2["sum"]) & 0xffffffff == (add - words[7] + (words[7] ^ 0x00010000)) & 0xffffffff
                  and st3["frames"] == st0["frames"] + 3 and res["far"]["refused"] == 0
                  and res["far"]["memory_after_reads_as_changed"])
        res["far"]["ok"] = far_ok
        print("far:", res["far"], flush=True)
    del d

    # mixed: compressor tails alone against compressor tails and link frames in turn
    da, _ = S.make(a.name)
    db, _ = S.make(a.name)
    oa, ob = [], []
    nmix = 2 * len(frames)
    for b in range(nmix):
        ct = cmp_frame(1 + b // 2)
        set_tail(da, ct)
        set_tail(db, ct if b % 2 == 0 else frames[b // 2])
        oa += P.run(da, 1)[0]
        ob += P.run(db, 1)[0]
    mix_eq = all(S.bits(x[0]) == S.bits(y[0]) and S.bits(x[1]) == S.bits(y[1]) for x, y in zip(oa, ob))
    cta = struct.unpack("<6I", da.vm.read(CT_STATE, 24))
    ctb = struct.unpack("<6I", db.vm.read(CT_STATE, 24))
    res["mixed"] = dict(blocks=nmix, outputs_bit_exact=mix_eq, cmp_tail_alone=dict(zip(("have", "seq", "accepted", "same", "none", "calls"), cta)),
                        cmp_tail_mixed=dict(zip(("have", "seq", "accepted", "same", "none", "calls"), ctb)),
                        link=link_state(db.vm), pool_equal=db.vm.read(S.POOL, len(pool)) == pool)
    print("mixed:", res["mixed"], flush=True)

    ok = (all(same.values()) and out_eq and not md and res["identity"]["link"]["frames"] == 0
          and res["load"]["pool_equal"] and res["load"]["reply_ok"] and st["frames"] == len(frames) - 1
          and st["sum"] == want_sum and st["refused"] == 0 and f_ok
          and res["play"]["tap_mismatches"] == 0 and res["play"]["tap_peak"] > 0.3
          and on_before == 1 and on_after == 0 and res["reset"]["magic_after"] == 0
          and (res["reset"]["on_after_trigger"] == 0 if big else res["reset"]["refused_after_trigger"] == 1) and far_ok
          and mix_eq and ctb[2] == cta[2] and res["mixed"]["link"]["frames"] == len(frames) - 1
          and res["mixed"]["pool_equal"])
    res["verdict"] = "PASS" if ok else "FAIL"
    print(res["verdict"])
    (ROOT / f"out/{a.name}/verify-smp2.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
