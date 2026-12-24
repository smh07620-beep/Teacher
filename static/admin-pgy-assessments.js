/* PGY 評核表 Word 範本（討論紀錄、DOPS、mini-CEX、IPE）的上傳與刪除。 */
(() => {
  'use strict';

  let pendingTemplateType = '';

  // 與後端 PGY_ASSESSMENT_TYPES 一致。
  const TEMPLATES = {discussion: '討論紀錄表', dops: '實作評核 DOPS', mini_cex: '實作評核 mini-CEX', ipe: '跨領域評核 IPE'};

  async function renderTemplates() {
    const box = document.getElementById('admin-pgy-template-list');
    if (!box) return;
    box.innerHTML = '<p class="text-xs text-slate-400">讀取範本中…</p>';
    try {
      const response = await fetch('/api/pgy-assessment-templates');
      const list = await response.json();
      box.innerHTML = Object.keys(TEMPLATES).map(type => {
        const template = list.find(item => item.templateType === type);
        const title = TEMPLATES[type];
        return `<div class="border border-indigo-100 rounded-xl p-3 bg-white"><div class="font-black text-sm text-slate-800">${escapeHtml(title)}</div><div class="text-xs text-slate-500 mt-1">${template ? '✅ ' + escapeHtml(template.filename) : '尚未上傳 Word/PDF 範本'} · 僅接受有效 DOCX/PDF，大小上限由後端檢查</div><div class="flex flex-wrap gap-2 mt-3"><button data-csp-click="adminTriggerPgyTemplateUpload('${type}')" class="text-xs bg-indigo-700 text-white px-3 py-1.5 rounded-lg">⬆️ ${template ? '重新上傳' : '上傳範本'}</button>${template ? `<a href="/api/pgy-assessment-templates/${type}/download" target="_blank" class="text-xs border border-indigo-200 px-3 py-1.5 rounded-lg">⬇️ 開啟／下載</a><button data-csp-click="adminDeletePgyTemplate('${type}')" class="text-xs border border-slate-200 text-slate-500 hover:text-rose-700 px-2 py-1.5 rounded-lg">更多：刪除</button>` : ''}</div></div>`;
      }).join('');
    } catch (error) {
      box.innerHTML = `<p class="text-xs text-rose-500">${escapeHtml(error.message)}</p>`;
    }
  }

  function triggerTemplateUpload(type) {
    pendingTemplateType = type;
    document.getElementById('admin-pgy-template-upload-input')?.click();
  }

  async function uploadTemplate(event) {
    const input = event.target;
    const file = input.files[0];
    input.value = '';
    const type = pendingTemplateType;
    pendingTemplateType = '';
    if (!file || !type) return;
    const formData = new FormData();
    formData.append('file', file);
    const response = await fetch(`/api/pgy-assessment-templates/${type}`, {method:'POST',  body:formData});
    const result = await response.json().catch(() => ({}));
    if (!response.ok) { alert('❌ ' + (result.error || '上傳失敗')); return; }
    alert(`✅ 範本檢查通過並已上傳（${result.validation?.kind?.toUpperCase?.() || '檔案'}，${Math.round((result.validation?.sizeBytes || 0) / 1024)} KB）`);
    await renderTemplates();
  }

  async function deleteTemplate(type) {
    if (!confirm('確定刪除此 PGY 評量範本？')) return;
    const response = await fetch(`/api/pgy-assessment-templates/${type}`, {method:'DELETE', });
    if (!response.ok) { alert('刪除失敗'); return; }
    await renderTemplates();
  }

  document.getElementById('admin-pgy-template-upload-input')?.addEventListener('change', uploadTemplate);

  window.renderAdminPgyTemplates = renderTemplates;
  window.adminTriggerPgyTemplateUpload = triggerTemplateUpload;
  window.adminDeletePgyTemplate = deleteTemplate;
})();
