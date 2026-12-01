# SPDX-License-Identifier: Apache-2.0
"""Contract tests for ``interfaces.py`` and the module signatures.

Test cases: TC-IF-01 to TC-IF-07 (docs/test_cases.md).

Every expected value below is written out literally from ARCHITECTURE.md
5.1–5.3 and docs/decisions.md. Nothing is read from ``interfaces.py`` to build
an expectation; ``interfaces.py`` is only the object under test.
"""

import pytest
from amaranth.back import rtlil
from amaranth.hdl import Shape, Signal, Value, unsigned
from amaranth.lib import data, stream
from amaranth.lib.wiring import Flow

from weichendekoder import interfaces as I
from weichendekoder.address_filter import AddressFilter
from weichendekoder.coil_sequencer import CoilSequencer
from weichendekoder.config_spi import ConfigSpi
from weichendekoder.dcc_receiver import DccReceiver
from weichendekoder.debug_mux import DebugMux
from weichendekoder.diag_uart import DiagUart
from weichendekoder.input_sync import InputSync
from weichendekoder.mm_receiver import MmReceiver
from weichendekoder.protocol_mux import ProtocolMux
from weichendekoder.shift_out import ShiftOut
from weichendekoder.status_led import StatusLed
from weichendekoder.tick_gen import TickGen
from weichendekoder.top import Top


def _unbuilt(cls):
    """An instance that is only inspected, not built.

    Amaranth warns about modules that are created but never elaborated; that
    is intended here, so the warning is silenced for this instance only.
    """
    dut = cls()
    dut._MustUse__silence = True
    return dut


# --------------------------------------------------------------------------
# TC-IF-01, TC-IF-02: layouts as (field name, bit offset, width), from bit 0 up
# --------------------------------------------------------------------------

LAYOUTS = {
    # ARCHITECTURE.md 5.1; all_off: D-012
    "AccessoryCommand": (15, [
        ("proto", 0, 1), ("turnout", 1, 11), ("position", 12, 1),
        ("activate", 13, 1), ("all_off", 14, 1),
    ]),
    # ARCHITECTURE.md 5.1; all_off: D-012
    "LocalCommand": (6, [
        ("index", 0, 3), ("position", 3, 1), ("activate", 4, 1), ("all_off", 5, 1),
    ]),
    # ARCHITECTURE.md 5.1
    "DiagEvent": (21, [("kind", 0, 4), ("proto", 4, 1), ("data", 5, 16)]),
    # D-019
    "ReceiverDebug": (3, [("bit", 0, 1), ("packet_ok", 1, 1), ("error", 2, 1)]),
    # D-017
    "Config": (19, [
        ("pulse_len", 0, 7), ("repeat_window", 7, 6),
        ("glitch_cycles", 13, 4), ("led_mode", 17, 2),
    ]),
    # D-017: bit 0 reserved, 2-1 LED, 6-3 glitch, 12-7 repeat, 19-13 pulse, 23-20 magic
    "ConfigWord": (24, [
        ("reserved", 0, 1), ("led_mode", 1, 2), ("glitch_cycles", 3, 4),
        ("repeat_window", 7, 6), ("pulse_len", 13, 7), ("magic", 20, 4),
    ]),
}


@pytest.mark.parametrize("name", sorted(LAYOUTS))
def test_tc_if_01_02_layouts(name):
    """TC-IF-01, TC-IF-02: field order, offsets, widths and total width."""
    width, fields = LAYOUTS[name]
    layout = data.Layout.cast(getattr(I, name))
    assert layout.size == width
    actual = [(n, f.offset, Shape.cast(f.shape).width) for n, f in layout]
    assert actual == fields


# Fields that must carry an enum type, not a plain number (ARCHITECTURE.md 5.1)
ENUM_FIELDS = [
    ("AccessoryCommand", "proto", "Protocol"),
    ("DiagEvent", "proto", "Protocol"),
    ("DiagEvent", "kind", "DiagKind"),
    ("Config", "led_mode", "LedMode"),
]


@pytest.mark.parametrize("layout_name, field, enum_name", ENUM_FIELDS)
def test_tc_if_01_enum_typed_fields(layout_name, field, enum_name):
    """TC-IF-01: enum fields have their enum type."""
    layout = data.Layout.cast(getattr(I, layout_name))
    assert layout[field].shape is getattr(I, enum_name)


