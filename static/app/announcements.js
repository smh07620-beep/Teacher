/* 公告（2026-12 改版）——這一頁的唯一擁有者。
 * 網址：/announcements（教師工具 →「公告」）。
 * 臨床教師／組長：發本組的教學公告；系統管理者另可發全站系統公告。
 * 權限與組別範圍由伺服器檢查（/api/announcements*）。
 */
(function () {
  'use strict';

  const main = document.getElementById('main');
  const esc = value => String(value == null ? '' : value).replace(/[&<>"']/g, ch => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[ch]));
  const state = {items: [], user: null, editing: null, message: ''};
  const canSystem = () => {
    const p = (state.user && state.user.permissions) || [];
    return p.includes('system.manage');
  };

  async function api(url, options = {}) {
    const init = {credentials: 'same-origin', ...options};
    if (init.body && typeof init.body !== 'string') { init.body = JSON.stringify(init.body); init.headers = {'Content-Type': 'application/json'}; }
    const response = await fetch(url, init);
    if (response.status === 401) { location.href = '/login?next=%2Fannouncements'; return null; }
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || '操作失敗，請再試一次');
    return data;
  }

  function editor() {
    const a = state.editing;
    if (!a) return '';
    const kind = a.kind || (canSystem() ? 'system' : 'teaching');
    return `<form class="ui-card ui-stack" data-an-form>
        <h2>${a.id ? '編輯公告' : '新增公告'}</h2>
        ${canSystem() ? `<label class="ev-field">類型<select name="kind"><option value="teaching" ${kind === 'teaching' ? 'selected' : ''}>教學公告（本組）</option><option value="system" ${kind === 'system' ? 'selected' : ''}>系統公告（全站）</option></select></label>` : '<input type="hidden" name="kind" value="teaching">'}
        <label class="ev-field">標題<input name="title" required maxlength="200" value="${esc(a.title || '')}"></label>
        <label class="ev-field">內容<textarea name="body" rows="5" maxlength="4000">${esc(a.body || '')}</textarea></label>
        <label class="ev-field">結束日期（選填，到期自動下架）<input name="endsAt" type="date" value="${esc((a.endsAt || '').slice(0, 10))}"></label>
        <label class="ui-small"><input type="checkbox" name="pinned" ${a.pinned ? 'checked' : ''}> 置頂</label>
        <label class="ui-small"><input type="checkbox" name="active" ${a.active !== false ? 'checked' : ''}> 顯示中</label>
        <div class="pr-tools"><button class="ui-btn ui-btn-primary" type="submit">儲存</button><button class="ui-btn" type="button" data-an-close>取消</button>
        ${a.id ? '<button class="ui-btn" type="button" data-an-delete>刪除</button>' : ''}</div>
      </form>`;
  }

  function render() {
    const rows = state.items.map(item => `<li class="cs-step" data-state="${item.active ? 'open' : 'done'}"><div class="cs-body">
        <b>${item.pinned ? '📌 ' : ''}${esc(item.title)}</b>
        <span class="ui-small ui-muted">${item.kind === 'system' ? '系統公告' : '教學公告'}${item.group ? `・${esc(item.group)}` : ''}・${esc((item.publishedAt || item.createdAt || '').slice(0, 10))}${item.active ? '' : '・已下架'}</span>
        <span class="ui-small">${esc(item.body).slice(0, 120)}</span></div>
        <button class="ui-btn" type="button" data-an-edit="${esc(item.id)}">編輯</button></li>`).join('');
    main.innerHTML = `<div class="ui-stack">
        <section class="ui-card ui-stack"><h1>公告</h1><p class="ui-sub">教學公告只給本組看；系統公告全站都看得到。</p>
          <div class="pr-tools"><button class="ui-btn ui-btn-primary" type="button" data-an-new>新增公告</button></div>
          ${state.message ? `<p class="ui-small" role="status">${esc(state.message)}</p>` : ''}</section>
        ${editor()}
        ${rows ? `<ol class="cs-steps">${rows}</ol>` : '<div class="ui-card ui-empty"><h2>還沒有公告</h2></div>'}
      </div>`;
    if (window.UiShell) window.UiShell.setPlace({crumbs: [['首頁', '/'], ['公告']]});
  }

  async function load(message) {
    try {
      const me = await api('/api/auth/profile');
      if (!me) return;
      state.user = me.user || {};
      const data = await api('/api/announcements/admin');
      state.items = Array.isArray(data) ? data : (data.items || []);
      state.message = message || '';
      state.editing = null;
      render();
    } catch (error) {
      main.innerHTML = `<div class="ui-card ui-empty"><h2>${esc(error.message)}</h2><a class="ui-btn" href="/">回首頁</a></div>`;
    }
  }

  main.addEventListener('click', async event => {
    if (event.target.closest('[data-an-new]')) { state.editing = {active: true}; render(); return; }
    if (event.target.closest('[data-an-close]')) { state.editing = null; render(); return; }
    const edit = event.target.closest('[data-an-edit]');
    if (edit) { state.editing = state.items.find(item => item.id === edit.dataset.anEdit) || null; render(); return; }
    if (event.target.closest('[data-an-delete]')) {
      if (!window.confirm('確定刪除這則公告？')) return;
      try { await api(`/api/announcements/${encodeURIComponent(state.editing.id)}`, {method: 'DELETE'}); load('已刪除。'); }
      catch (error) { window.alert(error.message); }
    }
  });

  main.addEventListener('submit', async event => {
    const form = event.target.closest('[data-an-form]');
    if (!form) return;
    event.preventDefault();
    const f = form.elements;
    const body = {kind: f.kind.value, title: f.title.value.trim(), body: f.body.value, pinned: f.pinned.checked, active: f.active.checked,
      endsAt: f.endsAt.value ? `${f.endsAt.value}T23:59:59` : '', scopeType: f.kind.value === 'system' ? 'all' : 'group'};
    const id = state.editing && state.editing.id;
    try {
      await api(id ? `/api/announcements/${encodeURIComponent(id)}` : '/api/announcements', {method: id ? 'PATCH' : 'POST', body});
      load('已儲存。');
    } catch (error) { window.alert(error.message); }
  });

  load();
})();
