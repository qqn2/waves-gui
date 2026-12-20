import { expect, test } from '@playwright/test';
import { studyPaths } from '../../src/sampleLibrary/studyPaths';
import { showSource } from './helpers/editor-panels';

for (const track of ['iommu', 'pcie']) {
  test(`read the entire ${track} path without replacing a draft`, async ({ page }, info) => {
    const chapters = studyPaths[track]!;
    const topics = chapters.flatMap(chapter => chapter.ids);
    await page.setViewportSize(track === 'pcie' ? { width: 390, height: 844 } : { width: 1440, height: 960 });
    await page.goto('/');
    await showSource(page);
    const editor = page.locator('.cm-content');
    const before = await editor.innerText();
    await page.getByRole('button', { name: 'Samples', exact: true }).click();
    const lib = page.getByRole('dialog', { name: 'Sample library' });
    await lib.getByRole('searchbox').fill(topics[0]);
    const guide = lib.getByRole('group', { name: 'Study path' });
    const next = guide.getByRole('button', { name: 'Next lesson' });
    const prev = guide.getByRole('button', { name: 'Previous lesson' });
    await expect(prev).toBeDisabled();
    for (const [i, id] of topics.entries()) {
      if (i) await next.press('Enter');
      await expect(lib.locator('[aria-selected="true"]')).toHaveAttribute('data-sample-id', id);
      await lib.getByRole('img').evaluate((img: HTMLImageElement) => img.decode());
      await expect(guide.locator('summary')).toContainText(chapters.find(chapter => chapter.ids.includes(id))!.name);
      if (i) await expect(lib.getByRole('region', { name: 'Selected sample' }).getByRole('heading', { level: 3 }).first()).toBeFocused();
    }
    await expect(next).toBeDisabled();
    await prev.click();
    await expect(lib.locator('[aria-selected="true"]')).toHaveAttribute('data-sample-id', topics.at(-2)!);
    await guide.locator('summary').click();
    await expect(guide.getByRole('listitem')).toHaveCount(chapters.length);
    await lib.screenshot({ path: info.outputPath(`${track}-guide.png`), animations: 'disabled' });
    await guide.getByRole('button', { name: new RegExp(chapters[1].name) }).click();
    await expect(lib.locator('[aria-selected="true"]')).toHaveAttribute('data-sample-id', chapters[1].ids[0]);
    await expect(guide.locator('details')).not.toHaveAttribute('open', '');
    await expect(editor).toHaveText(before, { useInnerText: true });
  });
}
