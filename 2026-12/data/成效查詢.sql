-- ════════════════════════════════════════════════════════════════════════════
-- YFS 訂單系統　成效數字查詢（2026-12 簡報用）
--
-- ▍這是什麼
--   一支「只讀」的查詢：整支只有一個 SELECT，不新增、不修改、不刪除任何資料，也不建表、不建暫存表。
--   跑完會得到三欄：區塊、指標、數值，共 80 列，全部是彙總後的數字、日期與原因類別。
--   不會輸出任何人名、帳號、價格、金額、單號、地址、電話。
--
-- ▍怎麼執行
--   1. 打開 Supabase → 左邊選單 SQL Editor → New query。
--   2. 把這個檔案「整份」貼進去（從第一行到最後一行，不要只貼一段）。
--   3. 按 Run（或 Ctrl／Cmd＋Enter）。幾秒內會出現結果表。
--      如果編輯器右下角有「Limit 100」之類的列數限制，不用改，結果不到 100 列。
--
-- ▍結果怎麼貼回來
--   結果表上方按 Export → Copy as markdown（或 Download CSV），把整份貼回來就可以。
--   用滑鼠全選表格再複製貼上也行，三欄都要帶到。
--
-- ▍每一列怎麼算的
--   看同一個資料夾的 README.md。算法盡量照系統畫面（首頁、改單統計頁）自己的定義。
--
-- ▍如果執行失敗
--   把錯誤訊息整段貼回來即可。這支查詢不會改到任何資料，失敗了重跑也沒有關係。
--   （只用到系統啟動時一定會建立的資料表；時間欄位空白或格式不對的資料會被略過，不會讓查詢中斷。）
--   唯一要注意的：pc_short 這張表是 2026-12-02 那一版才加的。如果錯誤訊息是
--   「relation "pc_short" does not exist」，代表正式站還沒更新到那一版——
--   往下搜尋「pc_short」，照那一行旁邊的註解把它換成下一行註解裡的寫法，再跑一次即可。
--
-- ▍測試紀錄
--   2026-12-03 在本機 PostgreSQL 16 用系統自己的建表程式建出資料庫測過：空資料庫、假資料、
--   刻意放進去的髒資料（空白時間、不存在的日期、全形數字、NaN）都能跑完；
--   假資料上每個數字都跟系統畫面自己的算法（改單統計頁、首頁箱數）或另外寫的簡單 COUNT 對過。
-- ════════════════════════════════════════════════════════════════════════════

WITH

-- ═══════════════ 酷澎 ═══════════════
-- PO 的算法照改單統計頁：酷澎訂單管理（orders）和商品主檔自動化（mst_orders）兩邊的 PO 合起來算，同一張不重複算。
cp_items AS (
  SELECT po_number, sku_id, delivery_date, first_seen_at FROM orders
  UNION ALL
  SELECT po_number, sku_id, delivery_date, first_seen_at FROM mst_orders
),
cp_po AS (
  SELECT po_number,
         MIN(CASE WHEN delivery_date ~ '^[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])' THEN LEFT(delivery_date, 10) END) AS d_arrive,
         MIN(CASE WHEN first_seen_at ~ '^[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])' THEN LEFT(first_seen_at, 10) END) AS d_in
  FROM cp_items
  GROUP BY po_number
),
cp_item_n AS (
  SELECT COUNT(*) AS n FROM (SELECT DISTINCT po_number, sku_id FROM cp_items) x
),
-- 箱數照首頁「出貨箱數」：出貨數量（沒有就用下單數量）÷ 箱入數，不湊整；被酷澎拿掉的品項、已取消的 PO、箱入數空白的不算。
cp_box AS (
  SELECT COALESCE(SUM(CASE WHEN o.box_size > 0 THEN COALESCE(o.qty_ship, o.qty_coupang, 0) * 1.0 / o.box_size ELSE 0 END), 0) AS boxes
  FROM orders o
  LEFT JOIN po_headers h ON h.po_number = o.po_number
  WHERE COALESCE(o.removed_from_coupang, 0) = 0
    AND COALESCE(h.po_status, '') <> '已取消'
    AND o.delivery_date ~ '^[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])'
),
-- PO 修改紀錄（一輪處理完記一次），排除已刪除的；只算 PO 還在系統裡的（同改單統計頁）。
cp_round AS (
  SELECT r.id, r.po_number, COALESCE(r.kinds, '') AS kinds, COALESCE(r.reason, '') AS reason
  FROM po_rounds r
  WHERE COALESCE(r.deleted_at, '') = ''
    AND EXISTS (SELECT 1 FROM cp_po p WHERE p.po_number = r.po_number)
),
cp_round_po AS (
  SELECT po_number, COUNT(*) AS n FROM cp_round GROUP BY po_number
),
cp_month AS (
  SELECT COALESCE(LEFT(p.d_arrive, 7), '未排日期') AS m, COUNT(*) AS pos, COUNT(rp.po_number) AS changed
  FROM cp_po p
  LEFT JOIN cp_round_po rp ON rp.po_number = p.po_number
  GROUP BY 1
),
cp_reason AS (
  SELECT BTRIM(x.reason) AS reason, COUNT(*) AS n
  FROM cp_round r
  CROSS JOIN LATERAL regexp_split_to_table(r.reason, ',') AS x(reason)
  WHERE BTRIM(x.reason) <> ''
  GROUP BY 1
),
cp_reason_top AS (
  SELECT reason, n, ROW_NUMBER() OVER (ORDER BY n DESC, reason) AS rk FROM cp_reason
),
cp_exp AS (
  SELECT i.po_number, MIN(CASE WHEN b.created_at ~ '^[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01]) ([01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]' THEN LEFT(b.created_at, 19) END) AS t_out
  FROM export_batch_items i
  JOIN export_batches b ON b.id = i.batch_id
  GROUP BY i.po_number
),

