import { test, expect } from '@playwright/test';

test('passage citation renders highlight in --highlight', async ({ page }) => {
  const email = `passage-${Date.now()}@acme.test`;
  await page.goto('/login');
  await page.getByRole('tab', { name: 'Create account' }).click();
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill('passage-password-123');
  await page.getByRole('button', { name: 'Create account' }).click();
  await expect(page).toHaveURL(/\/chat$/);

  await page.goto('/chat?fixture=1');

  const cite2 = page.getByRole('button', { name: 'Open evidence 2' });
  await cite2.click();

  const panel = page.getByRole('complementary', { name: 'Evidence panel' });
  await expect(panel).toBeVisible();

  const mark = panel.getByTestId('passage-highlight');
  await expect(mark).toBeVisible();
});
