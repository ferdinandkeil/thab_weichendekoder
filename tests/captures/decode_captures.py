#!/usr/bin/env python3
"""Independent decode of MS2 edge-list captures (TC-CAP-01, issue #68).

Independent evaluation tool, not a test and not imported by any test. It was
used to derive the table *CAP capture cases* in docs/test_cases.md; the tests
of TC-CAP-01 take their expected values only from that table, never from this
script. Placed here with the approval of Prof. Keil (2026-12-05) as a reading
of D-048: a tool for expected values that changes nothing in the design.

Reads only the edge lists (tests/captures/README.md format). Written from
docs/test_cases.md (area CAP, conventions "Independent decode", "Counting",
"Inside the record"; area DCC, TC-DCC-22; area MM, conventions "Decoding"
and "Pairs"), docs/protocols.md 2.1-2.6 and 3.1-3.4, and decisions D-012,
D-014, D-033 and D-045. It uses no code from hdl/, tools/ or tests/.

Each record is decoded twice, once per replay polarity of TC-CAP-01:
  captured: level 1 -> A, level 0 -> B, Z -> B
  inverted: level 1 -> B, level 0 -> A, Z -> A
(Z gives raw = 1 in both runs, i.e. it joins the level that gives raw = 1.)
Edge times are rounded to the nearest 0.5 us clock edge (CAP conventions);
equal consecutive levels are merged, so a segment is a stretch of constant
level between two edges.

DCC (as TC-DCC-22): half bits 52-64 us ("1"), 90-10000 us ("0"); a packet
starts after at least 10 sync bits and the start bit; bytes with separator
bits, end bit, XOR checksum. A started packet that breaks off is reported
as damaged.

MM (protocols.md 3.1, 3.4; D-045 items 1-4): a pulse starts when the track
leaves the rest level (the level held >= 300 us before pulse 1); pulses 1-17
have a period of 94-114 us and their shorter part 8-39 us (away part = short
pulse, back part = long pulse); pulse 18 is judged by its away part (8-39 us
short, 55-106 us long); no pulse may start within 300 us after the start of
pulse 18. Positions 1-4 trits (SS = 0, LL = 1, LS = open = 2), 5-9 binary.
Pair rule D-045 item 4 with a copy gap of 2000 us (s1 of the copy after s18
of the packet). A packet started (pulse 1 valid) that breaks off is
reported as damaged.

Inside the record: the record must go on >= 400 us after the last edge of
the packet (DCC: the edge ending the end bit; MM: the edge ending the away
part of pulse 18).

Usage: python3 tests/captures/decode_captures.py [-v] tests/captures/m14_*.csv
"""

import argparse
import os
import sys

CLK_NS = 500

# DCC (docs/protocols.md 2.1; RCN-210 5)
DCC_ONE_MIN, DCC_ONE_MAX = 52_000, 64_000
DCC_ZERO_MIN, DCC_ZERO_MAX = 90_000, 10_000_000
DCC_SYNC_MIN = 10

# MM (D-045 item 1)
MM_PERIOD_MIN, MM_PERIOD_MAX = 94_000, 114_000
MM_SHORT_MIN, MM_SHORT_MAX = 8_000, 39_000
MM_LONG18_MIN, MM_LONG18_MAX = 55_000, 106_000
MM_PAUSE = 300_000
MM_COPY_GAP = 2_000_000

INSIDE_NS = 400_000


def read_edges(path):
    rows = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or line.startswith("time_ns"):
                continue
            t, lv = line.split(",")
            rows.append((int(t), lv))
    return rows


def segments(rows, polarity):
    """Return (segs, end): segs = list of (start_ns, level 'A'/'B'), merged.

    A is the level that gives raw = 0 in the run (B positive as captured),
    B the level that gives raw = 1. Z joins B.
    """
    if polarity == "captured":
        m = {"1": "A", "0": "B", "Z": "B"}
    else:
        m = {"1": "B", "0": "A", "Z": "A"}
    end = rows[-1][0]
    segs = []
    for t, lv in rows[:-1]:
        t = int(round(t / CLK_NS)) * CLK_NS
        L = m[lv]
        if segs and segs[-1][1] == L:
            continue
        if segs and segs[-1][0] == t:  # edge collapsed by rounding
            segs.pop()
            if segs and segs[-1][1] == L:
                continue
        segs.append((t, L))
    return segs, end


