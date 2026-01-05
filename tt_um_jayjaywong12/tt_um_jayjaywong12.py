# SPDX-FileCopyrightText: © 2024 Tiny Tapeout
# SPDX-License-Identifier: Apache-2.0
#
# Hardware test for TinyTapeout demo board using microcotb.
#
# NOTE: Clock cycle timing differs from simulation (test/test.py).
# The simulation test waits 2 cycles after setting OP_RUN before checking
# for STATE_RUNNING, while this hardware test waits only 1 cycle.
#
# This is due to differences in how cocotb (simulation) vs microcotb (hardware)
# handle signal timing relative to clock edges. In simulation, signal assignments
# may be scheduled after the current clock edge, effectively adding a cycle delay.
# On real hardware with microcotb, the RP2040 sets signals before toggling the
# clock, so state transitions are observed one cycle earlier.
#
# Both tests are correct for their respective environments.

import gc
from ttboard.demoboard import DemoBoard
from ttboard.mode import RPMode
from microcotb.clock import Clock
from microcotb.triggers import ClockCycles
from microcotb.time.value import TimeValue
import microcotb as cocotb
import ttboard.cocotb.dut
from random import randint
gc.collect()

# get the detected @cocotb tests into a namespace
cocotb.set_runner_scope(__name__)

OP_READ = 0
OP_WRITE = 1
OP_RUN = 2

OP_SHIFT = 6

UIO_DATA_MASK = 0xF

UIO_STATE_SHIFT = 4
UIO_STATE_MASK = 0x3

STATE_RESET = 0
STATE_RUNNING = 1
STATE_ACCUMULATING = 3
STATE_DONE = 2


def generate_random_vec():
    l = []
    for _ in range(16):
        l.append(randint(0, (2**4)-1))
    return l


def calculate_expected(veclength, vec1, vec2, orig_acc):
    if veclength == 0:
        veclength = 16
    for i in range(veclength):
        orig_acc += vec1[i] * vec2[i]
    return orig_acc & 0xFF


async def set_value_at(dut, addr, value, check=False):
    # Write the value
    dut.ui_in.value = addr | OP_WRITE << OP_SHIFT
    dut.uio_in.value = value

    await ClockCycles(dut.clk, 1)

    if check:
        # Read the value back
        dut.ui_in.value = addr | OP_READ << OP_SHIFT

        await ClockCycles(dut.clk, 1)

        assert (dut.uio_out.value & UIO_DATA_MASK) == value


async def set_veclength(dut, veclength):
    assert veclength < 16
    await set_value_at(dut, 0, veclength)


async def set_vec(dut, vec, vec_idx):
    assert vec_idx < 2
    for i in range(16):
        await set_value_at(dut, 1 + i + vec_idx * 16, vec[i])


async def set_vec1(dut, vec):
    await set_vec(dut, vec, 0)


async def set_vec2(dut, vec):
    await set_vec(dut, vec, 1)


async def set_acc(dut, val):
    assert val < 256
    await set_value_at(dut, 1 + 16 * 2, val & 0xF)
    await set_value_at(dut, 1 + 16 * 2 + 1, (val & 0xF0) >> 4)


def get_state(dut):
    return (int(dut.uio_out.value) & (UIO_STATE_MASK << UIO_STATE_SHIFT)) >> UIO_STATE_SHIFT


def get_value(dut):
    return dut.uo_out.value


async def run_operation(dut):
    dut.ui_in.value = OP_RUN << OP_SHIFT
    await ClockCycles(dut.clk, 1)

    state = get_state(dut)
    assert state == STATE_RUNNING, f"Expected STATE_RUNNING({STATE_RUNNING}), got {state}"
    await ClockCycles(dut.clk, 1)
    state = get_state(dut)
    assert state == STATE_ACCUMULATING, f"Expected STATE_ACCUMULATING({STATE_ACCUMULATING}), got {state}"
    await ClockCycles(dut.clk, 1)
    state = get_state(dut)
    assert state == STATE_DONE, f"Expected STATE_DONE({STATE_DONE}), got {state}"

    return get_value(dut)


@cocotb.test()
async def test_mem(dut):
    dut._log.info("Start memory test")

    clock = Clock(dut.clk, 10, units="us")
    cocotb.start_soon(clock.start())

    # Reset
    dut._log.info("Reset")
    dut.ena.value = 1
    dut.rst_n.value = 0
    dut.ui_in.value = 0
    dut.uio_in.value = 0
    await ClockCycles(dut.clk, 10)
    dut.rst_n.value = 1

    dut._log.info("Test memory read/write")

    # Set the input values you want to test
    for addr in range(0, 32):
        for test_value in range(0, 16):
            await set_value_at(dut, addr, test_value, check=True)