-- ═══════════════ 蝦皮特選 ═══════════════
-- 一張訂單＝訂單編號（有 PO 用 PO，還沒有就用 PR）；刪掉的訂單（shp_deleted）不算。
shp_gone AS (
  SELECT pr_id AS k FROM shp_deleted WHERE COALESCE(pr_id, '') <> ''
  UNION
  SELECT po_id FROM shp_deleted WHERE COALESCE(po_id, '') <> ''
  UNION
  SELECT order_no FROM shp_deleted WHERE COALESCE(order_no, '') <> ''
),
shp_live AS (
  SELECT o.id, o.pr_id, o.po_id, o.expected_date, o.created_at, o.line, o.base_code, o.unit_code, o.unit_name,
         o.qty, COALESCE(o.removed, 0) AS removed,
         COALESCE(NULLIF(o.po_id, ''), NULLIF(o.pr_id, ''), '') AS no
  FROM shp_orders o
  WHERE NOT EXISTS (
    SELECT 1 FROM shp_gone g
    WHERE g.k = o.pr_id OR g.k = o.po_id OR g.k = COALESCE(NULLIF(o.po_id, ''), NULLIF(o.pr_id, ''), '')
  )
),
shp_ord AS (
  SELECT no,
         MIN(CASE WHEN expected_date ~ '^[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])' THEN LEFT(expected_date, 10) END) AS d_arrive,
         MIN(CASE WHEN created_at ~ '^[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])' THEN LEFT(created_at, 10) END) AS d_in,
         MIN(CASE WHEN created_at ~ '^[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01]) ([01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]' THEN LEFT(created_at, 19) END) AS t_in,
         LEFT(MIN(NULLIF(expected_date, '')), 7) AS m_stats,
         COUNT(*) FILTER (WHERE removed = 0) AS items
  FROM shp_live
  GROUP BY no
),
-- 箱數照首頁：實際出貨量（缺貨下修後的量 → 竹運拋單檔的出貨量 → 改過的下採數量 → 蝦皮數量）÷ 箱入數；查不到箱入數的不算。
shp_last_short AS (
  SELECT DISTINCT ON (order_id) order_id, qty_after FROM shp_short ORDER BY order_id, round DESC
),
shp_last_dsp AS (
  SELECT DISTINCT ON (order_id) order_id, qty_ship FROM shp_dispatch_items ORDER BY order_id, id DESC
),
shp_box AS (
  SELECT COUNT(*) AS items,
         COUNT(*) FILTER (WHERE b.box > 0 AND b.box < 1000000) AS items_ok,
         COALESCE(SUM(CASE WHEN b.box > 0 AND b.box < 1000000 THEN b.q / b.box END), 0) AS boxes
  FROM (
    SELECT COALESCE(CASE WHEN s.order_id IS NOT NULL THEN s.qty_after
                         WHEN d.order_id IS NOT NULL THEN d.qty_ship
                         WHEN a.order_id IS NOT NULL AND a.qty_before = l.qty THEN a.qty_after
                         ELSE l.qty END, 0)::double precision AS q,
           (CASE WHEN l.line = '瑪氏' THEN mp.box_qty ELSE c.box_qty END)::double precision AS box
    FROM shp_live l
    LEFT JOIN shp_last_short s ON s.order_id = l.id
    LEFT JOIN shp_last_dsp d ON d.order_id = l.id
    LEFT JOIN shp_qty_adj a ON a.order_id = l.id
    LEFT JOIN shp_conv c ON c.code3 = COALESCE(l.base_code, '') || COALESCE(l.unit_code, '')
    LEFT JOIN mst_mars_products mp ON mp.yf_sku = l.base_code AND mp.unit = l.unit_name
    WHERE l.removed = 0 AND l.expected_date ~ '^[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])'
  ) b
),
shp_t_eip AS (
  SELECT l.no, MIN(CASE WHEN e.created_at ~ '^[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01]) ([01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]' THEN LEFT(e.created_at, 19) END) AS t_out
  FROM shp_eip_items i JOIN shp_eip e ON e.id = i.eip_id JOIN shp_live l ON l.id = i.order_id
  GROUP BY l.no
),
shp_t_dsp AS (
  SELECT l.no, MIN(CASE WHEN e.created_at ~ '^[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01]) ([01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]' THEN LEFT(e.created_at, 19) END) AS t_out
  FROM shp_dispatch_items i JOIN shp_dispatch e ON e.id = i.dispatch_id JOIN shp_live l ON l.id = i.order_id
  GROUP BY l.no
),
-- 歷程上的單號（可能是 PR 也可能是 PO）→ 現在的訂單編號
shp_alias AS (
  SELECT DISTINCT ON (k) k, no
  FROM (
    SELECT id, no, no AS k FROM shp_live
    UNION ALL SELECT id, no, pr_id FROM shp_live
    UNION ALL SELECT id, no, po_id FROM shp_live
  ) x
  WHERE COALESCE(k, '') <> ''
  ORDER BY k, id DESC
),