def durations(segs, end):
    """List of (start, dur, level, closed); closed = ended by an edge."""
    out = []
    for i, (t, L) in enumerate(segs):
        if i + 1 < len(segs):
            out.append((t, segs[i + 1][0] - t, L, True))
        else:
            out.append((t, end - t, L, False))
    return out


# ---------------------------------------------------------------- DCC

def dcc_class(d, closed):
    if not closed:
        return "open"
    if DCC_ONE_MIN <= d <= DCC_ONE_MAX:
        return "1"
    if DCC_ZERO_MIN <= d <= DCC_ZERO_MAX:
        return "0"
    return "x"


def dcc_decode(segs_d, end):
    """Return (packets, damaged).

    packet: dict(t_start, t_last, bytes, sync, inside)
    damaged: dict(t_start, t_fault, reason, bits)
    """
    cls = [dcc_class(d, c) for (_, d, _, c) in segs_d]
    n = len(cls)
    packets, damaged = [], []
    ones = 0
    i = 0
    while i < n:
        c = cls[i]
        if c == "1":
            ones += 1
            i += 1
            continue
        if c == "0" and ones >= 2 * DCC_SYNC_MIN and i + 1 < n and cls[i + 1] == "0":
            sync = ones // 2
            t_start = segs_d[i][0]
            j = i + 2  # first half of bit 2
            bits = 1  # start bit decoded
            data = []
            ok = False
            reason = None

            def bit_at(k):
                if k + 1 >= n:
                    return None, "record ends"
                a, b = cls[k], cls[k + 1]
                if a == "open" or b == "open":
                    return None, "record ends"
                if a == "1" and b == "1":
                    return 1, None
                if a == "0" and b == "0":
                    return 0, None
                if a == "x" or b == "x":
                    return None, "half bit outside windows (%s/%s us)" % (
                        segs_d[k][1] / 1000, segs_d[k + 1][1] / 1000)
                return None, "mixed bit (%s/%s us)" % (
                    segs_d[k][1] / 1000, segs_d[k + 1][1] / 1000)

            while True:
                byte = 0
                for _ in range(8):
                    b, r = bit_at(j)
                    if b is None:
                        reason = r
                        break
                    byte = (byte << 1) | b
                    j += 2
                    bits += 1
                if reason:
                    break
                data.append(byte)
                b, r = bit_at(j)
                if b is None:
                    reason = r
                    break
                j += 2
                bits += 1
                if b == 1:
                    ok = True
                    break
            if ok:
                t_last = segs_d[j - 1][0] + segs_d[j - 1][1]
                x = 0
                for byte in data:
                    x ^= byte
                if len(data) < 3:
                    damaged.append(dict(t_start=t_start, t_fault=t_last,
                                        reason="packet shorter than 3 bytes",
                                        bits=bits, bytes=data))
                elif x != 0:
                    damaged.append(dict(t_start=t_start, t_fault=t_last,
                                        reason="checksum", bits=bits, bytes=data))
                else:
                    packets.append(dict(t_start=t_start, t_last=t_last,
                                        bytes=data, sync=sync,
                                        inside=end - t_last >= INSIDE_NS,
                                        endhalf=segs_d[j - 1][1]))
                ones = 2  # end bit counts as first sync bit
                i = j
                continue
            else:
                t_fault = segs_d[min(j + 1, n - 1)][0]
                damaged.append(dict(t_start=t_start, t_fault=t_fault,
                                    reason=reason, bits=bits, bytes=data))
                ones = 0
                i = j if reason != "record ends" else n
                continue
        ones = 0
        i += 1
    return packets, damaged


def dcc_describe(b):
    if b == [0, 0, 0]:
        return ("reset", None)
    if b[0] == 0xFF and len(b) == 3 and b[1] == 0 and b[2] == 0xFF:
        return ("idle", None)
    if len(b) == 3 and (b[0] & 0xC0) == 0x80 and (b[1] & 0x80):
        a = ((~b[1] >> 4) & 0x7) << 8 | (b[0] & 0x3F) << 2 | (b[1] >> 1) & 0x3
        d = (b[1] >> 3) & 1
        r = b[1] & 1
        return ("acc", (a, d, r))
    if 1 <= b[0] <= 127:
        return ("loco7", None)
    if 192 <= b[0] <= 231:
        return ("loco14", None)
    if (b[0] & 0xC0) == 0x80:
        return ("acc-other", None)
    return ("other", None)


