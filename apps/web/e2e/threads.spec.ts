import { test, expect } from '@playwright/test';

test('creates 3 threads, reloads, switches between them with history intact', async ({ page }) => {
  const email = `threads-${Date.now()}@acme.test`;
  await page.goto('/login');
  await page.getByRole('tab', { name: 'Create account' }).click();
  await page.getByLabel('Email').fill(email);
  await page.getByLabel('Password').fill('threads-password-123');
  await page.getByRole('button', { name: 'Create account' }).click();
  await expect(page).toHaveURL(/\/chat$/);

  const questions = [
    'First thread revenue question',
    'Second thread churn question',
    'Third thread margin question',
  ];
  const threadUrls: string[] = [];

  for (const q of questions) {
    await page.getByRole('button', { name: '+ New thread' }).click();
    await expect(page).toHaveURL(/\/chat$/);
    await expect(page.getByRole('heading', { name: /Set up|Workspace/ })).toBeVisible();
    const textbox = page.getByRole('textbox');
    await textbox.fill(q);
    await textbox.press('Enter');
    await expect(page).toHaveURL(/\/chat\/[0-9a-f-]+$/, { timeout: 10000 });
    await expect(page.getByRole('main').getByText(q)).toBeVisible();
    await expect(page.getByText(/No sources are ready/i)).toBeVisible({ timeout: 10000 });
    threadUrls.push(page.url());
  }

  // Reload page and verify all 3 threads appear in the rail and history stays intact
  await page.reload();
  for (const q of questions) {
    await expect(page.getByRole('link', { name: q })).toBeVisible();
  }

  // Switch between threads and verify each thread's own question is rendered
  await page.getByRole('link', { name: questions[0] }).click();
  await expect(page).toHaveURL(threadUrls[0]);
  await expect(page.getByRole('main').getByText(questions[0])).toBeVisible();

  await page.getByRole('link', { name: questions[1] }).click();
  await expect(page).toHaveURL(threadUrls[1]);
  await expect(page.getByRole('main').getByText(questions[1])).toBeVisible();

  // Capture 1440px and 390px light/dark screenshots per E6
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.evaluate(() => document.documentElement.removeAttribute('data-theme'));
  await page.screenshot({ path: '../../docs/screens/p34-threads-1440-light.png', fullPage: true });
  await page.evaluate(() => document.documentElement.setAttribute('data-theme', 'dark'));
  await page.screenshot({ path: '../../docs/screens/p34-threads-1440-dark.png', fullPage: true });

  await page.setViewportSize({ width: 390, height: 844 });
  await page.evaluate(() => document.documentElement.removeAttribute('data-theme'));
  await page.screenshot({ path: '../../docs/screens/p34-threads-390-light.png', fullPage: true });
  await page.evaluate(() => document.documentElement.setAttribute('data-theme', 'dark'));
  await page.screenshot({ path: '../../docs/screens/p34-threads-390-dark.png', fullPage: true });
});
