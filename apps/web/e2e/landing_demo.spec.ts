import { test, expect } from '@playwright/test';

test('landing, pricing, security, demo, and ephemeral sample workspace', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Strategy answers you can audit' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'How trust works' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Pricing' })).toBeVisible();

  // Capture Landing at 1440, 1024, 390 in light and dark
  for (const [w, h] of [
    [1440, 900],
    [1024, 768],
    [390, 844],
  ] as const) {
    await page.setViewportSize({ width: w, height: h });
    await page.evaluate(() => document.documentElement.removeAttribute('data-theme'));
    await page.screenshot({ path: `../../docs/screens/p68-landing-${w}-light.png`, fullPage: true });
    await page.evaluate(() => document.documentElement.setAttribute('data-theme', 'dark'));
    await page.screenshot({ path: `../../docs/screens/p68-landing-${w}-dark.png`, fullPage: true });
  }

  await page.setViewportSize({ width: 1440, height: 900 });
  await page.evaluate(() => document.documentElement.removeAttribute('data-theme'));

  // Pricing & Security pages
  await page.goto('/pricing');
  await expect(page.getByRole('heading', { name: 'Pricing' })).toBeVisible();
  await expect(page.getByText('Pro', { exact: true })).toBeVisible();

  await page.goto('/security');
  await expect(page.getByRole('heading', { name: 'Security and Data Handling' })).toBeVisible();

  // Demo page (pre-rendered, zero LLM calls) + Try with sample data
  await page.goto('/demo');
  await expect(page.getByRole('heading', { name: 'Read-only example thread' })).toBeVisible();
  await page.screenshot({ path: '../../docs/screens/p68-demo-1440-light.png', fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({ path: '../../docs/screens/p68-demo-390-light.png', fullPage: true });

  await page.setViewportSize({ width: 1440, height: 900 });
  await page.getByRole('button', { name: 'Try with sample data' }).click();
  await expect(page).toHaveURL(/\/chat$/, { timeout: 15000 });
  await expect(page.getByText(/accounts\.csv/)).toBeVisible({ timeout: 10000 });
  await expect(page.getByText(/pricing\.csv/)).toBeVisible({ timeout: 10000 });
});
