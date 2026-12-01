# Simulate an APB write with two wait states

Export the same [APB sample](../../public/samples/amba-apb-write-wait.json) twice and run it against the [APB receiver testbench](../../tests/fixtures/stimulus/apb_wait_tb.sv) with Icarus Verilog (`iverilog` and `vvp`). Both runs should accept one write of `0x0000002A` to `0x1000` at 60 ns.

## Export both clock modes

1. Click **Samples**, choose **AMBA protocols** and **APB**, select **APB write with wait states**, and click **Open copy**.
2. Choose **File → Export… → Digital stimulus (SystemVerilog)**. Under **DUT inputs**, select `PSEL`, `PENABLE`, `PWRITE`, `PADDR`, and `PWDATA`. Leave `PREADY` and `PSLVERR` unselected so the receiver drives them. The clock uses the generated module’s separate `clk` port.
3. Choose **Generate clock**, set **Clock period (ns)** to `10`, and click **Download SystemVerilog**. Save the file in the repository root as `amba-apb-write-wait_stim.sv`. In this run, `waves_stimulus` supplies the receiver’s `PCLK`.
4. Choose **Use my testbench clock** and download again with the same five inputs selected. Save the file in the repository root as `amba-apb-write-wait_stim_tbclk.sv`. In this run, the testbench provides the same `PCLK` to the driver and receiver.

## Run the simulations

From the repository root, compile each export separately. Both files define `waves_stimulus`, and each run writes `apb-handshake.vcd` in its own directory.

```sh
mkdir -p .run/generated .run/testbench
iverilog -g2012 -s tb -o .run/generated/handshake.vvp amba-apb-write-wait_stim.sv tests/fixtures/stimulus/apb_wait_tb.sv
(cd .run/generated && vvp handshake.vvp)
iverilog -g2012 -DTESTBENCH_CLOCK -s tb -o .run/testbench/handshake.vvp amba-apb-write-wait_stim_tbclk.sv tests/fixtures/stimulus/apb_wait_tb.sv
(cd .run/testbench && vvp handshake.vvp)
```

## Check the handshake

The driver presents cycle 0 at time zero. Both runs sample first at 10 ns, then every 10 ns on rising edges. The driver applies each subsequent row on a falling edge, giving the receiver half a period before it samples the new values.

| Time | What to observe |
| --- | --- |
| 30 ns | SETUP is sampled with `PSEL=1` and `PENABLE=0`. |
| 40 ns and 50 ns | ACCESS is sampled with `PSEL=1`, `PENABLE=1`, and `PREADY=0`. The request stays stable through both waits. |
| 60 ns | ACCESS is sampled with `PREADY=1` and `PSLVERR=0`. The receiver captures address `0x1000` and data `0x0000002A` exactly once. |
| 105 ns | `done` rises on the falling edge after the tenth and final sample at 100 ns. |

Each run should print `WAIT` twice, `ACCEPT` once, and `PASS   10 clock edges, 2 waits, 1 write`. Open `apb-handshake.vcd` from either run to inspect `PCLK`, the APB signals, and `done` together.

![Simulator trace with PREADY low before the 40 and 50 ns rising edges and the write count advancing to one at 60 ns.](images/apb-wait-edges.svg)

At 50 ns the receiver samples the old, low value of `PREADY` and increments its wait counter. That update makes `PREADY` high after the edge. The first rising edge that can accept the write is therefore 60 ns. [Diagnose a replay mismatch](diagnose-a-replay-mismatch.md)

The driver replays a fixed sequence of cycles. If a different receiver holds `PREADY` low past the scripted completion edge, the driver still returns to idle on schedule. Use a response-aware APB driver when the wait length can vary. See [SystemVerilog stimulus format details](../FORMAT_COMPATIBILITY.md#systemverilog-stimulus).
