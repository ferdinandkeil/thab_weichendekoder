# SPDX-License-Identifier: Apache-2.0
"""Tests for the capture converter ``tools/capture_to_edges.py`` (issue #25).

Test cases: TC-CONV-01 to TC-CONV-10 (docs/test_cases.md). TC-CONV-06 uses
the reference export in tests/fixtures/reference_export/ (D-029).

The synthetic .bin files are built here directly from the layout in the
Rigol MHO98 User Guide, section 23.2.4, tables 23.1–23.4, independently of
the converter. Expected edge times are worked out by hand in the comments,
or (TC-CONV-05) by ``reference_edges`` below, a plain sample-by-sample
implementation of the rules in tests/captures/README.md.
"""

import importlib.util
import math
import struct
from pathlib import Path

import numpy as np
import pytest

TOOL = Path(__file__).resolve().parents[2] / "tools" / "capture_to_edges.py"
_spec = importlib.util.spec_from_file_location("capture_to_edges", TOOL)
conv = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(conv)


def waveform_block(samples, *, name=b"CH1", x_increment=1e-7, x_origin=0.0,
                   wtype=1, n_buffers=1, y_units=1, data_header_size=16,
                   buffer_type=1, bytes_per_point=4):
    """One waveform (header, data header, data) per [MHO98] tables 23.3 and 23.4."""
    data = np.asarray(samples, dtype="<f4").tobytes()
    n = len(samples)
    # Table 23.3: header size, type, buffers, points, count, x display range,
    # x display origin, x increment, x origin, x units, y units, date, time,
    # model, channel name = 128 bytes documented; table 23.1 gives 140 bytes.
    fields = struct.pack(
        "<IIIIIfdddII16s16s24s16s",
        140, wtype, n_buffers, n, 0, n * x_increment, x_origin, x_increment, x_origin,
        2, y_units, b"2026-12-02", b"10:00:00", b"MHO98:SERIAL0001", name,
    )
    header = fields + b"\0" * (140 - len(fields))
    # Table 23.4: header size, buffer type, bytes per point, buffer size
    data_header = struct.pack("<IHHQ", data_header_size, buffer_type, bytes_per_point, 4 * n)
    return header + data_header + b"\0" * (data_header_size - 16 if data_header_size > 16 else 0) + data


def make_bin(*blocks, cookie=b"RG", size_delta=0, trailing=b""):
    """A .bin file per [MHO98] table 23.1/23.2 (little-endian)."""
    body = b"".join(blocks) + trailing
    total = 16 + len(body)
    return struct.pack("<2s2sQI", cookie, b"01", total + size_delta, len(blocks)) + body


def write(tmp_path, content, name="cap.bin"):
    path = tmp_path / name
    path.write_bytes(content)
    return path


def edges_of(samples, h=3.0, block=conv.DEFAULT_BLOCK):
    return conv.find_edges(np.asarray(samples, "f4"), 1e-7, h, block=block)


# --------------------------------------------------------------------------
# TC-CONV-01, TC-CONV-02: reading
# --------------------------------------------------------------------------


def test_tc_conv_01_read_bin(tmp_path):
    """TC-CONV-01: header fields and samples as built from the layout."""
    path = write(tmp_path, make_bin(
        waveform_block([-10, -1, 0.5, 3, 12], x_increment=1e-7, x_origin=-2e-7)))
    wf = conv.read_bin(path)["CH1"]
    assert wf.x_increment_s == pytest.approx(1e-7)
    assert wf.x_origin_s == pytest.approx(-2e-7)
    assert list(np.asarray(wf.samples)) == [-10.0, -1.0, 0.5, 3.0, 12.0]
    assert wf.model == "MHO98"  # serial number not kept


def test_tc_conv_01_two_channels(tmp_path):
    """TC-CONV-01: two waveforms stored one after the other (table 23.1)."""
    path = write(tmp_path, make_bin(waveform_block([1, 2]), waveform_block([3, 4], name=b"CH2")))
    wfs = conv.read_bin(path)
    assert list(np.asarray(wfs["CH1"].samples)) == [1.0, 2.0]
    assert list(np.asarray(wfs["CH2"].samples)) == [3.0, 4.0]


