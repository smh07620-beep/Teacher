/* 舊學習畫面（/system 閱讀器、考試）與新頁面之間的橋（2026-12 改版過渡期）。
 *
 * - 從課程頁點進來的（?from=course&courseId=…）：關掉閱讀器／影片就回到課程頁；
 *   課程頁會判斷是不是該直接去考試。
 * - 頂部功能列的路徑顯示「首頁 › 組別 › 回課程」，考完試隨時點得回去。
 * 只聽舊畫面已經發出的事件（teacher:reader-changed、teacher:media-changed），不改舊程式。
 */
(function () {
  'use strict';

  const params = new URLSearchParams(location.search);
  const courseId = params.get('courseId') || '';
  const fromCourse = params.get('from') === 'course' && courseId;
  const area = params.get('area') || 'internal';
  const group = params.get('group') || 'grpBio';
  const coursePage = `/c/${encodeURIComponent(courseId)}`;

  function placeCrumbs() {
    if (!window.UiShell || !courseId) return;
    const groups = window.UiShell.groups();
    window.UiShell.setPlace({area, group, crumbs: [['首頁', '/'], [groups[group] || '組別', `/g/${encodeURIComponent(group)}?area=${encodeURIComponent(area)}`], ['回課程', coursePage]]});
  }

  function onClosed(event) {
    if (!fromCourse || !event.detail || event.detail.open !== false) return;
    location.href = `${coursePage}?after=reader`;
  }

  document.body.dataset.uiArea = area;
  document.body.dataset.uiGroup = group;
  window.addEventListener('teacher:reader-changed', onClosed);
  window.addEventListener('teacher:media-changed', onClosed);
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', () => setTimeout(placeCrumbs, 0), {once: true});
  else setTimeout(placeCrumbs, 0);
})();
