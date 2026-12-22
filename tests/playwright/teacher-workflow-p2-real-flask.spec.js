const { test, expect } = require('@playwright/test');

const baseURL = process.env.TEACHER_FLASK_BASE_URL || 'http://127.0.0.1:4174';
const fixturePassword = process.env.TEACHER_CI_BROWSER_PASSWORD || '';

async function login(page, username, next) {
  expect(fixturePassword, 'CI must provide the ephemeral real-Flask browser fixture password').not.toBe('');
  await page.goto(`${baseURL}/login?next=${encodeURIComponent(next)}`, { waitUntil: 'domcontentloaded' });
  await page.locator('#login-username').fill(username);
  await page.locator('#login-password').fill(fixturePassword);
  await Promise.all([
    page.waitForURL(url => !url.pathname.endsWith('/login'), { timeout: 15000 }),
    page.locator('#login-form button[type="submit"]').click(),
  ]);
  await page.waitForLoadState('domcontentloaded');
}

test('teacher evaluates DOPS on /evaluate and the learner sees the server-recorded result', async ({ page, browser }) => {
  await login(page, 'p2teacher', '/evaluate');
  const card = page.locator('.ev-item').filter({ hasText: 'P2 測試學員' });
  await expect(card).toBeVisible({ timeout: 15000 });
  await card.click();
  const form = page.locator('[data-ev-form]');
  await expect(form).toContainText('P2 臨床技能評核 E2E');

  const rows = form.locator('fieldset.ev-row');
  const count = await rows.count();
  expect(count).toBeGreaterThan(0);
  for (let index = 0; index < count; index += 1) {
    await rows.nth(index).locator('label.ev-rate').filter({ has: page.locator('input[value="4"]') }).click();
  }
  await expect(form.locator('[data-ev-total]')).toContainText('80 分');
  await page.locator('#ev-feedback').fill('P2 E2E 完成臨床技能觀察');
  await form.locator('button[type="submit"]').click();
  await expect(page.locator('#main')).toContainText('已送出 P2 測試學員', { timeout: 15000 });
  await expect(page.locator('.ev-item').filter({ hasText: 'P2 測試學員' })).toHaveCount(0);

  const context = await page.request.get(`${baseURL}/api/pgy/course-records/context?courseId=p2-dops&learner=p2student`);
  expect(context.status()).toBe(200);
  expect((await context.json()).history[0].score).toBe(80);

  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth);
  expect(overflow).toBe(false);

  // 學員看得到教師回饋，也不能替自己評核。
  const learnerContext = await browser.newContext();
  const learnerPage = await learnerContext.newPage();
  await login(learnerPage, 'p2student', '/c/p2-dops');
  await expect(learnerPage.locator('#main')).toContainText('P2 E2E 完成臨床技能觀察', { timeout: 15000 });
  const denied = await learnerPage.request.post(`${baseURL}/api/pgy/course-records/evaluate`, {
    headers: { Origin: baseURL },
    data: { courseId: 'p2-dops', learner: 'p2student', kind: 'dops', ratings: [] },
  });
  expect(denied.status()).toBe(403);
  await learnerContext.close();
});
