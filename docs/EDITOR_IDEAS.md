# Editor ideas for review

Each proposal has a small example to try in its own worktree before deciding whether to merge it.

| Idea | What to try | Status and inspiration |
| --- | --- | --- |
| Copy a waveform as an HDL comment | Open the APB write sample and paste the aligned clock, control signals and bus values into a SystemVerilog or VHDL file. | Approved and merged into master. [Asciidrom](https://github.com/wipeseals/asciidrom) |
| Reopen an exported image | Opt in to embedding source in an SVG, close the editor, then open the SVG and move an edge. Try an Undulate analogue diagram too. PNG could follow. | Editable SVG approved and merged into master. [imysl0](https://github.com/imysl0/wavedrom-gui) |
| Link the source caret and the waveform | Click a continuation character in a wave string to highlight its cycle, then click a cell to select its character. With Source open and Select active, try the APB write sample, then switch the Undulate SAR ADC sample between JSON, YAML and TOML and select a DAC step. | Approved and merged into master. [glenzac](https://github.com/glenzac/wavedrom-gui) and [Wavescript](https://wavescript.net/?page=docs) |
| Work with Markdown diagrams | Open the APB write sample, choose File → Export → Markdown (WaveDrom block), and paste the block into a Markdown note. A second prototype could edit one existing block in VS Code and save it back in place. | Markdown copy approved and merged into master. Rendering requires a WaveDrom-aware Markdown preview, such as the Obsidian WaveDrom plugin. [WaveDrom Visual Editor](https://marketplace.visualstudio.com/items?itemName=Lizard-Spock.wavedrom-editor) and [imysl0](https://github.com/imysl0/wavedrom-gui) |
| Paste a rectangle from a spreadsheet | Paste eight cycles across three APB control signals in one action, then undo the paste. | Declined after prototype review. [maxslug’s grid prototype](https://github.com/wavedrom/wavedrom.github.io/issues/91) |
| Export a cycle table | Open the APB write sample. Choose File → Export → Cycle table, inspect cycle 3, then download CSV or TSV to read the same row in a spreadsheet. | Approved and merged into master. [WavePaint](https://www.wavepaint.net/app/) |
| Export a VCD | Open the APB write sample, choose File → Export → VCD, and download a trace with a 10 ns cycle. Inspect the clock half-cycles and APB transfer in a waveform viewer. Imported VCD event columns receive new timing. | Ready for review on `rek-vcd-export`. [WavePaint](https://www.wavepaint.net/app/) |
| Find commands by name | Type “insert column” or “invert” and run that command on the current selection. | Proposed. [WaveScaler](https://github.com/CheeksTheGeek/wavescaler) |
| Generate digital stimulus | Mark input signals, choose a clock period and simulate the generated stimulus for a short handshake. | Proposed. [FPGA user discussion](https://www.reddit.com/r/FPGA/comments/1x8fs1a/open_source_wavepaint_a_gui_editor_for_digital/) |
