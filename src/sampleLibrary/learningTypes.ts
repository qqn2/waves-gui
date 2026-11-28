export interface LessonStage {
  title: string;
  /** Global waveform columns [start, end), independent of the lesson's timing convention. */
  start: number;
  end: number;
  description: string;
  signals: string[];
}

export interface SampleLearningNotes {
  protocol: 'APB' | 'AHB' | 'AXI' | 'Fundamentals' | 'Undulate';
  level?: 'worked';
  /** Start with the complete annotated sequence rather than a subset of lanes. */
  overviewFirst?: boolean;
  /** Defaults to clock cycles sampled at each column's right-hand rising edge. */
  timeUnit?: 'cycle' | 'half-cycle' | 'step' | 'position';
  timingNote?: string;
  modelNote?: string;
  order: number;
  summary: string;
  objective: string;
  stages: LessonStage[];
  signals: Array<{ name: string; meaning: string }>;
  takeaway: string;
  exercise: { question: string; answer: string };
  reference?: { label: string; url: string };
}
