import { fromWavedromJSON, validateWavedromJSON } from '../wavedromBridge';
import {
  fromUndulateJSON,
  isUndulateJSON,
  validateUndulateJSON,
  type UndulateRoot,
} from '../undulateBridge';
import { scanExtensionContent } from '../shared/annotations';
import { createDefaultDiagram } from '../shared/defaultDiagram';
import type { DiagramSourceFormat, DiagramState } from '../shared/types';
import { useStore } from '../shared/store';
import { commitPendingBusLabelDraft } from './busLabelDraft';
import { normalizeDiagram } from '../shared/normalizeDiagram';
import { resetFileStatus, useFileStatus } from './fileStatus';
import { clearDraft } from './soloDesk/localDraft';
import { useRecoveryStatus } from './soloDesk/recoveryStatus';
import { recordRecentFile } from './soloDesk/recentFiles';
import { flushPendingCodeToDiagram } from '../codePanel/flushRegistry';
import type { DiagramCodeFormat } from '../codePanel/codeSync';
import {
  json5SyntaxError,
  parseJSON5Source,
} from '../codePanel/json5Source';

type FilePickerWindow = Window & {
  showOpenFilePicker?: (options?: {
    types?: { description: string; accept: Record<string, string[]> }[];
  }) => Promise<FileSystemFileHandle[]>;
  showSaveFilePicker?: (options?: {
    suggestedName?: string;
    types?: { description: string; accept: Record<string, string[]> }[];
  }) => Promise<FileSystemFileHandle>;
};

let retainedFileHandle: FileSystemFileHandle | null = null;
let fileSession = 0;
let retainedFileFormat: Extract<
  DiagramSourceFormat,
  'wavedrom-json' | 'undulate-json' | 'undulate-yaml' | 'undulate-toml'
> | null = null;

/** Identifies the file handle session across asynchronous document operations. */
export function currentFileSession(): number {
  return fileSession;
}

function hasUnsavedWork(): boolean {
  const { view } = useStore.getState();
  return view.isDirty || view.sourceDraftDirty;
}

function confirmDiscardUnsavedWork(): boolean {
  return !hasUnsavedWork() || window.confirm('Discard unsaved changes?');
}

export function forgetCurrentFileHandle(): void {
  fileSession += 1;
  retainedFileHandle = null;
  retainedFileFormat = null;
  resetFileStatus();
  useRecoveryStatus.setState({ restored: false });
}

export function switchCurrentDiagramFileFormat(
  format: Extract<
    DiagramSourceFormat,
    'undulate-json' | 'undulate-yaml' | 'undulate-toml'
  >,
): void {
  forgetCurrentFileHandle();
  retainedFileFormat = format;
  useStore.setState((state) => {
    const name = state.view.fileName;
    if (!name) return;
    const base = name
      .replace(/\.undulate\.(?:json(?:ml)?|ya?ml|toml)$/i, '')
      .replace(/\.(?:json(?:ml)?|wp|ya?ml|toml|svg)$/i, '');
    state.view.fileName =
      format === 'undulate-yaml'
        ? `${base}.undulate.yaml`
        : format === 'undulate-toml'
          ? `${base}.undulate.toml`
          : `${base}.undulate.json`;
  });
}

type DiagramFileFormat = NonNullable<typeof retainedFileFormat>;

function detectJSONFormat(
  value: unknown,
  preferUndulate = false,
): Exclude<DiagramFileFormat, 'undulate-yaml' | 'undulate-toml'> {
  return preferUndulate || isUndulateJSON(value)
    ? 'undulate-json'
    : 'wavedrom-json';
}

function parseDiagramJSON(
  value: unknown,
  sourceText?: string,
  preferUndulate = false,
): {
  diagram: DiagramState;
  format: DiagramFileFormat;
} | { error: string } {
  const format = detectJSONFormat(value, preferUndulate);
  const error =
    format === 'undulate-json'
      ? validateUndulateJSON(value)
      : validateWavedromJSON(value);
  if (error) return { error };
  let diagram: DiagramState;
  try {
    diagram = format === 'undulate-json'
      ? fromUndulateJSON(value as UndulateRoot)
      : fromWavedromJSON(value as Parameters<typeof fromWavedromJSON>[0]);
  } catch (conversionError) {
    return {
      error: conversionError instanceof Error
        ? conversionError.message
        : 'Could not convert waveform document',
    };
  }
  if (sourceText !== undefined) {
    diagram.compatibility = {
      ...diagram.compatibility,
      extensionsEnabled:
        format === 'undulate-json'
        || diagram.compatibility?.extensionsEnabled === true,
      sourceFormat:
        format === 'undulate-json'
          ? 'undulate-json'
          : diagram.compatibility?.sourceFormat,
      sourceText,
    };
  }
  return {
    diagram,
    format,
  };
}