def test_tc_if_02_config_word_constants():
    """TC-IF-02: magic code 1101 and exactly 24 bits (D-017)."""
    assert I.CONFIG_MAGIC == 0b1101
    assert I.CONFIG_WORD_BITS == 24


# --------------------------------------------------------------------------
# TC-IF-03: configuration defaults
# --------------------------------------------------------------------------


def test_tc_if_03_config_defaults():
    """TC-IF-03: 250 ms, 100 ms, 4 cycles, LED mode 0 (D-016, D-017, D-018, D-020)."""
    config = _unbuilt(ConfigSpi).config
    init = config.as_value().init
    assert init & 0x7F == 25  # pulse_len: 250 ms / 10 ms
    assert (init >> 7) & 0x3F == 10  # repeat_window: 100 ms / 10 ms
    assert (init >> 13) & 0xF == 4  # glitch_cycles: 2 µs at 2 MHz
    assert (init >> 17) & 0x3 == 0  # led_mode: every turnout command


# --------------------------------------------------------------------------
# TC-IF-04: enumerations
# --------------------------------------------------------------------------

ENUMS = {
    "Protocol": (1, {"DCC": 0, "MM": 1}),
    "LedMode": (2, {"COMMAND": 0, "COIL": 1, "PACKET": 2, "ERROR": 3}),
    "DiagKind": (4, {
        "PACKET_OK": 0, "CHECKSUM_ERR": 1, "FRAMING_ERR": 2,
        "TIMING_ERR": 3, "COIL_TIMEOUT": 4,
    }),
}


@pytest.mark.parametrize("name", sorted(ENUMS))
def test_tc_if_04_enums(name):
    """TC-IF-04: enum widths and values."""
    width, members = ENUMS[name]
    enum_type = getattr(I, name)
    assert Shape.cast(enum_type) == unsigned(width)
    assert {m.name: m.value for m in enum_type} == members


# --------------------------------------------------------------------------
# TC-IF-05: all streams are always_ready
# --------------------------------------------------------------------------


@pytest.mark.parametrize("name", ["CommandStream", "LocalStream", "DiagStream"])
def test_tc_if_05_streams_always_ready(name):
    """TC-IF-05: a sink never applies backpressure (ARCHITECTURE.md 4.3)."""
    sig = getattr(I, name)
    assert isinstance(sig, stream.Signature)
    assert sig.always_ready
    assert not sig.always_valid


# --------------------------------------------------------------------------
# TC-IF-06: module signatures (ARCHITECTURE.md 5.2, 5.3)
# --------------------------------------------------------------------------


def STREAM(payload):
    """Expected stream member with the given payload layout name."""
    return ("stream", payload)


IN, OUT = Flow.In, Flow.Out

