# Diagnose an APB replay mismatch

Start with the shipped [APB two-wait sample](../../public/samples/amba-apb-write-wait.json) and run either clock mode from the [APB stimulus tutorial](apb-stimulus.md). Keep the resulting `apb-handshake.vcd` and simulator output from the same run.

## Align a table row with a clock edge

In the diagram editor, choose **File → Export… → Cycle table (CSV / TSV)** and click **Download CSV**. Cycle numbers start at zero. A row shows signal values immediately before the right boundary of that cycle. At a 10 ns period, rows 3, 4, and 5 describe what the receiver should see at the rising edges at 40, 50, and 60 ns. `PCLK` reads `0` on every CSV row because the drawn positive clock is low immediately before those boundaries. Check the simulator VCD for the full low-to-high transitions. [Cycle-table sampling implementation](../../src/exportEngine/cycleTable.ts)

Move the VCD cursor just before each rising edge to inspect the values the receiver samples. At 50 ns, for example, the receiver samples `PREADY=0` and records the second wait, then its state update makes `PREADY=1` visible at the same VCD timestamp. At 60 ns the receiver samples `PSEL`, `PENABLE`, `PWRITE`, and `PREADY` high with `PSLVERR=0`. The request carries `PADDR=0x1000` and `PWDATA=0x0000002A`, and the captured address and data update after that edge. [APB receiver and scoreboard](../../tests/fixtures/stimulus/apb_wait_tb.sv)

## Find the first failing check

| Symptom | Check |
| --- | --- |
| Missing edges or `Unexpected clock edge` | Check `PCLK` in the simulator VCD. With **Generate clock**, connect `waves_stimulus.clk` to the DUT and use the default fixture build. With **Use my testbench clock**, compile with `-DTESTBENCH_CLOCK` and feed the same clock to the export and DUT. For this fixture the first rising edge is at 10 ns. |
| `Request changed before completion` or `Incorrect SETUP / ACCESS timing` | Check each `drive_` connection and compare the inputs before the failing edge with the corresponding CSV row. SETUP is sampled at 30 ns. ACCESS is sampled at 40, 50, and 60 ns. |
| `Unexpected wait` or `Invalid peripheral response` | Compare the DUT’s `PREADY` and `PSLVERR` just before the edge with the intended response. The fixture expects two waits followed by one successful write. |
| `Receiver or scoreboard mismatch` | At `done`, the fixture checks ten rising edges, two waits, one acceptance, and one captured write with the expected address and data. A passing run reaches this check at 105 ns and prints `PASS`. |

## Reproduce one extra wait

In a temporary copy of `apb_wait_tb.sv`, change the receiver’s `waits == 2` condition to `waits == 3` and keep the scoreboard unchanged. The expected failure is `Unexpected wait` at 60 ns, when the original two-wait script expects completion. In a local Icarus run against each saved export, both modes printed `WAIT` at 40 and 50 ns, then stopped at 60 ns with `Unexpected wait` and exit status 1. Neither run reached `ACCEPT` or `PASS`.
