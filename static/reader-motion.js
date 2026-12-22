/* 教材動畫播放（2026-12-22）。#reader-motion-layer、#reader-motion-marks 與 #reader-motion-toggle 的唯一擁有者。
 *
 * 不產生影片檔：在投影片圖片上用同底色的遮片，把還沒講到的內容先蓋住，再依序掀開。
 *  - 有旁白：跟著聲音逐條出現、標亮正在講的那一項；講到圖片時輕輕放大
 *  - 沒旁白、關聲音、瀏覽器不讓自動播放：翻到新頁時約 2 秒內依序出現
 *  - 點一下投影片、按暫停、關閉動畫，或講完時，一律立刻顯示全部內容
 * 版面座標由 /api/materials/<id>/motion 提供；沒有座標的頁面照原樣顯示。
 * 聲音進度由 learner-narration-1100.js 以 teacher:narration-progress 事件送來，這裡不碰播放器。
 */
(function () {
  'use strict';

  const OFF_KEY = 'teacher.reader.motion.off';
  const HINT_KEY = 'teacher.reader.motion.hinted';
  const WAIT_FOR_VOICE = 1200;
  const state = {id: '', page: -1, builtPage: -1, pages: [], token: 0, seen: new Set(), voiced: false, items: [], covers: [], marks: [], shown: 0, mode: 'none', timers: []};

  const image = () => document.getElementById('slide-viewer-image');
  const stage = () => document.getElementById('slide-viewer-stage');
  const later = (fn, ms) => { state.timers.push(setTimeout(fn, ms)); };
  function stored(area, key) { try { return window[area].getItem(key); } catch (error) { return null; } }
  function store(area, key, value) { try { window[area].setItem(key, value); } catch (error) { /* 無痕視窗可能不允許 */ } }
  const calm = () => Boolean(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
  const saved = stored('localStorage', OFF_KEY);
  let enabled = saved === null ? !calm() : saved !== '1';

  function layer() {
    let node = document.getElementById('reader-motion-layer');
    if (!node && stage()) {
      node = document.createElement('div');
      node.id = 'reader-motion-layer';
      node.setAttribute('aria-hidden', 'true');
      const marks = document.createElement('div');
      marks.id = 'reader-motion-marks';
      marks.setAttribute('aria-hidden', 'true');
      stage().append(marks, node);
    }
    return node;
  }
  const marksLayer = () => document.getElementById('reader-motion-marks');
  const moving = () => [image(), layer(), marksLayer()].filter(Boolean);
  const dark = colour => [1, 3, 5].reduce((sum, at) => sum + parseInt(colour.slice(at, at + 2), 16), 0) < 330;

  function place() {
    const img = image();
    const node = layer();
    if (!img || !node) return;
    [node, marksLayer()].forEach(item => Object.assign(item.style, {left: `${img.offsetLeft}px`, top: `${img.offsetTop}px`, width: `${img.offsetWidth}px`, height: `${img.offsetHeight}px`}));
  }

  function unzoom() {
    [image(), document.getElementById('reader-motion-layer'), marksLayer()].forEach(node => { if (node) node.style.transform = ''; });
    if (stage()) stage().classList.remove('is-motion-zoom');
  }

  function clear() {
    state.timers.forEach(clearTimeout);
    Object.assign(state, {timers: [], items: [], covers: [], marks: [], shown: 0, mode: 'none'});
    const node = document.getElementById('reader-motion-layer');
    if (node) { node.textContent = ''; marksLayer().textContent = ''; }
    unzoom();
  }

  function showUntil(count) {
    while (state.shown < count && state.shown < state.covers.length) {
      state.covers[state.shown].classList.add('is-open');
      state.shown += 1;
    }
  }

  function showAll() {
    state.timers.forEach(clearTimeout);
    state.timers = [];
    showUntil(state.covers.length);
    focusOn(-1);
    if (state.mode !== 'none') state.mode = 'done';
  }

  // 標亮目前講到的項目；講到圖片時把圖片放大一點。
  function focusOn(index) {
    if (state.now === index) return;
    state.now = index;
    state.marks.forEach((mark, i) => mark.classList.toggle('is-now', i === index && state.items[i].k !== 'image'));
    unzoom();
    const item = state.items[index];
    const zoomed = Number((window.slideViewerState || {}).zoom || 1) !== 1;
    if (!item || item.k !== 'image' || zoomed || item.w * item.h > 0.6) return;
    const origin = `${(item.x + item.w / 2) * 100}% ${(item.y + item.h / 2) * 100}%`;
    stage().classList.add('is-motion-zoom');
    moving().forEach(node => { node.style.transformOrigin = origin; node.style.transform = 'scale(1.22)'; });
  }

  // 每一項分到的講解時間：字多的長一點，圖片固定給中等長度；最後 12% 留給全頁一起看。
  function starts() {
    const areas = state.items.filter(item => item.k !== 'image').map(item => item.w * item.h);
    const middle = areas.sort((a, b) => a - b)[Math.floor(areas.length / 2)] || 0.03;
    const weights = state.items.map(item => (item.k === 'image' ? middle * 1.6 : Math.max(middle * 0.5, Math.min(middle * 2.5, item.w * item.h))));
    const total = weights.reduce((sum, weight) => sum + weight, 0);
    let sum = 0;
    return weights.map(weight => { const at = 0.06 + 0.82 * (sum / total); sum += weight; return at; });
  }

  function quick() {
    if (state.mode !== 'waiting') return;
    state.mode = 'quick';
    const step = Math.min(300, 2000 / state.items.length);
    state.items.forEach((_item, index) => later(() => showUntil(index + 1), index * step));
    later(showAll, state.items.length * step + 50);
  }

  function build(turned) {
    clear();
    state.now = -1;
    state.builtPage = state.page;
    place();
    if (!enabled) return;
    if (turned && !calm()) {
      moving().forEach(node => {
        if (node.animate) node.animate([{opacity: 0.2, transform: `translateX(${turned * 18}px)`}, {opacity: 1, transform: 'none'}], {duration: 240, easing: 'ease-out'});
      });
    }
    const items = state.pages[state.page] || [];
    const again = state.seen.has(state.page);
    state.seen.add(state.page);
    // 沒有旁白時，看過的頁面不再重播動畫，方便來回查閱。
    if (!items.length || (again && !state.voiced)) return;
    state.items = items;
    const box = (item, name) => {
      const node = document.createElement('i');
      node.className = name;
      Object.assign(node.style, {left: `${item.x * 100}%`, top: `${item.y * 100}%`, width: `${item.w * 100}%`, height: `${item.h * 100}%`});
      return node;
    };
    const holder = layer();
    items.forEach(item => {
      const mark = box(item, 'rm-mark');
      const cover = box(item, 'rm-cover');
      cover.style.background = item.c;
      state.marks.push(mark);
      state.covers.push(cover);
      if (dark(item.c)) mark.classList.add('on-dark');
      (dark(item.c) ? holder : marksLayer()).append(mark);
      holder.append(cover);
    });
    state.starts = starts();
    state.mode = 'waiting';
    later(quick, state.voiced ? WAIT_FOR_VOICE : 350);
    hint();
  }

  function hint() {
    if (stored('sessionStorage', HINT_KEY)) return;
    store('sessionStorage', HINT_KEY, '1');
    const note = document.createElement('div');
    note.className = 'reader-motion-hint';
    note.setAttribute('role', 'status');
    note.textContent = '✨ 重點會逐條出現；點一下投影片可直接看全部，下方可關閉動畫';
    stage().appendChild(note);
    setTimeout(() => note.remove(), 6000);
  }

  function toggleButton() {
    const has = state.pages.some(items => items.length);
    let button = document.getElementById('reader-motion-toggle');
    if (!button && has) {
      const anchor = document.getElementById('reader-pages-btn');
      if (!anchor) return;
      button = document.createElement('button');
      button.type = 'button';
      button.id = 'reader-motion-toggle';
      button.className = 'teaching-secondary';
      button.addEventListener('click', () => {
        enabled = !enabled;
        store('localStorage', OFF_KEY, enabled ? '0' : '1');
        if (enabled) { state.seen.delete(state.page); build(0); } else clear();
        toggleButton();
      });
      anchor.after(button);
    }
    if (!button) return;
    button.hidden = !has;
    button.setAttribute('aria-pressed', String(enabled));
    button.textContent = enabled ? '✨ 動畫開' : '動畫關';
  }

  // 第一次開啟時伺服器要先分析頁面；這次先照原樣看，算好後從下一頁開始有動畫。
  async function load(id, attempt) {
    const token = state.token;
    try {
      const response = await fetch(`/api/materials/${encodeURIComponent(id)}/motion`, {credentials: 'same-origin'});
      const data = await response.json();
      if (token !== state.token || !response.ok) return;
      if (!data.ready) {
        if (attempt < 3) setTimeout(() => { if (token === state.token) load(id, attempt + 1); }, [4000, 12000, 30000][attempt]);
        return;
      }
      state.pages = data.pages || [];
      toggleButton();
      if (attempt === 0 && state.builtPage === state.page) { state.seen.delete(state.page); build(0); }
    } catch (error) { /* 沒有動畫不影響閱讀 */ }
  }

  function bindOnce() {
    const img = image();
    if (!img || img.dataset.motionReady) return;
    img.dataset.motionReady = '1';
    img.addEventListener('load', () => {
      if (!state.id) return;
      // 全螢幕換大圖也會觸發 load：同一頁只重新對位，不重播。
      if (state.builtPage === state.page) { place(); return; }
      build(state.builtPage < 0 ? 0 : (state.page > state.builtPage ? 1 : -1));
    });
    img.addEventListener('click', showAll);
    if (window.ResizeObserver) new ResizeObserver(place).observe(img);
  }

  window.addEventListener('teacher:reader-changed', event => {
    const detail = event.detail || {};
    if (!detail.open || (window.slideViewerState || {}).readerMode === 'document') {
      state.token += 1;
      clear();
      Object.assign(state, {id: '', page: -1, builtPage: -1, pages: [], voiced: false, seen: new Set()});
      toggleButton();
      return;
    }
    bindOnce();
    const id = String(detail.materialId || '');
    const page = Number(detail.page || 1) - 1;
    if (id !== state.id) {
      state.token += 1;
      clear();
      Object.assign(state, {id, builtPage: -1, pages: [], voiced: false, seen: new Set()});
      const material = (window.cachedSlidesList || []).find(item => String(item.id) === id);
      state.voiced = Boolean(material && material.narration);
      load(id, 0);
    }
    if (page !== state.page) unzoom();
    state.page = page;
  });

  window.addEventListener('teacher:narration-progress', event => {
    const voice = event.detail || {};
    if (String(voice.materialId) !== state.id || Number(voice.page) !== state.page || state.builtPage !== state.page) return;
    if (voice.done || !voice.playing) {
      if (state.mode === 'voice') showAll();
      return;
    }
    if (!enabled || !state.items.length) return;
    state.voiced = true;
    if (state.mode === 'waiting') {
      state.timers.forEach(clearTimeout);
      state.timers = [];
      state.mode = 'voice';
    }
    // 已經全部顯示的頁面（點過、暫停過）只繼續標亮，不再蓋回去。
    const reached = state.starts.filter(at => voice.ratio >= at).length;
    if (state.mode === 'voice') showUntil(reached);
    focusOn(voice.ratio > 0.92 ? -1 : reached - 1);
  });
})();
