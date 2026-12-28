-- ════════════════════════════════════════════════════════════════════════════
-- YFS 訂單系統　其他功能的使用情形（2026-12 簡報補數字用）
--
-- 只讀：整支只有一個 SELECT，不新增、不修改、不刪除任何資料。
-- 輸出三欄：區塊、指標、數值。只有次數、份數、箱數，沒有人名、帳號、金額、商品。
--
-- 怎麼執行：Supabase → SQL Editor → New query → 整份貼上 → Run，結果截圖或 Copy as markdown 貼回來。
-- 某一行出錯（例如正式站還沒有那張表），把那一行前後的 UNION ALL 刪掉再跑。
-- ════════════════════════════════════════════════════════════════════════════
WITH
r AS (
  -- A 後扣防護（11/11 上線）：平台後台跳出同意書時先提醒
  SELECT 1 AS o, 'A 後扣防護' AS 區塊, '裝了提醒的人數' AS 指標, (SELECT COUNT(*) FROM guard_installs)::text AS 數值
  UNION ALL SELECT 2, 'A 後扣防護', '最近 7 天還在用的人數', (SELECT COUNT(*) FROM guard_installs WHERE SUBSTRING(COALESCE(last_seen, '') FROM 1 FOR 10) >= to_char(CURRENT_DATE - 7, 'YYYY-MM-DD'))::text
  UNION ALL SELECT 3, 'A 後扣防護', '跳出提醒的總次數', (SELECT COUNT(*) FROM guard_events)::text
  UNION ALL SELECT 4, 'A 後扣防護', '看過提醒後取消的次數', (SELECT COUNT(*) FROM guard_events WHERE kind = 'cancel')::text
  UNION ALL SELECT 5, 'A 後扣防護', '看過提醒後仍同意的次數', (SELECT COUNT(*) FROM guard_events WHERE kind = 'agree')::text
  -- B 竹運進貨（12/8 上線）：勇信效期表填進竹運嘜頭
  UNION ALL SELECT 10, 'B 竹運進貨', '轉換次數', (SELECT COUNT(*) FROM zyin_runs)::text
  UNION ALL SELECT 11, 'B 竹運進貨', '處理的採購單張數', (SELECT COUNT(DISTINCT po_no) FROM zyin_runs WHERE COALESCE(po_no, '') <> '')::text
  UNION ALL SELECT 12, 'B 竹運進貨', '產出的嘜頭頁數', (SELECT COALESCE(SUM(pages_out), 0) FROM zyin_runs)::text
  UNION ALL SELECT 13, 'B 竹運進貨', '涵蓋的箱數', (SELECT COALESCE(SUM(boxes), 0) FROM zyin_runs)::text
  -- C 寶僑嘜頭（12/14 上線）
  UNION ALL SELECT 20, 'C 寶僑嘜頭', '處理的批數', (SELECT COUNT(*) FROM pga_batches WHERE COALESCE(removed, 0) = 0)::text
  UNION ALL SELECT 21, 'C 寶僑嘜頭', '下載嘜頭的次數', (SELECT COUNT(*) FROM pga_downloads)::text
  UNION ALL SELECT 22, 'C 寶僑嘜頭', '涵蓋的採購單張數', (SELECT COUNT(DISTINCT po) FROM pga_downloads WHERE COALESCE(po, '') <> '')::text
  -- D QA 手冊的搜尋：同仁搜了但沒找到答案的問題（系統記下來，之後補上）
  UNION ALL SELECT 30, 'D QA 手冊搜尋', '搜了沒找到的不同問題數', (SELECT COUNT(*) FROM qa_gaps)::text
  UNION ALL SELECT 31, 'D QA 手冊搜尋', '這些問題被搜的總次數', (SELECT COALESCE(SUM(hits), 0) FROM qa_gaps)::text
  UNION ALL SELECT 32, 'D QA 手冊搜尋', '其中已經補上答案的', (SELECT COUNT(*) FROM qa_gaps WHERE COALESCE(entry_id, 0) > 0 OR COALESCE(status, '') <> 'open')::text
  -- E 單據
  UNION ALL SELECT 40, 'E 單據', 'MOMO 入庫通知單系統標示的份數', (SELECT COUNT(*) FROM momo_mark)::text
  UNION ALL SELECT 41, 'E 單據', '驗收單電子簽名的份數', (SELECT COUNT(*) FROM signed_docs)::text
  -- F 其他通路（12/11 第一版）
  UNION ALL SELECT 50, 'F 其他通路', '博客來、雅虎、東森進系統的訂單筆數', (SELECT COUNT(*) FROM oth_orders)::text
)
SELECT 區塊, 指標, 數值 FROM r ORDER BY o
