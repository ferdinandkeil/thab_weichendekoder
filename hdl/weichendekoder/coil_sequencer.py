# SPDX-License-Identifier: Apache-2.0
"""``CoilSequencer``: Coil control: one coil at a time, pulse length, hard limit (S1, S2, S3).

Interface and behaviour: ``interfaces.COIL_SEQUENCER``, ARCHITECTURE.md 5.2,
D-012 to D-016, D-024 to D-026 and D-036. Test cases: TC-COIL.

How it works, in plain words
----------------------------

The module stores **one** coil number (0–15) and an on bit. ``coils`` is
decoded from these two registers: at most one bit can ever be 1 (S1), and the
outputs never depend directly on an incoming command. ``active`` is the on bit.

In every clock cycle the state at the start of the cycle decides (D-036):

1. **Command with ``all_off`` = 1** or **off command** (``activate`` = 0, any
   turnout of the block): the running coil goes off (D-012, D-014). Without a
   running coil nothing happens.
2. **Activate command for the coil that is on**: ignored, the pulse runs on
   unchanged and both timers continue (D-013).
3. **Activate command otherwise**: the coil is switched on, a running other
   coil is switched off in the same step (D-015). The pulse duration is taken
   from ``pulse_len`` now (D-016); a value outside 5–100 acts like the default
   (D-025). Both timers start afresh.
4. **No command, or an ignored one**: while a coil is on, the pulse ends at
   the (T + 1)-th ``tick_1ms`` after the switch-on, T = pulse duration in ms
   (more than T ms, at most T + 1 ms, D-036); it also ends when the hard limit
   is reached.

Every change shows on ``coils`` one cycle after its cause (D-036).

**Hard limit (S2, D-024, D-026).** A separate counter counts clock cycles from
the switch-on, independent of ``tick_1ms``. It is not restarted by an ignored
repetition. A coil switched on by a command in cycle *c* is off at the latest
from cycle *c* + ``MAX_PULSE_CYCLES`` + 1. In the last cycle in which the coil
is on, ``diag`` offers one ``COIL_TIMEOUT`` event with the coil number; this
event is offered whenever the limit is reached, also if a command arrives in
the same cycle (D-036). The limit is not configurable and has no input that
could switch it off.

Safe state after reset (S3): the on bit is 0, so all coils are off; ``active``
= 0; no diagnostic event. The reset of ``sync`` is asserted asynchronously
(D-008), so the coils go off without a clock edge.
"""

from amaranth import Cat, Const, Module, Mux, Signal
from amaranth.lib import wiring

from . import interfaces, timing
from .interfaces import COIL_COUNT, DiagKind

# Valid range and default of ``pulse_len`` in units of CONFIG_TIME_STEP_MS
# (D-016, D-017, D-025).
_PULSE_LEN_MIN = timing.PULSE_MS_MIN // timing.CONFIG_TIME_STEP_MS
_PULSE_LEN_MAX = timing.PULSE_MS_MAX // timing.CONFIG_TIME_STEP_MS
_PULSE_LEN_DEFAULT = timing.PULSE_MS_DEFAULT // timing.CONFIG_TIME_STEP_MS
# Width of the coil number in ``DiagEvent.data`` (``interfaces.DiagEvent``).
_COIL_NUMBER_BITS = 4
_DIAG_DATA_BITS = 16


class CoilSequencer(wiring.Component):
    """Coil control: one coil at a time, pulse length, hard limit (S1, S2, S3)."""

    def __init__(self):
        super().__init__(interfaces.COIL_SEQUENCER)

    def elaborate(self, platform):
        if (1 << _COIL_NUMBER_BITS) < COIL_COUNT:
            raise ValueError("coil number does not fit into DiagEvent.data[3:0]")

        m = Module()

        # ------------------------------------------------------------ state
        on = Signal()
        coil = Signal(range(COIL_COUNT))
        # tick_1ms strobes still to come before the pulse may end; at 0 the
        # next tick ends the pulse (that is the (T + 1)-th tick).
        remaining = Signal(range(timing.PULSE_MS_MAX + 1))
        # Clock cycles the coil has been on, 1 in the first on cycle.
        on_cycles = Signal(range(timing.MAX_PULSE_CYCLES + 1))

        # ---------------------------------------------------------- outputs
        m.d.comb += [
            self.coils.eq(Mux(on, Const(1, COIL_COUNT) << coil, 0)),
            self.active.eq(on),
        ]

        # ----------------------------------------------------------- inputs
        cmd = self.local.payload
        new_coil = Signal(range(COIL_COUNT))
        m.d.comb += new_coil.eq(Cat(cmd.position, cmd.index))

        pulse_len_ok = ((self.pulse_len >= _PULSE_LEN_MIN)
                        & (self.pulse_len <= _PULSE_LEN_MAX))
        pulse_len = Signal(range(_PULSE_LEN_MAX + 1))
        m.d.comb += pulse_len.eq(Mux(pulse_len_ok, self.pulse_len, _PULSE_LEN_DEFAULT))

        hard_limit = Signal()
        normal_end = Signal()
        m.d.comb += [
            # ``>=`` instead of ``==``: on_cycles never passes the limit in
            # normal operation, but if it were ever disturbed to a larger
            # value, the coil would still be switched off at once (S2).
            hard_limit.eq(on & (on_cycles >= timing.MAX_PULSE_CYCLES)),
            normal_end.eq(on & self.tick_1ms & (remaining == 0)),
        ]

        switch_off = self.local.valid & (cmd.all_off | ~cmd.activate)
        repeat = on & (new_coil == coil)
        switch_on = self.local.valid & ~cmd.all_off & cmd.activate & ~repeat

        # ------------------------------------------------------------ logic
        with m.If(switch_off):
            m.d.sync += on.eq(0)
        with m.Elif(switch_on):
            m.d.sync += [
                on.eq(1),
                coil.eq(new_coil),
                remaining.eq(pulse_len * timing.CONFIG_TIME_STEP_MS),
                on_cycles.eq(1),
            ]
        with m.Elif(hard_limit | normal_end):
            m.d.sync += on.eq(0)
        with m.Elif(on):
            m.d.sync += on_cycles.eq(on_cycles + 1)
            with m.If(self.tick_1ms):
                m.d.sync += remaining.eq(remaining - 1)

        # ------------------------------------------------------------- diag
        diag = self.diag.payload
        m.d.comb += [
            self.diag.valid.eq(hard_limit),
            diag.kind.eq(DiagKind.COIL_TIMEOUT),
            diag.data.eq(Cat(coil, Const(0, _DIAG_DATA_BITS - _COIL_NUMBER_BITS))),
        ]

        return m