async function parseDiagramFile(
  file: File,
  text: string,
  kind: 'document' | 'vcd',
): Promise<{
  diagram: DiagramState;
  format: DiagramFileFormat;
} | { error: string }> {
  if (kind === 'vcd') {
    const { vcdToWavedromJSON } = await import('../importers/vcd');
    const root = vcdToWavedromJSON(text);
    const error = validateWavedromJSON(root);
    if (error) return { error };
    const diagram = fromWavedromJSON(root);
    diagram.compatibility = {
      ...diagram.compatibility,
      sourceFormat: 'wavedrom-json',
      importMode: 'event-compressed-vcd',
    };
    return {
      diagram,
      format: 'wavedrom-json',
    };
  }
  if (file.name.toLowerCase().endsWith('.vcd')) {
    return { error: 'Use File → Open VCD… to import Value Change Dump files.' };
  }
  if (/\.ya?ml$/i.test(file.name)) {
    try {
      const { parseUndulateYAML } = await import(
        '../undulateBridge/undulateYAML'
      );
      const root = parseUndulateYAML(text);
      const error = validateUndulateJSON(root);
      if (error) return { error };
      const diagram = fromUndulateJSON(root);
      diagram.compatibility = {
        ...diagram.compatibility,
        sourceFormat: 'undulate-yaml',
        sourceText: text,
      };
      return { diagram, format: 'undulate-yaml' };
    } catch (error) {
      return {
        error: error instanceof Error ? error.message : 'Invalid Undulate YAML',
      };
    }
  }
  if (/\.toml$/i.test(file.name)) {
    try {
      const { parseUndulateTOML } = await import(
        '../undulateBridge/undulateTOML'
      );
      const root = parseUndulateTOML(text);
      const error = validateUndulateJSON(root);
      if (error) return { error };
      const diagram = fromUndulateJSON(root);
      diagram.compatibility = {
        ...diagram.compatibility,
        sourceFormat: 'undulate-toml',
        sourceText: text,
      };
      return { diagram, format: 'undulate-toml' };
    } catch (error) {
      return {
        error: error instanceof Error ? error.message : 'Invalid Undulate TOML',
      };
    }
  }
  try {
    return parseDiagramJSON(
      parseJSON5Source(text),
      text,
      /\.undulate\.json(?:ml)?$/i.test(file.name),
    );
  } catch (error) {
    return { error: json5SyntaxError(error) };
  }
}

function saveFormatForDiagram(diagram: DiagramState): DiagramFileFormat {
  if (retainedFileFormat === 'undulate-yaml') return 'undulate-yaml';
  if (retainedFileFormat === 'undulate-toml') return 'undulate-toml';
  if (diagram.compatibility?.sourceFormat === 'undulate-yaml') {
    return 'undulate-yaml';
  }
  if (diagram.compatibility?.sourceFormat === 'undulate-toml') {
    return 'undulate-toml';
  }
  if (scanExtensionContent(diagram).hasExtensions) return 'undulate-json';
  if (retainedFileFormat) return retainedFileFormat;
  return diagram.compatibility?.sourceFormat === 'undulate-json'
    ? 'undulate-json'
    : 'wavedrom-json';
}

async function diagramBlob(
  diagram: DiagramState,
  format: DiagramFileFormat,
): Promise<Blob> {
  const { diagramToCodeStringForFormat } = await import('../codePanel/codeSync');
  const codeFormat: DiagramCodeFormat =
    format === 'undulate-yaml'
      ? 'undulate-yaml'
      : format === 'undulate-toml'
        ? 'undulate-toml'
      : format === 'undulate-json' ? 'undulate' : 'wavedrom';
  return new Blob(
    [diagramToCodeStringForFormat(diagram, codeFormat)],
    {
      type: format === 'undulate-yaml'
        ? 'application/yaml;charset=utf-8'
        : format === 'undulate-toml'
          ? 'application/toml;charset=utf-8'
        : 'application/json;charset=utf-8',
    },
  );
}

