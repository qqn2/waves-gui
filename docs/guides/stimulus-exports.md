# Stimulus exports

Choose **File → Export… → Digital stimulus (SystemVerilog)** and tick the inputs you want to drive. The exported module, `waves_stimulus`, drives one row of your diagram per clock cycle. Leave the DUT’s outputs unchecked so the DUT can drive them.

## Clock source

| Choose | How to connect it |
| --- | --- |
| **Generate clock** | Enter the period in nanoseconds. Connect the driver’s `clk` output to the DUT. The first rising edge comes after one full period. |
| **Use my testbench clock** | Connect the same clock to the DUT and the driver’s `clk` input. After the clock is known low, the DUT samples cycle 0 on the first rising edge. |

![Generated-clock and testbench-clock connections to the stimulus driver and the DUT.](images/clock-source-wiring.svg)

You can use either mode without drawing a clock lane. For example, a signal with `"wave": "0.10"` produces the four samples `0, 0, 1, 0`. With a generated 10 ns clock, the DUT samples them at 10, 20, 30, and 40 ns. The driver changes later inputs on falling edges and raises `done` on the falling edge after the last sample, at 45 ns in this example.

## Bus values

Give the lane a range when the width matters. A top-level lane named `WDATA [31:0]` becomes `output logic [31:0] drive_WDATA`. Without a range, the exporter uses the sampled values to infer the width. Leading zeroes in hexadecimal and binary labels count toward that width.

Use numeric values, X, or Z on the inputs you select. For example, encode AXI `INCR` as `0b01` on `AWBURST [1:0]`. On AHB `HTRANS [1:0]`, use `0b00` for `IDLE` and `0b10` for `NONSEQ`. Labels on unselected signals can stay as they are.

## Wait states

The driver follows the clock. It advances to the next row even if the DUT keeps `READY` low. Include the expected waits in your diagram when you want to replay a specific transfer.

In the [AHB write sample](../../public/samples/amba-ahb-write.json), an extra wait can leave the first address pending while the driver moves on to the second write’s data. In the [AXI write sample](../../public/samples/amba-axi-write.json), an extra wait on `WREADY` can let `WDATA` change before the receiver accepts it. For tests where the DUT chooses the wait length, the testbench must hold each request or beat until its handshake completes.

## APB example

1. Open **Samples → AMBA protocols → APB**, select **APB write with wait states**, and click **Open copy**. [Sample diagram](../../public/samples/amba-apb-write-wait.json)
2. Open **Digital stimulus (SystemVerilog)** and select `PSEL`, `PENABLE`, `PWRITE`, `PADDR`, and `PWDATA`. The [example receiver](../../tests/fixtures/stimulus/apb_wait_tb.sv) drives `PREADY` and `PSLVERR`.
3. Choose **Generate clock**, enter `10` ns, and click **Download SystemVerilog**. Then choose **Use my testbench clock** and download again. Save both files in the repository root.

Compile each download separately with Icarus Verilog. Both files define the same module.

```sh
mkdir -p .run/generated .run/testbench
iverilog -g2012 -s tb -o .run/generated/handshake.vvp amba-apb-write-wait_stim.sv tests/fixtures/stimulus/apb_wait_tb.sv
(cd .run/generated && vvp handshake.vvp)
iverilog -g2012 -DTESTBENCH_CLOCK -s tb -o .run/testbench/handshake.vvp amba-apb-write-wait_stim_tbclk.sv tests/fixtures/stimulus/apb_wait_tb.sv
(cd .run/testbench && vvp handshake.vvp)
```

Open either run’s `apb-handshake.vcd`. At **40 ns** and **50 ns**, the receiver samples `PREADY=0` and waits. At **60 ns**, it samples `PREADY=1` and captures one write of `0x0000002A` to `0x1000`. The testbench prints `PASS` when it sees ten rising edges, two waits, and one write. In both runs, `done` rises at 105 ns.

![APB address, data, and control signals across two waits and the accepted write.](images/apb-wait-edges.svg)

When reading the trace, place the cursor just before the rising edge to see the values the receiver sampled. At 50 ns, for example, the receiver samples `PREADY` low. Its counter then updates and `PREADY` goes high. The write completes on the next rising edge.
