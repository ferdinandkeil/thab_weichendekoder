# SPDX-License-Identifier: Apache-2.0
"""``AddressFilter``: Forwards commands for this decoder's block as local commands.

Interface and behaviour: ``interfaces.ADDRESS_FILTER``, ARCHITECTURE.md 5.2
and D-040 in ``docs/decisions.md``. Test cases: area AF in
``docs/test_cases.md``.

Behaviour:

* The decoder serves one block of 8 turnouts, selected by ``block`` (0–63):
  turnouts ``block × 8`` to ``block × 8 + 7``. A command on ``cmd`` is for
  this block if ``turnout // 8 = block``. All 11 bits of ``turnout`` are
  compared, so turnouts 512–2047 belong to no block and never reach a coil
  (S1, S4).
* A command for the block becomes one local command: ``index`` =
  ``turnout mod 8`` (the local turnout 0–7), ``position`` and ``activate``
  unchanged, ``all_off`` = 0.
* A command with ``all_off`` = 1 (DCC reset packet, D-012) is forwarded for
  every block, with ``index``, ``position`` and ``activate`` = 0, whatever
  its other fields hold.
* Every other command is dropped. ``proto`` does not matter.
* Timing: a command offered on ``cmd`` in clock cycle *c* is offered on
  ``local`` in cycle *c* + 1 (one register stage). ``block`` is read in cycle
  *c*. Commands in consecutive cycles give elements in consecutive cycles;
  none is lost, merged or repeated.
* Only cycles with ``cmd.valid`` = 1 count; the payload in other cycles is
  ignored.

Safe state after reset: no element on ``local``. A command offered while
reset is active is dropped.
"""

from amaranth import Module
from amaranth.lib import wiring

from . import interfaces


class AddressFilter(wiring.Component):
    """Forwards commands for this decoder's block as local commands."""

    def __init__(self):
        super().__init__(interfaces.ADDRESS_FILTER)

    def elaborate(self, platform):
        cmd = self.cmd.payload
        local = self.local.payload

        # The local index is the low part of the turnout number; the rest of
        # the turnout number is the block. Both widths follow from the
        # contract. Raised explicitly instead of ``assert``, which
        # ``python -O`` removes.
        index_bits = len(local.index)
        if 1 << index_bits != interfaces.TURNOUTS_PER_BLOCK:
            raise ValueError(
                f"LocalCommand.index has {index_bits} bits, but a block has "
                f"{interfaces.TURNOUTS_PER_BLOCK} turnouts"
            )

        m = Module()

        # Block test over all bits of the turnout number (D-040): the upper
        # turnout bits (8 bits) are compared numerically with the 6-bit
        # ``block``, so turnouts of 512 and above never match.
        for_block = cmd.turnout[index_bits:] == self.block

        # One register stage: everything below is taken over at the clock
        # edge and offered in the next cycle. After reset ``local.valid`` is 0
        # (the reset value of the stream signature), so no element is offered.
        m.d.sync += self.local.valid.eq(self.cmd.valid & (for_block | cmd.all_off))

        with m.If(cmd.all_off):
            # D-012, LocalCommand contract: with all_off the other fields are 0.
            m.d.sync += [
                local.index.eq(0),
                local.position.eq(0),
                local.activate.eq(0),
                local.all_off.eq(1),
            ]
        with m.Else():
            m.d.sync += [
                local.index.eq(cmd.turnout[:index_bits]),
                local.position.eq(cmd.position),
                local.activate.eq(cmd.activate),
                local.all_off.eq(0),
            ]

        return m
