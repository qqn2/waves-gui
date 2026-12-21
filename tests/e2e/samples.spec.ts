import referenceAnswers from './reference-answers.json' with { type: 'json' };
import { expect, test, type Page } from '@playwright/test';
import { showSource } from './helpers/editor-panels';

async function openLibrary(page: Page) {
  await page.getByRole('button', { name: 'Samples', exact: true }).click();
  const library = page.getByRole('dialog', { name: 'Sample library' });
  await expect(library).toBeVisible();
  await expect(library.getByRole('img')).toBeVisible();
  return library;
}

test.beforeEach(async ({ page }) => {
  await page.goto('/');
  await expect(page.locator('.appRoot')).toBeVisible();
  await showSource(page);
});

test('browses the AMBA collection, previews without editing, and opens a copy', async ({ page }) => {
  const source = await page.locator('.cm-content').innerText();
  const library = await openLibrary(page);
  await library.getByRole('button', { name: /^AMBA protocols/ }).click();
  await expect(library.getByRole('option')).toHaveCount(23);
  await expect(library.getByRole('heading', { name: 'Step by step' })).toBeVisible();
  await expect(library.getByText(/^(Learning goal|Key idea|Next lesson|Stage signals|All signals)$/)).toHaveCount(0);
  await library.getByRole('button', { name: 'AXI', exact: true }).click();
  await expect(library.getByRole('option')).toHaveCount(6);
  await library.locator('[data-sample-id="amba/axi/read"]').click();
  await expect(library.getByRole('img', { name: /AXI .*read.*waveform/ })).toBeVisible();
  const viewport = library.getByLabel('Scrollable waveform');
  const scrollTop = await viewport.evaluate((el) => { el.scrollTop = el.scrollHeight; return el.scrollTop; });
  expect(scrollTop).toBeGreaterThan(0);
  const waveform = await library.getByRole('img').getAttribute('src');
  await library.getByRole('button', { name: 'Next stage', exact: true }).click();
  await expect(library.getByRole('button', { name: 'Previous stage', exact: true })).toBeEnabled();
  expect(await library.getByRole('img').getAttribute('src')).toBe(waveform);
  expect(await viewport.evaluate((el) => el.scrollTop)).toBe(scrollTop);
  expect(await page.locator('.cm-content').innerText()).toBe(source);
  await library.getByRole('button', { name: 'Open copy', exact: true }).click();
  await expect(library).not.toBeVisible();
  await expect(page.locator('.cm-content')).toContainText('ARVALID');
  await expect(page.getByRole('button', { name: 'Samples', exact: true })).toBeFocused();
});

test('keyboard navigation keeps selection and preview aligned and traps focus', async ({ page }) => {
  const library = await openLibrary(page);
  const search = library.getByRole('searchbox', { name: 'Search samples' });
  await expect(search).toBeFocused();
  await search.press('ArrowDown');
  await expect(library.getByRole('option').first()).toBeFocused();
  await page.keyboard.press('ArrowDown');
  const second = library.getByRole('option').nth(1);
  await expect(second).toBeFocused();
  await expect(second).toHaveAttribute('aria-selected', 'true');
  await expect(library.getByRole('img', { name: /APB read.*waveform/ })).toBeVisible();
  await page.keyboard.press('End');
  await expect(library.getByRole('option').last()).toBeFocused();
  await page.keyboard.press('Home');
  await expect(library.getByRole('option').first()).toBeFocused();
  await page.keyboard.press('Control+f');
  await expect(search).toBeFocused();
  await search.fill('unfindable');
  await expect(library.getByText('No matching samples', { exact: true })).toBeVisible();
  await search.press('Escape');
  await expect(search).toHaveValue('');
  await expect(library).toBeVisible();
  await library.getByRole('button', { name: 'Open copy', exact: true }).focus();
  await page.keyboard.press('Tab');
  await expect(library.getByRole('button', { name: 'Maximize sample library' })).toBeFocused();
  await page.keyboard.press('Shift+Tab');
  await expect(library.getByRole('button', { name: 'Open copy', exact: true })).toBeFocused();
  await page.keyboard.press('Escape');
  await expect(library).not.toBeVisible();
  await expect(page.getByRole('button', { name: 'Samples', exact: true })).toBeFocused();
});

