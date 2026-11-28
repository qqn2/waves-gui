import { afterEach, describe, expect, it } from 'vitest';
import { hitTest } from '../renderer/hitTest';
import { CELL_WIDTH, TIME_AXIS_HEIGHT } from '../shared/constants';
import { useStore } from '../shared/store';
import { defaultView } from '../shared/store/helpers';
import type { Signal } from '../shared/types';
import { fromUndulateJSON } from '../undulateBridge';
import { analoguePaintCancel, analoguePaintPointerDown, analoguePaintPointerUp } from './analoguePaintTool';

describe('painting an analogue overlay', () => {
  afterEach(() => analoguePaintCancel(null));

  it('edits the selected DAC lane and preserves the held sample, including undo', () => {
    const diagram = fromUndulateJSON({ signal: [
      { name: 'HELD', wave: 's...', analogue: [0.626], overlay: true },
      { name: 'DAC', wave: 's...', analogue: [0.5] },
    ] });
    const [held, dac] = diagram.signals as Signal[];
    useStore.setState({ diagram, savedDiagram: diagram, history: [], future: [], view: {
      ...defaultView(), selectedTool: 'analogue-paint', activeSignalIds: [dac.id], activeAnalogueValue: 0.75,
    } });
    const event = { button: 0, pointerId: 1, offsetX: CELL_WIDTH + 10, offsetY: TIME_AXIS_HEIGHT + 10 } as PointerEvent;
    const hit = hitTest(event.offsetX, event.offsetY, diagram, useStore.getState().view);

    analoguePaintPointerDown(event, hit, null);
    analoguePaintPointerUp(event, null);

    const [afterHeld, afterDac] = useStore.getState().diagram.signals as Signal[];
    expect(afterHeld).toEqual(held);
    expect(afterDac.analogueCells![1].value).toBe(0.75);
    expect(useStore.getState().view.activeSignalIds).toEqual([dac.id]);
    expect(useStore.getState().history).toHaveLength(1);
    useStore.getState().undo();
    expect(useStore.getState().diagram).toEqual(diagram);
  });
});
