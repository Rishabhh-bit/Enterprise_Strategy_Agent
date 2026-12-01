import { test, expect } from '@playwright/test';

test('evidence panel opens on [1] click and supports keyboard-only path', async ({ page }) => {
  const email = `evidence-${Date.now()}@acme.test`;
  await page.goto('/login');
  await page.getByRole('tab', { name: 'Create account' }).click();
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill('evidence-password-123');
  await page.getByRole('button', { name: 'Create account' }).click();
  await expect(page).toHaveURL(/\/chat$/);

  await page.goto('/chat?fixture=1');

  const citeBtn = page.getByRole('button', { name: 'Open evidence 1' });
  await citeBtn.click();

  const panel = page.getByRole('complementary', { name: 'Evidence panel' });
  await expect(panel).toBeVisible();
  await expect(panel).toContainText('SELECT month, ROUND(100.0 * churned / active, 1) AS churn_pct');

  // Escape closes the panel and restores focus to [1]
  await page.keyboard.press('Escape');
  await expect(panel).toBeHidden();
  await expect(citeBtn).toBeFocused();

  // Keyboard-only: Enter re-opens the panel
  await page.keyboard.press('Enter');
  await expect(panel).toBeVisible();
});
