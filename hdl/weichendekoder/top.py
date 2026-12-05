# SPDX-License-Identifier: Apache-2.0
"""Top-level module ``tt_um_ferdinandkeil_weichendekoder``.

Pin assignment (ARCHITECTURE.md 5.3) and connections between the modules
(ARCHITECTURE.md 3 and 5.2), nothing else (ARCHITECTURE.md 4.4). The port
signature is the fixed Tiny Tapeout user-module interface ``interfaces.TOP``.

Reset (D-008): the ``sync`` domain is reset asynchronously as soon as
``rst_n`` goes low and released synchronously to ``clk``. Amaranth's
``ResetSynchronizer`` provides this; it is the only element in ``Top`` that is
not a plain connection (issue #54).

The Soll-stage modules ``MmReceiver`` and ``DiagUart`` are included through
the parameters ``mm`` and ``uart`` (ARCHITECTURE.md 4.4). Without
``MmReceiver``, ``ProtocolMux.mm_cmd`` never carries an element and
``DebugMux.select_mm`` is 0; without ``DiagUart``, ``uio[4]`` stays at the UART
idle level 1. ``ena`` is not used: the design runs whenever it gets a clock.
"""

from amaranth import Cat, ClockDomain, ClockSignal, Const, Module
from amaranth.lib import wiring
from amaranth.lib.cdc import ResetSynchronizer

from . import interfaces
from .address_filter import AddressFilter
from .coil_sequencer import CoilSequencer
from .config_spi import ConfigSpi
from .dcc_receiver import DccReceiver
from .debug_mux import DebugMux
from .diag_uart import DiagUart
from .input_sync import InputSync
from .mm_receiver import MmReceiver
from .protocol_mux import ProtocolMux
from .shift_out import ShiftOut
from .status_led import StatusLed
from .tick_gen import TickGen

#: Verilog module name required by Tiny Tapeout (``tt_um_`` + GitHub user + project).
TOP_NAME = "tt_um_ferdinandkeil_weichendekoder"

#: ``uio`` pins driven by the design (ARCHITECTURE.md 5.3): ``uio[1..3]`` debug
#: signals and ``uio[4]`` UART TX. ``uio[0]`` and ``uio[5..7]`` are inputs.
UIO_OUTPUT_ENABLE = 0b0001_1110


