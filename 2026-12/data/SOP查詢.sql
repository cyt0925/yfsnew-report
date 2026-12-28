-- ════════════════════════════════════════════════════════════════════════════
-- YFS 訂單系統　SOP 檢索 使用情形（2026-12 簡報「SOP 檢索 後來怎麼了」那一頁用）
--
-- 只讀：整支只有一個 SELECT，不新增、不修改、不刪除任何資料。
-- 輸出三欄：區塊、指標、數值。只有彙總數字，沒有人名、帳號、SOP 內容。
--
-- 怎麼執行：Supabase → SQL Editor → New query → 整份貼上 → Run。
-- 結果按 Export → Copy as markdown（或截圖），整份貼回來。
--
-- 注意：系統沒有記錄「誰看了哪份 SOP」，所以查不到瀏覽、搜尋次數，只查得到內容和修改。
-- 12/4 搬家時「匯入原本的 SOP 資料」那一筆紀錄是整批搬進來，不算同仁修改，下面都排除。
-- ════════════════════════════════════════════════════════════════════════════
WITH
docs AS (
  SELECT code, data_json::jsonb AS d FROM sop_docs WHERE COALESCE(removed, 0) = 0
),
edits AS (                                  -- 同仁在系統裡的新增、修改（不含整批匯入、刪除）
  SELECT code, action, BTRIM(COALESCE(operator, '')) AS who, SUBSTRING(COALESCE(created_at, '') FROM 1 FOR 10) AS day
  FROM sop_logs WHERE action IN ('新增', '修改')
),
by_week AS (
  SELECT date_trunc('week', day::date)::date AS w, COUNT(*) AS n
  FROM edits WHERE day ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$' GROUP BY 1
),
by_brand AS (
  SELECT COALESCE(NULLIF(d->>'brand', ''), '通用') AS b, COUNT(*) AS n FROM docs GROUP BY 1
),
by_platform AS (
  SELECT COALESCE(NULLIF(d->>'platform', ''), '通用') AS p, COUNT(*) AS n FROM docs GROUP BY 1
),
r AS (
  SELECT 1 AS o, 'A 內容' AS 區塊, '目前的 SOP 篇數' AS 指標, (SELECT COUNT(*) FROM docs)::text AS 數值
  UNION ALL SELECT 2, 'A 內容', '步驟總數（所有 SOP 加起來）', (SELECT COALESCE(SUM(jsonb_array_length(COALESCE(d->'steps', '[]'::jsonb))), 0) FROM docs)::text
  UNION ALL SELECT 3, 'A 內容', '例外處理總數', (SELECT COALESCE(SUM(jsonb_array_length(COALESCE(d->'exceptions', '[]'::jsonb))), 0) FROM docs)::text
  UNION ALL SELECT 4, 'A 內容', '各品牌篇數', COALESCE((SELECT string_agg(b || '：' || n, '｜' ORDER BY n DESC) FROM by_brand), '（無資料）')
  UNION ALL SELECT 5, 'A 內容', '各通路篇數', COALESCE((SELECT string_agg(p || '：' || n, '｜' ORDER BY n DESC) FROM by_platform), '（無資料）')
  UNION ALL SELECT 10, 'B 搬進系統後', '同仁新增的 SOP 篇數', (SELECT COUNT(DISTINCT code) FROM edits WHERE action = '新增')::text
  UNION ALL SELECT 11, 'B 搬進系統後', '同仁修改的次數', (SELECT COUNT(*) FROM edits WHERE action = '修改')::text
  UNION ALL SELECT 12, 'B 搬進系統後', '被新增或修改過的 SOP 篇數', (SELECT COUNT(DISTINCT code) FROM edits)::text
  UNION ALL SELECT 13, 'B 搬進系統後', '新增或修改過的人數（含管理員）', (SELECT COUNT(DISTINCT who) FROM edits WHERE who <> '')::text
  UNION ALL SELECT 14, 'B 搬進系統後', '上傳的圖片張數', (SELECT COUNT(*) FROM sop_images)::text
  UNION ALL SELECT 15, 'B 搬進系統後', '每週新增＋修改次數（週一起算）', COALESCE((SELECT string_agg(to_char(w, 'MM/DD') || '：' || n, '｜' ORDER BY w) FROM by_week), '（無資料）')
  UNION ALL SELECT 16, 'B 搬進系統後', '最近 7 天有更新的 SOP 篇數', (SELECT COUNT(DISTINCT code) FROM edits WHERE day >= to_char(CURRENT_DATE - 7, 'YYYY-MM-DD'))::text
  UNION ALL SELECT 17, 'B 搬進系統後', '最早～最晚一次修改', COALESCE((SELECT MIN(day) || ' ～ ' || MAX(day) FROM edits WHERE day <> ''), '（無資料）')
)
SELECT 區塊, 指標, 數值 FROM r ORDER BY o
