import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from 'react';
import { ArrowLeft, ArrowUpRight, BookOpen, ChevronRight, Columns2, Maximize, Minimize, Search, X } from 'lucide-react';
import { loadSampleDiagram } from '../shell/samples';
import {
  filterSampleLibrary,
  SAMPLE_LIBRARY_CATALOG,
  SAMPLE_LIBRARY_CATEGORIES,
  type SampleLibraryCategory,
} from './catalog';
import { StudyGuide } from './StudyGuide';
import { CompareView } from './CompareView';
import { Prediction } from './Prediction';
import { SamplePreview } from './SamplePreview';
import { protocolLessons, SAMPLE_LEARNING_NOTES } from './learningNotes';
import styles from './SampleBrowser.module.css';

type CategoryId = SampleLibraryCategory['id'];
type Protocol = 'all' | 'apb' | 'ahb' | 'axi';
export function SampleBrowser({ onClose, initialId = 'amba/apb/write' }: { onClose: () => void; initialId?: string }) {
  const [category, setCategory] = useState<CategoryId>('all');
  const [protocol, setProtocol] = useState<Protocol>('all');
  const [query, setQuery] = useState('');
  const [selectedId, setSelectedId] = useState(initialId);
  const [comparing, setComparing] = useState(false);
  const [maximized, setMaximized] = useState(false);
  const sizeAction = maximized ? 'Restore sample window size' : 'Maximize sample library';
  const [opening, setOpening] = useState(false);
  const [openError, setOpenError] = useState<string | null>(null);
  const dialogRef = useRef<HTMLDialogElement>(null);
  const searchRef = useRef<HTMLInputElement>(null);
  const restoreResultFocus = useRef(false);
  const headingRef = useRef<HTMLHeadingElement>(null);
  const followPath = useRef(false);
  const resultsRef = useRef<HTMLDivElement>(null);
  const openButton = useRef<HTMLButtonElement>(null);
  const openRequest = useRef<AbortController | null>(null);
  const closeRef = useRef(onClose);
  closeRef.current = onClose;

  const visibleEntries = useMemo(() => filterSampleLibrary(SAMPLE_LIBRARY_CATALOG, category, query)
    .filter((entry) => category !== 'amba' || protocol === 'all' || entry.id.startsWith(`amba/${protocol}/`)),
  [category, protocol, query]);
  const selected = visibleEntries.find((entry) => entry.id === selectedId) ?? visibleEntries[0] ?? null;
  const currentCategory = SAMPLE_LIBRARY_CATEGORIES.find((item) => item.id === category)!;
  const lesson = selected ? SAMPLE_LEARNING_NOTES[selected.id] : undefined;
  const learningPathLabel = lesson?.protocol === 'Undulate'
    ? lesson.level === 'worked' ? 'Undulate workflows' : 'Serial & analog basics' : lesson?.protocol;
  const path = lesson ? protocolLessons(lesson.protocol, lesson.level) : [];

  useEffect(() => {
    const dialog = dialogRef.current!;
    const opener = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    dialog.showModal();
    searchRef.current?.focus();
    resultsRef.current?.querySelector<HTMLElement>('[aria-selected="true"]')?.scrollIntoView?.({ block: 'nearest' });
    return () => {
      openRequest.current?.abort();
      dialog.close();
      const restore = opener?.isConnected && opener !== document.body ? opener
        : document.querySelector<HTMLElement>('[data-sample-browser-trigger]');
      restore?.focus();
    };
  }, []);

  const selectEntry = (id: string) => {
    openRequest.current?.abort();
    openRequest.current = null;
    setOpening(false);
    setOpenError(null);
    setSelectedId(id);
  };

  const changeScope = (next: CategoryId, nextProtocol: Protocol = 'all') => {
    selectEntry('');
    if (category !== next) setQuery('');
    setCategory(next);
    setProtocol(nextProtocol);
  };

  const returnToLearn = (id: string) => {
    // Keep the original search and scope unless they would hide this lesson.
    if (!visibleEntries.some((entry) => entry.id === id)) {
      setCategory('all');
      setProtocol('all');
      setQuery('');
    }
    selectEntry(id);
    restoreResultFocus.current = true;
    setComparing(false);
  };

  useEffect(() => {
    if (comparing || !restoreResultFocus.current) return;
    restoreResultFocus.current = false;
    const result = resultsRef.current?.querySelector<HTMLElement>('[aria-selected="true"]');
    result?.focus();
    result?.scrollIntoView?.({ block: 'nearest' });
  }, [comparing]);

  const visitLesson = (id: string) => {
    if (!selected) return;
    if (id === selected.id) {
      headingRef.current?.focus();
      return;
    }
    followPath.current = true;
    setCategory(selected.category);
    setProtocol('all');
    setQuery('');
    selectEntry(id);
  };

  useEffect(() => {
    if (!followPath.current) return;
    followPath.current = false;
    resultsRef.current?.querySelector<HTMLElement>('[aria-selected="true"]')?.scrollIntoView?.({ block: 'nearest' });
    const heading = headingRef.current;
    heading?.focus({ preventScroll: true });
    heading?.parentElement?.scrollIntoView?.({ block: 'start' });
  }, [selected?.id]);

  const openCopy = async () => {
    if (!selected || openRequest.current) return;
    const controller = new AbortController();
    openRequest.current = controller;
    setOpening(true);
    setOpenError(null);
    try {
      const opened = await loadSampleDiagram(selected.id, controller.signal);
      if (opened && !controller.signal.aborted) closeRef.current();
    } catch (error: unknown) {
      if (!controller.signal.aborted) setOpenError(error instanceof Error ? error.message : 'Could not open this sample.');
    } finally {
      if (openRequest.current === controller && !controller.signal.aborted) {
        openRequest.current = null;
        setOpening(false);
      }
    }
  };

  useEffect(() => {
    // Disabling the focused button while fetching can send focus to the document body.
    if (!opening && document.activeElement === document.body) openButton.current?.focus();
  }, [opening]);

  const focusResult = (index: number) => {
    const button = resultsRef.current?.querySelectorAll<HTMLButtonElement>('[data-sample-id]')[index];
    button?.focus();
    button?.scrollIntoView({ block: 'nearest' });
  };

  const navigateResults = (event: KeyboardEvent, index: number) => {
    const next = event.key === 'ArrowDown' ? Math.min(visibleEntries.length - 1, index + 1)
      : event.key === 'ArrowUp' ? Math.max(0, index - 1)
        : event.key === 'Home' ? 0 : event.key === 'End' ? visibleEntries.length - 1 : null;
    if (next !== null) {
      event.preventDefault();
      focusResult(next);
    }
  };

  return (
    <dialog ref={dialogRef} className={styles.dialog} data-maximized={maximized} data-comparing={comparing} aria-modal="true" aria-labelledby="sample-library-title"
      onCancel={(event) => { event.preventDefault(); onClose(); }}
      onClick={(event) => {
        if (event.target !== event.currentTarget) return;
        const rect = event.currentTarget.getBoundingClientRect();
        if (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom) onClose();
      }}
      onKeyDown={(event) => {
        if (event.key === 'Tab') {
          const focusable = Array.from(event.currentTarget.querySelectorAll<HTMLElement>(
            'button:not([disabled]), input:not([disabled]), a[href], summary, [tabindex]',
          )).filter((element) => element.tabIndex >= 0 && element.getClientRects().length > 0);
          const first = focusable[0];
          const last = focusable.at(-1);
          // Native dialogs make the editor inert, but Chromium can move from
          // the final control into browser chrome. Keep keyboard browsing here.
          if (event.shiftKey && document.activeElement === first) {
            event.preventDefault();
            last?.focus();
          } else if (!event.shiftKey && document.activeElement === last) {
            event.preventDefault();
            first?.focus();
          }
        }
        if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'f') {
          event.preventDefault();
          if (comparing) {
            const picker = event.currentTarget.querySelector<HTMLInputElement>('[role="combobox"]');
            if (picker) picker.select();
            else {
              const scope = (event.target as HTMLElement).closest('[data-compare-side]');
              const change = scope?.querySelector<HTMLButtonElement>('[data-change-sample]')
                ?? event.currentTarget.querySelector<HTMLButtonElement>('[data-change-sample="B"]');
              change?.click();
            }
          } else {
            searchRef.current?.focus();
            searchRef.current?.select();
          }
        }
        if (event.key === 'Escape' && event.target === searchRef.current && query) {
          event.preventDefault();
          selectEntry('');
          setQuery('');
        }
      }}>
      <header className={styles.header}>
        <div className={styles.identity}>
          <span className={styles.mark}>{comparing ? <Columns2 size={22} aria-hidden /> : <BookOpen size={22} aria-hidden />}</span>
          <div><h2 id="sample-library-title">Sample library</h2><p>{comparing ? 'Compare waveforms · Each sample has its own time axis.' : 'Explore a waveform. Understand the timing. Make it your own.'}</p></div>
        </div>
        <div className={styles.windowControls}>
          <button type="button" className={`${styles.iconButton} ${styles.resizeButton}`} title={sizeAction} aria-label={sizeAction}
            onClick={() => setMaximized((value) => !value)}>
            {maximized ? <Minimize size={17} aria-hidden /> : <Maximize size={17} aria-hidden />}
          </button>
          <button type="button" className={styles.iconButton} onClick={onClose} aria-label="Close sample library"><X size={20} /></button>
          {selected && <button type="button" className={styles.compareButton} onClick={() => {
            if (comparing) returnToLearn(selected.id);
            else {
              selectEntry(selected.id);
              setComparing(true);
            }
          }}>
            {comparing ? <><ArrowLeft size={15} aria-hidden />Back to Learn</> : <><Columns2 size={15} aria-hidden />Compare</>}
          </button>}
        </div>
      </header>
      {comparing && selected ? <CompareView initial={selected} onLearn={returnToLearn} renderNotes={renderLessonNotes} /> :
      <div className={styles.workspace}>
        <aside className={styles.sidebar}>
          <span className={styles.eyebrow}>Explore</span>
          <nav className={styles.categories} aria-label="Sample categories">
            {SAMPLE_LIBRARY_CATEGORIES.map((item) => (
              <button type="button" key={item.id} aria-pressed={category === item.id} onClick={() => changeScope(item.id)}>
                <span>{item.label}</span><span className={styles.count}>{filterSampleLibrary(SAMPLE_LIBRARY_CATALOG, item.id, '').length}</span>
              </button>
            ))}
          </nav>
          <div className={styles.sidebarNote}><BookOpen size={18} aria-hidden /><p>{currentCategory.description}</p></div>
        </aside>
        <section className={styles.browser} aria-label="Browse samples">
          <div className={styles.browserHeader}>
            <span className={styles.eyebrow}>{currentCategory.label}</span>
            <label className={styles.search}>
              <Search size={16} aria-hidden />
              <input ref={searchRef} type="search" aria-label="Search samples" placeholder={category === 'all' ? 'Search all signals and topics…' : `Search ${currentCategory.label}…`} value={query}
                onChange={(event) => { selectEntry(''); setQuery(event.target.value); }}
                onKeyDown={(event) => {
                  if (event.key === 'ArrowDown' && visibleEntries.length) {
                    event.preventDefault();
                    focusResult(Math.max(0, visibleEntries.findIndex((entry) => entry.id === selected?.id)));
                  }
                }} />
            </label>
            {category === 'amba' && <div className={styles.protocols} aria-label="AMBA protocol">
              {(['all', 'apb', 'ahb', 'axi'] as const).map((item) => (
                <button type="button" key={item} aria-pressed={protocol === item} onClick={() => changeScope('amba', item)}>
                  {item === 'all' ? 'All' : item.toUpperCase()}
                </button>
              ))}
            </div>}
            <span className={styles.resultCount} role="status">{visibleEntries.length} {visibleEntries.length === 1 ? 'sample' : 'samples'}{query ? ` matching “${query}”` : ''}</span>
          </div>
          <div ref={resultsRef} className={styles.results} role="listbox" aria-label="Samples">
            {visibleEntries.map((entry, index) => (
              <button key={entry.id} type="button" role="option" aria-selected={selected?.id === entry.id}
                data-sample-id={entry.id} tabIndex={selected?.id === entry.id ? 0 : -1}
                className={styles.sample} onFocus={() => selectEntry(entry.id)} onClick={() => selectEntry(entry.id)}
                onKeyDown={(event) => navigateResults(event, index)}>
                <span className={styles.sampleMeta}>{SAMPLE_LEARNING_NOTES[entry.id]
                  ? `${entry.category === 'amba' ? SAMPLE_LEARNING_NOTES[entry.id].protocol : entry.categoryLabel} · ${SAMPLE_LEARNING_NOTES[entry.id].level === 'worked' ? 'Worked sequence' : entry.category === 'undulate' ? 'Basics' : 'Lesson'} ${SAMPLE_LEARNING_NOTES[entry.id].order}`
                  : entry.source}</span>
                <span className={styles.sampleTitle}>{entry.title}<ChevronRight size={15} aria-hidden /></span>
                <span className={styles.sampleDescription}>{entry.description}</span>
              </button>
            ))}
          </div>
          {!visibleEntries.length && <div className={styles.empty}>
            <strong>No matching samples</strong><p>Try tRCD, Tag or PREADY.</p>
            {category !== 'all' && query.trim() && filterSampleLibrary(SAMPLE_LIBRARY_CATALOG, 'all', query).length > 0
              ? <button type="button" onClick={() => { changeScope('all'); setQuery(query); }}>Search all topics</button>
              : <button type="button" onClick={() => { changeScope('all'); setQuery(''); }}>Show all samples</button>}
          </div>}
        </section>
        <section className={styles.detail} aria-label="Selected sample">
          {selected ? <>
            <div key={selected.id} className={styles.detailContent}>
            <div className={styles.detailHeading}>
              <span className={styles.eyebrow}>{lesson
                ? `${learningPathLabel} · ${lesson.level === 'worked' ? 'Worked sequence' : 'Lesson'} ${lesson.order} of ${path.length}`
                : `${selected.categoryLabel} / ${selected.source}`}</span>
              <h3 ref={headingRef} tabIndex={-1}>{selected.title}</h3>
              <p>{lesson?.summary ?? selected.description}</p>
            </div>
            <StudyGuide id={selected.id} onSelect={visitLesson} />
            <SamplePreview key={selected.id} entry={selected} lesson={lesson} />
            {renderLessonNotes(selected.id)}
            </div>
            <footer className={styles.detailFooter}>
              <div><strong>Try it in the editor</strong><span>Open a copy to change signals and explore the timing.</span></div>
              <button ref={openButton} type="button" className={styles.primaryButton} disabled={opening} onClick={() => { void openCopy(); }}>
                {opening ? 'Opening…' : 'Open copy'}<ChevronRight size={16} aria-hidden />
              </button>
              {openError && <p className={styles.openError} role="alert">{openError} Try opening the copy again.</p>}
            </footer>
          </> : <div className={styles.empty}>Choose a sample to explore its waveform.</div>}
        </section>
      </div>}
      <footer className={styles.footer}>
        <span>{comparing ? 'Independent time axes · Stages and zoom are not linked' : 'Waveforms are previewed locally'}</span>
        <span>{comparing ? 'Ctrl / ⌘ F to find a sample' : '↑ ↓ to browse'} <span aria-hidden>·</span> Esc to close</span>
      </footer>
    </dialog>
  );
}

function renderLessonNotes(id: string) {
  const lesson = SAMPLE_LEARNING_NOTES[id];
  const references = lesson?.reference ? [lesson.reference, ...(lesson.additionalReferences ?? [])] : [];
  return lesson && <section key={`${id}-notes`} className={styles.lesson} aria-label="Lesson notes">
    <Prediction id={id} />
    <details className={styles.signalGuide}><summary>Signal guide</summary>
      <dl>{lesson.signals.map((signal) => <div key={signal.name}><dt>{signal.name}</dt><dd>{signal.meaning}</dd></div>)}</dl>
    </details>
    <div className={styles.exercise}><h4>Try it yourself</h4><p>{lesson.exercise.question}</p>
      <details><summary>Reveal explanation</summary><p>{lesson.exercise.answer}</p></details>
    </div>
    {references.map(({ label, url }) => <div key={url}>
      <a href={url} target="_blank" rel="noreferrer">{label}<ArrowUpRight size={14} aria-hidden /></a>
    </div>)}
    <p className={styles.modelNote}>{lesson.modelNote ?? 'Simplified teaching trace. Signals outside the lesson are omitted; x marks data that is not relevant to the illustrated transfer.'}</p>
  </section>;
}
