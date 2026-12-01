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

  // Answer when no sources are ready renders plain message + Open Sources link
  await expect(
    page.getByText(
      'No sources are ready in this workspace yet. Add a data file or document in Sources to ask questions.'
    )
  ).toBeVisible();
  await expect(page.getByRole('link', { name: 'Open Sources' })).toBeVisible();

  // Collapsed trace line renders and expands to step detail
  const traceToggle = page.getByRole('button', { name: /1 steps/ });
  await expect(traceToggle).toBeVisible();
  await traceToggle.click();
  await expect(page.getByText('no ready sources', { exact: true })).toBeVisible();
});