@cocotb.test()
async def test_sm(dut):
    dut._log.info("Start state machine test")

    clock = Clock(dut.clk, 10, units="us")
    cocotb.start_soon(clock.start())

    # Reset
    dut._log.info("Reset")
    dut.ena.value = 1
    dut.rst_n.value = 0
    dut.ui_in.value = 0
    dut.uio_in.value = 0
    await ClockCycles(dut.clk, 10)
    dut.rst_n.value = 1

    dut._log.info("Test state machine")

    state = get_state(dut)
    assert state == STATE_RESET, f"Expected STATE_RESET({STATE_RESET}), got {state}"

    # Set op running
    dut.ui_in.value = OP_RUN << OP_SHIFT
    await ClockCycles(dut.clk, 1)

    state = get_state(dut)
    assert state == STATE_RUNNING, f"Expected STATE_RUNNING({STATE_RUNNING}), got {state}"
    await ClockCycles(dut.clk, 1)
    state = get_state(dut)
    assert state == STATE_ACCUMULATING, f"Expected STATE_ACCUMULATING({STATE_ACCUMULATING}), got {state}"
    await ClockCycles(dut.clk, 1)
    state = get_state(dut)
    assert state == STATE_DONE, f"Expected STATE_DONE({STATE_DONE}), got {state}"


@cocotb.test()
async def test_out(dut):
    dut._log.info("Start output test")

    clock = Clock(dut.clk, 10, units="us")
    cocotb.start_soon(clock.start())

    # Reset
    dut._log.info("Reset")
    dut.ena.value = 1
    dut.rst_n.value = 0
    dut.ui_in.value = 0
    dut.uio_in.value = 0
    await ClockCycles(dut.clk, 10)
    dut.rst_n.value = 1

    dut._log.info("Test accumulator output")

    value = randint(0, 255)
    dut._log.info(f"{value=}")
    await set_acc(dut, value)
    await ClockCycles(dut.clk, 1)
    assert get_value(dut) == value


@cocotb.test()
async def test_vadd(dut):
    dut._log.info("Start vector add test")

    clock = Clock(dut.clk, 10, units="us")
    cocotb.start_soon(clock.start())

    # Reset
    dut._log.info("Reset")
    dut.ena.value = 1
    dut.rst_n.value = 0
    dut.ui_in.value = 0
    dut.uio_in.value = 0
    await ClockCycles(dut.clk, 10)
    dut.rst_n.value = 1

    dut._log.info("Test vector multiplication")

    # Test iterations
    for _ in range(1):
        for veclength in range(15):
            # Reset between runs
            dut.rst_n.value = 0
            await ClockCycles(dut.clk, 1)
            dut.rst_n.value = 1

            vec1 = generate_random_vec()
            vec2 = generate_random_vec()
            orig_acc = randint(0, (2**8)-1)
            await set_veclength(dut, veclength)
            await set_vec1(dut, vec1)
            await set_vec2(dut, vec2)
            await set_acc(dut, orig_acc)
            output = await run_operation(dut)
            expected = calculate_expected(veclength, vec1, vec2, orig_acc)
            dut._log.info(f"{veclength=} {vec1=} {vec2=} {expected=} {orig_acc=}")
            assert output == expected


def main():
    """Main entry point for running tests on TinyTapeout DemoBoard hardware."""
    class DUT(ttboard.cocotb.dut.DUT):
        def __init__(self):
            super().__init__('tt_um_jayjaywong12')
            self.tt = DemoBoard.get()

    tt = DemoBoard.get()
    tt.shuttle.tt_um_jayjaywong12.enable()

    if tt.mode != RPMode.ASIC_RP_CONTROL:
        print("Setting mode to ASIC_RP_CONTROL")
        tt.mode = RPMode.ASIC_RP_CONTROL

    tt.uio_oe_pico.value = 0x0F  # lower 4 bits (data) output from pico, upper bits (state) input from ASIC

    TimeValue.ReBaseStringUnits = True

    runner = cocotb.get_runner(__name__)
    dut = DUT()
    dut._log.info(f"Enabled tt_um_jayjaywong12. Testing with {runner}")
    runner.test(dut)
