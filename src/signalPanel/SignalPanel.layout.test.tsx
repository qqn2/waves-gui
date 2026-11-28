// @vitest-environment happy-dom
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { act, createRef } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { parseCodeToDiagram } from '../codePanel/codeSync';
import { useStore } from '../shared/store';
import { defaultView } from '../shared/store/helpers';
import type { Signal } from '../shared/types';
import { SignalPanel } from './SignalPanel';

function adcDiagram() {
  const parsed = parseCodeToDiagram(readFileSync(join(process.cwd(), 'public/samples/undulate-adc-conversion.json'), 'utf8'));
  if (parsed.ok === false) throw new Error(parsed.error);
  return parsed.diagram;
}

describe('signal list and waveform lane alignment', () => {
  let host: HTMLDivElement;
  let root: Root;

  beforeEach(() => {
    const diagram = adcDiagram();
    useStore.setState({ diagram, savedDiagram: diagram, view: defaultView(), history: [], future: [] });
    host = document.createElement('div');
    document.body.appendChild(host);
    root = createRoot(host);
  });

  afterEach(async () => {
    await act(async () => root.unmount());
    host.remove();
  });

  async function render() {
    await act(async () => root.render(<SignalPanel panelScrollRef={createRef<HTMLDivElement>()}
      scrollSync={{ signalPanelEl: null, applyCanvasScrollY: () => {}, applyPanelScrollY: () => {} }} />));
  }

  function row(name: string): HTMLElement {
    return Array.from(host.querySelectorAll<HTMLElement>('[data-signal-row]'))
      .find((element) => element.textContent?.includes(name))!;
  }

  it('fits both analogue names into their shared lane and preserves every subsequent row', async () => {
    await render();
    expect(row('VIN (V)').style.height).toBe('60px');
    expect(row('HELD (V)').style.height).toBe('40px');
    expect(row('DAC (V)').style.height).toBe('40px');
    expect(row('HELD (V)').textContent).toContain('ANA');
    expect(row('DAC (V)').textContent).toContain('ANA');
    const offsets: Record<string, number> = {};
    let y = 0;
    for (const element of Array.from(host.querySelectorAll<HTMLElement>('[data-signal-row]'))) {
      offsets[element.dataset.signalId!] = y;
      y += Number.parseFloat(element.style.height);
    }
    for (const [name, expected] of [['BUSY', 220], ['TRIAL[7:0]', 260], ['KEEP', 300], ['EOC', 340], ['DATA[7:0]', 380]] as const) {
      expect(offsets[row(name).dataset.signalId!], name).toBe(expected);
    }
    expect(y).toBe(420);

    await act(async () => row('DAC (V)').click());
    expect(useStore.getState().view.activeSignalIds).toEqual([row('DAC (V)').dataset.signalId]);
  });

  it('uses the largest overlay member height inside nested groups at fractional zoom', async () => {
    const source = adcDiagram();
    const held = source.signals.find((signal) => signal.name === 'HELD (V)') as Signal;
    const dac = source.signals.find((signal) => signal.name === 'DAC (V)') as Signal;
    const busy = source.signals.find((signal) => signal.name === 'BUSY') as Signal;
    useStore.setState({ diagram: { ...source, signals: [
      { id: 'outer', name: 'Outer', type: 'group', children: [
        { id: 'inner', name: 'Analog pair', type: 'group', children: [
          { ...held, rowHeight: 40 }, { ...dac, rowHeight: 100 },
        ] }, busy,
      ] },
    ] }, view: { ...defaultView(), zoom: 1.25 } });
    await render();
    expect(row('HELD (V)').style.height).toBe('62.5px');
    expect(row('DAC (V)').style.height).toBe('62.5px');
    expect(row('BUSY').style.height).toBe('50px');

    await act(async () => useStore.getState().toggleGroupCollapsed('inner'));
    expect(host.querySelectorAll('[data-signal-row]')).toHaveLength(1);
    expect(row('BUSY').style.height).toBe('50px');
    await act(async () => useStore.getState().toggleGroupCollapsed('inner'));
    expect(host.querySelectorAll('[data-signal-row]')).toHaveLength(3);
    expect(row('DAC (V)').style.height).toBe('62.5px');
  });
});
