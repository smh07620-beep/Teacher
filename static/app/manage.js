/* 系統管理（2026-12 改版）——這一頁的唯一擁有者。
 * 網址：/manage?tab=people|plans|status
 * 人員：四欄清單（姓名＋工號、組別、角色、PGY 可直接勾）、篩選、點列開右側編輯、新增、停用／刪除。
 * 訓練計畫：在 /plans（同一套年度版本）。
 * 系統狀態：一句話總結＋卡片、寄測試信。
 * 帳號寫入走 /api/users（受敏感操作驗證保護；sensitive-elevation-69.js 會在需要時詢問驗證碼）。
 */
(function () {
  'use strict';

  const main = document.getElementById('main');
  const esc = value => String(value == null ? '' : value).replace(/[&<>"']/g, ch => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[ch]));
  // 可複選：同一人可同時是臨床教師與學員（雙重身分）。系統管理者與教學管理者分開，不互相帶出。
  const ROLES = [
    ['student', '學員'],
    ['clinical_teacher', '臨床教師'],
    ['group_leader', '組長'],
    ['education_admin', '管理者'],
    ['system_admin', '系統管理者'],
    ['auditor', '稽核（唯讀）'],
  ];
  const SENIORITY = ['system_admin', 'education_admin', 'group_leader', 'clinical_teacher', 'auditor', 'student'];
  const STATE_CLASS = {ok: 'ui-status-done', warn: 'ui-status-wait', bad: 'ui-status-late'};
  const params = new URLSearchParams(location.search);
  const state = {permissions: new Set(), tab: params.get('tab') || 'people', people: [], groups: [], me: '', filter: 'all', query: '', editing: null, records: null, status: null, message: ''};

  const rolesOf = person => [...new Set((person.roles && person.roles.length ? person.roles : [person.role || 'student']))];
  const roleKey = person => {
    const roles = rolesOf(person);
    if (roles.includes('education_admin') || roles.includes('system_admin')) return 'admin';
    for (const key of ['group_leader', 'clinical_teacher', 'auditor']) if (roles.includes(key)) return key;
    return 'student';
  };
  const roleLabel = person => rolesOf(person).map(r => (ROLES.find(x => x[0] === r) || [r, r])[1]).join('、');
  const groupLabel = id => (state.groups.find(g => g.id === id) || {label: id || '—'}).label;

  async function api(url, options = {}) {
    const init = {credentials: 'same-origin', ...options};
    if (init.body && typeof init.body !== 'string' && !(init.body instanceof FormData)) { init.body = JSON.stringify(init.body); init.headers = {'Content-Type': 'application/json'}; }
    const response = await fetch(url, init);
    if (response.status === 401) { location.href = '/login?next=%2Fmanage'; return null; }
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || '操作失敗，請再試一次');
    return data;
  }

  // ---------- 人員 ----------
  function visiblePeople() {
    const q = state.query.trim().toLowerCase();
    return state.people.filter(p => {
      if (state.filter === 'pgy' && !p.pgyLearner) return false;
      if (state.filter === 'teachers' && !['clinical_teacher', 'group_leader'].includes(roleKey(p))) return false;
      if (state.filter === 'inactive' && p.active !== false) return false;
      if (state.filter !== 'inactive' && p.active === false) return false;
      if (state.filter.startsWith('g:') && p.preferredGroup !== state.filter.slice(2)) return false;
      return !q || `${p.name} ${p.empId} ${p.username}`.toLowerCase().includes(q);
    });
  }

  function editor() {
    const p = state.editing;
    if (!p) return '';
    const isNew = !p.username;
    const records = state.records;
    const mine = rolesOf(p);
    const roleOptions = ROLES.map(([key, label]) => `<label class="ui-small"><input type="checkbox" name="roles" value="${key}" ${mine.includes(key) ? 'checked' : ''}> ${label}</label>`).join(' ');
    const groupOptions = state.groups.map(g => `<option value="${esc(g.id)}" ${p.preferredGroup === g.id ? 'selected' : ''}>${esc(g.label)}</option>`).join('');
    let removal = '';
    if (!isNew && p.username !== state.me) {
      const toggle = `<button class="ui-btn" type="button" data-mg-active="${p.active === false ? '1' : '0'}">${p.active === false ? '恢復帳號' : '停用帳號'}</button>`;
      const del = records && !records.hasRecords ? '<button class="ui-btn" type="button" data-mg-delete>刪除帳號</button>' : '';
      const note = records ? (records.hasRecords ? `<p class="ui-small ui-muted">已有紀錄（${Object.entries(records.counts).map(([k, n]) => `${esc(k)} ${n}`).join('、')}），只能停用；停用後紀錄保留、可恢復、仍可輸出。</p>` : '<p class="ui-small ui-muted">這個帳號沒有任何紀錄，可以刪除。</p>') : '';
      removal = `<div class="pr-tools">${toggle}${del}</div>${note}`;
    }
    return `<form class="ui-card ui-stack mg-editor" data-mg-form>
        <h2>${isNew ? '新增人員' : `編輯：${esc(p.name)}`}</h2>
        <label class="ev-field">姓名<input name="name" required value="${esc(p.name || '')}"></label>
        <label class="ev-field">工號${isNew ? '（帳號預設用工號）' : ''}<input name="empId" required value="${esc(p.empId || '')}"></label>
        <label class="ev-field">組別<select name="preferredGroup">${groupOptions}</select></label>
        <fieldset class="ev-row"><legend>角色（可複選，例如臨床教師同時是學員）</legend><div class="pr-tools">${roleOptions}</div></fieldset>
        <label class="ui-small"><input type="checkbox" name="pgyLearner" ${p.pgyLearner ? 'checked' : ''}> PGY 學員</label>
        ${isNew ? '<p class="ui-small ui-muted">預設密碼為工號；首次登入只會提示「建議修改預設密碼」，不強制。</p>' : `<label class="ev-field">重設密碼（不改請留空）<input name="password" type="password" autocomplete="new-password"></label>`}
        <div class="pr-tools"><button class="ui-btn ui-btn-primary" type="submit">儲存</button><button class="ui-btn" type="button" data-mg-close>取消</button></div>
        ${removal}
      </form>`;
  }

  function peopleView() {
    const filters = [['all', '全部'], ['pgy', 'PGY'], ['teachers', '教師／組長'], ...state.groups.map(g => [`g:${g.id}`, g.label]), ['inactive', '已停用']];
    const rows = visiblePeople().map(p => `<tr data-mg-row="${esc(p.username)}">
        <th scope="row"><button type="button" class="pr-name" data-mg-edit="${esc(p.username)}">${esc(p.name)}</button><span class="ui-small ui-muted">${esc(p.empId)}</span></th>
        <td>${esc(groupLabel(p.preferredGroup))}</td><td>${esc(roleLabel(p))}${p.active === false ? ' <span class="ui-status ui-status-new">已停用</span>' : ''}</td>
        <td><input type="checkbox" data-mg-pgy="${esc(p.username)}" ${p.pgyLearner ? 'checked' : ''} aria-label="${esc(p.name)} 是 PGY 學員"></td></tr>`).join('');
    return `<section class="ui-card ui-stack">
        <div class="pr-tools">
          <label class="ui-small">篩選 <select data-mg-filter>${filters.map(([k, l]) => `<option value="${esc(k)}" ${state.filter === k ? 'selected' : ''}>${esc(l)}</option>`).join('')}</select></label>
          <label class="ui-small">搜尋 <input data-mg-query value="${esc(state.query)}" placeholder="姓名或工號"></label>
          <button class="ui-btn ui-btn-primary" type="button" data-mg-new>新增人員</button>
        </div></section>
      <div class="mg-layout">
        <div class="pr-scroll"><table class="pr-table"><thead><tr><th>姓名＋工號</th><th>組別</th><th>角色</th><th>PGY</th></tr></thead><tbody>${rows || '<tr><td colspan="4">沒有符合的人員</td></tr>'}</tbody></table></div>
        ${editor()}
      </div>`;
  }

  // ---------- 系統狀態 ----------
  function statusView() {
    const s = state.status;
    if (!s) return '<div class="ui-card"><div class="ui-skel"></div></div>';
    const cards = s.lights.map(light => `<div class="ui-card ui-stack"><b>${esc(light.label)} <span class="ui-status ${STATE_CLASS[light.state] || ''}">${light.state === 'ok' ? '正常' : light.state === 'warn' ? '留意' : '異常'}</span></b><p class="ui-small">${esc(light.detail)}</p>
        ${light.key === 'email' ? '<button class="ui-btn" type="button" data-mg-test-email>寄測試信給我</button>' : ''}</div>`).join('');
    return `<section class="ui-card"><h2><span class="ui-status ${STATE_CLASS[s.overall]}">${s.overall === 'ok' ? '正常' : s.overall === 'warn' ? '留意' : '異常'}</span> ${esc(s.summary)}</h2>
        <p class="ui-small ui-muted">檢查時間：${esc(new Date(s.checkedAt).toLocaleString('zh-TW'))}</p></section>
      <div class="mg-cards">${cards}</div>
      <section class="ui-card ui-stack"><h2>上線完整檢查</h2>
        <p class="ui-small ui-muted">部署後檢查資料庫、備份、還原演練、資料一致性等是否都通過（約 10～30 秒）。</p>
        <button class="ui-btn" type="button" data-mg-readiness>執行上線檢查</button>${readinessView()}</section>`;
  }

  // 依權限顯示分頁：人員（帳號管理）、訓練計畫（教學管理）、系統狀態（系統管理）、
  // 備份還原（教學／系統管理）、稽核紀錄（可看稽核者，含唯讀稽核）。伺服器端仍各自檢查。
  const TAB_RULES = [
    ['people', '人員', ['user.manage']],
    ['plans', '訓練計畫', ['education.cross_group.manage']],
    ['status', '系統狀態', ['system.manage']],
    ['backup', '備份還原', ['system.manage', 'education.cross_group.manage']],
    ['audit', '稽核紀錄', ['audit.view']],
  ];
  const can = needed => needed.some(p => state.permissions.has(p));
  const allowedTabs = () => TAB_RULES.filter(([, , needed]) => can(needed)).map(([key, label]) => [key, label]);

  function readinessView() {
    const r = state.readiness;
    if (!r) return '';
    if (r.error) return `<p class="ui-small">${esc(r.error)}</p>`;
    const rows = (r.checks || []).map(c => `<li>${c.ok ? '✅' : (c.required ? '❌' : '⚠️')} ${esc(c.label)}${c.detail ? `：<span class="ui-muted">${esc(c.detail)}</span>` : ''}</li>`).join('');
    return `<p><span class="ui-status ${r.ready ? 'ui-status-done' : 'ui-status-late'}">${r.ready ? '可正式使用（PRODUCTION READY）' : '有項目未通過（BLOCKED）'}</span></p><ul class="ui-small">${rows}</ul>`;
  }

  // ---------- 備份還原 ----------
  function backupView() {
    return `<section class="ui-card ui-stack"><h2>下載完整備份</h2>
        <p class="ui-small">把資料庫內容打包成 ZIP 下載保存。每天另有 MEGA 自動備份（見「系統狀態」）。</p>
        <a class="ui-btn ui-btn-primary" href="/api/maintenance/backup" data-mg-backup>下載備份 ZIP</a></section>
      <form class="ui-card ui-stack" data-mg-restore>
        <h2>從備份還原</h2>
        <p class="ui-small">還原只會補回缺少的資料，不會清空或覆蓋現有資料。建議先按「先演練」看會補回哪些。</p>
        <label class="ev-field">備份 ZIP<input name="file" type="file" accept=".zip,.json,.gz" required></label>
        <div class="pr-tools"><button class="ui-btn" type="submit" data-mode="rehearsal">先演練（不會寫入）</button><button class="ui-btn ui-btn-primary" type="submit" data-mode="restore">正式還原</button></div>
        <pre class="ui-small mg-report" data-mg-report hidden></pre>
      </form>`;
  }

  // ---------- 稽核紀錄 ----------
  function auditView() {
    if (!state.audit) return '<div class="ui-card"><div class="ui-skel"></div></div>';
    const rows = state.audit.map(e => `<tr><td>${esc(new Date(e.createdAt).toLocaleString('zh-TW'))}</td><td>${esc(e.action)}</td><td>${esc(e.actorUsername)}</td><td>${esc(e.group || '—')}</td><td>${esc([e.targetType, e.targetId].filter(Boolean).join(' · '))}</td></tr>`).join('');
    return `<section class="ui-card ui-stack"><h2>最近 300 筆稽核紀錄</h2><p class="ui-small ui-muted">帳號異動、評核、還原等敏感操作都會留下紀錄，只能看、不能改。</p></section>
      <div class="pr-scroll"><table class="pr-table"><thead><tr><th>時間</th><th>動作</th><th>操作者</th><th>組別</th><th>對象</th></tr></thead><tbody>${rows || '<tr><td colspan="5">沒有紀錄</td></tr>'}</tbody></table></div>`;
  }

  async function loadAudit() {
    try { const data = await api('/api/audit/events?limit=300'); state.audit = (data && data.items) || []; render(); }
    catch (error) { state.message = error.message; state.audit = []; render(); }
  }

  function render() {
    const tabs = allowedTabs()
      .map(([key, label]) => key === 'plans' ? `<a class="ui-btn" href="/plans">${label}</a>` : `<button class="ui-btn${state.tab === key ? ' ui-btn-primary' : ''}" type="button" data-mg-tab="${key}" aria-pressed="${state.tab === key}">${label}</button>`).join('');
    main.innerHTML = `<div class="ui-stack">
        <section class="ui-card ui-stack"><h1>系統管理</h1><div class="pr-tools" role="tablist">${tabs}</div>${state.message ? `<p class="ui-small" role="status">${esc(state.message)}</p>` : ''}</section>
        ${state.tab === 'status' ? statusView() : state.tab === 'backup' ? backupView() : state.tab === 'audit' ? auditView() : peopleView()}
      </div>`;
    if (window.UiShell) window.UiShell.setPlace({crumbs: [['首頁', '/'], ['系統管理']]});
  }

  async function loadPeople(message) {
    try {
      const data = await api('/api/admin/people');
      if (!data) return;
      state.people = data.people;
      state.groups = data.groups;
      state.me = data.me;
      state.message = message || '';
      render();
    } catch (error) {
      main.innerHTML = `<div class="ui-card ui-empty"><h2>${esc(error.message)}</h2><a class="ui-btn" href="/">回首頁</a></div>`;
    }
  }

  async function loadStatus() {
    try { state.status = await api('/api/admin/console/status'); render(); }
    catch (error) { state.message = error.message; render(); }
  }

  async function openEditor(username) {
    // 先查好有沒有紀錄再畫編輯框，避免畫兩次把已輸入的內容洗掉。
    state.records = null;
    try { state.records = await api(`/api/users/${encodeURIComponent(username)}/records-summary`); } catch (_error) { /* 沒有紀錄資訊時只顯示停用 */ }
    state.editing = state.people.find(p => p.username === username) || null;
    render();
  }

  async function save(form) {
    const p = state.editing;
    const picked = [...form.querySelectorAll('input[name="roles"]:checked')].map(input => input.value);
    if (!picked.length) throw new Error('請至少勾選一個角色。');
    const roles = SENIORITY.filter(role => picked.includes(role));
    const body = {name: form.elements.name.value.trim(), empId: form.elements.empId.value.trim(), preferredGroup: form.elements.preferredGroup.value, role: roles[0], roles};
    let username = p.username;
    if (!username) {
      username = body.empId.toLowerCase();
      const created = await api('/api/users', {method: 'POST', body: {...body, username, password: body.empId}});
      if (!created) return;
    } else {
      if (form.elements.password && form.elements.password.value) body.password = form.elements.password.value;
      await api(`/api/users/${encodeURIComponent(username)}`, {method: 'PATCH', body});
    }
    const pgy = form.elements.pgyLearner.checked;
    if (Boolean(p.pgyLearner) !== pgy) await api(`/api/users/${encodeURIComponent(username)}/training-audience`, {method: 'PATCH', body: {pgyLearner: pgy}});
    state.editing = null;
    loadPeople(`已儲存 ${body.name}。`);
  }

  main.addEventListener('submit', async event => {
    const form = event.target.closest('[data-mg-form]');
    if (!form) return;
    event.preventDefault();
    const button = form.querySelector('button[type="submit"]');
    button.disabled = true;
    try { await save(form); } catch (error) { button.disabled = false; window.alert(error.message); }
  });

  main.addEventListener('input', event => {
    if (event.target.matches('[data-mg-query]')) {
      state.query = event.target.value;
      const position = event.target.selectionStart;
      render();
      const input = main.querySelector('[data-mg-query]');
      input.focus();
      input.setSelectionRange(position, position);
    }
  });

  main.addEventListener('change', async event => {
    if (event.target.matches('[data-mg-filter]')) { state.filter = event.target.value; render(); return; }
    const pgy = event.target.dataset.mgPgy;
    if (!pgy) return;
    try {
      await api(`/api/users/${encodeURIComponent(pgy)}/training-audience`, {method: 'PATCH', body: {pgyLearner: event.target.checked}});
      const person = state.people.find(p => p.username === pgy);
      if (person) person.pgyLearner = event.target.checked;
      state.message = '已儲存。';
    } catch (error) { event.target.checked = !event.target.checked; window.alert(error.message); }
  });

  main.addEventListener('click', async event => {
    const tab = event.target.closest('[data-mg-tab]');
    if (tab) {
      state.tab = tab.dataset.mgTab;
      state.message = '';
      history.replaceState(null, '', `/manage?tab=${state.tab}`);
      if (state.tab === 'status') loadStatus(); else if (state.tab === 'audit') loadAudit(); else if (state.tab === 'people' && !state.people.length) loadPeople(); else render();
      return;
    }
    const edit = event.target.closest('[data-mg-edit]');
    if (edit) { openEditor(edit.dataset.mgEdit); return; }
    if (event.target.closest('[data-mg-new]')) { state.editing = {pgyLearner: false, preferredGroup: (state.groups[0] || {}).id, roles: ['student']}; state.records = null; render(); return; }
    if (event.target.closest('[data-mg-close]')) { state.editing = null; render(); return; }
    const active = event.target.closest('[data-mg-active]');
    if (active) {
      const person = state.editing;
      try { await api(`/api/users/${encodeURIComponent(person.username)}`, {method: 'PATCH', body: {active: active.dataset.mgActive === '1'}}); state.editing = null; loadPeople(active.dataset.mgActive === '1' ? '已恢復帳號。' : '已停用帳號，紀錄都保留。'); }
      catch (error) { window.alert(error.message); }
      return;
    }
    if (event.target.closest('[data-mg-delete]')) {
      const person = state.editing;
      if (!window.confirm(`確定刪除 ${person.name}（${person.empId}）？這個帳號沒有任何紀錄。`)) return;
      try { await api(`/api/users/${encodeURIComponent(person.username)}`, {method: 'DELETE'}); state.editing = null; loadPeople('已刪除。'); }
      catch (error) { window.alert(error.message); }
      return;
    }
    const readiness = event.target.closest('[data-mg-readiness]');
    if (readiness) {
      readiness.disabled = true;
      readiness.textContent = '檢查中…';
      try { state.readiness = await api('/api/production-readiness'); } catch (error) { state.readiness = {error: error.message}; }
      render();
      return;
    }
    const backup = event.target.closest('[data-mg-backup]');
    if (backup) {
      // 下載是一般網頁跳轉，先做敏感操作驗證，伺服器端仍會再檢查。
      event.preventDefault();
      if (typeof window.ensureSensitiveElevation69 === 'function' && !(await window.ensureSensitiveElevation69())) return;
      window.location.href = '/api/maintenance/backup';
      return;
    }
    const mail = event.target.closest('[data-mg-test-email]');
    if (mail) {
      mail.disabled = true;
      try { const result = await api('/api/admin/console/test-email', {method: 'POST'}); state.message = `測試信已寄到 ${result.to}，請到信箱確認。`; }
      catch (error) { state.message = error.message; }
      render();
    }
  });

  main.addEventListener('submit', async event => {
    const form = event.target.closest('[data-mg-restore]');
    if (!form) return;
    event.preventDefault();
    const mode = (event.submitter && event.submitter.dataset.mode) || 'rehearsal';
    if (mode === 'restore' && !window.confirm('正式還原只會補回缺少的資料，不會清空現有資料。確定繼續？')) return;
    const data = new FormData();
    data.append('file', form.elements.file.files[0]);
    data.append('confirm', mode === 'restore' ? 'RESTORE' : 'REHEARSE');
    const report = form.querySelector('[data-mg-report]');
    report.hidden = false;
    report.textContent = mode === 'restore' ? '還原中…' : '演練中…';
    try {
      const result = await api(mode === 'restore' ? '/api/maintenance/restore' : '/api/maintenance/restore/rehearsal', {method: 'POST', body: data});
      const counts = mode === 'restore' ? result.restored : (result.report && result.report.totals);
      report.textContent = `${mode === 'restore' ? '還原完成' : '演練結果（尚未寫入）'}：\n` + Object.entries(counts || {}).map(([k, v]) => `${k}：${typeof v === 'object' ? JSON.stringify(v) : v}`).join('\n');
      const failed = Object.entries((mode === 'restore' && result.failedRows) || {});
      if (failed.length) report.textContent += '\n\n注意，有資料沒有還原成功：\n' + failed.map(([k, v]) => `${k}：${v} 筆`).join('\n');
    } catch (error) { report.textContent = error.message; }
  });

  (async function start() {
    try {
      const profile = await api('/api/auth/profile');
      if (!profile) return;
      state.permissions = new Set((profile.user && profile.user.permissions) || []);
    } catch (_error) { state.permissions = new Set(); }
    const tabs = allowedTabs().filter(([key]) => key !== 'plans').map(([key]) => key);
    if (!tabs.length) { main.innerHTML = '<div class="ui-card ui-empty"><h2>權限不足：此頁限管理者與稽核人員。</h2><a class="ui-btn" href="/">回首頁</a></div>'; return; }
    if (!tabs.includes(state.tab)) state.tab = tabs[0];
    if (state.tab === 'people') loadPeople(); else render();
    if (state.tab === 'status') loadStatus();
    if (state.tab === 'audit') loadAudit();
  })();
})();
