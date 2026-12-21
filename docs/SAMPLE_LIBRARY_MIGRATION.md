# Sample library: engineering reference

The current release contains 250 distinct lessons. **Learn** previews each one locally;
**Compare** shows any two different lessons with independent axes, stage and zoom.
Choose a chapter in IOMMU or PCIe to step through the advanced paths. Opening
a copy is explicit. The viewer/editor remains the default application.

The 869-entry historical ledger below remains a snapshot of earlier triage, **not**
an availability list. Use `SAMPLE_BASELINE_53.txt` for the frozen baseline and
`REFERENCE_INDEX.json` for the 197 additions. Numeric origins are idea references,
not imports or claims that the old diagrams passed. `new` marks an original topic.
For example, CHI retry (#282) was parked pending exact credit semantics; the new
example distinguishes protocol credit type, RetryAck and link credits and models
both arrival orders. Original review dispositions have not been rewritten.

### Authoring and validation

1. Edit the appropriate Python model in `scripts/reference/units/`. Use the
   ordered IDs in `scripts/reference/manifest.json`. This code runs offline only.
2. `python3 -B scripts/reference/make_reference.py` rebuilds generated data and
   checks a test-only altered observation per new trace. Do not disable assertions.
3. Run `npm test`, `npm run test:visual`, `npm run test:security`, `npm run build`,
   `npm run licenses:check`, then `python3 -B scripts/reference/make_reference.py --check --samples dist/samples`.
   Replay checks scoped behavior, not general protocol compliance. The separate
   release archive includes the independent SystemVerilog benches and review notes.
4. Exercise `samples.spec.ts`, `learning-paths.spec.ts`, `compare.spec.ts` and
   `study-paths.spec.ts` in Chromium and Firefox. A correct generated answer key
   does not replace independent technical review of the exercise or trace.

## Historical recovery plan (superseded by the reference release above)

The library is for understanding a few useful waveforms, especially AMBA. A
large catalog is not a success metric. Each example should explain a distinct
concept, render clearly, and teach correct timing before another is added.

## Source work recovered

`origin/codex/sample-browser-library` at `093ddb4` is 18 commits ahead of the
shared base `c4c45c6`. Its 563-file change mixes browser UI, generated curriculum,
preview assets, and parser/renderer work. It is not suitable for a bulk merge.
Only the main checkout was registered when inspected on 2026-11-13.

The branch's 869 catalog records comprise 712 placeholders, 120 unvalidated
drafts, and 37 legacy entries marked reviewed. Of those legacy entries, 22 are
compatibility fixtures. Automated parse/render evidence does not establish
protocol accuracy. The handoff documents also describe an earlier architecture
than the manifest implementation at the branch tip.

## First slice

- Reuse the early browser's separation between catalog, selected preview, and
  opening a copy. Keep the existing 15 stable sample IDs and one catalog tree.
- Replace hover flyouts with a searchable dialog, protocol filters, real SVG
  previews, fit/actual-size controls, keyboard navigation, and a narrow layout.
- Make AMBA the initial category. Add concise learning notes and Arm references
  for the six existing APB/AHB/AXI examples; correct their timing before using
  them as lessons.
- Preview without touching editor state. Cancel pending work on close, protect
  later edits from asynchronous loads, and confirm dirty-document replacement
  only after the new waveform is ready.
- Preserve concurrent source-history, file-operation, and recovery work.

## Guided AMBA learning pass

That pass grew the collection to 19 samples: ten explained AMBA lessons plus the nine
existing fundamentals and Undulate examples. Four original APB traces add
write waits, read waits, back-to-back transfers, and an error after a wait.
The existing AHB and AXI traces gain staged explanations instead of duplicates.

- APB: write → read → write waits → read waits → back-to-back writes → back-to-back reads → error.
- AHB: single NONSEQ read → single NONSEQ write → two-cycle ERROR → pipelined writes with a wait → INCR reads with BUSY → WRAP4 writes.
- AXI: read address/data handshakes → independent write address/data/response.

Each lesson includes cycle highlights, signal definitions, a question with a
revealed answer, and an official Arm reference. Cycle numbers label columns. Acceptance
is described at the right-hand rising edge. Preview projections never change
the source opened in the editor. Full-size previews retain authored hscale and
keep signal names visible while scrolling.

APB timing was checked against IHI 0024E §§3.1, 3.3, 3.4 and 4.1. In particular,
read data need only be valid for completion, PREADY alone does not finish a
transfer, each back-to-back access still needs SETUP, and an error does not
promise rollback. AHB and AXI lessons reference IHI 0033C and IHI 0022H.c.

Those 19 assets were audited at their authored scales with browser font metrics:
57 bus labels fit without font compression or overflow slack. APB read and both
AHB examples now use hscale 4. The single AHB write uses 0x1234 because the
previous 0xDEADBEEF did not fit one cell at the editor's maximum hscale. New APB
read-with-waits also uses 4; the other three additions use 2. Timings were not
stretched to make labels fit. The label-fit regression test uses real Node font
metrics, both the local generic font and the wider DejaVu Sans fallback, and
actual lane geometry. It reports all failures within an asset together; browser
audit is still needed for font changes.
Compact hexadecimal values in the APB reads and the single-write AHB address
also leave room for wider system fonts on CI and user machines. Omitted leading
zeroes do not change the illustrated bus widths or transfer timing.

### Files for carrying this pass to another layout

Keep the existing browser integration from the first slice. The finalized
learning-pass files are:

- `src/shell/samples.ts` (catalog additions and AXI lesson order)
- `src/sampleLibrary/SampleBrowser.tsx`
- `src/sampleLibrary/SampleBrowser.module.css`
- `src/sampleLibrary/SamplePreview.tsx`
- `src/sampleLibrary/catalog.ts`
- `src/sampleLibrary/learningTypes.ts`
- `src/sampleLibrary/learningNotes.ts`
- `src/sampleLibrary/apbLessons.ts`
- `src/sampleLibrary/ahbLessons.ts`
- `src/sampleLibrary/axiLessons.ts`
- `src/sampleLibrary/lessonPreview.ts`
- `public/samples/amba-apb-read.json`
- `public/samples/amba-ahb-write.json`
- `public/samples/amba-ahb-transfer-types.json`
- `public/samples/amba-apb-write-wait.json`
- `public/samples/amba-apb-read-wait.json`
- `public/samples/amba-apb-back-to-back.json`
- `public/samples/amba-apb-back-to-back-reads.json`
- `public/samples/amba-apb-error.json`
- `src/sampleLibrary/SampleBrowser.test.tsx`
- `src/sampleLibrary/catalog.test.ts`
- `src/sampleLibrary/ambaLessons.test.ts`
- `src/sampleLibrary/apbTransfers.test.ts`
- `src/sampleLibrary/lessonPreview.test.ts`
- `src/sampleLibrary/sampleLabelFit.test.ts`
- `tests/e2e/samples.spec.ts`
- `docs/SAMPLE_LIBRARY_MIGRATION.md`

The full validation run also exposed an unrelated existing React-root teardown
leak in `src/main.smoke.test.tsx`; the test now unmounts the real root under act.

## Consolidated non-APB learning pass

The consolidation produced **14 examples**. APB kept its six lessons;
each other topic has two. The nine shallow fundamentals and Undulate demos have
been replaced by four complete scenarios. The old handshake waveform survives
only as a clock-resizing regression fixture, outside the shipped sample bundle.

- Fundamentals: a four-beat ready/valid packet through stalls and a source bubble;
  then a depth-two FIFO with full backpressure, simultaneous push/pop, and no
  empty bypass. Observer lanes show acceptance counts and queue occupancy.
- AHB: two pipelined writes where a data wait holds the following address; then
  a four-word read burst that distinguishes a BUSY slot from an HREADY wait.
- AXI4: a four-beat INCR read with source and receiver delays; then a write burst
  whose first data beat precedes its address handshake, with byte strobes and
  a delayed response. These replace the two single-transfer traces in place.
- Serial & analog: a full-duplex SPI Mode 0 byte decoded at its actual sample
  edges; then an ideal eight-bit SAR conversion with a held input, DAC trials,
  comparator decisions, and a calculated digital result.

Those examples gained ordered stages, signal definitions, an exercise, a primary
reference, and explicit model assumptions. SPI labels columns as half-cycles;
SAR uses uncalibrated decision steps. Their timing notes replace the synchronous
right-edge convention used by AMBA and the fundamentals. Stage highlights use
one common global column coordinate system without changing source timing.

Past JSON/YAML waveform documents informed presentation ideas—bit indices next
to serial lanes, and held analogue inputs beside DAC comparisons. The new
examples are original generic traces, with no project-specific content copied
into the public library.

The trace checks cover actual accepted beats, held stalled payloads, AHB phase
alignment, FIFO ordering and occupancy, SPI bit decoding, and SAR trial arithmetic.
Rendering checks preserve authored hscale and verify bus labels in both generic
and DejaVu Sans fonts without compression or overflow slack. Opening a lesson
loads the full source from any step.

## Rich Undulate workflows

This pass brought the collection to **16 examples**, with two adapted controller sequences
listed first in Undulate and the shorter SPI/SAR examples clearly marked Basics.
The size of a category is not a quality target. A useful example can contain a
complete multi-stage sequence when that is what makes its behavior understandable.

- **Acquisition controller: settle, sample, average.** Adapted from a delayed
  measurement-batch sequence. It retains the request/acknowledgement stages,
  readiness, initial settling counter, causal arrows, and result publication.
  This worked variant shows four complete acquisitions and a running sum; the
  earlier diagram compressed a longer batch. Only the 32-tick settling interval
  remains compressed, making the four-sample mean independently checkable.
- **Memory programming: request to completion.** Adapted from a programming-loop
  diagram. It retains early bus acknowledgement, supply preparation, array/target
  setup, two bit-programming pulses, recovery, BUSY, and a completion interrupt.
  Names, data and supply levels are generic. The schematic timeline and omitted
  intervals do not specify physical pulse widths or device voltage requirements.

Both are native YAML samples with their own ordered walkthroughs. Format-aware
loading preserves YAML when previewing, opening, editing and serializing a copy.
Legacy annotation anchors are normalized to supported syntax and logical-pixel
offsets; tests require every declared arrow to resolve and verify timing bracket
positions, rather than merely counting retained annotation objects.

Every walkthrough keeps the complete waveform in view as its cycle highlight
moves, preserving signal order and timing annotations. The sample window can
be maximized to see more rows and cycles at the authored scale.
Stage badges say Positions for schematic or
compressed diagrams, distinguishing column locations from elapsed clock cycles.

## AHB figure references

The six AHB lessons use the page numbers in Arm IHI 0033C. Each opens with a
full waveform and links to the corresponding page of the specification.

| Lesson | Arm figure | What to follow |
| --- | --- | --- |
| Single NONSEQ read | 3-1, p. 28 | Address acceptance, then the returned word on HRDATA. |
| Single NONSEQ write | 3-2, p. 28 | The write direction is captured one cycle before HWDATA completes. |
| Two-cycle ERROR | 5-1, p. 61 | An ordinary wait precedes ERROR. The manager cancels the following address. |
| Pipelined writes | 3-5, p. 29 | A two-write variation isolates the overlap of one data phase and the next address phase. |
| INCR reads with BUSY | 3-6, p. 31 | BUSY follows the first address. The subordinate waits on the third word. |
| WRAP4 writes | 3-8, p. 37 | A first-beat wait holds the pipeline. The address wraps from 0x3C to 0x30. |

## Later slices

1. Improve these worked examples through actual use before increasing the count.
   A new sample needs a distinct learning objective and enough context to explain
   its actual behavior clearly.
2. Check the original specification and the trace together; parser success alone
   does not establish correctness. Keep peripheral-specific assumptions explicit.
3. Evaluate isolated Undulate/parser improvements separately, with their own
   compatibility and regression evidence. Feature showcases belong in test
   coverage unless they form a useful, explained learning example.

Do not import the generated curriculum, planned lessons, review labels,
registries, or hundreds of thumbnails merely to fill the browser. Preserve the
old branch as source material, not as a list of promised features.

## Record-level reconciliation · 093ddb4

The current sample browser opens **All samples** with the original APB write
selected. A `#sample=` fragment selects an existing catalog ID for preview only;
it cannot supply an arbitrary file or replace an open document. Fifty-three
worked lessons are shipped in this snapshot. The historical material below is
**not** a runtime manifest and is not included in the production application.

[SAMPLE_REVIEW.tsv](SAMPLE_REVIEW.tsv) records a disposition, finding and
acceptance criterion for all 869 original IDs. `n` is the original source number
1–832. `L` keys are stable local identifiers for the 37 unnumbered legacy rows,
not new source numbers. `status` and `kind` describe the historic entry. In
particular, `reviewed` was a legacy label, not a new sign-off. Historical files
are identified by their SHA-256; `-` means there was no source file. Resolve
an original ID in `093ddb4779f9e073676091ad9499447bdcce8df9:public/samples/catalog/<group>.json`.

- **COVERED** links a teaching objective to a current sample, not approval of
  the old trace or a promise that both examples use identical values.
- **MERGE** is a variant or duplicate. Its target is a standalone record number
  or a related sample ID. A variant is not necessarily implemented yet.
- **AUTHOR**, **REBUILD**, **RETAIN** form the standalone candidate list:
  respectively a new concept, a damaged model to replace, and a usable seed
  that still needs lesson review. None is auto-imported.
- **FIXTURE** is an editor test or proposed test. **PARK** lacks an important
  prerequisite or sufficient scope. **REJECT** excludes a misleading premise
  or defective example; it does not delete historical evidence.

`importer` refers to the original file in the current parser. `none` = no asset;
`parsed` = import plus generated preview succeeded; `rejected` = importer error.
The final 10 rejections include draft 80 and nine legacy compatibility files.
The `check` field is a proposed or observed discriminator, **not** a claim that
869 simulations have run. Interpret cycle references in the context of each
finding: historical observations may differ from the live rebuild.

Run `npx vitest run src/sampleLibrary/reviewLedger.test.ts` after mapping
changes. The test pins the source identity independently of editorial changes,
prevents missing or duplicate decisions and unresolved links, and requires
live walkthroughs for every COVERED target. Preserve findings about bad old
traces even after replacing them. A new lesson must still meet the normal
semantic, negative, readability, preview and open-copy checks.
