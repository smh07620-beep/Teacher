/* 我的訓練護照（2026-12 改版）——這一頁的唯一擁有者。
 * 網址：/passport。只用來看：不在這裡填表或確認，每個要項旁「前往 →」回到課程頁做事。
 */
(function () {
  'use strict';

  const main = document.getElementById('main');
  const esc = value => String(value == null ? '' : value).replace(/[&<>"']/g, ch => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[ch]));

  function scoreText(list) {
    return list.map(x => `${esc(x.title)}：${x.done ? `<b>${esc(x.score)} 分</b>` : (x.waiting ? '等待中' : '未完成')}`).join('・');
  }

  function row(item) {
    const status = item.done ? '<span class="ui-status ui-status-done">已完成</span>'
      : item.doneCount ? '<span class="ui-status ui-status-doing">進行中</span>' : '<span class="ui-status ui-status-new">未開始</span>';
    const parts = [scoreText(item.exam), scoreText(item.evaluations)].filter(Boolean).join('・');
    return `<li class="cs-step" data-state="${item.done ? 'done' : 'open'}">
        <div class="cs-body"><b>${esc(item.title)}</b>
          <span class="ui-small ui-muted">${esc(item.groupLabel)}・${item.doneCount}/${item.total} 步 ${status}</span>
          ${parts ? `<span class="ui-small">${parts}</span>` : ''}</div>
        <a class="ui-btn" href="${esc(item.href)}">前往 →</a>
      </li>`;
  }

  function render(data) {
    const sections = new Map();
    data.items.forEach(item => {
      const key = item.section || '其他課程';
      if (!sections.has(key)) sections.set(key, []);
      sections.get(key).push(item);
    });
    const percent = data.total ? Math.round(data.done / data.total * 100) : 0;
    const body = data.total
      ? Array.from(sections, ([name, items]) => `<section class="ui-stack"><h2>${esc(name)}</h2><ol class="cs-steps">${items.map(row).join('')}</ol></section>`).join('')
      : '<div class="ui-card ui-empty"><h2>還沒有指派給你的 PGY 課程</h2><p class="ui-sub">課程指派後會出現在這裡。</p></div>';
    main.innerHTML = `<div class="ui-stack">
        <section class="ui-card"><h1>${esc(data.name)} 的訓練護照</h1>
          <p class="ui-sub">完成 ${data.done} / ${data.total} 項。這裡只用來看，要做事請按「前往 →」。</p>
          <div class="ui-progress" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${percent}" aria-label="訓練護照進度"><i class="pg-w-${Math.round(percent / 5) * 5}"></i></div>
        </section>${body}</div>`;
    if (window.UiShell) window.UiShell.setPlace({area: 'pgy', crumbs: [['首頁', '/'], ['我的訓練護照']]});
  }

  fetch('/api/learn/passport?view=learner', {credentials: 'same-origin'})
    .then(response => {
      if (response.status === 401) { location.href = '/login?next=%2Fpassport'; return null; }
      return response.json();
    })
    .then(data => { if (data) render(data); })
    .catch(() => { main.innerHTML = '<div class="ui-card ui-empty"><h2>讀取失敗</h2><p class="ui-sub">請重新整理頁面。</p></div>'; });
})();