@pytest.mark.parametrize("build, message", [
    (lambda: make_bin(waveform_block([1, -1]), cookie=b"XX"), "cookie"),
    (lambda: make_bin(waveform_block([1, -1]), size_delta=4), "file size"),
    (lambda: make_bin(waveform_block([1, -1], wtype=2)), "waveform type"),
    (lambda: make_bin(waveform_block([1, -1], n_buffers=2)), "waveform buffers"),
    (lambda: make_bin(waveform_block([1, -1], y_units=2)), "y unit"),
    (lambda: make_bin(waveform_block([1, -1], data_header_size=0)), "data header size"),
    (lambda: make_bin(waveform_block([1, -1], buffer_type=2)), "buffer type"),
    (lambda: make_bin(waveform_block([1, -1], bytes_per_point=2)), "bytes per point"),
    (lambda: make_bin(waveform_block([1, -1]), trailing=b"\0" * 8), "unexpected bytes"),
    (lambda: make_bin(waveform_block([1, -1]), waveform_block([1, -1])), "twice"),
])
def test_tc_conv_02_reject(tmp_path, build, message):
    """TC-CONV-02: files that do not match the layout are rejected."""
    path = write(tmp_path, build())
    with pytest.raises(conv.FormatError, match=message):
        conv.read_bin(path)


def test_tc_conv_02_missing_channel(tmp_path):
    """TC-CONV-02: a channel that is not in the file is rejected."""
    path = write(tmp_path, make_bin(waveform_block([1, -1])))
    with pytest.raises(conv.FormatError, match="not in file"):
        conv.select(conv.read_bin(path), "CH2")


# --------------------------------------------------------------------------
# TC-CONV-03, 04, 08, 09: edge rules (100 ns per sample, hysteresis ±3 V)
# --------------------------------------------------------------------------


def test_tc_conv_03_zero_crossing():
    """TC-CONV-03: -2 V -> +2 V between samples 2 and 3 -> crossing at 2.5 x 100 ns."""
    assert edges_of([-10, -10, -2, 2, 10, 10]) == (0, [(250, 1)], 600)


def test_tc_conv_04_hysteresis():
    """TC-CONV-04: +2.5 V spike ignored; +4 V spike gives two edges.

    Samples: -10 -10 2.5 -10 -10 4 -10 -10
    Rising crossing between -10 (index 4) and +4 (index 5) at 4 + 10/14 = 4.714 -> 471 ns.
    Falling crossing between +4 (index 5) and -10 (index 6) at 5 + 4/14 = 5.286 -> 529 ns.
    """
    assert edges_of([-10, -10, 2.5, -10, -10, 4, -10, -10]) == (0, [(471, 1), (529, 0)], 800)


def test_tc_conv_08_no_voltage():
    """TC-CONV-08: 300 samples (30 us) inside the band -> Z; 100 samples (10 us) -> no Z.

    +10 at 0..4, 0.5 V at 5..304, +10 at 305..309:
      Z from the first in-band sample (5 -> 500 ns) to the first sample outside
      (305 -> 30500 ns), where the level is 1 again.
    Then 0.5 V at 310..409 (10 us, shorter than 20 us) and -10 from 410:
      a normal falling edge at the 0 V crossing between 0.5 (409) and -10 (410):
      409 + 0.5/10.5 = 409.048 -> 40905 ns.
    """
    samples = [10] * 5 + [0.5] * 300 + [10] * 5 + [0.5] * 100 + [-10] * 5
    start, edges, end = edges_of(samples)
    assert start == 1
    assert edges == [(500, "Z"), (30500, 1), (40905, 0)]
    assert end == 41500


def test_tc_conv_08_trailing_and_leading_z():
    """TC-CONV-08: no voltage at the start and at the end of the capture."""
    samples = [0.0] * 250 + [10] * 10 + [0.0] * 250
    assert edges_of(samples) == ("Z", [(25000, 1), (26000, "Z")], 51000)


