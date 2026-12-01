# Import, edit, and retime a VCD

Save the following trace as `retime-example.vcd`. Its events occur at `0`, `3`, `28`, and `31 ns`, so the original gaps are `3`, `25`, and `3 ns`.

```vcd
$timescale 1 ns $end
$scope module demo $end
$var wire 1 ! valid $end
$var wire 4 # data [3:0] $end
$upscope $end
$enddefinitions $end
#0
0!
b0010 #
#3
1!
#28
b1011 #
#31
0!
b0101 #
```

## Open the trace and edit one value

Choose **File → Open VCD…** and select `retime-example.vcd`. The importer creates four equally wide event columns. Both changes at `31 ns` appear in the same column. A signal holds its last value in any column where it has no change. The original timestamps and gaps are discarded.

Open **Source** and find the `valid` lane. Change its `wave` string from `01.0` to `010.`. This moves the falling edge one column earlier. The third column now has `valid = 0`, and the fourth holds that value. Leave the `data [3:0]` lane as imported. Its source has `wave` set to `=.==` and lists `0010`, `1011`, and `0101` in `data`.

## Export with 10 ns per column

Choose **File → Export… → VCD (digital waveform)**, set **Cycle duration** to `10` and **Time unit** to `ns`, then choose **Download VCD**. The preview reports that the export assigns new timing to the imported event columns. The vector stays four bits wide in this example because the imported lane name includes the explicit `[3:0]` range.

| Event index (zero-based) | Original time | Imported `valid` | Edited `valid` | `data [3:0]` in both | Exported time |
| --- | ---: | ---: | ---: | --- | ---: |
| 0 | 0 ns | 0 | 0 | `0010` | 0 ns |
| 1 | 3 ns | 1 | 1 | `0010` | 10 ns |
| 2 | 28 ns | 1 | 0 | `1011` | 20 ns |
| 3 | 31 ns | 0 | 0 | `0101` | 30 ns |

![On the shared time axis, the original VCD events are at 0, 3, 28, and 31 ns. Exported events are at 0, 10, 20, and 30 ns, followed by the 40 ns end marker. The edit moves the falling edge of valid to 20 ns in the export.](images/vcd-retiming.svg)

Open the downloaded file in a trace viewer to see `valid` rise at `10 ns` and fall at `20 ns`, alongside `data` changing to `1011` at `20 ns` and `0101` at `30 ns`. The VCD writes only the values that change after initialization, so `valid` has no entry at `30 ns`. The final `40 ns` marker ends the last column's hold interval.

[Share and export a diagram](share-and-export.md)
