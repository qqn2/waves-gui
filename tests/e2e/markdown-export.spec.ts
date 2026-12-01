import { expect, test, type Page } from '@playwright/test';
import apbWrite from '../../public/samples/amba-apb-write.json' with { type: 'json' };

async function openMarkdownExport(page: Page) {
  await page.getByRole('button', { name: /^File/ }).click();
  await page.getByRole('button', { name: /Export/ }).click();
  const dialog = page.getByRole('dialog', { name: 'Export diagram' });
  await dialog.getByLabel('Format', { exact: true }).selectOption('markdown');
  return dialog;
}

test('copies the previewed APB diagram as a fenced WaveDrom block', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Samples', exact: true }).click();
  const library = page.getByRole('dialog', { name: 'Sample library' });
  await library.locator('[data-sample-id="amba/apb/write"]').click();
  await library.getByRole('button', { name: 'Open copy' }).click();
  const dialog = await openMarkdownExport(page);
  const block = await dialog.getByLabel('Markdown preview').inputValue();
  const lines = block.trimEnd().split('\n');
  expect(lines.shift()).toBe('```wavedrom');
  expect(lines.pop()).toBe('```');
  expect(JSON.parse(lines.join('\n'))).toEqual(apbWrite);

  // Capture clipboard writes without accessing the user's clipboard in CI.
  await page.evaluate(() => {
    Object.defineProperty(navigator, 'clipboard', {
      value: { writeText: async (text: string) => { document.body.dataset.copied = text; } },
    });
  });
  await dialog.getByRole('button', { name: 'Copy Markdown', exact: true }).click();
  await expect(dialog.getByRole('status')).toContainText('Copied as Markdown');
  expect(await page.locator('body').getAttribute('data-copied')).toBe(block);
});

test('selects the whole block when clipboard access is denied', async ({ page }) => {
  await page.goto('/');
  const dialog = await openMarkdownExport(page);
  await page.evaluate(() => {
    Object.defineProperty(navigator, 'clipboard', {
      value: { writeText: async () => { throw new DOMException('Denied', 'NotAllowedError'); } },
    });
  });
  await dialog.getByRole('button', { name: 'Copy Markdown' }).click();
  const preview = dialog.getByLabel('Markdown preview');
  await expect(dialog.getByRole('alert')).toContainText('Copy command');
  await expect(preview).toBeFocused();
  expect(await preview.evaluate((el: HTMLTextAreaElement) =>
    el.value.slice(el.selectionStart, el.selectionEnd))).toBe(await preview.inputValue());
});

test('shows WaveDrom conversion warnings before copying an analogue diagram', async ({ page }) => {
  await page.goto('/');
  await page.getByLabel('Undulate extensions').check();
  await page.getByRole('button', { name: 'Add analog', exact: true }).click();
  const dialog = await openMarkdownExport(page);
  await expect(dialog.getByRole('status')).toContainText('cannot be represented in WaveDrom JSON');
  await expect(dialog.getByRole('button', { name: 'Copy Markdown with warnings' })).toBeVisible();
});
