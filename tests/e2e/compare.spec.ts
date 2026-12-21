import { comparisons } from '../../src/sampleLibrary/comparisons';
import { expect, test, type Locator, type Page } from '@playwright/test';
import { showSource } from './helpers/editor-panels';

const sample = (dialog: Locator, side: 'A' | 'B') => dialog.getByRole('region', { name: new RegExp(`^Sample ${side}:`) });
const button = (scope: Locator, name: string) => scope.getByRole('button', { name, exact: true });

async function checkWaveform(panel: Locator) {
  const image = panel.getByRole('img');
  await image.evaluate((img: HTMLImageElement) => img.decode());
  expect(await image.evaluate((img: HTMLImageElement) => img.naturalWidth > 0 && img.naturalHeight > 0)).toBe(true);
  const waveform = (await image.boundingBox())!;
  const highlight = (await panel.locator('[data-highlight-start]').boundingBox())!;
  for (const key of ['x', 'y', 'width', 'height'] as const) {
    expect(Math.abs(waveform[key] - highlight[key])).toBeLessThan(1);
  }
}

async function openLibrary(page: Page) {
  await page.getByRole('button', { name: 'Samples', exact: true }).click();
  const dialog = page.getByRole('dialog', { name: 'Sample library' });
  await expect(dialog.getByRole('searchbox', { name: 'Search samples' })).toBeFocused();
  await expect(button(dialog, 'Compare')).toBeInViewport();
  return dialog;
}

test('compares independently, swaps previews, and returns to the requested lesson without touching an invalid draft', async ({ page }, info) => {
  await page.setViewportSize({ width: 1540, height: 1000 });
  await page.goto('/');
  await showSource(page);
  const editor = page.locator('.cm-content');
  const prompts: string[] = [];
  page.on('dialog', async (dialog) => { prompts.push(dialog.message()); await dialog.dismiss(); });
  const draft = '{ signal: [';
  await editor.click();
  await page.keyboard.press('Control+a');
  await page.keyboard.insertText(draft);
  const dialog = await openLibrary(page);
  await dialog.getByRole('searchbox').fill('amba/apb/write-wait');
  await button(dialog, 'Compare').click();
  await expect(dialog.getByRole('navigation')).toHaveCount(0);
  await expect(button(dialog, 'Open copy')).toHaveCount(0);
  await expect(dialog).toContainText('Independent time axes');
  const a = sample(dialog, 'A');
  const b = sample(dialog, 'B');
  await expect(a.getByRole('img')).toHaveAccessibleName(/APB write with wait states waveform/);
  await expect(b.getByRole('img')).toHaveAccessibleName(/APB write without wait states waveform/);
  await checkWaveform(a);
  await checkWaveform(b);
  await expect(a.getByLabel('Scrollable waveform')).toBeInViewport();
  await expect(b.getByLabel('Scrollable waveform')).toBeInViewport();
  expect((await a.boundingBox())!.x).toBeLessThan((await b.boundingBox())!.x);
  await dialog.getByText('Insight', { exact: true }).click();
  await expect(dialog.getByText(/Count edges with PSEL/)).toBeVisible();
  const beforeScroll = await b.getByLabel('Scrollable waveform').evaluate((el) => el.scrollLeft);
  const moved = await a.getByLabel('Scrollable waveform').evaluate((el) => {
    const start = el.scrollLeft;
    el.scrollLeft = el.scrollWidth;
    return el.scrollLeft - start;
  });
  expect(moved).toBeGreaterThan(0);
  expect(await b.getByLabel('Scrollable waveform').evaluate((el) => el.scrollLeft)).toBe(beforeScroll);
  const originalB = await b.getByLabel('Current stage').innerText();
  await button(a, 'Next stage').click();
  await expect(b.getByLabel('Current stage')).toHaveText(originalB, { useInnerText: true });
  const stageA = await a.getByLabel('Current stage').innerText();
  const sourceA = await a.getByRole('img').getAttribute('src');
  await button(a, 'Fit').click();
  await expect(button(b, '100%')).toHaveAttribute('aria-pressed', 'true');
  await checkWaveform(a);
  await dialog.screenshot({ path: info.outputPath('compare-wide.png'), animations: 'disabled' });
  await button(dialog, 'Swap samples').click();
  await expect(b.getByRole('img')).toHaveAttribute('src', sourceA!);
  await expect(b.getByLabel('Current stage')).toHaveText(stageA, { useInnerText: true });
  await expect(button(b, 'Fit')).toHaveAttribute('aria-pressed', 'true');
  await button(dialog, 'Maximize sample library').click();
  await button(a, 'Change sample A').click();
  const search = dialog.getByRole('combobox', { name: 'Search samples for A' });
  await search.fill('undulate/spi-mode0');
  await dialog.getByRole('option', { name: /SPI/ }).click();
  await expect(button(a, 'Change sample A')).toBeFocused();
  await checkWaveform(a);
  await expect(a.getByLabel('Current stage')).toContainText('Half-cycle');
  await expect(b.getByLabel('Current stage')).toHaveText(stageA, { useInnerText: true });
  await a.getByText('Reveal explanation', { exact: true }).click();
  await expect(a.getByRole('region', { name: 'Lesson notes' }).locator('details p')).toBeVisible();
  await button(a, 'View A in Learn').click();
  await expect(dialog.locator('[aria-selected="true"]')).toHaveAttribute('data-sample-id', 'undulate/spi-mode0');
  await expect(dialog.locator('[aria-selected="true"]')).toBeFocused();
  await expect(button(dialog, 'Restore sample window size')).toBeVisible();
  expect(prompts).toEqual([]);
  await button(dialog, 'Open copy').click();
  await expect.poll(() => prompts).toEqual(['Discard unsaved changes and load the sample?']);
  await expect(button(dialog, 'Open copy')).toBeEnabled();
  await expect(button(dialog, 'Open copy')).toBeFocused();
  await expect(editor).toHaveText(draft);
  await page.keyboard.press('Escape');
  await expect(dialog).toBeHidden();
  await expect(editor).toHaveText(draft);
  await expect(page.getByRole('button', { name: 'Samples', exact: true })).toBeFocused();
});