-- ═══════════════ MOMO ═══════════════
-- 一張訂單＝入庫單號；刪掉的入庫單（momo_deleted）不算。
momo_live AS (
  SELECT o.id, o.inbound_no AS no, o.expected_date, o.created_at, o.line, o.base_code, o.unit_code, o.unit_name,
         o.qty, COALESCE(o.removed, 0) AS removed, COALESCE(o.ship_method, '') AS ship_method
  FROM momo_orders o
  WHERE NOT EXISTS (SELECT 1 FROM momo_deleted d WHERE d.inbound_no = o.inbound_no)
),
momo_ord AS (
  SELECT no,
         MIN(CASE WHEN expected_date ~ '^[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])' THEN LEFT(expected_date, 10) END) AS d_arrive,
         MIN(CASE WHEN created_at ~ '^[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])' THEN LEFT(created_at, 10) END) AS d_in,
         MIN(CASE WHEN created_at ~ '^[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01]) ([01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]' THEN LEFT(created_at, 19) END) AS t_in,
         LEFT(MIN(NULLIF(expected_date, '')), 7) AS m_stats,
         COUNT(*) FILTER (WHERE removed = 0) AS items
  FROM momo_live
  GROUP BY no
),
momo_last_dsp AS (
  SELECT DISTINCT ON (order_id) order_id, qty_ship FROM momo_dispatch_items ORDER BY order_id, id DESC
),
-- 箱數（估算）：竹運出貨已產拋單檔的用拋單檔出貨量，其餘用下採數量（改過用改過的）÷ 箱入數。
-- 首頁還會扣掉「瑪氏原廠直出、勇信核出來的缺貨」，那一段存在 JSON 裡，這裡沒有扣，所以會比首頁略高。
momo_box AS (
  SELECT COUNT(*) AS items,
         COUNT(*) FILTER (WHERE b.box > 0 AND b.box < 1000000) AS items_ok,
         COALESCE(SUM(CASE WHEN b.box > 0 AND b.box < 1000000 THEN b.q / b.box END), 0) AS boxes
  FROM (
    SELECT COALESCE(CASE WHEN l.ship_method = '竹運出貨' AND d.order_id IS NOT NULL THEN d.qty_ship
                         WHEN a.order_id IS NOT NULL AND a.qty_before = l.qty THEN a.qty_after
                         ELSE l.qty END, 0)::double precision AS q,
           (CASE WHEN l.line = '瑪氏' THEN mp.box_qty ELSE c.box_qty END)::double precision AS box
    FROM momo_live l
    LEFT JOIN momo_last_dsp d ON d.order_id = l.id
    LEFT JOIN momo_qty_adj a ON a.order_id = l.id
    LEFT JOIN shp_conv c ON c.code3 = COALESCE(l.base_code, '') || COALESCE(l.unit_code, '')
    LEFT JOIN mst_mars_products mp ON mp.yf_sku = l.base_code AND mp.unit = l.unit_name
    WHERE l.removed = 0 AND l.expected_date ~ '^[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])'
  ) b
),
momo_t_eip AS (
  SELECT l.no, MIN(CASE WHEN e.created_at ~ '^[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01]) ([01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]' THEN LEFT(e.created_at, 19) END) AS t_out
  FROM momo_eip_items i JOIN momo_eip e ON e.id = i.eip_id JOIN momo_live l ON l.id = i.order_id
  GROUP BY l.no
),
-- MOMO 的拋單檔有兩種：B 單（只記在歷程 mst_logs）與竹運出貨的拋單檔（momo_dispatch）。取最早的一次。
momo_t_dsp AS (
  SELECT no, MIN(t) AS t_out
  FROM (
    SELECT l.no, CASE WHEN e.created_at ~ '^[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01]) ([01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]' THEN LEFT(e.created_at, 19) END AS t
    FROM momo_dispatch_items i JOIN momo_dispatch e ON e.id = i.dispatch_id JOIN momo_live l ON l.id = i.order_id
    UNION ALL
    SELECT g.po_number, CASE WHEN g.changed_at ~ '^[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01]) ([01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]' THEN LEFT(g.changed_at, 19) END
    FROM mst_logs g
    WHERE g.field = 'momo_dispatch' AND g.field_label = '產出拋單檔'
      AND EXISTS (SELECT 1 FROM momo_ord m WHERE m.no = g.po_number)
  ) x
  GROUP BY no
),
-- 系統自動下修（瑪氏不成箱自動捨去）：沒有歷程，照改單統計頁的做法從已產出的 EIP 採購單回推。
momo_auto AS (
  SELECT y.no, y.at
  FROM (
    SELECT x.no, x.qty, LEFT(COALESCE(x.created_at, ''), 19) AS at,
           CASE WHEN p.box_qty > 0 AND p.box_qty < 1000000 THEN MOD(x.qty::numeric, p.box_qty::numeric) END AS rem
    FROM (
      SELECT DISTINCT ON (o.id) o.id, o.inbound_no AS no, COALESCE(o.qty, 0) AS qty, o.base_code, o.unit_name, e.created_at
      FROM momo_eip_items i
      JOIN momo_orders o ON o.id = i.order_id
      JOIN momo_eip e ON e.id = i.eip_id
      WHERE o.line = '瑪氏' AND o.removed = 0
      ORDER BY o.id, e.id DESC
    ) x
    JOIN mst_mars_products p ON p.yf_sku = x.base_code AND p.unit = x.unit_name
    WHERE NOT EXISTS (SELECT 1 FROM momo_qty_adj a WHERE a.order_id = x.id)
  ) y
  WHERE y.rem IS NOT NULL AND y.rem <> 0 AND y.qty - y.rem > 0
),

-- ═══════════════ PChome ═══════════════
-- 一品一張單：訂單數＝品項數（removed＝0）。
pc_live AS (
  SELECT o.id, o.order_no AS no, o.expected_date, o.created_at, o.line, o.base_code, o.unit_code, o.unit_name,
         COALESCE(o.qty_ship, o.qty, 0) AS f0, o.pack, COALESCE(o.ship_method, '') AS ship_method
  FROM pc_orders o
  WHERE COALESCE(o.removed, 0) = 0
),
pc_ord AS (
  SELECT no,
         MIN(CASE WHEN expected_date ~ '^[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])' THEN LEFT(expected_date, 10) END) AS d_arrive,
         MIN(CASE WHEN created_at ~ '^[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])' THEN LEFT(created_at, 10) END) AS d_in,
         MIN(CASE WHEN created_at ~ '^[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01]) ([01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]' THEN LEFT(created_at, 19) END) AS t_in
  FROM pc_live
  GROUP BY no
),
pc_last_dsp AS (
  SELECT DISTINCT ON (order_id) order_id, COALESCE(qty_ship, 0) AS qty_ship FROM pc_dispatch_items ORDER BY order_id, id DESC
),
-- 箱數照首頁：原廠直出＝換成整箱後的箱數（產出採購單後記了缺貨的，用實際出貨量）；竹運出貨＝拋單檔出貨量（還沒拋用出貨數）÷ 箱入數。
pc_box AS (
  SELECT COUNT(*) AS items,
         COUNT(*) FILTER (WHERE z.boxes IS NOT NULL) AS items_ok,
         COALESCE(SUM(z.boxes), 0) AS boxes
  FROM (
    SELECT CASE WHEN y.conv THEN (y.f1 / y.pack)::double precision
                WHEN y.box > 0 AND y.box < 1000000 THEN COALESCE(y.sent, y.f1) / y.box
           END AS boxes
    FROM (
      SELECT x.conv, x.pack, x.sent, x.box,
             CASE WHEN x.sh_before = x.buy0 AND x.sh_after < x.buy0 AND x.locked THEN x.sh_after ELSE x.f0 END AS f1
      FROM (
        SELECT l.f0, l.pack,
               (l.ship_method <> '竹運出貨' AND COALESCE(l.pack, 0) > 0) AS conv,
               CASE WHEN l.ship_method <> '竹運出貨' AND COALESCE(l.pack, 0) > 0 THEN (l.f0 / l.pack) * l.pack ELSE l.f0 END AS buy0,
               s.qty_before AS sh_before, s.qty_after AS sh_after,
               EXISTS (SELECT 1 FROM pc_eip_items ei WHERE ei.order_id = l.id) AS locked,
               d.qty_ship::double precision AS sent,
               COALESCE(NULLIF(l.pack, 0), CASE WHEN l.line = '瑪氏' THEN mp.box_qty ELSE c.box_qty END)::double precision AS box
        FROM pc_live l
        LEFT JOIN pc_short s ON s.order_id = l.id      -- 正式站若沒有 pc_short：整行換成下面這一行（去掉開頭的 --）
        -- LEFT JOIN (SELECT NULL::int AS order_id, NULL::int AS qty_before, NULL::int AS qty_after WHERE false) s ON s.order_id = l.id
        LEFT JOIN pc_last_dsp d ON d.order_id = l.id
        LEFT JOIN shp_conv c ON c.code3 = COALESCE(l.base_code, '') || COALESCE(l.unit_code, '')
        LEFT JOIN mst_mars_products mp ON mp.yf_sku = l.base_code AND mp.unit = l.unit_name
        WHERE l.expected_date ~ '^[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])'
      ) x
    ) y
  ) z
),
pc_t_eip AS (
  SELECT l.no, MIN(CASE WHEN e.created_at ~ '^[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01]) ([01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]' THEN LEFT(e.created_at, 19) END) AS t_out
  FROM pc_eip_items i JOIN pc_eip e ON e.id = i.eip_id JOIN pc_live l ON l.id = i.order_id
  GROUP BY l.no
),
pc_t_dsp AS (
  SELECT l.no, MIN(CASE WHEN e.created_at ~ '^[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01]) ([01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]' THEN LEFT(e.created_at, 19) END) AS t_out
  FROM pc_dispatch_items i JOIN pc_dispatch e ON e.id = i.dispatch_id JOIN pc_live l ON l.id = i.order_id
  GROUP BY l.no
),

