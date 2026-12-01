# SPDX-License-Identifier: Apache-2.0
"""Test signal generator for DCC and Märklin-Motorola (issue #19).

Pure Python, independent of the HDL sources (ARCHITECTURE.md 7.3). It produces
waveforms of the track polarity with integer nanosecond durations:

- :mod:`siggen.waveform`: waveforms, edge lists, glitches, truncation and the
  mapping to the level at the input pin
- :mod:`siggen.dcc`: DCC bits and packets [RCN-210, RCN-211, RCN-213]
- :mod:`siggen.mm`: MM pulses, trits and solenoid packets (secondary sources)

The expected behaviour is specified by the test cases TC-GEN-* in
``docs/test_cases.md``.
"""

from . import dcc, mm
from .waveform import ACTIVE_HIGH, ACTIVE_LOW, Segment, Waveform

__all__ = ["dcc", "mm", "Segment", "Waveform", "ACTIVE_HIGH", "ACTIVE_LOW"]
