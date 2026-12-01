# Clocking and backpressure in stimulus exports

Digital stimulus replays one diagram row per clock cycle. The selected values are the diagram’s right-edge samples. The driver presents cycle 0 at startup, applies later rows on falling edges, and raises `done` on the falling edge after the final rising-edge sample. The DUT determines whether a transfer completes on any given edge. Its responses do not control row advancement. [Stimulus format details](../FORMAT_COMPATIBILITY.md#systemverilog-stimulus)

## A diagram without a clock lane

Open this WaveDrom JSON, choose **File → Export… → Digital stimulus (SystemVerilog)**, and select `req` under **DUT inputs**.

```json
{
  "signal": [{ "name": "req", "wave": "0.10" }]
}
```

With **Generate clock** set to 10 ns, connect the export’s `clk` output to the DUT. The DUT samples `req` as `0, 0, 1, 0` at 10, 20, 30, and 40 ns. `done` rises at 45 ns. A drawn clock lane is optional in both modes.

With **Use my testbench clock**, connect the same testbench clock to the export’s `clk` input and the DUT. The driver waits until `clk` is known low before counting the first rising edge. Changes in period or pauses move the sample times while preserving row order. Each row still advances after its rising and falling edges, even when the DUT reports a stall. [Clock implementation](../../src/exportEngine/stimulus.ts)

![Generated mode connects the stimulus clock output to the DUT. External mode connects one testbench clock to both the driver and DUT.](images/clock-source-wiring.svg)

## Set signal widths and encode labels

Add a range to the lane name when the pin width matters. For example, a top-level lane named `WDATA [31:0]` produces the declaration `output logic [31:0] drive_WDATA` even when all sample values fit in 16 bits. Grouped lanes include their group path in the port name. With no range, the exporter infers the width from the numeric labels, including leading hexadecimal or binary zeroes.

Use the bus encodings in the lane’s `data` array for every selected input. For the AHB write sample, use `0b00` for `IDLE` and `0b10` for `NONSEQ` on `HTRANS [1:0]`, `0b010` for `32-bit` on `HSIZE [2:0]`, and `0b000` for `SINGLE` on `HBURST [2:0]`. For the AXI write sample, use `0b01` for `INCR` on `AWBURST [1:0]`. Unselected reference lanes can keep their symbolic labels. [Arm AHB specification](https://documentation-service.arm.com/static/6141bf0d674a052ae36ca811) · [Arm AXI specification](https://documentation-service.arm.com/static/602a9df190ee6824a1e02b98)

## Match the DUT’s response timing

| Example | When the DUT extends the stall |
| --- | --- |
| AHB pipelined writes | While `HREADY` is low, data for the current write and address/control for the next transfer must hold through the extended cycle in this example. The fixed replay can drive `0x2222` for the second write before the first write to `0x1000` completes. [AHB write sample](../../public/samples/amba-ahb-write.json) |
| AXI4 write burst | Each channel transfers on a rising edge with its `VALID` and `READY` both high. While stalled, the source must keep `VALID` asserted and its payload stable. If `WREADY` stays low for the first scheduled beat, the replay can change `WDATA` from `0x1111` to `0x2222` before the first beat is accepted. [AXI write sample](../../public/samples/amba-axi-write.json) |

Use fixed replay for a test with scripted response timing. For variable backpressure, use a testbench driver that advances an AHB phase on `HREADY` or an AXI channel on its own `VALID` and `READY` handshake. For a complete fixed-timing example with both clock modes, see the [APB stimulus tutorial](apb-stimulus.md).
