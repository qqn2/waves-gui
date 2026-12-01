# waves-gui

A browser-based visual editor for **WaveDrom and Undulate timing diagrams**. Draw digital and analogue waveforms, edit their source alongside the canvas, and use the same diagram to document an interface, inspect signal values in a spreadsheet, or drive a simulation.

waves-gui supports the documented declarative waveform features of WaveDrom
and the pinned Undulate revision. See
[Format compatibility](docs/FORMAT_COMPATIBILITY.md) for the precise contract,
safety boundaries, and intentional exclusions.

> This is an independent community project. It is not affiliated with or
> endorsed by WaveDrom, Undulate, or their maintainers.

[Read the user guide](https://qqn2.github.io/waves-gui/) for worked examples of editing a diagram, following an analogue conversion, choosing an export, and simulating an APB handshake. You can also open it from **Help & About → User guide**.

## Highlights

- Paint digital signals, clocks, and labeled buses. Undulate extensions add analogue steps and sampled curves, capacitive transitions, metastability, impulses, and held edges.
- Adjust per-cell periods, duty cycles, phase, repeat counts, sub-step timing, and slew. Add text, lines, compression marks, and dependency arrows on the canvas, then refine their anchors in the inspector.
- Open **Source** and choose **Select** to follow a wave string in either direction. Place the caret on a character to highlight its waveform cell, or click a cell to select its character. This works with WaveDrom JSON and Undulate JSON, YAML, and TOML.
- Keep visual and source edits synchronized with undo, redo, autosave, and browser-local crash recovery.
- Check compatibility before converting an Undulate document to WaveDrom.

## Formats

Use **File → Open document** for diagram files and editable SVGs, **File → Open VCD** for traces, and **File → Export** for the outputs below.

| Format | Open and edit | Save, export, or copy |
| --- | --- | --- |
| WaveDrom JSON/JSON5/JSONML | Yes | Yes |
| Undulate JSON/JSONML | Yes | Yes |
| Undulate YAML 1.2 | Yes | Yes |
| Undulate TOML | Yes | Yes |
| SVG | Reopen SVGs exported with **Include editable source** | Export a drawing with optional embedded diagram source |
| PNG, JPEG | — | Export a raster image |
| PDF, EPS | — | Export the rendered diagram as a single-page PDF or Level 2 EPS |
| HDL comment (ASCII) | — | Copy a digital waveform as an aligned Verilog/SystemVerilog (`//`) or VHDL (`--`) comment |
| Markdown (WaveDrom block) | — | Copy a fenced `wavedrom` block for a compatible renderer, such as Obsidian with its WaveDrom plugin enabled |
| Cycle table (CSV / TSV) | — | Download one row per cycle and one column per signal, sampled just before the cycle’s right edge |
| VCD | Import changes as event columns | Export digital value changes, including clock edges, with a chosen cycle duration and time unit. Imported event columns receive new timing on export |
| Digital stimulus (SystemVerilog) | — | Replay selected DUT inputs on a fixed cycle schedule using a generated clock or the testbench clock |

The Undulate toggle enables extension authoring. Turning it off offers explicit
choices when the document contains features that WaveDrom cannot represent:
cancel, hide and preserve them, or remove them. WaveDrom export reports
incompatibilities instead of silently dropping content.

## Quick start

Use Node.js 22 or newer (required by the local deployment and browser-test tools).

```bash
npm ci
npm run dev
```

Open `http://localhost:5173`. Create a production build with `npm run build`
and inspect it with `npm run preview`.

The editor starts with the canvas. **Source** and **Preview** open independently;
closing either panel preserves its contents. Use the bottom scrollbar or
Shift+wheel to move along a long timeline. **hscale** in Settings widens time
columns in the diagram and exports; zoom changes only the view.

In **Select**, click a bus span to edit its label or color in the toolbar.
Enter or leaving the label field commits the edit; Escape cancels it. In
**Draw**, those controls set the label and color for new spans. **Samples → AMBA**
offers ordered APB, AHB, and AXI lessons with cycle highlights and explanations.

The document bar shows the filename and disk-save status. **Save** (`Ctrl+S`,
or `Cmd+S` on Mac) writes to the opened file when the browser supports it;
**Save As** (`Ctrl+Shift+S` / `Cmd+Shift+S`) chooses a new destination. Browsers
without file-picker support request a download and keep the save unconfirmed.
The separate recovery status reports whether a recovery copy is stored in this
browser, including incomplete source edits. Source undo/redo works even while
the source contains syntax errors. Editing shortcuts include **A** for Edge,
**T** for Span, and **Shift+T** for Invert.

For an editable SVG, choose **File → Export → SVG → Include editable source**. The image contains the diagram source, including source comments. Open the exported `.svg` through **File → Open document** to edit it again. Saving a reopened SVG updates both its drawing and its embedded source.

To try the simulation export, open the APB write-with-two-waits sample and select the requester’s address, data, and control signals as DUT inputs. The example receiver drives `PREADY` and `PSLVERR`. With a 10 ns clock, it accepts one write of `0x0000002A` to `0x1000` at 60 ns. [Run the APB example](docs/guides/stimulus-exports.md#apb-example)

## Product scope

waves-gui is designed for one engineer working locally. Open or create a
diagram, edit it in the browser, save it beside RTL or documentation, and use
Git for versioning and sharing.

The application intentionally has no backend, accounts, cloud synchronization,
shared diagram library, or real-time collaboration. Undulate register diagrams,
arbitrary code execution, unsafe remote/CSS resources, and pixel-identical
reproduction of Undulate's Python/Cairo backend are also outside the product
contract.

## Privacy

- Diagram editing and rendering happen in the browser. The app has no analytics
  and does not send diagrams to a remote service unless you explicitly confirm
  **Open in WaveDrom Editor**.
- **Open in WaveDrom Editor** puts the complete compatible diagram JSON in a
  `wavedrom.com` query URL after showing a privacy warning. That URL may be
  retained in browser history, network infrastructure, or WaveDrom server
  logs. Do not use it for confidential diagrams.
- The complete current diagram is stored in this browser's `localStorage` for
  crash recovery. Recent file names are stored there too.
- Browser-local data does not synchronize to another browser or device and
  disappears when site data is cleared.
- Do not use shared browser profiles for confidential work. Clear this site's
  data after use on a shared machine.

## Architecture

```text
JSON / JSONML / YAML / TOML / VCD
                 |
                 v
   wavedromBridge + undulateBridge
                 |
                 v
        DiagramState + Zustand
          /              \
         v                v
  Canvas renderer     Code editor
         |
         v
 Image and text exporters
```

- `src/shared/` contains the document model, compatibility rules, and store.
- `src/wavedromBridge/` parses and emits the WaveDrom-compatible model.
- `src/undulateBridge/` validates, parses, preserves, and emits Undulate
  extensions and mapping formats.
- `src/importers/` contains non-document importers such as VCD.
- `src/renderer/` and `src/tools/` implement canvas rendering, hit testing, and
  visual editing.
- `src/codePanel/` contains the lazy-loaded CodeMirror editor and local preview.
- `src/shell/` provides file operations, layout, inspectors, autosave, and
  recent filenames.
- `src/exportEngine/` renders images and documents, formats clipboard text, and generates cycle tables, VCD traces, and SystemVerilog stimulus.

## Development and tests

```bash
npm run lint          # static checks
npm test              # unit, integration, and security tests
npm run test:visual   # pinned Undulate visual-conformance fixtures
npm run test:security # hostile-input tests
npm run build         # TypeScript + Vite + runtime license bundle
npm run check         # complete non-browser release gate
npm run test:e2e      # Chromium and Firefox deployment flows
```

Install browser binaries once with
`npx playwright install chromium firefox`. See
[CONTRIBUTING.md](CONTRIBUTING.md) for engineering rules and disclosure
hygiene.

## Deployment

### User guide on GitHub Pages

The guide uses the Markdown and figures in [docs/guides](docs/guides/README.md). To preview it locally, run these commands from the repository root.

```sh
python3 -m venv .run/docs-venv
.run/docs-venv/bin/python -m pip install 'mkdocs==1.6.1'
.run/docs-venv/bin/python -m mkdocs serve
```

To publish an update from `master`, run `.run/docs-venv/bin/python -m mkdocs gh-deploy --strict --message "Publish user guide from {sha}"`. MkDocs builds the site and pushes the HTML to the `gh-pages` branch. The Pages publishing source is the root of that branch.

### Editor on Cloudflare

The repository defines an assets-only Cloudflare Worker in `wrangler.jsonc`;
it has no Worker script or backend. `public/_headers` is copied into the build
and supplies the production security policy.

Manual deployment:

```bash
npm ci
npm run deploy
```

For Cloudflare dashboard/Git deployment, import this GitHub repository as a
Worker, use `npm run build` as the build command, and `dist` as the asset
directory. Keep the checked-in Wrangler configuration as the deployment source
of truth. Verify `/`, `/licenses/THIRD_PARTY_NOTICES.txt`, a nonexistent SPA
route, and the response headers after every deployment.

Clipboard image export requires HTTPS or localhost. Blob-based downloads and
the local preview are permitted by the checked-in content security policy;
background network connections, framing, camera, microphone, location, and
other unnecessary capabilities are denied. The explicitly confirmed WaveDrom
handoff is a top-level navigation to the external editor.

## Security reporting

Please report vulnerabilities privately through
[GitHub Security Advisories](https://github.com/qqn2/waves-gui/security/advisories/new).
Do not open a public issue containing a vulnerability, confidential diagram,
proprietary signal name, credential, or internal screenshot. See
[SECURITY.md](SECURITY.md).

For ordinary defects, use the in-app **Report a bug** action or the
[safe bug-report form](https://github.com/qqn2/waves-gui/issues/new?template=bug_report.yml).
Reduce the problem to synthetic signal names and include the browser, window
size, and display scaling for visual issues.

## Licensing and attribution

Original project code is available under the [MIT License](LICENSE). Runtime
dependency copyright and license texts are generated deterministically in
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and shipped under `/licenses/`
in every production build. Vendored WaveDrom and `wavedrom/schema` reference
fixtures are attributed in [docs/wavedrom-ref/SOURCES.md](docs/wavedrom-ref/SOURCES.md).

WaveDrom and Undulate compatibility describe file-format and rendering
integration. They do not imply affiliation, endorsement, or ownership of
either project or name.
