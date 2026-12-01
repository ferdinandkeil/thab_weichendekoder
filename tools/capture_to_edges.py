#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Convert a Rigol MHO98 binary waveform (.bin) into an edge list.

The edge list is the capture format of ``tests/captures/`` (see the README
there and D-028). Level 1 means a positive voltage of the probe tip (centre
conductor B) against the ground clip (rails 0). An edge is placed at the 0 V
crossing, linearly interpolated and rounded to whole ns (RCN-210 2.2); the
level only changes when the voltage leaves the hysteresis band ±H on the other
side, so noise near 0 V does not produce edges.

File layout: Rigol, MHO98 User Guide, section 23.2.4, tables 23.1–23.4 ("[MHO98]"
below). The guide does not state the byte order; little-endian is assumed and
checked against the file size field in the file header.

Usage:
    python tools/capture_to_edges.py capture.bin edges.csv [--hysteresis 3.0]
                                                        [--channel CH1]
"""

import argparse
import struct
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

#: Version of the conversion rules; recorded in every edge list.
CONVERTER_VERSION = "1"
#: Default hysteresis in volts (±): far below the track voltage of about ±18 V.
DEFAULT_HYSTERESIS_V = 3.0
#: Samples processed per block, so that 500-Mpt files fit into memory.
DEFAULT_BLOCK = 8_000_000

# [MHO98] table 23.2: cookie "RG", version (2 bytes), file size (8), waveforms (4)
_FILE_HEADER = struct.Struct("<2s2sQI")
# [MHO98] table 23.3, documented fields (128 bytes); the header size field
# gives the real size (140 bytes in table 23.1), the rest is skipped.
_WAVEFORM_HEADER = struct.Struct("<IIIIIfdddII16s16s24s16s")
# [MHO98] table 23.4: header size (4), buffer type (2), bytes per point (2), buffer size (8)
_DATA_HEADER = struct.Struct("<IHHQ")

_BUFFER_FLOAT32 = 1  # [MHO98] table 23.4: "Normal 32-bit float data"
_X_UNIT_SECONDS = 2  # [MHO98] table 23.3


class FormatError(ValueError):
    """The file does not match the layout in [MHO98] 23.2.4."""


@dataclass
class Waveform:
    """One channel of a .bin file; ``samples`` may be a memory map."""

    channel: str
    x_increment_s: float
    x_origin_s: float
    samples: np.ndarray
    model: str


def _text(raw: bytes) -> str:
    return raw.split(b"\0", 1)[0].decode("ascii", errors="replace").strip()


def read_bin(path: Path, channel: str = "CH1") -> Waveform:
    """Read one channel of a Rigol .bin file ([MHO98] 23.2.4)."""
    path = Path(path)
    size = path.stat().st_size
    with path.open("rb") as f:
        raw = f.read(_FILE_HEADER.size)
        if len(raw) < _FILE_HEADER.size:
            raise FormatError("file shorter than the file header")
        cookie, _version, file_size, n_waveforms = _FILE_HEADER.unpack(raw)
        if cookie != b"RG":
            raise FormatError(f"cookie is {cookie!r}, not b'RG'")
        if file_size != size:
            raise FormatError(
                f"file size field {file_size} differs from the real size {size} "
                "(wrong byte order or truncated file)"
            )
        offset = _FILE_HEADER.size
        found = []
        for _ in range(n_waveforms):
            f.seek(offset)
            raw = f.read(_WAVEFORM_HEADER.size)
            if len(raw) < _WAVEFORM_HEADER.size:
                raise FormatError("file ends inside a waveform header")
            (header_size, _wtype, _nbuf, n_points, _count, _xdr, _xdo,
             x_increment, x_origin, x_units, _y_units, _date, _time, model,
             name) = _WAVEFORM_HEADER.unpack(raw)
            if header_size < _WAVEFORM_HEADER.size:
                raise FormatError(f"waveform header size {header_size} is too small")
            offset += header_size
            f.seek(offset)
            raw = f.read(_DATA_HEADER.size)
            if len(raw) < _DATA_HEADER.size:
                raise FormatError("file ends inside a waveform data header")
            data_header_size, buffer_type, bytes_per_point, buffer_size = _DATA_HEADER.unpack(raw)
            offset += data_header_size
            data_offset = offset
            offset += buffer_size
            name = _text(name)
            found.append(name)
            if name != channel:
                continue
            if buffer_type != _BUFFER_FLOAT32:
                raise FormatError(f"buffer type {buffer_type}, expected 1 (32-bit float)")
            if bytes_per_point != 4:
                raise FormatError(f"{bytes_per_point} bytes per point, expected 4")
            if buffer_size != 4 * n_points:
                raise FormatError(f"buffer size {buffer_size} does not match {n_points} points")
            if x_units != _X_UNIT_SECONDS:
                raise FormatError(f"x unit {x_units}, expected 2 (seconds)")
            if x_increment <= 0:
                raise FormatError("x increment is not positive (no data acquired)")
            if data_offset + buffer_size > size:
                raise FormatError("file ends inside the waveform data")
            samples = np.memmap(path, dtype="<f4", mode="r", offset=data_offset, shape=(n_points,))
            return Waveform(name, x_increment, x_origin, samples, _text(model))
    raise FormatError(f"channel {channel!r} not in file (found: {', '.join(found) or 'none'})")


def find_edges(samples: np.ndarray, x_increment_s: float, hysteresis_v: float,
               block: int = DEFAULT_BLOCK) -> tuple[int, list[tuple[int, int]], int]:
    """Return (starting level, [(time_ns, level), ...], end_ns).

    Times are relative to the first sample. Processing runs in blocks of
    ``block`` samples; the result does not depend on the block size.
    """
    if hysteresis_v <= 0:
        raise ValueError("hysteresis must be positive")
    n = len(samples)
    level = None  # current level, None until the first sample outside the band
    start_level = None
    # Last 0 V crossing in each direction seen so far, as fractional sample index.
    last_rise = last_fall = None
    edges_idx: list[tuple[float, int]] = []
    prev = None  # last sample of the previous block
    for begin in range(0, n, block):
        chunk = np.asarray(samples[begin:begin + block], dtype=np.float64)
        # Zero crossings between consecutive samples, including the one across
        # the block boundary. Crossing k lies between samples k and k+1.
        ext = chunk if prev is None else np.concatenate(([prev], chunk))
        base = begin if prev is None else begin - 1
        pos = ext > 0
        k = np.flatnonzero(pos[1:] != pos[:-1])
        a, b = ext[k], ext[k + 1]
        frac = (0.0 - a) / (b - a)
        cross = base + k + frac
        rising = pos[k + 1]
        hi = np.flatnonzero(chunk > hysteresis_v)
        lo = np.flatnonzero(chunk < -hysteresis_v)
        decided = np.concatenate((hi, lo))
        order = np.argsort(decided, kind="stable")
        decided = decided[order]
        dlevel = np.concatenate((np.ones(len(hi), int), np.zeros(len(lo), int)))[order]
        rise_x = cross[rising]
        fall_x = cross[~rising]
        if len(decided):
            if level is None:
                level = start_level = int(dlevel[0])
            changes = np.flatnonzero(dlevel != np.concatenate(([level], dlevel[:-1])))
            for j in changes:
                idx = begin + decided[j]
                new = int(dlevel[j])
                # The edge is the last crossing in the new direction before idx.
                pool = rise_x if new else fall_x
                p = np.searchsorted(pool, idx, side="left") - 1
                if p >= 0:
                    t = float(pool[p])
                else:
                    t = last_rise if new else last_fall
                edges_idx.append((t, new))
                level = new
        if len(rise_x):
            last_rise = float(rise_x[-1])
        if len(fall_x):
            last_fall = float(fall_x[-1])
        prev = float(chunk[-1]) if len(chunk) else prev
    if start_level is None:
        raise ValueError("the signal never leaves the hysteresis band")
    scale = x_increment_s * 1e9
    edges = [(int(np.rint(t * scale)), lvl) for t, lvl in edges_idx]
    return start_level, edges, int(np.rint(n * scale))


def format_edge_list(meta: dict, start_level: int, edges, end_ns: int) -> str:
    """Edge list text as defined in tests/captures/README.md."""
    lines = [f"# {key}: {value}" for key, value in meta.items()]
    lines.append("time_ns,level")
    lines.append(f"0,{start_level}")
    lines += [f"{t},{lvl}" for t, lvl in edges]
    last = edges[-1][1] if edges else start_level
    lines.append(f"{end_ns},{last}")
    return "\n".join(lines) + "\n"


def convert(src: Path, dst: Path, hysteresis_v: float = DEFAULT_HYSTERESIS_V,
            channel: str = "CH1", block: int = DEFAULT_BLOCK) -> None:
    """Read ``src`` (.bin) and write the edge list to ``dst``."""
    wf = read_bin(src, channel)
    start, edges, end_ns = find_edges(wf.samples, wf.x_increment_s, hysteresis_v, block)
    meta = {
        "source": Path(src).name,
        "model": wf.model,
        "channel": wf.channel,
        "sample_interval_ns": f"{wf.x_increment_s * 1e9:g}",
        "samples": len(wf.samples),
        "hysteresis_v": f"{hysteresis_v:g}",
        "converter_version": CONVERTER_VERSION,
    }
    Path(dst).write_text(format_edge_list(meta, start, edges, end_ns))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("src", type=Path, help="Rigol .bin file")
    parser.add_argument("dst", type=Path, help="edge list to write (.csv)")
    parser.add_argument("--hysteresis", type=float, default=DEFAULT_HYSTERESIS_V,
                        help=f"hysteresis band ±V (default {DEFAULT_HYSTERESIS_V})")
    parser.add_argument("--channel", default="CH1", help="channel name (default CH1)")
    args = parser.parse_args()
    try:
        convert(args.src, args.dst, args.hysteresis, args.channel)
    except (FormatError, ValueError) as err:
        print(f"error: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
