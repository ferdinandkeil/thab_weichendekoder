#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Convert a Rigol MHO98 binary waveform (.bin) into an edge list.

The edge list is the capture format of ``tests/captures/`` (see the README
there, which defines the rules below, and D-028). The track voltage is either
one channel (probe tip on centre conductor B, ground clip on rails 0) or the
difference of two channels (CH1 on B minus CH2 on 0), depending on how the
capture was connected (``docs/measurement_plan.md`` 2.2).

Levels:

* ``1``: voltage above +H, ``0``: voltage below −H (H = hysteresis).
* ``Z``: the voltage stays inside the band −H…+H for at least ``Z_MIN_NS``
  (no track voltage, e.g. a cutout or a power failure).

A change between 0 and 1 is placed at the 0 V crossing (RCN-210 2.2), linearly
interpolated between the two samples around it, or in the middle of a run of
samples that are exactly 0 V. A change from or to ``Z`` is placed at the first
sample inside or outside the band. Times are rounded to whole ns.

File layout: Rigol, MHO98 User Guide, section 23.2.4, tables 23.1–23.4 ("[MHO98]"
below). The guide does not state the byte order; little-endian is assumed and
checked against the file size field in the file header.

Usage:
    python tools/capture_to_edges.py capture.bin edges.csv [--hysteresis 3.0]
        [--channel CH1 | --diff CH1 CH2]
