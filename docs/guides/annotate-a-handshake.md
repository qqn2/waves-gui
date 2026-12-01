# Annotate a request and response

Add a WaveDrom arrow from a request to its response so readers can see which transitions belong together.

## Add the arrow

1. With the [local editor](../../README.md#quick-start) open, choose **File → New** and turn on **Source**. Click inside the Source editor, select its contents, and replace them with this WaveDrom JSON.

   ```json
   {
     "signal": [
       { "name": "request", "wave": "01......", "node": ".a......" },
       { "name": "response", "wave": "0....1..", "node": ".....b.." }
     ],
     "edge": ["a~>b latency"]
   }
   ```

2. Check that Source shows **✓ Valid**. The `node` strings align with the `wave` strings character by character. Each `.` in a `node` string leaves that cell without an anchor. The `a` and `b` mark the rising transitions of `request` in cell 2 and `response` in cell 6.
3. Choose **Select** in the toolbar and find the arrow labeled `latency` between the two transitions on the canvas. Turn on **Preview** to see the same edge in the local WaveDrom render. In `a~>b latency`, `~>` draws a curved arrow pointing from `a` to `b`. The text after the space labels the arrow.
![A curved arrow labeled latency points from anchor a at the rising request edge to anchor b at the rising response edge.](images/request-response-arrow.png)

## Change the label

In the `edge` entry, replace `latency` with `response delay`. The arrow keeps the same endpoints and shows the new label on the canvas and in **Preview**. Change the label back to `latency` to reverse the edit. Use [Save As](working-with-files.md#open-and-save-a-diagram) to keep the example as a file.
