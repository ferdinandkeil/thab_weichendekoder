# SPDX-License-Identifier: Apache-2.0
"""Waveforms: sequences of constant-level segments with integer durations.

A waveform describes the track polarity over time. Level 1 is the positive and
level 0 the negative polarity (see ``docs/test_cases.md``, section GEN). All
durations and times are integer nanoseconds, so that tolerance limits of a few
microseconds are represented exactly. Levels must be the integers 0 or 1;
``True``, ``1.0`` and similar values are rejected.

Test cases: TC-GEN-13 to TC-GEN-16, TC-GEN-18, TC-GEN-29.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

__all__ = ["Segment", "Waveform", "ACTIVE_HIGH", "ACTIVE_LOW"]

#: Pin mapping: the input pin shows the track polarity unchanged.
ACTIVE_HIGH = "active_high"
#: Pin mapping: the input pin shows the inverted track polarity.
ACTIVE_LOW = "active_low"


def is_int(value) -> bool:
    """True for a plain integer; ``bool`` and ``float`` values are not accepted."""
    return type(value) is int


def check_flag(name: str, value) -> bool:
    """Accept only ``True`` or ``False``, so that ``0`` is not read as a bit value."""
    if type(value) is not bool:
        raise ValueError(f"{name} must be True or False, got {value!r}")
    return value


def _check_level(level) -> int:
    if not is_int(level) or level not in (0, 1):
        raise ValueError(f"level must be the integer 0 or 1, got {level!r}")
    return level


def _check_duration(duration_ns) -> int:
    if not is_int(duration_ns):
        raise ValueError(f"duration must be an integer number of ns, got {duration_ns!r}")
    if duration_ns <= 0:
        raise ValueError(f"duration must be positive, got {duration_ns}")
    return duration_ns


def _check_time(name: str, time_ns) -> int:
    if not is_int(time_ns):
        raise ValueError(f"{name} must be an integer number of ns, got {time_ns!r}")
    return time_ns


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

    @classmethod
    def _from_segments(cls, segments: tuple[Segment, ...]) -> "Waveform":
        """Build a waveform from already validated segments."""
        w = cls.__new__(cls)
        w._segments = segments
        return w

    @classmethod
    def concat(cls, waveforms: Iterable["Waveform"]) -> "Waveform":
        """Join many waveforms in one step (TC-GEN-29).

        Gives the same result as joining them one after the other with ``+``,
        but in linear time, for the long sequences of the safety tests.
        """
        segments: list[Segment] = []
        for w in waveforms:
            if not isinstance(w, Waveform):
                raise TypeError(f"can only join waveforms, got {type(w).__name__}")
            segments.extend(w._segments)
        return cls._from_segments(tuple(segments))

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
        return Waveform._from_segments(self._segments + other._segments)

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
        """Return ``(edges, end_ns)`` (TC-GEN-15).

        ``edges`` is a list of ``(time_ns, level)``. The first entry is the
        level at ``start_ns``; it is not necessarily an edge, because the level
        before the waveform is unknown. Every further entry is a level change.
        The last level holds until ``end_ns``; there is no entry at ``end_ns``.
        So the second half of the last bit of a DCC packet is closed only by
        whatever signal the caller appends after it.

        ``start_ns`` must be a non-negative integer.
        """
        _check_time("start time", start_ns)
        if start_ns < 0:
            raise ValueError(f"start time must not be negative, got {start_ns}")
        edges: list[tuple[int, int]] = []
        t = start_ns
        for s in self.merged().segments:
            edges.append((t, s.level))
            t += s.duration_ns
        return edges, t

    def _edge_times(self) -> set[int]:
        """Times of the level changes inside the waveform (not 0 and not the end)."""
        edges, _ = self.edges()
        return {t for t, _ in edges[1:]}

    def level_at(self, time_ns: int) -> int:
        """Return the level at ``time_ns`` (relative to the waveform start)."""
        _check_time("time", time_ns)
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
        _check_time("truncation time", at_ns)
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

    def with_glitch(self, at_ns: int, width_ns: int, *, allow_edge: bool = False) -> "Waveform":
        """Return the waveform with the level inverted in ``[at_ns, at_ns + width_ns)``.

        The total duration is unchanged (TC-GEN-13). A glitch may span an
        existing level change; each part of it is inverted, which adds edges.

        A glitch that starts or ends exactly on an existing level change does
        not add a pulse: it moves that edge, or removes edges. That is a
        change of a half-bit duration, not an interference pulse, so it is
        rejected unless ``allow_edge=True`` (TC-GEN-18). ``allow_edge`` must be
        ``True`` or ``False``.

        Only edges inside the waveform are checked. The level before and after
        the waveform is unknown, so a glitch at its very start or end is
        accepted, but after joining it may move the edge at the junction.
        Insert glitches into the joined signal, after all packets have been
        put together (TC-GEN-13).
        """
        _check_time("glitch start", at_ns)
        _check_duration(width_ns)
        check_flag("allow_edge", allow_edge)
        end = at_ns + width_ns
        if at_ns < 0 or end > self.duration_ns:
            raise ValueError(
                f"glitch [{at_ns}, {end}) outside the waveform (0..{self.duration_ns})"
            )
        if not allow_edge:
            on_edge = self._edge_times() & {at_ns, end}
            if on_edge:
                raise ValueError(
                    f"glitch [{at_ns}, {end}) starts or ends on the edge at "
                    f"{sorted(on_edge)} ns and would move it instead of adding a "
                    "pulse; pass allow_edge=True if that is intended"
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
