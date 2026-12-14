-- ════════════════════════════════════════════════════════════════════════════
-- YFS 訂單系統　營運 QA 手冊、SOP 檢索 使用情形（2026-12 簡報「同仁自己記、自己查」那一頁用）
--
-- 只讀：整支只有一個 SELECT，不新增、不修改、不刪除任何資料。
-- 輸出三欄：區塊、指標、數值。只有彙總數字，沒有人名、帳號、問題內容。
--
-- 怎麼執行：Supabase → SQL Editor → New query → 整份貼上 → Run。
-- 結果按 Export → Copy as markdown，整份貼回來。
-- 需要正式站是 2026-12-04 之後的版本（有 qa_、sop_ 開頭的表）。
-- ════════════════════════════════════════════════════════════════════════════
WITH
qa AS (
  SELECT id, BTRIM(COALESCE(created_by, '')) AS who, COALESCE(created_at, '') AS at
  FROM qa_entries WHERE COALESCE(removed, 0) = 0
),
qa_log AS (
  SELECT entry_id, action, BTRIM(COALESCE(operator, '')) AS who, COALESCE(created_at, '') AS at FROM qa_logs
),
qa_new_by_hand AS (                         -- 一筆一筆手動新增的（整批匯入的那一筆紀錄寫「整批匯入」）
  SELECT DISTINCT entry_id FROM qa_logs WHERE action = '新增' AND COALESCE(detail, '') <> '整批匯入' AND COALESCE(entry_id, 0) > 0
),
qa_month AS (
  SELECT SUBSTRING(at FROM 1 FOR 7) AS m, COUNT(*) AS n FROM qa
  WHERE at ~ '^[0-9]{4}-[0-9]{2}' GROUP BY 1
),
sop_log AS (
  SELECT BTRIM(COALESCE(operator, '')) AS who, COALESCE(created_at, '') AS at FROM sop_logs
),
r AS (
  SELECT 1 AS o, 'A QA 手冊' AS 區塊, '目前的問題筆數（已刪除的不算）' AS 指標, (SELECT COUNT(*) FROM qa)::text AS 數值
  UNION ALL SELECT 2, 'A QA 手冊', '其中一筆一筆手動新增的', (SELECT COUNT(*) FROM qa WHERE id IN (SELECT entry_id FROM qa_new_by_hand))::text
  UNION ALL SELECT 3, 'A QA 手冊', '寫過問題的人數', (SELECT COUNT(DISTINCT who) FROM qa WHERE who <> '')::text
  UNION ALL SELECT 4, 'A QA 手冊', '新增、修改、確認、回報過的人數（全部動作）', (SELECT COUNT(DISTINCT who) FROM qa_log WHERE who <> '')::text
  UNION ALL SELECT 5, 'A QA 手冊', '修改過內容的次數', (SELECT COUNT(*) FROM qa_log WHERE action = '修改')::text
  UNION ALL SELECT 6, 'A QA 手冊', '按「確認內容仍正確」的次數', (SELECT COUNT(*) FROM qa_log WHERE action = '確認內容仍正確')::text
  UNION ALL SELECT 7, 'A QA 手冊', '回報「內容過時」的次數', (SELECT COUNT(*) FROM qa_log WHERE action = '回報內容過時')::text
  UNION ALL SELECT 8, 'A QA 手冊', '按「有幫助」的次數／人數', ((SELECT COUNT(*) FROM qa_votes)::text || '／' || (SELECT COUNT(DISTINCT username) FROM qa_votes)::text)
  UNION ALL SELECT 9, 'A QA 手冊', '每月新增筆數', COALESCE((SELECT string_agg(m || '：' || n, '｜' ORDER BY m) FROM qa_month), '（無資料）')
  UNION ALL SELECT 10, 'A QA 手冊', '最早～最晚一筆', COALESCE((SELECT MIN(SUBSTRING(at FROM 1 FOR 10)) || ' ～ ' || MAX(SUBSTRING(at FROM 1 FOR 10)) FROM qa WHERE at ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}'), '（無資料）')
  UNION ALL SELECT 20, 'B SOP 檢索', '目前的 SOP 篇數', (SELECT COUNT(*) FROM sop_docs WHERE COALESCE(removed, 0) = 0)::text
  UNION ALL SELECT 21, 'B SOP 檢索', '搬進系統後修改過 SOP 的人數', (SELECT COUNT(DISTINCT who) FROM sop_log WHERE who <> '')::text
  UNION ALL SELECT 22, 'B SOP 檢索', '搬進系統後的修改紀錄筆數', (SELECT COUNT(*) FROM sop_log)::text
)
SELECT 區塊, 指標, 數值 FROM r ORDER BY o
