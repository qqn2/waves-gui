import referenceAnswers from './reference-answers.json' with { type: 'json' };
import { readFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';
import { showSource } from './helpers/editor-panels';

// Keep the baseline answer key independent. For new lessons, also check each browser label against the compiled course manifest.
const lessons = [
  ...referenceAnswers,
  ['PCIe', 'pcie/split-completion', 'No, 128 bytes remain'],
  ['Networking', 'networking/interpacket-gap', 'Cycle 16'],
  ['Serial buses', 'serial/repeated-start', '0x91'],
  ['Clocks & CDC', 'cdc/pulse-stretch', '6 only'],
  ['Fundamentals', 'general/credit-recovery', 'Cycle 5'],
  ['Fundamentals', 'general/pipeline-flush', 'J1'],
  ['AMBA protocols', 'amba/axi/outstanding-reads', 'No, hold the first word'],
  ['AMBA protocols', 'amba/apb/target-switch', 'GPIO only, PENABLE low'],
  ['DDR memory', 'ddr/activate-read', 'No, wait until 5'],
  ['DDR memory', 'ddr/row-conflict', 'No, tRP is still running'],
  ['PCIe', 'pcie/posted-write-read', 'None'],
  ['PCIe', 'pcie/reordered-completions', '0x12 only'],
  ['Clocks & CDC', 'cdc/reset-release', 'Step 18'],
  ['Clocks & CDC', 'cdc/pulse-loss', 'No pulse'],
  ['Streams & video', 'streams/byte-mask', 'Eleven'],
  ['Streams & video', 'streams/video-line', 'Three'],
  ['Serial buses', 'serial/clock-stretch', 'SCL actually goes high'],
  ['Serial buses', 'serial/arbitration', 'No, compare while SCL is high'],
  ['Caches', 'cache/hit-miss', 'No, VALID is clear'],
  ['Caches', 'cache/dirty-eviction', '0x24'],
  ['Low power', 'power/isolation', 'No, the source is not qualified'],
  ['Low power', 'power/retention', '0'],
  ['Verification', 'verification/deadline', 'Neither'],
] as const;

test.describe.configure({ mode: 'parallel' });

for (const [category, id, answer] of lessons) {
  test(`walk through, retry and open ${id}`, async ({ page }, info) => {
    await page.setViewportSize({ width: 1680, height: 1100 });
    await page.goto('/');
    await showSource(page);
    const editor = page.locator('.cm-content');
    const original = await editor.innerText();
    await page.getByRole('button', { name: 'Samples', exact: true }).click();
    const lib = page.getByRole('dialog', { name: 'Sample library' });
    const button = (name: string) => lib.getByRole('button', { name, exact: true });
    await button('Maximize sample library').click();
    await lib.getByRole('navigation').getByRole('button', { name: new RegExp(`^${category}`) }).click();
    const entry = lib.locator(`[data-sample-id="${id}"]`);
    await entry.click();
    await expect(entry).toHaveAttribute('aria-selected', 'true');
    const image = lib.getByRole('img');
    await image.evaluate((img: HTMLImageElement) => img.decode());
    const src = await image.getAttribute('src');
    const steps = lib.getByRole('group', { name: 'Lesson stages' }).getByRole('button');
    const count = await steps.count();
    expect(count).toBeGreaterThanOrEqual(3);
    const highlight = lib.locator('[data-highlight-start]');
    let end = 0;
    for (let i = 0; i < count; i++) {
      if (i) await button('Next stage').click();
      await expect(steps.nth(i)).toHaveAttribute('aria-pressed', 'true');
      const start = Number(await highlight.getAttribute('data-highlight-start'));
      expect(start).toBeGreaterThanOrEqual(end);
      end = Number(await highlight.getAttribute('data-highlight-end'));
      expect(end).toBeGreaterThan(start);
      await expect(highlight.locator('rect')).toBeVisible();
      const a = (await image.boundingBox())!;
      const b = (await highlight.boundingBox())!;
      expect(Math.abs(a.x - b.x) + Math.abs(a.y - b.y) + Math.abs(a.width - b.width) + Math.abs(a.height - b.height)).toBeLessThan(1);
      if (i === 2 && (['iommu/device-context', 'iommu/pri', 'pcie/credits', 'iommu/page-walk', 'iommu/two-stage', 'pcie/read-limit', 'dma/ring', 'iommu/ats-range', 'iommu/pri-window', 'pcie/tag-namespaces', 'pcie/completion-boundary', 'chiplets/ucie-flit', 'coherence/chi-retry'].includes(id) || id === 'ddr/row-conflict' || id === 'pcie/reordered-completions' || id === 'pcie/split-completion' || id === 'amba/axi/outstanding-reads')) {
        await lib.screenshot({ path: info.outputPath(`${id.replaceAll('/', '-')}.png`), animations: 'disabled' });
      }
    }
    await expect(button('Next stage')).toBeDisabled();
    expect(await image.getAttribute('src')).toBe(src);
    const area = lib.getByLabel('Predict', { exact: true });
    const options = area.getByRole('button');
    const feedback = area.locator('[aria-live]');
    await expect(feedback).toHaveText('');
    const labels = await options.allTextContents();
    expect(labels).toHaveLength(3);
    expect(labels).toContain(answer);
    const replies = new Set<string>();
    for (const label of [...labels.filter(text => text !== answer), answer]) {
      const choice = area.getByRole('button', { name: label, exact: true });
      await choice.press('Enter');
      await expect(choice).toHaveAttribute('aria-pressed', 'true');
      await expect(area.locator('[aria-pressed="true"]')).toHaveCount(1);
      await expect(feedback).toContainText(label === answer ? 'Correct.' : 'Try again.');
      replies.add((await feedback.innerText()).replace(/^(Correct\.|Try again\.)\s*/, ''));
    }
    expect(replies.size).toBe(3);
    const notes = lib.getByRole('region', { name: 'Lesson notes' });
    await notes.getByText('Signal guide', { exact: true }).press('Enter');
    await expect(notes.locator('dl')).toBeVisible();
    await notes.getByText('Reveal explanation', { exact: true }).press('Enter');
    await expect(notes.locator('details p')).toBeVisible();
    const sources = notes.getByRole('link');
    if (id === 'media/long-packet') {
      await expect(sources).toHaveCount(2);
      await expect(notes.getByRole('link', { name: /NXP AN5305/ })).toHaveAttribute('href',
        'https://www.nxp.com/docs/en/application-note/AN5305.pdf#page=5');
      await expect(notes.getByRole('link', { name: /RAW10 byte order/ })).toHaveAttribute('href',
        'https://docs.kernel.org/userspace-api/media/v4l/pixfmt-srggb10p.html');
    } else {
      await expect(sources).toHaveAttribute('href', /^https:\/\//);
    }
    expect(await editor.innerText()).toBe(original);
    const file = `${id.replace(/^general\//, '').replaceAll('/', '-')}.json`;
    // A conditional GET can return 304. Check what reached the editor against the authored fixture.
    const trace = JSON.parse(readFileSync(`public/samples/${file}`, 'utf8'));
    await button('Open copy').click();
    await expect(lib).not.toBeVisible();
    await expect(page.getByLabel('Current filename', { exact: true })).toHaveText(file);
    await expect(editor).toContainText(trace.head.text);
    await expect(page.locator('[data-signal-row="true"]')).toHaveCount(signalCount(trace.signal));
    console.log(`${id}: ${count} stages, 3 answers, copy ${file}`);
  });
}

function signalCount(signals: unknown[]): number {
  return signals.reduce<number>((n, lane) => n + (Array.isArray(lane) ? signalCount(lane.slice(1)) : 1), 0);
}

test('search across topics and reset lesson state on a narrow screen', async ({ page }, info) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto('/');
  await page.getByRole('button', { name: 'Samples', exact: true }).click();
  const lib = page.getByRole('dialog', { name: 'Sample library' });
  const search = lib.getByRole('searchbox');
  await search.fill('DDR tRP');
  await expect(lib.locator('[aria-selected="true"]')).toHaveAttribute('data-sample-id', 'ddr/row-conflict');
  await lib.getByRole('button', { name: /^PCIe/ }).click();
  await expect(search).toHaveValue('');
  const question = lib.getByLabel('Predict', { exact: true });
  await question.getByRole('button', { name: 'Two', exact: true }).click();
  await expect(question.locator('[aria-live]')).toContainText('Try again.');
  await lib.locator('[data-sample-id="pcie/reordered-completions"]').click();
  await expect(question.locator('[aria-live]')).toHaveText('');
  await expect(question.locator('button[aria-pressed="true"]')).toHaveCount(0);
  await search.fill('TKEEP');
  await lib.getByRole('button', { name: 'Search all topics' }).click();
  await expect(search).toHaveValue('TKEEP');
  await expect(lib.locator('[aria-selected="true"]')).toHaveAttribute('data-sample-id', 'streams/byte-mask');
  await lib.getByRole('img').evaluate((img: HTMLImageElement) => img.decode());
  expect(await lib.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true);
  await question.getByRole('button', { name: 'Eleven' }).click();
  await expect(question.locator('[aria-live]')).toContainText('Correct.');
  await lib.screenshot({ path: info.outputPath('mobile.png'), animations: 'disabled' });
  await lib.getByRole('button', { name: 'Open copy' }).click();
  await expect(lib).not.toBeVisible();
});

test('links preview only allowlisted sample IDs and leave a draft untouched', async ({ page }) => {
  await page.goto('/#sample=pcie%2Fsplit-completion');
  const lib = page.getByRole('dialog', { name: 'Sample library' });
  await expect(lib.locator('[aria-selected="true"]')).toHaveAttribute('data-sample-id', 'pcie/split-completion');
  await expect(lib.locator('[aria-selected="true"]')).toBeInViewport();
  await page.keyboard.press('Escape');
  await expect(lib).toBeHidden();
  expect(new URL(page.url()).hash).toBe('');
  await showSource(page);
  const editor = page.locator('.cm-content');
  await editor.click();
  await page.keyboard.press('Control+a');
  await page.keyboard.insertText('{ signal: [');
  await page.evaluate(() => { location.hash = 'sample=general%2Fpipeline-flush'; });
  await expect(lib.locator('[aria-selected="true"]')).toHaveAttribute('data-sample-id', 'general/pipeline-flush');
  await lib.getByRole('img').evaluate((img: HTMLImageElement) => img.decode());
  await lib.getByRole('button', { name: 'Close sample library' }).click();
  await expect(editor).toHaveText('{ signal: [');
  const requests: string[] = [];
  page.on('request', request => requests.push(request.url()));
  await page.evaluate(() => new Promise<void>(resolve => {
    window.addEventListener('hashchange', () => resolve(), { once: true });
    location.hash = 'sample=..%2Fnot-a-lesson';
  }));
  await expect(lib).toBeHidden();
  await expect(editor).toHaveText('{ signal: [');
  expect(requests.filter(url => url.includes('not-a-lesson'))).toEqual([]);
});