def dcc_commands(packets):
    """Commands of DccReceiver with dcc_offset = 0 (D-012, D-033 item 1)."""
    cmds = []
    for p in packets:
        kind, v = dcc_describe(p["bytes"])
        if kind == "acc":
            a, d, r = v
            cmds.append(dict(t=p["t_start"], proto="DCC", turnout=(a - 4) % 2048,
                             position=r, activate=d, all_off=0,
                             inside=p["inside"]))
        elif kind == "reset":
            cmds.append(dict(t=p["t_start"], proto="DCC", turnout=0, position=0,
                             activate=0, all_off=1, inside=p["inside"]))
    return cmds


# ---------------------------------------------------------------- MM

def mm_decode(segs_d, end):
    """Return (packets, damaged).

    packet: dict(s1, s18, last, pulses 'S'/'L' x18, inside, rest)
    damaged: dict(s1, t_fault, reason, npulses)
    """
    n = len(segs_d)
    packets, damaged = [], []
    i = 0
    while i < n - 1:
        t0, d0, L0, c0 = segs_d[i]
        # rest: a closed segment >= 300 us; pulse 1 starts at its end
        if not (c0 and d0 >= MM_PAUSE):
            i += 1
            continue
        rest = L0
        k = i + 1
        pulses = []
        s = []
        reason = None
        started = False
        while True:
            if k >= n:
                reason = "record ends"
                break
            ts, da, La, ca = segs_d[k]  # away part
            if La == rest:
                reason = "internal"
                break
            pno = len(pulses) + 1
            if pno < 18:
                if k + 1 >= n or not ca:
                    reason = "record ends"
                    break
                tb, db, Lb, cb = segs_d[k + 1]  # back part
                if not cb:
                    # back part runs to record end
                    reason = "record ends"
                    break
                per = da + db
                if not (MM_PERIOD_MIN <= per <= MM_PERIOD_MAX):
                    reason = "pulse %d period %.1f us" % (pno, per / 1000)
                    break
                if MM_SHORT_MIN <= da <= MM_SHORT_MAX:
                    typ = "S"
                elif MM_SHORT_MIN <= db <= MM_SHORT_MAX:
                    typ = "L"
                else:
                    reason = "pulse %d parts %.1f/%.1f us" % (pno, da / 1000, db / 1000)
                    break
                pulses.append(typ)
                s.append(ts)
                started = True
                k += 2
            else:
                if not ca:
                    reason = "record ends"
                    break
                if MM_SHORT_MIN <= da <= MM_SHORT_MAX:
                    typ = "S"
                elif MM_LONG18_MIN <= da <= MM_LONG18_MAX:
                    typ = "L"
                else:
                    reason = "pulse 18 away part %.1f us" % (da / 1000)
                    break
                pulses.append(typ)
                s.append(ts)
                last = ts + da
                # back part: no pulse start within 300 us after s18
                if k + 1 < n:
                    tb, db, Lb, cb = segs_d[k + 1]
                    if cb and (tb + db) - ts < MM_PAUSE:
                        reason = "19th pulse %.1f us after s18" % (((tb + db) - ts) / 1000)
                        break
                    nxt = k + 1
                else:
                    nxt = k + 1
                break
        if reason is None:
            # coding
            pos = [pulses[2 * j] + pulses[2 * j + 1] for j in range(9)]
            bad = None
            trits = []
            for j in range(4):
                v = {"SS": 0, "LL": 1, "LS": 2}.get(pos[j])
                if v is None:
                    bad = "position %d %s" % (j + 1, pos[j])
                    break
                trits.append(v)
            bins = []
            if not bad:
                for j in range(4, 9):
                    v = {"SS": 0, "LL": 1}.get(pos[j])
                    if v is None:
                        bad = "position %d %s" % (j + 1, pos[j])
                        break
                    bins.append(v)
            if bad:
                damaged.append(dict(s1=s[0], t_fault=last, reason="framing: " + bad,
                                    npulses=18))
            else:
                packets.append(dict(s1=s[0], s18=s[17], last=last, pulses="".join(pulses),
                                    trits=trits, bins=bins,
                                    inside=end - last >= INSIDE_NS,
                                    rest_ns=d0, rest_level=rest))
            i = nxt
            continue
        if started and reason != "internal":
            damaged.append(dict(s1=s[0], t_fault=segs_d[min(k + 1, n - 1)][0],
                                reason=reason, npulses=len(pulses)))
            i = k
            continue
        i += 1
    return packets, damaged