-- ═══════════════ 四個通路共用：每月訂單數、資料期間 ═══════════════
ch_orders AS (
  SELECT 1 AS c, d_arrive, d_in FROM cp_po
  UNION ALL SELECT 2, d_arrive, d_in FROM shp_ord
  UNION ALL SELECT 3, d_arrive, d_in FROM momo_ord
  UNION ALL SELECT 4, d_arrive, d_in FROM pc_ord
),
ch_total AS (
  SELECT c, COUNT(*) AS n, MIN(d_in) AS in_min, MAX(d_in) AS in_max, MIN(d_arrive) AS ar_min, MAX(d_arrive) AS ar_max
  FROM ch_orders GROUP BY c
),
ch_m_in AS (
  SELECT c, string_agg(m || '：' || n, '｜' ORDER BY m) AS txt
  FROM (SELECT c, COALESCE(LEFT(d_in, 7), '日期不明') AS m, COUNT(*) AS n FROM ch_orders GROUP BY 1, 2) x
  GROUP BY c
),
ch_m_ar AS (
  SELECT c, string_agg(m || '：' || n, '｜' ORDER BY m) AS txt
  FROM (SELECT c, COALESCE(LEFT(d_arrive, 7), '未排日期') AS m, COUNT(*) AS n FROM ch_orders GROUP BY 1, 2) x
  GROUP BY c
),
ch_names AS (
  SELECT * FROM (VALUES
    (1, '酷澎', 'PO 數', '每月新進 PO 數', '每月 PO 數'),
    (2, '蝦皮特選', '訂單數', '每月新進訂單數', '每月訂單數'),
    (3, 'MOMO', '入庫單數', '每月新進入庫單數', '每月入庫單數'),
    (4, 'PChome', '訂單數', '每月新進訂單數', '每月訂單數')
  ) v(c, name, l_total, l_in, l_ar)
),

-- ═══════════════ 蝦皮特選、MOMO 的改單（照改單統計頁 chstats.py 的算法）═══════════════
st_ord AS (     -- 算得到月份（有到貨日）的訂單才列入，跟畫面一樣
  SELECT 'shopee' AS ch, no FROM shp_ord WHERE COALESCE(m_stats, '') <> ''
  UNION ALL
  SELECT 'momo', no FROM momo_ord WHERE COALESCE(m_stats, '') <> ''
),
st_log AS (
  SELECT 'shopee' AS ch, a.no, SUBSTR(l.field, 8) AS f, l.source,
         COALESCE(l.old_value, '') AS o, COALESCE(l.new_value, '') AS n, COALESCE(l.changed_at, '') AS at
  FROM mst_logs l
  JOIN shp_alias a ON a.k = l.po_number
  WHERE l.field LIKE 'shopee_%'
  UNION ALL
  SELECT 'momo', l.po_number, SUBSTR(l.field, 6), l.source,
         COALESCE(l.old_value, ''), COALESCE(l.new_value, ''), COALESCE(l.changed_at, '')
  FROM mst_logs l
  WHERE l.field LIKE 'momo_%'
),
st_cls AS (
  SELECT ch, no, at,
         CASE
           WHEN f IN ('qty', 'expected_date', 'warehouse', 'removed', 'po_id', 'supplier_sku_id', 'factory_code') AND source = 'import' THEN 'ch'
           WHEN f NOT IN ('qty_adj', 'short', 'ship_qty', 'ship', 'check') THEN NULL
           WHEN n LIKE '取消%' OR n LIKE '回到系統%' OR n LIKE '清除%' THEN NULL
           WHEN f = 'qty_adj' AND source = 'auto' THEN 'auto'
           WHEN f IN ('qty_adj', 'short') THEN 'ours'
           WHEN f IN ('ship_qty', 'ship') THEN CASE WHEN o ~ '[0-9]' AND n ~ '[0-9]' THEN 'ours' END
           WHEN f = 'check' THEN CASE WHEN n LIKE '%不出貨%' THEN 'ours' END
         END AS src
  FROM st_log
),
st_ev AS (      -- 同一張訂單、同一個來源、同一時間算一次（通路修改看到分鐘，其餘看到秒）
  SELECT c.ch, c.no, c.src, CASE WHEN c.src = 'ch' THEN LEFT(c.at, 16) ELSE LEFT(c.at, 19) END AS at
  FROM st_cls c
  JOIN st_ord o ON o.ch = c.ch AND o.no = c.no
  WHERE c.src IS NOT NULL
  UNION
  SELECT 'momo', a.no, 'auto', a.at
  FROM momo_auto a
  JOIN st_ord o ON o.ch = 'momo' AND o.no = a.no
),
st_sum AS (
  SELECT v.ch,
         (SELECT COUNT(*) FROM st_ord o WHERE o.ch = v.ch) AS orders,
         (SELECT COUNT(*) FROM st_ev e WHERE e.ch = v.ch) AS events,
         (SELECT COUNT(DISTINCT e.no) FROM st_ev e WHERE e.ch = v.ch) AS changed,
         (SELECT COUNT(*) FROM st_ev e WHERE e.ch = v.ch AND e.src = 'ch') AS s_ch,
         (SELECT COUNT(*) FROM st_ev e WHERE e.ch = v.ch AND e.src = 'ours') AS s_ours,
         (SELECT COUNT(*) FROM st_ev e WHERE e.ch = v.ch AND e.src = 'auto') AS s_auto
  FROM (VALUES ('shopee'), ('momo')) v(ch)
),