# name: (direction, width | layout/enum name | STREAM(payload), reset value)
SIGNATURES = {
    TickGen: {
        "tick_1us": (OUT, 1, 0),
        "tick_1ms": (OUT, 1, 0),
    },
    InputSync: {
        "raw": (IN, 1, 0),
        "glitch_cycles": (IN, 4, 0),
        "track": (OUT, 1, 0),
    },
    DccReceiver: {
        "track": (IN, 1, 0),
        "tick_1us": (IN, 1, 0),
        "dcc_offset": (IN, 1, 0),
        "cmd": (OUT, STREAM("AccessoryCommand"), None),
        "debug": (OUT, "ReceiverDebug", 0),
        "diag": (OUT, STREAM("DiagEvent"), None),
    },
    MmReceiver: {
        "track": (IN, 1, 0),
        "tick_1us": (IN, 1, 0),
        "mm_enable": (IN, 1, 0),
        "cmd": (OUT, STREAM("AccessoryCommand"), None),
        "debug": (OUT, "ReceiverDebug", 0),
        "diag": (OUT, STREAM("DiagEvent"), None),
    },
    ProtocolMux: {
        "dcc_cmd": (IN, STREAM("AccessoryCommand"), None),
        "mm_cmd": (IN, STREAM("AccessoryCommand"), None),
        "tick_1ms": (IN, 1, 0),
        "repeat_window": (IN, 6, 0),
        "cmd": (OUT, STREAM("AccessoryCommand"), None),
    },
    StatusLed: {
        "cmd_in": (IN, STREAM("AccessoryCommand"), None),
        "cmd_out": (OUT, STREAM("AccessoryCommand"), None),
        "coil_active": (IN, 1, 0),
        "debug": (IN, "ReceiverDebug", 0),
        "tick_1ms": (IN, 1, 0),
        "led_mode": (IN, "LedMode", 0),
        "led": (OUT, 1, 0),
    },
    AddressFilter: {
        "cmd": (IN, STREAM("AccessoryCommand"), None),
        "block": (IN, 6, 0),
        "local": (OUT, STREAM("LocalCommand"), None),
    },
    CoilSequencer: {
        "local": (IN, STREAM("LocalCommand"), None),
        "tick_1ms": (IN, 1, 0),
        "pulse_len": (IN, 7, 0),
        "coils": (OUT, 16, 0),
        "active": (OUT, 1, 0),
        "diag": (OUT, STREAM("DiagEvent"), None),
    },
    ShiftOut: {  # D-023: tick_1ms for the refresh, direct pins
        "coils": (IN, 16, 0),
        "tick_1ms": (IN, 1, 0),
        "sr_data": (OUT, 1, 0),
        "sr_clk": (OUT, 1, 0),
        "sr_latch": (OUT, 1, 0),
        "direct": (OUT, 4, 0),
    },
    DebugMux: {
        "dcc_debug": (IN, "ReceiverDebug", 0),
        "mm_debug": (IN, "ReceiverDebug", 0),
        "select_mm": (IN, 1, 0),
        "debug": (OUT, "ReceiverDebug", 0),
    },
    DiagUart: {
        "coil_diag": (IN, STREAM("DiagEvent"), None),
        "dcc_diag": (IN, STREAM("DiagEvent"), None),
        "mm_diag": (IN, STREAM("DiagEvent"), None),
        "tx": (OUT, 1, 1),  # UART idle level
    },
    ConfigSpi: {
        "sck": (IN, 1, 0),
        "mosi": (IN, 1, 0),
        "cs_n": (IN, 1, 0),
        "config": (OUT, "Config", None),  # defaults checked in TC-IF-03
    },
    Top: {
        "ui_in": (IN, 8, 0),
        "uo_out": (OUT, 8, 0),
        "uio_in": (IN, 8, 0),
        "uio_out": (OUT, 8, 0),
        "uio_oe": (OUT, 8, 0),
        "ena": (IN, 1, 0),
        "clk": (IN, 1, 0),
        "rst_n": (IN, 1, 0),
    },
}


@pytest.mark.parametrize("cls", list(SIGNATURES), ids=lambda c: c.__name__)
def test_tc_if_06_module_signature(cls):
    """TC-IF-06: ports of every module exactly as in ARCHITECTURE.md 5.2/5.3."""
    expected = SIGNATURES[cls]
    members = dict(_unbuilt(cls).signature.members.items())
    assert sorted(members) == sorted(expected), "missing or extra ports"
    for name, (flow, kind, init) in expected.items():
        member = members[name]
        assert member.flow == flow, f"{name}: direction"
        if isinstance(kind, tuple):  # stream
            payload = getattr(I, kind[1])
            expected_member = flow(stream.Signature(payload, always_ready=True))
            assert member == expected_member, f"{name}: stream type"
            continue
        assert member.is_port, f"{name}: not a port"
        if isinstance(kind, int):
            assert Shape.cast(member.shape) == unsigned(kind), f"{name}: width"
        else:
            assert member.shape is getattr(I, kind), f"{name}: type"
        if init is not None:
            reset = Value.cast(Signal(member.shape, init=member.init)).init
            assert reset == init, f"{name}: reset value"


# --------------------------------------------------------------------------
# TC-IF-07: every module can be built
# --------------------------------------------------------------------------


@pytest.mark.parametrize("cls", list(SIGNATURES), ids=lambda c: c.__name__)
def test_tc_if_07_module_builds(cls):
    """TC-IF-07: elaborate and convert to RTLIL like the export does.

    The constant ``ready`` of ``always_ready`` streams cannot be a port of a
    stand-alone netlist, so only real signals are listed as ports; inside the
    design the modules are submodules and this does not arise.
    """
    dut = cls()
    ports = [value for _, _, value in dut.signature.flatten(dut) if isinstance(value, Signal)]
    rtlil.convert(dut, ports=ports)
