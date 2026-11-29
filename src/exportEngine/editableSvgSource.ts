import {
  diagramCodeFormat, diagramToCodeStringForFormat, parseCodeToDiagram,
  validateCodeString, type DiagramCodeFormat,
} from '../codePanel/codeSync';
import type { DiagramSourceFormat, DiagramState } from '../shared/types';

const SVG_NS = 'http://www.w3.org/2000/svg';
const SOURCE_ID = 'waves-gui-source';
export const MAX_EDITABLE_SVG_BYTES = 32 * 1024 * 1024;
const FORMATS = {
  wavedrom: 'wavedrom-json',
  undulate: 'undulate-json',
  'undulate-yaml': 'undulate-yaml',
  'undulate-toml': 'undulate-toml',
} as const satisfies Record<DiagramCodeFormat, DiagramSourceFormat>;

function parseOptions(format: DiagramCodeFormat) {
  return {
    preferUndulate: format !== 'wavedrom',
    preferYAML: format === 'undulate-yaml',
    preferTOML: format === 'undulate-toml',
  };
}

export function editableSvgMetadata(diagram: DiagramState): string {
  const format = diagramCodeFormat(diagram);
  const source = diagramToCodeStringForFormat(diagram, format);
  const error = validateCodeString(source, parseOptions(format));
  if (error) throw new Error('Cannot embed editable source: ' + error);
  // JSON escapes keep source line endings intact through XML parsing. Escaping
  // XML delimiters here also allows source comments to contain literal markup.
  const json = JSON.stringify({ version: 1, format, source }).replace(
    /[<>&\ufffe\uffff]/g, (ch) => '\\u' + ch.charCodeAt(0).toString(16).padStart(4, '0'),
  );
  return '<metadata id="' + SOURCE_ID + '">' + json + '</metadata>';
}

export function checkEditableSvgSize(bytes: number): void {
  if (bytes > MAX_EDITABLE_SVG_BYTES) throw new Error('Editable SVG files are limited to 32 MiB.');
}

export function readEditableSvg(xml: string): { diagram: DiagramState; format: DiagramSourceFormat } {
  // Treat the drawing as inert XML. Only a direct metadata child is consumed.
  if (/<!DOCTYPE/i.test(xml)) throw new Error('Editable SVG files cannot contain a document type declaration.');
  const doc = new DOMParser().parseFromString(xml, 'application/xml');
  const root = doc.documentElement;
  if (root?.namespaceURI !== SVG_NS || root.localName !== 'svg' || doc.getElementsByTagName('parsererror').length) {
    throw new Error('Invalid SVG document.');
  }
  const entries = Array.from(root.children).filter((child) =>
    child.namespaceURI === SVG_NS && child.localName === 'metadata' && child.id === SOURCE_ID
  );
  if (!entries.length) throw new Error('This SVG has no editable source. Export it with “Include editable source” to reopen it.');
  if (entries.length !== 1 || entries[0]!.childElementCount) throw new Error('Invalid editable SVG metadata.');

  let payload;
  try {
    payload = JSON.parse(entries[0]!.textContent ?? '');
  } catch {
    throw new Error('Invalid editable SVG metadata.');
  }
  if (!payload || payload.version !== 1 || typeof payload.format !== 'string' ||
      !Object.hasOwn(FORMATS, payload.format) || typeof payload.source !== 'string') {
    throw new Error('Unknown editable SVG source format or version.');
  }
  const format = payload.format as DiagramCodeFormat;
  const result = parseCodeToDiagram(payload.source, parseOptions(format));
  if (result.ok === false) throw new Error('Invalid embedded source: ' + result.error);
  return { diagram: result.diagram, format: FORMATS[format] };
}
