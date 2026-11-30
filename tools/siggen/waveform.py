# SPDX-License-Identifier: Apache-2.0
"""Waveforms: sequences of constant-level segments with integer durations.

A waveform describes the track polarity over time. Level 1 is the positive and
level 0 the negative polarity (see ``docs/test_cases.md``, section GEN). All
durations and times are integer nanoseconds, so that tolerance limits of a few
microseconds are represented exactly.

Test cases: TC-GEN-13 to TC-GEN-16.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

__all__ = ["Segment", "Waveform", "ACTIVE_HIGH", "ACTIVE_LOW"]

#: Pin mapping: the input pin shows the track polarity unchanged.
ACTIVE_HIGH = "active_high"
#: Pin mapping: the input pin shows the inverted track polarity.
ACTIVE_LOW = "active_low"


def _check_level(level: int) -> int:
    if level not in (0, 1):
        raise ValueError(f"level must be 0 or 1, got {level!r}")
    return level


def _check_duration(duration_ns: int) -> int:
    if not isinstance(duration_ns, int) or isinstance(duration_ns, bool):
        raise TypeError(f"duration must be an integer number of ns, got {duration_ns!r}")
    if duration_ns <= 0:
        raise ValueError(f"duration must be positive, got {duration_ns}")
    return duration_ns


@dataclass(frozen=True)
class Segment:
    """A constant level held for ``duration_ns`` nanoseconds."""

    level: int
    duration_ns: int

    def __post_init__(self):
        _check_level(self.level)
        _check_duration(self.duration_ns)


class Waveform:
    """An immutable sequence of segments.

    Adjacent segments with the same level are kept as given; they are merged
    only in :meth:`edges` and :meth:`merged`.
    """

    def __init__(self, segments: Iterable[Segment | tuple[int, int]] = ()):
        self._segments = tuple(
            s if isinstance(s, Segment) else Segment(*s) for s in segments
        )

    @property
    def segments(self) -> tuple[Segment, ...]:
        return self._segments

    def as_tuples(self) -> list[tuple[int, int]]:
        """Return the segments as ``(level, duration_ns)`` tuples."""
        return [(s.level, s.duration_ns) for s in self._segments]

    @property
    def duration_ns(self) -> int:
        return sum(s.duration_ns for s in self._segments)

    def __add__(self, other: "Waveform") -> "Waveform":
        if not isinstance(other, Waveform):
            return NotImplemented
        return Waveform(self._segments + other._segments)

    def __eq__(self, other) -> bool:
        return isinstance(other, Waveform) and self._segments == other._segments

    def __repr__(self) -> str:
        return f"Waveform({self.as_tuples()!r})"

    def merged(self) -> "Waveform":
        """Return the waveform with adjacent equal-level segments merged."""
        out: list[list[int]] = []
        for s in self._segments:
            if out and out[-1][0] == s.level:
                out[-1][1] += s.duration_ns
            else:
                out.append([s.level, s.duration_ns])
        return Waveform((level, d) for level, d in out)

    def edges(self, start_ns: int = 0) -> tuple[list[tuple[int, int]], int]:
        """Return ``(edges, end_ns)``.

        ``edges`` is a list of ``(time_ns, level)``: the first entry is the
        level at ``start_ns``, every further entry a level change. ``end_ns``
        is the time at which the waveform ends (TC-GEN-15).
        """
        edges: list[tuple[int, int]] = []
        t = start_ns
        for s in self.merged().segments:
            edges.append((t, s.level))
            t += s.duration_ns
        return edges, t

    def level_at(self, time_ns: int) -> int:
        """Return the level at ``time_ns`` (relative to the waveform start)."""
        if not 0 <= time_ns < self.duration_ns:
            raise ValueError(f"time {time_ns} outside 0..{self.duration_ns - 1}")
        t = 0
        for s in self._segments:
            if time_ns < t + s.duration_ns:
                return s.level
            t += s.duration_ns
        raise AssertionError("unreachable")

    def inverted(self) -> "Waveform":
        """Return the waveform with every level inverted."""
        return Waveform((1 - s.level, s.duration_ns) for s in self._segments)

    def to_pin(self, mapping: str) -> "Waveform":
        """Map the track polarity to the level at the input pin (TC-GEN-16).

        ``ACTIVE_LOW`` inverts every level, ``ACTIVE_HIGH`` keeps it. Which one
        describes the real optocoupler circuit is capture M11.
        """
        if mapping == ACTIVE_LOW:
            return self.inverted()
        if mapping == ACTIVE_HIGH:
            return self
        raise ValueError(f"unknown pin mapping {mapping!r}")

    def truncated(self, at_ns: int) -> "Waveform":
        """Return the part of the waveform before ``at_ns`` (TC-GEN-14)."""
        if not 0 < at_ns <= self.duration_ns:
            raise ValueError(f"truncation time {at_ns} outside 1..{self.duration_ns}")
        out: list[tuple[int, int]] = []
        t = 0
        for s in self._segments:
            if t >= at_ns:
                break
            out.append((s.level, min(s.duration_ns, at_ns - t)))
            t += s.duration_ns
        return Waveform(out)

    def with_glitch(self, at_ns: int, width_ns: int) -> "Waveform":
        """Return the waveform with the level inverted in ``[at_ns, at_ns + width_ns)``.

        The total duration is unchanged (TC-GEN-13). The glitch may span
        existing level changes; each part of it is inverted.
        """
        _check_duration(width_ns)
        end = at_ns + width_ns
        if at_ns < 0 or end > self.duration_ns:
            raise ValueError(
                f"glitch [{at_ns}, {end}) outside the waveform (0..{self.duration_ns})"
            )
        out: list[tuple[int, int]] = []
        t = 0
        for s in self._segments:
            s_end = t + s.duration_ns
            # Split the segment into the parts before, inside and after the glitch.
            for lo, hi, invert in (
                (t, min(s_end, at_ns), False),
                (max(t, at_ns), min(s_end, end), True),
                (max(t, end), s_end, False),
            ):
                if hi > lo:
                    out.append((1 - s.level if invert else s.level, hi - lo))
            t = s_end
        return Waveform(out)
