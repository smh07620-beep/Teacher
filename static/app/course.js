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

  const PGY_KINDS = {discussion: true, dops: true, mini_cex: true, ipe: true};

  // PGY：③ 討論紀錄 ④ 實作評核 ⑤ 學員確認（我已閱讀，確認＝學員簽章）。
  function pgyRow(step, index, state) {
    const number = index + 1;
    const mark = state === 'done' ? '✓' : (step.waiting ? '⌛' : number);
    let extra = '';
    if (step.action === 'write' && state === 'next') {
      extra = `<form class="cs-pgy-form" data-pgy-discussion="${esc(step.kind)}">
          <label class="ui-small" for="cs-discussion">${step.kind === 'ipe' ? '跨領域參與過程與心得反思（和哪些職類合作、學到什麼）' : '討論內容與心得（日期與教學項目會自動帶入）'}</label>
          <textarea id="cs-discussion" name="text" rows="6" maxlength="8000" required minlength="10">${esc(step.draft || '')}</textarea>
          <span class="ui-small ui-muted" data-pgy-draft aria-live="polite">${step.draft ? '已帶出上次還沒送出的內容' : '打字時會自動暫存，還沒送出前老師看不到'}</span>
          ${window.UiVoice.button('cs-discussion')}
          <button class="ui-btn ui-btn-primary" type="submit">送給臨床教師</button>
        </form>`;
    } else if (step.recordId && (step.score !== null && step.score !== undefined) && (step.action === 'confirm' || step.done || step.failed)) {
      const ratings = (step.ratings || []).map(r => `<li>${esc(r.item)}${r.weight ? `（占 ${esc(r.weight)}%）` : ''}：<b>${esc(r.rating)}</b> / 5</li>`).join('');
      extra = `<div class="cs-pgy-result">
          ${step.learnerText ? `<p class="ui-small"><b>我寫的：</b>${esc(step.learnerText)}</p>` : ''}
          ${ratings ? `<ul class="ui-small">${ratings}</ul>` : ''}
          <p class="ui-small"><b>總分：</b>${esc(step.score)} 分（80 分及格）${step.teacherName ? `・評核：${esc(step.teacherName)}` : ''}</p>
          ${step.teacherFeedback ? `<p class="ui-small"><b>老師回饋：</b>${esc(step.teacherFeedback)}</p>` : ''}
          ${(step.photos || []).length ? `<div class="ev-photos">${step.photos.map((url, i) => `<a href="${esc(url)}" target="_blank" rel="noopener"><img src="${esc(url)}" alt="評核相片 ${i + 1}" loading="lazy"></a>`).join('')}</div>` : ''}
          <a class="ui-small" href="/api/pgy/course-records/${encodeURIComponent(step.recordId)}/word">下載這份評核表（Word）</a>
          ${step.action === 'confirm' ? `<button class="ui-btn ui-btn-primary" type="button" data-pgy-confirm="${esc(step.recordId)}">我已閱讀，確認</button>` : ''}
        </div>`;
    }
    const history = (step.history || []).length ? `<span class="ui-small ui-muted">先前評核：${step.history.map(h => `第 ${h.attempt} 次 ${h.score} 分`).join('、')}</span>` : '';
    return `<li class="cs-step" data-state="${state}" data-kind="${esc(step.kind)}">
        <span class="cs-mark" aria-hidden="true">${mark}</span>
        <div class="cs-body"><b>${number}. ${esc(step.title)}</b><span class="ui-small ui-muted">${esc(step.detail || '')}</span>${history}${extra}</div>
      </li>`;
  }

  async function post(url, body, options) {
    const response = await fetch(url, {...options, method: 'POST', credentials: 'same-origin', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body || {})});
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || '送出失敗，請再試一次');
    return data;
  }

  // 討論紀錄自動暫存：停下來 2 秒存一次；離開頁面前再補存最後一次。
  let draftTimer = 0;
  let draftPending = null;
  let draftKind = 'discussion';
  async function saveDraft(leaving) {
    clearTimeout(draftTimer);
    if (draftPending === null) return;
    const text = draftPending;
    draftPending = null;
    const note = main.querySelector('[data-pgy-draft]');
    try {
      await post(`/api/pgy/course/${encodeURIComponent(courseId)}/discussion-draft`, {text, kind: draftKind}, {keepalive: Boolean(leaving)});
      if (note && draftPending === null) note.textContent = '已自動暫存（還沒送出）';
    } catch (error) {
      if (draftPending === null) draftPending = text;
      if (note) note.textContent = '暫存失敗，請先不要關閉頁面；繼續打字會再試一次';
    }
  }
  main.addEventListener('input', event => {
    if (!event.target.closest('[data-pgy-discussion]')) return;
    draftPending = event.target.value;
    draftKind = event.target.closest('[data-pgy-discussion]').dataset.pgyDiscussion;
    clearTimeout(draftTimer);
    draftTimer = setTimeout(saveDraft, 2000);
  });
  window.addEventListener('pagehide', () => saveDraft(true));
  document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'hidden') saveDraft(true); });

  main.addEventListener('submit', async event => {
    const form = event.target.closest('[data-pgy-discussion]');
    if (!form) return;
    event.preventDefault();
    const button = form.querySelector('button');
    button.disabled = true;
    clearTimeout(draftTimer);
    draftPending = null;
    try {
      await post(`/api/pgy/course/${encodeURIComponent(courseId)}/discussion`, {text: form.elements.text.value, kind: form.dataset.pgyDiscussion});
      load();
    } catch (error) {
      button.disabled = false;
      draftPending = form.elements.text.value;
      window.alert(error.message);
    }
  });

  main.addEventListener('click', async event => {
    const button = event.target.closest('[data-pgy-confirm]');
    if (!button) return;
    button.disabled = true;
    try {
      await post(`/api/pgy/course-records/${encodeURIComponent(button.dataset.pgyConfirm)}/confirm`);
      load();
    } catch (error) {
      button.disabled = false;
      window.alert(error.message);
    }
  });

  function stepRow(step, index, data) {
    const state = stepState(step, index, data);
    const number = index + 1;
    const mark = state === 'done' ? '✓' : number;
    if (PGY_KINDS[step.kind]) return pgyRow(step, index, state);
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
          <h2>這門課完成了</h2><p class="ui-sub">紀錄已存好。可以回到${esc(data.groupLabel)}挑下一門課。</p><a class="ui-btn ui-btn-primary" href="${esc(back)}">← 回${esc(data.groupLabel)}</a></section>
        <section class="ui-card ui-stack" data-cs-feedback hidden></section>`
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
    if (data.completed) loadFeedback();
    document.title = `${data.title}｜醫學檢驗教學平台`;
    if (window.UiShell) window.UiShell.setPlace({area: data.area, group: data.group, crumbs: [['首頁', '/'], [data.groupLabel, back], [data.title]]});
  }

  // 課程回饋：完課後點一下就送出，可以再改；老師只看得到平均分與份數。
  const RATINGS = [[5, '非常有幫助'], [4, '有幫助'], [3, '普通'], [2, '需要改善'], [1, '幫助有限']];
  let feedback = null;
  const feedbackUrl = `/api/course-feedback/${encodeURIComponent(courseId)}`;
  function paintFeedback(message) {
    const box = main.querySelector('[data-cs-feedback]');
    if (!box) return;
    const rating = (feedback || {}).rating || 0;
    box.innerHTML = `<h2>這門課對你有幫助嗎？</h2>
      <div class="pr-tools" role="group" aria-label="課程回饋">${RATINGS.map(([value, label]) => `<button class="ui-btn${rating === value ? ' ui-btn-primary' : ''}" type="button" data-cs-rate="${value}" aria-pressed="${rating === value}">${label}</button>`).join('')}</div>
      <p class="ui-small ui-muted" role="status">${esc(message || (rating ? '已收到你的回饋，要改可以再點一次。' : '點一下就送出。老師只會看到平均分與份數，不會看到是誰填的。'))}</p>`;
    box.hidden = false;
  }
  async function loadFeedback() {
    try {
      const response = await fetch(feedbackUrl, {credentials: 'same-origin'});
      if (!response.ok) return;
      feedback = (await response.json()).feedback;
      paintFeedback();
    } catch (error) { /* 回饋是選填，讀不到就不顯示 */ }
  }
  main.addEventListener('click', async event => {
    const button = event.target.closest('[data-cs-rate]');
    if (!button || button.disabled) return;
    main.querySelectorAll('[data-cs-rate]').forEach(item => { item.disabled = true; });
    try {
      const response = await fetch(feedbackUrl, {method: 'PUT', credentials: 'same-origin', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({rating: Number(button.dataset.csRate), comment: (feedback || {}).comment || ''})});
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.error || '沒有送出，請再試一次');
      feedback = data.feedback;
      paintFeedback('謝謝，已收到你的回饋。');
    } catch (error) { paintFeedback(error.message); }
  });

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