-- ═══════════════ 使用情形（只算人數與筆數，不輸出任何名字）═══════════════
act_raw AS (
  SELECT BTRIM(COALESCE(operator, '')) AS who, changed_at AS t FROM edit_logs WHERE source IN ('manual', 'import')
  UNION ALL SELECT BTRIM(COALESCE(operator, '')), changed_at FROM mst_logs WHERE source <> 'auto'
  UNION ALL SELECT BTRIM(COALESCE(operator, '')), ok_at FROM po_rounds WHERE COALESCE(deleted_at, '') = ''
  UNION ALL SELECT BTRIM(COALESCE(operator, '')), created_at FROM export_batches
  UNION ALL SELECT BTRIM(COALESCE(operator, '')), created_at FROM sign_batches
),
act AS (
  SELECT who, LEFT(t, 10) AS d, LEFT(t, 7) AS m
  FROM act_raw
  WHERE who NOT IN ('', '系統', '酷澎驗收同步') AND t ~ '^[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])'
),
act_month AS (
  SELECT string_agg(m || '：' || n || ' 人', '｜' ORDER BY m) AS txt
  FROM (SELECT m, COUNT(DISTINCT who) AS n FROM act GROUP BY m) x
),
log_sys AS (    -- 其他工具的操作紀錄歸哪個系統：照首頁「最近的動作」的分法（看紀錄種類的開頭）
  SELECT CASE WHEN field LIKE 'shopee\_%' THEN '蝦皮特選'
              WHEN field LIKE 'momo\_%' THEN 'MOMO'
              WHEN field LIKE 'pchome\_%' THEN 'PChome'
              WHEN field LIKE 'mars\_%' THEN '瑪氏出貨'
              WHEN field LIKE 'zhuyun\_%' THEN '竹運出貨拋檔'
              WHEN field LIKE 'purchase\_%' THEN '採購表轉換'
              WHEN COALESCE(note, '') LIKE '勇信%' THEN '瑪氏出貨'
              ELSE '商品主檔自動化' END AS sys,
         COUNT(*) AS n
  FROM mst_logs
  WHERE source <> 'auto'
  GROUP BY 1
),

-- ═══════════════ 處理時間：匯入 → 產出文件，經過多久（不是人花的工時）═══════════════
span_def AS (
  SELECT * FROM (VALUES
    (1, '酷澎｜匯入 → 第一次匯出出貨表', ' PO'),
    (2, '酷澎｜匯入 → 標記已拉單（交給倉庫）', ' PO'),
    (3, '蝦皮特選｜匯入 → 產出 EIP 採購單', '訂單'),
    (4, '蝦皮特選｜匯入 → 產出竹運拋單檔', '訂單'),
    (5, 'MOMO｜匯入 → 產出 EIP 採購單', '入庫單'),
    (6, 'MOMO｜匯入 → 產出拋單檔', '入庫單'),
    (7, 'PChome｜匯入 → 產出 EIP 採購單', '訂單'),
    (8, 'PChome｜匯入 → 產出竹運拋單檔', '訂單')
  ) v(k, name, unit)
),
span_raw AS (
  SELECT 1 AS k, h.created_at AS t0, x.t_out AS t1 FROM po_headers h JOIN cp_exp x ON x.po_number = h.po_number
  UNION ALL SELECT 2, h.created_at, h.pulled_at FROM po_headers h WHERE h.is_pulled = 1
  UNION ALL SELECT 3, o.t_in, x.t_out FROM shp_ord o JOIN shp_t_eip x ON x.no = o.no
  UNION ALL SELECT 4, o.t_in, x.t_out FROM shp_ord o JOIN shp_t_dsp x ON x.no = o.no
  UNION ALL SELECT 5, o.t_in, x.t_out FROM momo_ord o JOIN momo_t_eip x ON x.no = o.no
  UNION ALL SELECT 6, o.t_in, x.t_out FROM momo_ord o JOIN momo_t_dsp x ON x.no = o.no
  UNION ALL SELECT 7, o.t_in, x.t_out FROM pc_ord o JOIN pc_t_eip x ON x.no = o.no
  UNION ALL SELECT 8, o.t_in, x.t_out FROM pc_ord o JOIN pc_t_dsp x ON x.no = o.no
),
span_ok AS (    -- 兩個時間都要是「YYYY-MM-DD HH:MM:SS」才算；空白、格式不對的略過
  SELECT k,
         CASE WHEN t0 ~ '^[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01]) ([01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]' THEN t0 END AS t0,
         CASE WHEN t1 ~ '^[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01]) ([01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9]' THEN t1 END AS t1
  FROM span_raw
),
span_num AS (   -- 不用資料庫的日期型別（遇到 2 月 30 日這種壞資料會報錯），自己把年月日時分秒換成秒數相減
  SELECT k,
         SUBSTR(t0, 1, 4)::int AS y0, SUBSTR(t0, 6, 2)::int AS m0, SUBSTR(t0, 9, 2)::int AS d0,
         SUBSTR(t0, 12, 2)::int * 3600 + SUBSTR(t0, 15, 2)::int * 60 + SUBSTR(t0, 18, 2)::int AS s0,
         SUBSTR(t1, 1, 4)::int AS y1, SUBSTR(t1, 6, 2)::int AS m1, SUBSTR(t1, 9, 2)::int AS d1,
         SUBSTR(t1, 12, 2)::int * 3600 + SUBSTR(t1, 15, 2)::int * 60 + SUBSTR(t1, 18, 2)::int AS s1
  FROM span_ok
  WHERE t0 IS NOT NULL AND t1 IS NOT NULL
),
span_sec AS (
  SELECT k,
         ( (d1 + (153 * (m1 + 12 * ((14 - m1) / 12) - 3) + 2) / 5 + 365 * (y1 + 4800 - (14 - m1) / 12)
               + (y1 + 4800 - (14 - m1) / 12) / 4 - (y1 + 4800 - (14 - m1) / 12) / 100 + (y1 + 4800 - (14 - m1) / 12) / 400)::bigint * 86400 + s1 )
       - ( (d0 + (153 * (m0 + 12 * ((14 - m0) / 12) - 3) + 2) / 5 + 365 * (y0 + 4800 - (14 - m0) / 12)
               + (y0 + 4800 - (14 - m0) / 12) / 4 - (y0 + 4800 - (14 - m0) / 12) / 100 + (y0 + 4800 - (14 - m0) / 12) / 400)::bigint * 86400 + s0 ) AS sec
  FROM span_num
),
span_out AS (
  SELECT k, COUNT(*) AS n, percentile_cont(0.5) WITHIN GROUP (ORDER BY sec) AS med
  FROM span_sec
  WHERE sec >= 0
  GROUP BY k
),

