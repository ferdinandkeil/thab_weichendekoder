# SPDX-License-Identifier: Apache-2.0
"""Tests for the capture converter ``tools/capture_to_edges.py`` (issue #25).

Test cases: TC-CONV-01 to TC-CONV-05 and TC-CONV-07 (docs/test_cases.md).
TC-CONV-06 needs the reference export from the first capture session.

The synthetic .bin files are built here directly from the layout in the
Rigol MHO98 User Guide, section 23.2.4, tables 23.1–23.4, independently of
the converter. Expected edge times are worked out by hand in the comments.
"""

import importlib.util
import struct
from pathlib import Path

import numpy as np
import pytest

TOOL = Path(__file__).resolve().parents[2] / "tools" / "capture_to_edges.py"
_spec = importlib.util.spec_from_file_location("capture_to_edges", TOOL)
conv = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(conv)


def make_bin(samples, *, x_increment=1e-7, x_origin=0.0, channel=b"CH1",
             cookie=b"RG", buffer_type=1, bytes_per_point=4, size_delta=0):
    """Build a .bin file following [MHO98] tables 23.1-23.4 (little-endian)."""
    data = np.asarray(samples, dtype="<f4").tobytes()
    n = len(samples)
    # Table 23.3: header size, type, buffers, points, count, x display range,
    # x display origin, x increment, x origin, x units, y units, date, time,
    # model, channel name = 128 bytes documented; table 23.1 gives 140 bytes.
    wf_fields = struct.pack(
        "<IIIIIfdddII16s16s24s16s",
        140, 1, 1, n, 0, n * x_increment, x_origin, x_increment, x_origin,
        2, 1, b"2026-12-02", b"10:00:00", b"MHO98:TEST0001", channel,
    )
    wf_header = wf_fields + b"\0" * (140 - len(wf_fields))
    # Table 23.4: header size, buffer type, bytes per point, buffer size
    data_header = struct.pack("<IHHQ", 16, buffer_type, bytes_per_point, 4 * n)
    body = wf_header + data_header + data
    total = 16 + len(body)
    file_header = struct.pack("<2s2sQI", cookie, b"01", total + size_delta, 1)
    return file_header + body


def write(tmp_path, content, name="cap.bin"):
    path = tmp_path / name
    path.write_bytes(content)
    return path


# --------------------------------------------------------------------------


def test_tc_conv_01_read_bin(tmp_path):
    """TC-CONV-01: header fields and samples as built from the layout."""
    path = write(tmp_path, make_bin([-10, -1, 0.5, 3, 12], x_increment=1e-7, x_origin=-2e-7))
    wf = conv.read_bin(path, "CH1")
    assert wf.channel == "CH1"
    assert wf.x_increment_s == pytest.approx(1e-7)
    assert wf.x_origin_s == pytest.approx(-2e-7)
    assert list(np.asarray(wf.samples)) == [-10.0, -1.0, 0.5, 3.0, 12.0]
    assert wf.model == "MHO98:TEST0001"


@pytest.mark.parametrize("kwargs, message", [
    ({"cookie": b"XX"}, "cookie"),
    ({"size_delta": 4}, "file size"),
    ({"buffer_type": 2}, "buffer type"),
    ({"bytes_per_point": 2}, "bytes per point"),
    ({"channel": b"CH2"}, "not in file"),
])
def test_tc_conv_02_reject(tmp_path, kwargs, message):
    """TC-CONV-02: files that do not match the layout are rejected."""
    path = write(tmp_path, make_bin([1.0, -1.0], **kwargs))
    with pytest.raises(conv.FormatError, match=message):
        conv.read_bin(path, "CH1")


def test_tc_conv_03_zero_crossing():
    """TC-CONV-03: -2 V -> +2 V between samples 2 and 3 -> crossing at 2.5 x 100 ns."""
    start, edges, end = conv.find_edges(np.array([-10, -10, -2, 2, 10, 10], "f4"), 1e-7, 3.0)
    assert start == 0
    assert edges == [(250, 1)]
    assert end == 600  # 6 samples x 100 ns


def test_tc_conv_04_hysteresis():
    """TC-CONV-04: +2.5 V spike ignored; +4 V spike gives two edges.

    Samples (100 ns apart): -10 -10 2.5 -10 -10 4 -10 -10
    Rising crossing before the +4 V sample: between -10 (index 4) and +4
    (index 5) at 4 + 10/14 = 4.714 -> 471 ns.
    Falling crossing after it: between +4 (index 5) and -10 (index 6) at
    5 + 4/14 = 5.286 -> 529 ns.
    """
    samples = np.array([-10, -10, 2.5, -10, -10, 4, -10, -10], "f4")
    start, edges, end = conv.find_edges(samples, 1e-7, 3.0)
    assert start == 0
    assert edges == [(471, 1), (529, 0)]
    assert end == 800


def test_tc_conv_05_block_size_independent():
    """TC-CONV-05: identical edges for block sizes 7, 1000 and the default."""
    rng = np.random.default_rng(25)
    halves = [580, 1000] * 40  # ~58 us and 100 us halves at 10 MSa/s
    levels, sign = [], 1
    for h in halves:
        levels += [16.0 * sign] * h
        sign = -sign
    x = np.array(levels) + rng.normal(0, 1.0, len(levels))
    # Slow edges: a ramp over 20 samples at every transition.
    x = np.convolve(x, np.ones(20) / 20, mode="same").astype("f4")
    results = [conv.find_edges(x, 1e-7, 3.0, block=b) for b in (7, 1000, conv.DEFAULT_BLOCK)]
    assert results[0] == results[1] == results[2]
    start, edges, _ = results[0]
    assert len(edges) == len(halves) - 1
    # Every half lasts its nominal length within one sample (100 ns).
    times = [0] + [t for t, _ in edges]
    durations = np.diff(times)[1:]
    assert all(abs(d - h * 100) <= 100 for d, h in zip(durations, halves[1:]))


def test_tc_conv_07_edge_list_format(tmp_path):
    """TC-CONV-07: metadata, header, start row, edges, end row."""
    src = write(tmp_path, make_bin([-10, -10, -2, 2, 10, 10]))
    dst = tmp_path / "edges.csv"
    conv.convert(src, dst, hysteresis_v=3.0)
    lines = dst.read_text().splitlines()
    meta = [line for line in lines if line.startswith("#")]
    data = [line for line in lines if not line.startswith("#")]
    keys = [line[2:].split(":", 1)[0] for line in meta]
    assert keys == ["source", "model", "channel", "sample_interval_ns", "samples",
                    "hysteresis_v", "converter_version"]
    assert data == ["time_ns,level", "0,0", "250,1", "600,1"]
