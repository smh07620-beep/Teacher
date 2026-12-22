# 教材動畫播放（2026-12-22）

老師不用設定、不用重傳教材，Worker 也不用更新。適用已轉成頁面圖片的教材（R2 或本機儲存）。

- 重點逐條出現、標亮正在講的項目、流程圖逐格點亮、講到圖片時放大、翻頁轉場。
- 有 AI 逐頁語音或老師旁白翻頁時間表：跟著聲音走。沒有旁白或關聲音：翻到新頁約 2 秒內依序出現。
- 點投影片、按暫停、講完、關閉動畫：立刻顯示全部。系統設定「減少動態效果」的人預設關閉。
- AI 語音字幕：核准講稿依每頁講解時間分配；講稿在語音產生後又改過就不顯示。
- 播放列新增暫停／繼續、倒退 10 秒、速度（0.75～1.5 倍），改排在頁尾上方，全螢幕也看得到。

## 技術
- `teacher_app/materials/reader_motion.py`：用 Pillow 分析頁面圖片，結果存 `material_motion_layouts`（可重算，不備份）。
  漸層背景、滿版照片、內容太瑣碎（超過 14 項，例如大表格）的頁面不做動畫。
- `GET /api/materials/<id>/motion`：第一次開啟回 202 並在背景分析，之後讀快取；教材換版自動重算。規則改變時把 `RULES` 加一。
- `GET /api/materials/<id>/narration-captions`。
- `static/reader-motion.js` 只負責畫面；進度由 `learner-narration-1100.js` 發出 `teacher:narration-progress`。
