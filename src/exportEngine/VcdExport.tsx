import { useMemo, useState } from 'react';
import { saveAs } from 'file-saver';
import type { DiagramState, ViewState } from '../shared/types';
import { exportBaseName } from './fileName';
import { buildVcd, TIME_UNITS, type TimeUnit } from './exportVcd';
import styles from './ExportDialog.module.css';

export function VcdExport({ diagram, view, onClose }: {
  diagram: DiagramState; view: ViewState; onClose: () => void;
}) {
  const [period, setPeriod] = useState('10');
  const [unit, setUnit] = useState<TimeUnit>('ns');
  const [saveError, setSaveError] = useState('');
  const result = useMemo(() => {
    try { return { trace: buildVcd(diagram, Number(period), unit) }; }
    catch (cause) { return { error: cause instanceof Error ? cause.message : 'Cannot generate the trace.' }; }
  }, [diagram, period, unit]);
  const { trace } = result;

  function download() {
    if (!trace) return;
    try {
      saveAs(new Blob([trace.text], { type: 'text/plain;charset=utf-8' }), exportBaseName(view) + '.vcd');
      setSaveError('');
    } catch (cause) {
      setSaveError(cause instanceof Error ? cause.message : 'Download failed.');
    }
  }

  return <>
    <div className={styles.vcdTiming}>
      <label className={styles.label}>Cycle duration
        <input className={styles.input} type="number" min="0" step="any" value={period}
          onChange={e => setPeriod(e.target.value)} />
      </label>
      <label className={styles.label}>Time unit
        <select className={styles.select} value={unit} onChange={e => setUnit(e.target.value as TimeUnit)}>
          {TIME_UNITS.map(value => <option key={value}>{value}</option>)}
        </select>
      </label>
    </div>
    {trace && <>
      <p className={styles.tableSummary}><strong>{trace.signalCount} signals · {trace.duration} {unit} · VCD timescale 1 {trace.timescale}</strong></p>
      <div className={styles.tableScroll} role="region" tabIndex={0} aria-label="VCD event preview">
        <table className={styles.cycleTable} aria-label="First VCD timestamps">
          <thead><tr><th scope="col">Time ({trace.timescale})</th><th scope="col">Value changes</th></tr></thead>
          <tbody>{trace.preview.map((row, i) => <tr key={i}>
            <th scope="row">{row.time}</th><td>{row.changes}</td>
          </tr>)}</tbody>
        </table>
      </div>
      <p className={styles.tableNote}>Showing {trace.preview.length} of {trace.timestampCount} timestamps. Bus widths come from bit ranges or numeric labels.</p>
      {trace.warnings.length > 0 && <div className={styles.compatibility} role="status">
        <strong>Trace conversion notes</strong>
        <ul>{trace.warnings.map(warning => <li key={warning}>{warning}</li>)}</ul>
      </div>}
    </>}
    {(result.error || saveError) && <p className={styles.error} role="alert">{result.error || saveError}</p>}
    <div className={styles.actions}>
      <button type="button" className={styles.btn} onClick={onClose}>Close</button>
      <button type="button" className={styles.btnPrimary} disabled={!trace} onClick={download}>Download VCD</button>
    </div>
  </>;
}
