# SPDX-License-Identifier: Apache-2.0
"""``ShiftOut``: Drives the two chained 74HCT595 and the direct coil pins.

Interface and behaviour: ``interfaces.SHIFT_OUT``, ARCHITECTURE.md 5.2,
D-023 and D-041. Test cases: TC-SR-01 to TC-SR-10 in ``docs/test_cases.md``.

What the module does, in plain words (P = ``timing.SR_CLK_PHASE_CYCLES``,
M = ``timing.SR_TRANSFER_CYCLES_MAX``, N = ``interfaces.COIL_COUNT`` = 16):

* **Transfer.** A transfer copies the 16 coil bits into the two 595. In the
  clock edge that starts it, the module takes a snapshot of ``coils``. Then it
  sends the snapshot bit by bit, ``coils[15]`` first: for each bit,
  ``sr_data`` is set while ``sr_clk`` is low (P cycles), then ``sr_clk`` is
  high (P cycles); the 595 takes the bit on that rising edge. After the 16th
  bit, ``sr_clk`` goes low and ``sr_latch`` is high for exactly one cycle; on
  that rising edge the 595 copy the bits to their outputs. ``coils[0]`` ends
  up at QA of the first 595, ``coils[15]`` at QH of the second.
* **Direct pins.** ``direct`` shows bits 3–0 of the latched word. It changes
  in the same clock cycle in which ``sr_latch`` rises, so the direct pins and
  the 595 outputs switch together and never show two different coils (S1).
* **Duration.** The cycle after the cause starts the first low phase; the
  16 bits take 2 · P · 16 cycles; the latch pulse comes in the next cycle. So
  the latch pulse comes exactly M − 1 cycles after the cause, if no transfer
  was running (D-041 item 5).
* **Causes.** A transfer starts only if there is a cause (D-041 item 2):
  the first cycle after reset (D-041 item 3), a ``tick_1ms`` (refresh for the
  external watchdog, D-023 item 3), or ``coils`` different from the latched
  word (D-023 item 2). A cause that comes while a transfer runs is handled
  as follows: a ``tick_1ms`` is remembered and starts the next transfer right
  after the latch pulse (D-041 item 1); a change of ``coils`` is noticed
  after the latch pulse, because ``coils`` then differs from the newly
  latched word. The snapshot is never changed during a transfer, so a word
  mixed from two values of ``coils`` is never latched.
* **Back to back.** The latch cycle already counts as "no transfer
  running": if a cause is present in it, the next transfer starts with the
  next clock edge.

How it is built:

* One 16-bit register ``word`` holds the snapshot. For each bit sent it is
  rotated by one place (the bit leaving at the top comes back in at the
  bottom), and ``sr_data`` is its top bit. After 16 rotations it holds the
  snapshot again. So between transfers ``word`` is exactly the latched word,
  and no second 16-bit register is needed for the comparison with ``coils``.
* ``busy`` is 1 while bits are sent; ``bit`` counts the bits sent so far;
  ``phase`` counts the cycles within one ``sr_clk`` phase (it has no bits
  when P = 1).
* ``pending`` remembers a cause that cannot start a transfer at once. It is 1
  after reset, which makes the first transfer start in the first cycle after
  reset.
* ``sr_clk``, ``sr_latch`` and ``direct`` are registers, and ``sr_data`` is
  the output of a register, so the pins never show combinational glitches.

Safe state after reset: ``sr_data``, ``sr_clk``, ``sr_latch`` and ``direct``
are 0, no transfer is running, ``word`` is 0 (the board's watchdog keeps the
595 outputs off until the first latch pulse, D-023 item 4), and ``pending``
is 1, so the first transfer starts right after the release of reset.
"""

from amaranth import Cat, Module, Signal
from amaranth.lib import wiring

from . import interfaces, timing


class ShiftOut(wiring.Component):
    """Drives the two chained 74HCT595 and the direct coil pins."""

    def __init__(self):
        super().__init__(interfaces.SHIFT_OUT)

    def elaborate(self, platform):
        # A phase of sr_clk needs at least one cycle. Raised explicitly
        # instead of ``assert``, which ``python -O`` removes.
        if timing.SR_CLK_PHASE_CYCLES < 1:
            raise ValueError(
                f"timing.SR_CLK_PHASE_CYCLES = {timing.SR_CLK_PHASE_CYCLES}: "
                "each sr_clk phase needs at least one clock cycle"
            )

        m = Module()

        width = interfaces.COIL_COUNT

        # Snapshot of coils; between transfers equal to the latched word.
        word = Signal(width)
        # 1 while bits are being sent (from the first low phase of sr_clk
        # to the last high phase).
        busy = Signal()
        # Number of bits already sent in this transfer: 0 … width - 1.
        bit = Signal(range(width))
        # Cycles already spent in the current sr_clk phase: 0 … P - 1.
        phase = Signal(range(timing.SR_CLK_PHASE_CYCLES))
        # A cause that has not started a transfer yet. 1 after reset, so the
        # first transfer starts in the first cycle after reset (D-041 item 3).
        pending = Signal(init=1)

        # word rotated by one place towards the top bit: the bit just sent
        # (word[-1]) comes back in at the bottom.
        rotated = Cat(word[-1], word[:-1])

        last_phase_cycle = phase == timing.SR_CLK_PHASE_CYCLES - 1
        last_bit = bit == width - 1

        m.d.comb += self.sr_data.eq(word[-1])

        # sr_latch is 1 only in the cycle after it was set below.
        m.d.sync += self.sr_latch.eq(0)

        with m.If(busy):
            # A tick during a transfer is remembered (D-041 item 1).
            with m.If(self.tick_1ms):
                m.d.sync += pending.eq(1)

            with m.If(~last_phase_cycle):
                m.d.sync += phase.eq(phase + 1)
            with m.Else():
                m.d.sync += phase.eq(0)
                with m.If(~self.sr_clk):
                    # End of a low phase: rising edge, the 595 takes sr_data.
                    m.d.sync += self.sr_clk.eq(1)
                with m.Else():
                    # End of a high phase: falling edge, next bit to sr_data.
                    m.d.sync += [
                        self.sr_clk.eq(0),
                        word.eq(rotated),
                    ]
                    with m.If(last_bit):
                        # After 16 rotations word holds the snapshot again.
                        # Latch it: the 595 outputs and direct switch in the
                        # same cycle (D-023 item 1, S1).
                        m.d.sync += [
                            busy.eq(0),
                            bit.eq(0),
                            self.sr_latch.eq(1),
                            self.direct.eq(rotated[:len(self.direct)]),
                        ]
                    with m.Else():
                        m.d.sync += bit.eq(bit + 1)
        with m.Else():
            # No transfer running (also in the latch cycle): start one if
            # there is a cause (D-023 items 2, 3; D-041 items 2, 3).
            with m.If(pending | self.tick_1ms | (self.coils != word)):
                m.d.sync += [
                    word.eq(self.coils),
                    busy.eq(1),
                    pending.eq(0),
                ]

        return m
