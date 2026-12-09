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
  await page.goto(`${baseURL}/login`, { waitUntil: 'domcontentloaded' });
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
  await login(page, 'gp08admin', '/system?admin=1&workspace=people&persona=system');
  await page.waitForURL(url => url.searchParams.get('workspace') === 'people', { timeout: 15000, waitUntil: 'domcontentloaded' });
  const peopleRuntime = await page.evaluate(() => ({
    peoplePanel: document.getElementById('admin-section-people')?.outerHTML?.slice(0, 5000) || null,
    createPanel: document.getElementById('admin-user-create-panel')?.outerHTML || null,
    ensureType: typeof window.ensureAdminUserCreatePanel,
    renderType: typeof window.renderAdminPeople,
    adminPeopleScript: [...document.scripts].some(script => String(script.src || '').includes('/admin-people.js')),
  }));
  console.log('GP08_RUNTIME', JSON.stringify(peopleRuntime));
  await expect(page.locator('#admin-user-create-panel')).toBeAttached({ timeout: 15000 });

  const panel = page.locator('#admin-user-create-panel');
  await panel.evaluate(node => {
    if ('open' in node) node.open = true;
    node.classList.remove('hidden');
  });
  await page.locator('#admin-user-username').fill('gp08target');
  await page.locator('#admin-user-password').fill(fixturePassword);
  await page.locator('#admin-user-name').fill('GP08 臨床教師');
  await page.locator('#admin-user-empid').fill('GP0801');
  await page.locator('#admin-user-role').selectOption('clinical_teacher');
  await page.locator('#admin-user-area').selectOption('internal');
  await page.locator('#admin-user-group').selectOption('grpBio');

  await page.evaluate(async () => {
    if (typeof window.createAdminUserAccount !== 'function') {
      throw new Error('canonical account creation UI function is unavailable');
    }
    await window.createAdminUserAccount();
  });
  await expect(page.locator('#admin-user-status')).toContainText(/建立|新增|完成|成功/, { timeout: 15000 });
  await expect(page.locator('#admin-user-accounts-body')).toContainText('gp08target', { timeout: 15000 });

  await logout(page);
  await login(page, 'gp08target');

  const targetResponse = await page.request.get(`${baseURL}/api/auth/profile`);
  expect(targetResponse.status()).toBe(200);
  const target = await targetResponse.json();
  expect(target.user.role).toBe('clinical_teacher');
  expect(target.user.roles).toContain('clinical_teacher');
  expect(target.user.preferredArea).toBe('internal');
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
