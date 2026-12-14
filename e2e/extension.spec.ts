import { test, expect } from '@playwright/test';

test.describe('ATLAS Extension E2E (Initial Setup)', () => {
  test.skip(
    true,
    'Extension E2E requires a built dist/ bundle and headed Chromium with --load-extension.',
  );

  test('loads popup page and displays ATLAS header', async ({ page }) => {
    await page.goto('http://localhost:5173');
    await expect(page.getByText('ATLAS')).toBeVisible();
  });
});
