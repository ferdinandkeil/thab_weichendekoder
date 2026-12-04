# SPDX-License-Identifier: Apache-2.0
"""``StatusLed``: Status LED with four modes (D-020).

Interface and behaviour: ``interfaces.STATUS_LED``, ARCHITECTURE.md 5.2,
D-020, D-025 and D-044 in ``docs/decisions.md``. Test cases: area LED in
``docs/test_cases.md``.

Behaviour:

* Command path: ``cmd_out`` = ``cmd_in`` (``valid`` and payload) in the same
  cycle, in every mode (D-025). This is a plain connection.
* An event depends on ``led_mode`` in its own cycle: ``COMMAND`` every
  element on ``cmd_in`` (also ``all_off``), ``PACKET`` ``debug.packet_ok``,
  ``ERROR`` ``debug.error``; ``COIL`` has no events.
* Light time (D-044): an event loads a counter with ``LED_BLINK_MS`` + 1;
  every later ``tick_1ms`` counts it down to 0 (a tick in the event cycle is
  not counted, because the load wins). Every event reloads it.
* ``led`` is a register: in mode ``COIL`` it takes ``coil_active``, otherwise
  "counter not 0" of the new counter value. So the LED is on from the cycle
  after an event up to and including the cycle of the
  (``LED_BLINK_MS`` + 1)-th tick after it.

Safe state after reset: LED off, no light time running.
"""

from amaranth import Module, Mux, Signal
from amaranth.lib import wiring

from . import interfaces, timing
from .interfaces import LedMode

#: Number of ``tick_1ms`` a light time lasts (D-044).
_LIGHT_TICKS = timing.LED_BLINK_MS + 1


class StatusLed(wiring.Component):
    """Status LED with four modes (D-020)."""

    def __init__(self):
        super().__init__(interfaces.STATUS_LED)

    def elaborate(self, platform):
        m = Module()

        # Command path: unchanged and without delay.
        m.d.comb += [
            self.cmd_out.valid.eq(self.cmd_in.valid),
            self.cmd_out.payload.eq(self.cmd_in.payload),
        ]

        event = Signal()
        with m.Switch(self.led_mode):
            with m.Case(LedMode.COMMAND):
                m.d.comb += event.eq(self.cmd_in.valid)
            with m.Case(LedMode.PACKET):
                m.d.comb += event.eq(self.debug.packet_ok)
            with m.Case(LedMode.ERROR):
                m.d.comb += event.eq(self.debug.error)
            # LedMode.COIL: no events.

        remaining = Signal(range(_LIGHT_TICKS + 1))
        remaining_next = Signal.like(remaining)
        m.d.comb += remaining_next.eq(remaining)
        with m.If(event):
            m.d.comb += remaining_next.eq(_LIGHT_TICKS)
        with m.Elif(self.tick_1ms & (remaining != 0)):
            m.d.comb += remaining_next.eq(remaining - 1)

        m.d.sync += [
            remaining.eq(remaining_next),
            self.led.eq(Mux(self.led_mode == LedMode.COIL,
                            self.coil_active, remaining_next != 0)),
        ]
        return m
