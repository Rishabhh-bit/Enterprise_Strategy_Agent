import { test, expect } from '@playwright/test';

test('full DAG in chat: data question, policy PDF question, and strategy brief + export', async ({
  page,
}) => {
  await page.goto('/login');
  await page.getByLabel('Email').fill('demo@esa.local');
  await page.getByLabel('Password').fill('demo-password-123');
  await page.getByRole('button', { name: 'Sign in' }).click();
  await expect(page).toHaveURL(/\/chat$/);

  const textarea = page.getByLabel('Ask a question');

  // (a) Data question -> chart + cited SQL
  await textarea.fill('What is total MRR by segment?');
  await textarea.press('Enter');
  await expect(page.locator('.ledger-exhibit svg').first()).toBeVisible({ timeout: 15_000 });
  await page.getByRole('button', { name: /Open evidence/ }).first().click();
  await expect(page.getByText(/SELECT/i).first()).toBeVisible();
  await page.keyboard.press('Escape');

  // (b) Policy question over PDF -> cited passage
  await textarea.fill('What does our retention policy say about discounts?');
  await textarea.press('Enter');
  await expect(page.getByText(/retention/i).first()).toBeVisible({ timeout: 15_000 });

  // (c) Strategy question -> BriefBlock + PDF/PPTX export on /reports
  await textarea.fill('What should we do about churn?');
  await textarea.press('Enter');
  await expect(page.getByText('Proactive CSM outreach').first()).toBeVisible({ timeout: 15_000 });

  await page.goto('/reports');
  await expect(page.getByText('Select Q4 retention intervention.').first()).toBeVisible();
  const [pdfResp] = await Promise.all([
    page.waitForResponse((r) => r.url().includes('/export?format=pdf') && r.status() === 200),
    page.getByRole('button', { name: 'Export PDF' }).first().click(),
  ]);
  expect(pdfResp.ok()).toBe(true);

  const [pptxResp] = await Promise.all([
    page.waitForResponse((r) => r.url().includes('/export?format=pptx') && r.status() === 200),
    page.getByRole('button', { name: 'Export PPTX' }).first().click(),
  ]);
  expect(pptxResp.ok()).toBe(true);
});
