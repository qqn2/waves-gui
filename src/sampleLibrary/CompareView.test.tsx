// @vitest-environment happy-dom
import { readFileSync } from 'node:fs';
import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { useStore } from '../shared/store';
import { loadSampleDiagram } from '../shell/samples';
import { SAMPLE_LIBRARY_CATALOG } from './catalog';
import { comparisons } from './comparisons';
import { clearSamplePreviewCache } from './previewLoader';
import { SampleBrowser } from './SampleBrowser';

vi.mock('../shell/samples', async (importOriginal) => ({
  ...await importOriginal<typeof import('../shell/samples')>(), loadSampleDiagram: vi.fn(),
}));

describe('Compare in the sample library', () => {
  let host: HTMLDivElement;
  let root: Root;
  const close = vi.fn();
  const panel = (side: string) => host.querySelector<HTMLElement>(`[aria-label^="Sample ${side}:"]`)!;
  const labelled = (label: string) => host.querySelector<HTMLElement>(`[aria-label="${label}"]`)!;
  const button = (name: string) => Array.from(host.querySelectorAll('button')).find((el) => el.textContent === name)!;
  const image = (side: string) => panel(side).querySelector<HTMLImageElement>('img[alt]:not([alt=""])')!;
  const click = async (el: HTMLElement) => { await act(async () => el.click()); };
  const press = async (key: string) => {
    await act(async () => {
      document.activeElement!.dispatchEvent(new KeyboardEvent('keydown', { bubbles: true, cancelable: true, key }));
    });
  };
  const search = async (text: string) => {
    const input = document.activeElement as HTMLInputElement;
    await act(async () => {
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(input, text);
      input.dispatchEvent(new Event('input', { bubbles: true }));
    });
  };
  const render = async (initialId?: string) => {
    await act(async () => root.render(<SampleBrowser initialId={initialId} onClose={close} />));
  };

  beforeEach(() => {
    host = document.createElement('div');
    document.body.appendChild(host);
    root = createRoot(host);
    vi.clearAllMocks();
    vi.spyOn(HTMLDialogElement.prototype, 'showModal').mockImplementation(function (this: HTMLDialogElement) { this.open = true; });
    vi.spyOn(HTMLDialogElement.prototype, 'close').mockImplementation(function (this: HTMLDialogElement) { this.open = false; });
    vi.spyOn(HTMLElement.prototype, 'scrollIntoView').mockImplementation(() => undefined);
    let count = 0;
    vi.spyOn(URL, 'createObjectURL').mockImplementation(() => `blob:waveform-${++count}`);
    vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => undefined);
    // Only serve catalog assets. Parse the bundled files and render both previews for real.
    vi.stubGlobal('fetch', vi.fn(async (url: string) => {
      const entry = SAMPLE_LIBRARY_CATALOG.find((item) => item.assetUrl === url);
      if (!entry) throw new Error(`Unexpected preview request: ${url}`);
      return new Response(readFileSync(`public/samples/${entry.file}`, 'utf8'));
    }));
  });

  afterEach(async () => {
    await act(async () => root.unmount());
    host.remove();
    clearSamplePreviewCache();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it('auto-pairs in either direction, keeps stages and fit with each lesson, and never opens the draft', async () => {
    useStore.getState().setSourceDraftStatus(true, 'Incomplete', '{ signal: [');
    const editor = useStore.getState();
    const first = comparisons[0];
    await render(first.b);
    expect(host.querySelector('[aria-label="Browse samples"]')).not.toBeNull();
    await click(button('Compare'));
    expect(host.querySelector('[aria-label="Browse samples"]')).toBeNull();
    expect(button('Open copy')).toBeUndefined();
    expect(host.textContent).toContain(first.question);
    expect(host.textContent).toContain(first.insight);
    const left = image('A');
    const right = image('B');
    expect(left.alt).toContain(SAMPLE_LIBRARY_CATALOG.find((e) => e.id === first.b)!.title);
    expect(right.alt).toContain(SAMPLE_LIBRARY_CATALOG.find((e) => e.id === first.a)!.title);
    expect(left.src).not.toEqual(right.src);
    const original = right.alt;
    await click(panel('A').querySelector('button[aria-label="Next stage"]')!);
    await click(panel('A').querySelector('[aria-label="Preview scale"] button')!);
    expect(right.alt).toBe(original);
    await click(labelled('Swap samples'));
    expect(image('B')).toBe(left);
    expect(image('A')).toBe(right);
    expect(panel('B').querySelector('[aria-label="Previous stage"]')!.hasAttribute('disabled')).toBe(false);
    expect(panel('B').querySelector('[aria-label="Preview scale"] [aria-pressed="true"]')!.textContent).toBe('Fit');
    expect(panel('A').querySelector('[aria-label="Preview scale"] [aria-pressed="true"]')!.textContent).toBe('100%');
    expect(useStore.getState()).toBe(editor);
    expect(loadSampleDiagram).not.toHaveBeenCalled();
  });

  it('searches the whole allowlist except the other side and returns to the chosen Learn ID outside the original scope', async () => {
    await render();
    await search('amba/apb/write-wait');
    await click(button('Compare'));
    const left = image('A');
    await click(labelled('Change sample B'));
    expect(document.activeElement).toBe(labelled('Search samples for B'));
    expect(host.querySelectorAll('[role="option"]')).toHaveLength(SAMPLE_LIBRARY_CATALOG.length - 1);
    await search('amba/apb/write-wait');
    expect(host.querySelectorAll('[role="option"]')).toHaveLength(0);
    await search('../unlisted');
    await press('Enter');
    expect(host.textContent).toContain('No matches');
    await search('iommu/page-walk');
    await press('Enter');
    expect(document.activeElement).toBe(labelled('Change sample B'));
    expect(image('A')).toBe(left);
    expect(image('B').alt).toContain(SAMPLE_LIBRARY_CATALOG.find((e) => e.id === 'iommu/page-walk')!.title);
    await click(labelled('View B in Learn'));
    expect(document.activeElement?.getAttribute('data-sample-id')).toBe('iommu/page-walk');
    expect(host.querySelector('[aria-selected="true"]')?.getAttribute('data-sample-id')).toBe('iommu/page-walk');
    expect((labelled('Search samples') as HTMLInputElement).value).toBe('');
    expect(loadSampleDiagram).not.toHaveBeenCalled();
  });

  it('offers a distinct fallback, browses authored questions, and restores a scoped Learn selection', async () => {
    const entry = SAMPLE_LIBRARY_CATALOG.find(({ id }) => !comparisons.some(({ a, b }) => id === a || id === b))!;
    await render();
    await search(entry.id);
    await click(button('Compare'));
    expect(image('A').alt).not.toBe(image('B').alt);
    await click(labelled('Suggested pairs'));
    expect(host.querySelectorAll('[role="option"]')).toHaveLength(comparisons.length);
    await press('ArrowDown');
    await press('Enter');
    expect(host.textContent).toContain(comparisons[1].question);
    expect(host.textContent).not.toContain(comparisons[0].question);
    await click(labelled('Change sample A'));
    await press('Escape');
    expect(document.activeElement).toBe(labelled('Change sample A'));
    expect(close).not.toHaveBeenCalled();
    await click(button('Back to Learn'));
    expect((labelled('Search samples') as HTMLInputElement).value).toBe(entry.id);
    expect(document.activeElement?.getAttribute('data-sample-id')).toBe(entry.id);
  });

  it('cancels a pending explicit open before comparing and ignores its late completion', async () => {
    let resolve!: (value: boolean) => void;
    vi.mocked(loadSampleDiagram).mockReturnValueOnce(new Promise<boolean>((done) => { resolve = done; }));
    await render();
    await click(button('Open copy'));
    const signal = vi.mocked(loadSampleDiagram).mock.calls[0][1]!;
    await click(button('Compare'));
    expect(signal.aborted).toBe(true);
    await act(async () => resolve(true));
    expect(close).not.toHaveBeenCalled();
    expect(image('B')).toBeTruthy();
  });
});
