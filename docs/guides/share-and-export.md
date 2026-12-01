# Share and export a diagram

## Put a waveform in HDL or Markdown

To add a waveform beside your RTL or testbench, choose **File → Export… → HDL comment (ASCII)**. Set **Language** to **Verilog / SystemVerilog (//)** or **VHDL (--)**, check the **Comment preview**, then click **Copy HDL comment** and paste it into the source file. Keep a monospace font when viewing the comment so the waveform stays aligned.

To put a waveform in a Markdown note, choose **File → Export… → Markdown (WaveDrom block)**, click **Copy Markdown**, and paste the whole fenced `wavedrom` block, including both fences. The destination needs a WaveDrom renderer, such as Obsidian with a WaveDrom plugin enabled. A plain Markdown renderer displays the block as code. If the dialog offers **Copy Markdown with warnings**, review the conversion warnings before copying. [Markdown export tests](../../tests/e2e/markdown-export.spec.ts)

## Share an SVG that can be reopened

Choose **File → Export… → SVG**, enable **Include editable source**, then click **Export**. To edit the downloaded `.svg`, choose **File → Open document…** and select the file. After editing, use **File → Save**. A browser with write access updates the opened SVG, including the drawing and its embedded source. Browsers that save through downloads return a new copy. [Editable SVG round-trip test](../../src/shell/FileOperations.test.ts)

**Include editable source** is off by default. When it is enabled, anyone with the SVG can read the embedded diagram source, including source comments. Leave it off when the recipient only needs the drawing.

## Export cycle values or timed changes

For a spreadsheet or a cycle-by-cycle comparison, choose **File → Export… → Cycle table (CSV / TSV)**. Each zero-based row samples signal values just before the right edge of its diagram cycle. Click a row number to inspect it, then choose **Download CSV** or **Download TSV**.

For a trace viewer, choose **File → Export… → VCD (digital waveform)**, set **Cycle duration** and **Time unit**, and check the value-change preview before choosing **Download VCD**. VCD records digital changes at timestamps, including clock edges within a cycle.

Try both with the [no-wait APB write sample](../../public/samples/amba-apb-write.json). Open **Samples**, select the no-wait APB write, and click **Open copy**. In the cycle table, row `3` shows `PSEL`, `PENABLE`, and `PREADY` all at `1`, with `PADDR = 0x1000`, `PWDATA = 0xDEADBEEF`, and `PSLVERR = 0`. The transfer completes at the right edge of that cycle. With a cycle duration of `10 ns`, the VCD shows `PENABLE` rising at `30 ns` and `PCLK` falling at `35 ns`. The rising clock edge at `40 ns` is the completion boundary, where the trace also deasserts the request. [Cycle-table test](../../tests/e2e/cycle-table.spec.ts) · [VCD timing test](../../src/exportEngine/exportVcd.test.ts)

If you started with **File → Open VCD…**, the editor compresses the original trace into event columns. It keeps event order and discards the original timestamps and intervals. The cycle table labels those rows **Event**. Exporting back to VCD uses the selected duration to assign new, equally spaced event columns. [VCD retiming test](../../tests/e2e/vcd-export.spec.ts)

## Generate SystemVerilog stimulus

[Follow the APB stimulus walkthrough](apb-stimulus.md).