async function writeDiagramToHandle(
  handle: FileSystemFileHandle,
  blob: Blob,
): Promise<void> {
  const writable = await handle.createWritable();
  try {
    await writable.write(blob);
    await writable.close();
  } catch (error) {
    try { await writable.abort(); } catch { /* The stream may already be closed. */ }
    throw error;
  }
}

function confirmSavedDiagram(diagram: DiagramState, name: string): void {
  // Saving is asynchronous. Only the serialized snapshot is the savepoint;
  // edits made while the picker or write is pending must remain unsaved.
  useStore.setState((state) => {
    state.savedDiagram = normalizeDiagram(diagram);
    state.view.fileName = name;
  });
  // The recovery copy is independent of the disk save. Keep it even when
  // saving an already-clean document, which does not trigger autosave again.
  recordRecentFile(name);
  useFileStatus.setState({ phase: 'idle', confirmedFileName: name, error: null });
}

function readFileAsText(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result ?? ''));
    reader.onerror = () => reject(reader.error);
    reader.readAsText(file);
  });
}

async function readDiagramFile(file: File, kind: 'document' | 'vcd') {
  try {
    if (kind === 'document' && /\.svg$/i.test(file.name)) {
      const { checkEditableSvgSize, readEditableSvg } = await import('../exportEngine/editableSvgSource');
      checkEditableSvgSize(file.size);
      return readEditableSvg(await readFileAsText(file));
    }
    return await parseDiagramFile(file, await readFileAsText(file), kind);
  } catch (error) {
    return { error: error instanceof Error ? error.message : 'Could not open file' };
  }
}

async function openFile(kind: 'document' | 'vcd'): Promise<void> {
  const w = window as FilePickerWindow;
  if (w.showOpenFilePicker) {
    try {
      const [handle] = await w.showOpenFilePicker({
        types: [
          kind === 'vcd' ? {
            description: 'Value Change Dump',
            accept: { 'text/plain': ['.vcd'] },
          } : {
            description: 'Waveform files',
            accept: {
              'application/json': ['.json', '.jsonml', '.wp'],
              'application/yaml': ['.yaml', '.yml'],
              'application/toml': ['.toml'],
              'image/svg+xml': ['.svg'],
            },
          },
        ],
      });
      const file = await handle.getFile();
      const parsed = await readDiagramFile(file, kind);
      if ('error' in parsed) {
        window.alert(parsed.error);
        return;
      }
      if (!confirmDiscardUnsavedWork()) return;
      forgetCurrentFileHandle();
      useStore.getState().loadDiagram(parsed.diagram);
      useStore.getState().markClean(handle.name);
      // VCD is imported into a different syntax and must never be overwritten.
      retainedFileHandle = kind === 'vcd' ? null : handle;
      retainedFileFormat = parsed.format;
      if (kind === 'document') {
        useFileStatus.setState({ confirmedFileName: handle.name });
      }
      recordRecentFile(handle.name);
      return;
    } catch (e) {
      if ((e as DOMException).name === 'AbortError') return;
      window.alert(e instanceof Error ? e.message : 'Could not open file');
    }
  }

  return new Promise((resolve) => {
    const input = document.createElement('input');
    input.type = 'file';
    input.accept = kind === 'vcd'
      ? '.vcd,text/plain'
      : '.json,.jsonml,.wp,.yaml,.yml,.toml,.svg,application/json,application/yaml,application/toml,image/svg+xml';
    input.onchange = async () => {
      const file = input.files?.[0];
      if (!file) {
        resolve();
        return;
      }
      try {
        const parsed = await readDiagramFile(file, kind);
        if ('error' in parsed) window.alert(parsed.error);
        else {
          if (!confirmDiscardUnsavedWork()) {
            resolve();
            return;
          }
          useStore.getState().loadDiagram(parsed.diagram);
          useStore.getState().markClean(file.name);
          forgetCurrentFileHandle();
          if (kind === 'document') {
            useFileStatus.setState({ confirmedFileName: file.name });
          }
          recordRecentFile(file.name);
        }
      } catch {
        window.alert('Could not open file');
      }
      resolve();
    };
    input.click();
  });
}

