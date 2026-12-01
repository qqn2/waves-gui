import { readFile } from 'node:fs/promises';
import { expect, test } from '@playwright/test';

test('marks DUT inputs, changes the clock period and downloads the displayed SystemVerilog driver', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Samples', exact: true }).click();
  const samples = page.getByRole('dialog', { name: 'Sample library' });
  await samples.locator('[data-sample-id="amba/apb/write-wait"]').click();
  await samples.getByRole('button', { name: 'Open copy' }).click();
  await page.getByRole('button', { name: /^File/ }).click();
  await page.getByRole('button', { name: /Export/ }).click();
  const dialog = page.getByRole('dialog', { name: 'Export diagram' });
  await dialog.getByLabel('Format', { exact: true }).selectOption('stimulus');
  const download = dialog.getByRole('button', { name: 'Download SystemVerilog' });
  await expect(download).toBeDisabled();
  await expect(dialog.getByRole('checkbox', { name: /PCLK/ })).toBeDisabled();
  for (const name of ['PSEL', 'PENABLE', 'PWRITE', 'PADDR', 'PWDATA']) {
    await dialog.getByRole('checkbox', { name, exact: true }).check();
  }
  const period = dialog.getByLabel('Clock period (ns)');
  await period.fill('0');
  await expect(download).toBeDisabled();
  await dialog.getByRole('radio', { name: 'Use my testbench clock' }).check();
  await expect(period).toHaveCount(0);
  await expect(download).toBeEnabled();
  await dialog.getByText('Generated SystemVerilog', { exact: true }).click();
  const code = dialog.getByLabel('Generated SystemVerilog', { exact: true });
  const external = await code.inputValue();
  expect(external).toContain('input wire clk');
  expect(external).toContain('@(negedge clk);');
  const externalDownload = page.waitForEvent('download');
  await download.click();
  const externalFile = await externalDownload;
  expect(externalFile.suggestedFilename()).toBe('amba-apb-write-wait_stim_tbclk.sv');
  expect(await readFile((await externalFile.path())!, 'utf8')).toBe(external);
  await dialog.getByRole('radio', { name: 'Generate clock' }).check();
  await expect(period).toHaveValue('0');
  await expect(download).toBeDisabled();
  await period.fill('12.5');
  await dialog.getByText('Generated SystemVerilog', { exact: true }).click();
  const preview = await code.inputValue();
  expect(preview).toContain('HALF_PERIOD = 6.25;');
  expect(preview).not.toContain('drive_PREADY');
  const saving = page.waitForEvent('download');
  await download.click();
  const file = await saving;
  expect(file.suggestedFilename()).toBe('amba-apb-write-wait_stim.sv');
  expect(await readFile((await file.path())!, 'utf8')).toBe(preview);
});
