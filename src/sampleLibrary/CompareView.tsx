import { useEffect, useId, useRef, useState, type ReactNode } from 'react';
import { ArrowDown, ArrowLeftRight, ArrowUp, BookOpen, ChevronDown, Layers, Search } from 'lucide-react';
import { filterSampleLibrary, SAMPLE_LIBRARY_CATALOG, type SampleLibraryEntry } from './catalog';
import { comparisons } from './comparisons';
import { SAMPLE_LEARNING_NOTES } from './learningNotes';
import { SamplePreview } from './SamplePreview';
import styles from './CompareView.module.css';

type Side = 'A' | 'B';
type Pair = [SampleLibraryEntry, SampleLibraryEntry];
const catalog = new Map(SAMPLE_LIBRARY_CATALOG.map((entry) => [entry.id, entry]));
const suggestions = comparisons.flatMap(({ a, b, question, insight }) => {
  const left = catalog.get(a);
  const right = catalog.get(b);
  return left && right && left !== right ? [{ left, right, question, insight }] : [];
});

function partner(entry: SampleLibraryEntry) {
  const match = suggestions.find(({ left, right }) => left.id === entry.id || right.id === entry.id);
  if (match) return match.left.id === entry.id ? match.right : match.left;
  const others = SAMPLE_LIBRARY_CATALOG.filter((item) => item.id !== entry.id);
  return others.find((item) => SAMPLE_LEARNING_NOTES[item.id]?.protocol === SAMPLE_LEARNING_NOTES[entry.id]?.protocol)
    ?? others.find((item) => item.category === entry.category) ?? others[0];
}

type Choice = { id: string; title: string; detail: string; choose: () => void };
type PickerProps = { side?: Side; choices: (query: string) => Choice[] };

function Picker({ side, choices }: PickerProps) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const [active, setActive] = useState(0);
  const trigger = useRef<HTMLButtonElement>(null);
  const menu = useRef<HTMLDivElement>(null);
  const listId = useId();
  const results = open ? choices(query) : [];
  const label = side ? `Search samples for ${side}` : 'Search suggested pairs';

  useEffect(() => {
    if (!open) return;
    menu.current?.querySelector('input')?.focus({ preventScroll: true });
    menu.current?.scrollIntoView?.({ block: 'nearest' });
  }, [open]);

  useEffect(() => {
    if (open) menu.current?.querySelector('[aria-selected="true"]')?.scrollIntoView?.({ block: 'nearest' });
  }, [open, active, query]);

  const close = () => {
    setOpen(false);
    trigger.current?.focus({ preventScroll: true });
  };
  const select = (item: Choice) => {
    close();
    item.choose();
  };

  return <div onBlur={(event) => {
    if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false);
  }} onKeyDown={(event) => {
    if (open && event.key === 'Escape') {
      event.preventDefault();
      close();
    }
  }}>
    <button ref={trigger} type="button" className={styles.action} aria-label={side ? `Change sample ${side}` : 'Suggested pairs'}
      data-change-sample={side} aria-expanded={open} aria-haspopup="listbox" aria-controls={open ? listId : undefined}
      onClick={() => { setActive(0); setQuery(''); setOpen(!open); }}>
      {side ? 'Change' : <><Layers size={15} aria-hidden />Suggested pairs</>}<ChevronDown size={14} aria-hidden />
    </button>
    {open && <div ref={menu} className={styles.menu}>
      <label className={styles.find}><Search size={15} aria-hidden />
        <input role="combobox" aria-label={label} aria-expanded="true" aria-controls={listId} autoComplete="off"
          aria-autocomplete="list" aria-activedescendant={results.length ? `${listId}-${active}` : undefined}
          placeholder={side ? 'Search all samples and signals…' : 'Search questions or samples…'} value={query}
          onChange={(event) => { setQuery(event.target.value); setActive(0); }}
          onKeyDown={(event) => {
            if (event.nativeEvent.isComposing || !results.length) return;
            if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
              event.preventDefault();
              setActive((active + (event.key === 'ArrowDown' ? 1 : -1) + results.length) % results.length);
            } else if (event.key === 'Enter') {
              event.preventDefault();
              select(results[active]);
            }
          }} />
      </label>
      <div id={listId} role="listbox" aria-label={side ? `Samples for ${side}` : 'Suggested pairs'} className={styles.options}>
        {results.map((item, index) => <div role="option" key={item.id} id={`${listId}-${index}`} aria-selected={index === active}
          onMouseDown={(event) => event.preventDefault()} onClick={() => select(item)}>
          <strong>{item.title}</strong><span>{item.detail}</span>
        </div>)}
      </div>
      {!results.length && <p role="status">No matches. Try another search.</p>}
    </div>}
  </div>;
}

