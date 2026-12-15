/* 全站功能列（2026-12 改版）——每一頁都用這一份。
 *
 * 畫出：標誌｜路徑｜搜尋｜鈴鐺（待辦）｜名字選單，以及教師／組長／管理者才有的右下角「教師工具」。
 * 頁面用 data 屬性告訴它目前在哪裡：
 *   <body data-ui-area="pgy|internal" data-ui-group="grpBio" data-ui-crumbs='[["首頁","/"],["生化組","/g/grpBio"],["c503 操作與維護"]]'>
 * 也可以在執行時呼叫 UiShell.setPlace({area, group, crumbs})。
 * 顯示用而已，權限一律由伺服器判斷。
 */
(function (global) {
  'use strict';

  const GROUPS = {
    grpBio: '生化組', grpMicro: '鏡檢組', grpSero: '血清組', grpBB: '血庫組',
    grpBact: '細菌組', grpHema: '血液組', grpNew: 'PGY'
  };
  const AREAS = {internal: '院內', pgy: 'PGY'};

  const ICON = {
    brand: '<svg viewBox="0 0 64 64" fill="none" aria-hidden="true"><path d="M10 14l20-7 24 7v35l-22 8-22-8V14Z" fill="#f1f7f4" stroke="#2f6b4f" stroke-width="2.4"/><path d="M27 11h10v8h7v10h-7v8H27v-8h-7V19h7v-8Z" fill="#5a8f76" stroke="#2f6b4f" stroke-width="2"/></svg>',
    bell: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9"/><path d="M10 21h4"/></svg>',
    search: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>',
    user: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/></svg>',
    history: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5M12 7v5l3 2"/></svg>',
    passport: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><circle cx="12" cy="9" r="5"/><path d="m9 13.5-1.5 7.5L12 19l4.5 2L15 13.5"/></svg>',
    gear: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1Z"/></svg>',
    help: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M9.5 9a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.6V14M12 17.5v.01"/></svg>',
    logout: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M15 4h4v16h-4M10 8l-4 4 4 4M6 12h10"/></svg>',
    tool: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" aria-hidden="true"><path d="M14.7 6.3a4 4 0 0 0-5.4 5.4L3 18l3 3 6.3-6.3a4 4 0 0 0 5.4-5.4l-2.6 2.6-2.4-.6-.6-2.4 2.6-2.6Z"/></svg>',
    plus: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" aria-hidden="true"><path d="M12 5v14M5 12h14"/></svg>',
    edit: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M4 20h4L19 9l-4-4L4 16v4Z"/></svg>',
    check: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><rect x="5" y="4" width="14" height="17" rx="2"/><path d="M9 4V3h6v1M9 13l2 2 4-4"/></svg>',
    chart: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/></svg>'
  };

  const state = {user: null, permissions: new Set(), area: '', group: '', crumbs: null, todos: [], counts: {}};

  const esc = value => String(value == null ? '' : value).replace(/[&<>"']/g, ch => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[ch]));
  const can = (...names) => names.some(name => state.permissions.has(name));
  const isTeacher = () => can('course.manage', 'material.manage', 'question.manage', 'teacher.assessment.sign', 'evaluation.review', 'result.group.read');
  const isAdmin = () => can('user.manage', 'system.manage', 'audit.view');
  const isPlanAdmin = () => can('education.cross_group.manage');
  const isPgyLearner = () => Boolean(state.user && state.user.pgyLearner);

  // 舊的後台工作區網址；之後的改版段落會逐一換成新頁面。
  const legacy = (workspace, extra = {}) => {
    const routes = global.AppWorkspaceRoutes;
    if (routes && typeof routes.url === 'function') {
      try { return routes.url(workspace, extra); } catch (error) { /* fall through */ }
    }
    const params = new URLSearchParams({workspace, ...extra});
    return `/system?${params.toString()}`;
  };

  const destinations = () => {
    const area = state.area || 'internal';
    const group = state.group || (state.user && state.user.preferredGroup) || 'grpBio';
    return {
      account: '/account',
      history: `/system?area=${area}&group=${group}&module=progress&from=menu`,
      passport: '/passport',
      createCourse: legacy('course-materials', {area, group, action: 'create-course'}),
      manageCourses: legacy('course-materials', {area, group}),
      signing: '/evaluate',
      announcements: '/announcements',
      progress: `/progress?area=${area}&group=${group}`,
      admin: '/manage',
      plans: '/plans'
    };
  };

  // 搜尋也能找功能：輸入「改密碼」「匯出」「評核」就直接帶過去。
  const FUNCTIONS = [
    {words: ['帳號', '密碼', '改密碼', 'email', '信箱', '簽名', '職稱', '個人資料'], label: '帳號設定：密碼、Email、簽名', go: d => d.account},
    {words: ['紀錄', '成績', '我的學習', '進度'], label: '我的學習紀錄', go: d => d.history},
    {words: ['護照', '訓練護照', 'pgy'], label: '我的訓練護照', go: d => d.passport, when: isPgyLearner},
    {words: ['說明', '導覽', '怎麼用', '教學'], label: '操作說明・重看導覽', go: d => d.help},
    {words: ['建立課程', '新增課程', '開課', '上傳', '教材'], label: '在本組建立課程', go: d => d.createCourse, when: isTeacher},
    {words: ['管理課程', '編輯課程', '題庫', '出題', '考試'], label: '管理本組課程與教材', go: d => d.manageCourses, when: isTeacher},
    {words: ['評核', '簽章', 'dops', 'mini-cex', 'cex', '討論紀錄'], label: '評核簽章', go: d => d.signing, when: isTeacher},
    {words: ['公告', '發公告', '通知大家'], label: '公告', go: d => d.announcements, when: () => can('announcement.manage', 'system.manage')},
    {words: ['學員進度', '輸出', '匯出', '列印', 'word', 'qp15', '考核表'], label: '學員進度與輸出', go: d => d.progress, when: isTeacher},
    {words: ['計畫表', '訓練計畫', '年度計畫'], label: '訓練計畫', go: d => d.plans, when: isPlanAdmin},
    {words: ['人員', '帳號管理', '系統', '備份', 'worker'], label: '系統管理', go: d => d.admin, when: isAdmin}
  ];

  function findFunctions(query) {
    const q = query.trim().toLowerCase();
    if (!q) return [];
    const d = destinations();
    return FUNCTIONS
      .filter(item => (!item.when || item.when()) && (item.label.toLowerCase().includes(q) || item.words.some(word => word.includes(q) || q.includes(word))))
      .map(item => ({label: item.label, href: item.go(d)}));
  }

  function todoHref(item) {
    if (item.href) return item.href;
    if (item.persona === 'teacher') {
      if (item.kind === 'review' || item.kind === 'pgy') return destinations().signing;
      return destinations().progress;
    }
    if (item.courseId) return `/c/${encodeURIComponent(item.courseId)}`;
    if (item.target === 'pgy-workflow') return '/system?area=pgy&group=grpNew&module=assessment&from=todo';
    const module = item.target === 'exam' ? 'exam' : 'materials';
    const params = new URLSearchParams({area: item.area || 'internal', group: item.group || 'grpBio', module, from: 'todo'});
    if (module === 'exam' && item.resourceId) params.set('examId', item.resourceId);
    if (item.courseId) params.set('courseId', item.courseId);
    if (item.materialId) params.set('materialId', item.materialId);
    return `/system?${params.toString()}`;
  }

  function todoStatus(item) {
    if (item.overdue) return ['late', '逾期'];
    if (item.persona === 'teacher') return ['wait', '待你處理'];
    if (item.status === 'remediation') return ['late', '未通過'];
    return ['doing', item.kind === 'exam' ? '考試' : '教材'];
  }

  function crumbsHtml() {
    const crumbs = Array.isArray(state.crumbs) ? state.crumbs : [];
    if (!crumbs.length) return '';
    return crumbs.map((crumb, index) => {
      const [label, href] = Array.isArray(crumb) ? crumb : [crumb];
      const last = index === crumbs.length - 1;
      return (index ? '<span aria-hidden="true">›</span>' : '') + (last || !href ? `<b>${esc(label)}</b>` : `<a href="${esc(href)}">${esc(label)}</a>`);
    }).join('');
  }

  function menuHtml() {
    const d = destinations();
    const user = state.user || {};
    const roleText = isAdmin() ? '管理者' : isTeacher() ? '教師' : '學員';
    return `<div class="ui-pop-head">${esc(user.name || '')}・${esc(GROUPS[user.preferredGroup] || '')}・${roleText}</div>
      <a href="${esc(d.history)}">${ICON.history}我的學習紀錄</a>
      ${isPgyLearner() ? `<a href="${esc(d.passport)}">${ICON.passport}我的訓練護照</a>` : ''}
      <a href="${esc(d.account)}">${ICON.user}帳號設定</a>
      <button type="button" class="ui-pop-item" data-ui-action="tour">${ICON.help}操作說明・重看導覽</button>
      <div class="ui-pop-sep"></div>
      <button type="button" class="ui-pop-item" data-ui-action="logout">${ICON.logout}登出</button>`;
  }

  function todosHtml() {
    if (!state.todos.length) return '<div class="ui-empty ui-small">目前沒有待辦，做得好。</div>';
    return state.todos.slice(0, 8).map(item => {
      const [tone, label] = todoStatus(item);
      return `<a class="ui-todo" href="${esc(todoHref(item))}"><span class="ui-status ui-status-${tone}">${esc(label)}</span><span><b>${esc(item.title || '待處理項目')}</b><small>${esc(item.actionLabel || item.statusLabel || '')}</small></span></a>`;
    }).join('') + (state.todos.length > 8 ? `<div class="ui-pop-label">另有 ${state.todos.length - 8} 項，請到首頁查看</div>` : '');
  }

  function fabHtml() {
    const d = destinations();
    const area = state.area || 'internal';
    const group = state.group || (state.user && state.user.preferredGroup) || 'grpBio';
    const review = Number(state.counts.review || 0) + Number(state.counts.pgy || 0);
    return `<div class="ui-pop-head">教師工具・<span class="ui-area-tag" data-area="${esc(area)}">${esc(AREAS[area] || '院內')}</span> ${esc(GROUPS[group] || '')}</div>
      <a href="${esc(d.createCourse)}">${ICON.plus}在本組建立課程</a>
      <a href="${esc(d.manageCourses)}">${ICON.edit}管理本組課程與教材</a>
      <a href="${esc(d.signing)}">${ICON.check}評核簽章${review ? `<span class="ui-count">${review}</span>` : ''}</a>
      <a href="${esc(d.progress)}">${ICON.chart}學員進度與輸出</a>
      ${can('announcement.manage', 'system.manage') ? `<a href="${esc(d.announcements)}">${ICON.chart}公告</a>` : ''}
      ${isAdmin() ? `<div class="ui-pop-sep"></div><a href="${esc(d.admin)}">${ICON.gear}系統管理</a>` : ''}${isPlanAdmin() ? `<a href="${esc(d.plans)}">${ICON.gear}訓練計畫</a>` : ''}`;
  }

  function render() {
    const body = document.body;
    if (!body) return;
    let bar = document.getElementById('ui-topbar');
    if (!bar) {
      bar = document.createElement('header');
      bar.id = 'ui-topbar';
      bar.className = 'ui ui-topbar';
      body.insertBefore(bar, body.firstChild);
    }
    bar.dataset.area = state.area || '';
    const signedIn = Boolean(state.user);
    const pending = state.todos.length;
    bar.innerHTML = `<div class="ui-topbar-in">
        <a class="ui-brand" href="/" aria-label="回首頁">${ICON.brand}<span>醫學檢驗教學平台</span></a>
        <nav class="ui-crumbs" aria-label="目前位置">${crumbsHtml()}</nav>
        <div class="ui-topbar-spacer"></div>
        ${signedIn ? `<div class="ui-search" id="ui-search">
            <button type="button" class="ui-iconbtn ui-search-toggle" aria-label="搜尋" data-ui-action="search-toggle">${ICON.search}</button>
            <input id="ui-search-input" type="search" placeholder="搜尋課程、教材或功能" aria-label="搜尋課程、教材或功能" autocomplete="off">
            <div class="ui-pop ui-search-results" id="ui-search-results" hidden></div>
          </div>
          <div class="ui-rel"><button type="button" class="ui-iconbtn" id="ui-bell" aria-label="待辦${pending ? `（${pending} 項）` : ''}" aria-expanded="false" data-ui-action="bell">${ICON.bell}${pending ? '<span class="ui-dot"></span>' : ''}</button>
            <div class="ui-pop" id="ui-bell-pop" hidden><div class="ui-pop-head">待辦</div>${todosHtml()}</div></div>
          <div class="ui-rel"><button type="button" class="ui-me" id="ui-me" aria-expanded="false" data-ui-action="me">${ICON.user}<span>${esc(state.user.name || '我的帳號')}</span>${pending ? '<span class="ui-dot ui-dot-inline"></span>' : ''}</button>
            <div class="ui-pop" id="ui-me-pop" hidden>${menuHtml()}</div></div>`
        : '<a class="ui-btn ui-btn-primary" href="/login">登入</a>'}
      </div>`;
    renderFab();
  }

  function renderFab() {
    let fab = document.getElementById('ui-fab');
    if (!state.user || !isTeacher()) { if (fab) fab.remove(); return; }
    if (!fab) {
      fab = document.createElement('div');
      fab.id = 'ui-fab';
      fab.className = 'ui ui-fab';
      document.body.appendChild(fab);
    }
    fab.dataset.area = state.area || 'internal';
    fab.innerHTML = `<div class="ui-pop" id="ui-fab-pop" hidden>${fabHtml()}</div>
      <button type="button" aria-expanded="false" data-ui-action="fab">${ICON.tool}教師工具</button>`;
  }

  function closeAll(except) {
    document.querySelectorAll('.ui-topbar .ui-pop, .ui-fab .ui-pop').forEach(pop => {
      if (pop.id !== except) pop.hidden = true;
    });
    document.querySelectorAll('[data-ui-action][aria-expanded]').forEach(button => {
      const target = {bell: 'ui-bell-pop', me: 'ui-me-pop', fab: 'ui-fab-pop'}[button.dataset.uiAction];
      if (target !== except) button.setAttribute('aria-expanded', 'false');
    });
  }

  function toggle(popId, button) {
    const pop = document.getElementById(popId);
    if (!pop) return;
    const open = pop.hidden;
    closeAll(open ? popId : '');
    pop.hidden = !open;
    if (button) button.setAttribute('aria-expanded', String(open));
    if (open) {
      const first = pop.querySelector('a, button');
      if (first) first.focus();
    } else if (button) {
      button.focus();
    }
  }

  function showSearch(query) {
    const box = document.getElementById('ui-search-results');
    if (!box) return;
    const q = query.trim();
    if (!q) { box.hidden = true; return; }
    const functions = findFunctions(q);
    const area = state.area || (state.user && state.user.preferredArea) || 'internal';
    const group = state.group || (state.user && state.user.preferredGroup) || 'grpBio';
    const materialSearch = `/system?${new URLSearchParams({area, group, module: 'materials', q, from: 'search'}).toString()}`;
    box.innerHTML = (functions.length ? '<div class="ui-pop-label">功能</div>' + functions.map(item => `<a href="${esc(item.href)}">${ICON.tool}${esc(item.label)} →</a>`).join('') : '')
      + `<div class="ui-pop-label">課程與教材</div><a href="${esc(materialSearch)}">${ICON.search}搜尋「${esc(q)}」的課程與教材</a>`;
    box.hidden = false;
  }

  const TOUR = {
    learner: [
      ['今天的第一件事', '首頁最上面就是你現在該做的事，按綠色按鈕就會帶你過去。'],
      ['組別與課程', '想看其他組的教材，往下捲到「瀏覽其他組別教材」，點進去選課程。'],
      ['右上角的名字', '改密碼、Email、簽名，或看自己的學習紀錄，都在這裡。']
    ],
    teacher: [
      ['今天的第一件事', '首頁最上面是你今天最該處理的事，包含學員待評核、逾期提醒。'],
      ['右下角「教師工具」', '建立課程、評核簽章、學員進度與輸出都在這裡，會自動套用你所在的組別。'],
      ['右上角的名字', '改密碼、Email、簽名，或重看這份導覽。'],
      ['找不到功能？', '在上方搜尋輸入想做的事，例如「匯出」「改密碼」，會直接帶你過去。']
    ]
  };

  function startTour() {
    closeAll('');
    const steps = TOUR[isTeacher() ? 'teacher' : 'learner'];
    let index = 0;
    const layer = document.createElement('div');
    layer.className = 'ui ui-tour';
    layer.setAttribute('role', 'dialog');
    layer.setAttribute('aria-modal', 'true');
    const draw = () => {
      const [title, text] = steps[index];
      layer.innerHTML = `<div class="ui-tour-card"><div class="ui-small ui-muted">${index + 1} / ${steps.length}</div><h2>${esc(title)}</h2><p>${esc(text)}</p>
        <div class="ui-tour-foot"><button type="button" class="ui-btn" data-tour="close">略過</button>
        <button type="button" class="ui-btn ui-btn-primary" data-tour="next">${index === steps.length - 1 ? '開始使用' : '下一步'}</button></div></div>`;
      layer.querySelector('[data-tour="next"]').focus();
    };
    layer.addEventListener('click', event => {
      const action = event.target.closest('[data-tour]');
      if (!action) return;
      if (action.dataset.tour === 'next' && index < steps.length - 1) { index += 1; draw(); return; }
      layer.remove();
    });
    document.body.appendChild(layer);
    draw();
  }

  function toast(message) {
    const node = document.createElement('div');
    node.className = 'ui-toast';
    node.setAttribute('role', 'status');
    node.textContent = message;
    document.body.appendChild(node);
    requestAnimationFrame(() => node.classList.add('on'));
    setTimeout(() => { node.classList.remove('on'); setTimeout(() => node.remove(), 250); }, 2200);
  }

  async function logout() {
    try { await fetch('/api/auth/logout', {method: 'POST', credentials: 'same-origin'}); } catch (error) { /* ignore */ }
    location.href = '/';
  }

  function bind() {
    document.addEventListener('click', event => {
      const button = event.target.closest('[data-ui-action]');
      if (button) {
        const action = button.dataset.uiAction;
        if (action === 'bell') toggle('ui-bell-pop', button);
        else if (action === 'me') toggle('ui-me-pop', button);
        else if (action === 'fab') toggle('ui-fab-pop', button);
        else if (action === 'logout') logout();
        else if (action === 'tour') startTour();
        else if (action === 'search-toggle') { const box = document.getElementById('ui-search'); box.classList.toggle('open'); document.getElementById('ui-search-input').focus(); }
        return;
      }
      if (!event.target.closest('.ui-pop') && !event.target.closest('.ui-search')) closeAll('');
    });
    document.addEventListener('input', event => {
      if (event.target && event.target.id === 'ui-search-input') showSearch(event.target.value);
    });
    document.addEventListener('keydown', event => {
      if (event.key === 'Escape') {
        const openPop = document.querySelector('.ui-topbar .ui-pop:not([hidden]), .ui-fab .ui-pop:not([hidden])');
        const owner = openPop && {'ui-bell-pop': 'ui-bell', 'ui-me-pop': 'ui-me'}[openPop.id];
        closeAll('');
        if (owner) document.getElementById(owner).focus();
        else if (openPop) { const fab = document.querySelector('.ui-fab > button'); if (fab) fab.focus(); }
        const box = document.getElementById('ui-search-results'); if (box) box.hidden = true; }
      if (event.key === 'Enter' && event.target && event.target.id === 'ui-search-input') {
        const first = document.querySelector('#ui-search-results a');
        if (first) location.href = first.getAttribute('href');
      }
    });
  }

  function hideLegacyChrome() {
    // 舊版頁首與舊的身分切換列由這份功能列取代（改版期間的舊頁仍保留其內容）。
    document.querySelectorAll('.v56-header, .v56-bottom-nav, .official-main-header, [data-legacy-shell]').forEach(node => { node.hidden = true; });
    document.body.classList.add('ui-shell-on');
  }

  async function load() {
    try {
      const response = await fetch('/api/auth/profile', {credentials: 'same-origin', cache: 'no-store'});
      const data = response.ok ? await response.json() : null;
      if (data && data.authenticated && data.user) {
        state.user = data.user;
        state.permissions = new Set(Array.isArray(data.user.permissions) ? data.user.permissions : []);
      }
    } catch (error) { /* stay signed out */ }
    if (!state.area && state.user) state.area = state.user.preferredArea || 'internal';
    render();
    if (!state.user) { global.dispatchEvent(new CustomEvent('ui:signed-out')); return; }
    try {
      const response = await fetch('/api/training-command-center', {credentials: 'same-origin'});
      const data = response.ok ? await response.json() : null;
      if (data) {
        state.todos = Array.isArray(data.items) ? data.items : [];
        state.counts = data.counts || {};
        if (typeof data.pgyLearner === 'boolean') state.user.pgyLearner = data.pgyLearner;
        render();
        global.dispatchEvent(new CustomEvent('ui:todos', {detail: {items: state.todos, counts: state.counts, nextAction: data.nextAction, nextTeacherAction: data.nextTeacherAction, pgyLearner: Boolean(state.user.pgyLearner), user: state.user}}));
      }
    } catch (error) { /* bell stays empty */ }
  }

  function readPlace() {
    const body = document.body;
    if (!body) return;
    state.area = body.dataset.uiArea || state.area;
    state.group = body.dataset.uiGroup || state.group;
    if (body.dataset.uiCrumbs) {
      try { state.crumbs = JSON.parse(body.dataset.uiCrumbs); } catch (error) { state.crumbs = null; }
    }
  }

  function setPlace(place = {}) {
    if (place.area !== undefined) state.area = place.area;
    if (place.group !== undefined) state.group = place.group;
    if (place.crumbs !== undefined) state.crumbs = place.crumbs;
    render();
  }

  function start() {
    readPlace();
    hideLegacyChrome();
    bind();
    render();
    load();
  }

  global.UiShell = Object.freeze({
    setPlace, toast, startTour,
    user: () => state.user,
    can: name => state.permissions.has(name),
    isTeacher, isAdmin,
    groups: () => ({...GROUPS}),
    todoHref,
    findFunctions
  });

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start, {once: true});
  else start();
})(window);
