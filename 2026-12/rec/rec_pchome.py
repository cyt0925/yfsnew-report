"""PChome 訂單管理（/pchome）的示範錄影：一段錄完，存成 deck/rec/pchome.json。
簡報要講的是「第四個通路，照蝦皮特選、MOMO 同一套做法很快做出來」，所以示範短、照同一條流程走：
    丟訂單檔（三份長得不一樣的）→ 匯入預覽 → 歸組清單 → 品項視窗 → 產 EIP 採購單 → 回填 EIP 採購單號
    → 竹運出貨：丟竹運的 EC 即時庫存、庫存效期表 → 系統核庫存與效期 → 產出拋單檔＋缺貨清單

全部是假資料（單號、料號、品名、數量、成本、效期都是編的）。假資料的做法照 coupang-oms/test_pchome.py：
- 寶僑：業務的「採購商品總表」（後台下載的樣子＋業務補的出貨數、箱入數、成箱、預計到貨日；一列一張單，BY 採購單、BR 借貨單）
- 瑪氏：業務的「採購總表_寵物」（表頭在第 2 列、到貨日在表頭上面那格、庫別要去另一頁借貨單清單查；下採量有數字的才收）→ 系統定成竹運出貨
- 紙品：PChome 後台直接下載的借貨單原檔（.csv，其實是 UTF-16、Tab 隔開、每格包成 ="…"；沒有業務數量、箱入數，箱入數查價格本）

日期照執行當天算：寶僑、紙品是今天之後第 2 個工作天到貨，瑪氏是第 3 個工作天；單號用今天的日期；竹運庫存的效期照到貨日與效期門檻推，
所以哪一天重錄，竹運出貨那三品的結果都是「可全出／效期不足／庫存不足」（工作天只跳過六日，不認國定假日）。

記號（照順序）：
    h_start       剛進來，還沒有資料：上傳區＋一排格子
    h_drop        把三份訂單檔拖進上傳區那一刻（帶 file＝檔名串、files＝檔名清單）
    h_preview     匯入預覽，前兩個檔（寶僑、瑪氏的業務檔）；三個檔的預覽比畫面高，所以分兩個記號
    h_preview2    往下捲：第三個檔（後台原檔 .csv）＋「確認匯入」
    h_list        確認匯入後的歸組清單（待產 EIP 採購單），格子上有數字
    h_item        點開寶僑那一組的品項視窗
    h_eip_pick    全選、「產出 EIP 採購單」按下去之前
    h_eip         產出之後，自動跳到「待回填 EIP 採購單號」
    h_fill_typed  第一份的單號打好、還沒按「回填」
    h_fill        三份都回填完：每一列多出「直出採購單」，寶僑採購單那一列另有「EMMA 匯入檔」
    h_zy_drop     到「待產拋單檔」，把竹運的 EC 即時庫存、庫存效期表拖進上傳區那一刻（帶 file、files）
    h_zy          系統算好的清單：出貨數／EC 可用／合格效期可出／竹運出貨量／出哪批效期／效期門檻／結果
    h_zy_done     產出拋單檔之後（提示＋格子歸零；清單開著「顯示已產出」）
    h_all         「全部訂單」：三組都走完了
每個記號的 focus 是預設要拉近看的區塊，另外帶幾組比較小的備用選擇器（見各 mark(...) 的關鍵字參數）。

用法：python rec_pchome.py          錄影
      python rec_pchome.py --dry    只用 API 跑一遍流程、印出每一步結果（不開瀏覽器，用來確認假資料走得通）
每個記號另外拍一張圖（不進錄影）到 rec/check/pchome_live/；想放別的地方設環境變數 REC_DBG。
錄完跑 python replay_check.py pchome，看 rec/check/pchome/*.png。
"""
import datetime as dt
import io, os, sys, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from rec_common import Session  # noqa: E402

import openpyxl  # noqa: E402
import xlwt  # noqa: E402

DRY = "--dry" in sys.argv


# ── 假資料 ───────────────────────────────────────────────────────────────────
def workday(n, start=None):
    """今天之後第 n 個工作天（只跳過六日）。"""
    d = start or dt.date.today()
    while n:
        d += dt.timedelta(days=1)
        n -= d.weekday() < 5
    return d


TODAY = dt.date.today()
D_PG, D_MARS = workday(2), workday(3)                      # 寶僑、紙品的到貨日；瑪氏的到貨日
YMD = TODAY.strftime("%y%m%d")
no = lambda kind, n: f"{kind}{YMD}0000{n}"                 # noqa: E731  單號：BY＝採購單、BR＝借貨單
sl = lambda d: d.strftime("%Y/%m/%d")                      # noqa: E731
as_dt = lambda d: dt.datetime(d.year, d.month, d.day)      # noqa: E731

