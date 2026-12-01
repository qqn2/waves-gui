# Set timing and scale

| Control | Where to find it | What it changes |
| --- | --- | --- |
| **Steps** | Top toolbar, beside **Substeps** | Length of the base timeline. Adding or removing steps changes the diagram and can change the exported trace length or cycle-table row count. |
| **hscale** | **Settings** | Width of each time column in the diagram and its visual exports. At `2` the waveform columns are twice as wide as at `1`. Signal times and cycle-table samples stay the same. |
| **Zoom in** and **Zoom out** | Toolbar | Magnification of the editor viewport. The saved diagram and exported geometry keep their existing scale. |
| **Period** and **Phase** | Select a digital lane and use **Timing** in the Inspector | Period stretches every cell of that lane in units of the base step. Positive phase shifts the lane earlier, and negative phase shifts it later. The shift uses base steps even when the lane has a longer period. |
| **Substeps** and cell timing | Enable **Undulate**, set **Substeps** beside **Steps**, then use **Timing** in the Inspector | The grid divides a base step into smaller units. A digital lane with fine timing can use a different period and clock duty cycle for each cell. |

## Stretch or delay a lane

Select a clock lane and enter `2` for **Period** and `-0.5` for **Phase**. Its first cell starts half a base step after the origin, and it spans two base steps. The SVG geometry follows those positions. With a VCD **Cycle duration** of `10 ns`, the first `P` clock cell rises at `5 ns` and falls at `15 ns`. The next cell starts at `25 ns`. Changing **hscale** widens the drawing while these timestamps stay fixed. [SVG timing tests](../../src/exportEngine/clockTimingExport.test.ts) · [VCD timing tests](../../src/exportEngine/exportVcd.test.ts)

![Two clocks on the same time axis. With period 2 and phase −0.5, the second clock first rises at 5 ns and then at 25 ns.](images/period-phase.svg)

## Fit several cells into one step

For an ordinary bit lane, turn on **Undulate**, set **Substeps** to `4`, and select the lane. In **Inspector → Timing**, click **Enable fine timing for selected signal**. With **Select**, click a waveform cell or choose it using **Cell**. The cell **Period** is measured in base steps, so `0.5` means two of the four divisions. For clock cells, a **Duty cycle** of `0.5` places the second edge halfway through the cell. The Inspector shows the grid divisions in use. [Fine timing Inspector test](../../src/App.smoke.test.tsx)

This small Undulate source shows two lanes of equal duration. The first lane fits eight half-step cells into the same four base steps as the second. With `8 ns` per base step in VCD, `fine` first rises at `4 ns` and `coarse` first rises at `8 ns`. The SVG also places the first `fine` edge halfway across its first base column. Save or export as Undulate to keep the per-cell timing editable. [Fine timing SVG tests](../../src/exportEngine/fineTimingPaintExport.test.ts)

```json
{
  "signal": [
    { "name": "fine", "wave": "01010101", "periods": [0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5] },
    { "name": "coarse", "wave": "01.0" }
  ]
}
```
