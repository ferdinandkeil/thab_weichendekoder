# SPDX-License-Identifier: Apache-2.0
"""Unit tests for ``AddressFilter`` (issue #50).

Test cases: TC-AF-01 to TC-AF-09 (docs/test_cases.md, section AF).

``AddressFilter`` is treated as a black box: the testbench drives only its
signature inputs ``cmd`` and ``block`` and the reset of the ``sync`` domain,
and observes only ``local``. Every expected value comes from the catalogue
(section AF), from D-012, D-014, D-040 and from ``interfaces.py``, never from
a simulation run.

Counting convention (catalogue, section AF): a command is "in cycle c" if its
element on ``cmd`` has ``valid`` = 1 in cycle c, i.e. the testbench sets it
before the c-th ``tick()``. An output "is offered in cycle n" if
``local.valid`` = 1 when read before the n-th ``tick()``, after the inputs of
cycle n are set. Cycle 1 is the first cycle of the simulation. The expected
element for a command in cycle c is offered in cycle c + 1 (D-040).

Unless a case says otherwise, ``block`` is constant, ``proto`` = DCC, and
between commands ``cmd.valid`` = 0 with a payload that differs from every
command of the case (``idle_payload`` picks one that would be forwarded if it
were valid, so a filter that ignores ``valid`` is caught).

The reset of ``sync`` is asserted between two clock edges and released right
after an edge (D-008): "reset is active in cycle n" means it is asserted
before the n-th ``tick()`` is read and stays asserted across it.

The module is placed in a wrapper that defines the ``sync`` domain with an
asynchronously asserted reset (D-008), so the testbench can drive that reset.
"""

import random
from collections import namedtuple

from amaranth.hdl import ClockDomain, Module, Shape
from amaranth.lib import data
from amaranth.sim import Simulator

from weichendekoder import timing
from weichendekoder.address_filter import AddressFilter
from weichendekoder.interfaces import (
    ADDRESS_FILTER,
    TURNOUTS_PER_BLOCK,
    AccessoryCommand,
    LocalCommand,
    Protocol,
)

# --------------------------------------------------------------------------
# Constants, all from interfaces.py and timing.py
# --------------------------------------------------------------------------

_CMD = data.Layout.cast(AccessoryCommand)
_LOCAL = data.Layout.cast(LocalCommand)


def _width(field):
    return Shape.cast(field.shape).width


#: Number of turnouts that ``turnout`` can carry (11 bits: 0-2047).
TURNOUTS = 2 ** _width(_CMD["turnout"])
#: Number of blocks that ``block`` can carry (6 bits: 0-63).
BLOCKS = 2 ** Shape.cast(ADDRESS_FILTER.members["block"].shape).width
#: Turnouts per block (8).
N = TURNOUTS_PER_BLOCK
DCC = Protocol.DCC.value
MM = Protocol.MM.value

CLK_PERIOD = 1 / timing.F_CLK_HZ

# --------------------------------------------------------------------------
# Commands and payloads
# --------------------------------------------------------------------------

#: An ``AccessoryCommand`` in plain fields.
Cmd = namedtuple("Cmd", "turnout position activate all_off proto", defaults=(0, 0, 0, DCC))
#: A ``LocalCommand`` in plain fields.
Local = namedtuple("Local", "index position activate all_off")


def _pack(layout, fields):
    value = 0
    for name, field_value in fields.items():
        field = layout[name]
        assert 0 <= field_value < 2 ** _width(field), (name, field_value)
        value |= field_value << field.offset
    return value


def pack_cmd(cmd):
    """Raw value of an ``AccessoryCommand`` with the fields of ``cmd``."""
    return _pack(_CMD, cmd._asdict())


def pack_local(local):
    return _pack(_LOCAL, local._asdict())


def unpack_local(value):
    return Local(*((value >> _LOCAL[name].offset) & (2 ** _width(_LOCAL[name]) - 1)
                   for name in Local._fields))


def all_off(turnout=0, position=0, activate=0, proto=DCC):
    """A command with ``all_off`` = 1; by default as the receivers send it (D-012)."""
    return Cmd(turnout, position, activate, 1, proto)


#: The element every ``all_off`` command must give (D-012, D-040, ``LocalCommand``).
LOCAL_ALL_OFF = Local(0, 0, 0, 1)


