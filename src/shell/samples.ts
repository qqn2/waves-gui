import { paths, type LearningPath } from '../sampleLibrary/paths';
import { useStore } from '../shared/store';
import { parseSampleSource } from './sampleSource';
import { currentFileSession, forgetCurrentFileHandle } from './FileOperations';

export interface SampleLeaf {
  kind: 'sample';
  /** Stable path id, e.g. `amba/apb/write` — mirrors future waves.library layout */
  id: string;
  title: string;
  description: string;
  /** File name under /samples/ (public/) */
  file: string;
}

export interface SampleFolder {
  kind: 'folder';
  label: string;
  children: SampleTreeNode[];
}

export type SampleTreeNode = SampleLeaf | SampleFolder;

/** @deprecated Use SampleLeaf — kept for callers that expect the old flat record shape */
export type SampleDiagram = SampleLeaf;

/**
 * Hierarchical sample catalog. Add folders and leaves here as waves.library grows;
 * file paths stay under public/samples/ until assets are reorganized on disk.
 */
export const SAMPLE_LIBRARY: SampleTreeNode[] = [
  {
    kind: 'folder',
    label: 'AMBA',
    children: [
      {
        kind: 'folder',
        label: 'APB',
        children: [
          {
            kind: 'sample',
            id: 'amba/apb/write',
            title: 'Write without wait states',
            description: 'Hold address and write data through SETUP and ACCESS',
            file: 'amba-apb-write.json',
          },
          {
            kind: 'sample',
            id: 'amba/apb/read',
            title: 'Read without wait states',
            description: 'Read data completes when PSEL, PENABLE, and PREADY are high',
            file: 'amba-apb-read.json',
          },
          {
            kind: 'sample',
            id: 'amba/apb/write-wait',
            title: 'Write with wait states',
            description: 'Hold the request stable while PREADY extends ACCESS',
            file: 'amba-apb-write-wait.json',
          },
          {
            kind: 'sample',
            id: 'amba/apb/read-wait',
            title: 'Read with wait states',
            description: 'Wait for completion before sampling PRDATA',
            file: 'amba-apb-read-wait.json',
          },
          {
            kind: 'sample',
            id: 'amba/apb/back-to-back',
            title: 'Back-to-back writes',
            description: 'Keep PSEL high while each write gets its own SETUP cycle',
            file: 'amba-apb-back-to-back.json',
          },
          {
            kind: 'sample',
            id: 'amba/apb/back-to-back-reads',
            title: 'Back-to-back reads',
            description: 'Read two registers from one peripheral without wait states',
            file: 'amba-apb-back-to-back-reads.json',
          },
          {
            kind: 'sample',
            id: 'amba/apb/error',
            title: 'Error response after a wait',
            description: 'Complete a write with PREADY and report its error through PSLVERR',
            file: 'amba-apb-error.json',
          },
          {
            kind: 'sample',
            id: 'amba/apb/write-strobes',
            title: 'Partial write with byte strobes',
            description: 'Apply PSTRB to update selected byte lanes without changing their neighbours',
            file: 'amba-apb-write-strobes.json',
          },
          {
            kind: 'sample',
            id: 'amba/apb/clear-flags',
            title: 'Write one to clear status flags',
            description: 'Separate peripheral W1C behaviour from bus completion',
            file: 'amba-apb-clear-flags.json',
          },
          {
            kind: 'sample',
            id: 'amba/apb/target-switch',
            title: 'Switch targets without an idle cycle',
            description: 'Hold the first select through a wait, then give the next peripheral its own SETUP',
            file: 'amba-apb-target-switch.json',
          },
        ],
      },
      {
        kind: 'folder',
        label: 'AHB',
        children: [
          {
            kind: 'sample',
            id: 'amba/ahb/single-read',
            title: 'Single NONSEQ read',
            description: 'Accept one address, then read its word on the next rising edge',
            file: 'amba-ahb-single-read.json',
          },
          {
            kind: 'sample',
            id: 'amba/ahb/single-write',
            title: 'Single NONSEQ write',
            description: 'Match write data to the address accepted one clock earlier',
            file: 'amba-ahb-single-write.json',
          },
          {
            kind: 'sample',
            id: 'amba/ahb/error',
            title: 'Two-cycle ERROR response',
            description: 'Follow a rejected write and cancel the pending address',
            file: 'amba-ahb-error.json',
          },
          {
            kind: 'sample',
            id: 'amba/ahb/write',
            title: 'Pipelined writes with a wait',
            description: 'Two writes: a stalled data phase holds the next address, then both advance together',
            file: 'amba-ahb-write.json',
          },
          {
            kind: 'sample',
            id: 'amba/ahb/transfer-types',
            title: 'Read burst: BUSY and wait states',
            description: 'Four returned words distinguish a manager’s BUSY slot from a subordinate’s wait',
            file: 'amba-ahb-transfer-types.json',
          },
          {
            kind: 'sample',
            id: 'amba/ahb/wrap4',
            title: 'WRAP4 write burst',
            description: 'Track four words across a wrap boundary and a first-beat wait',
            file: 'amba-ahb-wrap4.json',
          },
          {
            kind: 'sample',
            id: 'amba/ahb/pipeline-stall',
            title: 'Pipeline stall: match address and data',
            description: 'Track the next request while a previous data phase waits',
            file: 'amba-ahb-pipeline-stall.json',
          },
        ],
      },
      {
        kind: 'folder',
        label: 'AXI',
        children: [
          {
            kind: 'sample',
            id: 'amba/axi/read',
            title: 'Four-beat read with backpressure',
            description: 'An INCR burst with receiver stalls, a source bubble, and a held final RLAST beat',
            file: 'amba-axi-read.json',
          },
          {
            kind: 'sample',
            id: 'amba/axi/write',
            title: 'Write burst: data before address',
            description: 'Four data beats, independent AW/W handshakes, byte strobes, and one final response',
            file: 'amba-axi-write.json',
          },
          {
            kind: 'sample',
            id: 'amba/axi/data-first',
            title: 'Single transfer: W before AW',
            description: 'Separate the data handshake from the address and response on a single write',
            file: 'amba-axi-data-first.json',
          },
          {
            kind: 'sample',
            id: 'amba/axi/delayed-response',
            title: 'Delayed error response',
            description: 'Follow a SLVERR through B channel backpressure after a completed write request',
            file: 'amba-axi-delayed-response.json',
          },
          {
            kind: 'sample',
            id: 'amba/axi/held-address',
            title: 'Address stability under backpressure',
            description: 'Find a hidden AWADDR fault that counting handshakes would miss',
            file: 'amba-axi-held-address.json',
          },
          {
            kind: 'sample',
            id: 'amba/axi/outstanding-reads',
            title: 'Two outstanding AXI4-Lite reads',
            description: 'Track two accepted addresses, a stalled response and in-order retirement without transaction IDs',
            file: 'amba-axi-outstanding-reads.json',
          },
        ],
      },
    ],
  },
  {
    kind: 'folder',
    label: 'Fundamentals',
    children: [
      {
        kind: 'sample',
        id: 'general/ready-valid',
        title: 'Ready/valid: a packet under pressure',
        description: 'Follow a four-beat packet through a source bubble, receiver stalls, and a held final marker',
        file: 'ready-valid-pipeline.json',
      },
      {
        kind: 'sample',
        id: 'general/synchronous-fifo',
        title: 'FIFO: fill, stall, and drain',
        description: 'Track a two-entry FIFO through full backpressure and simultaneous enqueue/dequeue',
        file: 'synchronous-fifo.json',
      },
      {
        kind: 'sample',
        id: 'general/clock-enable',
        title: 'Clock enable: reset wins',
        description: 'Predict which value the register keeps when enable and reset compete',
        file: 'clock-enable.json',
      },
      {
        kind: 'sample',
        id: 'general/edge-detector',
        title: 'Edge detector: one pulse per rise',
        description: 'Distinguish a sampled transition from a sustained high level',
        file: 'edge-detector.json',
      },
      {
        kind: 'sample',
        id: 'general/elastic-buffer',
        title: 'Elastic buffer: drain and refill',
        description: 'Replace a pending beat on the same edge that accepts it downstream',
        file: 'elastic-buffer.json',
      },
      {
        kind: 'sample',
        id: 'general/credit-recovery',
        title: 'Credit recovery: when can I send again?',
        description: 'Spend the last credit and distinguish its return from permission to send the pending word',
        file: 'credit-recovery.json',
      },
      {
        kind: 'sample',
        id: 'general/pipeline-flush',
        title: 'Pipeline flush: which writes survive?',
        description: 'Distinguish holding a stalled instruction from killing a younger wrong-path operation',
        file: 'pipeline-flush.json',
      },
    ],
  },
  ...paths.map(({ id, label, lessons }: LearningPath): SampleFolder => ({
    kind: 'folder', label,
    children: lessons.map(([slug, title, description]): SampleLeaf => ({
      kind: 'sample', id: `${id}/${slug}`, title, description, file: `${id}-${slug}.json`,
    })),
  })),
  {
    kind: 'folder',
    label: 'Undulate',
    children: [
      {
        kind: 'sample',
        id: 'undulate/conversion-average',
        title: 'Acquisition controller: settle, sample, average',
        description: 'Follow request and acknowledgement, settling delay, four conversions, and one averaged result',
        file: 'undulate-conversion-average.yaml',
      },
      {
        kind: 'sample',
        id: 'undulate/program-sequence',
        title: 'Memory programming: request to completion',
        description: 'Supply preparation, an early request acknowledgement, repeated programming pulses, recovery, and a later completion interrupt',
        file: 'undulate-program-sequence.yaml',
      },
      {
        kind: 'sample',
        id: 'undulate/spi-mode0',
        title: 'SPI Mode 0: exchange a byte',
        description: 'Decode MOSI and MISO bit by bit; distinguish falling-edge launch from rising-edge sampling',
        file: 'undulate-spi-mode0.json',
      },
      {
        kind: 'sample',
        id: 'undulate/adc-conversion',
        title: 'SAR ADC: from voltage to bits',
        description: 'Follow an analogue sample through eight DAC trials, comparator decisions, and a digital result',
        file: 'undulate-adc-conversion.json',
      },
    ],
  },
];

