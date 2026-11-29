import { StateEffect, StateField } from '@codemirror/state';
import { Decoration, EditorView } from '@codemirror/view';
import { useStore } from '../shared/store';
import { useWaveSourceGuide, type WaveSourceCell, type WaveSourceLane } from '../shared/waveSourceGuide';
import { waveCellAtRange } from './waveSourceMap';

export function waveSourceExtension(view: EditorView, lanes: WaveSourceLane[]) {
  const doc = view.state.doc;
  const canvasSelection = StateEffect.define<WaveSourceCell | null>();
  const field = StateField.define<WaveSourceCell | null>({
    create(state) {
      const { from, to } = state.selection.main;
      return view.hasFocus ? waveCellAtRange(lanes, from, to) : null;
    },
    update(current, transaction) {
      if (transaction.newDoc !== doc) return null;
      for (const effect of transaction.effects) {
        if (effect.is(canvasSelection)) return effect.value;
      }
      if (!transaction.selection) return current;
      const { from, to } = transaction.selection.main;
      return waveCellAtRange(lanes, from, to);
    },
    provide: (f) => EditorView.decorations.from(f, (cell) => {
      if (!cell) return Decoration.none;
      const from = cell.lane.from + cell.step % cell.lane.wave.length;
      return Decoration.set([Decoration.mark({ class: 'cm-waveSourceChar' }).range(from, from + 1)]);
    }),
  });

  function publish() {
    const cell = view.state.field(field);
    if (useWaveSourceGuide.getState().cell === cell) return;
    for (const id of cell?.lane.parents ?? []) {
      const store = useStore.getState();
      if (store.view.collapsedGroupIds.includes(id)) store.toggleGroupCollapsed(id);
    }
    // Overlaid analogue lanes share a row. Keep canvas picking on the trace
    // whose source the user selected, just like selection in the signal list.
    if (cell?.lane.signal.type === 'analogue' && view.hasFocus) {
      const store = useStore.getState();
      const active = store.view.activeSignalIds;
      if (active.length !== 1 || active[0] !== cell.lane.signal.id) {
        store.setActiveSignalIds([cell.lane.signal.id]);
      }
    }
    useWaveSourceGuide.setState({ cell });
  }

  function selectInSource(id: string | null, step: number | null) {
    const lane = lanes.find((candidate) => candidate.signal.id === id);
    if (!lane || step === null || step < 0 || step >= lane.cellCount || view.state.doc !== doc) {
      view.dispatch({ effects: canvasSelection.of(null) });
      return;
    }
    const anchor = lane.from + step % lane.wave.length;
    view.dispatch({
      selection: { anchor, head: anchor + 1 },
      effects: [EditorView.scrollIntoView(anchor), canvasSelection.of({ lane, step })],
    });
  }

  return { extension: [field, EditorView.updateListener.of(publish)], selectInSource };
}