class Top(wiring.Component):
    """Top module: pin assignment and connections only.

    ``mm`` and ``uart`` include the Soll-stage modules ``MmReceiver`` and
    ``DiagUart``.
    """

    def __init__(self, *, mm=True, uart=False):  # MEASUREMENT ONLY: mm=True
        self._mm = mm
        self._uart = uart
        super().__init__(interfaces.TOP)

    def elaborate(self, platform):
        m = Module()

        # Single clock domain "sync"; reset asserted asynchronously, released
        # synchronously (D-008).
        m.domains.sync = ClockDomain("sync", async_reset=True)
        m.d.comb += ClockSignal("sync").eq(self.clk)
        m.submodules.reset_sync = ResetSynchronizer(~self.rst_n, domain="sync")

        m.submodules.tick_gen = tick_gen = TickGen()
        m.submodules.config_spi = config_spi = ConfigSpi()
        m.submodules.input_sync = input_sync = InputSync()
        m.submodules.dcc_receiver = dcc = DccReceiver()
        m.submodules.protocol_mux = protocol_mux = ProtocolMux()
        m.submodules.status_led = status_led = StatusLed()
        m.submodules.address_filter = address_filter = AddressFilter()
        m.submodules.coil_sequencer = coil_sequencer = CoilSequencer()
        m.submodules.shift_out = shift_out = ShiftOut()
        m.submodules.debug_mux = debug_mux = DebugMux()

        config = config_spi.config

        m.d.comb += [
            # Configuration word from the RP2350 (uio[5..7]).
            config_spi.sck.eq(self.uio_in[5]),
            config_spi.mosi.eq(self.uio_in[6]),
            config_spi.cs_n.eq(self.uio_in[7]),
            # Track input.
            input_sync.raw.eq(self.ui_in[0]),
            input_sync.glitch_cycles.eq(config.glitch_cycles),
            # DCC receiver.
            dcc.track.eq(input_sync.track),
            dcc.tick_1us.eq(tick_gen.tick_1us),
            dcc.dcc_offset.eq(self.ui_in[1]),
            # Repetition filter.
            protocol_mux.tick_1ms.eq(tick_gen.tick_1ms),
            protocol_mux.repeat_window.eq(config.repeat_window),
            # Status LED (in the command path).
            status_led.coil_active.eq(coil_sequencer.active),
            status_led.tick_1ms.eq(tick_gen.tick_1ms),
            status_led.led_mode.eq(config.led_mode),
            # Address filter.
            address_filter.block.eq(self.ui_in[2:8]),  # ui_in[7:2]
            # Coil sequencer.
            coil_sequencer.tick_1ms.eq(tick_gen.tick_1ms),
            coil_sequencer.pulse_len.eq(config.pulse_len),
            # Shift register output.
            shift_out.coils.eq(coil_sequencer.coils),
            shift_out.tick_1ms.eq(tick_gen.tick_1ms),
        ]

        # Command path: DCC (and MM) -> ProtocolMux -> StatusLed ->
        # AddressFilter -> CoilSequencer.
        wiring.connect(m, dcc.cmd, protocol_mux.dcc_cmd)
        wiring.connect(m, protocol_mux.cmd, status_led.cmd_in)
        wiring.connect(m, status_led.cmd_out, address_filter.cmd)
        wiring.connect(m, address_filter.local, coil_sequencer.local)

        # Debug signals: DCC (and MM) -> DebugMux -> StatusLed and uio[1..3].
        m.d.comb += [
            debug_mux.dcc_debug.eq(dcc.debug),
            status_led.debug.eq(debug_mux.debug),
        ]

        if self._mm:
            m.submodules.mm_receiver = mm = MmReceiver()
            m.d.comb += [
                mm.track.eq(input_sync.track),
                mm.tick_1us.eq(tick_gen.tick_1us),
                mm.mm_enable.eq(self.uio_in[0]),
                debug_mux.select_mm.eq(self.uio_in[0]),
            ]
            wiring.connect(m, mm.cmd, protocol_mux.mm_cmd)
            m.d.comb += debug_mux.mm_debug.eq(mm.debug)
        # Without MmReceiver, mm_cmd, mm_debug and select_mm keep their
        # reset value 0 (ARCHITECTURE.md 4.4).

        if self._uart:
            m.submodules.diag_uart = diag_uart = DiagUart()
            wiring.connect(m, coil_sequencer.diag, diag_uart.coil_diag)
            wiring.connect(m, dcc.diag, diag_uart.dcc_diag)
            if self._mm:
                wiring.connect(m, mm.diag, diag_uart.mm_diag)
            uart_tx = diag_uart.tx
        else:
            uart_tx = Const(1)  # UART idle level (ARCHITECTURE.md 5.3)

        debug = debug_mux.debug
        m.d.comb += [
            self.uo_out.eq(Cat(
                shift_out.sr_data,   # uo_out[0]
                shift_out.sr_clk,    # uo_out[1]
                shift_out.sr_latch,  # uo_out[2]
                status_led.led,      # uo_out[3]
                shift_out.direct,    # uo_out[7:4]
            )),
            self.uio_out.eq(Cat(
                Const(0),         # uio[0]: input mm_enable
                debug.bit,        # uio[1]
                debug.packet_ok,  # uio[2]
                debug.error,      # uio[3]
                uart_tx,          # uio[4]
                Const(0, 3),      # uio[5..7]: inputs
            )),
            self.uio_oe.eq(UIO_OUTPUT_ENABLE),
        ]
        return m
