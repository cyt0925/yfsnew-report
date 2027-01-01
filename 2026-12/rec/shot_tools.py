"""第 20 頁兩個工具的操作動畫（本機系統、全部假資料）：寶僑嘜頭 pg_f<n>.jpg、竹運進貨 zy_f<n>.jpg。
假檔案借用 coupang-oms 測試裡現成的產生方式（test_pgalloc.py、test_zyin.py），只讀不改。密碼只從環境變數 YFS_DEMO_PW 讀。
輸出到環境變數 OUT 指定的資料夾，並印出游標位置（百分比），deck.js 的 PGDEMO、ZYDEMO 照這份填。"""
import io, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rec_common import Session, PW
OUT = os.path.abspath(os.environ["OUT"]); os.makedirs(OUT, exist_ok=True)
s = Session("tools")
import pymupdf
from PIL import Image
import pgalloc_labels, test_pgalloc as tp, test_zyin as tz
pgalloc_labels.VENDOR_ID = "DEMO000001"                      # 嘜頭上的供應商編號用假的
tc, DAY = s.tc, "2026-12-28"; tp.DAY = DAY
cn = s.db.get_conn()

# ── 寶僑嘜頭：兩張 PO、四品，其中兩品缺貨
PO1, PO2 = "99000000000021", "99000000000022"
G = [("9910000000001", "80000001", "4710000000011", "示範洗髮精 700ml", 6), ("9910000000002", "80000002", "4710000000022", "示範潤髮乳 700ml", 6),
     ("9910000000003", "80000003", "4710000000033", "示範沐浴乳 1L", 4), ("9910000000004", "80000004", "4710000000044", "示範洗衣精 2L", 4)]
tp.up(tc, "業務總表.xlsx", tp.business_file(G))
tp.up(tc, "DERP.xlsx", tp.derp_file([(pg, bar, nm, k, "", "1" + bar, k) for _, pg, bar, nm, k in G]))
for po, i, q in ((PO1, 0, 120), (PO1, 1, 60), (PO2, 2, 80), (PO2, 3, 40)):
    tp.add_order(cn, po, G[i][0], G[i][2], G[i][3], q, q)
cn.commit()
tp.up(tc, "出貨通知.xlsx", tp.notice_file([(PO1, "TAO5", "3333-PO1"), (PO2, "TAO5", "3333-PO2")]))
ALLOC = tp.alloc_file([(best, G[i][1], G[i][3], loc, n, n * G[i][4], "2029-01-01", "1" + G[i][2]) for best, i, loc, n in
                       (("3333-PO1", 0, "A01", 15), ("3333-PO1", 1, "A02", 10), ("3333-PO2", 2, "B01", 14), ("3333-PO2", 3, "B02", 10))])
head = ["12/27 PG缺貨明細", "送貨方名稱", "採購單號", "預計到貨日", "產品代號", "料號/產品條碼", "品名", "訂貨量(箱)", "單位", "核單(箱)", "缺貨(箱)", "備註"]
MAIL = "\n".join(head + sum([["永豐商店-酷澎 TA05", best, DAY.replace("-", "/"), G[i][1], G[i][2], G[i][3], str(o), "CS", str(a), str(o - a), "\u3000"]
                             for best, i, o, a in (("3333-PO1", 0, 20, 15), ("3333-PO2", 2, 20, 14))], [])).encode()

# ── 竹運進貨：四品，一品雙效期、一品缺貨
Z = [("示範甲", 6), ("示範乙", 5), ("示範丙", 8), ("示範丁", 12)]
for n, (nm, _) in enumerate(Z, 1):
    cn.execute("INSERT INTO mst_mars_products (yf_sku, unit, mars_code, name, unit_code, note) VALUES (?,?,?,?,?,?)", (f"MT900000{n}", "箱", f"1900000{n}", nm, "R", ""))
cn.commit()
LAB = tz.label_pdf([(f"MT900000{n}R", nm, q, "", "") for n, (nm, q) in enumerate(Z, 1)])
lots = {2: [(4, "2027/12/26"), (1, "2028/01/04")], 3: None}
YX = tz.yx_pdf([("PO202612001", [(f"588801900000{n}", nm, lots.get(n, [(q, f"2028/0{n}/18")])) for n, (nm, q) in enumerate(Z, 1) if lots.get(n, 1)])])
FILES = [dict(name="勇信配送明細表_示範.pdf", mimeType="application/pdf", buffer=YX), dict(name="PO202612001-POIN26129001-20261227.pdf", mimeType="application/pdf", buffer=LAB)]

