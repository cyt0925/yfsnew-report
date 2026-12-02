"""PChome 的假資料（seed_portal.build 一天一天呼叫，跟 seed_channels 同一種寫法）。

系統 2026-12-01 把首頁的 PChome 卡片接上數字（今日新進、待出貨、本月出貨），近 30 天新進、未來 7 天出貨箱數兩張圖也畫 PChome，
所以首頁那一段要有 PChome 的訂單。改單統計沒有 PChome（chstats.CHANNELS 只有蝦皮特選、MOMO），這裡只管訂單。

全部是編的：單號（BY／BR＋日期＋流水號）、商品 ID（DZZZ 開頭）、料號、數量、成本都是亂編；品名沿用 seed_channels 那幾個公開商品名，
瑪氏用 repo 內建假樣本（samples/mars/fake/假_瑪氏商品總表.xlsx）裡的假料號、假品名。
訂單檔照 coupang-oms/test_pchome.py 那三種長相現做（寶僑：一列一張單；紙品、潔品：補貨列表；瑪氏：表頭在第 2 列），
照真的流程打 API：上傳預覽 → 確認匯入 →（原廠直出的）產 EIP 採購單 → 回填 EIP 採購單號；其中一品改出貨數、一品產出後記缺貨。
瑪氏是竹運出貨，停在「待產拋單檔」：竹運那三份庫存檔跟蝦皮特選、MOMO 共用，這裡不傳，免得動到那兩邊核庫存的結果。
時間用 seed_portal 換上去的假時鐘，不直接改資料庫。

寫法：_plan() 裡一列一個動作 (第幾天, 時間, 誰, 做什麼[, 今天的哪一段])，跟 seed_channels 一樣。
"""
import datetime as dt, io, random

import openpyxl

WH = "15"
#    代號: (料號, 商品 ID, 品名, 單位, 箱入數, 成本)
PG = {"a": ("4719900000213", "DZZZ01-A900PG001", "幫寶適 清新幫 拉拉褲 L 38片", "包", 4, 399),
      "b": ("4719900000220", "DZZZ01-A900PG002", "好自在 液體衛生棉 日用", "包", 12, 119),
      "c": ("4719900000237", "DZZZ01-A900PG003", "飛柔 去屑洗髮精 750ml", "瓶", 12, 189),
      "d": ("4719900000244", "DZZZ01-A900PG004", "潘婷 潤髮精華素 700ml", "瓶", 12, 199),
      "e": ("4719900000251", "DZZZ01-A900PG005", "Ariel 洗衣精補充包 1100g", "包", 6, 139),
      "f": ("4719900000268-CS", "DZZZ01-A900PG006", "幫寶適 一級幫 紙尿褲 M 箱購", "箱", 1, 1580),
      "g": ("4719900000275", "DZZZ01-A900PG007", "Downy 柔軟精補充包 1520ml", "包", 6, 169),
      "h": ("4719900000282_TNN", "DZZZ01-A900PG008", "歐樂B 牙刷 6入", "組", 12, 249)}
PAPER = {"p": ("0199111_V08", "DZZZ02-A900PP001", "春風 超細柔抽取式衛生紙 110抽 24包", "袋", 3, 249),
         "q": ("0199112_V06", "DZZZ02-A900PP002", "五月花 厚棒廚房紙巾 60組 24捲", "袋", 4, 499),
         "r": ("0199113_V08", "DZZZ02-A900PP003", "可麗舒 柔拭紙巾 110抽", "袋", 8, 189),
         "s": ("0199114_V06", "DZZZ02-A900PP004", "得意 連續抽取式花紋衛生紙 100抽", "袋", 6, 169)}
CLEAN = {"u": ("1199121_P04", "DZZZ03-A900CL001", "白蘭 動力配方洗碗精 檸檬 2.8kg", "瓶", 4, 129),
         "v": ("1199122_P12", "DZZZ03-A900CL002", "魔術靈 浴室清潔劑 噴槍瓶 500ml", "瓶", 12, 89),
         "w": ("1199123_C06", "DZZZ03-A900CL003", "一匙靈 抗菌EX 洗衣精補充包 1.5kg", "包", 6, 159)}
