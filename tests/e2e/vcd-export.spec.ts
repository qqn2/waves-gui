import { readFile } from 'node:fs/promises';
import { expect, test, type Page } from '@playwright/test';

async function openVcdExport(page: Page) {
  await page.getByRole('button', { name: /^File/ }).click();
  await page.getByRole('button', { name: /Export/ }).click();
  const dialog = page.getByRole('dialog', { name: 'Export diagram' });
  await dialog.getByLabel('Format', { exact: true }).selectOption('vcd');
  return dialog;
}

test('changes the APB time unit, previews actual transitions and downloads a VCD', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Samples', exact: true }).click();
  const library = page.getByRole('dialog', { name: 'Sample library' });
  await library.locator('[data-sample-id="amba/apb/write"]').click();
  await library.getByRole('button', { name: 'Open copy' }).click();
  const dialog = await openVcdExport(page);
  await expect(dialog.getByRole('table')).toContainText('PWDATA=0xDEADBEEF');
  await dialog.getByLabel('Cycle duration').fill('0');
  await expect(dialog.getByRole('button', { name: 'Download VCD' })).toBeDisabled();
  await dialog.getByLabel('Cycle duration').fill('1');
  await dialog.getByLabel('Time unit').selectOption('us');
  await expect(dialog.getByRole('columnheader', { name: 'Time (ns)' })).toBeVisible();
  const downloading = page.waitForEvent('download');
  await dialog.getByRole('button', { name: 'Download VCD' }).click();
  const file = await downloading;
  expect(file.suggestedFilename()).toBe('amba-apb-write.vcd');
  const text = await readFile((await file.path())!, 'utf8');
  expect(text).toContain('$timescale 1 ns $end');
  expect(text).toContain('#500\n0s1\n#1000\n1s1');
  expect(text).toMatch(/#8000\n$/);
});

test('discloses retiming when exporting a VCD through the real import workflow', async ({ page }) => {
  await page.addInitScript(() => Object.defineProperty(window, 'showOpenFilePicker', { value: undefined }));
  await page.goto('/');
  await page.getByRole('button', { name: /^File/ }).click();
  const choosing = page.waitForEvent('filechooser');
  await page.getByRole('button', { name: /Open VCD/ }).click();
  await (await choosing).setFiles('public/samples/example.vcd');
  await expect(page.getByLabel('Current filename', { exact: true })).toContainText('example.vcd');
  const dialog = await openVcdExport(page);
  await expect(dialog.getByRole('status')).toContainText('event order only');
  await expect(dialog.getByRole('table')).toContainText('data=0xA');
  const downloading = page.waitForEvent('download');
  await dialog.getByRole('button', { name: 'Download VCD' }).click();
  const file = await downloading;
  const text = await readFile((await file.path())!, 'utf8');
  expect(text).toContain('original timestamps unavailable');
  expect(text).toContain('#30\n1s1\n1s4\n#40\n0s1\nb1010 s3\n0s4\n#50');
});
