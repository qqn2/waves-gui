import { CELL_WIDTH } from '../shared/constants';
import type { DiagramState, SignalOrGroup, ViewState } from '../shared/types';
import { computeExportDimensions } from '../exportEngine/exportDimensions';
import { buildRowLayout, totalContentHeight } from '../renderer/rowLayout';
import type { LessonStage, SampleLearningNotes } from './learningTypes';

/** A read-only teaching projection; opening a copy always uses the original asset. */
export function lessonPreviewDiagram(
  diagram: DiagramState,
  stage: LessonStage,
  focusSignals: boolean,
): DiagramState {
  const names = new Set(stage.signals);
  const filter = (signals: SignalOrGroup[]): SignalOrGroup[] => signals.flatMap((signal): SignalOrGroup[] => {
    if (signal.type === 'group') {
      const children = filter(signal.children);
      return children.length ? [{ ...signal, children }] : [];
    }
    return names.has(signal.name) || /^(?:PCLK|HCLK|ACLK|clk)$/.test(signal.name) ? [signal] : [];
  });
  const signals = focusSignals ? filter(diagram.signals) : diagram.signals;
  const visibleIds = new Set(buildRowLayout(signals).map((row) => row.id));
  // Node/signal anchors follow their lanes. Diagram-positioned annotations
  // describe the full composition and must not move onto unrelated filtered rows.
  const annotations = focusSignals ? diagram.annotations?.filter((annotation) => {
    if (annotation.type === 'arrow') return annotation.from.kind === 'node' && annotation.to.kind === 'node';
    if (annotation.type === 'text' || annotation.type === 'horizontal-line') {
      return annotation.coordinateMode !== 'diagram' && annotation.signalId !== undefined && visibleIds.has(annotation.signalId);
    }
    const from = annotation.rangeFrom === undefined ? 0
      : annotation.rangeFrom.unit === 'percent' ? annotation.rangeFrom.value : NaN;
    const to = annotation.rangeTo === undefined ? 100
      : annotation.rangeTo.unit === 'percent' ? annotation.rangeTo.value : NaN;
    return (from === 0 && to === 100) || (from === 100 && to === 0);
  }) : diagram.annotations;
  return {
    ...diagram,
    signals,
    annotations,
    // The lesson heading and explanation supply this information without a
    // second, ambiguously numbered axis or clipped footnote inside the image.
    config: { ...diagram.config, head: undefined, foot: undefined },
  };
}

export function lessonHighlight(diagram: DiagramState, view: ViewState, stage: LessonStage) {
  const dims = computeExportDimensions(diagram, view);
  return {
    x: dims.labelWidth + stage.start * CELL_WIDTH * diagram.config.hscale,
    y: dims.axisOffset,
    width: (stage.end - stage.start) * CELL_WIDTH * diagram.config.hscale,
    height: totalContentHeight(buildRowLayout(diagram.signals)),
    totalWidth: dims.totalWidth,
    totalHeight: dims.totalHeight,
  };
}

export function stageCycleLabel(stage: LessonStage, unit: SampleLearningNotes['timeUnit'] = 'cycle'): string {
  const label = unit === 'half-cycle' ? 'Half-cycle' : unit === 'step' ? 'Step' : unit === 'position' ? 'Position' : 'Cycle';
  if (!Number.isInteger(stage.start) || !Number.isInteger(stage.end)) return `${label} interval ${stage.start}–${stage.end}`;
  return stage.end - stage.start === 1 ? `${label} ${stage.start}` : `${label}s ${stage.start}–${stage.end - 1}`;
}