test('maximizes and restores the current lesson at its authored scale', async ({ page }) => {
  await page.setViewportSize({ width: 1920, height: 1080 });
  const library = await openLibrary(page);
  await library.locator('[data-sample-id="amba/ahb/write"]').click();
  await library.getByRole('button', { name: 'Next stage', exact: true }).click();
  const image = library.getByRole('img');
  await expect(image).toBeVisible();
  const stage = await library.getByLabel('Current stage').innerText();
  await expect.poll(() => image.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBeGreaterThan(0);
  const naturalWidth = await image.evaluate((img: HTMLImageElement) => img.naturalWidth);
  const viewport = library.getByLabel('Scrollable waveform');
  const original = (await viewport.boundingBox())!;
  await library.getByRole('button', { name: 'Maximize sample library' }).click();
  const expanded = (await viewport.boundingBox())!;
  expect(expanded.width).toBeGreaterThan(original.width + 500);
  expect(expanded.height).toBeGreaterThan(original.height + 100);
  await expect(library.getByRole('button', { name: '100%', exact: true })).toHaveAttribute('aria-pressed', 'true');
  expect((await image.boundingBox())!.width).toBe(naturalWidth);
  await expect(library.getByLabel('Current stage')).toHaveText(stage, { useInnerText: true });
  await library.getByRole('button', { name: 'Restore sample window size' }).press('Enter');
  expect((await viewport.boundingBox())!.width).toBe(original.width);
  expect((await viewport.boundingBox())!.height).toBe(original.height);
  await expect(library.getByLabel('Current stage')).toHaveText(stage, { useInnerText: true });
});

test('renders each bundled sample as a real waveform', async ({ page }) => {
  test.setTimeout(120_000);
  const library = await openLibrary(page);
  await library.getByRole('button', { name: /^All samples/ }).click();
  const options = library.getByRole('option');
  await expect(options).toHaveCount(53 + referenceAnswers.length);
  for (const option of await options.all()) {
    await option.click();
    await expect(library.getByRole('img')).toBeVisible();
    await expect.poll(() => library.getByRole('img').evaluate((image: HTMLImageElement) => image.naturalWidth)).toBeGreaterThan(0);
  }
});

test('walks through wait states with aligned highlights, readable labels, and an unchanged full copy', async ({ page }) => {
  const before = await page.locator('.cm-content').innerText();
  const library = await openLibrary(page);
  await library.locator('[data-sample-id="amba/apb/read-wait"]').click();
  const image = library.getByRole('img');
  const highlight = library.locator('[data-highlight-start]');
  await expect(highlight).toHaveAttribute('data-highlight-start', '2');
  const fullWaveform = await image.getAttribute('src');
  await library.getByRole('button', { name: 'Next stage', exact: true }).click();
  await expect(highlight).toHaveAttribute('data-highlight-start', '3');
  await expect(highlight).toHaveAttribute('data-highlight-end', '5');
  await expect(library.getByLabel('Current stage')).toContainText('PREADY=0');
  await expect.poll(() => image.evaluate((img: HTMLImageElement) => img.naturalHeight === img.height && img.complete)).toBe(true);

  // Highlight SVG and source image must share the same coordinate space after loading.
  const alignment = await highlight.evaluate((svg) => {
    const img = svg.parentElement!.querySelector('img')!;
    const a = img.getBoundingClientRect();
    const b = svg.getBoundingClientRect();
    return Math.abs(a.x - b.x) + Math.abs(a.y - b.y) + Math.abs(a.width - b.width) + Math.abs(a.height - b.height);
  });
  expect(alignment).toBeLessThan(1);
  expect(await image.getAttribute('src')).toBe(fullWaveform);
  await library.getByRole('button', { name: 'Next stage', exact: true }).click();
  await expect(highlight).toHaveAttribute('data-highlight-start', '5');
  await expect(library.getByLabel('Current stage')).toContainText('0xA5A5');
  await page.setViewportSize({ width: 375, height: 812 });
  const viewport = library.getByLabel('Scrollable waveform');
  await viewport.scrollIntoViewIfNeeded();
  await expect.poll(async () => {
    const bounds = await viewport.boundingBox();
    const band = await highlight.locator('rect').boundingBox();
    return Boolean(bounds && band && band.x >= bounds.x + 140
      && band.x + band.width <= bounds.x + bounds.width + 1);
  }).toBe(true);
  await expect.poll(() => page.locator('.cm-content').innerText()).toBe(before);

  await library.getByText('Reveal explanation', { exact: true }).click();
  await expect(library.getByRole('region', { name: 'Lesson notes' })).toContainText('valid data is required');
  await library.getByRole('button', { name: 'Open copy', exact: true }).click();
  await expect(library).not.toBeVisible();
  await expect(page.locator('.cm-content')).toContainText('PWRITE');
  await expect(page.locator('.cm-content')).toContainText('PSLVERR');
  await expect(page.locator('.cm-content')).toContainText('"hscale": 4');
});

test('opens back-to-back reads from the list and follows both completion edges', async ({ page }) => {
  const library = await openLibrary(page);
  await library.getByRole('button', { name: 'Next stage', exact: true }).click();
  await library.getByRole('option', { name: /APB back-to-back reads/i }).click();
  await expect(library.getByRole('heading', { name: 'APB back-to-back reads', exact: true })).toBeVisible();
  await expect(library.getByRole('button', { name: 'Previous stage', exact: true })).toBeDisabled();
  await expect(library.locator('[data-highlight-start]')).toHaveAttribute('data-highlight-start', '2');
  const next = library.getByRole('button', { name: 'Next stage', exact: true });
  for (const [cycle, signal] of [[3, '0x0001'], [4, '0x2004'], [5, '0x002A']] as const) {
    await next.click();
    await expect(library.locator('[data-highlight-start]')).toHaveAttribute('data-highlight-start', String(cycle));
    await expect(library.getByLabel('Current stage')).toContainText(signal);
  }
  await library.getByRole('button', { name: 'Open copy', exact: true }).click();
  await expect(page.locator('.cm-content')).toContainText('PRDATA');
  await expect(page.locator('.cm-content')).toContainText('0x002A');
});

test('starts AHB with a single read and walks through a two-cycle error', async ({ page }) => {
  const library = await openLibrary(page);
  await library.getByRole('button', { name: /^AMBA protocols/ }).click();
  await library.getByRole('button', { name: 'AHB', exact: true }).click();
  await expect(library.getByRole('heading', { name: 'AHB single NONSEQ read' })).toBeVisible();
  await library.getByRole('button', { name: 'Next stage', exact: true }).click();
  await expect(library.getByLabel('Current stage')).toContainText('0x2A');
  await library.getByRole('option', { name: /two-cycle ERROR response/i }).click();
  await library.getByRole('button', { name: /See the first ERROR cycle/ }).click();
  await expect(library.locator('[data-highlight-start]')).toHaveAttribute('data-highlight-start', '4');
  await library.getByRole('button', { name: 'Next stage', exact: true }).click();
  await expect(library.getByLabel('Current stage')).toContainText('0x84 never starts a data phase');
  await expect(library.getByRole('link', { name: /fig. 5-1/ })).toHaveAttribute('href', /#page=61$/);
  await library.getByRole('button', { name: 'Open copy', exact: true }).click();
  await expect(page.locator('.cm-content')).toContainText('HRESP');
  await expect(page.locator('.cm-content')).toContainText('0xDEAD');
});

test('teaches the packet and FIFO in the fundamentals path', async ({ page }) => {
  const before = await page.locator('.cm-content').innerText();
  const library = await openLibrary(page);
  await library.getByRole('button', { name: /^Fundamentals/ }).click();
  await expect(library.getByRole('option')).toHaveCount(7);
  await library.getByRole('button', { name: /Hold A1 through backpressure/ }).click();
  await expect(library.getByLabel('Current stage')).toContainText('data stays A1');
  await expect(library.locator('[data-highlight-start]')).toHaveAttribute('data-highlight-start', '4');
  await expect(library.locator('[data-highlight-start]')).toHaveAttribute('data-highlight-end', '6');
  await library.locator('[data-sample-id="general/synchronous-fifo"]').click();
  await expect(library.getByRole('button', { name: 'Previous stage', exact: true })).toBeDisabled();
  await library.getByRole('button', { name: /Push and pop on the same edge/ }).click();
  await expect(library.getByLabel('Current stage')).toContainText('Occupancy stays one');
  expect(await page.locator('.cm-content').innerText()).toBe(before);
  await library.getByRole('button', { name: 'Open copy', exact: true }).click();
  await expect(page.locator('.cm-content')).toContainText('occupancy');
  await expect(page.locator('.cm-content')).toContainText('"hscale": 3');
});

test('uses SPI sampling edges and SAR decision steps instead of AMBA cycle instructions', async ({ page }) => {
  const library = await openLibrary(page);
  await library.getByRole('button', { name: /^Undulate/ }).click();
  await expect(library.getByRole('option')).toHaveCount(4);
  await library.locator('[data-sample-id="undulate/spi-mode0"]').click();
  await library.getByRole('button', { name: /Capture both directions together/ }).click();
  await expect(library.getByLabel('Current stage')).toContainText('Half-cycle 2');
  await expect(library.getByRole('region', { name: 'Waveform preview', exact: true }))
    .toContainText('left boundaries of columns 2, 4');
  await expect(library).not.toContainText('Columns are clock cycles');
  await library.locator('[data-sample-id="undulate/adc-conversion"]').click();
  await library.getByRole('button', { name: /Reject one trial and retain the next/ }).click();
  await expect(library.getByLabel('Current stage')).toContainText('Steps 4–5');
  await expect(library.getByLabel('Current stage')).toContainText('0xC0=0.75 V');
  await expect(library.getByRole('img')).toBeVisible();
  await expect.poll(() => library.getByRole('img').evaluate((img: HTMLImageElement) => img.complete && img.naturalHeight > 0)).toBe(true);
  await library.getByRole('button', { name: 'Open copy', exact: true }).click();
  await expect(page.locator('.cm-content')).toContainText('HELD (V)');
  await expect(page.locator('.cm-content')).toContainText('"analogue"');
});

test('keeps opened SAR signal labels aligned with canvas targets after the analogue overlay', async ({ page }) => {
  const library = await openLibrary(page);
  await library.getByRole('button', { name: /^Undulate/ }).click();
  await library.locator('[data-sample-id="undulate/adc-conversion"]').click();
  await library.getByRole('button', { name: 'Open copy', exact: true }).click();
  await page.getByTitle('Show or hide source editor', { exact: true }).click();
  await page.getByRole('button', { name: 'Select', exact: true }).click();
  const row = (name: string) => page.locator('[data-signal-row="true"]').filter({ hasText: name });
  await expect(row('HELD (V)')).toContainText('ANA');
  await expect(row('DAC (V)')).toContainText('ANA');
  const canvas = page.getByRole('grid', { name: /Waveform editor/ });

  async function selectAtLabelHeight(name: string) {
    await row(name).scrollIntoViewIfNeeded();
    const label = await row(name).boundingBox();
    const grid = await canvas.boundingBox();
    await canvas.click({ position: { x: 20, y: label!.y + label!.height / 2 - grid!.y } });
    await expect(row(name)).toHaveClass(/rowSelected/);
  }

  for (const name of ['BUSY', 'TRIAL[7:0]', 'KEEP', 'EOC', 'DATA[7:0]']) await selectAtLabelHeight(name);
  await row('DAC (V)').click();
  await selectAtLabelHeight('DAC (V)');
  await row('HELD (V)').click();
  await selectAtLabelHeight('HELD (V)');

  await page.setViewportSize({ width: 1100, height: 650 });
  await page.getByTitle('Zoom in', { exact: true }).click();
  await page.getByTitle('Zoom in', { exact: true }).click();
  const rail = page.getByRole('region', { name: 'Scroll waveform signals vertically' });
  await rail.evaluate((el) => { el.scrollTop = el.scrollHeight; });
  await expect.poll(() => rail.evaluate((el) => el.scrollTop)).toBeGreaterThan(0);
  for (const name of ['BUSY', 'TRIAL[7:0]', 'KEEP', 'EOC', 'DATA[7:0]']) await selectAtLabelHeight(name);
});

test('leads Undulate with complete annotated workflows and opens their native YAML', async ({ page }) => {
  const before = await page.locator('.cm-content').innerText();
  const library = await openLibrary(page);
  await library.getByRole('button', { name: /^Undulate/ }).click();
  await expect(library.getByRole('option').first()).toHaveAttribute('data-sample-id', 'undulate/conversion-average');
  await expect(library.getByRole('heading', { name: 'Acquisition controller: settle, sample, average' })).toBeVisible();
  const acquisition = library.getByRole('img', { name: /Acquisition controller/ });
  await expect(acquisition).toBeVisible();
  await acquisition.evaluate((img: HTMLImageElement) => img.decode());
  const fullTrace = await acquisition.getAttribute('src');
  await library.getByRole('button', { name: /Wait for settling and readiness/ }).click();
  await expect(library.getByLabel('Current stage')).toContainText('Positions 5–7');
  await expect(library.getByLabel('Current stage')).toContainText('32 timer ticks');
  expect(await acquisition.getAttribute('src')).toBe(fullTrace);
  expect(await page.locator('.cm-content').innerText()).toBe(before);

  await library.locator('[data-sample-id="undulate/program-sequence"]').click();
  const programming = library.getByRole('img', { name: /Memory programming/ });
  await expect(programming).toBeVisible();
  await programming.evaluate((img: HTMLImageElement) => img.decode());
  await library.getByRole('button', { name: /Accept the request, not its result/ }).click();
  await expect(library.getByLabel('Current stage')).toContainText('DONE is still low');
  await library.getByRole('button', { name: 'Open copy', exact: true }).click();
  await expect(library).not.toBeVisible();
  await expect(page.locator('.cm-content')).toContainText('REQ_VALID:');
  await expect(page.locator('.cm-content')).toContainText('annotations:');
  await expect(page.locator('.cm-content')).toContainText('Supply setup');
  await expect(page.locator('.cm-content')).toContainText('Program pulse');
  await expect(page.locator('.cm-content')).toContainText('hscale: 2');
});

test('preserves an invalid source draft when opening is declined', async ({ page }) => {
  const editor = page.locator('.cm-content');
  await editor.click();
  await page.keyboard.press('Control+a');
  await page.keyboard.insertText('{ signal: [');
  const library = await openLibrary(page);
  page.once('dialog', async (dialog) => dialog.dismiss());
  await library.getByRole('button', { name: 'Open copy', exact: true }).click();
  await expect(library).toBeVisible();
  await expect(editor).toHaveText('{ signal: [');
  await library.getByRole('button', { name: 'Close sample library' }).click();
  await expect(editor).toHaveText('{ signal: [');
});

test('cancels a pending open when the library closes', async ({ page }) => {
  const library = await openLibrary(page);
  const before = await page.locator('.cm-content').innerText();
  let finishRequest: (() => void) | undefined;
  await page.route('**/samples/amba-apb-write.json', async (route) => {
    await new Promise<void>((resolve) => { finishRequest = resolve; });
    await route.continue().catch(() => undefined);
  });
  await library.getByRole('button', { name: 'Open copy', exact: true }).click();
  await expect(library.getByRole('button', { name: 'Opening…' })).toBeDisabled();
  await expect.poll(() => Boolean(finishRequest)).toBe(true);
  await library.getByRole('button', { name: 'Close sample library' }).click();
  finishRequest!();
  await expect(library).not.toBeVisible();
  await expect.poll(() => page.locator('.cm-content').innerText()).toBe(before);
});

test('shows a retryable preview error without inventing a waveform', async ({ page }) => {
  await page.route('**/samples/amba-apb-write.json', (route) => route.fulfill({ status: 503, body: 'Unavailable' }));
  await page.getByRole('button', { name: 'Samples', exact: true }).click();
  const library = page.getByRole('dialog', { name: 'Sample library' });
  await expect(library.getByRole('alert')).toHaveText('Preview unavailable');
  await expect(library.getByRole('img')).toHaveCount(0);
  await page.unroute('**/samples/amba-apb-write.json');
  await library.getByRole('button', { name: 'Retry preview' }).click();
  await expect(library.getByRole('img')).toBeVisible();
});

test('fits narrow screens and keeps learning notes and opening reachable', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  const library = await openLibrary(page);
  await expect(library.getByRole('button', { name: 'Maximize sample library' })).toBeHidden();
  await library.getByRole('button', { name: /^AMBA protocols/ }).click();
  await library.getByRole('button', { name: 'AHB', exact: true }).click();
  await expect(library.getByRole('option')).toHaveCount(7);
  await library.getByRole('option').last().click();
  await expect(library.getByRole('img')).toBeVisible();
  expect(await library.evaluate((dialog) => dialog.scrollWidth <= dialog.clientWidth)).toBe(true);
  await library.getByRole('button', { name: 'Open copy', exact: true }).scrollIntoViewIfNeeded();
  await expect(library.getByRole('button', { name: 'Open copy', exact: true })).toBeInViewport();
  await library.getByRole('button', { name: 'Open copy', exact: true }).click();
  await expect(library).not.toBeVisible();
  await expect(page.locator('.cm-content')).toContainText('HTRANS');
});
