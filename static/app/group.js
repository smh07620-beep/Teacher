/* 組別頁（2026-12 改版）——這一頁的唯一擁有者。
 * 網址：/g/<組別>?area=internal|pgy
 * 由上到下：組別名稱 → 最急的一筆待辦 → 課程（可分段、每段先 6 張、已完成排最後）｜參考資料。
 */
(function () {
  'use strict';

  const PAGE_SIZE = 6;
  const main = document.getElementById('main');
  const params = new URLSearchParams(location.search);
  const group = decodeURIComponent(location.pathname.split('/')[2] || 'grpBio');
  const area = params.get('area') === 'pgy' ? 'pgy' : (params.get('area') || 'internal');
  const state = {data: null, tab: params.get('tab') === 'ref' ? 'ref' : 'courses', filter: '', expanded: new Set()};

  const esc = value => String(value == null ? '' : value).replace(/[&<>"']/g, ch => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[ch]));
  const TONE = {late: 'late', doing: 'doing', new: 'new', done: 'done'};

  function card(course) {
    const meta = [];
    if (course.materialsTotal) meta.push(`教材 ${course.materialsCompleted}/${course.materialsTotal}`);
    if (course.examRequired) meta.push('有考試');
    if (course.estimatedMinutes) meta.push(`約 ${course.estimatedMinutes} 分`);
    if (course.endDate && course.status !== 'done') meta.push(`期限 ${course.endDate.slice(5).replace('-', '/')}`);
    const primary = course === firstOpen() ? ' ui-btn-primary' : '';
    return `<a class="ui-card pg-card" data-status="${esc(course.status)}" href="/c/${encodeURIComponent(course.id)}">
        <h3>${esc(course.title)}</h3>
        <div class="pg-meta">${esc(meta.join('・'))}</div>
        <div class="pg-foot"><span class="ui-status ui-status-${TONE[course.status]}">${course.status === 'done' ? '✓ ' : ''}${esc(course.statusLabel)}</span>
        <span class="ui-btn${primary}">${esc(course.next.label)} →</span></div>
      </a>`;
  }

  function firstOpen() {
    return (state.data.courses || []).find(c => c.status !== 'done') || null;
  }

  function grid(courses, key) {
    const showAll = state.expanded.has(key);
    const shown = showAll ? courses : courses.slice(0, PAGE_SIZE);
    const more = courses.length > PAGE_SIZE && !showAll
      ? `<button type="button" class="ui-btn pg-more" data-more="${esc(key)}">顯示全部 ${courses.length} 門</button>` : '';
    return `<div class="pg-grid">${shown.map(card).join('')}</div>${more}`;
  }

  function coursesView() {
    const courses = state.data.courses || [];
    if (!courses.length) {
      const teacher = window.UiShell && window.UiShell.isTeacher && window.UiShell.isTeacher();
      return `<div class="ui-card ui-empty">${emptyIcon()}<h2>這組還沒有開放給你的課程</h2><p class="ui-sub">有新課程指派給你時，會出現在這裡和首頁的待辦。</p>
        ${teacher ? '<p class="ui-sub">你是教師：可以從右下角「教師工具」建立第一門課。</p>' : ''}</div>`;
    }
    const sections = state.data.sections || [];
    if (!sections.length) return grid(courses, '_all');
    const bySection = new Map(sections.map(name => [name, []]));
    const others = [];
    courses.forEach(course => (course.section && bySection.has(course.section) ? bySection.get(course.section) : others).push(course));
    const blocks = [...bySection.entries()];
    if (others.length) blocks.push(['其他課程', others]);
    return blocks.map(([name, list]) => {
      const done = list.filter(c => c.status === 'done').length;
      const open = list.some(c => c.status !== 'done' && c.status !== 'new') || blocks.length === 1 || !blocks.some(([, l]) => l.some(c => c.status === 'late' || c.status === 'doing'));
      return `<details class="pg-section"${open ? ' open' : ''}><summary>${esc(name)} <small>${list.length} 門・完成 ${done}</small></summary>${grid(list, name)}</details>`;
    }).join('');
  }

  function refsView() {
    const refs = (state.data.references || []).filter(r => !state.filter || r.title.toLowerCase().includes(state.filter.toLowerCase()));
    const all = state.data.references || [];
    if (!all.length) return `<div class="ui-card ui-empty">${emptyIcon()}<h2>這組還沒有參考資料</h2><p class="ui-sub">SOP、圖譜這類不用考試、隨時查的資料會放在這裡。</p></div>`;
    return `<div class="ui-card"><label class="ui-small ui-muted" for="pg-ref-filter">找資料</label><br>
      <input id="pg-ref-filter" class="pg-filter" type="search" placeholder="例如：SOP、危急值" value="${esc(state.filter)}">
      <ul class="pg-list">${refs.map(r => `<li><a href="${esc(r.href)}"><span>${esc(r.title)}</span><span class="ui-muted ui-small">查看 →</span></a></li>`).join('') || '<li class="ui-empty ui-small">找不到符合的資料</li>'}</ul></div>`;
  }

  function emptyIcon() {
    return '<svg viewBox="0 0 64 64" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><rect x="12" y="10" width="40" height="46" rx="5"/><path d="M22 24h20M22 32h20M22 40h12"/></svg>';
  }

  function render() {
    const data = state.data;
    const urgent = data.urgent;
    const pendingText = data.pending ? `你在本組有 ${data.pending} 門待完成` : (data.courses.length ? '本組課程都完成了' : '');
    main.innerHTML = `<div class="ui-stack">
      <section>
        <div class="pg-head"><div><h1>${esc(data.groupLabel)}</h1><p class="ui-sub">${esc(data.groupBlurb)}${pendingText ? `・${esc(pendingText)}` : ''}</p></div>
          <span class="ui-area-tag" data-area="${esc(area)}">${area === 'pgy' ? 'PGY' : '院內'}</span></div>
        <div class="pg-tabs" role="tablist" aria-label="內容類型">
          <button type="button" role="tab" aria-selected="${state.tab === 'courses'}" data-tab="courses">課程</button>
          <button type="button" role="tab" aria-selected="${state.tab === 'ref'}" data-tab="ref">參考資料</button>
        </div>
      </section>
      ${state.tab === 'courses' && urgent ? `<section class="ui-card pg-urgent" aria-label="要完成的"><div><span class="ui-status ui-status-${TONE[urgent.status]}">${esc(urgent.statusLabel)}</span><h2>${esc(urgent.title)}</h2>
        <div class="ui-muted ui-small">${urgent.materialsTotal ? `教材 ${urgent.materialsCompleted}/${urgent.materialsTotal}` : ''}${urgent.endDate ? `・期限 ${esc(urgent.endDate)}` : ''}</div></div>
        <a class="ui-btn ui-btn-primary" href="/c/${encodeURIComponent(urgent.id)}">${esc(urgent.next.label)} →</a></section>` : ''}
      <section role="tabpanel">${state.tab === 'courses' ? `<h2 class="ui-sr-title">全部課程</h2>${coursesView()}` : refsView()}</section>
    </div>`;
  }

  main.addEventListener('click', event => {
    const tab = event.target.closest('[data-tab]');
    if (tab) {
      state.tab = tab.dataset.tab;
      const url = new URL(location.href);
      if (state.tab === 'ref') url.searchParams.set('tab', 'ref'); else url.searchParams.delete('tab');
      history.replaceState(null, '', url);
      render();
      return;
    }
    const more = event.target.closest('[data-more]');
    if (more) { state.expanded.add(more.dataset.more); render(); }
  });
  main.addEventListener('input', event => {
    if (event.target.id !== 'pg-ref-filter') return;
    state.filter = event.target.value;
    const caret = event.target.selectionStart;
    render();
    const input = document.getElementById('pg-ref-filter');
    input.focus();
    input.setSelectionRange(caret, caret);
  });

  async function load() {
    try {
      const response = await fetch(`/api/learn/group?${new URLSearchParams({area, group, view: 'learner'})}`, {credentials: 'same-origin'});
      if (response.status === 401) { location.href = `/login?next=${encodeURIComponent(location.pathname + location.search)}`; return; }
      if (!response.ok) throw new Error(String(response.status));
      state.data = await response.json();
      document.title = `${state.data.groupLabel}｜醫學檢驗教學平台`;
      if (window.UiShell) window.UiShell.setPlace({area, group, crumbs: [['首頁', '/'], [state.data.groupLabel]]});
      else document.body.dataset.uiCrumbs = JSON.stringify([['首頁', '/'], [state.data.groupLabel]]);
      render();
    } catch (error) {
      main.innerHTML = '<div class="ui-card ui-empty"><h2>讀取失敗</h2><p class="ui-sub">請重新整理頁面；若一直失敗，請通知管理者。</p><a class="ui-btn" href="/">回首頁</a></div>';
    }
  }

  document.body.dataset.uiArea = area;
  document.body.dataset.uiGroup = group;
  load();
})();
