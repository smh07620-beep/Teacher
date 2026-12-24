/* 評核簽章（2026-12 改版）——這一頁的唯一擁有者。
 * 網址：/evaluate
 * 臨床教師的待評核清單：討論紀錄（給分＋回饋）、DOPS／mini-CEX／IPE（逐項 1～5 分），
 * 未達 80 分的紀錄可「安排重評」。手機版：清單卡片 → 單張評核；電腦版：左清單、右評核表。
 * 送出後自動跳下一位。學員在課程頁按「我已閱讀，確認」即為學員簽章。
 */
(function () {
  'use strict';

  const main = document.getElementById('main');
  const esc = value => String(value == null ? '' : value).replace(/[&<>"']/g, ch => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[ch]));
  const state = {items: [], hints: {}, passing: 80, criticalMin: 3, current: 0, message: '', context: {}};
  const key = item => `${item.courseId}|${item.learner}|${item.kind}`;

  const MAX_PHOTOS = 3;
  let photos = [];

  // 先在手機上縮小再上傳：原始相片常有 5～10 MB，縮成長邊 1600 就夠看清楚。
  async function shrink(file) {
    const url = URL.createObjectURL(file);
    try {
      const image = new Image();
      image.src = url;
      await image.decode();
      const scale = Math.min(1, 1600 / Math.max(image.naturalWidth, image.naturalHeight));
      const canvas = document.createElement('canvas');
      canvas.width = Math.round(image.naturalWidth * scale);
      canvas.height = Math.round(image.naturalHeight * scale);
      canvas.getContext('2d').drawImage(image, 0, 0, canvas.width, canvas.height);
      return canvas.toDataURL('image/jpeg', 0.82);
    } finally { URL.revokeObjectURL(url); }
  }

  function drawPhotos() {
    const box = main.querySelector('[data-ev-photos]');
    if (box) box.innerHTML = photos.map((src, i) => `<figure><img src="${src}" alt="待送出的相片 ${i + 1}"><button type="button" class="ui-btn" data-ev-photo-remove="${i}">移除</button></figure>`).join('');
  }

  function listCard(item, index) {
    const tag = item.needs === 'reassess' ? '<span class="ui-status ui-status-late">未達標</span>' : '<span class="ui-status ui-status-wait">待評核</span>';
    return `<li><button type="button" class="ev-item" data-ev-pick="${index}" aria-current="${index === state.current}">
        <b>${esc(item.learnerName)}</b><span class="ui-small ui-muted">${esc(item.empId)}・${esc(item.courseTitle)}</span>
        <span class="ui-small">${esc(item.label)} ${tag}</span>
      </button></li>`;
  }

  function ratingRow(name, index, critical, weight) {
    const options = [1, 2, 3, 4, 5].map(value => `<label class="ev-rate"><input type="radio" name="r${index}" value="${value}" required><span>${value}</span></label>`).join('');
    return `<fieldset class="ev-row"><legend>${index + 1}. ${esc(name)}${weight ? `（占 ${esc(weight)}%）` : ''}${critical ? ` <span class="ui-status ui-status-late">關鍵項目</span>` : ''}</legend><div class="ev-rates">${options}</div><span class="ui-small ui-muted" data-ev-hint="${index}">請點 1～5 分</span></fieldset>`;
  }

  function form(item) {
    if (!item) return '<div class="ui-card ui-empty"><h2>目前沒有待評核的學員</h2><p class="ui-sub">學員通過考試、送出討論紀錄後，會自動出現在這裡。</p></div>';
    const record = item.record || {};
    if (item.needs === 'reassess') {
      return `<section class="ui-card ui-stack">
          <h2>${esc(item.learnerName)}・${esc(item.label)}</h2>
          <p>上次 ${esc(item.failReason || `${record.score} 分，未達標`)}。</p>
          ${record.teacherFeedback ? `<p class="ui-small"><b>當時回饋：</b>${esc(record.teacherFeedback)}</p>` : ''}
          <p class="ui-small ui-muted">安排重評會產生新的一次評核；這次不合格的紀錄會保留，輸出時一起列出。${item.kind === 'discussion' || item.kind === 'ipe' ? '會請學員重寫。' : ''}</p>
          <button class="ui-btn ui-btn-primary" type="button" data-ev-reassess="${esc(record.id)}">安排重評</button>
        </section>`;
    }
    const body = item.kind === 'discussion'
      ? `<div class="ev-learner"><b>學員寫的討論內容與心得</b><p>${esc(record.learnerText || '')}</p></div>
         <label class="ev-field">成績（0～100，${state.passing} 分及格）<input name="score" type="number" min="0" max="100" required inputmode="numeric"></label>`
      : (item.kind === 'ipe' ? `<div class="ev-learner"><b>學員寫的參與過程與心得反思</b><p>${esc(record.learnerText || '')}</p></div>` : '') + ((item.criticalItems || []).length ? `<p class="ui-small ui-muted">標「關鍵項目」的低於 ${state.criticalMin} 分，總分再高也不通過。</p>` : '') + item.items.map((name, index) => ratingRow(name, index, (item.criticalItems || []).includes(name), (item.weights || [])[index])).join('') + `<p class="ui-small" data-ev-total>總分：— </p>`;
    return `<form class="ui-card ui-stack" data-ev-form>
        <h2>${esc(item.learnerName)}・${esc(item.label)}</h2>
        <p class="ui-small ui-muted">${esc(item.empId)}・${esc(item.courseTitle)}${record.attempt > 1 ? `・第 ${esc(record.attempt)} 次評核` : ''}</p>
        ${body}
        <label class="ev-field">意見回饋${item.kind === 'discussion' ? '' : '（選填）'}<textarea id="ev-feedback" name="feedback" rows="4" maxlength="4000"${item.kind === 'discussion' ? ' required' : ''}></textarea></label>
        ${window.UiVoice.button('ev-feedback')}
        ${item.kind === 'discussion' ? '' : `<div class="ev-field"><span>評核相片（選填，最多 ${MAX_PHOTOS} 張）</span>
          <label class="ui-btn">加入相片<input type="file" accept="image/*" multiple hidden data-ev-photo></label>
          <span class="ui-small ui-muted" role="status" data-ev-photo-note>請勿拍到病人姓名、病歷號或條碼；送出後不能更換。</span>
          <div class="ev-photos" data-ev-photos></div></div>`}
        <button class="ui-btn ui-btn-primary" type="submit">送出評核並看下一位</button>
      </form>`;
  }

  function render() {
    const item = state.items[state.current];
    window.UiVoice.stop();
    photos = [];
    main.innerHTML = `<div class="ui-stack">
        <section class="ui-card"><h1>評核簽章</h1><p class="ui-sub">共 ${state.items.length} 筆待處理。${esc(state.message)}</p></section>
        <div class="ev-layout">
          <nav aria-label="待評核清單"><ul class="ev-list">${state.items.map(listCard).join('')}</ul></nav>
          <div>${form(item)}</div>
          ${item ? `<aside class="ui-card ui-stack" aria-label="學員參考資料" data-ev-context>${contextPanel(item)}</aside>` : ''}
        </div>
      </div>`;
    if (window.UiShell) window.UiShell.setPlace({crumbs: [['首頁', '/'], ['評核簽章']]});
    if (item) loadContext(item);
  }

  // 右側參考資料：考試答錯的題目、歷次評核。同一位學員同一門課只讀一次。
  const contextKey = item => `${item.courseId}|${item.learner}`;
  function contextPanel(item) {
    const data = state.context[contextKey(item)];
    if (!data) return '<h3>學員參考資料</h3><div class="ui-skel"></div>';
    if (data.error) return `<h3>學員參考資料</h3><p class="ui-small ui-muted">${esc(data.error)}</p>`;
    const exams = data.exams.map(x => `<li>${esc(x.date)}　${esc(x.title)}：<b>${esc(x.score)} 分</b></li>`).join('');
    const wrong = data.wrong.map(x => `<li><b>${esc(x.question)}</b><br>學員答：${esc(x.answer)}${x.correct ? `<br>正確：${esc(x.correct)}` : ''}</li>`).join('');
    const past = data.history.map(x => `<li>${esc(x.date)}　${esc(x.label)} 第 ${esc(x.attempt)} 次：<b>${esc(x.score)} 分</b>${x.passed ? '' : `（${esc(x.failReason)}）`}${x.feedback ? `<br>回饋：${esc(x.feedback)}` : ''}${(x.photos || []).map((url, i) => `　<a href="${esc(url)}" target="_blank" rel="noopener">相片 ${i + 1}</a>`).join('')}</li>`).join('');
    return `<h3>考試答錯的題目${data.wrongTotal ? `（${data.wrongTotal} 題）` : ''}</h3>
      ${wrong ? `<ol class="ev-notes ui-small">${wrong}</ol>` : `<p class="ui-small ui-muted">${exams ? '沒有答錯的題目' : '這門課沒有考試紀錄'}</p>`}
      ${exams ? `<h3>考試成績</h3><ul class="ev-notes ui-small">${exams}</ul>` : ''}
      <h3>歷次評核</h3>${past ? `<ul class="ev-notes ui-small">${past}</ul>` : '<p class="ui-small ui-muted">這是第一次評核</p>'}`;
  }
  async function loadContext(item) {
    const id = contextKey(item);
    if (state.context[id]) return;
    try {
      const response = await fetch(`/api/pgy/course-records/context?courseId=${encodeURIComponent(item.courseId)}&learner=${encodeURIComponent(item.learner)}`, {credentials: 'same-origin'});
      const data = await response.json();
      state.context[id] = response.ok ? data : {error: data.error || '讀取失敗'};
    } catch (error) { state.context[id] = {error: '參考資料讀取失敗，不影響評核'}; }
    // 只更新右側，老師正在填的評分不能被重畫。
    const box = main.querySelector('[data-ev-context]');
    const shown = state.items[state.current];
    if (box && shown && contextKey(shown) === id) box.innerHTML = contextPanel(shown);
  }

  function updateTotal(formEl) {
    const item = state.items[state.current];
    if (!item || !item.items.length) return;
    let sum = 0;
    let count = 0;
    item.items.forEach((_name, index) => {
      const picked = formEl.querySelector(`input[name="r${index}"]:checked`);
      const hint = formEl.querySelector(`[data-ev-hint="${index}"]`);
      if (picked) { sum += Number(picked.value) * ((item.weights || [])[index] || 100 / item.items.length); count += 1; if (hint) hint.textContent = (item.ratingHints || state.hints)[picked.value] || ''; }
    });
    const total = formEl.querySelector('[data-ev-total]');
    if (total && count === item.items.length) {
      const score = Math.round(sum / 5);
      const weak = item.items.filter((name, index) => (item.criticalItems || []).includes(name) && Number(formEl.querySelector(`input[name="r${index}"]:checked`).value) < state.criticalMin);
      const verdict = score < state.passing ? `未達 ${state.passing} 分` : (weak.length ? `不通過，關鍵項目「${weak.join('、')}」低於 ${state.criticalMin} 分` : '達標');
      total.textContent = `總分：${score} 分・${verdict}`;
    }
  }

  async function post(url, body) {
    const response = await fetch(url, {method: 'POST', credentials: 'same-origin', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body || {})});
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || '送出失敗，請再試一次');
    return data;
  }

  main.addEventListener('change', async event => {
    if (event.target.matches('[data-ev-photo]')) {
      const input = event.target;
      const note = main.querySelector('[data-ev-photo-note]');
      const files = Array.from(input.files || []);
      const room = MAX_PHOTOS - photos.length;
      let message = files.length > room ? `最多 ${MAX_PHOTOS} 張，多的沒有加入。` : '請勿拍到病人姓名、病歷號或條碼；送出後不能更換。';
      const target = photos;
      for (const file of files.slice(0, room)) {
        try { target.push(await shrink(file)); } catch (error) { message = '有相片無法讀取，請換一張（建議用 JPG 或 PNG）。'; }
      }
      input.value = '';
      if (note) note.textContent = message;
      if (target === photos) drawPhotos();
      return;
    }
    const formEl = event.target.closest('[data-ev-form]');
    if (formEl) updateTotal(formEl);
  });

  main.addEventListener('click', async event => {
    const removePhoto = event.target.closest('[data-ev-photo-remove]');
    if (removePhoto) { photos.splice(Number(removePhoto.dataset.evPhotoRemove), 1); drawPhotos(); return; }
    const pick = event.target.closest('[data-ev-pick]');
    if (pick) { state.current = Number(pick.dataset.evPick); render(); return; }
    const reassess = event.target.closest('[data-ev-reassess]');
    if (!reassess) return;
    reassess.disabled = true;
    try {
      await post(`/api/pgy/course-records/${encodeURIComponent(reassess.dataset.evReassess)}/reassess`);
      state.message = '已安排重評。';
      load();
    } catch (error) { reassess.disabled = false; window.alert(error.message); }
  });

  main.addEventListener('submit', async event => {
    const formEl = event.target.closest('[data-ev-form]');
    if (!formEl) return;
    event.preventDefault();
    const item = state.items[state.current];
    const body = {courseId: item.courseId, learner: item.learner, kind: item.kind, recordId: (item.record || {}).id || '', feedback: formEl.elements.feedback.value};
    if (item.kind === 'discussion') body.score = Number(formEl.elements.score.value);
    if (item.kind !== 'discussion' && photos.length) body.photos = photos;
    if (item.kind !== 'discussion') body.ratings = item.items.map((_n, index) => ({rating: Number((formEl.querySelector(`input[name="r${index}"]:checked`) || {}).value || 0)}));
    const button = formEl.querySelector('button[type="submit"]');
    button.disabled = true;
    try {
      const result = await post('/api/pgy/course-records/evaluate', body);
      state.message = `已送出 ${item.learnerName} 的${item.label}：${result.passed ? `${result.score} 分` : `${result.failReason}，可安排重評`}。`;
      load(key(item));
    } catch (error) { button.disabled = false; window.alert(error.message); }
  });

  async function load(doneKey) {
    try {
      const response = await fetch('/api/pgy/course-records/pending', {credentials: 'same-origin'});
      if (response.status === 401) { location.href = '/login?next=%2Fevaluate'; return; }
      const data = await response.json().catch(() => ({}));
      if (!response.ok) { main.innerHTML = `<div class="ui-card ui-empty"><h2>${esc(data.error || '無法開啟')}</h2><a class="ui-btn" href="/">回首頁</a></div>`; return; }
      state.items = data.items || [];
      state.context = {};
      state.hints = data.ratingHints || {};
      state.passing = data.passingScore || 80;
      state.criticalMin = data.criticalMin || 3;
      const stay = doneKey ? state.items.findIndex(item => key(item) === doneKey && item.needs === 'reassess') : -1;
      state.current = stay >= 0 ? stay : Math.min(state.current, Math.max(0, state.items.length - 1));
      if (doneKey && stay < 0) state.current = 0;
      render();
    } catch (error) {
      main.innerHTML = '<div class="ui-card ui-empty"><h2>讀取失敗</h2><p class="ui-sub">請重新整理頁面。</p></div>';
    }
  }

  load();
})();
