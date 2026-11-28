import type { DiagramState, Signal, SignalOrGroup, ViewState } from '../shared/types';
import { CELL_WIDTH, TIME_AXIS_HEIGHT } from '../shared/constants';
import { buildRowLayout } from './rowLayout';
import { measureHeadFoot } from './renderHeadFoot';
import { canvasToLogicalX, canvasToLogicalY, type ViewTransform } from './coordinates';
import { stepAtLogicalXForSignal } from './laneTiming';
import { hitTestDiagramEdge } from './edgeLayout';
import { hitTestStepGlitchBoundary } from './glitchHitTest';
import { hitTestStepGapBoundary } from './stepGapHitTest';
import { hitTestAnnotation } from './annotationLayout';

export interface HitTestResult {
  signalId: string | null;
  signalType: 'bit' | 'vector' | 'analogue' | 'group' | null;
  step: number | null;
  half: 'top' | 'bottom' | null;
  isLabelArea: boolean;
  isTimeAxis: boolean;
  edgeIndex: number | null;
  annotationId: string | null;
  /** Canvas-space pointer X, attached by the interactive canvas on hover. */
  canvasX?: number;
}

const MISS: HitTestResult = {
  signalId: null,
  signalType: null,
  step: null,
  half: null,
  isLabelArea: false,
  isTimeAxis: false,
  edgeIndex: null,
  annotationId: null,
};

function buildSignalById(signals: SignalOrGroup[]): Map<string, Signal> {
  const map = new Map<string, Signal>();
  const walk = (list: SignalOrGroup[]) => {
    for (const item of list) {
      if (item.type === 'group') walk(item.children);
      else map.set(item.id, item);
    }
  };
  walk(signals);
  return map;
}

export function hitTest(
  canvasX: number,
  canvasY: number,
  diagram: DiagramState,
  view: ViewState,
): HitTestResult {
  const transform: ViewTransform = {
    zoom: view.zoom,
    hscale: diagram.config.hscale,
    scrollX: view.scrollX,
    scrollY: view.scrollY,
  };

  const axisOffset = TIME_AXIS_HEIGHT;
  const { headHeight } = measureHeadFoot(diagram.config);
  const waveformTop = axisOffset + headHeight;

  if (canvasY >= 0 && canvasY < TIME_AXIS_HEIGHT) {
    const logicalX = canvasToLogicalX(canvasX, transform);
    const raw = Math.floor(logicalX / CELL_WIDTH);
    const step =
      raw >= 0 && raw < diagram.config.totalSteps ? raw : null;
    return { ...MISS, isTimeAxis: true, step };
  }

  // The title is fixed while signal rows scroll underneath it.
  if (canvasY < waveformTop) return MISS;

  const logicalX = canvasToLogicalX(canvasX, transform);
  const logicalY = canvasToLogicalY(canvasY - waveformTop, transform);
  const rows = buildRowLayout(diagram.signals, view.collapsedGroupIds);

  if (view.selectedTool === 'cursor' || view.selectedTool === 'select') {
    const annotationId = hitTestAnnotation(
      canvasX,
      canvasY,
      diagram,
      rows,
      transform,
      waveformTop,
    );
    if (annotationId) return { ...MISS, annotationId };
  }

  const edgeToolActive =
    view.selectedTool === 'arrow' || view.selectedTool === 'timespan';
  if (!edgeToolActive) {
    const edgeIndex = hitTestDiagramEdge(canvasX, canvasY, diagram, view);
    if (edgeIndex !== null) {
      return { ...MISS, edgeIndex };
    }
  }

  const signalById = buildSignalById(diagram.signals);
  const totalSteps = diagram.config.totalSteps;
  const hitRows = rows.filter((row) => logicalY >= row.y && logicalY < row.y + row.height);
  // Overlay members share one canvas row. A lane selected in the signal list
  // must remain the editing target instead of silently painting the first one.
  const selectedOverlayRow = hitRows.length > 1 && view.activeSignalIds.length === 1
    ? hitRows.find((row) => row.type === 'analogue' && row.id === view.activeSignalIds[0])
    : undefined;

  for (const row of selectedOverlayRow ? [selectedOverlayRow] : hitRows) {

    if (row.type === 'group') {
      const raw = Math.floor(logicalX / CELL_WIDTH);
      const step =
        raw >= 0 && raw < totalSteps ? raw : null;
      return {
        ...MISS,
        signalId: row.id,
        signalType: 'group',
        step,
        edgeIndex: null,
      };
    }

    const signal = signalById.get(row.id);
    let step =
      signal !== undefined
        ? stepAtLogicalXForSignal(logicalX, signal, totalSteps)
        : null;

    if (step === null && signal !== undefined) {
      const glitch = hitTestStepGlitchBoundary(canvasX, canvasY, diagram, view);
      if (glitch && glitch.signalId === row.id) {
        step = glitch.boundaryIndex;
      } else {
        const gap = hitTestStepGapBoundary(canvasX, canvasY, diagram, view);
        if (gap && gap.signalId === row.id) {
          step = gap.boundaryIndex;
        }
      }
    }

    if (step === null) {
      return MISS;
    }

    let half: 'top' | 'bottom' | null = null;
    if (row.type === 'bit') {
      const mid = row.y + row.height / 2;
      half = logicalY < mid ? 'top' : 'bottom';
    }

    const signalType: HitTestResult['signalType'] =
      row.type === 'spacer' ? 'bit' : row.type;

    return {
      signalId: row.id,
      signalType,
      step,
      half,
      isLabelArea: false,
      isTimeAxis: false,
      edgeIndex: null,
      annotationId: null,
    };
  }

  return MISS;
}
