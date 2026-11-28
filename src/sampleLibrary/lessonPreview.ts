import { CELL_WIDTH } from '../shared/constants';
import type { DiagramState } from '../shared/types';
import type { ExportDimensions } from '../exportEngine/exportDimensions';
import type { LessonStage, SampleLearningNotes } from './learningTypes';

/** A read-only teaching projection; opening a copy always uses the original asset. */
export function lessonPreviewDiagram(diagram: DiagramState): DiagramState {
  // The lesson heading and explanation replace the source title and footnote.
  return { ...diagram, config: { ...diagram.config, head: undefined, foot: undefined } };
}

export function lessonHighlight(dims: ExportDimensions, hscale: number, stage: LessonStage) {
  return {
    x: dims.labelWidth + stage.start * CELL_WIDTH * hscale,
    y: dims.axisOffset,
    width: (stage.end - stage.start) * CELL_WIDTH * hscale,
    height: dims.totalHeight - dims.axisOffset,
  };
}

export function stageCycleLabel(stage: LessonStage, unit: SampleLearningNotes['timeUnit'] = 'cycle'): string {
  const label = unit === 'half-cycle' ? 'Half-cycle' : unit === 'step' ? 'Step' : unit === 'position' ? 'Position' : 'Cycle';
  if (!Number.isInteger(stage.start) || !Number.isInteger(stage.end)) return `${label} interval ${stage.start}–${stage.end}`;
  return stage.end - stage.start === 1 ? `${label} ${stage.start}` : `${label}s ${stage.start}–${stage.end - 1}`;
}
