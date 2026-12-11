/* 帳號設定（2026-12 改版）——這一頁的唯一擁有者。
 * 網址：/account.html（名字選單 → 帳號設定）。
 * 自己可改：顯示名稱、職稱、Email、Email 通知、密碼、簽名（教師）。
 * 只能管理者改（灰色）：工號、組別、角色、PGY 分類。
 */
(function () {
  'use strict';

  const main = document.getElementById('main');
  const esc = value => String(value == null ? '' : value).replace(/[&<>"']/g, ch => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[ch]));
  const ROLE_LABEL = {student: '學員', clinical_teacher: '臨床教師', group_leader: '組長', education_admin: '管理者', system_admin: '管理者', auditor: '稽核（唯讀）'};
  const TEACHER_ROLES = ['clinical_teacher', 'group_leader'];
  const state = {user: null, signature: '', drawing: false, dirty: false};

  async function api(url, options = {}) {
    const init = {credentials: 'same-origin', ...options};
    if (init.body && typeof init.body !== 'string') { init.body = JSON.stringify(init.body); init.headers = {'Content-Type': 'application/json'}; }
    const response = await fetch(url, init);
    if (response.status === 401) { location.href = '/login?next=%2Faccount.html'; return null; }
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || '儲存失敗，請再試一次');
    return data;
  }

  function render() {
    const u = state.user;
    const roles = [...new Set((u.roles || [u.role]).map(r => ROLE_LABEL[r] || r))].join('、');
    const isTeacher = (u.roles || []).some(r => TEACHER_ROLES.includes(r));
    main.innerHTML = `<div class="ui-stack">
      <section class="ui-card"><h1>帳號設定</h1><p class="ui-sub">${esc(u.name)}・${esc(u.empId)}</p></section>
      <form class="ui-card ui-stack" data-ac-profile>
        <h2>個人資料</h2>
        <label class="ev-field">顯示名稱<input name="name" required maxlength="100" value="${esc(u.name)}"></label>
        <label class="ev-field">職稱<input name="title" maxlength="100" value="${esc(u.professionalTitle || '')}"></label>
        <label class="ev-field">Email（選填，用於忘記密碼與提醒）<input name="email" type="email" value="${esc(u.email || '')}"></label>
        <label class="ui-small"><input type="checkbox" name="notify" ${u.emailNotifications !== false ? 'checked' : ''}> 寄 Email 提醒我（課程／考試到期${isTeacher ? '、評核待簽' : ''}）</label>
        <button class="ui-btn ui-btn-primary" type="submit">儲存</button><p class="ui-small" role="status" data-ac-status="profile"></p>
      </form>
      <section class="ui-card ui-stack ac-locked">
        <h2>由管理者維護</h2>
        <p class="ui-small">工號：${esc(u.empId)}</p><p class="ui-small">組別：${esc(u.preferredGroupLabel || u.preferredGroup || '—')}</p>
        <p class="ui-small">角色：${esc(roles)}</p><p class="ui-small">PGY 學員：${u.pgyLearner ? '是' : '否'}</p>
        <p class="ui-small ui-muted">如需更改請洽管理者。</p>
      </section>
      ${isTeacher ? `<section class="ui-card ui-stack"><h2>我的簽名</h2>
        <p class="ui-small ui-muted">簽一次就會保存，輸出評核表時自動套用。用手指或滑鼠在框內簽名。</p>
        <canvas class="ac-sign" width="600" height="200" data-ac-canvas aria-label="簽名板"></canvas>
        <div class="pr-tools"><button class="ui-btn ui-btn-primary" type="button" data-ac-sign-save>儲存簽名</button><button class="ui-btn" type="button" data-ac-sign-clear>清除重簽</button></div>
        <p class="ui-small" role="status" data-ac-status="sign"></p></section>` : ''}
      <form class="ui-card ui-stack" data-ac-password>
        <h2>修改密碼</h2>
        <label class="ev-field">目前密碼<input name="current" type="password" required autocomplete="current-password"></label>
        <label class="ev-field">新密碼（至少 8 碼）<input name="next" type="password" required minlength="8" autocomplete="new-password"></label>
        <button class="ui-btn" type="submit">更新密碼</button><p class="ui-small" role="status" data-ac-status="password"></p>
      </form></div>`;
    if (window.UiShell) window.UiShell.setPlace({crumbs: [['首頁', '/'], ['帳號設定']]});
    if (isTeacher) paintSignature();
  }

  const status = (key, text) => { const el = main.querySelector(`[data-ac-status="${key}"]`); if (el) el.textContent = text; };

  function canvas() { return main.querySelector('[data-ac-canvas]'); }

  function paintSignature() {
    const c = canvas();
    const ctx = c.getContext('2d');
    ctx.fillStyle = '#fff';
    ctx.fillRect(0, 0, c.width, c.height);
    if (!state.signature) return;
    const image = new Image();
    image.onload = () => ctx.drawImage(image, 0, 0, c.width, c.height);
    image.src = state.signature;
  }

  function point(event) {
    const c = canvas();
    const box = c.getBoundingClientRect();
    return [(event.clientX - box.left) * c.width / box.width, (event.clientY - box.top) * c.height / box.height];
  }

  main.addEventListener('pointerdown', event => {
    if (!event.target.matches('[data-ac-canvas]')) return;
    event.target.setPointerCapture(event.pointerId);
    const ctx = event.target.getContext('2d');
    ctx.lineWidth = 3; ctx.lineCap = 'round'; ctx.strokeStyle = '#111';
    ctx.beginPath(); ctx.moveTo(...point(event));
    state.drawing = true; state.dirty = true;
  });
  main.addEventListener('pointermove', event => {
    if (!state.drawing || !event.target.matches('[data-ac-canvas]')) return;
    const ctx = event.target.getContext('2d');
    ctx.lineTo(...point(event)); ctx.stroke();
  });
  main.addEventListener('pointerup', () => { state.drawing = false; });

  main.addEventListener('click', async event => {
    if (event.target.closest('[data-ac-sign-clear]')) {
      state.signature = ''; state.dirty = false; paintSignature();
      try { await api('/api/account/signature', {method: 'DELETE'}); status('sign', '已清除，請重新簽名後儲存。'); } catch (error) { status('sign', error.message); }
      return;
    }
    if (event.target.closest('[data-ac-sign-save]')) {
      if (!state.dirty && !state.signature) { status('sign', '請先在框內簽名。'); return; }
      const image = canvas().toDataURL('image/png');
      try { await api('/api/account/signature', {method: 'PUT', body: {image}}); state.signature = image; state.dirty = false; status('sign', '已儲存簽名。'); }
      catch (error) { status('sign', error.message); }
    }
  });

  main.addEventListener('submit', async event => {
    const profile = event.target.closest('[data-ac-profile]');
    const password = event.target.closest('[data-ac-password]');
    if (!profile && !password) return;
    event.preventDefault();
    if (profile) {
      const f = profile.elements;
      try {
        await api('/api/account/profile', {method: 'PATCH', body: {name: f.name.value, professionalTitle: f.title.value, email: f.email.value, emailNotifications: f.notify.checked}});
        status('profile', '已儲存。');
      } catch (error) { status('profile', error.message); }
      return;
    }
    const f = password.elements;
    try {
      await api('/api/account/change-password', {method: 'POST', body: {currentPassword: f.current.value, newPassword: f.next.value}});
      location.href = '/login';
    } catch (error) { status('password', error.message); }
  });

  (async function load() {
    try {
      const data = await api('/api/account/profile');
      if (!data) return;
      state.user = data.user;
      if ((state.user.roles || []).some(r => TEACHER_ROLES.includes(r))) {
        const sign = await api('/api/account/signature').catch(() => null);
        state.signature = (sign && sign.image) || '';
      }
      render();
    } catch (error) {
      main.innerHTML = `<div class="ui-card ui-empty"><h2>${esc(error.message)}</h2></div>`;
    }
  })();
})();
