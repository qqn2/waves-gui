import { studyPaths } from './studyPaths';
import extensions from './reference/paths.json';

/** One source for the explorer labels, search terms and file conventions of the new paths. */
export interface LearningPath {
  id: string;
  label: string;
  description: string;
  lessons: readonly (readonly [slug: string, title: string, description: string, keywords: string])[];
}
const originalPaths = [
  {
    id: 'ddr', label: 'DDR memory', description: 'Track the open row in one bank. Count command gaps separately from data latency.',
    lessons: [
      ['activate-read', 'DDR: activate, then read', 'Separate tRCD from CAS latency and predict the first data cycle.', 'DRAM SDRAM ACT CL RL column'],
      ['row-conflict', 'DDR: row hit or conflict?', 'Find the earliest PRE, ACT and READ when two rows share a bank.', 'DRAM SDRAM precharge tRP tRCD tRAS tRTP tCCD'],
    ],
  },
  {
    id: 'pcie', label: 'PCIe', description: 'Read decoded transaction packets. Track which requests are still waiting for data.',
    lessons: [
      ['posted-write-read', 'PCIe: which request needs a reply?', 'Compare a posted Memory Write with a non-posted Memory Read and a CplD.', 'PCI Express TLP MWr MRd completion data'],
      ['reordered-completions', 'PCIe: completions in reverse order', 'Use Requester ID and Tag to match two outstanding reads to their data.', 'PCI Express TLP out-of-order CplD reordering MRd'],
      ['split-completion', 'PCIe: one read, two completions', 'Track a split read by byte count and decide when the requester can release its tag.', 'PCI Express CplD RCB length DW payload remaining bytes reassembly'],
    ],
  },
  {
    id: 'cdc', label: 'Clocks & CDC', description: 'Follow a reset or a short pulse through two sampling stages. Count edges, not elapsed steps.',
    lessons: [
      ['reset-release', 'Reset with a stopped clock', 'Compare asynchronous assertion with synchronous release and the first active cycle.', 'reset synchronizer clock domain crossing two flop'],
      ['pulse-loss', 'CDC: the missing pulse', 'Move a pulse between destination edges and see why a two-flop synchronizer can miss it.', 'clock domain crossing phase sample'],
      ['pulse-stretch', 'CDC: stretch a missed pulse', 'Compare a narrow pulse with a stretched one at the same destination edges.', 'pulse stretching synchronizer width event capture'],
    ],
  },
  {
    id: 'streams', label: 'Streams & video', description: 'Compare a packet boundary with the last pixel of a line. Both use TLAST.',
    lessons: [
      ['byte-mask', 'AXI-Stream: ten bytes in three beats', 'Decode a partial final beat with TKEEP and count back-to-back TLAST handshakes.', 'AXIS AXI4-Stream byte lanes mask packet'],
      ['video-line', 'Video: a line is not a frame', 'Rebuild a tiny image using SOF and TLAST under pixel backpressure.', 'AXIS AXI4-Stream TUSER EOL start of frame end line'],
    ],
  },
  {
    id: 'serial', label: 'Serial buses', description: 'Compare what each device drives with the actual level on the shared bus.',
    lessons: [
      ['clock-stretch', 'I²C: stretching the clock', 'See why a controller releasing SCL is not the same as observing a high level.', 'I2C IIC open drain clock stretch'],
      ['arbitration', 'I²C: who owns the bus?', 'Find the first differing address bit and the controller that loses arbitration.', 'I2C IIC open drain SDA SCL multi controller'],
      ['repeated-start', 'I²C: read a register with repeated START', 'Follow a pointer write, repeated START, one returned byte and the final NACK.', 'I2C IIC Sr SDA ACK direction register read combined transfer'],
    ],
  },
  {
    id: 'networking', label: 'Networking', description: 'Translate byte-wide MAC observations into bit times between Ethernet frames.',
    lessons: [
      ['interpacket-gap', 'Ethernet: time between frames', 'Count the interpacket gap from the end of the FCS to the first preamble byte.', 'Ethernet IFG IPG interframe gap idle GMII MAC TX 96 bit times'],
    ],
  },
  {
    id: 'cache', label: 'Caches', description: 'Follow one cache index and see which line must be written back on eviction.',
    lessons: [
      ['hit-miss', 'Cache: is the tag a match?', 'Separate a compulsory miss from a hit in a direct-mapped cache.', 'line index offset refill address'],
      ['dirty-eviction', 'Cache: evicting a dirty line', 'Reconstruct the victim address before a conflicting line takes its place.', 'write-back writeback memory tag index'],
    ],
  },
  {
    id: 'power', label: 'Low power', description: 'See when to clamp a boundary and when state can safely return.',
    lessons: [
      ['isolation', 'Isolation: protect the live side', 'Keep a switched domain isolated during shutdown and wake-up.', 'low power UPF clamp power good'],
      ['retention', 'Retention: restore the saved value', 'Distinguish the retained copy from reset state across a power cycle.', 'low power UPF save restore register'],
    ],
  },
  {
    id: 'verification', label: 'Verification', description: 'Read the trace like a checker: when does an obligation start, match or expire?',
    lessons: [
      ['deadline', 'SVA: one cycle too late', 'Check two request and acknowledgment pairs against an inclusive response window.', 'SystemVerilog assertion deadline latency bounded implication'],
    ],
  },
] as const satisfies readonly LearningPath[];

// Only this small index is needed by the editor. Notes load with the Samples dialog.
const additionalPaths: LearningPath[] = extensions.map(track => ({
  ...track,
  lessons: track.lessons.map(row => {
    if (row.length !== 4) throw new Error(`Invalid entry in ${track.id}`);
    const [slug, title, description, keywords] = row;
    return [slug, title, description, keywords] as const;
  }),
}));
const catalogPaths: readonly LearningPath[] = [
  ...originalPaths.map(path => {
    const more = additionalPaths.find(p => p.id === path.id);
    return more ? { ...more, lessons: [...path.lessons, ...more.lessons] } : path;
  }),
  ...additionalPaths.filter(path => !originalPaths.some(p => p.id === path.id)),
];

// Keep numbering, search results and the forward/back controls in the same order.
export const paths: readonly LearningPath[] = catalogPaths.map(path => {
  const chapters = studyPaths[path.id];
  if (!chapters) return path;
  const rank = new Map(chapters.flatMap(chapter => chapter.ids).map((id, i) => [id, i]));
  const order = (slug: string) => rank.get(`${path.id}/${slug}`) ?? rank.size;
  return { ...path, lessons: [...path.lessons].sort(([a], [b]) => order(a) - order(b)) };
});
