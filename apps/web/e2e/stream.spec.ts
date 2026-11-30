import { test, expect } from '@playwright/test';

test('composer sends message and renders stub run answer and trace', async ({ page }) => {
  const email = `stream-${Date.now()}@acme.test`;
  await page.goto('/login');
  await page.getByRole('tab', { name: 'Create account' }).click();
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill('stream-password-123');
  await page.getByRole('button', { name: 'Create account' }).click();
  await expect(page).toHaveURL(/\/chat$/);

  const textarea = page.getByLabel('Ask a question');
  await textarea.fill('What was Q3 churn?');
  await textarea.press('Enter');

  // Answer from T1.4 stub run renders in Turn
  await expect(
    page.getByText('Stub analysis complete. No live data sources are connected yet.')
  ).toBeVisible();

  // Collapsed trace line renders and expands to ordered steps
  const traceToggle = page.getByRole('button', { name: /2 steps · 30 ms/ });
  await expect(traceToggle).toBeVisible();
  await traceToggle.click();
  await expect(page.getByText('stub route', { exact: true })).toBeVisible();
  await expect(page.getByText('stub analysis complete', { exact: true })).toBeVisible();
});