def forwarded(cmd):
    """Element for a command of the block: index = turnout mod 8, rest unchanged (TC-AF-01)."""
    return Local(cmd.turnout % N, cmd.position, cmd.activate, 0)


def idle_payload(commands, block):
    """A payload for the cycles without a command that differs from every
    command of the case (catalogue, section AF) but would be forwarded if it
    were valid: for the block, or ``all_off`` = 1."""
    used = {pack_cmd(c) for c in commands}
    for proto in (MM, DCC):
        for cand in ([Cmd(N * block + i, p, a, 0, proto)
                      for i in range(N) for p in (0, 1) for a in (0, 1)]
                     + [all_off(t, p, a, proto) for t in (0, N * block) for p in (0, 1)
                        for a in (0, 1)]):
            if pack_cmd(cand) not in used:
                return pack_cmd(cand)
    raise AssertionError("no idle payload found")


# --------------------------------------------------------------------------
# Harness and driver
# --------------------------------------------------------------------------

#: Inputs of one cycle. ``cmd``: Cmd or None (``valid`` = 0). ``noise``: raw
#: payload while ``valid`` = 0. ``rst``: reset of ``sync`` active in this cycle.
Step = namedtuple("Step", "cmd noise block rst", defaults=(None, 0, 0, False))


def simulate(steps):
    """Drive ``steps[n - 1]`` in cycle n; return the elements offered on ``local``.

    Result: dict cycle -> Local for every cycle n with ``local.valid`` = 1,
    and the set of cycles in which the reset was active.
    """
    m = Module()
    cd_sync = ClockDomain("sync", async_reset=True)
    m.domains.sync = cd_sync
    m.submodules.dut = dut = AddressFilter()
    sim = Simulator(m)
    sim.add_clock(CLK_PERIOD, domain="sync")
    seen = {}

    async def testbench(ctx):
        rst = valid = payload = block = None
        out_payload = dut.local.payload.as_value()
        in_payload = dut.cmd.payload.as_value()
        for n, step in enumerate(steps, start=1):
            if step.rst != rst:
                ctx.set(cd_sync.rst, int(step.rst))
                rst = step.rst
            if step.block != block:
                ctx.set(dut.block, step.block)
                block = step.block
            v = int(step.cmd is not None)
            if v != valid:
                ctx.set(dut.cmd.valid, v)
                valid = v
            p = pack_cmd(step.cmd) if v else step.noise
            if p != payload:
                ctx.set(in_payload, p)
                payload = p
            if ctx.get(dut.local.valid):
                seen[n] = unpack_local(ctx.get(out_payload))
            await ctx.tick()

    sim.add_testbench(testbench)
    sim.run()
    return seen


def spaced(commands, block, gap=2, lead=2, proto=None, noise=None):
    """Steps with one command every ``gap + 1`` cycles at a constant ``block``.

    Returns (steps, cycles), ``cycles[i]`` being the cycle of ``commands[i]``.
    The run ends ``gap + 1`` cycles after the last command, so its element is
    observed.
    """
    if proto is not None:
        commands = [c._replace(proto=proto) for c in commands]
    if noise is None:
        noise = idle_payload(commands, block)
    steps = [Step(None, noise, block)] * lead
    cycles = []
    for cmd in commands:
        cycles.append(len(steps) + 1)
        steps.append(Step(cmd, noise, block))
        steps += [Step(None, noise, block)] * gap
    steps.append(Step(None, noise, block))
    return steps, cycles


def check(tag, seen, expected):
    """``seen`` must equal ``expected`` (dict cycle -> Local) exactly."""
    missing = {n: e for n, e in expected.items() if n not in seen}
    extra = {n: s for n, s in seen.items() if n not in expected}
    wrong = {n: (seen[n], e) for n, e in expected.items() if n in seen and seen[n] != e}
    assert not (missing or extra or wrong), (
        f"{tag}: missing elements {missing}, unexpected elements {extra}, "
        f"wrong elements (seen, expected) {wrong}")


# --------------------------------------------------------------------------
# TC-AF-01 to TC-AF-08
# --------------------------------------------------------------------------

#: Blocks of TC-AF-01 and TC-AF-02: first, second, one in the middle, last.
SOME_BLOCKS = (0, 1, 37, BLOCKS - 1)