def mm_value(p):
    v = sum(t * 3 ** j for j, t in enumerate(p["trits"]))
    return v


def mm_command_of(p):
    """Command fields per test_cases.md MM conventions (Decoding)."""
    v = mm_value(p)
    pos5, pos6, pos7, pos8, pos9 = p["bins"]
    if v == 80 or pos5 == 1:
        return None
    a = 80 if v == 0 else v
    if pos9 == 1:
        turnout = 4 * (a - 1) + pos7 + 2 * pos8
    else:
        turnout = 4 * (a - 1)
    return dict(proto="MM", turnout=turnout, position=pos6, activate=pos9, all_off=0)


def mm_pairs(packets):
    """Pair rule D-045 item 4. Returns (cmds, checksum_errors)."""
    cmds, errs = [], []
    prev = None  # last valid packet
    prev_used = True
    for p in packets:
        if prev is not None and not prev_used and p["s1"] - prev["s18"] <= MM_COPY_GAP:
            if p["pulses"] == prev["pulses"]:
                c = mm_command_of(p)
                if c is not None:
                    c = dict(c, t=p["s1"], inside=p["inside"] and prev["inside"],
                             p1=prev, p2=p)
                    cmds.append(c)
                else:
                    cmds.append(dict(t=p["s1"], none=True, p1=prev, p2=p,
                                     inside=p["inside"]))
                prev, prev_used = p, True
                continue
            errs.append(dict(t=p["s1"], prev=prev, p=p))
        prev, prev_used = p, False
    return cmds, errs


# ---------------------------------------------------------------- report

def fmt_cmd(c):
    if c.get("all_off"):
        return "%s all_off" % c["proto"]
    return "%s t%d(MS2 %d) %s %s" % (c["proto"], c["turnout"], c["turnout"] + 1,
                                    "green" if c["position"] else "red",
                                    "on" if c["activate"] else "off")


def group(cmds):
    """Group consecutive equal commands: list of [key, count, t_first, t_last, cut]."""
    out = []
    for c in cmds:
        if c.get("none"):
            key = "no-command packet pair"
        else:
            key = (c["proto"], c["turnout"], c["position"], c["activate"], c["all_off"])
        if out and out[-1][0] == key and c["t"] - out[-1][3] < 40_000_000:
            out[-1][1] += 1
            out[-1][3] = c["t"]
            out[-1][4] += 0 if c["inside"] else 1
        else:
            out.append([key, 1, c["t"], c["t"], 0 if c["inside"] else 1, c])
    return out


def key_str(key):
    if isinstance(key, str):
        return key
    proto, t, p, a, off = key
    if off:
        return "(%s, all_off)" % proto
    return "(%s, %d [MS2 %d], %d, %d, 0)" % (proto, t, t + 1, p, a)


