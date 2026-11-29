import { useCallback, useEffect, useRef, useState } from 'react';
import type { DiagramState, ViewState } from '../shared/types';
import { exportImage } from './exportImage';
import { exportSVG, buildSVGString } from './exportSVG';
import { exportPDF } from './exportPDF';
import { exportEPS } from './exportEPS';
import { exportTerminal } from './exportTerminal';
import { buildHdlComment, type CommentLanguage } from './hdlComment';
import {
  exportUndulateJSON,
  exportUndulateTOML,
  exportUndulateYAML,
  exportWavedromJSON,
} from './exportJSON';
import {
  opaqueMixedWaveFindings,
  undulateCompatibilityFindings,
  waveDromCompatibilityFindings,
} from '../shared/compatibility';
import { computeExportDimensions } from './exportDimensions';
import { drawSignalLabels } from './labelEntries';
import { CanvasRenderer } from '../renderer/CanvasRenderer';
import {
  createExportCanvas,
  disposeExportCanvas,
  exportCanvasToBlob,
} from './exportCanvas';
import { drawEdgesOnCanvas } from './exportEdges';
import { toWavedromJSON } from '../wavedromBridge';
import { confirmAndOpenInWavedrom } from '../codePanel/openInWavedrom';
import styles from './ExportDialog.module.css';

export type ExportFormat =
  | 'png'
  | 'svg'
  | 'jpg'
  | 'pdf'
  | 'eps'
  | 'terminal'
  | 'hdl-comment'
  | 'json'
  | 'undulate-json'
  | 'undulate-yaml'
  | 'undulate-toml'
  | 'wavedrom-editor';

export interface ExportDialogProps {
  open: boolean;
  onClose: () => void;
  diagram: DiagramState;
  view: ViewState;
}

function defaultBackground(): string {
  if (typeof document === 'undefined') return '#111111';
  return (
    getComputedStyle(document.documentElement)
      .getPropertyValue('--bg-canvas')
      .trim() || '#111111'
  );
}

function themeColor(varName: string, fallback: string): string {
  if (typeof document === 'undefined') return fallback;
  const v = getComputedStyle(document.documentElement)
    .getPropertyValue(varName)
    .trim();
  return v || fallback;
}

/** True only when running on a secure origin (HTTPS or localhost). */
const clipboardAvailable =
  typeof navigator !== 'undefined' &&
  typeof navigator.clipboard?.write === 'function';

