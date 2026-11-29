import { StateEffect, StateField } from '@codemirror/state';
import { Decoration, EditorView } from '@codemirror/view';
import { useStore } from '../shared/store';
import { useWaveSourceGuide, type WaveSourceCell, type WaveSourceLane } from '../shared/waveSourceGuide';
import { waveCellAtRange } from './waveSourceMap';

export function waveSourceExtension(view: EditorView, lanes: WaveSourceLane[]) {
  const doc = view.state.doc;
  const clear = StateEffect.define<null>();
  const field = StateField.define<WaveSourceCell | null>({
    create(state) {
      const { from, to } = state.selection.main;
      return view.hasFocus ? waveCellAtRange(lanes, from, to) : null;
    },
    update(current, transaction) {
      if (transaction.newDoc !== doc || transaction.effects.some((effect) => effect.is(clear))) return null;
      if (!transaction.selection) return current;
      const { from, to } = transaction.selection.main;
      return waveCellAtRange(lanes, from, to);
    },
    provide: (f) => EditorView.decorations.from(f, (cell) => {
      if (!cell) return Decoration.none;
      const from = cell.lane.from + cell.step;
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
    useWaveSourceGuide.setState({ cell });
  }

  function selectInSource(id: string | null, step: number | null) {
    const lane = lanes.find((candidate) => candidate.signal.id === id);
    if (!lane || step === null || step < 0 || step >= lane.wave.length || view.state.doc !== doc) {
      view.dispatch({ effects: clear.of(null) });
      return;
    }
    const anchor = lane.from + step;
    view.dispatch({ selection: { anchor, head: anchor + 1 }, effects: EditorView.scrollIntoView(anchor) });
  }

  return { extension: [field, EditorView.updateListener.of(publish)], selectInSource };
}