def commands_for_block(block):
    """TC-AF-01: each of the 8 turnouts of the block with the 4 (position, activate)."""
    return [Cmd(N * block + i, p, a, 0)
            for i in range(N) for p in (0, 1) for a in (0, 1)]


def commands_outside_block(block):
    """TC-AF-02: turnouts next to the block, of the next block and aliases above 511,
    each as activate and off command with both positions."""
    turnouts = []
    if N * block - 1 >= 0:
        turnouts.append(N * block - 1)
    turnouts.append(N * block + N)
    turnouts += [N * ((block + 1) % BLOCKS) + i for i in range(N)]
    turnouts += [512 + N * block, 1024 + N * block, 1536 + N * block + 7, TURNOUTS - 1]
    for t in turnouts:
        assert t // N != block and 0 <= t < TURNOUTS, t  # sanity of the case itself
    return [Cmd(t, p, a, 0) for t in turnouts for p in (0, 1) for a in (0, 1)]


def test_tc_af_01_forward_commands_for_block():
    """TC-AF-01: every command for the block gives one element in c + 1 (D-040)."""
    for block in SOME_BLOCKS:
        commands = commands_for_block(block)
        steps, cycles = spaced(commands, block)
        expected = {c + 1: Local(cmd.turnout % N, cmd.position, cmd.activate, 0)
                    for c, cmd in zip(cycles, commands)}
        check(f"TC-AF-01 block {block}", simulate(steps), expected)


def test_tc_af_02_no_command_for_other_block():
    """TC-AF-02 (S1, S4): commands outside the block give no element (D-014, D-040)."""
    for block in SOME_BLOCKS:
        steps, _ = spaced(commands_outside_block(block), block)
        check(f"TC-AF-02 block {block}", simulate(steps), {})


def test_tc_af_03_all_off_for_every_block():
    """TC-AF-03 (D-012): all_off is forwarded for every block with the other fields 0."""
    for block in (0, BLOCKS - 1):
        commands = [all_off(),  # (a) as the receivers send it
                    all_off(TURNOUTS - 1, 1, 1)]  # (b) fields the contract does not allow
        steps, cycles = spaced(commands, block)
        check(f"TC-AF-03 block {block}", simulate(steps),
              {c + 1: LOCAL_ALL_OFF for c in cycles})


def test_tc_af_04_proto_does_not_matter():
    """TC-AF-04: identical output for proto = DCC and proto = MM."""
    block = 1
    commands = commands_for_block(block) + commands_outside_block(block)
    # The same idle payload in both runs, so that only proto differs.
    noise = idle_payload([c._replace(proto=p) for c in commands for p in (DCC, MM)], block)
    runs = {}
    for proto in (DCC, MM):
        steps, _ = spaced(commands, block, proto=proto, noise=noise)
        runs[proto] = simulate(steps)
    assert runs[DCC] == runs[MM], (
        f"TC-AF-04: output with proto = DCC {runs[DCC]} differs from proto = MM {runs[MM]}")