# 寶僑（原廠直出，換成箱下採）：(單號, 商品ID, 廠商料號, 品名, 成本, PChome 數量, 業務出貨數, 箱入數)
#   -103 PChome 開 30、業務只出 20、箱入數 6 → 3 箱、餘 2 件不出（不成箱往下修到整箱）
PG = [(no("BY", 101), "DEMO01-A900PG001", "4990000200011", "【柔絲朵】修護洗髮精 500ml", 105, 48, 48, 12),
      (no("BY", 102), "DEMO01-A900PG002", "4990000200028", "【淨白森】薄荷牙膏 120g", 50, 72, 72, 24),
      (no("BY", 103), "DEMO01-A900PG003", "4990000200035", "【晶亮坊】濃縮洗衣精 2kg", 150, 30, 20, 6),
      (no("BR", 201), "DEMO01-A900PG004", "4990000200042_PNN", "【潤澤芙】保濕乳液 200ml", 180, 24, 24, 6),
      (no("BR", 202), "DEMO01-A900PG005", "4990000200059_PNN", "【柔絲朵】護髮精華 100ml", 220, 36, 36, 12)]
# 瑪氏（竹運出貨，依出貨數下單、不換箱）：(商品ID, 廠商料號, 品名, 下採單位, 箱入數, 下採量, 借貨單號)。最後一品這次沒有要補（下採量空白）
MARS = [("DEMO03-A900MS001", "M69072511_CMN", "【喵喵鮮】貓餐包 鮪魚 70g", "包", 24, 48, no("BR", 401)),
        ("DEMO03-A900MS002", "M69072565_CMN", "【喵愛餡】貓點心 化毛配方 60g", "包", 12, 36, no("BR", 402)),
        ("DEMO03-A900MS003", "M66238912_CMN", "【汪汪嚴選】狗點心 主廚牛肉 4入", "包", 12, 60, no("BR", 403)),
        ("DEMO03-A900MS004", "M69072520_CMN", "【喵喵鮮】貓餐包 雞肉 70g", "包", 24, None, "BR2611050000388")]
# 紙品（後台原檔，原廠直出，照 PChome 的單位下採）：(借貨單號, 廠商料號, 商品ID, 品名, 成本, 借貨數量)。箱入數查價格本（PAPER_BOX）
PAPER = [(no("BR", 301), "0199001_VNN", "DEMO02-A900PP001", "【示範】抽取式衛生紙 100抽x8包", 95, 80),
         (no("BR", 302), "0199002_VNN", "DEMO02-A900PP002", "【示範】廚房紙巾 60抽x6捲", 88, 24)]
PAPER_BOX = [("0199001V", "袋", "【示範】抽取式衛生紙 100抽x8包", 8), ("0199002V", "袋", "【示範】廚房紙巾 60抽x6捲", 6)]
PO = ["PO" + TODAY.strftime("%Y%m") + f"{n:03d}" for n in (31, 32, 33)]      # 回填用的 EIP 採購單號（假的）

# 竹運庫存（假的）。效期門檻＝到貨日＋商品年限 × 1/3（商品年限超過一年的分級比例）；商品年限放在竹運商品主檔（LIFE，錄影前先灌）。
#   -401 要 48：EC 120，一批 120、效期合格                         → 可全出
#   -402 要 36：EC 50；兩批，30 包效期比門檻早 36 天（不合格）、12 包合格 → 出 12、效期不足 缺 24
#   -403 要 60：EC 只有 40，一批 40、效期合格                       → 出 40、庫存不足 缺 20
LIFE = {"M69072511C": 730, "M69072565C": 540, "M66238912C": 730, "M69072520C": 730}
gate = lambda code3: D_MARS + dt.timedelta(days=int(LIFE[code3] / 3))        # noqa: E731  效期門檻
ymd = lambda d: d.strftime("%Y%m%d")                                           # noqa: E731
lot = lambda code3, loc, qty, exp: (code3, loc, qty, ymd(exp), ymd(exp - dt.timedelta(days=LIFE.get(code3, 730))))   # noqa: E731
ZY_EC = [("M69072511", "包", "喵喵鮮 貓餐包 鮪魚 70g", 120), ("M69072565", "包", "喵愛餡 貓點心 化毛配方 60g", 50), ("M66238912", "包", "汪汪嚴選 狗點心 主廚牛肉 4入", 40),
         ("M69072520", "包", "喵喵鮮 貓餐包 雞肉 70g", 96), ("0199001", "袋", "【示範】抽取式衛生紙 100抽x8包", 140)]
