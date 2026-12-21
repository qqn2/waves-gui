export interface LessonStage {
  title: string;
  /** Global waveform columns [start, end), independent of the lesson's timing convention. */
  start: number;
  end: number;
  description: string;
  signals: string[];
}

interface LessonReference {
  label: string;
  url: string;
}

export interface SampleLearningNotes {
  protocol: 'APB' | 'AHB' | 'AXI' | 'Fundamentals' | 'Undulate'
    | 'DDR' | 'PCIe' | 'CDC' | 'Streams' | 'Verification' | 'Cache' | 'Serial' | 'Power' | 'Ethernet'
    | 'IOMMU' | 'SRAM' | 'Interconnect' | 'DMA' | 'Logic' | 'Coherence' | 'NoC' | 'Firmware'
    | 'Wishbone & TileLink' | 'CXL & UCIe' | 'Display & camera' | 'USB' | 'Peripherals';
  level?: 'worked';
  /** Defaults to clock cycles sampled at each column's right-hand rising edge. */
  timeUnit?: 'cycle' | 'half-cycle' | 'step' | 'position';
  timingNote?: string;
  modelNote?: string;
  order: number;
  summary: string;
  stages: LessonStage[];
  signals: Array<{ name: string; meaning: string }>;
  exercise: { question: string; answer: string };
  reference?: LessonReference;
  additionalReferences?: LessonReference[];
}