type CompareProps = { initial: SampleLibraryEntry; onLearn: (id: string) => void; renderNotes: (id: string) => ReactNode };

export function CompareView({ initial, onLearn, renderNotes }: CompareProps) {
  const [pair, setPair] = useState<Pair>(() => [initial, partner(initial)]);
  const [a, b] = pair;
  const panels = useRef<HTMLDivElement>(null);
  const changedSide = useRef<Side | null>(null);
  const prompt = suggestions.find(({ left, right }) => (left.id === a.id && right.id === b.id) || (left.id === b.id && right.id === a.id));

  useEffect(() => {
    if (!changedSide.current) return;
    // Replacing a lesson also replaces its picker. Keep keyboard focus on that side.
    panels.current?.querySelector<HTMLButtonElement>(`[data-change-sample="${changedSide.current}"]`)?.focus();
    changedSide.current = null;
  }, [pair]);

  const suggestedChoices = (query: string) => {
    const words = query.toLowerCase().trim().split(/\s+/);
    return suggestions.map(({ left, right, question }) => ({
      id: `${left.id}:${right.id}`, title: question,
      detail: `${left.title}  /  ${right.title}`,
      choose: () => setPair([left, right]),
    })).filter(({ title, detail }) => words.every((word) => `${title} ${detail}`.toLowerCase().includes(word)));
  };

  return <section className={styles.view} aria-label="Compare waveforms">
    <div className={styles.toolbar}>
      <Picker choices={suggestedChoices} />
      <div className={styles.prompt} aria-live="polite">
        {prompt ? <details key={prompt.question}>
          <summary>{prompt.question} <span>Insight</span></summary>
          <p>{prompt.insight}</p>
        </details> : <strong>Which signals mark the key event in each waveform?</strong>}
      </div>
      <button type="button" className={styles.action} aria-label="Swap samples" onClick={() => setPair([b, a])}>
        <ArrowLeftRight size={15} aria-hidden />Swap
      </button>
    </div>
    <div className={styles.panels} ref={panels}>
      {pair.map((entry, index) => {
        const side = index === 0 ? 'A' : 'B';
        const otherSide = side === 'A' ? 'B' : 'A';
        const other = side === 'A' ? b : a;
        const choices = (query: string) => filterSampleLibrary(SAMPLE_LIBRARY_CATALOG, 'all', query)
          .filter((item) => item.id !== other.id)
          .map((item) => ({
            id: item.id, title: item.title, detail: item.categoryLabel,
            choose: () => {
              changedSide.current = side;
              setPair(side === 'A' ? [item, b] : [a, item]);
            },
          }));
        // Key by lesson, not pane: stage, scale and scroll travel with the sample on swap.
        return <section key={entry.id} className={styles.panel} data-compare-side={side} data-compare-id={entry.id} aria-label={`Sample ${side}: ${entry.title}`}>
          <header className={styles.panelHeader}>
            <div className={styles.side}>
              <span className={styles.badge}>{side}</span>
              <button type="button" className={styles.jump} onClick={() => {
                const target = panels.current?.querySelector<HTMLButtonElement>(`[data-change-sample="${otherSide}"]`);
                target?.focus({ preventScroll: true });
                target?.closest('section')?.scrollIntoView({ block: 'start' });
              }}>
                Go to {otherSide}{side === 'A' ? <ArrowDown size={13} aria-hidden /> : <ArrowUp size={13} aria-hidden />}
              </button>
            </div>
            <h3>{entry.title}</h3>
            <Picker side={side} choices={choices} />
            <button type="button" className={styles.action} aria-label={`View ${side} in Learn`} onClick={() => onLearn(entry.id)}>
              <BookOpen size={14} aria-hidden />Learn
            </button>
          </header>
          <SamplePreview entry={entry} lesson={SAMPLE_LEARNING_NOTES[entry.id]} />
          {renderNotes(entry.id)}
        </section>;
      })}
    </div>
  </section>;
}