-- ═══════════════ 組成輸出 ═══════════════
out_rows AS (

  -- ── 0 基本資訊 ──
  SELECT 0 AS s1, 1 AS s2, '0 基本資訊' AS blk, '查詢執行時間（台灣時間）' AS item,
         to_char(now() AT TIME ZONE 'Asia/Taipei', 'YYYY-MM-DD HH24:MI') AS val

  -- ── A 訂單量 ──
  UNION ALL
  SELECT 10, 0, 'A 訂單量', '四個通路訂單數合計（上線至今）', (SELECT COUNT(*) FROM ch_orders)::text
  UNION ALL
  SELECT 10, n.c * 10 + 1, 'A 訂單量', n.name || '｜' || n.l_total || '（上線至今）', COALESCE(t.n, 0)::text
  FROM ch_names n LEFT JOIN ch_total t ON t.c = n.c
  UNION ALL
  SELECT 10, 12, 'A 訂單量', '酷澎｜品項數', (SELECT n FROM cp_item_n)::text
  UNION ALL
  SELECT 10, 13, 'A 訂單量', '酷澎｜出貨箱數', (SELECT ROUND(boxes::numeric) FROM cp_box)::text
  UNION ALL
  SELECT 10, 14, 'A 訂單量', '酷澎｜其中在酷澎訂單管理系統裡的 PO 數（箱數只算這些）', (SELECT COUNT(*) FROM po_headers)::text
  UNION ALL
  SELECT 10, 22, 'A 訂單量', '蝦皮特選｜品項數', (SELECT COALESCE(SUM(items), 0) FROM shp_ord)::text
  UNION ALL
  SELECT 10, 23, 'A 訂單量', '蝦皮特選｜出貨箱數',
         (SELECT ROUND(boxes::numeric) || '（' || items_ok || '／' || items || ' 個品項查得到箱入數）' FROM shp_box)
  UNION ALL
  SELECT 10, 32, 'A 訂單量', 'MOMO｜品項數', (SELECT COALESCE(SUM(items), 0) FROM momo_ord)::text
  UNION ALL
  SELECT 10, 33, 'A 訂單量', 'MOMO｜出貨箱數（估算，未扣瑪氏勇信缺貨）',
         (SELECT ROUND(boxes::numeric) || '（' || items_ok || '／' || items || ' 個品項查得到箱入數）' FROM momo_box)
  UNION ALL
  SELECT 10, 42, 'A 訂單量', 'PChome｜品項數（一品一張單，同訂單數）', (SELECT COUNT(*) FROM pc_ord)::text
  UNION ALL
  SELECT 10, 43, 'A 訂單量', 'PChome｜出貨箱數',
         (SELECT ROUND(boxes::numeric) || '（' || items_ok || '／' || items || ' 個品項算得出箱數）' FROM pc_box)
  UNION ALL
  SELECT 10, n.c * 10 + 5, 'A 訂單量', n.name || '｜' || n.l_in || '（依第一次匯入的月份）', COALESCE(m.txt, '（無資料）')
  FROM ch_names n LEFT JOIN ch_m_in m ON m.c = n.c
  UNION ALL
  SELECT 10, n.c * 10 + 6, 'A 訂單量', n.name || '｜' || n.l_ar || '（依到貨月份，同改單統計頁）', COALESCE(m.txt, '（無資料）')
  FROM ch_names n LEFT JOIN ch_m_ar m ON m.c = n.c

  -- ── B 系統產出的文件 ──
  UNION ALL SELECT 20, 11, 'B 系統產出的文件', '酷澎｜出貨表匯出批次', (SELECT COUNT(*) FROM export_batches)::text
  UNION ALL SELECT 20, 12, 'B 系統產出的文件', '酷澎｜其中正式匯出（同時標記已拉單）的批次', (SELECT COUNT(*) FROM export_batches WHERE mark_pulled = 1)::text
  UNION ALL SELECT 20, 13, 'B 系統產出的文件', '酷澎｜電子簽名完成的驗收單（份）',
         (SELECT COALESCE(SUM(GREATEST(COALESCE(file_count, 0) - COALESCE(fail_count, 0), 0)), 0) FROM sign_batches)::text
  UNION ALL SELECT 20, 14, 'B 系統產出的文件', '酷澎｜瑪氏拆單檔（一份對一張 EIP 採購單）', (SELECT COUNT(*) FROM mst_mars_splits)::text
  UNION ALL SELECT 20, 15, 'B 系統產出的文件', '酷澎｜寶僑竹運出貨拋檔（一個到貨日一個倉一份）', (SELECT COUNT(*) FROM mst_logs WHERE field = 'zhuyun_export')::text
  UNION ALL SELECT 20, 16, 'B 系統產出的文件', '酷澎｜採購表轉換匯出的檔案數',
         (SELECT COALESCE(SUM(CASE WHEN new_value ~ '^[0-9]{1,6} 個檔' THEN SUBSTRING(new_value FROM '^[0-9]{1,6}')::int ELSE 1 END), 0)
          FROM mst_logs WHERE field = 'purchase_export')::text
  UNION ALL SELECT 20, 17, 'B 系統產出的文件', '酷澎｜瑪氏驗收單缺貨劃線（份）', (SELECT COUNT(*) FROM mst_logs WHERE field = 'mars_receipt')::text
  UNION ALL SELECT 20, 21, 'B 系統產出的文件', '蝦皮特選｜EIP 採購單（份）', (SELECT COUNT(*) FROM shp_eip)::text
  UNION ALL SELECT 20, 22, 'B 系統產出的文件', '蝦皮特選｜竹運拋單檔（份）', (SELECT COUNT(*) FROM shp_dispatch)::text
  UNION ALL SELECT 20, 23, 'B 系統產出的文件', '蝦皮特選｜採購單 PDF 已標示缺貨（張）', (SELECT COUNT(*) FROM shp_po_pdf WHERE COALESCE(drawn_at, '') <> '')::text
  UNION ALL SELECT 20, 24, 'B 系統產出的文件', '蝦皮特選｜入庫通知單（ASN）PDF 已標示缺貨（張）', (SELECT COUNT(*) FROM shp_asn_pdf WHERE COALESCE(drawn_at, '') <> '')::text
  UNION ALL SELECT 20, 25, 'B 系統產出的文件', '蝦皮特選｜缺貨通知（次）', (SELECT COUNT(*) FROM shp_notify)::text
  UNION ALL SELECT 20, 31, 'B 系統產出的文件', 'MOMO｜EIP 採購單（份）', (SELECT COUNT(*) FROM momo_eip)::text
  UNION ALL SELECT 20, 32, 'B 系統產出的文件', 'MOMO｜竹運出貨拋單檔（份）', (SELECT COUNT(*) FROM momo_dispatch)::text
  UNION ALL SELECT 20, 33, 'B 系統產出的文件', 'MOMO｜拋單檔 B 單（依檔名不重複計）',
         (SELECT COUNT(DISTINCT new_value) FROM mst_logs WHERE field = 'momo_dispatch' AND field_label = '產出拋單檔')::text
  UNION ALL SELECT 20, 34, 'B 系統產出的文件', 'MOMO｜入庫通知單已標示（張）', (SELECT COUNT(*) FROM momo_notice WHERE COALESCE(drawn_at, '') <> '')::text
  UNION ALL SELECT 20, 35, 'B 系統產出的文件', 'MOMO｜嘜頭已填箱數（張入庫單）', (SELECT COUNT(*) FROM momo_mark WHERE COALESCE(drawn_at, '') <> '')::text
  UNION ALL SELECT 20, 36, 'B 系統產出的文件', 'MOMO｜效期匯入檔（份）', (SELECT COUNT(*) FROM momo_expfill)::text
  UNION ALL SELECT 20, 41, 'B 系統產出的文件', 'PChome｜EIP 採購單（份）', (SELECT COUNT(*) FROM pc_eip)::text
  UNION ALL SELECT 20, 42, 'B 系統產出的文件', 'PChome｜竹運拋單檔（份）', (SELECT COUNT(*) FROM pc_dispatch)::text
  UNION ALL SELECT 20, 43, 'B 系統產出的文件', 'PChome｜嘜頭填箱數（次）', (SELECT COUNT(*) FROM mst_logs WHERE field = 'pchome_mark')::text

  -- ── C 改單 ──
  UNION ALL SELECT 30, 11, 'C 改單', '酷澎｜修改紀錄筆數（一輪處理完記一次，已刪除的不算）', (SELECT COUNT(*) FROM cp_round)::text
  UNION ALL SELECT 30, 12, 'C 改單', '酷澎｜有修改紀錄的 PO 數／全部 PO 數（佔比）',
         (SELECT (SELECT COUNT(*) FROM cp_round_po) || '／' || COUNT(*) || '（'
                 || COALESCE(ROUND((SELECT COUNT(*) FROM cp_round_po) * 100.0 / NULLIF(COUNT(*), 0), 1)::text, '0') || '%）'
          FROM cp_po)
  UNION ALL SELECT 30, 13, 'C 改單', '酷澎｜各到貨月份：有修改紀錄的 PO／PO 數',
         COALESCE((SELECT string_agg(m || '：' || changed || '／' || pos || '（' || ROUND(changed * 100.0 / NULLIF(pos, 0)) || '%）', '｜' ORDER BY m)
                   FROM cp_month), '（無資料）')
  UNION ALL SELECT 30, 14, 'C 改單', '酷澎｜修改紀錄做了什麼（一輪可複選）',
         (SELECT '數量下修 ' || COUNT(*) FILTER (WHERE ',' || kinds || ',' LIKE '%,qty,%')
              || '｜改交期／倉別 ' || COUNT(*) FILTER (WHERE ',' || kinds || ',' LIKE '%,date,%')
              || '｜拆單 ' || COUNT(*) FILTER (WHERE ',' || kinds || ',' LIKE '%,split,%')
          FROM cp_round)
  UNION ALL SELECT 30, 15, 'C 改單', '酷澎｜最常見的前五個原因（次數，一輪可複選）',
         COALESCE((SELECT string_agg(reason || ' ' || n, '｜' ORDER BY rk) FROM cp_reason_top WHERE rk <= 5), '（無資料）')
  UNION ALL SELECT 30, 16, 'C 改單', '酷澎｜系統比對出「酷澎改了單」的紀錄筆數（一個品項一個欄位一筆）',
         (SELECT COUNT(*) FROM edit_logs
          WHERE source = 'import' AND field IN ('qty_coupang', 'qty_ship', 'delivery_date', 'warehouse', 'removed_from_coupang')
            AND COALESCE(note, '') NOT LIKE '%保留人工調整結果不覆蓋%')::text
  UNION ALL
  SELECT 30, CASE s.ch WHEN 'shopee' THEN 21 ELSE 31 END, 'C 改單',
         CASE s.ch WHEN 'shopee' THEN '蝦皮特選' ELSE 'MOMO' END || '｜改單次數（同改單統計頁）', s.events::text
  FROM st_sum s
  UNION ALL
  SELECT 30, CASE s.ch WHEN 'shopee' THEN 22 ELSE 32 END, 'C 改單',
         CASE s.ch WHEN 'shopee' THEN '蝦皮特選' ELSE 'MOMO' END || '｜改單來源',
         CASE s.ch WHEN 'shopee' THEN '蝦皮修改 ' ELSE 'MOMO 修改 ' END || s.s_ch || '｜我方修改 ' || s.s_ours || '｜系統自動下修 ' || s.s_auto
  FROM st_sum s
  UNION ALL
  SELECT 30, CASE s.ch WHEN 'shopee' THEN 23 ELSE 33 END, 'C 改單',
         CASE s.ch WHEN 'shopee' THEN '蝦皮特選｜有改單的訂單數／訂單數（佔比）' ELSE 'MOMO｜有改單的入庫單數／入庫單數（佔比）' END,
         s.changed || '／' || s.orders || '（' || COALESCE(ROUND(s.changed * 100.0 / NULLIF(s.orders, 0), 1)::text, '0') || '%）'
  FROM st_sum s

  -- ── D 使用情形 ──
  UNION ALL SELECT 40, 1, 'D 使用情形', '有操作紀錄的同仁人數（上線至今）', (SELECT COUNT(DISTINCT who) FROM act)::text
  UNION ALL SELECT 40, 2, 'D 使用情形', '各月份有操作的人數', COALESCE((SELECT txt FROM act_month), '（無資料）')
  UNION ALL SELECT 40, 3, 'D 使用情形', '有操作紀錄的天數（期間）',
         (SELECT COUNT(DISTINCT d) || ' 天' || COALESCE('（' || MIN(d) || ' ～ ' || MAX(d) || '）', '') FROM act)
  UNION ALL SELECT 40, 5, 'D 使用情形', '累計操作紀錄筆數（以下兩項合計）',
         ((SELECT COUNT(*) FROM edit_logs WHERE source = 'manual') + (SELECT COUNT(*) FROM mst_logs WHERE source <> 'auto'))::text
  UNION ALL SELECT 40, 6, 'D 使用情形', '酷澎訂單管理：人手修改的紀錄筆數', (SELECT COUNT(*) FROM edit_logs WHERE source = 'manual')::text
  UNION ALL SELECT 40, 7, 'D 使用情形', '其他工具與通路的操作紀錄筆數', (SELECT COUNT(*) FROM mst_logs WHERE source <> 'auto')::text
  UNION ALL SELECT 40, 8, 'D 使用情形', '其他工具與通路的操作紀錄：各系統筆數',
         COALESCE((SELECT string_agg(sys || ' ' || n, '｜' ORDER BY n DESC, sys) FROM log_sys), '（無資料）')

  -- ── E 處理時間 ──
  UNION ALL
  SELECT 50, d.k, 'E 處理時間（經過時間，不是工時）', d.name || '：中位數',
         CASE WHEN o.n IS NULL THEN '（無資料）'
              ELSE ROUND((o.med / 3600.0)::numeric, 1) || ' 小時（約 ' || ROUND((o.med / 86400.0)::numeric, 1) || ' 天）｜樣本 ' || o.n || ' 張' || d.unit END
  FROM span_def d LEFT JOIN span_out o ON o.k = d.k

  -- ── F 資料期間 ──
  UNION ALL
  SELECT 60, n.c, 'F 資料期間', n.name || '｜最早～最晚',
         CASE WHEN t.n IS NULL THEN '（無資料）'
              ELSE '匯入 ' || COALESCE(t.in_min, '？') || ' ～ ' || COALESCE(t.in_max, '？') || '｜到貨日 ' || COALESCE(t.ar_min, '？') || ' ～ ' || COALESCE(t.ar_max, '？') END
  FROM ch_names n LEFT JOIN ch_total t ON t.c = n.c
  UNION ALL
  SELECT 60, 9, 'F 資料期間', '曾經按過「清除資料」的次數（清掉的訂單不在上面的數字裡；酷澎、PChome 的清除不留紀錄）',
         (SELECT '蝦皮特選 ' || COUNT(*) FILTER (WHERE field = 'shopee_reset')
              || COALESCE('（最後一次 ' || MAX(CASE WHEN field = 'shopee_reset' AND changed_at ~ '^[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])' THEN LEFT(changed_at, 10) END) || '）', '')
              || '｜MOMO ' || COUNT(*) FILTER (WHERE field = 'momo_reset')
              || COALESCE('（最後一次 ' || MAX(CASE WHEN field = 'momo_reset' AND changed_at ~ '^[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])' THEN LEFT(changed_at, 10) END) || '）', '')
              || '｜商品主檔自動化 ' || COUNT(*) FILTER (WHERE field = 'reset')
              || COALESCE('（最後一次 ' || MAX(CASE WHEN field = 'reset' AND changed_at ~ '^[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])' THEN LEFT(changed_at, 10) END) || '）', '')
          FROM mst_logs WHERE field IN ('shopee_reset', 'momo_reset', 'reset'))

  -- ── G 後扣防護 ──
  UNION ALL SELECT 70, 1, 'G 後扣防護', '事件：按下同意（agree）', (SELECT COUNT(*) FROM guard_events WHERE kind = 'agree')::text
  UNION ALL SELECT 70, 2, 'G 後扣防護', '事件：擋下後取消（cancel）', (SELECT COUNT(*) FROM guard_events WHERE kind = 'cancel')::text
  UNION ALL SELECT 70, 4, 'G 後扣防護', '事件期間（另有其他種類的事件幾筆）',
         COALESCE((SELECT MIN(LEFT(created_at, 10)) || ' ～ ' || MAX(LEFT(created_at, 10)) FROM guard_events WHERE created_at ~ '^[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])'), '（無資料）')
         || '（其他種類 ' || (SELECT COUNT(*) FROM guard_events WHERE kind NOT IN ('agree', 'cancel')) || ' 筆）'
  UNION ALL SELECT 70, 5, 'G 後扣防護', '已安裝並報到過的人數／按過安裝的人數',
         (SELECT COUNT(*) FILTER (WHERE COALESCE(last_seen, '') <> '') || '／' || COUNT(*) FROM guard_installs)
)

SELECT blk AS "區塊", item AS "指標", val AS "數值"
FROM out_rows
ORDER BY s1, s2, item