def test_tc_conv_09_zero_run_symmetric():
    """TC-CONV-09: a run of exactly-0 V samples puts the edge in its middle, both ways.

    -10 at 0, 0 V at 1..3, +10 at 4: middle of samples 0 and 4 = 2 -> 200 ns.
    """
    assert edges_of([-10, 0, 0, 0, 10, 10]) == (0, [(200, 1)], 600)
    assert edges_of([10, 0, 0, 0, -10, -10]) == (1, [(200, 0)], 600)


# --------------------------------------------------------------------------
# TC-CONV-05: block processing against an independent reference
# --------------------------------------------------------------------------


def reference_edges(v, dx_ns=100, h=3.0, z_min_ns=20_000):
    """Sample-by-sample implementation of the rules in tests/captures/README.md."""
    z_min = math.ceil(z_min_ns / dx_ns)

    def lev(x):
        return 1 if x > h else 0 if x < -h else None

    decided = [i for i, x in enumerate(v) if lev(x) is not None]
    rows = []
    first = decided[0]
    start = "Z" if first >= z_min else lev(v[first])
    if start == "Z":
        rows.append((first, lev(v[first])))
    for p, q in zip(decided, decided[1:]):
        if q - p - 1 >= z_min:
            rows += [(p + 1, "Z"), (q, lev(v[q]))]
        elif lev(v[q]) != lev(v[p]):
            nz = [i for i in range(p, q + 1) if v[i] != 0]
            t = None
            for a, b in zip(nz, nz[1:]):
                if (v[a] > 0) != (v[b] > 0):
                    t = a + v[a] / (v[a] - v[b]) if b == a + 1 else (a + b) / 2
            rows.append((t, lev(v[q])))
    if len(v) - 1 - decided[-1] >= z_min:
        rows.append((decided[-1] + 1, "Z"))
    return start, [(round(t * dx_ns), lv) for t, lv in rows], len(v) * dx_ns


def random_signal(rng, n=4000):
    """Track-like signal: +/-16 V halves, exact zeros, noise, pauses of 0 V."""
    out = []
    while len(out) < n:
        kind = rng.integers(0, 10)
        length = int(rng.integers(1, 700))
        if kind == 0:
            out += [0.0] * length  # pause (Z if long enough)
        elif kind == 1:
            out += [0.0] * int(rng.integers(1, 4))  # exact zeros at a transition
        else:
            sign = 1 if rng.integers(0, 2) else -1
            out += list(sign * 16 + rng.normal(0, 2.0, length))
    return np.array(out[:n], dtype="f4")


def test_tc_conv_05_blocks_against_reference():
    """TC-CONV-05: every block size gives exactly the reference result."""
    rng = np.random.default_rng(25)
    for _ in range(60):
        v = random_signal(rng)
        if not (np.abs(v) > 3.0).any():
            continue
        expected = reference_edges([float(x) for x in v])
        for block in (1, 2, 3, 7, 64, 1000, conv.DEFAULT_BLOCK):
            assert conv.find_edges(v, 1e-7, 3.0, block=block) == expected, block


# --------------------------------------------------------------------------
# TC-CONV-07, TC-CONV-10: output format and difference of two channels
# --------------------------------------------------------------------------


def test_tc_conv_07_edge_list_format(tmp_path):
    """TC-CONV-07: metadata, header, start row, edges, end row."""
    src = write(tmp_path, make_bin(waveform_block([-10, -10, -2, 2, 10, 10])))
    dst = tmp_path / "edges.csv"
    conv.convert(src, dst, hysteresis_v=3.0)
    lines = dst.read_text().splitlines()
    meta = dict(line[2:].split(": ", 1) for line in lines if line.startswith("#"))
    data = [line for line in lines if not line.startswith("#")]
    assert list(meta) == ["source", "model", "channel", "sample_interval_ns", "samples",
                          "hysteresis_v", "z_min_ns", "range_CH1_v", "converter_version"]
    assert meta["model"] == "MHO98"
    assert meta["range_CH1_v"] == "-10 .. 10"
    assert "SERIAL" not in dst.read_text()
    assert data == ["time_ns,level", "0,0", "250,1", "600,1"]