test('finds recommended pairs and changes B by keyboard on narrow screens without page overflow', async ({ page }, info) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto('/');
  const dialog = await openLibrary(page);
  await button(dialog, 'Compare').press('Enter');
  const a = sample(dialog, 'A');
  const b = sample(dialog, 'B');
  await button(dialog, 'Suggested pairs').press('Enter');
  const picker = dialog.getByRole('combobox');
  await expect(picker).toBeFocused();
  await picker.fill('translation hit');
  await picker.press('Enter');
  await expect(button(dialog, 'Suggested pairs')).toBeFocused();
  await expect(dialog.getByText(/What work does a translation hit save/)).toBeVisible();
  await checkWaveform(a);
  await checkWaveform(b);
  expect((await a.boundingBox())!.y).toBeLessThan((await b.boundingBox())!.y);
  await dialog.screenshot({ path: info.outputPath('compare-mobile.png'), animations: 'disabled' });
  await button(a, 'Go to B').press('Enter');
  await expect(button(b, 'Change sample B')).toBeFocused();
  await expect(b.getByLabel('Scrollable waveform')).toBeInViewport();
  await button(b, 'Go to A').click();
  await expect(button(a, 'Change sample A')).toBeFocused();
  await page.keyboard.press('Control+f');
  await expect(dialog.getByRole('combobox', { name: 'Search samples for A' })).toBeFocused();
  await picker.press('Escape');
  await button(dialog, 'Suggested pairs').focus();
  await page.keyboard.press('Control+f');
  await expect(picker).toBeFocused();
  await expect(picker).toBeInViewport();
  await picker.fill('iommu/page-walk');
  await expect(dialog.getByRole('option')).toHaveCount(0);
  await picker.fill('amba/apb/read');
  await picker.press('ArrowDown');
  await picker.press('Enter');
  await expect(button(b, 'Change sample B')).toBeFocused();
  await expect(b.getByRole('img')).toHaveAccessibleName(/APB read with wait states waveform/);
  await checkWaveform(b);
  await button(b, 'Next stage').press('Enter');
  await expect(b.getByLabel('Current stage')).toContainText('PREADY=0');
  await expect(button(a, 'Previous stage')).toBeDisabled();
  await button(b, 'Fit').click();
  await checkWaveform(b);
  await expect(button(a, '100%')).toHaveAttribute('aria-pressed', 'true');
  for (const element of [dialog, dialog.getByLabel('Compare waveforms'), a, b, page.locator('html')]) {
    expect(await element.evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(true);
  }
  await button(b, 'Change sample B').press('Enter');
  await picker.press('Escape');
  await expect(picker).toHaveCount(0);
  await expect(button(b, 'Change sample B')).toBeFocused();
  await page.keyboard.press('Escape');
  await expect(dialog).toBeHidden();
});

// Exercise the full curated set. Changing the pair must replace both real previews,
// and exchanging the panels must never reverse the meaning of a guided insight.
for (let start = 0; start < comparisons.length; start += 8) {
  const batch = comparisons.slice(start, start + 8);
  test(`loads and reverses suggested pairs ${start + 1}–${start + batch.length}`, async ({ page }) => {
    await page.goto('/');
    const dialog = await openLibrary(page);
    await button(dialog, 'Compare').click();
    for (const { a, b, question, insight } of batch) {
      await button(dialog, 'Suggested pairs').click();
      await dialog.getByRole('combobox').fill(question);
      const choice = dialog.getByRole('option');
      await expect(choice).toHaveCount(1);
      await choice.click();
      const prompt = dialog.locator('summary').filter({ hasText: question });
      await expect(prompt).toBeVisible();
      await prompt.click();
      for (const [side, id] of [['A', a], ['B', b]] as const) {
        await expect(sample(dialog, side)).toHaveAttribute('data-compare-id', id);
        await checkWaveform(sample(dialog, side));
      }
      await button(dialog, 'Swap samples').click();
      await expect(sample(dialog, 'A')).toHaveAttribute('data-compare-id', b);
      await expect(sample(dialog, 'B')).toHaveAttribute('data-compare-id', a);
      await expect(dialog.getByText(insight, { exact: true })).toBeVisible();
    }
  });
}
