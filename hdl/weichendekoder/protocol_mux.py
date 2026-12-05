# SPDX-License-Identifier: Apache-2.0
"""``ProtocolMux``: Merges both receivers and discards repetitions (D-018).

Interface and behaviour: ``interfaces.PROTOCOL_MUX`` and ARCHITECTURE.md 5.2.
The exact timing is fixed by D-034 (A1–A3 and the system rule on reset) in
``docs/decisions.md``. Cycle c0 is the cycle of the last received element,
c1 the cycle of a new one. W is the effective value of
``repeat_window`` and W_ms = W × ``CONFIG_TIME_STEP_MS``.

Behaviour:

* Selection: if ``dcc_cmd.valid`` = 1, the DCC element is received;
  otherwise, if ``mm_cmd.valid`` = 1, the MM element. If both are valid in
  the same cycle, the MM element is not received: it is not passed on, not
  remembered and does not restart the window.
* A received element is a repetition if ``turnout``, ``position``,
  ``activate`` and ``all_off`` equal those of the last received element
  (``proto`` is not compared) and n ≤ W_ms, where n is the number of cycles c
  with c0 < c < c1 and ``tick_1ms`` = 1 (D-034, A2). With ``TickGen`` running
  (one strobe every P = ``TICK_1US_CYCLES`` × ``TICK_1MS_TICKS_1US`` cycles,
  2000 at 2 MHz, D-031), an identical element is always
  discarded if c1 − c0 ≤ W_ms × P + 1 cycles and never if
  c1 − c0 ≥ (W_ms + 1) × P + 1 cycles; in between, the phase of the strobe
  decides. So every repetition up to W_ms ms is discarded, and the
  uncertainty is less than 1 ms and lies entirely above W_ms.
* A repetition is discarded. Every other received element appears unchanged,
  ``proto`` included, on ``cmd`` in the same cycle (D-034, A1).
* Every received element, passed on or discarded, becomes the last received
  element and restarts the window.
* W is the value of ``repeat_window`` in cycle c1 (D-034, A3). A value
  outside the valid range (only 0 on the 6-bit port) acts like the default
  (D-025).
* The time since the last element stops counting above the largest window,
  so an identical element after an arbitrarily long gap is always passed on.

Reset: system rule of D-034 (replaces A4): senders emit no element on a
stream while reset is active, so ``ProtocolMux``, as a pass-through module,
has no reset gating of its own. While reset is active, ``last`` and the
window counter are held at their reset values, so nothing is remembered.
Safe state after reset: no remembered element; the first element after reset
is always passed on.
"""

from amaranth import Cat, Module, Signal
from amaranth.lib import wiring

from . import interfaces, timing


def _steps(ms: int, what: str) -> int:
    """``ms`` in units of ``CONFIG_TIME_STEP_MS`` (must divide exactly)."""
    if ms % timing.CONFIG_TIME_STEP_MS:
        raise ValueError(
            f"timing.{what} = {ms} ms is not a multiple of "
            f"CONFIG_TIME_STEP_MS = {timing.CONFIG_TIME_STEP_MS} ms"
        )
    return ms // timing.CONFIG_TIME_STEP_MS


def _key(command):
    """The fields compared for repetitions: all except ``proto`` (D-018)."""
    return Cat(command.turnout, command.position, command.activate, command.all_off)


class ProtocolMux(wiring.Component):
    """Merges both receivers and discards repetitions (D-018)."""

    def __init__(self):
        super().__init__(interfaces.PROTOCOL_MUX)

    def elaborate(self, platform):
        # Raised explicitly instead of ``assert``, which ``python -O`` removes.
        window_min = _steps(timing.REPEAT_WINDOW_MS_MIN, "REPEAT_WINDOW_MS_MIN")
        window_max = _steps(timing.REPEAT_WINDOW_MS_MAX, "REPEAT_WINDOW_MS_MAX")
        window_default = _steps(timing.REPEAT_WINDOW_MS_DEFAULT, "REPEAT_WINDOW_MS_DEFAULT")

        m = Module()

        # Selection: DCC before MM; a simultaneous MM element is ignored
        # completely (interfaces.PROTOCOL_MUX).
        received = Signal()
        command = Signal(interfaces.AccessoryCommand)
        m.d.comb += received.eq(self.dcc_cmd.valid | self.mm_cmd.valid)
        with m.If(self.dcc_cmd.valid):
            m.d.comb += command.eq(self.dcc_cmd.payload)
        with m.Else():
            m.d.comb += command.eq(self.mm_cmd.payload)

        # Effective window in ms (D-025: outside the valid range -> default).
        # D-034, A3: the value of ``repeat_window`` in the cycle of the new
        # element counts; a change acts at once, also on a window that is
        # already running.
        window = Signal(range(window_max + 1))
        with m.If((self.repeat_window >= window_min) & (self.repeat_window <= window_max)):
            m.d.comb += window.eq(self.repeat_window)
        with m.Else():
            m.d.comb += window.eq(window_default)
        window_ms = window * timing.CONFIG_TIME_STEP_MS

        # ``age`` counts the tick_1ms strobes since the last received element
        # and stops at ``expired``, which is above every possible window, so
        # it never wraps (an old element must never look recent again). It is
        # ``expired`` after reset, so the first element always passes; the
        # reset value of ``last`` then does not matter.
        expired = timing.REPEAT_WINDOW_MS_MAX + 1
        age = Signal(range(expired + 1), init=expired)
        last = Signal(len(_key(command)))

        # D-034, A2: ``age`` in cycle c1 holds the strobes in the cycles
        # strictly between c0 and c1 (a strobe in c0 is overridden by
        # the restart below, one in c1 is not yet counted). "At most W_ms ago"
        # is taken as n <= W_ms, so every repetition up to W_ms ms is
        # discarded and the uncertainty of one tick lies above W_ms.
        repetition = Signal()
        m.d.comb += repetition.eq((_key(command) == last) & (age <= window_ms))

        # D-034, A1: a passed element appears on ``cmd`` in the same cycle as
        # at the input (no register, like StatusLed).
        # D-034, system rule (replaces A4): senders emit no element while
        # reset is active, so the output needs no reset gating here.
        m.d.comb += [
            self.cmd.valid.eq(received & ~repetition),
            self.cmd.payload.eq(command),
        ]

        # Every received element, passed on or discarded, becomes the last
        # one and restarts the window (D-018).
        with m.If(received):
            m.d.sync += [
                last.eq(_key(command)),
                age.eq(0),
            ]
        with m.Elif(self.tick_1ms & (age != expired)):
            m.d.sync += age.eq(age + 1)

        return m
