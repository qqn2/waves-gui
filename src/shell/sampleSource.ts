import { parseCodeToDiagram } from '../codePanel/codeSync';

/** Use the authored file format for both previews and editable sample copies. */
export function parseSampleSource(
  source: string,
  file: string,
  preferUndulate = file.startsWith('undulate-'),
) {
  return parseCodeToDiagram(source, {
    preferUndulate,
    preferYAML: /\.ya?ml$/i.test(file),
    preferTOML: /\.toml$/i.test(file),
  });
}
