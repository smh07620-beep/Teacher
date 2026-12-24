/* 訓練計畫（2026-12 改版）——這一頁的唯一擁有者。
 * 網址：/plans（系統管理 → 訓練計畫）。
 * 年度版本清單 → 上傳 .docx 計畫表 → 系統解析成要項表 → 直接點格修正
 * → 看與目前啟用版的差異 → 存草稿或確認啟用。舊版永久保留。
 */
(function () {
  'use strict';

  const main = document.getElementById('main');
  const esc = value => String(value == null ? '' : value).replace(/[&<>"']/g, ch => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[ch]));
  const STATUS = {draft: ['草稿', 'ui-status-wait'], active: ['啟用中', 'ui-status-done'], archived: ['已封存', 'ui-status-new']};
  const STEPS = [['discussion', '討論紀錄'], ['dops', 'DOPS'], ['mini_cex', 'mini-CEX'], ['ipe', '跨領域 IPE']];
  const state = {plans: [], plan: null, message: ''};

  async function api(url, options = {}) {
    const response = await fetch(url, {credentials: 'same-origin', ...options});
    if (response.status === 401) { location.href = '/login?next=%2Fplans'; return null; }
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || '操作失敗，請再試一次');
    return data;
  }

  function listView() {
    const rows = state.plans.map(plan => {
      const [label, cls] = STATUS[plan.status] || [plan.status, ''];
      return `<li class="cs-step"><div class="cs-body"><b>${esc(plan.year)} 年度・${esc(plan.title)}</b>
          <span class="ui-small ui-muted">${plan.stageCount} 個階段、${plan.itemCount} 個要項・${esc(plan.sourceName)}</span></div>
          <span class="ui-status ${cls}">${label}</span>
          <button class="ui-btn" type="button" data-pl-open="${esc(plan.id)}">${plan.status === 'draft' ? '檢查並啟用' : '查看'}</button></li>`;
    }).join('');
    return `<section class="ui-card ui-stack"><h2>上傳新年度計畫表</h2>
        <form class="pl-upload" data-pl-upload>
          <label class="ev-field">年度<input name="year" required inputmode="numeric" placeholder="例如 2027"></label>
          <label class="ev-field">計畫表（Word .docx）<input name="file" type="file" accept=".docx" required></label>
          <button class="ui-btn ui-btn-primary" type="submit">上傳並解析</button>
        </form>
        <p class="ui-small ui-muted">上傳後先存成草稿；檢查要項、看完與目前版本的差異後再按「確認啟用」。</p></section>
      ${state.plans.length ? `<ol class="cs-steps">${rows}</ol>` : '<div class="ui-card ui-empty"><h2>還沒有任何年度計畫</h2><p class="ui-sub">上傳今年的計畫表開始。</p></div>'}`;
  }

  function diffView(plan) {
    const d = plan.diff;
    if (!d.hasBase) return '<p class="ui-small ui-muted">目前沒有啟用中的版本，這會是第一個版本。</p>';
    if (!d.added.length && !d.removed.length && !d.changed.length) return `<p class="ui-small">與 ${esc(plan.baseYear)} 年度版本相同。</p>`;
    const list = (title, items, cls) => items.length ? `<p class="ui-small"><span class="ui-status ${cls}">${title} ${items.length}</span> ${items.map(esc).join('、')}</p>` : '';
    return `<div class="ui-stack"><b>與目前啟用的 ${esc(plan.baseYear)} 年度相比</b>
      ${list('新增', d.added, 'ui-status-doing')}${list('刪除', d.removed, 'ui-status-late')}
      ${list('內容有改', d.changed.map(c => c.key), 'ui-status-wait')}</div>`;
  }

  function stageView(stage, si, editable) {
    const rows = stage.items.map((item, ii) => `<tr>
        <td>${editable ? `<input data-pl-field="${si}|${ii}|name" value="${esc(item.name)}" aria-label="訓練要項">` : esc(item.name)}</td>
        <td>${editable ? `<input data-pl-field="${si}|${ii}|teacher" value="${esc(item.teacher)}" aria-label="負責教師">` : esc(item.teacher)}</td>
        <td>${STEPS.map(([id, label]) => editable
          ? `<label class="ui-small"><input type="checkbox" data-pl-step="${si}|${ii}|${id}" ${item.steps.includes(id) ? 'checked' : ''}> ${label}</label>`
          : (item.steps.includes(id) ? `<span class="ui-small">${label}</span> ` : '')).join(' ')}</td>
        <td class="ui-small ui-muted">${esc(item.record)}</td></tr>`).join('');
    return `<section class="ui-stack"><h3>${esc(stage.stage)}・${esc(stage.duration)}</h3>
      <p class="ui-small ui-muted">評量方式：${esc(stage.assessments.join('、') || '（計畫表未勾選）')}</p>
      <div class="pr-scroll"><table class="pr-table"><thead><tr><th>訓練要項</th><th>負責教師</th><th>考試後步驟</th><th>計畫表「教學與考核紀錄」</th></tr></thead><tbody>${rows}</tbody></table></div></section>`;
  }

  function planView() {
    const plan = state.plan;
    const editable = plan.status === 'draft';
    const [label, cls] = STATUS[plan.status] || [plan.status, ''];
    return `<section class="ui-card ui-stack"><button class="ui-btn" type="button" data-pl-back>← 回版本清單</button>
        <h2>${esc(plan.year)} 年度・${esc(plan.title)} <span class="ui-status ${cls}">${label}</span></h2>
        ${diffView(plan)}
        ${editable ? `<div class="pr-tools"><button class="ui-btn" type="button" data-pl-save>存草稿</button><button class="ui-btn ui-btn-primary" type="button" data-pl-activate>確認啟用</button></div>
          <p class="ui-small ui-muted">「考試後步驟」是系統從「教學與考核紀錄」自動判斷的，請確認。啟用後新建的 PGY 課程會依此帶入；已在訓練中的學員照原本的版本完成。</p>` : ''}
      </section>
      ${plan.content.stages.map((stage, si) => stageView(stage, si, editable)).join('')}`;
  }

  function render() {
    main.innerHTML = `<div class="ui-stack"><section class="ui-card"><h1>訓練計畫</h1><p class="ui-sub">${esc(state.message) || '每年上傳一次計畫表，系統解析後由你確認再啟用。'}</p></section>
      ${state.plan ? planView() : listView()}</div>`;
    if (window.UiShell) window.UiShell.setPlace({area: 'pgy', crumbs: [['首頁', '/'], ['系統管理'], ['訓練計畫']]});
  }

  async function loadList(message) {
    try {
      const data = await api('/api/training-plans');
      if (!data) return;
      state.plans = data.plans;
      state.plan = null;
      state.message = message || '';
      render();
    } catch (error) {
      main.innerHTML = `<div class="ui-card ui-empty"><h2>${esc(error.message)}</h2><a class="ui-btn" href="/">回首頁</a></div>`;
    }
  }

  async function openPlan(id, message) {
    try { state.plan = await api(`/api/training-plans/${encodeURIComponent(id)}`); state.message = message || ''; render(); }
    catch (error) { window.alert(error.message); }
  }

  main.addEventListener('submit', async event => {
    const form = event.target.closest('[data-pl-upload]');
    if (!form) return;
    event.preventDefault();
    const button = form.querySelector('button');
    button.disabled = true;
    try {
      const plan = await api('/api/training-plans', {method: 'POST', body: new FormData(form)});
      state.plan = plan;
      state.message = `已解析：${plan.stageCount} 個階段、${plan.itemCount} 個要項。請檢查後確認啟用。`;
      render();
    } catch (error) { button.disabled = false; window.alert(error.message); }
  });

  main.addEventListener('input', event => {
    const field = event.target.dataset.plField;
    if (!field || !state.plan) return;
    const [si, ii, key] = field.split('|');
    state.plan.content.stages[si].items[ii][key] = event.target.value;
  });

  main.addEventListener('change', event => {
    const step = event.target.dataset.plStep;
    if (!step || !state.plan) return;
    const [si, ii, id] = step.split('|');
    const item = state.plan.content.stages[si].items[ii];
    const set = new Set(item.steps);
    if (event.target.checked) set.add(id); else set.delete(id);
    item.steps = STEPS.map(s => s[0]).filter(s => set.has(s));
  });

  main.addEventListener('click', async event => {
    const open = event.target.closest('[data-pl-open]');
    if (open) { openPlan(open.dataset.plOpen); return; }
    if (event.target.closest('[data-pl-back]')) { loadList(); return; }
    const save = event.target.closest('[data-pl-save]');
    const activate = event.target.closest('[data-pl-activate]');
    if (!save && !activate) return;
    const plan = state.plan;
    try {
      state.plan = await api(`/api/training-plans/${encodeURIComponent(plan.id)}`, {method: 'PUT', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({content: plan.content})});
      if (activate) {
        if (!window.confirm(`確定啟用 ${plan.year} 年度計畫？目前啟用的版本會封存保留。`)) { render(); return; }
        await api(`/api/training-plans/${encodeURIComponent(plan.id)}/activate`, {method: 'POST'});
        loadList(`${plan.year} 年度計畫已啟用。`);
        return;
      }
      state.message = '已儲存草稿。';
      render();
    } catch (error) { window.alert(error.message); }
  });

  loadList();
})();
