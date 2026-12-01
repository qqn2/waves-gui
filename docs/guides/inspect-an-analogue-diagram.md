# Inspect an analogue diagram

Open **Samples → Undulate → SAR ADC: from voltage to bits**. In the lesson preview, choose **Reject one trial and retain the next** to highlight steps 4–5. The dashed orange `HELD (V)` trace stays at `0.626 V`. The blue `DAC (V)` trace first tries `0.75 V` (`0xC0`), so `KEEP` is `0`. It then tries `0.625 V` (`0xA0`), so `KEEP` is `1`. The overlay lets you compare both trial voltages directly with the held sample. [SAR ADC sample source](../../public/samples/undulate-adc-conversion.json)

![Three DAC trials against the 0.626 V held sample. The 0.500 V and 0.625 V trials are kept, and the 0.750 V trial is rejected.](images/sar-adc-trials.svg)

The zoomed panel shows that the step 5 trial is just 1 mV below the held sample.

Click **Open copy** to inspect the editable diagram. Open **Source**, switch to **Select** on the toolbar, and choose **YAML** in the source panel. Find `DAC (V)` and place the caret on the second `.` in `wave: s..sssssssss..`. The editor highlights **DAC (V) · cell 3** on the canvas. Click the next cell to the right in that same lane to see **DAC (V) · cell 4** and the corresponding `s` highlighted in the source. The editor numbers cells from one, so cell 4 is step 3, where the DAC first tries `0.5 V`. [Source and canvas selection test](../../tests/e2e/wave-source.spec.ts)

Back in the diagram, follow `EOC` to its pulse at step 11 and read `DATA[7:0]` there. The result is `0xA0` (160), even though `VIN (V)` has already risen to `0.9 V`. The eight decisions used the `0.626 V` captured at the end of step 2. [SAR ADC decision and round-trip tests](../../src/sampleLibrary/undulateLessons.test.ts)

To keep the voltage curves and overlay editable, use **File → Export… → Undulate JSON**. Select **WaveDrom JSON** in the same dialog to see the **Compatibility report**. **Export compatible subset** omits the three analogue lanes `VIN (V)`, `HELD (V)`, and `DAC (V)`. The digital result remains visible, but the exported diagram loses the voltage comparisons that explain it. [Format compatibility](../FORMAT_COMPATIBILITY.md)
