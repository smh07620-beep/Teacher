/* 學員進度（2026-12 改版）——這一頁的唯一擁有者。
 * 網址：/progress?area=pgy&group=grpBio
 * 一張格狀大表：一列一位學員、一欄一門課；格子用全站狀態色。
 * 「只看有問題的」篩選；點格子看卡在哪一步；點姓名看個人訓練護照；
 * 「評鑑資料打包」選年度或起訖日，下載總表＋訓練計畫＋評核表；
 * 上方「下載這張表（Excel）」；Word 表單輸出先連到成績管理的既有輸出。
 */
(function () {
  'use strict';

  const main = document.getElementById('main');
  const esc = value => String(value == null ? '' : value).replace(/[&<>"']/g, ch => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[ch]));
  const params = new URLSearchParams(location.search);
  const state = {area: params.get('area') === 'internal' ? 'internal' : 'pgy', group: params.get('group') || 'grpBio', onlyProblems: false, data: null, detail: null, passport: null, pack: null};
  const STATUS_CLASS = {done: 'ui-status-done', doing: 'ui-status-doing', waiting: 'ui-status-wait', failed: 'ui-status-late', late: 'ui-status-late', new: 'ui-status-new'};
  const query = () => `area=${encodeURIComponent(state.area)}&group=${encodeURIComponent(state.group)}`;

  function cell(row, course) {
    const value = row.cells[course.id];
    if (!value) return '<td class="pr-na">—</td>';
    return `<td><button type="button" class="ui-status ${STATUS_CLASS[value.status] || ''}" data-pr-cell="${esc(row.username)}|${esc(course.id)}">${esc(value.label)}</button></td>`;
  }

  // 球在老師手上（討論紀錄／實作評核等評分或安排重評）時提醒老師，其他情況提醒學員。
  const toTeacher = value => value.stuckWaiting && ['discussion', 'dops', 'mini_cex', 'ipe'].includes(value.stuckKind);

  function detailPanel() {
    const d = state.detail;
    if (!d) return '';
    const row = state.data.rows.find(r => r.username === d.username);
    const course = state.data.courses.find(c => c.id === d.courseId);
    const value = row && row.cells[d.courseId];
    if (!value) return '';
    return `<section class="ui-card ui-stack" aria-live="polite">
        <h2>${esc(row.name)}・${esc(course.title)}</h2>
        <p>${esc(value.label)}・完成 ${value.doneCount}/${value.total} 步</p>
        ${value.status !== 'done' && value.stuckAt ? `<p class="ui-small">卡在：<b>${esc(value.stuckAt)}</b>${value.stuckDetail ? `（${esc(value.stuckDetail)}）` : ''}</p>` : ''}
        ${value.scores.length ? `<p class="ui-small">${value.scores.map(esc).join('・')}</p>` : ''}
        <div class="pr-tools">${value.stuckWaiting && toTeacher(value) ? '<a class="ui-btn" href="/evaluate">去評核簽章</a>' : ''}
        ${state.data.canRemind && value.status !== 'done' ? `<button class="ui-btn ui-btn-primary" type="button" data-pr-remind>${toTeacher(value) ? '提醒評核老師' : '提醒學員'}</button>` : ''}
        <span class="ui-small ui-muted" role="status">${esc(d.message || (value.remindedAt ? `上次提醒：${new Date(value.remindedAt).toLocaleDateString('zh-TW')}` : ''))}</span></div>
      </section>`;
  }

  function passportPanel() {
    const p = state.passport;
    if (!p) return '';
    const items = p.items.map(item => `<li class="cs-step" data-state="${item.done ? 'done' : 'open'}"><div class="cs-body"><b>${esc(item.title)}</b>
        <span class="ui-small ui-muted">${item.doneCount}/${item.total} 步</span>
        <span class="ui-small">${[...item.exam, ...item.evaluations].map(x => `${esc(x.title)}：${x.done ? `${esc(x.score)} 分` : '未完成'}`).join('・')}</span></div></li>`).join('');
    return `<section class="ui-card ui-stack"><h2>${esc(p.name)} 的訓練護照</h2><p class="ui-sub">完成 ${p.done} / ${p.total} 項</p><ol class="cs-steps">${items}</ol>
      <div class="pr-tools"><a class="ui-btn ui-btn-primary" href="/api/progress/learner-export.zip?username=${encodeURIComponent(p.username || '')}">一鍵匯出評核表（Word，含送簽清單）</a>
      <button class="ui-btn" type="button" data-pr-close>關閉</button></div></section>`;
  }

  // 評鑑資料打包：選年度會帶入整年；訓練年度跨年時可自己改日期。
  function packPanel() {
    const p = state.pack;
    if (!p) return '';
    const now = new Date().getFullYear();
    const years = [0, 1, 2, 3, 4].map(n => now - n);
    return `<form class="ui-card ui-stack" data-pr-pack-form><h2>評鑑資料打包</h2>
        <p class="ui-small ui-muted">會下載一個壓縮檔：總表（完成率、成績、評核、未通過與補訓）${state.area === 'pgy' ? '、訓練計畫、期間內每一份評核表' : ''}。目前選的是「${esc(state.data.groupLabel)}」${state.area === 'pgy' ? 'PGY' : '院內'}。</p>
        <div class="pr-tools">
          <label class="ui-small">年度 <select data-pr-pack-year>${years.map(y => `<option value="${y}" ${String(y) === p.year ? 'selected' : ''}>${y}（民國 ${y - 1911}）</option>`).join('')}</select></label>
          <label class="ui-small">從 <input type="date" name="from" required value="${esc(p.from)}"></label>
          <label class="ui-small">到 <input type="date" name="to" required value="${esc(p.to)}"></label>
          <button class="ui-btn ui-btn-primary" type="submit" ${p.busy ? 'disabled' : ''}>${p.busy ? '整理中…' : '下載壓縮檔'}</button>
          <button class="ui-btn" type="button" data-pr-pack-close>關閉</button>
        </div>
        <p class="ui-small" role="status">${esc(p.message || '')}</p></form>`;
  }

  function render() {
    const data = state.data;
    const rows = data.rows.filter(row => !state.onlyProblems || row.problem);
    const groupSelect = data.canSwitchGroup
      ? `<label class="ui-small">組別 <select data-pr-group>${data.groups.map(g => `<option value="${esc(g.id)}" ${g.id === data.group ? 'selected' : ''}>${esc(g.label)}</option>`).join('')}</select></label>`
      : '';
    const areaSelect = `<label class="ui-small">區域 <select data-pr-area><option value="pgy" ${state.area === 'pgy' ? 'selected' : ''}>PGY</option><option value="internal" ${state.area === 'internal' ? 'selected' : ''}>院內</option></select></label>`;
    const exportUrl = window.AppWorkspaceRoutes && window.AppWorkspaceRoutes.url ? window.AppWorkspaceRoutes.url('results', {area: state.area, group: state.group}) : `/system?area=${encodeURIComponent(state.area)}&group=${encodeURIComponent(state.group)}&admin=1&workspace=results`;
    const table = rows.length
      ? `<div class="pr-scroll"><table class="pr-table">
          <thead><tr><th scope="col">學員</th><th scope="col">完成</th>${data.courses.map(c => `<th scope="col">${esc(c.title)}${c.feedback ? `<span class="ui-small ui-muted pr-feedback">回饋 ${esc(c.feedback.average)}／5（${esc(c.feedback.count)} 份）</span>` : ''}</th>`).join('')}</tr></thead>
          <tbody>${rows.map(row => `<tr><th scope="row"><button type="button" class="pr-name" data-pr-learner="${esc(row.username)}">${esc(row.name)}</button><span class="ui-small ui-muted">${esc(row.empId)}</span></th>
            <td>${row.done}/${row.total}</td>${data.courses.map(course => cell(row, course)).join('')}</tr>`).join('')}</tbody>
        </table></div>`
      : `<div class="ui-card ui-empty"><h2>${state.onlyProblems ? '目前沒有逾期或未通過的學員' : '這個組別還沒有指派課程的學員'}</h2></div>`;
    main.innerHTML = `<div class="ui-stack">
        <section class="ui-card ui-stack"><h1>學員進度・${esc(data.groupLabel)}</h1>
          <div class="pr-tools">${areaSelect}${groupSelect}
            <label class="ui-small"><input type="checkbox" data-pr-problems ${state.onlyProblems ? 'checked' : ''}> 只看有問題的</label>
            <a class="ui-btn" href="/api/progress/grid.csv?${query()}">下載這張表（Excel）</a>
            <a class="ui-btn" href="/api/progress/group-export.zip?${query()}${state.onlyProblems ? '&problems=1' : ''}">匯出全部評核表（篩選中）</a>
            <button class="ui-btn" type="button" data-pr-pack>評鑑資料打包</button>
            <a class="ui-btn" href="${esc(exportUrl)}">Word 表單輸出</a>
          </div>
          <p class="ui-small ui-muted">點格子看卡在哪一步；點姓名看個人訓練護照。逾期只依課程指派時設定的完成期限。</p>
        </section>
        ${packPanel()}${passportPanel()}${detailPanel()}${table}
      </div>`;
    if (window.UiShell) window.UiShell.setPlace({area: state.area, crumbs: [['首頁', '/'], ['學員進度']]});
  }

  async function getJson(url) {
    const response = await fetch(url, {credentials: 'same-origin'});
    if (response.status === 401) { location.href = `/login?next=${encodeURIComponent(location.pathname + location.search)}`; return null; }
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || '讀取失敗');
    return data;
  }

  async function load() {
    main.innerHTML = '<div class="ui-card"><div class="ui-skel"></div></div>';
    try {
      const data = await getJson(`/api/progress/grid?${query()}`);
      if (!data) return;
      state.data = data;
      state.detail = null;
      state.passport = null;
      history.replaceState(null, '', `/progress?${query()}`);
      render();
    } catch (error) {
      main.innerHTML = `<div class="ui-card ui-empty"><h2>${esc(error.message)}</h2><a class="ui-btn" href="/">回首頁</a></div>`;
    }
  }

  const wholeYear = year => ({year: String(year), from: `${year}-01-01`, to: `${year}-12-31`});
  main.addEventListener('submit', async event => {
    const form = event.target.closest('[data-pr-pack-form]');
    if (!form) return;
    event.preventDefault();
    const p = state.pack;
    Object.assign(p, {from: form.elements.from.value, to: form.elements.to.value, busy: true, message: '正在整理資料，評核表多的時候要等一下，請不要關閉頁面。'});
    render();
    try {
      const response = await fetch(`/api/progress/review-package.zip?${query()}&from=${encodeURIComponent(p.from)}&to=${encodeURIComponent(p.to)}`, {credentials: 'same-origin'});
      if (!response.ok) throw new Error((await response.json().catch(() => ({}))).error || '打包失敗，請再試一次');
      const url = URL.createObjectURL(await response.blob());
      const link = document.createElement('a');
      link.href = url;
      link.download = `${state.data.groupLabel}_${state.area === 'pgy' ? 'PGY' : '院內'}_評鑑資料_${p.from}_${p.to}.zip`;
      document.body.append(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 60000);
      p.message = '已下載，請到瀏覽器的下載項目開啟。';
    } catch (error) { p.message = error.message; }
    p.busy = false;
    if (state.pack === p) render();
  });

  main.addEventListener('change', event => {
    if (event.target.matches('[data-pr-pack-year]')) { Object.assign(state.pack, wholeYear(event.target.value), {message: ''}); render(); }
    if (event.target.matches('[data-pr-problems]')) { state.onlyProblems = event.target.checked; render(); }
    if (event.target.matches('[data-pr-group]')) { state.group = event.target.value; load(); }
    if (event.target.matches('[data-pr-area]')) { state.area = event.target.value; load(); }
  });

  main.addEventListener('click', async event => {
    if (event.target.closest('[data-pr-pack]')) { state.pack = state.pack ? null : wholeYear(new Date().getFullYear()); render(); return; }
    if (event.target.closest('[data-pr-pack-close]')) { state.pack = null; render(); return; }
    const cellButton = event.target.closest('[data-pr-cell]');
    if (cellButton) {
      const [username, courseId] = cellButton.dataset.prCell.split('|');
      state.detail = {username, courseId};
      render();
      return;
    }
    const remind = event.target.closest('[data-pr-remind]');
    if (remind) {
      const d = state.detail;
      remind.disabled = true;
      try {
        const response = await fetch('/api/progress/remind', {method: 'POST', credentials: 'same-origin', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({username: d.username, courseId: d.courseId})});
        const result = await response.json().catch(() => ({}));
        d.message = response.ok ? result.message : (result.error || '提醒沒有送出，請再試一次');
        if (response.ok) state.data.rows.find(r => r.username === d.username).cells[d.courseId].remindedAt = new Date().toISOString();
      } catch (error) { d.message = '網路不穩，提醒沒有送出，請再試一次'; }
      if (state.detail === d) render();
      return;
    }
    if (event.target.closest('[data-pr-close]')) { state.passport = null; render(); return; }
    const learner = event.target.closest('[data-pr-learner]');
    if (!learner) return;
    try {
      state.passport = await getJson(`/api/progress/learner?username=${encodeURIComponent(learner.dataset.prLearner)}&view=learner`);
      state.passport.username = learner.dataset.prLearner;
      render();
      window.scrollTo({top: 0, behavior: 'smooth'});
    } catch (error) { window.alert(error.message); }
  });

  load();
})();