VW, VH = 846, 366                                            # 簡報上那個視窗的大小
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/opt/pw-browsers/chromium")
    pg = b.new_context(viewport={"width": 640, "height": 1000}, device_scale_factor=2.6, locale="zh-TW", timezone_id="Asia/Taipei").new_page()
    pg.set_default_timeout(8000); pg.on("pageerror", lambda e: print("page error", str(e)[:200]))
    pg.goto(s.base + "/login"); pg.fill("input[name=username]", "Jerry"); pg.fill("input[name=password]", PW); pg.click("button[type=submit]"); pg.wait_for_load_state()
    out = []
    def save(im, name):
        im.convert("RGB").resize((1692, 732), Image.LANCZOS).save(f"{OUT}/{name}.jpg", quality=86, optimize=True)
    def frame(name, sel, w, dx=-14, dy=-12, target=None):    # 從 sel 的左上角開始，截寬 w 的一格；target＝游標要點的東西
        pg.add_style_tag(content=".ver,#toasts,.toast{display:none!important} body{padding-bottom:900px!important} #dz .kbd,#help{display:none!important}")
        pg.wait_for_timeout(250)
        r = pg.locator(sel).first.evaluate("e => { const r = e.getBoundingClientRect(); return [r.left + scrollX, r.top + scrollY] }")
        x, y, h = max(0, r[0] + dx), max(0, r[1] + dy), w * VH / VW
        save(Image.open(io.BytesIO(pg.screenshot(full_page=True, clip=dict(x=x, y=y, width=w, height=h)))), name)
        c = None
        if target:
            q = pg.locator(target).first.evaluate("e => { const r = e.getBoundingClientRect(); return [r.left + scrollX + r.width * .5, r.top + scrollY + r.height * .55] }")
            c = [round((q[0] - x) / w * 100, 1), round((q[1] - y) / h * 100, 1)]
        out.append((name, c)); print(name, c)
    def sheet(name, pdf, no, rect):                          # 產出的嘜頭：把 PDF 那一頁的 rect 範圍畫出來
        pgx = pymupdf.open(stream=pdf, filetype="pdf")[no]; z = 1692 / rect.width
        px = pgx.get_pixmap(matrix=pymupdf.Matrix(z, z), clip=rect)
        save(Image.frombytes("RGB", (px.width, px.height), px.samples), name); print(name, pgx.rect)

    tp.up(tc, "20261227-配置明細_示範.xlsx", ALLOC)
    pg.goto(s.base + "/pgalloc"); pg.wait_for_timeout(800)
    frame("pg_f0", "#box-short", 460, target="#box-short h3")
    pg.set_input_files("#file2", [dict(name="PG缺貨明細.txt", mimeType="text/plain", buffer=MAIL)]); pg.wait_for_timeout(1300)
    frame("pg_f1", "#box-short", 460)
    frame("pg_f2", "#view .tw, #view table", 618, dx=-4, target="#btn-apply")
    pg.click("#btn-apply"); pg.wait_for_timeout(300); pg.get_by_role("button", name="確定", exact=True).click(); pg.wait_for_timeout(1300)
    pg.set_viewport_size({"width": 740, "height": 1000})
    frame("pg_f3", "#dl", 726, dx=-4, target='#dl [data-dl="pdf"]')
    bid = tc.get("/api/pgalloc/state").get_json()["current"]["batch"]["id"]
    r = tc.get(f"/api/pgalloc/batches/{bid}/download?kind=pdf&po={PO1}"); print(r.status_code, r.mimetype)
    R = pymupdf.open(stream=r.data, filetype="pdf")[0].rect; h = 670 * VH / VW
    sheet("pg_f4", r.data, 0, pymupdf.Rect(21, 101, 691, 101 + h))

    pg.set_viewport_size({"width": 760, "height": 1000}); pg.goto(s.base + "/zyin/mars"); pg.wait_for_timeout(500)
    frame("zy_f0", "#dz", 590, dx=-8, target=".dzbox b")
    pg.set_input_files("#file", FILES); pg.wait_for_selector("#result:not(.hidden)"); pg.wait_for_timeout(700)
    frame("zy_f1", "#dz", 590, dx=-8)
    frame("zy_f2", "#groups .grp table th:nth-child(2)", 616, dx=-2, dy=-4)
    frame("zy_f3", "#groups .grp", 745, dx=-8, dy=-2, target='#groups a.btn-p')
    pdf = tc.get(pg.locator("#groups a.btn-p").get_attribute("href")).data
    for k, no in (("zy_f4", 1), ("zy_f5", 2)):
        sheet(k, pdf, no, pymupdf.Rect(24, 522, 571, 522 + 547 * VH / VW))
    b.close()
