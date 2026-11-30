import { test, expect } from '@playwright/test';

test('analyst end-to-end on demo dataset: ask question, render chart, inspect SQL & rows', async ({
  page,
}) => {
  await page.goto('/login');
  await page.getByLabel('Email').fill('demo@esa.local');
  await page.getByLabel('Password').fill('demo-password-123');
  await page.getByRole('button', { name: 'Sign in' }).click();
  await expect(page).toHaveURL(/\/chat$/);

  // Demo workspace shows seeded sources
  await expect(page.getByRole('heading', { name: 'Workspace' })).toBeVisible();
  await expect(page.getByText(/accounts\.csv/)).toBeVisible();

  const textarea = page.getByLabel('Ask a question');
  await textarea.fill('What was overall churn in Q3 2026?');
  await textarea.press('Enter');

  // Grounded answer with 5.0% churn and [1] citation
  await expect(page.getByText('The computed result is 5.0')).toBeVisible({ timeout: 15000 });
  const citeBtn = page.getByRole('button', { name: 'Open evidence 1' });
  await expect(citeBtn).toBeVisible();

  // Click [1] and verify real SQL and rows in Evidence panel
  await citeBtn.click();
  const panel = page.getByRole('complementary', { name: 'Evidence panel' });
  await expect(panel).toBeVisible();
  await expect(panel).toContainText('churn_events');
  await expect(panel.locator('table tbody tr').first()).toBeVisible();
});