"""

import argparse
import struct
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

#: Version of the conversion rules; recorded in every edge list.
CONVERTER_VERSION = "3"
#: Default hysteresis in volts (±): far below the track voltage of about ±18 V.
DEFAULT_HYSTERESIS_V = 3.0
#: Shortest time inside the hysteresis band that counts as "no voltage" (Z).
#: Longer than any DCC or MM transition, shorter than any pause of interest.
Z_MIN_NS = 20_000
#: Samples processed per block, so that 500-Mpt files fit into memory.
DEFAULT_BLOCK = 8_000_000
#: Level value for "no voltage".
Z = "Z"

# [MHO98] table 23.2: cookie "RG", version (2 bytes), file size (8), waveforms (4)
_FILE_HEADER = struct.Struct("<2s2sQI")
# [MHO98] table 23.3, documented fields (128 bytes); the header size field
# gives the real size (140 bytes in table 23.1), the rest is skipped.
_WAVEFORM_HEADER = struct.Struct("<IIIIIfdddII16s16s24s16s")
# [MHO98] table 23.4: header size (4), buffer type (2), bytes per point (2), buffer size (8)
_DATA_HEADER = struct.Struct("<IHHQ")

_WAVEFORM_NORMAL = 1  # [MHO98] table 23.3, waveform type
_BUFFER_FLOAT32 = 1  # [MHO98] table 23.4: "Normal 32-bit float data"
_UNIT_VOLTS = 1  # [MHO98] table 23.3
_UNIT_SECONDS = 2  # [MHO98] table 23.3


class FormatError(ValueError):
    """The file does not match the layout in [MHO98] 23.2.4."""


@dataclass
class Waveform:
    """One channel of a .bin file; ``samples`` is a read-only memory map."""

    channel: str
    x_increment_s: float
    x_origin_s: float
    samples: np.ndarray
    model: str  # model name only, without the serial number


def _text(raw: bytes) -> str:
    return raw.split(b"\0", 1)[0].decode("ascii", errors="replace").strip()


def read_bin(path: Path) -> dict[str, Waveform]:
    """Read all waveforms of a Rigol .bin file ([MHO98] 23.2.4), by channel name."""
    path = Path(path)
    size = path.stat().st_size
    waveforms = {}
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
        if n_waveforms < 1:
            raise FormatError("file contains no waveform")
        offset = _FILE_HEADER.size
        for _ in range(n_waveforms):
            f.seek(offset)
            raw = f.read(_WAVEFORM_HEADER.size)
            if len(raw) < _WAVEFORM_HEADER.size:
                raise FormatError("file ends inside a waveform header")
            (header_size, wtype, n_buffers, n_points, _count, _xdr, _xdo,
             x_increment, x_origin, x_units, y_units, _date, _time, model,
             name) = _WAVEFORM_HEADER.unpack(raw)
            name = _text(name)
            if header_size < _WAVEFORM_HEADER.size:
                raise FormatError(f"{name}: waveform header size {header_size} is too small")
            if wtype != _WAVEFORM_NORMAL:
                raise FormatError(f"{name}: waveform type {wtype}, expected 1 (normal)")
            if n_buffers != 1:
                raise FormatError(f"{name}: {n_buffers} waveform buffers, expected 1")
            if x_units != _UNIT_SECONDS:
                raise FormatError(f"{name}: x unit {x_units}, expected 2 (seconds)")
            if y_units != _UNIT_VOLTS:
                raise FormatError(f"{name}: y unit {y_units}, expected 1 (volts)")
            if not x_increment > 0:
                raise FormatError(f"{name}: x increment is not positive (no data acquired)")
            offset += header_size
            f.seek(offset)
            raw = f.read(_DATA_HEADER.size)
            if len(raw) < _DATA_HEADER.size:
                raise FormatError(f"{name}: file ends inside a waveform data header")
            data_header_size, buffer_type, bytes_per_point, buffer_size = _DATA_HEADER.unpack(raw)
            if data_header_size < _DATA_HEADER.size:
                raise FormatError(f"{name}: data header size {data_header_size} is too small")
            if buffer_type != _BUFFER_FLOAT32:
                raise FormatError(f"{name}: buffer type {buffer_type}, expected 1 (32-bit float)")
            if bytes_per_point != 4:
                raise FormatError(f"{name}: {bytes_per_point} bytes per point, expected 4")
            if buffer_size != 4 * n_points:
                raise FormatError(f"{name}: buffer size {buffer_size} does not match {n_points} points")
            offset += data_header_size
            if offset + buffer_size > size:
                raise FormatError(f"{name}: file ends inside the waveform data")
            samples = np.memmap(path, dtype="<f4", mode="r", offset=offset, shape=(n_points,))
            if name in waveforms:
                raise FormatError(f"channel {name} appears twice")
            model_name = _text(model).split(":", 1)[0]
            waveforms[name] = Waveform(name, x_increment, x_origin, samples, model_name)
            offset += buffer_size
    if offset != size:
        raise FormatError(f"{size - offset} unexpected bytes after the last waveform")
    return waveforms


class _Difference:
    """Samples of channel a minus channel b, computed block by block."""

    def __init__(self, a: np.ndarray, b: np.ndarray):
        self.a, self.b = a, b

    def __len__(self):
        return len(self.a)

    def __getitem__(self, s):
        return np.asarray(self.a[s], np.float64) - np.asarray(self.b[s], np.float64)


def channel_range(samples, block: int = DEFAULT_BLOCK) -> tuple[float, float]:
    """Lowest and highest sample value, to check for clipping (D-028)."""
    lo, hi = np.inf, -np.inf
    for begin in range(0, len(samples), block):
        chunk = np.asarray(samples[begin:begin + block])
        lo, hi = min(lo, float(chunk.min())), max(hi, float(chunk.max()))
    return lo, hi


def select(waveforms: dict[str, Waveform], channel: str = "CH1",
           diff: tuple[str, str] | None = None):
    """Return (samples, x_increment_s, description, model) for one channel or a difference."""
    names = [channel] if diff is None else list(diff)
    for name in names:
        if name not in waveforms:
            found = ", ".join(waveforms) or "none"
            raise FormatError(f"channel {name!r} not in file (found: {found})")
    if diff is None:
        wf = waveforms[channel]
        return wf.samples, wf.x_increment_s, channel, wf.model
    a, b = (waveforms[n] for n in diff)
    if len(a.samples) != len(b.samples) or a.x_increment_s != b.x_increment_s \
            or a.x_origin_s != b.x_origin_s:
        raise FormatError(f"{diff[0]} and {diff[1]} do not have the same time axis")
    return _Difference(a.samples, b.samples), a.x_increment_s, f"{diff[0]}-{diff[1]}", a.model


def find_edges(samples, x_increment_s: float, hysteresis_v: float,
               block: int = DEFAULT_BLOCK, z_min_ns: int = Z_MIN_NS):
    """Return (starting level, [(time_ns, level), ...], end_ns); levels are 0, 1 or "Z".

    Times are relative to the first sample. Processing runs in blocks of
    ``block`` samples; the result does not depend on the block size.
    """
    if hysteresis_v <= 0:
        raise ValueError("hysteresis must be positive")
    n = len(samples)
    if n == 0:
        raise ValueError("no samples")
    z_min = int(np.ceil(z_min_ns * 1e-9 / x_increment_s - 1e-9))  # in-band samples for Z
    events: list[tuple[float, object]] = []  # (time in samples, level)
    start = None
    level = None
    last_decided = None  # global index of the last sample outside the band
    last_nz = None  # (global index, value) of the last sample that is not exactly 0
    carry = np.empty(0)  # 0 V crossings after the last decided sample, from earlier blocks
    for begin in range(0, n, block):
        chunk = np.asarray(samples[begin:begin + block], dtype=np.float64)
        # 0 V crossings between non-zero samples of opposite sign.
        nzi = np.flatnonzero(chunk != 0)
        idx = nzi + begin
        val = chunk[nzi]
        if last_nz is not None:
            idx = np.concatenate(([last_nz[0]], idx))
            val = np.concatenate(([last_nz[1]], val))
        sc = np.flatnonzero(np.sign(val[1:]) != np.sign(val[:-1]))
        i0, i1, v0, v1 = idx[sc], idx[sc + 1], val[sc], val[sc + 1]
        adjacent = i1 == i0 + 1
        cross = np.where(adjacent, i0 + v0 / (v0 - v1), (i0 + i1) / 2.0)
        if len(nzi):
            last_nz = (int(begin + nzi[-1]), float(chunk[nzi[-1]]))
        cross = cross[np.argsort(cross, kind="stable")]
        if len(carry):
            cross = np.concatenate((carry, cross))
        # Samples outside the band, with their level.
        dec = np.flatnonzero(np.abs(chunk) > hysteresis_v)
        dglob = dec + begin
        dlev = (chunk[dec] > 0).astype(np.int64)
        if len(dglob):
            if last_decided is None:
                g0, l0 = int(dglob[0]), int(dlev[0])
                start = Z if g0 >= z_min else l0
                if start == Z:
                    events.append((g0, l0))
                last_decided, level = g0, l0
                dglob, dlev = dglob[1:], dlev[1:]
            D = np.concatenate(([last_decided], dglob))
            L = np.concatenate(([level], dlev))
            zgap = (D[1:] - D[:-1] - 1) >= z_min
            change = L[1:] != L[:-1]
            for i in np.flatnonzero(zgap | change).tolist():
                prev_g, g, lv = int(D[i]), int(D[i + 1]), int(L[i + 1])
                if zgap[i]:
                    events.append((prev_g + 1, Z))
                    events.append((g, lv))
                else:
                    # Last 0 V crossing before g; there is one after prev_g,
                    # because the two samples have opposite signs.
                    p = int(np.searchsorted(cross, g, side="left")) - 1
                    events.append((float(cross[p]), lv))
            last_decided, level = int(D[-1]), int(L[-1])
        # Keep only crossings that can still be used: after the last decided
        # sample, and within z_min samples of the end of this block (an older
        # crossing would be followed by a gap of at least z_min, i.e. by Z).
        chunk_end = begin + len(chunk) - 1
        keep_from = chunk_end - z_min - 1
        if last_decided is not None:
            keep_from = max(keep_from, last_decided)
        carry = cross[cross > keep_from]
    if start is None:
        if n >= z_min:
            return Z, [], _ns(n, x_increment_s)
        raise ValueError("the signal never leaves the hysteresis band")
    if n - 1 - last_decided >= z_min:
        events.append((last_decided + 1, Z))
    edges = [(_ns(t, x_increment_s), lv) for t, lv in events]
    return start, edges, _ns(n, x_increment_s)


def _ns(position: float, x_increment_s: float) -> int:
    """Sample position → whole ns."""
    return int(np.rint(position * x_increment_s * 1e9))


def format_edge_list(meta: dict, start_level, edges, end_ns: int) -> str:
    """Edge list text as defined in tests/captures/README.md."""
    lines = [f"# {key}: {value}" for key, value in meta.items()]
    lines.append("time_ns,level")
    lines.append(f"0,{start_level}")
    lines += [f"{t},{lvl}" for t, lvl in edges]
    last = edges[-1][1] if edges else start_level
    lines.append(f"{end_ns},{last}")
    return "\n".join(lines) + "\n"


def convert(src: Path, dst: Path, hysteresis_v: float = DEFAULT_HYSTERESIS_V,
            channel: str = "CH1", diff: tuple[str, str] | None = None,
            block: int = DEFAULT_BLOCK) -> None:
    """Read ``src`` (.bin) and write the edge list to ``dst``."""
    waveforms = read_bin(src)
    samples, x_increment, description, model = select(waveforms, channel, diff)
    start, edges, end_ns = find_edges(samples, x_increment, hysteresis_v, block)
    ranges = {}
    for name in ([channel] if diff is None else list(diff)):
        lo, hi = channel_range(waveforms[name].samples, block)
        ranges[f"range_{name}_v"] = f"{lo:g} .. {hi:g}"
    meta = {
        "source": Path(src).name,
        "model": model,
        "channel": description,
        "sample_interval_ns": f"{x_increment * 1e9:g}",
        "samples": len(samples),
        "hysteresis_v": f"{hysteresis_v:g}",
        "z_min_ns": Z_MIN_NS,
        **ranges,
        "converter_version": CONVERTER_VERSION,
    }
    Path(dst).write_text(format_edge_list(meta, start, edges, end_ns))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("src", type=Path, help="Rigol .bin file")
    parser.add_argument("dst", type=Path, help="edge list to write (.csv)")
    parser.add_argument("--hysteresis", type=float, default=DEFAULT_HYSTERESIS_V,
                        help=f"hysteresis band ±V (default {DEFAULT_HYSTERESIS_V})")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--channel", default="CH1", help="single channel (default CH1)")
    group.add_argument("--diff", nargs=2, metavar=("A", "B"),
                       help="difference of two channels, e.g. --diff CH1 CH2")
    args = parser.parse_args()
    try:
        convert(args.src, args.dst, args.hysteresis, args.channel,
                tuple(args.diff) if args.diff else None)
    except (FormatError, ValueError) as err:
        print(f"error: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
