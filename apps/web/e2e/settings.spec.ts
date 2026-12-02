import { test, expect } from '@playwright/test';

test('Settings shows Team, Audit log, Export my data, and Delete workspace for Owner', async ({
  page,
}) => {
  const email = `settings-${Date.now()}@acme.test`;
  await page.goto('/login');
  await page.getByRole('tab', { name: 'Create account' }).click();
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill('settings-password-123');
  await page.getByRole('button', { name: 'Create account' }).click();
  await expect(page).toHaveURL(/\/chat$/);

  await page.getByRole('link', { name: 'Settings' }).click();
  await expect(page).toHaveURL(/\/settings$/);

  await expect(page.getByRole('button', { name: 'Sign out of all devices' })).toBeVisible();
  await expect(page.getByRole('link', { name: 'Export my data' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Plan and usage' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Upgrade to Pro' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Team' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Audit log' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Delete workspace' })).toBeVisible();

  // Capture 1440px and 390px light/dark screenshots per E6
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.evaluate(() => document.documentElement.removeAttribute('data-theme'));
  await page.screenshot({ path: '../../docs/screens/p47-settings-1440-light.png', fullPage: true });
  await page.evaluate(() => document.documentElement.setAttribute('data-theme', 'dark'));
  await page.screenshot({ path: '../../docs/screens/p47-settings-1440-dark.png', fullPage: true });

  await page.setViewportSize({ width: 390, height: 844 });
  await page.evaluate(() => document.documentElement.removeAttribute('data-theme'));
  await page.screenshot({ path: '../../docs/screens/p47-settings-390-light.png', fullPage: true });
  await page.evaluate(() => document.documentElement.setAttribute('data-theme', 'dark'));
  await page.screenshot({ path: '../../docs/screens/p47-settings-390-dark.png', fullPage: true });
});
