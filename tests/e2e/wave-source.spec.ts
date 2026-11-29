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
