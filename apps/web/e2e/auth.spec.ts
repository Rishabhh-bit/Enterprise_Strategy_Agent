import { test, expect } from '@playwright/test';

test('sign up, refresh stays signed in, sign out returns to sign-in', async ({ page }) => {
  const email = `e2e-${Date.now()}@acme.test`;

  await page.goto('/login');
  await page.getByRole('tab', { name: 'Create account' }).click();
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill('e2e-password-123');
  await page.getByRole('button', { name: 'Create account' }).click();

  await expect(page).toHaveURL(/\/chat$/);
  await expect(page.getByText(email).first()).toBeVisible();

  // Refresh stays signed in via /me cookie session
  await page.reload();
  await expect(page).toHaveURL(/\/chat$/);
  await expect(page.getByText(email).first()).toBeVisible();

  // Sign out returns to sign-in
  await page.getByRole('button', { name: 'Sign out' }).click();
  await expect(page).toHaveURL(/\/login$/);
});