def test_tc_conv_10_difference(tmp_path):
    """TC-CONV-10: CH1 - CH2: (10, 10, -10, -10) - (-6, -6, 6, 6) = (16, 16, -16, -16).

    Crossing between +16 (index 1) and -16 (index 2) at 1.5 -> 150 ns.
    """
    path = write(tmp_path, make_bin(waveform_block([10, 10, -10, -10]),
                                    waveform_block([-6, -6, 6, 6], name=b"CH2")))
    dst = tmp_path / "edges.csv"
    conv.convert(path, dst, diff=("CH1", "CH2"))
    data = [line for line in dst.read_text().splitlines() if not line.startswith("#")]
    assert data == ["time_ns,level", "0,1", "150,0", "400,0"]
    text = dst.read_text()
    assert "# channel: CH1-CH2" in text
    assert "# range_CH1_v: -10 .. 10" in text  # each channel's own range (clipping check)
    assert "# range_CH2_v: -6 .. 6" in text


def test_tc_conv_10_time_axis_mismatch(tmp_path):
    """TC-CONV-10: channels with different time axes are rejected."""
    path = write(tmp_path, make_bin(waveform_block([1, -1]),
                                    waveform_block([1, -1, 1], name=b"CH2")))
    with pytest.raises(conv.FormatError, match="time axis"):
        conv.select(conv.read_bin(path), diff=("CH1", "CH2"))


# --------------------------------------------------------------------------
# TC-CONV-06: binary reader against the oscilloscope's own CSV (D-029)
# --------------------------------------------------------------------------

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "reference_export"


def read_rigol_csv(path):
    """The MHO98 CSV export: header ``CH1V,t0 =<s>, tInc = <s>,``, then one value per line.

    Returns t0, tInc and the values as printed (strings), so that the
    tolerance can follow the printed precision of each value.
    """
    lines = path.read_text().splitlines()
    head = [field.strip() for field in lines[0].split(",")]
    assert head[0] == "CH1V"
    t0 = float(head[1].split("=", 1)[1])
    t_inc = float(head[2].split("=", 1)[1])
    values = [line.split(",", 1)[0] for line in lines[1:]]
    return head[1].split("=", 1)[1], head[2].split("=", 1)[1], t0, t_inc, values


def half_last_digit(printed):
    """Half a unit in the last printed digit of a value such as ``-1.718667e+01``."""
    mantissa, exponent = printed.lower().split("e")
    decimals = len(mantissa.split(".", 1)[1]) if "." in mantissa else 0
    return 0.5 * 10.0 ** (int(exponent) - decimals)


def test_tc_conv_06_reference_export():
    """TC-CONV-06: the .bin reader gives the values of the oscilloscope's own CSV.

    The fixture is the first 50 000 samples (1 ms) of one MS2 record, saved by
    the oscilloscope both as .bin and as CSV (D-029). Expected values are the
    CSV, which the oscilloscope wrote itself, not the reader.
    """
    t0_text, t_inc_text, t0, t_inc, printed = read_rigol_csv(FIXTURE / "reference.csv")
    wf = conv.read_bin(FIXTURE / "reference.bin")["CH1"]
    samples = np.asarray(wf.samples, dtype=np.float64)

    assert len(samples) == len(printed) == 50_000
    assert abs(wf.x_origin_s - t0) <= half_last_digit(t0_text)
    assert abs(wf.x_increment_s - t_inc) <= half_last_digit(t_inc_text)
    expected = np.array([float(v) for v in printed])
    tolerance = np.array([half_last_digit(v) for v in printed])
    # A float32 value printed with 7 significant digits differs from its print
    # by at most half a unit in the last digit; a tiny margin covers the
    # rounding of the bound itself.
    assert np.all(np.abs(samples - expected) <= tolerance * (1 + 1e-9))
    # Both polarities of the track signal are in the fixture.
    assert samples.min() < -15 and samples.max() > 15
    assert wf.model == "MHO98"