export function ExportDialog({
  open,
  onClose,
  diagram,
  view,
}: ExportDialogProps) {
  const [format, setFormat] = useState<ExportFormat>('png');
  const [includeSource, setIncludeSource] = useState(false);
  const [language, setLanguage] = useState<CommentLanguage>('systemverilog');
  const commentRef = useRef<HTMLTextAreaElement>(null);
  const hdlComment = open && format === 'hdl-comment' ? buildHdlComment(diagram, language) : '';
  const [scale, setScale] = useState(1);
  const [background, setBackground] = useState(defaultBackground);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState<string | null>(null);
  const dialogRef = useRef<HTMLDivElement>(null);
  const openerRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    if (open) {
      openerRef.current = document.activeElement instanceof HTMLElement
        ? document.activeElement
        : null;
      setBackground(defaultBackground());
      setIncludeSource(false);
      setError(null);
      setCopied(null);
    }
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const dialog = dialogRef.current;
    if (!dialog) return;
    const focusable = () => Array.from(dialog.querySelectorAll<HTMLElement>(
      'button:not([disabled]), select:not([disabled]), input:not([disabled]), textarea, [tabindex]:not([tabindex="-1"])',
    ));
    const first = focusable()[0] ?? dialog;
    first.focus();
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault();
        onClose();
        return;
      }
      if (event.key !== 'Tab') return;
      const items = focusable();
      if (items.length === 0) {
        event.preventDefault();
        dialog.focus();
        return;
      }
      const current = document.activeElement;
      const index = items.indexOf(current as HTMLElement);
      const next = event.shiftKey
        ? (index <= 0 ? items.length - 1 : index - 1)
        : (index === items.length - 1 ? 0 : index + 1);
      event.preventDefault();
      items[next]!.focus();
    };
    dialog.addEventListener('keydown', onKeyDown);
    return () => {
      dialog.removeEventListener('keydown', onKeyDown);
      openerRef.current?.focus();
      openerRef.current = null;
    };
  }, [open, onClose]);

  const isImage = format === 'png' || format === 'jpg';
  const compatibilityFindings = (() => {
    const findings =
      format === 'json' || format === 'wavedrom-editor'
        ? waveDromCompatibilityFindings(diagram)
        : format === 'undulate-json'
          || format === 'undulate-yaml'
          || format === 'undulate-toml'
          ? undulateCompatibilityFindings(diagram)
          : [];
    const visualFormat = format === 'png'
      || format === 'jpg'
      || format === 'svg'
      || format === 'pdf'
      || format === 'eps'
      || format === 'terminal';
    return visualFormat
      ? findings.concat(opaqueMixedWaveFindings(diagram))
      : findings;
  })();

  const handleExport = useCallback(async () => {
    setBusy(true);
    setError(null);
    try {
      if (format === 'hdl-comment') {
        try {
          await navigator.clipboard.writeText(hdlComment);
          setCopied('HDL comment');
        } catch {
          commentRef.current?.focus();
          commentRef.current?.select();
          setError('The comment is selected. Use your keyboard’s Copy command.');
        }
        return;
      }
      if (format === 'svg') {
        exportSVG(diagram, view, includeSource);
      } else if (format === 'pdf') {
        await exportPDF(diagram, view, background);
      } else if (format === 'eps') {
        await exportEPS(diagram, view, background);
      } else if (format === 'terminal') {
        exportTerminal(diagram, view);
      } else if (format === 'json') {
        exportWavedromJSON(diagram, view);
      } else if (format === 'undulate-json') {
        exportUndulateJSON(diagram, view);
      } else if (format === 'undulate-yaml') {
        exportUndulateYAML(diagram, view);
      } else if (format === 'undulate-toml') {
        exportUndulateTOML(diagram, view);
      } else if (format === 'wavedrom-editor') {
        const code = JSON.stringify(toWavedromJSON(diagram), null, 2);
        if (!confirmAndOpenInWavedrom(code)) return;
      } else {
        await exportImage(diagram, view, {
          format,
          scale,
          background,
        });
      }
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Export failed');
    } finally {
      setBusy(false);
    }
  }, [background, diagram, format, hdlComment, includeSource, onClose, scale, view]);

  const handleCopyPNG = useCallback(async () => {
    setBusy(true);
    setError(null);
    try {
      const dims = computeExportDimensions(diagram, view);
      const pixelW = Math.ceil(dims.totalWidth);
      const pixelH = Math.ceil(dims.totalHeight);
      const created = createExportCanvas(pixelW, pixelH);
      if (!created) throw new Error('Could not create canvas');
      const { canvas, ctx } = created;
      try {
        ctx.fillStyle = background;
        ctx.fillRect(0, 0, dims.totalWidth, dims.totalHeight);
        const labelBg = themeColor('--bg-panel', '#242424');
        const textColor = themeColor('--text-primary', '#e8e8e8');
        drawSignalLabels(
          ctx,
          diagram,
          dims.labelWidth,
          dims.axisOffset,
          dims.totalHeight,
          labelBg,
          textColor,
        );
        ctx.save();
        ctx.translate(dims.labelWidth, 0);
        const exportView: ViewState = { ...view, zoom: 1, scrollX: 0, scrollY: 0 };
        const renderer = new CanvasRenderer(ctx);
        renderer.draw(diagram, exportView, dims.waveformWidth, dims.totalHeight);
        drawEdgesOnCanvas(ctx, diagram, exportView, 0);
        ctx.restore();
        const blob = await exportCanvasToBlob(canvas, 'image/png');
        await navigator.clipboard.write([new ClipboardItem({ 'image/png': blob })]);
        setCopied('PNG');
        setTimeout(() => setCopied(null), 2000);
      } finally {
        disposeExportCanvas(canvas);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Copy failed');
    } finally {
      setBusy(false);
    }
  }, [background, diagram, view]);

  const handleCopySVG = useCallback(async () => {
    setBusy(true);
    setError(null);
    try {
      const svgString = buildSVGString(diagram, view, format === 'svg' && includeSource);
      await navigator.clipboard.writeText(svgString);
      setCopied('SVG');
      setTimeout(() => setCopied(null), 2000);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Copy failed');
    } finally {
      setBusy(false);
    }
  }, [diagram, format, includeSource, view]);

  if (!open) return null;

  return (
    <div
      className={styles.backdrop}
      role="presentation"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        ref={dialogRef}
        className={format === 'hdl-comment' ? `${styles.dialog} ${styles.commentDialog}` : styles.dialog}
        role="dialog"
        aria-modal="true"
        aria-labelledby="export-dialog-title"
        tabIndex={-1}
        onClick={(e) => e.stopPropagation()}
      >
        <h2 id="export-dialog-title" className={styles.title}>
          Export diagram
        </h2>

        <div className={styles.field}>
          <label className={styles.label} htmlFor="export-format">
            Format
          </label>
          <select
            id="export-format"
            className={styles.select}
            value={format}
            onChange={(e) => {
              setFormat(e.target.value as ExportFormat);
              setCopied(null);
              setError(null);
            }}
          >
            <option value="png">PNG</option>
            <option value="svg">SVG</option>
            <option value="jpg">JPG</option>
            <option value="pdf">PDF</option>
            <option value="eps">EPS</option>
            <option value="terminal">Terminal text</option>
            <option value="hdl-comment">HDL comment (ASCII)</option>
            <option value="json">WaveDrom JSON</option>
            <option value="undulate-json">Undulate JSON</option>
            <option value="undulate-yaml">Undulate YAML</option>
            <option value="undulate-toml">Undulate TOML</option>
            <option value="wavedrom-editor">Open in WaveDrom Editor (online)</option>
          </select>
        </div>

        {format === 'svg' && (
          <div className={styles.field}>
            <label className={styles.sourceOption}>
              <input type="checkbox" checked={includeSource}
                aria-describedby="svg-source-hint"
                onChange={(event) => setIncludeSource(event.target.checked)} />
              Include editable source
            </label>
            <p id="svg-source-hint" className={styles.sourceHint}>
              Reopen the SVG with File → Open document. Anyone with the SVG can read the source, including comments.
            </p>
          </div>
        )}

        {format === 'hdl-comment' && (
          <>
            <div className={styles.field}>
              <label className={styles.label} htmlFor="comment-language">Language</label>
              <select id="comment-language" className={styles.select} value={language}
                onChange={(event) => {
                  setLanguage(event.target.value as CommentLanguage);
                  setCopied(null);
                  setError(null);
                }}
              >
                <option value="systemverilog">Verilog / SystemVerilog (//)</option>
                <option value="vhdl">VHDL (--)</option>
              </select>
            </div>
            <label className={styles.label} htmlFor="hdl-comment-preview">Comment preview</label>
            <textarea id="hdl-comment-preview" ref={commentRef} className={styles.commentPreview}
              readOnly wrap="off" spellCheck={false} value={hdlComment} />
          </>
        )}

        {compatibilityFindings.length > 0 && (
          <div className={styles.compatibility} role="status">
            <strong>Compatibility report</strong>
            <ul>
              {compatibilityFindings.map((finding, index) => (
                <li key={`${finding.objectId ?? finding.feature}-${index}`}>
                  {finding.message}
                  {finding.consequence ? ` ${finding.consequence}` : ''}
                </li>
              ))}
            </ul>
          </div>
        )}

        {isImage && (
          <>
            <div className={styles.field}>
              <label className={styles.label} htmlFor="export-scale">
                Scale
              </label>
              <select
                id="export-scale"
                className={styles.select}
                value={scale}
                onChange={(e) => setScale(Number(e.target.value))}
              >
                <option value={1}>1×</option>
                <option value={2}>2×</option>
                <option value={3}>3×</option>
              </select>
            </div>

            <div className={styles.field}>
              <label className={styles.label} htmlFor="export-bg">
                Background
              </label>
              <input
                id="export-bg"
                type="color"
                className={styles.input}
                value={background}
                onChange={(e) => setBackground(e.target.value)}
              />
            </div>
          </>
        )}

        {error && <p className={styles.error} role="alert">{error}</p>}
        {copied && <p className={styles.copied} role="status">✓ Copied as {copied}!</p>}

        <div className={styles.actions}>
          {clipboardAvailable && format !== 'hdl-comment' && (
            <>
              <button
                type="button"
                id="copy-png-btn"
                className={styles.btn}
                disabled={busy}
                onClick={() => void handleCopyPNG()}
                title="Copy diagram as PNG image to clipboard"
              >
                Copy PNG
              </button>
              <button
                type="button"
                id="copy-svg-btn"
                className={styles.btn}
                disabled={busy}
                onClick={() => void handleCopySVG()}
                title="Copy diagram as SVG markup to clipboard"
              >
                Copy SVG
              </button>
            </>
          )}
          <button type="button" className={styles.btn} onClick={onClose}>
            {format === 'hdl-comment' ? 'Close' : 'Cancel'}
          </button>
          <button
            type="button"
            className={styles.btnPrimary}
            disabled={busy}
            onClick={() => void handleExport()}
          >
            {busy
              ? 'Exporting…'
              : format === 'wavedrom-editor'
                ? 'Review warning & open'
                : format === 'hdl-comment' ? 'Copy HDL comment'
                : format === 'json' && compatibilityFindings.length > 0
                  ? 'Export compatible subset'
                  : 'Export'}
          </button>
        </div>
      </div>
    </div>
  );
}
