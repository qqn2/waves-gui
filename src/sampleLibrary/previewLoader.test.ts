import { afterEach, describe, expect, it, vi } from 'vitest';
import { useStore } from '../shared/store';
import { SAMPLE_LIBRARY_CATALOG } from './catalog';
import { clearSamplePreviewCache, loadSamplePreview, SAMPLE_PREVIEW_CACHE_LIMIT } from './previewLoader';

const source = JSON.stringify({ signal: [{ name: 'preview', wave: '01..' }] });

describe('sample previews', () => {
  afterEach(() => {
    clearSamplePreviewCache();
    vi.unstubAllGlobals();
  });

  it('reuses parsed assets while isolating previews from the editor and each other', async () => {
    const fetchMock = vi.fn().mockImplementation(() => Promise.resolve(new Response(source)));
    vi.stubGlobal('fetch', fetchMock);
    const editor = useStore.getState();
    const first = await loadSamplePreview(SAMPLE_LIBRARY_CATALOG[0]!);
    first.signals.length = 0;
    const second = await loadSamplePreview(SAMPLE_LIBRARY_CATALOG[0]!);

    expect(second.signals).toHaveLength(1);
    expect(fetchMock).toHaveBeenCalledOnce();
    expect(useStore.getState()).toBe(editor);
  });

  it.each(['yaml', 'yml'])('previews native %s mappings without changing their format or editor state', async (extension) => {
    const yaml = 'Conversion:\n  start:\n    wave: "01.."\n  result:\n    wave: "x.=."\n    data: ["0x2A"]\nannotations:\n  - shape: "|"\n    x: 2\n';
    const entry = {
      ...SAMPLE_LIBRARY_CATALOG[0]!, id: `undulate/native-${extension}`, source: 'Undulate' as const,
      file: `undulate-native.${extension}`, assetUrl: `/samples/undulate-native.${extension}`,
    };
    const fetchMock = vi.fn().mockResolvedValue(new Response(yaml));
    vi.stubGlobal('fetch', fetchMock);
    const editor = useStore.getState();
    const preview = await loadSamplePreview(entry);

    expect(preview.compatibility?.sourceFormat).toBe('undulate-yaml');
    expect(preview.signals[0]).toMatchObject({ type: 'group', name: 'Conversion', children: [
      { name: 'start', type: 'bit' }, { name: 'result', type: 'vector' },
    ] });
    expect(preview.annotations).toMatchObject([{ type: 'vertical-line', x: 2 }]);
    expect(useStore.getState()).toBe(editor);
    await loadSamplePreview(entry);
    expect(fetchMock).toHaveBeenCalledOnce();
  });

  it('evicts the least recently used preview and refreshes entries on cache hits', async () => {
    const fetchMock = vi.fn().mockImplementation(() => Promise.resolve(new Response(source)));
    vi.stubGlobal('fetch', fetchMock);
    for (const entry of SAMPLE_LIBRARY_CATALOG.slice(0, SAMPLE_PREVIEW_CACHE_LIMIT)) {
      await loadSamplePreview(entry);
    }
    await loadSamplePreview(SAMPLE_LIBRARY_CATALOG[0]!);
    await loadSamplePreview(SAMPLE_LIBRARY_CATALOG[SAMPLE_PREVIEW_CACHE_LIMIT]!);
    await loadSamplePreview(SAMPLE_LIBRARY_CATALOG[0]!);
    expect(fetchMock).toHaveBeenCalledTimes(SAMPLE_PREVIEW_CACHE_LIMIT + 1);
    await loadSamplePreview(SAMPLE_LIBRARY_CATALOG[1]!);
    expect(fetchMock).toHaveBeenCalledTimes(SAMPLE_PREVIEW_CACHE_LIMIT + 2);
  });

  it('does not fetch an already cancelled request', async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal('fetch', fetchMock);
    const controller = new AbortController();
    controller.abort();

    await expect(loadSamplePreview(SAMPLE_LIBRARY_CATALOG[0]!, controller.signal))
      .rejects.toMatchObject({ name: 'AbortError' });
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('does not cache a request cancelled while the response body is loading', async () => {
    const controller = new AbortController();
    const fetchMock = vi.fn()
      .mockResolvedValueOnce({ ok: true, text: async () => { controller.abort(); return source; } })
      .mockResolvedValueOnce(new Response(source));
    vi.stubGlobal('fetch', fetchMock);

    await expect(loadSamplePreview(SAMPLE_LIBRARY_CATALOG[0]!, controller.signal))
      .rejects.toMatchObject({ name: 'AbortError' });
    await loadSamplePreview(SAMPLE_LIBRARY_CATALOG[0]!);
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it('allows a failed preview to be retried', async () => {
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(new Response('Unavailable', { status: 503 }))
      .mockResolvedValueOnce(new Response('{ invalid'))
      .mockResolvedValueOnce(new Response(source));
    vi.stubGlobal('fetch', fetchMock);

    await expect(loadSamplePreview(SAMPLE_LIBRARY_CATALOG[0]!)).rejects.toThrow('503');
    await expect(loadSamplePreview(SAMPLE_LIBRARY_CATALOG[0]!)).rejects.toThrow();
    expect((await loadSamplePreview(SAMPLE_LIBRARY_CATALOG[0]!)).signals).toHaveLength(1);
    expect(fetchMock).toHaveBeenCalledTimes(3);
  });
});