/** Flat leaf list — useful for validation tests and bulk operations */
export function collectSampleLeaves(nodes: SampleTreeNode[] = SAMPLE_LIBRARY): SampleLeaf[] {
  const leaves: SampleLeaf[] = [];
  const walk = (list: SampleTreeNode[]) => {
    for (const node of list) {
      if (node.kind === 'sample') leaves.push(node);
      else walk(node.children);
    }
  };
  walk(nodes);
  return leaves;
}

/** @deprecated Prefer SAMPLE_LIBRARY — flat list derived from the tree */
export const SAMPLE_DIAGRAMS: SampleLeaf[] = collectSampleLeaves();

export function findSampleById(sampleId: string): SampleLeaf | undefined {
  return collectSampleLeaves().find((s) => s.id === sampleId);
}

const baseUrl = (import.meta.env.BASE_URL ?? '/').replace(/\/?$/, '/');

export function sampleAssetUrl(file: string): string {
  return `${baseUrl}samples/${file}`;
}

function confirmDiscardIfDirty(): boolean {
  const { view } = useStore.getState();
  if (!view.isDirty && view.sourceDraftDirty !== true) return true;
  return window.confirm('Discard unsaved changes and load the sample?');
}

let sampleLoadRequest = 0;

/** Open a fresh sample copy only while the initiating document is unchanged. */
export async function loadSampleDiagram(sampleId: string, signal?: AbortSignal): Promise<boolean> {
  const request = ++sampleLoadRequest;
  if (signal?.aborted) return false;
  const sample = findSampleById(sampleId);
  if (!sample) throw new Error(`Unknown sample: ${sampleId}`);

  const session = currentFileSession();
  let documentChanged = false;
  const unsubscribe = useStore.subscribe((state, previous) => {
    if (
      state.diagram !== previous.diagram
      || state.savedDiagram !== previous.savedDiagram
      || state.view.sourceDraft !== previous.view.sourceDraft
      || state.view.sourceDraftDirty !== previous.view.sourceDraftDirty
      || state.view.fileName !== previous.view.fileName
    ) documentChanged = true;
  });
  const isCurrent = () => !signal?.aborted
    && request === sampleLoadRequest
    && !documentChanged
    && session === currentFileSession();

  try {
    const res = await fetch(sampleAssetUrl(sample.file), { signal });
    if (!isCurrent()) return false;
    if (!res.ok) throw new Error(`Could not load sample (${res.status})`);
    const source = await res.text();
    if (!isCurrent()) return false;
    const parsed = parseSampleSource(source, sample.file, sample.id.startsWith('undulate/'));
    if (parsed.ok === false) throw new Error(parsed.error);
    // Fetching or parsing must never discard the current source draft. Ask only
    // after the replacement is ready, and check again before committing it.
    if (!confirmDiscardIfDirty() || !isCurrent()) return false;
    forgetCurrentFileHandle();
    useStore.getState().loadDiagram(parsed.diagram);
    useStore.getState().markClean(sample.file);
    return true;
  } catch (error) {
    if (!isCurrent() || (error instanceof Error && error.name === 'AbortError')) return false;
    throw error instanceof Error ? error : new Error('Could not load sample diagram');
  } finally {
    unsubscribe();
  }
}