def analyse(path, verbose):
    rows = read_edges(path)
    name = os.path.basename(path)
    res = {}
    for pol in ("captured", "inverted"):
        segs, end = segments(rows, pol)
        sd = durations(segs, end)
        dp, dd = dcc_decode(sd, end)
        mp, md = mm_decode(sd, end)
        dc = dcc_commands(dp)
        mc, me = mm_pairs(mp)
        minseg = min(d for (_, d, _, c) in sd if c) if sd else None
        res[pol] = dict(dp=dp, dd=dd, mp=mp, md=md, dc=dc, mc=mc, me=me, end=end,
                        minseg=minseg)
    print("=" * 78)
    print("%s   end %.3f ms   Z rows: %d" % (name, res["captured"]["end"] / 1e6,
                                             sum(1 for _, l in rows if l == "Z")))
    for pol in ("captured", "inverted"):
        r = res[pol]
        print("-- %s: min segment %.1f us" % (pol, r["minseg"] / 1000))
        kinds = {}
        for p in r["dp"]:
            k = dcc_describe(p["bytes"])[0]
            kinds[k] = kinds.get(k, 0) + 1
        nin = sum(1 for p in r["dp"] if p["inside"])
        print("   DCC packets: %d (inside %d) %s" % (len(r["dp"]), nin, kinds))
        if r["dp"]:
            print("   DCC sync bits %d-%d, end-bit 2nd half %.1f-%.1f us" % (
                min(p["sync"] for p in r["dp"]), max(p["sync"] for p in r["dp"]),
                min(p["endhalf"] for p in r["dp"]) / 1000,
                max(p["endhalf"] for p in r["dp"]) / 1000))
        for p in r["dp"]:
            if verbose or not p["inside"] or dcc_describe(p["bytes"])[0] != "acc":
                print("     %10.3f ms  %s  %s%s" % (
                    p["t_start"] / 1e6, " ".join("%02X" % b for b in p["bytes"]),
                    dcc_describe(p["bytes"])[0], "" if p["inside"] else "  CUT"))
        for d in r["dd"]:
            print("   DCC DAMAGED started packet at %.3f ms, fault %.3f ms: %s (%d bits)"
                  % (d["t_start"] / 1e6, d["t_fault"] / 1e6, d["reason"], d["bits"]))
        print("   DccReceiver commands:")
        for key, cnt, t0, t1, cut, _ in group(r["dc"]):
            print("     %10.3f ms  %s x %d%s" % (t0 / 1e6, key_str(key), cnt,
                                               "  (%d cut)" % cut if cut else ""))
        nin = sum(1 for p in r["mp"] if p["inside"])
        print("   MM packets: %d (inside %d)" % (len(r["mp"]), nin))
        if r["mp"]:
            print("   MM rest before s1: min %.1f us; rest level %s" % (
                min(p["rest_ns"] for p in r["mp"]) / 1000,
                sorted(set(p["rest_level"] for p in r["mp"]))))
        if verbose:
            for p in r["mp"]:
                print("     %10.3f ms  %s  v=%d bins=%s%s" % (
                    p["s1"] / 1e6, p["pulses"], mm_value(p), p["bins"],
                    "" if p["inside"] else "  CUT"))
        for d in r["md"]:
            print("   MM DAMAGED started packet at %.3f ms, fault %.3f ms: %s (%d pulses)"
                  % (d["s1"] / 1e6, d["t_fault"] / 1e6, d["reason"], d["npulses"]))
        for e in r["me"]:
            print("   MM CHECKSUM (different copies) at %.3f ms" % (e["t"] / 1e6))
        print("   MmReceiver commands:")
        for key, cnt, t0, t1, cut, c in group(r["mc"]):
            print("     %10.3f ms  %s x %d%s" % (t0 / 1e6, key_str(key), cnt,
                                               "  (%d cut)" % cut if cut else ""))
        # packets of each MM command group (for the cut rule)
        if r["mp"]:
            grp = []
            for p in r["mp"]:
                if grp and p["s1"] - grp[-1][-1]["s18"] <= MM_COPY_GAP:
                    grp[-1].append(p)
                else:
                    grp.append([p])
            print("   MM packet groups (s1 of first, packets, inside, same coding):")
            for g in grp:
                print("     %10.3f ms  %d packets, %d inside, %s, first rest %.1f us" % (
                    g[0]["s1"] / 1e6, len(g), sum(1 for p in g if p["inside"]),
                    "equal" if len(set(p["pulses"] for p in g)) == 1 else "DIFFERENT",
                    g[0]["rest_ns"] / 1000))
    # polarity comparison
    a, b = res["captured"], res["inverted"]
    same = ([fmt_cmd(c) for c in a["dc"]] == [fmt_cmd(c) for c in b["dc"]] and
            [fmt_cmd(c) for c in a["mc"] if not c.get("none")] ==
            [fmt_cmd(c) for c in b["mc"] if not c.get("none")] and
            len(a["dp"]) == len(b["dp"]) and len(a["dd"]) == len(b["dd"]) and
            len(a["md"]) == len(b["md"]))
    print("-- both polarities give the same result: %s" % same)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-v", action="store_true")
    ap.add_argument("files", nargs="+")
    args = ap.parse_args()
    for f in args.files:
        analyse(f, args.v)


if __name__ == "__main__":
    main()
