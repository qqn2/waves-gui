# Edit a timing diagram

Start the editor using the [Quick start](../../README.md#quick-start) and open `http://localhost:5173`.

## Open the APB write sample

1. Click **Samples**, choose **AMBA protocols** and then **APB**, and select **APB write without wait states**.
2. Click **Open copy** to open the [bundled diagram](../../public/samples/amba-apb-write.json) in the editor.
3. Turn on **Source** and choose **Select** in the toolbar. Keep the canvas and Source visible for the next steps.

## Follow a cell between Source and the canvas

1. In Source, find `PENABLE` and its wave string `0..10...`. Place the caret immediately before the second `.` in the string. The canvas highlights **PENABLE · cell 3**. The `.` continues the previous low level through that cell.
2. Move the caret one character right onto `1`. The highlight moves to **PENABLE · cell 4**, where the signal rises.
3. On the canvas, click the `PENABLE` cell immediately to the right of the outline. Source highlights the matching `0`, and the canvas shows **PENABLE · cell 5**. Clicking a cell in **Select** leaves the waveform values intact.

The editor numbers waveform cells from 1. This sample's time annotations start at cycle 0, so `PENABLE` rises in cell 4 at cycle 3.

![The continuation dot for PENABLE cell 3 is highlighted in Source and outlined on the canvas.](images/source-cell-link.png)

## Change the write data and preview it

1. In Source, find the `PWDATA` signal and replace its `data` value `0xDEADBEEF` with `0xCAFEBABE`. Keep the quotation marks and the `wave` string.
2. Check that Source shows **✓ Valid** and that the `PWDATA` span now reads `0xCAFEBABE` across the same two cells.
3. Turn on **Preview** and check the new label on the `PWDATA` row in the local render. To reverse the edit, replace `0xCAFEBABE` with `0xDEADBEEF` in Source.

## Save the diagram

Choose **File → Save As…** and give your copy a name such as `apb-write-practice.json`. When the browser confirms the file write, the document bar shows **Saved to disk**. If the browser requests a download, check your downloads for the file. You can reopen it through **File → Open document…**.

**Recovery saved in browser** means this browser has a local draft that can be restored after a reload, including incomplete Source edits. Recovery stays in this browser profile and can disappear when you clear the site's data. Use the saved file to keep or share your diagram.