def test_tc_af_05_commands_in_consecutive_cycles():
    """TC-AF-05: commands in consecutive cycles, each gives its own element in c + 1.

    As in the catalogue: commands in 16 consecutive cycles, turnouts 40-47
    of the block alternating with turnout 48 and ``all_off``:
    40, 48, 41, all_off, 42, 48, ..., 47, all_off.
    """
    block = 5
    other = N * (block + 1)  # turnout 48, next block
    commands = []
    for i in range(N):
        cmd = Cmd(N * block + i, i % 2, (i // 2) % 2, 0)
        commands.append(cmd)
        commands.append(Cmd(other, 1 - i % 2, 1, 0) if i % 2 == 0 else all_off())
    assert [c.turnout for c in commands[:5]] == [40, 48, 41, 0, 42]
    assert commands[3].all_off == 1
    noise = idle_payload(commands, block)
    first = 3
    steps = ([Step(None, noise, block)] * (first - 1)
             + [Step(cmd, noise, block) for cmd in commands]
             + [Step(None, noise, block)] * 2)
    expected = {}
    for c, cmd in enumerate(commands, start=first):
        if cmd.all_off:
            expected[c + 1] = LOCAL_ALL_OFF
        elif cmd.turnout != other:
            expected[c + 1] = Local(cmd.turnout % N, cmd.position, cmd.activate, 0)
    check("TC-AF-05", simulate(steps), expected)


def test_tc_af_06_only_valid_elements_count():
    """TC-AF-06: payloads with valid = 0 never give an element."""
    block = 5
    rng = random.Random(6)
    noise = []
    for i in range(50):
        if i % 5 == 0:  # a payload for the block (turnouts 40-47)
            cmd = Cmd(N * block + rng.randrange(N), rng.randrange(2), rng.randrange(2), 0,
                      rng.randrange(2))
        elif i % 5 == 1:  # all_off = 1, also with fields set
            cmd = all_off(rng.randrange(TURNOUTS), rng.randrange(2), rng.randrange(2),
                          rng.randrange(2))
        else:  # any payload
            cmd = Cmd(rng.randrange(TURNOUTS), rng.randrange(2), rng.randrange(2),
                      rng.randrange(2), rng.randrange(2))
        noise.append(pack_cmd(cmd))
    steps = [Step(None, p, block) for p in noise] + [Step(None, noise[-1], block)]
    check("TC-AF-06", simulate(steps), {})


def test_tc_af_07_block_taken_in_command_cycle():
    """TC-AF-07: ``block`` of the command cycle decides, not the one of c + 1."""
    cmd = Cmd(40, 1, 1, 0)
    for name, before, after, expected_at_c1 in (
            ("a", 5, 6, Local(0, cmd.position, cmd.activate, 0)),
            ("b", 6, 5, None)):
        noise = idle_payload([cmd], 5)
        c = 3
        steps = ([Step(None, noise, before)] * (c - 1) + [Step(cmd, noise, before)]
                 + [Step(None, noise, after)] * 3)
        expected = {c + 1: expected_at_c1} if expected_at_c1 else {}
        check(f"TC-AF-07 ({name})", simulate(steps), expected)


def test_tc_af_08_safe_state_after_reset():
    """TC-AF-08 (S3, S4): no element during reset; commands during reset are dropped."""
    block = 5
    cmds = [Cmd(N * block + i % N, i % 2, 1, 0) for i in range(10)]
    noise = idle_payload(cmds, block)
    idle = Step(None, noise, block)
    r = 3  # first cycle with reset active
    hold = 10

    # (a) Reset held for 10 cycles while a command for the block is offered in
    # every cycle; nothing during reset, nothing in the first cycle after it.
    steps = ([idle] * (r - 1) + [Step(c, noise, block, True) for c in cmds]
             + [idle] * 3)
    seen = simulate(steps)
    check("TC-AF-08 (a)", seen, {})

    # (b) A command in the last cycle before the reset is asserted: its element
    # would be offered in cycle r, but reset is active from cycle r on.
    steps = ([idle] * (r - 2) + [Step(cmds[0], noise, block)]
             + [Step(None, noise, block, True)] * hold + [idle] * 3)
    check("TC-AF-08 (b)", simulate(steps), {})

    # (c) A command in the first cycle in which reset is no longer active
    # gives exactly one element, in the next cycle.
    c = r + hold
    steps = ([idle] * (r - 1) + [Step(None, noise, block, True)] * hold
             + [Step(cmds[1], noise, block)] + [idle] * 3)
    check("TC-AF-08 (c)", simulate(steps), {c + 1: forwarded(cmds[1])})


# --------------------------------------------------------------------------
# TC-AF-09: reference model and random sequences
# --------------------------------------------------------------------------


def reference(cmd, block):
    """The rule of section AF for one command in a cycle with ``block``.

    Returns the expected ``Local`` element for the next cycle, or None:
    ``all_off`` = 1 gives (0, 0, 0, 1) for every block (D-012, D-040);
    otherwise a command for the block (``turnout`` // 8 = ``block``, all 11
    bits) gives index = ``turnout`` mod 8 with position and activate
    unchanged; any other command gives nothing. ``proto`` does not matter.
    """
    if cmd.all_off:
        return Local(0, 0, 0, 1)
    if cmd.turnout // TURNOUTS_PER_BLOCK == block:
        return Local(cmd.turnout % TURNOUTS_PER_BLOCK, cmd.position, cmd.activate, 0)
    return None


def test_tc_af_09_reference_model_hand_examples():
    """TC-AF-09: the reference model against examples worked out by hand."""
    examples = [
        # (command, block, expected element)
        (Cmd(42, 1, 0, 0, DCC), 5, Local(2, 1, 0, 0)),  # 42 = 5 * 8 + 2
        (Cmd(40, 0, 1, 0, MM), 5, Local(0, 0, 1, 0)),  # proto MM: the same rule
        (Cmd(47, 1, 1, 0, DCC), 5, Local(7, 1, 1, 0)),
        (Cmd(39, 1, 1, 0, DCC), 5, None),  # block 4
        (Cmd(48, 0, 1, 0, DCC), 5, None),  # block 6
        (Cmd(552, 0, 1, 0, DCC), 5, None),  # 552 = 512 + 40: no block
        (Cmd(1064, 1, 1, 0, MM), 5, None),  # 1064 = 1024 + 40
        (Cmd(0, 0, 1, 0, DCC), 0, Local(0, 0, 1, 0)),
        (Cmd(7, 1, 0, 0, DCC), 0, Local(7, 1, 0, 0)),
        (Cmd(8, 0, 0, 0, DCC), 0, None),
        (Cmd(511, 1, 1, 0, DCC), 63, Local(7, 1, 1, 0)),  # 511 = 63 * 8 + 7
        (Cmd(504, 0, 0, 0, DCC), 63, Local(0, 0, 0, 0)),
        (Cmd(2047, 1, 1, 0, DCC), 63, None),
        (Cmd(0, 0, 0, 1, DCC), 17, Local(0, 0, 0, 1)),  # all_off, any block
        (Cmd(2047, 1, 1, 1, MM), 0, Local(0, 0, 0, 1)),  # all_off clears the fields
        (Cmd(43, 1, 1, 1, DCC), 5, Local(0, 0, 0, 1)),  # all_off for the block too
    ]
    for cmd, block, expected in examples:
        assert reference(cmd, block) == expected, (cmd, block)


#: Fixed seeds of TC-AF-09 (at least 20 runs).
SEEDS = range(20)
CYCLES = 2000


def random_run(seed):
    """Steps and expected elements of one run of TC-AF-09."""
    rng = random.Random(seed)
    block = rng.randrange(BLOCKS)
    blocks, commands = [], []
    for _ in range(CYCLES):
        if rng.random() < 1 / 20:  # block changed at random cycles
            block = rng.randrange(BLOCKS)
        blocks.append(block)
        if rng.random() < 1 / 2:
            if rng.random() < 1 / 16:
                commands.append(all_off(proto=rng.randrange(2)))
            else:
                commands.append(Cmd(rng.randrange(TURNOUTS), rng.randrange(2),
                                    rng.randrange(2), 0, rng.randrange(2)))
        else:
            commands.append(None)
    # Payloads while valid = 0: random, differing from every command of the run.
    used = {pack_cmd(c) for c in commands if c is not None}
    total = 2 ** _CMD.size

    def draw_noise():
        noise = rng.randrange(total)
        while noise in used:
            noise = rng.randrange(total)
        return noise

    steps, expected = [], {}
    for n, (cmd, block) in enumerate(zip(commands, blocks), start=1):
        if cmd is None:
            steps.append(Step(None, draw_noise(), block))
        else:
            element = reference(cmd, block)
            if element is not None:
                expected[n + 1] = element
            steps.append(Step(cmd, 0, block))
    # One more cycle, so that the element of a command in the last cycle is seen.
    steps.append(Step(None, draw_noise(), blocks[-1]))
    return steps, expected


def test_tc_af_09_random_sequences():
    """TC-AF-09 (S1, S4): random commands and blocks, checked against the reference model."""
    for_block = for_all_off = 0
    for seed in SEEDS:
        steps, expected = random_run(seed)
        for_all_off += sum(e.all_off for e in expected.values())
        for_block += sum(1 - e.all_off for e in expected.values())
        check(f"TC-AF-09 seed {seed}", simulate(steps), expected)
    # The runs must exercise both kinds of forwarding, not only silence:
    # commands for the block and all_off commands, counted separately.
    assert for_block > 0, "TC-AF-09: no command for the block in any run"
    assert for_all_off > 0, "TC-AF-09: no all_off command in any run"
