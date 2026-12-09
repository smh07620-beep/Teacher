/* 課程頁（2026-12 改版）——這一頁的唯一擁有者。
 * 網址：/c/<課程 id>
 * 步驟依序列出（教材 → 考試；PGY 之後再加討論紀錄與實作評核），整頁只亮一顆「下一步」。
 * 讀完最後一份教材就直接帶去考試；考試頁通過後回到這裡顯示完成。
 */
(function () {
  'use strict';

  const main = document.getElementById('main');
  const courseId = decodeURIComponent(location.pathname.split('/')[2] || '');
  const esc = value => String(value == null ? '' : value).replace(/[&<>"']/g, ch => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[ch]));

  function stepState(step, index, data) {
    if (step.done) return 'done';
    if (index === data.next) return 'next';
    if (step.kind === 'exam' && step.locked) return 'locked';
    if (step.waiting) return 'locked';
    return 'open';
  }

  function stepRow(step, index, data) {
    const state = stepState(step, index, data);
    const number = index + 1;
    const mark = state === 'done' ? '✓' : number;
    const label = step.kind === 'exam' ? '考試' : '教材';
    let detail = '';
    let action = '';
    if (step.kind === 'material') {
      if (step.done) { detail = '已讀完'; action = `<a class="ui-btn" href="${esc(step.href)}">再看一次</a>`; }
      else if (step.reviewPages && step.reviewPages.length) { detail = `考試後需複習第 ${step.reviewPages.join('、')} 頁`; action = `<a class="ui-btn${state === 'next' ? ' ui-btn-primary' : ''}" href="${esc(step.href)}">去複習 →</a>`; }
      else if (step.progress > 0) { detail = `已讀 ${Math.round(step.progress)}%`; action = `<a class="ui-btn${state === 'next' ? ' ui-btn-primary' : ''}" href="${esc(step.href)}">繼續讀 →</a>`; }
      else { detail = '尚未開始'; action = `<a class="ui-btn${state === 'next' ? ' ui-btn-primary' : ''}" href="${esc(step.href)}">開始讀 →</a>`; }
    } else {
      if (step.done) { detail = `${step.score} 分・通過`; }
      else if (step.waiting) { detail = '已交卷，等老師批改'; }
      else if (step.locked) { detail = `前面的教材讀完才能考（還差：${esc((data.missingForExam || []).join('、'))}）`; }
      else if (step.failed) { detail = `上次 ${step.score} 分，未達 ${step.passingScore} 分`; action = `<a class="ui-btn${state === 'next' ? ' ui-btn-primary' : ''}" href="${esc(step.href)}">再考一次 →</a>`; }
      else { detail = `${step.passingScore} 分及格`; action = `<a class="ui-btn${state === 'next' ? ' ui-btn-primary' : ''}" href="${esc(step.href)}">開始考試 →</a>`; }
    }
    return `<li class="cs-step" data-state="${state}" data-kind="${esc(step.kind)}">
        <span class="cs-mark" aria-hidden="true">${mark}</span>
        <div class="cs-body"><b>${number}. ${label}：${esc(step.title)}</b><span class="ui-small ui-muted">${detail}</span></div>
        ${action}
      </li>`;
  }

  function render(data) {
    const total = data.steps.length;
    const percent = total ? Math.round((data.doneCount / total) * 100) : 0;
    const back = `/g/${encodeURIComponent(data.group)}?area=${encodeURIComponent(data.area)}`;
    const body = total
      ? `<ol class="cs-steps">${data.steps.map((step, index) => stepRow(step, index, data)).join('')}</ol>`
      : '<div class="ui-card ui-empty"><h2>這門課還沒有內容</h2><p class="ui-sub">老師放上教材後就會出現在這裡。</p></div>';
    const finished = data.completed
      ? `<section class="ui-card cs-done"><svg viewBox="0 0 64 64" fill="none" stroke="currentColor" stroke-width="3" aria-hidden="true"><circle cx="32" cy="32" r="26"/><path d="m21 33 8 8 15-17"/></svg>
          <h2>這門課完成了</h2><p class="ui-sub">紀錄已存好。可以回到${esc(data.groupLabel)}挑下一門課。</p><a class="ui-btn ui-btn-primary" href="${esc(back)}">← 回${esc(data.groupLabel)}</a></section>`
      : '';
    main.innerHTML = `<div class="ui-stack">
        <section class="ui-card">
          <a class="ui-small ui-link" href="${esc(back)}">← 回${esc(data.groupLabel)}</a>
          <h1>${esc(data.title)}</h1>
          ${data.desc ? `<p class="ui-sub">${esc(data.desc)}</p>` : ''}
          <div class="ui-row ui-row-between ui-small ui-muted"><span>${total} 步完成 ${data.doneCount} 步</span>${data.endDate ? `<span${data.overdue ? ' class="ui-status ui-status-late"' : ''}>期限 ${esc(data.endDate)}${data.overdue ? '（已逾期）' : ''}</span>` : ''}</div>
          <div class="ui-progress" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${percent}" aria-label="課程進度"><i class="pg-w-${Math.round(percent / 5) * 5}"></i></div>
        </section>
        ${finished}
        <section aria-label="課程步驟">${body}</section>
      </div>`;
    document.title = `${data.title}｜醫學檢驗教學平台`;
    if (window.UiShell) window.UiShell.setPlace({area: data.area, group: data.group, crumbs: [['首頁', '/'], [data.groupLabel, back], [data.title]]});
  }

  async function load() {
    try {
      const response = await fetch(`/api/learn/course/${encodeURIComponent(courseId)}?view=learner`, {credentials: 'same-origin'});
      if (response.status === 401) { location.href = `/login?next=${encodeURIComponent(location.pathname)}`; return; }
      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        main.innerHTML = `<div class="ui-card ui-empty"><h2>${esc(data.error || '無法開啟這門課')}</h2><a class="ui-btn" href="/">回首頁</a></div>`;
        return;
      }
      // 讀完教材回來：若下一步就是考試，直接帶去考試（課程頁仍保留在上一頁）。
      if (new URLSearchParams(location.search).get('after') === 'reader' && data.next !== null && data.steps[data.next] && data.steps[data.next].kind === 'exam') {
        location.replace(data.steps[data.next].href);
        return;
      }
      history.replaceState(null, '', location.pathname);
      render(data);
    } catch (error) {
      main.innerHTML = '<div class="ui-card ui-empty"><h2>讀取失敗</h2><p class="ui-sub">請重新整理頁面。</p><a class="ui-btn" href="/">回首頁</a></div>';
    }
  }

  load();
})();
