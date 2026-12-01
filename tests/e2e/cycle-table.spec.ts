import { readFile } from 'node:fs/promises';
import { expect, test } from '@playwright/test';

test('previews and downloads the same APB completion row in CSV and TSV', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Samples', exact: true }).click();
  const library = page.getByRole('dialog', { name: 'Sample library' });
  await library.locator('[data-sample-id="amba/apb/write"]').click();
  await library.getByRole('button', { name: 'Open copy' }).click();
  await page.getByRole('button', { name: /^File/ }).click();
  await page.getByRole('button', { name: /Export/ }).click();
  const dialog = page.getByRole('dialog', { name: 'Export diagram' });
  await dialog.getByLabel('Format', { exact: true }).selectOption('cycle-table');
  const preview = dialog.getByRole('table', { name: 'Signal values' });
  const cycle = preview.getByRole('button', { name: 'Inspect cycle 3', exact: true });
  await cycle.click();
  await expect(cycle).toHaveAttribute('aria-pressed', 'true');
  const expected = ['0', '1', '1', '1', '0x1000', '0xDEADBEEF', '1', '0'];
  await expect(preview.getByRole('row', { name: /^Inspect cycle 3\b/ }).getByRole('cell')).toHaveText(expected);
  for (const [format, delimiter] of [['csv', ','], ['tsv', '\t']] as const) {
    const downloading = page.waitForEvent('download');
    await dialog.getByRole('button', { name: 'Download ' + format.toUpperCase() }).click();
    const download = await downloading;
    expect(download.suggestedFilename()).toBe('amba-apb-write.' + format);
    const lines = (await readFile((await download.path())!, 'utf8')).trimEnd().split('\r\n');
    expect(lines).toHaveLength(9);
    expect(lines[0]!.split(delimiter)).toEqual(await preview.getByRole('columnheader').allTextContents());
    expect(lines[4]!.split(delimiter)).toEqual(['3', ...expected]);
  }
});
