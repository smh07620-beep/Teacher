# 2026-12-22：評核紀錄與備份修正

## 備份／還原
- `teacher_app/maintenance/backup.py` 的 `DEFAULT_TABLES` 補上評核紀錄、訓練計畫、教師簽名、考試設定等資料表；
  刻意不備份的列在 `EXCLUDED_TABLES`。`tests/test_backup_coverage_20261222.py` 強制新資料表二選一。
- 修正 PostgreSQL 還原：JSONB 欄位（例如考試作答）原本每列都寫入失敗且不報錯；現在以 JSON 綁定，
  每列有獨立 savepoint，失敗筆數回傳 `failedRows` 並顯示在「備份還原」頁。

## PGY 評核（`teacher_app/pgy/course_steps.py`）
- 關鍵項目 `CRITICAL_ITEMS` 低於 3 分一律不通過（DOPS：操作前準備與身分確認、安全與感染管制；mini-CEX：病人安全與專業態度）。
  已完成的舊紀錄不回頭改判。
- 討論紀錄重寫時 `attempt` 正確遞增。
- 新資料表 `pgy_discussion_drafts(course_id, learner_username, draft_text, updated_at)`；
  `POST /api/pgy/course/<course_id>/discussion-draft` 只存本人未送出的文字，送出後刪除。

## 逾期
- 課程頁、組別頁、進度表都改用指派時設定的期限（沒設才用課程結束日），並以台灣時間判斷。
- 進度表：等老師評核的課程逾期時顯示「等老師評核（已逾期）」，並列入「只看有問題的」。