export function openDiagramFile(): Promise<void> {
  return openFile('document');
}

export function openVCDFile(): Promise<void> {
  return openFile('vcd');
}

export async function saveDiagramFile(
  diagram: DiagramState,
  existingName?: string | null,
  options: { saveAs?: boolean } = {},
): Promise<void> {
  if (useFileStatus.getState().phase === 'saving') return;
  const session = fileSession;
  const previousStatus = useFileStatus.getState();
  useFileStatus.setState({ phase: 'saving', error: null });
  const w = window as FilePickerWindow;
  const format = saveFormatForDiagram(diagram);
  const targetName = (!options.saveAs && retainedFileHandle?.name) || existingName || '';
  const saveSvg = /\.svg$/i.test(targetName);
  const view = useStore.getState().view;
  const suggestedName = existingName?.replace(/\.vcd$/i, '.json') ?? (
    format === 'undulate-yaml' ? 'diagram.undulate.yaml'
      : format === 'undulate-toml' ? 'diagram.undulate.toml'
        : 'diagram.json'
  );

  try {
    let blob: Blob;
    if (saveSvg) {
      const { buildSVGString } = await import('../exportEngine/exportSVG');
      blob = new Blob([buildSVGString(diagram, view, true)], { type: 'image/svg+xml;charset=utf-8' });
    } else {
      blob = await diagramBlob(diagram, format);
    }
    if (session !== fileSession) return;
    if (retainedFileHandle && !options.saveAs) {
      await writeDiagramToHandle(retainedFileHandle, blob);
      if (session !== fileSession) return;
      retainedFileFormat = format;
      confirmSavedDiagram(diagram, retainedFileHandle.name);
      return;
    }

    if (w.showSaveFilePicker) {
      const handle = await w.showSaveFilePicker({
        suggestedName,
        types: [
          saveSvg ? {
            description: 'Editable SVG',
            accept: { 'image/svg+xml': ['.svg'] },
          } : {
            description: 'Waveform document',
            accept: {
              'application/json': ['.json', '.jsonml'],
              'application/yaml': ['.yaml', '.yml'],
              'application/toml': ['.toml'],
            },
          },
        ],
      });
      if (session !== fileSession) return;
      await writeDiagramToHandle(handle, blob);
      if (session !== fileSession) return;
      retainedFileHandle = handle;
      retainedFileFormat = format;
      confirmSavedDiagram(diagram, handle.name);
      return;
    }

    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = suggestedName;
    a.click();
    URL.revokeObjectURL(a.href);
    // A download click is only a request: the browser may block or cancel it.
    // Keep the filename, savepoint and recovery until a confirmed write.
    useFileStatus.setState({ phase: 'download-requested' });
  } catch (error) {
    if (session !== fileSession) return;
    if ((error as DOMException).name === 'AbortError') {
      useFileStatus.setState(previousStatus);
      return;
    }
    useFileStatus.setState({
      phase: 'error',
      error: `${error instanceof Error ? error.message : 'Could not write the file'}. Try Save As to choose another file.`,
    });
  }
}

export async function saveCurrentDiagramFile(options: { saveAs?: boolean } = {}): Promise<void> {
  if (!commitPendingBusLabelDraft()) {
    window.alert('Cannot save the pending bus label. Resolve the source draft or select the bus span again.');
    return;
  }
  const flushed = flushPendingCodeToDiagram();
  if (flushed.ok !== true) {
    window.alert(`Cannot save source draft: ${flushed.error}`);
    return;
  }
  const { diagram, view } = useStore.getState();
  await saveDiagramFile(diagram, view.fileName, options);
}

export function saveCurrentDiagramAs(): Promise<void> {
  return saveCurrentDiagramFile({ saveAs: true });
}

export function newDiagramFile(): void {
  const { loadDiagram } = useStore.getState();
  if (!confirmDiscardUnsavedWork()) return;
  loadDiagram(createDefaultDiagram());
  forgetCurrentFileHandle();
  clearDraft();
  useStore.setState((s) => {
    s.view.fileName = null;
  });
}
