import { expect, test } from '@playwright/test';
import { showSource } from './helpers/editor-panels';

test('links a source caret and a clicked cell without editing the APB sample', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Samples', exact: true }).click();
  await page.getByRole('button', { name: 'Open copy', exact: true }).click();
  await showSource(page);
  await page.getByRole('button', { name: 'Select', exact: true }).click();
  const editor = page.locator('.cm-content');
  const original = await editor.innerText();
  const saveStatus = page.getByLabel('Document save status');
  const initialStatus = await saveStatus.innerText();

  // Move the caret onto the continuation immediately before PENABLE rises.
  await editor.locator('.cm-line').filter({ hasText: '0..10...' }).click();
  await editor.press('End');
  for (let i = 0; i < 7; i++) await editor.press('ArrowLeft');
  const symbol = page.locator('.waveSourceSymbol[data-active="true"]');
  await expect(symbol).toHaveText('.');
  await expect(page.getByText(/PENABLE · cell 3/)).toBeVisible();
  await editor.press('ArrowRight');
  await expect(symbol).toHaveText('1');
  await expect(page.getByText(/PENABLE · cell 4/)).toBeVisible();

  // Click one cell to the right of the outlined step, directly on the canvas.
  const cell = await page.locator('.waveSourceCell').boundingBox();
  if (!cell) throw new Error('Missing linked waveform cell');
  await page.mouse.click(cell.x + 1.5 * cell.width, cell.y + cell.height / 2);
  await expect(page.locator('.cm-waveSourceChar')).toHaveText('0');
  await expect(page.getByText(/PENABLE · cell 5/)).toBeVisible();
  await expect(editor).toHaveText(original, { useInnerText: true });
  await expect(saveStatus).toHaveText(initialStatus);

  await page.getByTitle('Show or hide source editor').click();
  await expect(page.locator('.waveSourceCell')).toHaveCount(0);
});

test('rebuilds the link after an invalid JSON5 wave is repaired', async ({ page }) => {
  await page.goto('/');
  await showSource(page);
  const editor = page.locator('.cm-content');
  const source = "{signal:[{name:'gate',wave:'1.|'}]}";
  await editor.fill(source);
  await expect(page.getByText('gate', { exact: true }).first()).toBeVisible();

  await editor.press('End');
  for (let i = source.length; i > source.indexOf('|'); i--) await editor.press('ArrowLeft');
  const symbol = page.locator('.waveSourceSymbol[data-active="true"]');
  await expect(symbol).toHaveText('|');

  await page.keyboard.insertText("'");
  await expect(page.getByText('✓ Valid', { exact: true })).toHaveCount(0);
  await expect(symbol).toHaveCount(0);
  await editor.press('Backspace');
  await expect(page.getByText('✓ Valid', { exact: true })).toBeVisible();
  await expect(symbol).toHaveText('|');
});

for (const [extension, source] of [
  ['json', JSON.stringify({ signal: [{ name: 'burst', wave: '01', repeat: 2, periods: [0.5, 1.5, 1, 1] }] }, null, 2)],
  ['yaml', "burst:\n  wave: '01'\n  repeat: 2\n  periods: [0.5, 1.5, 1, 1]\n"],
  ['toml', "[burst]\nwave = '01'\nrepeat = 2\nperiods = [0.5, 1.5, 1, 1]\n"],
]) {
  test(`links variable-width cells and repeated characters after opening Undulate ${extension}`, async ({ page }) => {
    await page.addInitScript(() => Object.defineProperty(window, 'showOpenFilePicker', { value: undefined }));
    await page.goto('/');
    await page.getByRole('button', { name: 'File ▾', exact: true }).click();
    const chosen = page.waitForEvent('filechooser');
    await page.getByRole('button', { name: 'Open document…', exact: true }).click();
    await (await chosen).setFiles({ name: 'burst.undulate.' + extension, mimeType: 'text/plain', buffer: Buffer.from(source) });
    await expect(page.getByLabel('Current filename', { exact: true })).toHaveText('burst.undulate.' + extension);
    await showSource(page);
    await page.getByRole('button', { name: 'Select', exact: true }).click();
    const line = page.locator('.cm-line').filter({ hasText: /wave.*01/ });
    const text = await line.innerText();
    await line.click();
    await page.keyboard.press('End');
    for (let i = text.length; i > text.indexOf('01') + 1; i--) await page.keyboard.press('ArrowLeft');
    await expect(page.getByText(/burst · cell 2/)).toBeVisible();
    const symbols = page.locator('.waveSourceSymbol');
    await expect(symbols).toHaveCount(4);
    const bounds = await symbols.evaluateAll((els) => els.map((el) => {
      const { x, y, width, height } = el.getBoundingClientRect();
      return { x, y, width, height };
    }));
    expect(bounds[1].width / bounds[0].width).toBeCloseTo(3);
    const third = bounds[2];
    await page.mouse.click(third.x + third.width / 2, third.y + third.height / 2);
    await expect(page.getByText(/burst · cell 3/)).toBeVisible();
    await expect(page.locator('.cm-waveSourceChar')).toHaveText('0');
    await expect(symbols.nth(2)).toHaveAttribute('data-active', 'true');
    await expect(page.getByLabel('Document save status')).toHaveText('Saved to disk');
  });
}

test('keeps an overlaid analogue trace selected when clicking back from YAML to the ADC canvas', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Samples', exact: true }).click();
  await page.getByRole('button', { name: /Undulate 4/ }).click();
  await page.getByRole('option', { name: /SAR ADC/ }).click();
  await page.getByRole('button', { name: 'Open copy', exact: true }).click();
  await showSource(page);
  await page.getByRole('button', { name: 'Select', exact: true }).click();
  await page.getByRole('button', { name: 'YAML', exact: true }).click();

  const editor = page.locator('.cm-content');
  const line = editor.locator('.cm-line').filter({ hasText: /wave: s\.\.s/ });
  const text = await line.innerText();
  await line.click();
  await editor.press('End');
  for (let i = text.length; i > text.indexOf('s..s') + 2; i--) await editor.press('ArrowLeft');
  await expect(page.getByText(/DAC \(V\) · cell 3/)).toBeVisible();
  const cell = await page.locator('.waveSourceCell').boundingBox();
  if (!cell) throw new Error('Missing DAC cell outline');
  await page.mouse.click(cell.x + cell.width * 1.5, cell.y + cell.height / 2);
  await expect(page.getByText(/DAC \(V\) · cell 4/)).toBeVisible();
  await expect(page.locator('.cm-waveSourceChar')).toHaveText('s');
});