ZY_LOTS = [lot("M69072511C", "K-01-02", 120, D_MARS + dt.timedelta(days=640)),
           lot("M69072565C", "K-01-05", 30, gate("M69072565C") - dt.timedelta(days=36)), lot("M69072565C", "K-01-06", 12, D_MARS + dt.timedelta(days=455)),
           lot("M66238912C", "K-02-01", 40, D_MARS + dt.timedelta(days=655)),
           lot("M69072520C", "K-01-03", 96, D_MARS + dt.timedelta(days=610)), ("0199001V", "P-11-03", 140, ymd(D_MARS + dt.timedelta(days=1060)), ymd(TODAY - dt.timedelta(days=35)))]


def book(path, sheets):
    wb = openpyxl.Workbook(); wb.remove(wb.active)
    for name, rows in sheets:
        ws = wb.create_sheet(name)
        for r in rows:
            ws.append(r)
    wb.save(path); return path


def pg_xlsx(path):
    """寶僑業務檔：一列一張單，表頭在第 1 列，到貨日是每一列的欄位。"""
    head = ["採購單號", "庫別", "商品ID", "廠商料號", "商品名稱", "規格", "成本", "採購數量", "出貨數", "箱入數", "成箱", "預計到貨日"]
    return book(path, [("工作表1", [head] + [[n, "15", pid, code, name, "--", cost, orig, qty, pack, qty // pack, as_dt(D_PG)]
                                           for n, pid, code, name, cost, orig, qty, pack in PG])])


def mars_xlsx(path):
    """瑪氏業務檔（寵物）：表頭在第 2 列、上面那格是預計入庫日；訂單頁沒有庫別，另一頁「借貨單」才有。"""
    return book(path, [(f"庫存{TODAY:%m%d}", [["填預計入庫日→", as_dt(D_MARS), None, None, None, None, None],
                                             ["商品ID", "廠商料號", "品名", "下採單位", "箱入數", "下採量", "借貨單號"]] + [list(r) for r in MARS]),
                       ("借貨單", [["借貨單號", "庫別", "預計入庫日期"]] + [[r[6], "15", as_dt(D_MARS)] for r in MARS if r[5]])])


def raw_csv(path):
    """PChome 後台下載的借貨單原檔：副檔名 .csv，其實是 UTF-16、Tab 隔開、每格包成 ="…"。PM 欄（PChome 窗口）系統不讀，這裡留空白。"""
    head = ["借貨日", "PM", "區名", "借貨單號", "庫別", "廠商料號", "商品ID", "商品名稱", "規格", "成本", "借貨數量", "補貨狀態", "預計入庫日期", "預計入庫數量", "預計有貨日期"]
    q = lambda v: v if isinstance(v, (int, float)) else f'="{v}"'  # noqa: E731
    rows = [[sl(TODAY), "", "示範區", n, "15", code, pid, name, "--", cost, qty, 1, sl(D_PG), qty, ""] for n, code, pid, name, cost, qty in PAPER]
    open(path, "wb").write(("\t".join(head) + "\n" + "".join("\t".join(str(q(v)) for v in r) + "\n" for r in rows)).encode("utf-16"))
    return path


def price_xlsx(path):
    """假的紙潔價格本：後台原檔沒有箱入數，系統拿料號＋單位代碼來這裡查。"""
    return book(path, [("紙品價格本", [["料號", "單位", "品名", "料號3", "箱入數"]] + [[c3[:-1], unit, name, c3, box] for c3, unit, name, box in PAPER_BOX])])


def life_xlsx(path):
    """假的竹運商品主檔（產品基本資料）：客戶品號＝料號＋單位代碼、商品年限(日)。"""
    names = {c + "C": n for c, _u, n, _q in ZY_EC}
    return book(path, [("產品基本資料", [["客戶品號", "商品名稱", "單位", "箱入數", "商品年限(日)"]] + [[c3, names.get(c3, ""), "包", "", days] for c3, days in LIFE.items()])])


def ec_xls(path):
    """假的竹運 EC 即時庫存（全商品_yyyymmdd.xls，舊版 Excel；欄位照 rec_shopee.ec_xls）。"""
    wb = xlwt.Workbook(); sh = wb.add_sheet("全商品")
    for j, h in enumerate(["結餘日期", "料號", "單位", "品名", "EC可用量"]):
        sh.write(0, j, h)
    for i, row in enumerate(ZY_EC, start=1):
        for j, v in enumerate((sl(TODAY),) + row):
            sh.write(i, j, v)
    wb.save(path); return path


def lots_xlsx(path):
    """假的竹運庫存效期表（欄位照 rec_shopee.lots_xlsx）。"""
    return book(path, [("sheet1", [["儲區", "客戶品號", "儲位", "可出貨量", "庫存量", "效期", "製造日期"]] + [["良品區", c, loc, q, q, exp, mfg] for c, loc, q, exp, mfg in ZY_LOTS])])


# ── 開機、灌參考資料（不進錄影）──────────────────────────────────────────────
s = Session("pchome_dry" if DRY else "pchome")
tc = s.tc
IN = os.path.join(s.data, "in"); os.makedirs(IN, exist_ok=True)
f = lambda n: os.path.join(IN, n)  # noqa: E731
F_PG = pg_xlsx(f(f"{D_PG:%m%d}到貨PC採購商品總表_寶僑.xlsx"))
F_MARS = mars_xlsx(f("PCHOME採購總表_寵物.xlsx"))
F_RAW = raw_csv(f(f"PChome後台_借貨單_{TODAY:%Y%m%d}.csv"))
F_EC, F_LOTS = ec_xls(f(f"全商品_{TODAY:%Y%m%d}.xls")), lots_xlsx(f(f"竹運庫存效期表_{TODAY:%m%d}.xlsx"))
r = s.upload("/api/shopee/conv/import", price_xlsx(f("假_紙潔價格本整合.xlsx"))); assert r.status_code == 200, r.get_json()
r = s.upload("/api/shopee/stock/import", life_xlsx(f("假_竹運商品主檔.xlsx"))); assert r.status_code == 200, r.get_json()      # 商品主檔很少動，先放好；每天更新的 EC 即時庫存、庫存效期表在錄影裡丟
ORDERS, ZY_FILES = [F_PG, F_MARS, F_RAW], [F_EC, F_LOTS]
G_PG, G_PAPER, G_MARS = f"{D_PG}|15|寶僑", f"{D_PG}|15|紙品", f"{D_MARS}|15|瑪氏"      # 清單的組：到貨日＋庫別＋線別
N_BUY, N_ZY = len(PG) + len(PAPER), sum(1 for m in MARS if m[5])                      # 待產 EIP 採購單 7 品、待產拋單檔 3 品
stages = lambda: {x["key"]: x["count"] for x in tc.get("/api/pchome/orders").get_json()["stages"]}  # noqa: E731

if DRY:
    up = lambda paths: tc.post("/api/pchome/import/preview", data={"files": [(io.BytesIO(open(p, "rb").read()), os.path.basename(p)) for p in paths]}, content_type="multipart/form-data")  # noqa: E731
    pv = up(ORDERS).get_json()
    for x in pv["files"]:
        print("preview", {k: x[k] for k in ("filename", "sheet", "rows_total", "item_count", "lines", "expected_date", "date_from", "need_date", "warehouses", "need_warehouse", "docs", "qty", "boxes",
                                             "diff_count", "unknown_line", "new", "raw", "no_date", "pack_hit", "pack_miss", "dates", "ship_method", "errors")})
    print("skipped", pv["skipped"])
    opts = [{"expected_date": "" if x["raw"] else x["expected_date"], "warehouse": "", "ship_method": x["ship_method"] if len(x["lines"]) == 1 else ""} for x in pv["files"]]
    r = tc.post("/api/pchome/import/commit", json={"upload_id": pv["upload_id"], "files": opts}); print("commit", r.status_code, r.get_json(), stages())
    o = tc.get("/api/pchome/orders").get_json()
    for g in o["groups"]:
        print("group", g["key"], g["item_count"], g["qty"], g["boxes"], g["files"], g["status"])
        for i in g["items"]:
            print("   ", i["order_no"], i["name"], i["unit"], i["qty_original"], i["final"], i["pack"], i["boxes"], i["buy_qty"], i["cut"], i["kind"], i["ship_method"], i["status"], i["problems"], i["pack_note"])
    ids = [i["id"] for g in o["groups"] for i in g["items"] if "buy" in i["todo"]]
    r = tc.post("/api/pchome/purchase/generate", json={"ids": ids}); print("gen", r.status_code, r.get_json(), stages())
    for e, po in zip(tc.get("/api/pchome/eips?open=1").get_json()["eips"], PO):
        print("  eip", e["filename"], e["kind"], e["items"], e["qty"], e["unit"], tc.put(f"/api/pchome/eips/{e['id']}", json={"eip_po": po}).get_json())
    le = tc.get("/api/pchome/eips").get_json(); print("filled", [(e["filename"], e["eip_po"], e["emma"]) for e in le["eips"]], le["emma_missing"], stages())
    for e in le["eips"]:                             # 回填後畫面上給的三種檔真的下載得到（錄影裡只看連結、不下載）
        print("  檔案", e["filename"], {k: tc.get(f"/api/pchome/eips/{e['id']}/{k}").status_code for k in ("file", "direct_po") + (("emma",) if e["emma"] else ())})
    zplan = lambda: [(x["order_no"], x["code3"], x["unit"], x["need"], x["ec"], x["qualified"], x["final"], x["short"], x["reasons"], x["alloc"], x["threshold"], x["threshold_src"], x["problems"])  # noqa: E731
                     for g in tc.get("/api/pchome/ship/plan").get_json()["groups"] for x in g["items"]]
    print("zy 還沒丟庫存", zplan())
    r = up(ZY_FILES); print("stock", r.status_code, r.get_json())
    for x in zplan():
        print("zy", x)
    oids = [x["order_id"] for g in tc.get("/api/pchome/ship/plan").get_json()["groups"] for x in g["items"]]
    r = tc.post("/api/pchome/ship/generate", json={"ids": oids})
    print("zy gen", r.status_code, r.headers.get("Content-Disposition"), r.headers.get("X-Pchome-Items"), r.headers.get("X-Pchome-Short"),
          zipfile.ZipFile(io.BytesIO(r.data)).namelist() if r.status_code == 200 else r.get_json(), stages())
    sys.exit(0)


# ── 錄影 ─────────────────────────────────────────────────────────────────────
LIVE = os.environ.get("REC_DBG") or os.path.join(HERE, "check", "pchome_live"); os.makedirs(LIVE, exist_ok=True)
pg = s.open()
W = pg.wait_for_timeout
ROW = lambda g, kind: f"#tbl tr.og[data-key='{g}'][data-kind='{kind}']"  # noqa: E731  清單裡的一列（一份會產出的 EIP 採購單）
GH = lambda g: f"#tbl tr.gh[data-g='{g}']"                               # noqa: E731  清單裡一組的標題列
ST = lambda k: f"#stages .st[data-st='{k}']"                             # noqa: E731  作業流程的一格
TOAST = "#toasts .toast"
box_of = lambda sel: pg.evaluate("s => { const e = document.querySelector(s); if (!e) return null; const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom].map(Math.round); }", sel)  # noqa: E731
lines = lambda sel: " / ".join(" ".join(x.split()) for x in pg.inner_text(sel).split("\n") if x.strip())  # noqa: E731  畫面上的字，印出來對照用


def mark(id, focus, **kw):
    """記號。之前先讓游標在原地動一點點：剛剛點的東西如果被畫面換掉了，重播跳到這個記號時游標才會停在對的位置。
    focus＝簡報預設拉近看的區塊；kw＝另外帶給簡報的備用選擇器（比較小的區塊，清單太高或想只看某一列時用）。
    兩種都要找得到、而且整個在畫面裡，不然印警告。有帶 toast 的，記號打完再確認一次提示還在（提示 2.8 秒就消失）。"""
    xy = pg.evaluate("window.__mxy || null")
    if xy:
        pg.mouse.move(xy[0] + 3, xy[1] + 2, steps=3)
    W(650)
    for sel in list(focus) + [x for v in kw.values() if isinstance(v, list) for x in v if isinstance(x, str) and x[:1] in "#."]:
        b = box_of(sel)
        if not b:
            print(f"  [警告] mark {id}：找不到 {sel}")
        elif b[1] < 0 or b[3] > 810 or b[0] < 0 or b[2] > 1440:
            print(f"  [警告] mark {id}：{sel} 超出畫面 {b}")
    s.mark(id, focus=focus, **kw); s.shot(os.path.join(LIVE, id + ".png"))
    if TOAST in focus or "toast" in kw:
        assert pg.is_visible(TOAST), f"mark {id}：提示已經消失了"


def drop(id, paths, focus, **kw):
    """游標移到上傳區（停在沒有字的地方）→ 記號 → 把檔案交給上傳入口（等於拖進去）。"""
    s.move_to(".dzbox", dx=.45, dy=.24); W(300)
    mark(id, focus, file="、".join(os.path.basename(p) for p in paths), files=[os.path.basename(p) for p in paths], **kw); W(700)
    pg.set_input_files("#file", paths)


def wheel(dy, n=6):
    """用滾輪慢慢捲（一次捲到底重播起來是瞬間跳過去）。"""
    for _ in range(n):
        pg.mouse.wheel(0, dy / n); W(45)
    W(250)


def stage_n():
    return {k: pg.inner_text(f"{ST(k)} .n").strip() for k in ("buy", "eip", "zy", "all")}


pg.goto(s.base + "/pchome"); pg.wait_for_selector("#stages .st", timeout=15000)
pg.evaluate("document.addEventListener('mousemove', e => { window.__mxy = [e.clientX, e.clientY]; }, true)")
pg.mouse.move(720, 640); W(900)

# 一、剛進來：上傳區＋一排格子（跟蝦皮特選、MOMO 同一個樣子），還沒有資料
assert "還沒有匯入 PChome 訂單檔" in pg.inner_text("#tbl"), pg.inner_text("#tbl")
print("  格子：", " → ".join(pg.inner_text(f"{ST(k)} .t") + "（" + pg.inner_text(f"{ST(k)} .d") + "）" for k in ("buy", "eip", "zy", "all")))
mark("h_start", [".dzbox", "#stages"], drop=[".dzbox"], stages=["#stages"], list=[".card:has(#tbl)"]); W(1200)

# 二、一次丟三份長得不一樣的訂單檔 → 一個檔一塊預覽（認出哪一線、讀哪一頁、幾品、到貨日從哪來）
drop("h_drop", ORDERS, [".dzbox"])
pg.wait_for_selector(".pv [data-a=ok]", timeout=15000); W(500)
assert pg.locator(".pv [data-i]").count() == 3, pg.inner_text(".pv")
print("  預覽：", lines(".pv"))
B = lambda i: f".pv [data-i='{i}']"                                    # noqa: E731  預覽裡第 i 個檔那一塊
HEAD = lambda i: [f"{B(i)} > div:first-child > .ln", f"{B(i)} > div:first-child > b", f"{B(i)} > div:first-child > .kbd"]   # noqa: E731  那一塊最上面一行：線別、檔名、讀了哪一頁幾品
LEFT = lambda i: HEAD(i) + [f"{B(i)} table tr:last-child td:first-child"]                                                  # noqa: E731  那一塊有字的左半邊（整塊很寬，右半是空的）
# 三個檔的預覽比畫面高：先看前兩個（業務整理的兩份），再往下捲看第三個（後台原檔）和「確認匯入」
pg.mouse.move(1100, 470, steps=14); wheel(60)
b0, b1 = box_of(B(0)), box_of(B(1)); assert b0[1] > 0 and b1[3] < 806, (b0, b1)
mark("h_preview", [B(0), B(1)], left=LEFT(0) + LEFT(1), file0=[B(0)], file1=[B(1)], head0=HEAD(0), head1=HEAD(1)); W(1800)
wheel(430, n=14)
b2, ok = box_of(B(2)), box_of(".pv [data-a=ok]"); assert b2[1] > 0 and ok[3] < 806, (b2, ok)
s.move_to(".pv [data-a=ok]", dx=.9, dy=.85); W(200)
mark("h_preview2", [B(2), ".pv [data-a=ok]"], left=LEFT(2), file2=[B(2)], head2=HEAD(2), ok=[".pv [data-a=ok]"]); W(1500)

# 三、確認匯入 → 歸組清單（到貨日＋庫別＋線別一組，組裡一列＝一份會產出的 EIP 採購單），格子上有數字
pg.locator(".pv [data-a=ok]").click(); pg.wait_for_selector(ROW(G_PG, "採購單-小單位"), timeout=15000); W(150)
pg.mouse.move(1100, 470, steps=6); wheel(-240, n=5); assert pg.evaluate("scrollY") == 0       # 預覽收掉之後捲回最上面
assert stage_n() == {"buy": f"{N_BUY}品", "eip": "0份", "zy": f"{N_ZY}品", "all": f"{N_BUY + N_ZY}品"}, stage_n()
print("  匯入後：", stage_n(), "｜", lines("#toasts"), "｜", lines("#sum")); print("  清單：", lines("#tbl"))
s.move_to(ROW(G_PG, "採購單-小單位") + " td:nth-child(2)", dx=.8, steps=10)
mark("h_list", ["#stages", "#tbl"], stages=["#stages"], table=["#tbl"], sum=["#sum"], toast=[TOAST], pg=[GH(G_PG), ROW(G_PG, "採購單-小單位"), ROW(G_PG, "借貨單")],
     paper=[GH(G_PAPER), ROW(G_PAPER, "借貨單")], zy=[ST("zy")]); W(2200)

# 四、點開寶僑那一組：品項視窗照種類分段，每一品寫出貨數、箱入數、換成幾箱、出貨方式
pg.wait_for_selector(TOAST, state="detached", timeout=8000)
s.click(ROW(G_PG, "採購單-小單位") + " td:nth-child(2)"); pg.wait_for_selector("#sd-box .sec", timeout=8000); W(700)
print("  品項視窗：", lines("#sd-box"))
SEC = lambda k: f"#sd-box .sec[data-sec='{k}']"                           # noqa: E731  視窗裡一種單據那一段
assert "餘 2 件不出" in pg.inner_text("#sd-box") and pg.locator("#sd-box tr.sd-it").count() == len(PG)
s.move_to("#sd-box tr.sd-it.ask td.buy", dx=.85, dy=.8, steps=18)
mark("h_item", ["#sd-box"], head=["#sd-box .sd-h"], small=[SEC("採購單-小單位")], borrow=[SEC("借貨單")], cut=["#sd-box tr.sd-it.ask"],
     calc=[SEC("採購單-小單位") + " table tr:first-child th:nth-child(2)", SEC("採購單-小單位") + " tr.sd-it:last-child td.buy"]); W(2600)   # calc：品名到「下採」那幾欄
s.click("#sd-x"); pg.wait_for_selector("#side", state="hidden", timeout=5000); W(600)

# 五、全選 → 產出 EIP 採購單：一列一份，產完自動跳到「待回填 EIP 採購單號」
s.click("#ck-all"); pg.wait_for_selector("#a-eip:not([disabled])", timeout=5000); s.move_to("#a-eip", dx=.94, dy=.85); W(200)
print("  勾選後：", lines("#a-bar"))
mark("h_eip_pick", ["#tbl", "#a-bar"], table=["#tbl"], bar=["#a-bar"], go=["#a-eip"]); W(1200)
pg.locator("#a-eip").click(); pg.wait_for_selector("#e-tbl .e-po", timeout=8000); pg.wait_for_selector(TOAST, timeout=8000); W(250)
eips = tc.get("/api/pchome/eips?open=1").get_json()["eips"]; assert len(eips) == 3, eips
print("  產出 EIP 後：", stage_n(), "｜", lines("#toasts")); print("  待回填：", lines("#e-tbl"))
assert stage_n()["buy"] == "0品" and stage_n()["eip"] == "3份"
ER = lambda e: f"#e-tbl tr:has(.e-po[data-id='{e['id']}'])"              # noqa: E731  待回填清單裡的一列
mark("h_eip", ["#stages", "#e-tbl"], stages=[ST("buy"), ST("eip")], table=["#e-tbl"], toast=[TOAST], names=[ER(e) + " td:first-child" for e in eips]); W(1800)

# 六、回填 EIP 採購單號：填完那一列留在畫面上，多出「直出採購單」；寶僑的採購單另有「EMMA 匯入檔」
pg.wait_for_selector(TOAST, state="detached", timeout=8000)
IN_ = lambda e: f"#e-tbl .e-po[data-id='{e['id']}']"                     # noqa: E731
SV = lambda e: f"#e-tbl .e-save[data-id='{e['id']}']"                    # noqa: E731
for k, (e, po) in enumerate(zip(eips, PO)):
    s.type(IN_(e), po); s.move_to(SV(e), dx=.82, dy=.85)
    if k == 0:
        mark("h_fill_typed", [IN_(e), SV(e)], row=[ER(e)]); W(700)
    pg.locator(SV(e)).click(); pg.wait_for_function(f"document.querySelectorAll('#e-tbl .e-out').length >= {k + 1} && document.querySelector(\"{SV(e)}\").innerText.trim() === '更新'", timeout=8000); W(700)
pg.wait_for_function("document.querySelectorAll('#toasts .toast').length <= 1", timeout=8000)
print("  回填後：", stage_n(), "｜", lines("#toasts")); print("  清單：", lines("#e-tbl"))
assert stage_n()["eip"] == "0份" and pg.locator("#e-tbl .e-out").count() == 4 and pg.inner_text("#e-tbl").count("EMMA 匯入檔") == 1
E_SMALL = next(e for e in eips if e["kind"] == "採購單-小單位")
s.move_to(ER(E_SMALL) + " td:last-child .e-out", nth=1, dx=1.12, dy=1.0, steps=12)     # 停在「EMMA 匯入檔」右下角，不要蓋到字
mark("h_fill", ["#stages", "#e-tbl"], stages=[ST("eip")], table=["#e-tbl"], toast=[TOAST], po=[IN_(e) for e in eips], links=[ER(e) + " td:last-child" for e in eips], emma=[ER(E_SMALL)]); W(2200)

# 七、竹運出貨（瑪氏）：到「待產拋單檔」，丟竹運的 EC 即時庫存、庫存效期表 → 系統照庫存與效期算出貨量
ZR = {x["order_no"]: f"#tbl tr[data-id='{x['order_id']}']" for g in tc.get("/api/pchome/ship/plan").get_json()["groups"] for x in g["items"]}   # 單號 → 待產拋單檔清單裡那一列
Z_OK, Z_EXP, Z_STK = (ZR[m[6]] for m in MARS[:3])
pg.wait_for_selector(TOAST, state="detached", timeout=8000)
s.click(ST("zy")); pg.wait_for_selector(Z_OK, timeout=8000)
assert pg.inner_text("#tbl").count("請先上傳EC 即時庫存、竹運庫存效期表") == 3, pg.inner_text("#tbl")      # 還沒丟庫存檔：三品都擋著
W(1100)
drop("h_zy_drop", ZY_FILES, [".dzbox"], chips=["#sum .zfiles"], stage=[ST("zy")])
pg.wait_for_function("(() => { const t = document.querySelector('#tbl').innerText; return t.includes('效期不足') && t.includes('庫存不足') && !t.includes('請先上傳'); })()", timeout=15000)
W(700); print("  丟竹運檔之後：", lines("#toasts")); s.shot(os.path.join(LIVE, "x_zy_toast.png"))
ztxt = pg.inner_text("#tbl"); print("  待產拋單檔：", lines("#tbl")); print("  上面那排：", lines("#sum"))
assert all(k in ztxt for k in ("EC 可用", "合格效期可出", "竹運出貨量", "效期門檻", "可全出", "效期不足，缺 24", "庫存不足，缺 20")), ztxt
pg.mouse.move(1100, 300, steps=12); wheel(150)                                     # 清單下面那排按鈕被畫面下緣切掉：往下捲一點
s.move_to(f"{Z_EXP} td:last-child", dx=.94, dy=.82, steps=14)                      # 停在「效期不足」那一格的右下角，不要蓋到字
pg.wait_for_selector(TOAST, state="detached", timeout=8000); W(200)
box = box_of("#a-bar"); assert box_of("#sum")[1] > 0 and box[3] < 806, box          # 上面那排檔案狀態到下面那排按鈕都在畫面裡
mark("h_zy", ["#tbl"], sum=["#sum"], chips=["#sum .zfiles"], bar=["#a-bar"], ok=[Z_OK], exp=[Z_EXP], stock=[Z_STK],
     nums=[f"{Z_OK} td:nth-child(4)", f"{Z_STK} td:last-child"], stage=[ST("zy")]); W(2200)                 # nums：出貨數到結果那幾欄（三品）

# 八、勾選、產出拋單檔（壓縮檔：拋單檔＋缺貨清單）。「顯示已產出」先打開，產出之後這三品才會留在清單上
s.click("#z-show"); pg.wait_for_selector("#z-show.on", timeout=5000)
s.click("#zck-all"); pg.wait_for_selector("#z-go:not([disabled])", timeout=5000); s.move_to("#z-go", dx=.95, dy=.85); W(500)
print("  勾選後：", lines("#a-bar"))
with pg.expect_download(timeout=15000) as dl:
    pg.locator("#z-go").click()
zy_zip = f(dl.value.suggested_filename); dl.value.save_as(zy_zip)
print("  竹運拋單壓縮檔：", dl.value.suggested_filename, zipfile.ZipFile(zy_zip).namelist())
pg.wait_for_function("document.querySelector('#toasts').innerText.includes('已產出 3 品的拋單檔')", timeout=8000)
pg.wait_for_function(f"document.querySelector(\"{ST('zy')} .n\").innerText.trim().startsWith('0')", timeout=8000); pg.wait_for_selector(f"{Z_OK} .z-undo", timeout=8000)
print("  產出之後：", stage_n(), "｜", lines("#toasts")); print("  清單：", lines("#tbl"))
s.move_to(f"{Z_OK} td:last-child", dx=.94, dy=.82, steps=12)
mark("h_zy_done", [ST("zy"), TOAST], toast=[TOAST], table=["#tbl"], made=[f"{z} td:last-child" for z in (Z_OK, Z_EXP, Z_STK)], stages=["#stages"]); W(2000)

# 九、收尾：到「全部訂單」看一眼，三組都走完了（寶僑、紙品已回填；瑪氏已產出拋單檔）
pg.wait_for_selector(TOAST, state="detached", timeout=8000)
pg.mouse.move(1100, 300, steps=10); wheel(-200, n=6); assert pg.evaluate("scrollY") == 0
s.click(ST("all")); pg.wait_for_function("document.querySelectorAll('#tbl tr.og').length === 4", timeout=8000); W(500)
print("  全部訂單：", stage_n(), "｜", lines("#sum"), "｜", lines("#tbl"))
atxt = pg.inner_text("#tbl"); assert atxt.count("已回填") == 3 and "已產出拋單檔" in atxt, atxt
s.move_to(ROW(G_MARS, "借貨單") + " td:last-child", dx=.88, dy=.7, steps=16)
box = box_of("#tbl"); assert box[3] < 806, box
mark("h_all", ["#stages", "#tbl"], stages=["#stages"], table=["#tbl"], sum=["#sum"], pg=[GH(G_PG), ROW(G_PG, "借貨單")], paper=[GH(G_PAPER), ROW(G_PAPER, "借貨單")], mars=[GH(G_MARS), ROW(G_MARS, "借貨單")]); W(1800)
pg.mouse.move(1150, 600, steps=24); W(500)                               # 最後一個記號後面留一小段，重播停在記號上時後面還有事件

print(f"total {(s.events[-1]['timestamp'] - s.events[0]['timestamp']) / 1000:.1f}s")
s.save("pchome"); s.close()
