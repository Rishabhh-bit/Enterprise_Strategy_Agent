import path from 'node:path';
import { test, expect } from '@playwright/test';

const SCREENS_DIR = path.resolve(process.cwd(), '../../docs/screens');

const WIDTHS = [1440, 1024, 390] as const;

test('capture responsive shell screenshots at 1440, 1024, 390', async ({ page }) => {
  const email = `shell-${Date.now()}@acme.test`;
  await page.goto('/login');
  await page.getByRole('tab', { name: 'Create account' }).click();
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill('shell-password-123');
  await page.getByRole('button', { name: 'Create account' }).click();
  await expect(page).toHaveURL(/\/chat$/);

  for (const width of WIDTHS) {
    await page.setViewportSize({ width, height: 900 });
    await page.screenshot({
      path: path.join(SCREENS_DIR, `shell-${width}.png`),
      fullPage: true,
    });
  }
});
