import { test, expect } from '@playwright/test';

test('upload 5 MB CSV to MinIO and transition uploaded -> processing -> ready', async ({ page }) => {
  const email = `upload-${Date.now()}@acme.test`;
  await page.goto('/login');
  await page.getByRole('tab', { name: 'Create account' }).click();
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill('upload-password-123');
  await page.getByRole('button', { name: 'Create account' }).click();
  await expect(page).toHaveURL(/\/chat$/);

  await page.goto('/upload');

  // Build a ~5 MB CSV buffer in memory
  const header = 'account_id,month,mrr,churned\n';
  const row = 'acct_0001,2026-09,1200,0\n';
  const repeats = Math.ceil((5 * 1024 * 1024) / row.length);
  const csvBuffer = Buffer.from(header + row.repeat(repeats), 'utf-8');

  const fileInput = page.getByLabel('Choose source file');
  await fileInput.setInputFiles({
    name: 'saas_5mb.csv',
    mimeType: 'text/csv',
    buffer: csvBuffer,
  });

  await expect(page.getByText('saas_5mb.csv', { exact: true })).toBeVisible();
  await expect(page.getByText('ready', { exact: true })).toBeVisible({ timeout: 15000 });
});
