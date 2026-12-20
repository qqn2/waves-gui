import { ChevronLeft, ChevronRight } from 'lucide-react';
import { studyPaths } from './studyPaths';
import { SAMPLE_LIBRARY_CATALOG } from './catalog';
import styles from './StudyGuide.module.css';

const titles = new Map(SAMPLE_LIBRARY_CATALOG.map(entry => [entry.id, entry.title]));

export function StudyGuide({ id, onSelect }: { id: string; onSelect: (target: string) => void }) {
  const track = id.split('/')[0];
  const chapters = studyPaths[track];
  if (!chapters) return null;
  const current = chapters.findIndex(chapter => chapter.ids.includes(id));
  if (current < 0) return null;
  const ids = chapters.flatMap(chapter => chapter.ids);
  const index = ids.indexOf(id);
  const prev = ids[index - 1];
  const next = ids[index + 1];
  return <div className={styles.guide} role="group" aria-label="Study path">
    <details>
      <summary>Chapter {current + 1} of {chapters.length} · {chapters[current].name}</summary>
      <p>{chapters[current].question}</p>
      <ol>
        {chapters.map(({ name, ids: topics }) => <li key={name}>
          <button type="button" aria-current={topics.includes(id) ? 'step' : undefined} onClick={() => onSelect(topics[0])}>
            {name} <small>{topics.length} lessons</small>
          </button>
        </li>)}
      </ol>
    </details>
    <div className={styles.steps}>
      <button type="button" aria-label="Previous lesson" disabled={!prev} title={titles.get(prev)} onClick={() => onSelect(prev)}><ChevronLeft size={14} aria-hidden /></button>
      <button type="button" aria-label="Next lesson" disabled={!next} title={titles.get(next)} onClick={() => onSelect(next)}>Next<ChevronRight size={14} aria-hidden /></button>
    </div>
  </div>;
}
