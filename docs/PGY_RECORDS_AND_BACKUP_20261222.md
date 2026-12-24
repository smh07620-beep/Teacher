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

## 提醒、待辦與評核參考資料
- `POST /api/progress/remind {courseId, username}`：由伺服器依進度判斷提醒學員或該組評核老師；同一對象一天一次；
  寫入 `learning_reminders`、稽核紀錄，並寄 Email 給有填信箱且開啟通知的人。
- 首頁待辦與每日 Email 新增 `pgy_step`（學員：填討論紀錄、確認評核結果）與 `pgy`（老師：待評核、待安排重評）。
- `GET /api/pgy/course-records/context`：評核頁右側的考試答錯題與歷次評核，限本組臨床教師／組長。
- `teacher_app/common/bulk.py`：進度表與待評核清單在同一次請求內，相同的讀取只查一次資料庫。

## 評核相片與語音輸入
- DOPS／mini-CEX 可附最多 3 張相片，存在目前的教材空間；資料表 `pgy_record_photos`，檔案與資料都納入每日 MEGA 備份。
  伺服器重新編碼（去除拍攝地點），長邊最多 1600。`GET /api/pgy/course-records/photos/<id>` 檢查權限後才給短效連結。
- Word 範本新增欄位 `{photos}`；範本沒有這個欄位時，匯出壓縮檔的「相片」資料夾另附檔案。
- `static/app/voice.js`：瀏覽器內建語音辨識（zh-TW），用在評核回饋與討論紀錄；不支援的瀏覽器不顯示按鈕，網站不接收也不保存錄音。

## 2026-12-24：跨領域評核、評鑑資料打包、課程回饋
- 新步驟 `ipe`（`WRITE_KINDS`：學員先寫、教師再評）。權重 `RATING_WEIGHTS`：溝通 30、專業 30、心得反思 20、學習態度與團隊 20；
  總分＝各項（分數÷5×權重）相加，80 分及格。學員用同一個 `/discussion` 端點，body 帶 `kind: "ipe"`。
- Word 範本新增 `{rating1}`～`{rating6}`（1～5 分）與 `{points1}`～`{points6}`（換算後得分）。
- 訓練計畫「教學與考核紀錄」欄出現「跨領域」或「IPE」就自動帶入這個步驟。
- `GET /api/progress/review-package.zip?area=&group=&from=&to=`：總表 Excel、該年度訓練計畫、期間內每份評核表；唯讀並寫入稽核紀錄。
- 課程頁完課後可點選回饋（1～5）；學員進度表的課程名稱下方顯示平均與份數，不顯示姓名與留言。
- 申論題批改：臨床教師與組長相同，限自己組別，不能批改自己的考卷。
