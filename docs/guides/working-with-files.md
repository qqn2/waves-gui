# Work with local files

## Open and save a diagram

Choose **File → Open document…** and select a local WaveDrom or Undulate document. The filename appears in the document bar. When you edit the diagram, the bar changes from **Saved to disk** to **Unsaved changes**. A clean document can also show **Not saved to disk**, as a newly opened sample copy does before its first save.

**File → Save** writes back to the opened file if the browser retained write access. Choose **File → Save As…** to give the diagram a new name or location. After a confirmed write, the bar shows the saved filename and **Saved to disk**.

Without a save picker, the editor requests a download. If you see **Download requested — check your downloads**, find the file there and reopen it with **File → Open document…** to verify the saved contents. The download request keeps the editor’s existing filename and unsaved state.

## Recover an unfinished Source edit

1. Open a disposable local WaveDrom JSON file, such as a copy saved from the [editing walkthrough](edit-a-timing-diagram.md).
2. Turn on **Source**. Remove the final closing `}` and check that Source reports a syntax error. Wait for the footer to show **Recovery saved in browser**. This draft can include invalid Source while the disk file still contains the last saved version.
3. Reload the same page in the same browser profile. Look for **Restored browser draft** and turn on **Source** if needed. The missing `}` and the syntax error should still be present.
4. Put the `}` back, check for **✓ Valid**, and use **File → Save As…** when you want a separate disk copy of the repaired diagram. Saving a file requires valid Source.

Browser recovery belongs to the current site and browser profile. Clearing site data can remove the draft. If the footer shows **Recovery unavailable — save a file**, repair any Source errors and save before closing the page.

## Reopen an editable SVG

Use **File → Open document…** to open an SVG exported with embedded source. Saving your edits updates both the drawing and the source stored in the SVG. [Create an editable SVG](share-and-export.md#share-an-svg-that-can-be-reopened)
