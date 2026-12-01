import { useMemo, useState } from 'react';
import { saveAs } from 'file-saver';
import type { DiagramState, ViewState } from '../shared/types';
import { buildCycleTable, serializeCycleTable } from './cycleTable';
import { exportBaseName } from './fileName';
import styles from './ExportDialog.module.css';

const PAGE_SIZE = 12;

export function CycleTableExport({ diagram, view, onClose }: {
  diagram: DiagramState; view: ViewState; onClose: () => void;
}) {
  const table = useMemo(() => buildCycleTable(diagram), [diagram]);
  const [firstRow, setFirstRow] = useState(0);
  const [selected, setSelected] = useState<number | null>(null);
  const [error, setError] = useState('');
  const indexLabel = table.headers[0]!.toLowerCase();
  const signalCount = table.headers.length - 1;
  const end = Math.min(firstRow + PAGE_SIZE, table.rows.length);

  function download(format: 'csv' | 'tsv') {
    try {
      const mime = format === 'csv' ? 'text/csv' : 'text/tab-separated-values';
      const blob = new Blob([serializeCycleTable(table, format)], { type: mime + ';charset=utf-8' });
      saveAs(blob, `${exportBaseName(view)}.${format}`);
      setError('');
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Download failed.');
    }
  }

  return <>
    <p className={styles.tableNote}>{indexLabel === 'event'
      ? 'Rows follow the imported VCD event columns. Original timestamps are unavailable.'
      : 'Each row samples the signals just before the right edge of a diagram cycle. Cycle numbering starts at 0.'}</p>
    {signalCount > 0 ? <>
      <div className={styles.tableSummary}>
        <strong>{table.rows.length} {indexLabel}{table.rows.length === 1 ? '' : 's'} · {signalCount} signal{signalCount === 1 ? '' : 's'}</strong>
        {table.rows.length > PAGE_SIZE && <div>
          <button type="button" className={styles.btn} disabled={!firstRow}
            onClick={() => setFirstRow(firstRow - PAGE_SIZE)}>Previous</button>
          <span>{firstRow}–{end - 1}</span>
          <button type="button" className={styles.btn} disabled={end >= table.rows.length}
            onClick={() => setFirstRow(end)}>Next</button>
        </div>}
      </div>
      <div className={styles.tableScroll} tabIndex={0} role="region" aria-label="Cycle table preview">
        <table className={styles.cycleTable} aria-label="Signal values">
          <thead><tr>{table.headers.map((h) => <th scope="col" key={h}>{h}</th>)}</tr></thead>
          <tbody>{table.rows.slice(firstRow, end).map((row, i) => {
            const index = firstRow + i;
            return <tr key={index} data-selected={selected === index}>
              <th scope="row"><button type="button" aria-pressed={selected === index}
                aria-label={`Inspect ${indexLabel} ${index}`} onClick={() => setSelected(index)}>{index}</button></th>
              {row.slice(1).map((value, j) => <td key={j}>{value}</td>)}
            </tr>;
          })}</tbody>
        </table>
      </div>
      {table.hasGaps && <p className={styles.tableNote}>GAP marks a time break in the waveform.</p>}
      {table.hasUnavailable && <p className={styles.tableNote}>N/A marks analogue, sub-cycle, or other waveform values this digital export cannot sample.</p>}
      {table.clipped && <p className={styles.tableNote}>The waveform extends beyond the editor’s {table.rows.length}-cycle limit. Both downloads end at cycle {table.rows.length - 1}.</p>}
    </> : <p className={styles.tableNote}>Add a signal to export a cycle table.</p>}
    {error && <p role="alert" className={styles.error}>{error}</p>}
    <div className={styles.actions}>
      <button type="button" className={styles.btn} onClick={onClose}>Close</button>
      <button type="button" className={styles.btn} disabled={!signalCount} onClick={() => download('tsv')}>Download TSV</button>
      <button type="button" className={styles.btnPrimary} disabled={!signalCount} onClick={() => download('csv')}>Download CSV</button>
    </div>
  </>;
}
