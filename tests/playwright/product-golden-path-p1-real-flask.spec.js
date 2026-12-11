const { test, expect } = require('@playwright/test');

const baseURL = process.env.TEACHER_FLASK_BASE_URL || 'http://127.0.0.1:4174';
const fixturePassword = process.env.TEACHER_CI_BROWSER_PASSWORD || '';

// These golden paths exercise our own Flask-served code. Third-party CDN
// scripts (Tailwind, Chart.js, ...) are render-blocking in system.html, so a slow
// CDN on the CI runner stalls navigation and makes the login helper time out.
// Fail them fast instead so the result depends only on this repository.
test.beforeEach(async ({ page }) => {
  await page.route(/^https:\/\/(cdn\.tailwindcss\.com|cdn\.jsdelivr\.net|cdnjs\.cloudflare\.com)\//, route => route.abort());
});

async function login(page, username, next = '/system?area=internal&group=grpBio') {
  expect(fixturePassword, 'CI must provide the ephemeral real-Flask browser fixture password').not.toBe('');
  await page.goto(`${baseURL}/login?next=${encodeURIComponent(next)}`, { waitUntil: 'domcontentloaded' });
  await page.locator('#login-username').fill(username);
  await page.locator('#login-password').fill(fixturePassword);
  await Promise.all([
    page.waitForURL(url => !url.pathname.endsWith('/login'), { timeout: 15000, waitUntil: 'domcontentloaded' }),
    page.locator('#login-form button[type="submit"]').click(),
  ]);
  await page.waitForLoadState('domcontentloaded');
}

async function logout(page) {
  await page.evaluate(async () => {
    await fetch('/api/auth/logout', { method: 'POST', credentials: 'same-origin' });
  });
  // The page may react to the sign-out itself (the shell sends the user to /login);
  // a second navigation is harmless and avoids a navigation race.
  await page.goto(`${baseURL}/login`, { waitUntil: 'domcontentloaded' }).catch(() => page.waitForTimeout(500));
  if (!page.url().endsWith('/login')) await page.goto(`${baseURL}/login`, { waitUntil: 'domcontentloaded' });
}

test('GP-07 dual-role account switches learner and teacher personas without system leakage', async ({ page }) => {
  await login(page, 'gp07dual');

  const meResponse = await page.request.get(`${baseURL}/api/auth/profile`);
  expect(meResponse.status()).toBe(200);
  const me = await meResponse.json();
  expect(me.authenticated).toBeTruthy();
  expect(me.user.roles).toEqual(expect.arrayContaining(['student', 'clinical_teacher']));
  expect(me.user.preferredGroup).toBe('grpBio');

  // 2026-12 redesign: the old 我的學習｜教師工作區｜系統管理 switch is gone. A dual-role
  // account gets the teacher-tools button; it never offers 系統管理 to a non-admin.
  const fab = page.locator('#ui-fab');
  await expect(fab).toBeVisible({ timeout: 15000 });
  await fab.getByRole('button', { name: /教師工具/ }).click();
  const tools = page.locator('#ui-fab-pop');
  await expect(tools).toBeVisible();
  await expect(tools.getByRole('link', { name: /管理本組課程與教材/ })).toBeVisible();
  await expect(tools.getByRole('link', { name: /系統管理/ })).toHaveCount(0);

  await tools.getByRole('link', { name: /管理本組課程與教材/ }).click();
  await page.waitForURL(url => url.searchParams.get('persona') === 'teacher' || url.searchParams.get('workspace') === 'course-materials', { timeout: 15000, waitUntil: 'domcontentloaded' });
  await expect(page.locator('#admin-nav-worker')).toBeHidden();
  await expect(page.locator('#admin-nav-people')).toBeHidden();

  // Back to learning through the name menu.
  await page.locator('#ui-me').click();
  await page.locator('#ui-me-pop').getByRole('link', { name: '我的學習紀錄' }).click();
  await page.waitForURL(url => !url.searchParams.has('admin') && url.searchParams.get('workspace') === null, { timeout: 15000, waitUntil: 'domcontentloaded' });
  await expect(page.locator('#admin-section-worker')).toBeHidden();
});

test('GP-08 system administrator provisions scoped teacher who gets only canonical permissions', async ({ page }) => {
  // 2026-12 redesign: people are managed on /manage (the old people workspace redirects there).
  await login(page, 'gp08admin', '/system?admin=1&workspace=people&persona=system');
  await page.waitForURL(url => url.pathname === '/manage', { timeout: 15000, waitUntil: 'domcontentloaded' });
  await page.locator('[data-mg-new]').click();
  const form = page.locator('[data-mg-form]');
  await form.locator('input[name="name"]').fill('GP08 臨床教師');
  await form.locator('input[name="empId"]').fill('GP08TARGET');
  await form.locator('select[name="preferredGroup"]').selectOption('grpBio');
  await form.locator('input[name="roles"][value="student"]').uncheck();
  await form.locator('input[name="roles"][value="clinical_teacher"]').check();
  await form.getByRole('button', { name: '儲存' }).click();
  await expect(page.locator('[role="status"]')).toContainText('已儲存', { timeout: 15000 });
  await expect(page.locator('table')).toContainText('GP08TARGET');
  // Set a known password through the editor so the next step can sign in.
  await page.locator('[data-mg-edit="gp08target"]').click();
  await page.locator('[data-mg-form] input[name="password"]').fill(fixturePassword);
  await page.locator('[data-mg-form]').getByRole('button', { name: '儲存' }).click();
  await expect(page.locator('[data-mg-form]')).toHaveCount(0, { timeout: 15000 });
  await expect(page.locator('[role="status"]')).toContainText('已儲存', { timeout: 15000 });
  // Let the list refresh finish so its response cannot re-issue the old session cookie after logout.
  await page.waitForLoadState('networkidle');

  await logout(page);
  await login(page, 'gp08target');

  const targetResponse = await page.request.get(`${baseURL}/api/auth/profile`);
  expect(targetResponse.status()).toBe(200);
  const target = await targetResponse.json();
  expect(target.user.role).toBe('clinical_teacher');
  expect(target.user.roles).toContain('clinical_teacher');
  expect(target.user.preferredGroup).toBe('grpBio');

  // 2026-12 redesign: teacher tools come from the floating button; no 系統管理 for a clinical teacher.
  await expect(page.locator('#ui-fab')).toBeVisible({ timeout: 15000 });
  await page.locator('#ui-fab').getByRole('button', { name: /教師工具/ }).click();
  await expect(page.locator('#ui-fab-pop').getByRole('link', { name: /管理本組課程與教材/ })).toBeVisible();
  await expect(page.locator('#ui-fab-pop').getByRole('link', { name: /系統管理/ })).toHaveCount(0);

  const forbidden = await page.evaluate(async () => {
    const response = await fetch('/api/users', {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        username: 'gp08forbidden',
        password: 'not-used',
        name: 'Should Not Exist',
        empId: 'NOPE',
        role: 'system_admin',
      }),
    });
    return { status: response.status, body: await response.json().catch(() => ({})) };
  });
  expect(forbidden.status).toBe(403);
  expect(forbidden.body.error).toContain('權限不足');
});
