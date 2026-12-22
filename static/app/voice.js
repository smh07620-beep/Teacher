/* 語音輸入（共用元件，2026-12-22）。
 * 用法：在 <textarea id="x"> 旁放 UiVoice.button('x')，按一下開始、再按一下停止；文字接在原內容後面，可再修改。
 * 使用瀏覽器內建的語音辨識；瀏覽器不支援時不顯示按鈕（手機可改用鍵盤上的麥克風）。
 * 辨識時的聲音由瀏覽器廠商處理，不經過本網站，也不存錄音。
 */
(function (global) {
  'use strict';

  const Recognition = global.SpeechRecognition || global.webkitSpeechRecognition;
  let current = null;

  function stop() {
    if (!current) return;
    const {recognition} = current;
    current.wanted = false;
    try { recognition.stop(); } catch (error) { /* 已停止 */ }
  }

  function setState(session, on, message) {
    if (!session.button.isConnected) return;
    session.button.setAttribute('aria-pressed', String(on));
    session.button.textContent = on ? '■ 停止語音' : '🎤 語音輸入';
    const note = session.button.parentElement.querySelector('[data-voice-note]');
    if (note && message !== undefined) note.textContent = message;
  }

  function start(button) {
    const field = document.getElementById(button.dataset.voiceFor);
    if (!field) return;
    const recognition = new Recognition();
    const session = {recognition, button, field, wanted: true};
    recognition.lang = 'zh-TW';
    recognition.continuous = true;
    recognition.interimResults = true;
    let base = field.value;
    recognition.onresult = event => {
      if (session.edited) return;
      let settled = '';
      let interim = '';
      for (let i = 0; i < event.results.length; i += 1) {
        if (event.results[i].isFinal) settled += event.results[i][0].transcript;
        else interim += event.results[i][0].transcript;
      }
      const limit = field.maxLength > 0 ? field.maxLength : Infinity;
      field.value = (base + (base && !/[\s，。！？、；：]$/.test(base) ? '，' : '') + settled + interim).slice(0, limit);
      field.dispatchEvent(new Event('input', {bubbles: true}));
    };
    recognition.onerror = event => {
      const text = {
        'not-allowed': '麥克風沒有開啟權限，請在瀏覽器網址列旁允許麥克風',
        'service-not-allowed': '這個瀏覽器不開放語音輸入，可改用手機鍵盤上的麥克風',
        'audio-capture': '找不到麥克風',
        network: '語音辨識需要網路，請稍後再試'
      }[event.error];
      if (text) { session.wanted = false; session.message = text; }
    };
    recognition.onend = () => {
      // 停頓太久瀏覽器會自己結束；使用者還沒按停止就接著聽。
      if (session.wanted && field.isConnected) {
        base = field.value;
        try { recognition.start(); return; } catch (error) { /* 往下收尾 */ }
      }
      if (current === session) current = null;
      setState(session, false, session.message || '已停止，可直接修改文字');
    };
    current = session;
    try {
      recognition.start();
      setState(session, true, '聆聽中…請勿說出病人姓名或病歷號');
    } catch (error) {
      current = null;
      setState(session, false, '語音輸入無法啟動，請再按一次');
    }
  }

  document.addEventListener('click', event => {
    const button = event.target.closest('[data-voice-for]');
    if (!button) return;
    const same = current && current.button === button;
    stop();
    if (!same) start(button);
  });
  document.addEventListener('submit', stop, true);
  // 邊聽邊自己打字：以手動修改的內容為準，語音先停下來，不覆蓋。
  document.addEventListener('input', event => {
    if (current && event.isTrusted && event.target === current.field) { current.edited = true; stop(); }
  });

  global.UiVoice = {
    supported: Boolean(Recognition),
    stop,
    button: id => (Recognition
      ? `<div class="ui-voice"><button type="button" class="ui-btn" data-voice-for="${id}" aria-pressed="false">🎤 語音輸入</button><span class="ui-small ui-muted" role="status" data-voice-note></span></div>`
      : '')
  };
})(window);
