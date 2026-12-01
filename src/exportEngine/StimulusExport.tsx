import { useMemo, useState } from 'react';
import { saveAs } from 'file-saver';
import type { DiagramState, ViewState } from '../shared/types';
import { exportBaseName } from './fileName';
import { buildStimulus, stimulusModel } from './stimulus';
import styles from './ExportDialog.module.css';

export function StimulusExport({ diagram, view, onClose }: {
  diagram: DiagramState; view: ViewState; onClose: () => void;
}) {
  const [period, setPeriod] = useState('10');
  const [external, setExternal] = useState(false);
  const [selected, setSelected] = useState(new Set<string>());
  const [saveError, setSaveError] = useState('');
  const model = useMemo(() => stimulusModel(diagram), [diagram]);
  const result = useMemo(() => {
    if (!selected.size) return {};
    try { return { driver: buildStimulus(model, selected, external ? 'testbench' : Number(period)) }; }
    catch (cause) { return { error: cause instanceof Error ? cause.message : 'Cannot generate stimulus.' }; }
  }, [model, selected, period, external]);
  function toggle(id: string) {
    setSaveError('');
    setSelected(current => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }
  function download() {
    if (!result.driver) return;
    try {
      const suffix = external ? '_stim_tbclk.sv' : '_stim.sv';
      saveAs(new Blob([result.driver.text], { type: 'text/plain;charset=utf-8' }), exportBaseName(view) + suffix);
      setSaveError('');
    } catch (cause) { setSaveError(cause instanceof Error ? cause.message : 'Download failed.'); }
  }
  return <>
    <fieldset className={styles.stimClock}><legend>Clock source</legend>
      <label><input type="radio" name="stim-clock-source" checked={!external}
        onChange={() => { setExternal(false); setSaveError(''); }} /> Generate clock</label>
      <label><input type="radio" name="stim-clock-source" checked={external}
        onChange={() => { setExternal(true); setSaveError(''); }} /> Use my testbench clock</label>
    </fieldset>
    {!external && <label className={styles.label}>Clock period (ns)
      <input type="number" step="any" min="0" className={styles.input} value={period} onChange={e => setPeriod(e.target.value)} />
    </label>}
    <p className={styles.tableNote}>{external
      ? <>Connect the same testbench clock to the DUT and the driver’s <code>clk</code> input.</>
      : <>Connect the driver’s <code>clk</code> output to your DUT.</>} Select the DUT inputs to replay.</p>
    <fieldset className={styles.stimInputs}><legend>DUT inputs</legend>
      {model.inputs.map(input => <label key={input.id}>
        <input type="checkbox" disabled={!!input.reason} checked={selected.has(input.id)}
          onChange={() => toggle(input.id)} /> {input.name}
        {input.reason && <small> ({input.reason})</small>}
      </label>)}
    </fieldset>
    {result.driver && <>
      <p className={styles.tableSummary}><strong>{result.driver.cycles} cycles · {result.driver.ports.length} driven inputs · {external ? 'testbench clock' : `${period} ns clock`}</strong></p>
      <p className={styles.tableNote}>{external
        ? 'Cycle 0 is ready at time zero and is sampled on the first rising edge after a low clock.'
        : 'Cycle 0 is sampled at the first period boundary.'} Later inputs advance on falling edges. <code>done</code> rises on the falling edge after the final sample.</p>
      <details><summary>Generated SystemVerilog</summary>
        <textarea className={styles.commentPreview} aria-label="Generated SystemVerilog" readOnly wrap="off" value={result.driver.text} />
      </details>
    </>}
    {model.imported && <p className={styles.tableNote}>Each imported VCD event column gets one new clock cycle.</p>}
    {(result.error || saveError) && <p role="alert" className={styles.error}>{result.error || saveError}</p>}
    <div className={styles.actions}>
      <button type="button" className={styles.btn} onClick={onClose}>Close</button>
      <button type="button" className={styles.btnPrimary} disabled={!result.driver} onClick={download}>Download SystemVerilog</button>
    </div>
  </>;
}