MARS = {"x": ("M80676511_QNN", "DZZZ04-A900MS001", "【喵喵鮮】貓餐包 鮪魚 70g", "盒", 24, 0),
        "y": ("M66238912_QNN", "DZZZ04-A900MS002", "【汪汪嚴選】狗點心 主廚 4入", "盒", 12, 0),
        "z": ("M89297484_QNN", "DZZZ04-A900MS003", "【彩豆豆】牛奶巧克力 40g*12", "盒", 24, 0),
        "k": ("M36752197_QNN", "DZZZ04-A900MS004", "【巧克棒】花生巧克力 51g*12", "盒", 6, 0)}
SKU = {**PG, **PAPER, **CLEAN, **MARS}


def _book(sheets):
    wb = openpyxl.Workbook(); wb.remove(wb.active)
    for title, rows in sheets:
        ws = wb.create_sheet(title)
        for r in rows:
            ws.append(list(r))
    buf = io.BytesIO(); wb.save(buf); return buf.getvalue()


class PChome:
    def __init__(self, app, db, ck, WD, T, clients, today_at, verbose=True):
        self.app, self.db, self.ck, self.WD, self.T, self.c, self.today_at, self.verbose = app, db, ck, WD, T, clients, today_at, verbose
        self.rng = random.Random(20261202)             # 只管這裡的秒數，不動 seed_portal、seed_channels 的亂數
        self.files = {}                                # {代號: 一份訂單檔}
        self.n_no = self.n_po = 0
        self.fail = 0
        self.steps = self._plan()

    # ── 時間、API（跟 seed_channels.Channels 同一套）──────────────────────
    def day(self, off):
        return self.WD[self.T + off]

    def plus(self, off, n):
        d = self.day(off) + dt.timedelta(days=n)
        while d.weekday() >= 5:
            d += dt.timedelta(days=1)
        return d

    def tick(self, minutes=1):
        self.ck.t += dt.timedelta(minutes=minutes, seconds=self.rng.randint(2, 50))

    def ok(self, r, what, want=200):
        if r.status_code != want:
            self.fail += 1
            print("   [API 失敗]", what, r.status_code, (r.get_data(as_text=True) or "")[:300])
        return r

    def run(self, k, part=None):
        off, today = k - self.T, k == self.T
        for o, when, who, fn, tag in self.steps:
            if o != off or (today and tag != part):
                continue
            if today:
                self.today_at(when)
            else:
                hh, mm = map(int, when.split(":"))
                D = self.WD[k]
                self.ck.t = dt.datetime(D.year, D.month, D.day, hh, mm, self.rng.randint(3, 55), tzinfo=self.db.TAIPEI_TZ)
            fn(self.c[who])

    # ── 訂單檔 ─────────────────────────────────────────────────────────────
    def new(self, key, off, line, date, items):
        """業務那邊整理好一份訂單檔（還沒進系統，要 up 才匯入）。items：[(代號, PChome 數量[, 業務出貨數[, "BR"[, 說明]]])…]。
        PChome 一品一張單：寶僑的採購單 BY 開頭、借貨單 BR 開頭；紙品、潔品、瑪氏都是借貨單。"""
        D, rows = self.day(off), []
        for it in items:
            code, qty = it[0], it[1]
            ship = it[2] if len(it) > 2 and it[2] is not None else qty
            doc = it[3] if len(it) > 3 and it[3] else ("BY" if line == "寶僑" else "BR")
            self.n_no += 1
            rows.append({"no": f"{doc}{D:%y%m%d}{9000000 + self.n_no:07d}", "code": code, "qty": qty, "ship": ship, "tail": it[4] if len(it) > 4 else ""})
        self.files[key] = {"line": line, "date": date, "born": D, "rows": rows}

    def no(self, key, code):
        return next(r["no"] for r in self.files[key]["rows"] if r["code"] == code)

    def _file(self, key):
        f = self.files[key]; d = dt.datetime.combine(f["date"], dt.time())
        if f["line"] == "寶僑":
            head = ["採購單號", "庫別", "商品ID", "廠商料號", "商品名稱", "規格", "成本", "採購數量", "出貨數", "箱入數", "成箱", "預計到貨日"]
            body = []
            for r in f["rows"]:
                code, pid, name, _unit, pack, cost = SKU[r["code"]]
                body.append([r["no"], WH, pid, code, name, "--", cost, r["qty"], r["ship"], pack, r["ship"] // pack, d] + ([r["tail"]] if r["tail"] else []))
            return _book([("工作表1", [head] + body)]), f"{f['date']:%m%d}到貨PC採購商品總表_打單.xlsx"
        if f["line"] in ("紙品", "潔品"):
            head = ["品類", "商品ID", "廠商料號", "商品名稱", "單位", "轉換率", "借貨數量", "數量", "箱數", "借貨單號", "庫別", "備註"]
            body, cat = [], PAPER if f["line"] == "紙品" else CLEAN
            got = {r["code"]: r for r in f["rows"]}
            for k, (code, pid, name, unit, pack, _cost) in cat.items():         # 補貨列表：全部商品都列著，數量有數字的才是這次要補的
                r = got.get(k)
                body.append([f["line"], pid, code, name, unit, pack, r["qty"] if r else None, r["ship"] if r else None, (r["ship"] // pack) if r else None,
                             r["no"] if r else "", WH, ""])
            return _book([("補貨列表", [head] + body)]), f"PChome 補貨列表{f['date']:%m%d}到貨_{f['line'][0]}({WH}庫).xlsx"
        body = [["填預計入庫日→", d, None, None, None, None, None], ["商品ID", "廠商料號", "品名", "下採單位", "箱入數", "下採量", "借貨單號"]]
        for r in f["rows"]:
            code, pid, name, unit, pack, _cost = SKU[r["code"]]
            body.append([pid, code, name, unit, pack, r["ship"], r["no"]])
        look = [["借貨單號", "庫別", "預計入庫日期"]] + [[r["no"], WH, d] for r in f["rows"]]
        return _book([(f"庫存{f['born']:%m%d}", body), ("借貨單", look)]), "PCHOME採購總表_寵物.xlsx"

    def up(self, c, *keys):
        """上傳 → 預覽 → 確認匯入（到貨日、庫別照檔案帶出來的；出貨方式照系統給的預設：寶僑、紙品、潔品原廠直出，瑪氏竹運出貨）。"""
        files = [self._file(k) for k in keys]
        pv = self.ok(c.post("/api/pchome/import/preview", data={"files": [(io.BytesIO(data), name) for data, name in files]}, content_type="multipart/form-data"), f"pchome preview {keys}").get_json()
        if not pv or not pv.get("upload_id"):
            return
        self.tick(1)
        opts = [{"expected_date": f["expected_date"], "warehouse": "", "ship_method": f["ship_method"]} for f in pv["files"]]
        r = self.ok(c.post("/api/pchome/import/commit", json={"upload_id": pv["upload_id"], "files": opts}), f"pchome commit {keys}").get_json() or {}
        want = sum(len(self.files[k]["rows"]) for k in keys)
        if r.get("new") != want:
            self.fail += 1; print("   [注意] PChome 匯入的品數不對", keys, r)

    def items(self, c, *keys):
        nos = {r["no"] for k in keys for r in self.files[k]["rows"]}
        return [i for g in c.get("/api/pchome/orders").get_json()["groups"] for i in g["items"] if i["order_no"] in nos]

    def item(self, c, key, code):
        return next(i for i in self.items(c, key) if i["order_no"] == self.no(key, code))

    def ship_qty(self, c, key, code, qty, reason):
        """產 EIP 採購單之前改出貨數（要寫原因）。"""
        self.ok(c.put(f"/api/pchome/orders/{self.item(c, key, code)['id']}", json={"qty_ship": qty, "reason": reason}), f"pchome qty_ship {key} {code}")

    def short(self, c, key, code, qty, reason):
        """產出 EIP 採購單之後才知道原廠缺貨：記實際出貨量（整箱）。"""
        self.ok(c.put(f"/api/pchome/orders/{self.item(c, key, code)['id']}", json={"qty_short": qty, "reason": reason}), f"pchome qty_short {key} {code}")

    def eip(self, c, *keys):
        self.ok(c.post("/api/pchome/purchase/generate", json={"ids": [i["id"] for i in self.items(c, *keys) if "buy" in i["todo"]]}), f"pchome eip {keys}")

    def eip_po(self, c):
        """EIP 給的採購單號填回來（還沒填的都填）。號碼全公司不能重複：蝦皮特選用 8 開頭、MOMO 用 9 開頭，這裡用 7 開頭。"""
        for e in sorted(c.get("/api/pchome/eips?open=1").get_json()["eips"], key=lambda e: e["id"]):
            self.n_po += 1
            self.ok(c.put(f"/api/pchome/eips/{e['id']}", json={"eip_po": f"PO{self.ck.t:%Y%m}7{self.n_po:02d}"}), "pchome eip_po"); self.tick(2)

    # ── 劇本 ───────────────────────────────────────────────────────────────
    def _plan(self):
        P = []          # (第幾天, 時間, 誰, 做什麼[, 今天的哪一段])
        new, up = self.new, self.up

        def seq(*fns):
            def go(c):
                for i, f in enumerate(fns):
                    if i:
                        self.tick(self.rng.randint(3, 9))
                    f(c)
            return go

        # 已經到貨的三份（寶僑、紙品、潔品），走完：匯入 → 產 EIP 採購單 → 回填
        new("A", -9, "寶僑", self.plus(-9, 6), [("a", 96), ("c", 60), ("e", 120), ("f", 20), ("g", 48, None, "BR")])
        new("B", -7, "紙品", self.plus(-7, 6), [("p", 90), ("q", 48), ("r", 160), ("s", 60)])
        new("C", -6, "潔品", self.plus(-6, 6), [("u", 48), ("v", 120), ("w", 60)])
        P += [(-9, "10:20", "alice", lambda c: up(c, "A")), (-8, "10:05", "alice", lambda c: self.eip(c, "A")), (-7, "11:40", "alice", self.eip_po),
              (-7, "10:15", "alice", lambda c: up(c, "B")), (-6, "10:30", "alice", lambda c: up(c, "C")),
              (-6, "11:05", "alice", lambda c: self.eip(c, "B")), (-5, "10:10", "alice", lambda c: self.eip(c, "C")), (-5, "11:35", "alice", self.eip_po)]
        # 今天到貨：寶僑 5 品。好自在業務只出 200（不成箱，系統下修到 192）；產出後原廠通知飛柔缺 2 箱
        new("D", -4, "寶僑", self.plus(0, 0), [("a", 120), ("b", 240, 200), ("c", 96), ("d", 60), ("h", 36, None, "BR")])
        P += [(-4, "10:25", "alice", lambda c: up(c, "D")), (-3, "10:00", "alice", lambda c: self.eip(c, "D")), (-2, "11:30", "alice", self.eip_po),      # 這一次連 E 那份一起填
              (-1, "14:05", "alice", lambda c: self.short(c, "D", "c", 72, "原廠缺貨"))]
        # 後天到貨：紙品 4 品。產 EIP 前業務把可麗舒從 240 改成 160
        new("E", -3, "紙品", self.plus(0, 2), [("p", 60), ("q", 48), ("r", 240), ("s", 60)])
        P += [(-3, "10:40", "alice", lambda c: up(c, "E")), (-2, "10:15", "alice", seq(lambda c: self.ship_qty(c, "E", "r", 160, "業務調整"), lambda c: self.eip(c, "E")))]
        # 下星期到貨：瑪氏 4 品（竹運出貨，停在待產拋單檔）、潔品 3 品（今天上午產 EIP 採購單，還沒回填）
        new("F", -2, "瑪氏", self.plus(0, 5), [("x", 144), ("y", 96), ("z", 240), ("k", 48)])
        new("G", -1, "潔品", self.plus(0, 6), [("u", 60), ("v", 96), ("w", 90)])
        P += [(-2, "10:35", "zhen", lambda c: up(c, "F")), (-1, "10:30", "alice", lambda c: up(c, "G")), (0, 0.24, "alice", lambda c: self.eip(c, "G"), "am")]
        # 今天新進：寶僑 5 品，下星期到貨
        new("H", 0, "寶僑", self.plus(0, 8), [("a", 144), ("e", 180), ("f", 30), ("g", 96), ("d", 48, None, "BR")])
        P += [(0, 0.62, "alice", lambda c: up(c, "H"), "new")]

        steps = [tuple(x) + (None,) * (5 - len(x)) for x in P]
        return sorted(steps, key=lambda x: (x[0], x[1] if isinstance(x[1], str) else f"{x[1]:.3f}"))
