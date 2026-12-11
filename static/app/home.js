/* 首頁（2026-12 改版）——這一頁的唯一擁有者。
 * 由上到下：今天的第一件事 → 我的待辦（含教學待辦）→ 訓練護照（PGY 才有）→ 瀏覽其他組別 → 最近更新（收合）。
 * 待辦資料由 shell.js 讀一次後以 ui:todos 事件送來，這裡不重複呼叫。
 */
(function () {
  'use strict';

  const $ = id => document.getElementById(id);
  const esc = value => String(value == null ? '' : value).replace(/[&<>"']/g, ch => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[ch]));
  const href = item => (window.UiShell ? window.UiShell.todoHref(item) : '/');

  function tone(item) {
    if (item.overdue) return ['late', '逾期'];
    if (item.persona === 'teacher') return ['wait', '教學待辦'];
    if (item.status === 'remediation') return ['late', '未通過'];
    if (Number(item.resumeProgress || 0) > 0 || /\d+\/\d+/.test(item.detail || '') && !/^教材 0\//.test(item.detail || '')) return ['doing', '進行中'];
    return ['new', item.kind === 'exam' ? '考試' : '待完成'];
  }

  function pickFirst(detail) {
    const items = detail.items || [];
    const late = items.find(item => item.overdue);
    return late || detail.nextAction || detail.nextTeacherAction || items[0] || null;
  }

  function renderFirst(detail) {
    const first = pickFirst(detail);
    const box = $('home-first');
    if (!first) {
      $('hm-first-kicker').textContent = '今天的第一件事';
      $('hero-title').textContent = '目前沒有待辦，做得好';
      $('hm-first-detail').textContent = '想多學一點，可以往下瀏覽各組的課程與參考資料。';
      const go = $('hm-first-go');
      go.textContent = '瀏覽課程 ↓';
      go.href = '#groups';
      return;
    }
    const [toneName] = tone(first);
    box.dataset.tone = toneName;
    $('hm-first-kicker').textContent = first.overdue ? '今天的第一件事・已逾期' : '今天的第一件事';
    $('hero-title').textContent = first.title || '待處理項目';
    $('hm-first-detail').textContent = [first.statusLabel, first.detail, first.dueAt ? `期限 ${String(first.dueAt).slice(0, 10)}` : ''].filter(Boolean).join('・');
    const go = $('hm-first-go');
    go.textContent = `${first.actionLabel || '開始'} →`;
    go.href = href(first);
  }

  function renderTodos(detail) {
    const items = detail.items || [];
    const section = $('home-todos');
    section.hidden = !items.length;
    if (!items.length) return;
    $('hm-todo-count').textContent = `${items.length} 項`;
    $('hm-todo-list').innerHTML = items.slice(0, 8).map(item => {
      const [toneName, label] = tone(item);
      const progress = Number(item.resumeProgress || 0);
      return `<li><a href="${esc(href(item))}"><span class="ui-status ui-status-${toneName}">${esc(label)}</span>
        <span class="hm-todo-main"><b>${esc(item.title || '待處理項目')}</b><span class="ui-small ui-muted">${esc([item.detail, item.dueAt ? `期限 ${String(item.dueAt).slice(0, 10)}` : ''].filter(Boolean).join('・'))}</span>
        ${progress > 0 ? `<div class="ui-progress"><i class="pg-w-${Math.min(100, Math.round(progress / 5) * 5)}"></i></div>` : ''}</span>
        <span class="ui-btn">${esc(item.actionLabel || '前往')}</span></a></li>`;
    }).join('') + (items.length > 8 ? `<li class="ui-small ui-muted">另有 ${items.length - 8} 項，可從右上角鈴鐺查看</li>` : '');
  }

  function renderPassport(detail) {
    $('home-passport').hidden = !detail.pgyLearner;
    $('hm-passport-go').href = '/passport';
  }

  function setArea(area) {
    document.querySelectorAll('.hm-switch button').forEach(button => button.setAttribute('aria-pressed', String(button.dataset.area === area)));
    document.querySelectorAll('#hm-groups a').forEach(link => {
      const only = link.dataset.onlyArea;
      link.hidden = Boolean(only && only !== area);
      link.href = `/g/${link.dataset.group}?area=${area}`;
    });
  }

  let latestLoaded = false;
  async function loadLatest() {
    if (latestLoaded) return;
    latestLoaded = true;
    const list = $('hm-latest-list');
    try {
      const responses = await Promise.all(['internal', 'pgy'].map(area => fetch(`/api/slides?area=${area}&view=learner`, {credentials: 'same-origin'}).then(r => (r.ok ? r.json() : [])).catch(() => [])));
      const all = responses.flat().filter(item => item && item.id).sort((a, b) => String(b.dateAdded || '').localeCompare(String(a.dateAdded || ''))).slice(0, 6);
      list.innerHTML = all.length
        ? all.map(item => `<li><a href="${item.courseId ? `/c/${encodeURIComponent(item.courseId)}` : `/g/${encodeURIComponent(item.group || 'grpBio')}?area=${encodeURIComponent(item.area || 'internal')}&tab=ref`}"><span>${esc(item.title || item.filename || '教材')}</span><span class="ui-small ui-muted">${esc(String(item.dateAdded || '').slice(0, 10))}</span></a></li>`).join('')
        : '<li class="ui-empty ui-small">最近沒有新的教材</li>';
    } catch (error) {
      list.innerHTML = '<li class="ui-empty ui-small">讀取失敗，請稍後再試</li>';
    }
  }

  window.addEventListener('ui:todos', event => {
    const detail = event.detail || {};
    renderFirst(detail);
    renderTodos(detail);
    renderPassport(detail);
    const asked = new URLSearchParams(location.search).get('area');
    if (asked === 'pgy' || asked === 'internal') setArea(asked);
    else if (detail.user && detail.user.preferredArea === 'pgy') setArea('pgy');
  });
  window.addEventListener('ui:signed-out', () => {
    $('hero-title').textContent = '今天的學習，從這裡開始';
  });
  document.addEventListener('click', event => {
    const button = event.target.closest('.hm-switch button');
    if (button) setArea(button.dataset.area);
  });
  const startArea = new URLSearchParams(location.search).get('area');
  if (startArea === 'pgy' || startArea === 'internal') setArea(startArea);
  $('home-latest').addEventListener('toggle', event => { if (event.target.open) loadLatest(); });
})();
