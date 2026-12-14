"""四段錄影的操作本體（rec_portal.py 灌完資料之後呼叫 run）：portal、stats、guide、survey。
每個記號另外拍一張圖到 rec/dbg/（不進錄影）；想放別的地方設環境變數 REC_DBG。設 REC_BOX=1 會印出每個記號的 focus 在畫面上的位置。

2026-12-02 以系統 2026-12-02.6 版重錄時改的：
- portal：PChome 卡片有數字、兩張圖畫四個通路；本月改單的大數字是「有改單的訂單佔比」（p_bottom 多帶 cost／log／rows／foot 幾個備用選擇器）。
- stats 後半：改單統計改版成四個大標（改單概況、處理階段與改單原因、各線別改單情形、明細資料），一個大標一個記號 v1～v4
  （Jerry 一開始定的是五個大標，同一天第三版把「處理階段」「改單原因」併成一塊，所以沒有 v5）；另外 v2_stage 是點「排單」那個階段之後。
  舊記號：t_cards 拿掉（四張數字卡變成一句話，就是 v1）；t_after、t_reasons、t_lines、t_monthly、t_top 還在，位置照新版面。
  通路切換：c_shopee／c_momo＝改單概況＋三個來源各幾次；c_shopee_why／c_momo_why＝通路修改內容、我方修改原因、系統自動下修原因三欄。
  c_xxx_detail 拿掉（改單明細現在收合在「明細資料」裡）。改單統計沒有 PChome，所以沒有 c_pchome。
- survey：q_saved 之後多 q_result（填寫結果總表，四個線別並排）、q_result_2（表格往下捲到步驟 3，各線別答得最不一樣的那一步）。

2026-12-14 以系統 2026-12-14.2 版重錄時改的：
- portal：首頁多了第五張卡「其他通路」（博客來、雅虎、東森；沒灌它的訂單，三個數字是 0）；本月改單多 PChome 一列（四列）。
- stats：改單統計變六個大標（多了 2 從訂單到出貨、4 各品類出貨情形）。新記號 f_fun（從訂單到出貨那一塊）、f_cats（各品類，點開一個有少出的品類）；
  v1～v4 的名字和意思不變（v2＝處理階段與改單原因，v3＝各線別，v4＝明細資料，大標號碼變成 3、5、6）。
  通路切換多 PChome（c_pchome、c_pchome_why）。通路那一頁的第 3 塊從「三個來源各一張卡」改成「收單後、出貨前」兩個階段，
  所以 c_xxx 的 focus 改成改單概況＋從訂單到出貨，c_xxx_why 改成整個第 3 塊。
- 不指定段落時只錄 portal、stats、guide（survey 簡報已經不用）。"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
DBG = os.environ.get("REC_DBG") or os.path.join(HERE, "dbg"); os.makedirs(DBG, exist_ok=True)
EDGE = (263, 430)          # 內容區左邊的留白：游標放這裡滾輪捲的是整頁（放在表格上會變成捲表格自己）


class R:
    """包一層：捲動、開新的一段、除錯截圖。"""
    def __init__(self, s):
        self.s, self.pg = s, s.pg
        # 哪個網址回 4xx／5xx 印出來（rec_common 只印「Failed to load resource」，看不出是哪一個）
        s.pg.on("response", lambda x: print(f"  [HTTP {x.status}] {x.url.replace(s.base, '')[:120]}") if x.status >= 400 else None)

    def begin(self, url, wait_sel, settle=900):
        """開始新的一段：換頁之後，把上一頁殘留的事件丟掉，從這一頁的第一個 Meta 事件算起。"""
        s, pg = self.s, self.pg
        s.events.clear()
        pg.goto(s.base + url); pg.wait_for_selector(wait_sel, timeout=20000); pg.wait_for_timeout(settle)
        i = next(k for k, e in enumerate(s.events) if e["type"] == 4)
        del s.events[:i]

    def go(self, url, wait_sel, timeout=15000):
        """同一段裡換頁。換完輕輕捲 2px 再捲回來：錄到一筆「捲到最上面」，重播用跳的（seek）跨頁時才不會沿用上一頁的捲動位置。"""
        pg = self.pg
        pg.goto(self.s.base + url); pg.wait_for_selector(wait_sel, timeout=timeout)
        pg.mouse.wheel(0, 2); pg.wait_for_timeout(130); pg.mouse.wheel(0, -2); pg.wait_for_timeout(130)

    def wheel(self, dy, step=34, pause=36, dx=False):
        n = max(1, int(abs(dy) / step)); sign = 1 if dy > 0 else -1
        for _ in range(n):
            self.pg.mouse.wheel(sign * step if dx else 0, 0 if dx else sign * step); self.pg.wait_for_timeout(pause)
        rest = abs(dy) - n * step
        if rest > 1:
            self.pg.mouse.wheel(sign * rest if dx else 0, 0 if dx else sign * rest)
        self.pg.wait_for_timeout(350)

    def scroll_to(self, sel, top=90, hover=(900, 420)):
        """用滾輪把某個元素捲到離視窗上緣 top 的地方（游標先放在會捲的那一塊上）。"""
        pg = self.pg
        pg.mouse.move(hover[0], hover[1], steps=14); pg.wait_for_timeout(150)
        for _ in range(4):
            y = pg.evaluate("s => document.querySelector(s).getBoundingClientRect().top", sel)
            if abs(y - top) < 6:
                break
            before = y
            self.wheel(y - top)
            if abs(pg.evaluate("s => document.querySelector(s).getBoundingClientRect().top", sel) - before) < 2:
                break                                                      # 捲到底了

    def mark(self, id, focus=None, wait=550, **kw):
        """記號。focus 裡每個元素那一刻在畫面上的位置順便印出來（整個在畫面外的會警告）。kw：想另外帶給簡報的備用選擇器。"""
        self.pg.wait_for_timeout(wait)
        self.s.mark(id, focus=focus or [], **kw)
        self.s.shot(os.path.join(DBG, id + ".png"))
        for sel in focus or []:
            b = self.pg.evaluate("s => { const e = document.querySelector(s); if (!e) return null; const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom].map(Math.round); }", sel)
            if not b or b[3] <= 0 or b[1] >= 810:
                print(f"  [警告] mark {id} 的 focus 不在畫面上：{sel} {b}")
            elif os.environ.get("REC_BOX"):
                print(f"     {id:<16} {b}  {sel}")


def rec_portal(r, info):
    s, pg = r.s, r.pg
    r.begin("/", "#chs .ch", settle=300)
    pg.wait_for_selector("#c-line svg"); pg.wait_for_selector("#c-bar svg"); pg.wait_for_selector("#log tbody tr"); pg.wait_for_timeout(900)
    pg.mouse.move(760, 300, steps=10)
    r.mark("p_start", focus=[".content > .head"])
    s.move_to("#tasks .task", nth=0); pg.wait_for_timeout(350)
    s.move_to("#tasks .task", nth=2, dx=.93); pg.wait_for_timeout(250)          # 停在那一格右邊的箭頭上，不要壓到字
    r.mark("p_today", focus=["section[aria-labelledby='h-tasks']"])
    r.scroll_to("#h-ch", top=78)
    s.move_to("#ch-coupang .stats"); pg.wait_for_timeout(300)
    s.move_to("#ch-shopee .stats"); s.move_to("#ch-momo .stats"); s.move_to("#ch-pchome .stats")
    # 第五張「其他通路」不帶過（簡報的說明框蓋在左下角）；最後停在它右邊的空白，不要壓在任何一張卡的數字上
    bb = pg.locator("#ch-other").bounding_box(); pg.mouse.move(bb["x"] + bb["width"] + 280, bb["y"] + bb["height"] * .45, steps=22); pg.wait_for_timeout(250)
    # 2026-12-01 版 PChome 卡片接上數字：卡片都要有數字（沒有數字的格子畫面上是「—」）。
    # 2026-12-11 版多了第五張「其他通路」（博客來、雅虎、東森，/other）：三個數字是待產拋單檔／待回後台／全部訂單，這裡沒灌它的訂單，都是 0。
    nums = pg.evaluate("[...document.querySelectorAll('#chs .ch')].map(c => [c.id, ...[...c.querySelectorAll('.stat .v')].map(v => v.innerText.replace(/\\s+/g, ' ').trim())])")
    assert [c[0] for c in nums] == ["ch-coupang", "ch-shopee", "ch-momo", "ch-pchome", "ch-other"], ("通路卡片變了", nums)
    assert all("—" not in v and v[:1].isdigit() for c in nums for v in c[1:]), ("通路卡片有空的數字", nums)
    print("   通路卡片:", nums)
    r.mark("p_channels", focus=["#chs"])
    r.scroll_to("#h-trend", top=78)
    r.mark("p_charts", focus=[".charts > .card:nth-child(1)", ".charts > .card:nth-child(2)"])
    # 在兩張圖上滑一下，提示框會跟著出來
    box = pg.locator("#c-line svg").bounding_box()
    pg.mouse.move(box["x"] + box["width"] * .30, box["y"] + box["height"] * .5, steps=18)
    pg.mouse.move(box["x"] + box["width"] * .78, box["y"] + box["height"] * .45, steps=45); pg.wait_for_timeout(500)
    box = pg.locator("#c-bar svg").bounding_box()
    pg.mouse.move(box["x"] + box["width"] * .28, box["y"] + box["height"] * .5, steps=22)
    # 停在四個通路都有出貨的那一天（提示框一個通路一列，停在都是 0 的週末沒東西看）
    assert pg.locator("#lg-line span").count() == 4 and pg.locator("#lg-bar span").count() == 4, "兩張圖應該畫四個通路"
    chs = [c["ship_7d"] for c in s.tc.get("/api/portal/summary").get_json()["channels"] if c.get("ship_7d")]
    best = max(range(pg.locator("#c-bar .hb").count()), key=lambda i: (sum(1 for c in chs if c[i]["value"] > 0), -abs(i - 4)))
    hb = pg.locator("#c-bar .hb").nth(best).bounding_box()
    pg.mouse.move(hb["x"] + hb["width"] * .5, box["y"] + box["height"] * .5, steps=30); pg.wait_for_timeout(500)
    assert pg.locator("#c-bar .tip").is_visible(), "未來 7 天那張圖的提示框沒出來"
    tip = pg.inner_text("#c-bar .tip").replace("\n", " ")
    assert all(c[best]["value"] > 0 for c in chs) and len(chs) == 4, ("提示框那一天不是四個通路都有出貨", tip)
    print("   提示框:", tip)
    r.mark("p_charts_tip", focus=[".charts > .card:nth-child(2)"])
    r.scroll_to(".content > .bottom", top=80)
    # 本月改單（2026-11-23 版）：酷澎、蝦皮特選、MOMO 各一列，大數字是「有改單的訂單佔比」，次數和拆解是下面的小字，最下面一行說明各通路計次方式不同。
    # 2026-12-08 版加 PChome（單位是「批」：同一個到貨日、同一個庫），變成四列
    assert pg.locator("#cost .cr").count() == 1 and pg.locator("#cost-ch .cr").count() == 3, "本月改單應該是四個通路各一列"
    assert pg.locator(".bottom .cr .v.pct").count() == 4 and "%" in pg.inner_text("#cost .cr .v") and pg.locator("#cost-ch .cost-foot").count() == 1, "本月改單的大數字應該是佔比"
    print("   本月改單:", pg.evaluate("[...document.querySelectorAll('.bottom .cr')].map(c => c.innerText.replace(/\\s+/g, ' ').trim())"))
    s.move_to("#cost .cr .v"); pg.wait_for_timeout(250)                      # 游標一列一列帶過
    for i in range(3):
        s.move_to("#cost-ch .cr .v", nth=i); pg.wait_for_timeout(250)
    s.move_to("#log tbody tr", nth=1)
    r.mark("p_bottom", focus=["section[aria-labelledby='h-cost']", "section[aria-labelledby='h-log']"], cost=["section[aria-labelledby='h-cost']"],
           log=["section[aria-labelledby='h-log']"], rows=["#cost", "#cost-ch .cr:nth-of-type(1)", "#cost-ch .cr:nth-of-type(2)", "#cost-ch .cr:nth-of-type(3)"], foot=["#cost-ch .cost-foot"])
    s.move_to("#nav a[href='/portal/stats']"); pg.wait_for_timeout(300)
    r.mark("p_go_stats", focus=["#nav a[href='/portal/stats']"])
    pg.wait_for_timeout(700)
    return s.save("portal")


def rec_stats(r, info):
    s, pg = r.s, r.pg
    po = info["live"]
    row = f"#tbody tr:has(button[data-open='{po}'])"
    r.begin("/coupang", "#tbody tr", settle=1200)
    pg.mouse.move(700, 360, steps=10)
    r.scroll_to("#stat-due-card", top=78, hover=(420, 300))          # 游標放在篩選區上捲整頁（放在清單上會變成捲清單自己）
    # 游標先到這一列中間、再橫著移到單號：直接從上面斜著下來會經過上一列單號下面的小標（「11/27 完成後又改」），
    # 它的說明框一跳出來剛好蓋在這一列的單號上，游標停進說明框裡就一直不消失（2026-12-02 版橫幅重排之後位置剛好對上）
    s.move_to(row + " td:nth-child(7)"); pg.wait_for_timeout(200)
    s.move_to(f"button[data-open='{po}']", steps=18); pg.wait_for_timeout(300)
    assert not pg.evaluate("[...document.querySelectorAll('#tbody .rt-tip')].some(t => getComputedStyle(t).display !== 'none')"), "清單上有小標的說明框開著，會蓋到單號"
    r.mark("r_list", focus=[row])
    s.click(f"button[data-open='{po}']")
    pg.wait_for_selector("#dlg-po[open]", timeout=15000); pg.wait_for_selector("#po-rounds #rd-ok", timeout=10000); pg.wait_for_timeout(800)
    s.shot(os.path.join(DBG, "r_open_top.png"))
    # 視窗裡往下捲到修改紀錄
    bb = pg.locator("#dlg-po").bounding_box()
    r.scroll_to("#po-rounds", top=bb["y"] + 150, hover=(bb["x"] + bb["width"] / 2, bb["y"] + bb["height"] / 2))
    r.mark("r_open", focus=["#po-rounds"])
    # 像同事那樣填：階段 → 做了什麼 → 主因 → 說明
    s.move_to("#rd-stage"); pg.wait_for_timeout(300)
    pg.select_option("#rd-stage", "2"); pg.wait_for_timeout(700)
    s.click("#po-rounds .rd-kind[value='date']"); pg.wait_for_timeout(500)
    s.click("#po-rounds .rd-reason[value='產能不及']"); pg.wait_for_timeout(300)
    s.click("#po-rounds .rd-reason[value='約倉問題']"); pg.wait_for_timeout(300)
    s.type("#rd-note", "酷澎下修 2 項；到貨日另約，等後台更新", delay=60)
    r.mark("r_filled", focus=["#po-rounds"])
    s.click("#rd-ok")
    pg.wait_for_function("document.querySelector('#po-rounds').innerText.includes('處理 1 次')", timeout=8000)
    pg.mouse.move(bb["x"] + bb["width"] / 2, bb["y"] + 260, steps=16)
    r.mark("r_done", focus=["#po-rounds"], wait=900)
    pg.wait_for_timeout(600)
    pg.keyboard.press("Escape"); pg.wait_for_timeout(500)

    # 改單統計（2026-12-10 版，六個大標）：頁面從上到下是「待處理：處理完成後又有改動的 PO」→ 1 改單概況 → 2 從訂單到出貨 → 3 處理階段與改單原因
    # → 4 各品類出貨情形 → 5 各線別改單情形 → 6 明細資料（每月統計、各階段的處理內容、處理次數最多的 PO、計算方式說明，都收合；選好幾個月時每月統計自己展開）。
    # 2 和 4 是 2026-12-10 新加的（主管要看「最後造成什麼影響」），記號 f_fun、f_cats；其他記號名字照舊、意思照舊（v2＝處理階段與改單原因，v3＝各線別，v4＝明細資料）。
    # 期間是 seed_portal 算的（info["period"]）：灌的資料最早、最晚到貨的月份。等的是統計那支 API 回來，不看表格列數。
    r.go("/portal/stats", "#st-kpi .say"); pg.wait_for_timeout(900)
    for sel, v in (("#st-from", info["period"][0]), ("#st-to", info["period"][1])):
        if pg.input_value(sel) == v:
            continue
        s.move_to(sel); pg.wait_for_timeout(250)
        with pg.expect_response(lambda x: "/api/master/stats?" in x.url and x.status == 200, timeout=10000):
            pg.evaluate("([q, v]) => { const e = document.querySelector(q); e.value = v; e.dispatchEvent(new Event('change', { bubbles: true })); }", [sel, v])
        pg.wait_for_timeout(700)
    assert (pg.input_value("#st-from"), pg.input_value("#st-to")) == tuple(info["period"]), "改單統計的期間沒設成"
    pg.wait_for_selector("#st-fun .fb", timeout=10000); pg.wait_for_selector("#st-cats tr.cat-row", timeout=10000)
    CP = "#st-coupang"
    V = {1: f"{CP} section:has(#st-kpi)", 2: f"{CP} section:has(#st-who)", 3: f"{CP} section:has(#st-lines)"}     # 記號 v1～v3 照舊對到這三塊（大標號碼現在是 1、3、5）
    FUN, CATS = f"{CP} section:has(#st-fun)", f"{CP} section:has(#st-cats)"                                     # 大標 2、4（2026-12-10 新加）
    FOLD = {"months": "#st-fold-months", "stages": f"{CP} details:has(#st-stages)", "top": f"{CP} details:has(#st-top)", "how": f"{CP} details.st-how"}
    heads = pg.evaluate("[...document.querySelectorAll('#st-coupang .qn')].map(q => q.textContent.trim() + ' ' + q.nextElementSibling.textContent.trim())")
    assert heads == ["1 改單概況", "2 從訂單到出貨", "3 處理階段與改單原因", "4 各品類出貨情形", "5 各線別改單情形", "6 明細資料"], ("改單統計的大標變了", heads)
    txt = lambda sel: pg.inner_text(sel).replace("\n", " ")      # noqa: E731
    rows_of = lambda sel: pg.evaluate("s => [...document.querySelectorAll(s)].map(t => t.innerText.replace(/\\s+/g, ' ').trim())", sel)      # noqa: E731
    print("   酷澎 1 概況:", txt("#st-kpi"))
    print("   酷澎 待處理:", txt("#pending .sec-h"), "|", rows_of("#pd-table tbody tr"))
    print("   酷澎 2 從訂單到出貨:", rows_of("#st-fun > div"))
    print("   酷澎 3 階段與原因:", rows_of("#st-who .ptile"), pg.evaluate("[...document.querySelectorAll('#st-reasons .rcol')].map(c => [...c.querySelectorAll('tr')].map(t => t.innerText.replace(/\\s+/g, ' ').trim()))"))
    print("   酷澎 4 各品類:", rows_of("#st-cats tr"))
    print("   酷澎 5 各線別:", rows_of("#st-lines tr"))
    print("   酷澎 6 每月:", rows_of("#st-months tr"))

    # 1 改單概況：一句話（幾張 PO、幾張有修改紀錄、佔比、處理幾次、平均每張幾次）
    s.move_to("#st-kpi .say em", nth=0); pg.wait_for_timeout(250); s.move_to("#st-kpi .say em", nth=1); pg.wait_for_timeout(250)
    s.move_to("#st-kpi .say", dx=.97, dy=1.3)                                    # 最後停在句子右下的空白，不要壓在佔比的數字上
    r.mark("v1", focus=[V[1]], say=["#st-kpi .say"], since=["#st-since"], tabs=["#ch-tabs"])
    # 待處理：處理完成後又有改動的 PO（在 1 上面，不收合）
    s.move_to("#pd-table tbody tr", nth=0)
    r.mark("t_after", focus=["#pending"])
    # 2 從訂單到出貨：原始下單 → 進系統時的出貨量 → 目前出貨（箱數、金額），兩段箭頭寫少了多少。游標從左到右帶過三格
    assert pg.locator("#st-fun .fb").count() == 3 and pg.locator("#st-fun .fa:not(.zero)").count() == 2, ("從訂單到出貨兩段應該都有少", rows_of("#st-fun > div"))
    r.scroll_to(FUN, top=78)
    for i in range(3):
        s.move_to("#st-fun .fb", nth=i, dy=.4); pg.wait_for_timeout(300)
    r.mark("f_fun", focus=[FUN], fun=["#st-fun"], boxes=["#st-fun .fb"], note=["#st-fun-note"])
    # 3 處理階段與改單原因：上面一排階段、下面下修／改交期倉別／拆單各一欄主因
    r.scroll_to(V[2], top=78)
    s.move_to("#st-who .ptile", nth=1); pg.wait_for_timeout(250); s.move_to("#st-who .ptile", nth=3)
    r.mark("v2", focus=[V[2]], who=["#st-who"], reasons=["#st-reasons"])
    s.move_to("#st-reasons .rcol:nth-child(1) tbody tr", nth=0); pg.wait_for_timeout(250); s.move_to("#st-reasons .rcol:nth-child(2) tbody tr", nth=0)
    r.mark("t_reasons", focus=["#st-reasons"], who=["#st-who"], block=[V[2]], qty=["#st-reasons .rcol:nth-child(1)"], date=["#st-reasons .rcol:nth-child(2)"], split=["#st-reasons .rcol:nth-child(3)"])
    # 點一個階段（排單）：下面三欄只算那個階段。看完點回「全部階段」
    with pg.expect_response(lambda x: "/api/master/stats/rounds?" in x.url and x.status == 200, timeout=10000):
        s.click("#st-who .ptile[data-pick='2']")
    pg.wait_for_function("document.querySelector(\"#st-who .ptile[data-pick='2']\").classList.contains('on') && document.querySelector('#st-reasons .rcol thead').innerText.includes('共')", timeout=8000)
    pg.wait_for_timeout(500)
    print("   酷澎 3 點排單:", pg.evaluate("[...document.querySelectorAll('#st-reasons .rcol')].map(c => [...c.querySelectorAll('tr')].map(t => t.innerText.replace(/\\s+/g, ' ').trim()))"))
    s.move_to("#st-reasons .rcol:nth-child(1) tbody tr", nth=0)
    r.mark("v2_stage", focus=[V[2]], who=["#st-who"], reasons=["#st-reasons"], picked=["#st-who .ptile.on"])
    pg.wait_for_timeout(500)
    s.click("#st-who .ptile[data-pick='']")
    pg.wait_for_function("document.querySelector(\"#st-who .ptile[data-pick='']\").classList.contains('on')", timeout=8000); pg.wait_for_timeout(400)
    # 4 各品類出貨情形：點開一個有少出的品類（展開那一類有少出的商品和 PO）。挑展開後列數少的（洗髮護髮），整張表才放得進一個畫面
    r.scroll_to(CATS, top=78)
    cats = pg.evaluate("[...document.querySelectorAll('#st-cats tr.cat-row:not(.none)')].map(t => t.dataset.cat)")
    pick = next((c for c in ("洗髮護髮", "衣物清潔") if c in cats), cats[0])
    ROWC = f"#st-cats tr.cat-row[data-cat='{pick}']"
    s.move_to(ROWC + " td:nth-child(1)", dx=.35); pg.wait_for_timeout(300)
    pg.locator(ROWC).click(); pg.wait_for_selector(f"{ROWC}.open", timeout=5000); pg.wait_for_timeout(500)
    print("   酷澎 4 點開", pick, ":", rows_of("#st-cats tr.cat-in"))
    s.move_to(f"#st-cats tr.cat-in:not(.h)", nth=0, dx=.25, dy=.5); pg.wait_for_timeout(300)
    b = pg.evaluate("s => { const r = document.querySelector(s).getBoundingClientRect(); return [r.top, r.bottom]; }", "#st-cats")
    assert b[0] > 0 and b[1] < 806, ("各品類那張表放不進畫面", b)
    r.mark("f_cats", focus=["#st-cats"], block=[CATS], opened=[ROWC, f"#st-cats tr.cat-in"], cat=pick)
    pg.wait_for_timeout(600)
    # 5 各線別改單情形
    r.scroll_to(V[3], top=78)
    # 2026-11-20 版各線別多了原始下單、目前出貨、少出三欄：1440 寬放得下（字會折行），哪天再加欄位放不下、要左右捲了，這裡會講
    over = pg.evaluate("(() => { const w = document.querySelector('#st-lines').closest('.tbl-wrap'); return w.scrollWidth - w.clientWidth; })()")
    cols = pg.evaluate("[...document.querySelectorAll('#st-lines thead th')].map(x => x.innerText.trim())")
    assert cols[-3:] == ["原始下單", "目前出貨", "少出"], ("各線別最後三欄不是金額那三欄", cols)
    if over > 1:
        print(f"  [警告] 各線別的表格比卡片寬 {over}px，右邊的欄位在畫面外")
    r.mark("v3", focus=[V[3]])
    s.move_to("#st-lines tbody tr", nth=0)
    r.mark("t_lines", focus=[V[3]], table=["#st-lines"])
    # 6 明細資料：大標本身只是一行字，底下四張收合的卡（期間選了好幾個月，每月統計自己展開）
    assert pg.evaluate("document.querySelector('#st-fold-months').open"), "每月統計沒有自己展開"
    r.scroll_to(f"{CP} .sec-h.q5", top=78)
    r.mark("v4", focus=[f"{CP} .sec-h.q5", FOLD["months"], FOLD["stages"], FOLD["top"], FOLD["how"]], head=[f"{CP} .sec-h.q5"])
    s.move_to("#st-months tbody tr", nth=0)
    r.mark("t_monthly", focus=[FOLD["months"]], table=["#st-months"])
    # 處理次數最多的 PO：收合在明細資料裡，點開才看得到
    s.click(FOLD["top"] + " > summary"); pg.wait_for_function("document.querySelector('#st-top').closest('details').open", timeout=5000); pg.wait_for_timeout(400)
    r.scroll_to(FOLD["top"], top=78)
    s.move_to("#st-top tbody tr", nth=0)
    r.mark("t_top", focus=[FOLD["top"]])
    pg.wait_for_timeout(700)

    # 切換通路：蝦皮特選、MOMO、PChome（2026-12-08 版 PChome 也有改單統計，c_pchome 是新的）。三個通路同一種排法：
    #   1 改單概況（一句話）→ 2 從訂單到出貨（原始訂單 → 調整後訂單（下採）→ 最終出貨，箱數）→ 3 改單階段與原因（上面「收單後、出貨前」兩格，下面一個階段一欄原因）
    #   → 4 各品類改單情形 → 5 各線別 → 6 明細資料
    #   c_xxx＝切過去之後最上面：改單概況那句話＋從訂單到出貨（原本是概況＋「三個來源各幾次」那排卡片，2026-12-08 版那排改成兩個階段，搬到第 3 塊）；
    #   c_xxx_why＝第 3 塊：兩個階段各幾次，下面各階段的原因（改了什麼、為什麼改）
    assert pg.evaluate("[...document.querySelectorAll('#ch-tabs .ch-tab')].map(b => b.dataset.ch).join()") == "coupang,shopee,momo,pchome", "改單統計的通路變了"
    CX = "#st-chbox"
    for ch in ("shopee", "momo", "pchome"):
        pg.mouse.move(*EDGE, steps=16); pg.wait_for_timeout(150)
        r.wheel(-pg.evaluate("scrollY"), step=90, pause=24)
        assert pg.evaluate("scrollY") == 0
        with pg.expect_response(lambda x: f"/api/portal/chstats?ch={ch}&" in x.url and x.status == 200, timeout=10000):
            s.click(f"#ch-tabs .ch-tab[data-ch='{ch}']")
        pg.wait_for_function("ch => !document.querySelector('#st-chbox').hidden && document.querySelector('#ch-tabs .ch-tab.on').dataset.ch === ch && document.querySelectorAll('#cx-fun .fb').length === 3 "
                             "&& document.querySelectorAll('#cx-who .ptile').length === 2 && document.querySelectorAll('#cx-why .rcol').length === 2 && document.querySelectorAll('#cx-events tbody tr').length > 0", arg=ch, timeout=10000)
        pg.wait_for_timeout(700)
        heads = pg.evaluate("[...document.querySelectorAll('#st-chbox .qn')].map(q => q.textContent.trim() + ' ' + q.nextElementSibling.textContent.trim())")
        assert heads == ["1 改單概況", "2 從訂單到出貨", "3 改單階段與原因", "4 各品類改單情形", "5 各線別改單情形", "6 明細資料"], ("改單統計的大標變了", ch, heads)
        print(f"   {ch} 1:", txt("#cx-kpi"), "|", txt("#st-since"))
        print(f"   {ch} 2:", rows_of("#cx-fun > div"))
        print(f"   {ch} 3:", rows_of("#cx-who .ptile"), pg.evaluate("[...document.querySelectorAll('#cx-why .rcol')].map(c => [...c.querySelectorAll('tr')].map(t => t.innerText.replace(/\\s+/g, ' ').trim()))"))
        print(f"   {ch} 4:", rows_of("#cx-cats tr"))
        print(f"   {ch} 5:", rows_of("#cx-lines tr"))
        print(f"   {ch} 6 每月:", rows_of("#cx-months tr"), "|", txt("#cx-detail > summary"))
        K, F, W = f"{CX} section:has(#cx-kpi)", f"{CX} section:has(#cx-fun)", f"{CX} section:has(#cx-who)"
        r.scroll_to(K, top=78, hover=EDGE)
        s.move_to("#cx-kpi .say em", nth=0); pg.wait_for_timeout(250)
        for i in range(3):
            s.move_to("#cx-fun .fb", nth=i, dy=.4); pg.wait_for_timeout(250)
        r.mark(f"c_{ch}", focus=[K, F], say=[K], fun=[F], block=[K, F], tabs=["#ch-tabs"])
        pg.wait_for_timeout(500)
        r.scroll_to(W, top=78, hover=EDGE)
        s.move_to("#cx-who .ptile", nth=0); pg.wait_for_timeout(250); s.move_to("#cx-why .rcol:nth-child(1) tbody tr", nth=0); pg.wait_for_timeout(250)
        s.move_to("#cx-why .rcol:nth-child(2) tbody tr", nth=0)
        r.mark(f"c_{ch}_why", focus=[W], who=["#cx-who"], why=["#cx-why"], after=["#cx-why .rcol:nth-child(1)"], before=["#cx-why .rcol:nth-child(2)"], block=[W],
               cats=[f"{CX} section:has(#cx-cats)"], lines=[f"{CX} section:has(#cx-lines)"])
        pg.wait_for_timeout(700)
    return s.save("stats")


def rec_survey(r, info):
    """通路作業問卷（/survey）：選線別 → 步驟 1「上傳檔案」（兩個通路現在的做法＋PChome 的題目）→ 點選 → 系統自動儲存。填的人就是登入的帳號。
    挑步驟 1 是因為它整段放得進一個畫面（兩邊的做法＋前兩題）；步驟 3「待產 EIP 採購單」比較長，第二題會被最下面那一條擋住。"""
    s, pg = r.s, r.pg
    Q = lambda n: f".q:has(input[name='q{n}'])"                                    # noqa: E731 — 第 n 題那一格
    opt = lambda n, v: f"input[name='q{n}'][value='{v}']"                          # noqa: E731
    r.begin("/survey", "#lines label", settle=900)
    if pg.query_selector("#admin-box"):                                            # 登入的帳號是管理員時多一塊「填寫狀況」，等它讀完
        pg.wait_for_function("!document.querySelector('#admin-who').textContent.includes('讀取中')", timeout=8000)
    pg.mouse.move(720, 400, steps=10)
    r.mark("q_start", focus=["header .in", ".wrap > .lead", "#line-box"], line=["#line-box"])
    s.move_to("#lines label", nth=1); pg.wait_for_timeout(300)
    pg.locator("#lines input[value='瑪氏']").click(); pg.wait_for_function("document.querySelector('#qs').className === ''", timeout=5000); pg.wait_for_timeout(600)
    # 步驟 1「上傳檔案」捲到黏在最上面的「線別」框正下方
    r.scroll_to("#s0", top=122, hover=(720, 520))
    STEP = ["#s0", "#s0 + .lead", "#s0 ~ .now", "#s0 ~ .ask", Q(1), Q(2)]
    bar, sticky = pg.locator(".bar").bounding_box()["y"], pg.locator("#line-box").bounding_box()
    q2 = pg.locator(Q(2)).bounding_box(); pill = pg.locator("#s0 .n").bounding_box()
    assert q2["y"] + q2["height"] < bar - 4, ("第 2 題被最下面那一條擋到了", q2, bar)
    assert pill["y"] > sticky["y"] + sticky["height"] + 4, ("步驟標題被線別框擋到了", pill, sticky)
    assert "上傳檔案" in pg.inner_text("#s0")
    s.move_to("#s0 ~ .now > div", nth=0, dy=.3); pg.wait_for_timeout(350); s.move_to("#s0 ~ .now > div", nth=1, dy=.3)
    r.mark("q_step", focus=STEP, now=["#s0 ~ .now"], ask=[Q(1), Q(2)])
    pg.wait_for_timeout(500)
    for n, v in ((1, "Excel"), (2, "不會變（跟 MOMO 一樣）")):
        s.move_to(opt(n, v)); pg.locator(opt(n, v)).click(); pg.wait_for_timeout(500)
    pg.wait_for_function("document.querySelector('#state').textContent.startsWith('已儲存')", timeout=8000)
    pg.mouse.move(980, 700, steps=10)
    r.mark("q_answer", focus=[Q(1), Q(2)], step=STEP)
    pg.wait_for_timeout(500)
    # 往下捲一點，把這一步的第三題也答完
    r.scroll_to("#s0 ~ .ask", top=150, hover=(720, 520))
    v = "匯入後在清單上改（跟 MOMO 一樣）"
    s.move_to(opt(3, v)); pg.locator(opt(3, v)).click(); pg.wait_for_timeout(450)
    pg.wait_for_function("document.querySelector('#cnt').textContent.includes('已答 3／') && document.querySelector('#state').textContent.startsWith('已儲存') "
                         "&& document.querySelector('#lines').innerText.includes('已填 3 項')", timeout=8000)
    s.move_to("#state", dx=1.5, dy=.8); pg.wait_for_timeout(300)                # 游標停在「已儲存」右邊，不要蓋到字
    r.mark("q_saved", focus=[Q(1), Q(2), Q(3), ".bar"], bar=[".bar"], line=["#line-box"], asked=[Q(1), Q(2), Q(3)])
    pg.wait_for_timeout(800)

    # 填寫結果總表（/survey/result，2026-11-23 版新增，僅管理員）：一題一列、四個線別並排，各線別答案不一樣的那一列有底色。
    # 寶僑、紙品、潔品那三份是 seed_survey 事先替同事填的；瑪氏那一份（另一位同事）留到這裡才送，原因寫在 seed_survey.py 開頭。
    if info.get("survey_late"):
        info["survey_late"]()
    r.go("/survey/result", "#result tbody tr.step"); pg.wait_for_timeout(700)
    who = pg.evaluate("[...document.querySelectorAll('#result thead th')].map(t => t.innerText.replace(/\\s+/g, ' ').trim())")
    assert len(who) == 6 and all("尚無人填寫" not in w for w in who), ("總表有線別沒人填", who)
    assert pg.locator("#result tbody tr.differ").count() == 6 and pg.locator("#result .none").count() > 0, "「答案不一致」的列數跟 seed_survey 編的不一樣"
    print("   問卷總表:", who)
    for row in pg.evaluate("[...document.querySelectorAll('#result tbody tr')].map(t => (t.className.trim() ? '[' + t.className.trim() + '] ' : '') + [...t.cells].map(c => c.innerText.replace(/\\s+/g, ' ').trim()).join(' | '))"):
        print("     ", row)
    HEAD = ["#result thead th:first-child", "#result thead th:last-child"]        # 表頭黏在上面的是每一格（th），不是 thead：表格捲下去之後 thead 自己在畫面外
    pg.mouse.move(760, 430, steps=14); pg.wait_for_timeout(200)
    s.move_to("#result tbody tr:nth-child(2) td:nth-child(4)"); pg.wait_for_timeout(250); s.move_to("#result tbody tr:nth-child(4) td:nth-child(3)")
    r.mark("q_result", focus=[".tw"], head=HEAD, step1=[f"#result tbody tr:nth-child({i})" for i in (1, 2, 3, 4, 5)], differ=["#result tbody tr.differ"],
           bar=[".wrap > .bar"], title=["header .in"])
    pg.wait_for_timeout(600)
    # 表格自己會捲（表頭黏在上面）：往下捲到步驟 3「待產 EIP 採購單」，這一步各線別答得最不一樣（下採單位、業務怎麼改下採、怎麼分檔）
    STEP3 = "#result tbody tr:nth-child(10)"
    assert "步驟 3" in pg.inner_text(STEP3)
    th = pg.locator("#result thead").bounding_box()
    r.scroll_to(STEP3, top=th["y"] + th["height"] + 2, hover=(760, 430))
    s.move_to("#result tbody tr:nth-child(11) td:nth-child(3)"); pg.wait_for_timeout(250); s.move_to("#result tbody tr:nth-child(13) td:nth-child(4)")
    r.mark("q_result_2", focus=[".tw"], head=HEAD, step3=[f"#result tbody tr:nth-child({i})" for i in (10, 11, 12, 13, 14, 15)])
    pg.wait_for_timeout(800)
    return s.save("survey")


MANUAL_OK = ("common_home", "momo_side", "momo_buy", "momo_eip", "momo_eip_filled", "momo_marsback")     # 會出現在錄影裡的手冊截圖（都是空系統或假資料拍的）


def rec_guide(r, info):
    s, pg = r.s, r.pg
    # 手冊截圖只放行上面那幾張：其他的（酷澎那幾章是拿範例檔拍的）不載入，錄影和簡報資料夾裡都不會有
    def gate(route):
        name = route.request.url.split("/")[-1].split("?")[0].rsplit(".", 1)[0]
        route.continue_() if name in MANUAL_OK else route.abort()
    pg.route("**/static/manual/*", gate)

    r.begin("/momo", "#stages .st", settle=1200)
    pg.mouse.move(700, 380, steps=10); pg.wait_for_timeout(300)
    s.click("#help-btn"); pg.wait_for_selector("#help-dr.open .det", timeout=15000)
    pg.wait_for_function("() => { const i = [...document.querySelectorAll('#help-dr .det img')]; return i.length > 0 && i.every(x => x.complete && x.naturalWidth > 0); }", timeout=15000)
    pg.wait_for_timeout(900)
    s.move_to("#help-body", dy=.3)
    r.mark("g_help", focus=["#help-dr"])
    r.wheel(330); pg.wait_for_timeout(500)
    s.click("#help-next")
    pg.wait_for_function("() => { const i = [...document.querySelectorAll('#help-dr .det img')]; return i.length > 0 && i.every(x => x.complete && x.naturalWidth > 0); }", timeout=15000)
    pg.wait_for_timeout(900)
    s.click("#help-x"); pg.wait_for_timeout(500)
    s.click("#hs-open"); pg.wait_for_selector("#hs-dlg[open]", timeout=8000); pg.wait_for_selector("#hs-table tbody tr", timeout=8000); pg.wait_for_timeout(700)
    s.move_to("#hs-table tbody tr", nth=1)
    r.mark("g_history", focus=["#hs-dlg"])
    # 換成「全部紀錄」、只看今天（全部有好幾百筆，錄影檔會多 1.6 MB）
    s.move_to("#hs-from"); pg.wait_for_timeout(200); pg.fill("#hs-from", info["today"].isoformat()); pg.wait_for_timeout(350)
    s.move_to("#hs-scope"); pg.wait_for_timeout(250); pg.select_option("#hs-scope", "all")
    # 等清單換成「今天、全部系統」：每一列都是今天的，而且不只 MOMO 一個系統（不能用筆數比：MOMO 自己的歷程可能比今天全部的還多）
    pg.wait_for_function("d => { const r = [...document.querySelectorAll('#hs-table tbody tr')]; return r.length > 3 && r.every(x => x.innerText.includes(d)) "
                         "&& r.some(x => x.innerText.includes('酷澎訂單管理系統')); }", arg=info["today"].isoformat(), timeout=10000); pg.wait_for_timeout(700)
    s.move_to("#hs-table tbody tr", nth=3)
    r.mark("g_history_all", focus=["#hs-dlg"])
    s.click("#hs-close"); pg.wait_for_timeout(400)

    # 使用手冊：停在最上面那一章（上面沒有別的圖，重播時位置不會跑掉）。這一頁在 1440 寬會比視窗寬，往右捲一點內容才完整
    r.go("/manual", "#mn-toc a")
    pg.wait_for_function("() => { const i = document.querySelector('#c1 .shot img'); return i && i.complete && i.naturalWidth > 0; }", timeout=15000)
    pg.wait_for_timeout(900)
    pg.mouse.move(900, 430, steps=14); pg.wait_for_timeout(200)
    over = pg.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
    if over > 4:
        r.wheel(min(over, 204), dx=True)
    r.wheel(170)
    s.move_to("#c1 .det h3"); pg.wait_for_timeout(200)
    r.mark("g_manual", focus=["#c1 .det"])
    r.wheel(300)
    s.move_to("#mn-toc a[href='#c5']"); pg.wait_for_timeout(300)

    r.go("/handbook", "iframe.sop-frame")
    pg.frame_locator("iframe.sop-frame").locator("h1").wait_for(timeout=15000); pg.wait_for_timeout(1200)
    pg.mouse.move(900, 450, steps=12)
    r.mark("g_handbook", focus=["iframe.sop-frame"])
    r.wheel(520)
    r.mark("g_handbook_2", focus=["iframe.sop-frame"])

    r.go("/coupang?due=1", "#tbody tr .due-chip"); pg.wait_for_timeout(1000)
    r.scroll_to("#stat-due-card", top=78, hover=(420, 300))
    s.move_to("#stat-due-card"); pg.wait_for_timeout(400)
    s.move_to("#tbody .due-chip", nth=1, dx=-.6)                                 # 停在「剩 N 天」左邊的空白，不要壓到到貨日和倉別
    r.mark("g_due", focus=["#stat-due-card"] + [f"#tbody tr:nth-child({i}) td:has(.due-chip)" for i in (1, 2, 3)])
    pg.wait_for_timeout(700)
    pg.unroute("**/static/manual/*")
    out = s.save("guide")
    slim(out)
    return out


def slim(path):
    """手冊截圖不塞在錄影檔裡（一張轉成 PNG 文字要 0.4～0.8 MB）：把 rr_dataURL 拿掉，重播時讀 deck/sys/static/manual/ 的 jpg。"""
    import json, shutil
    from rec_common import DECK, OMS
    ev = json.load(open(path, encoding="utf-8")); used = set(); n = [0]

    def walk(o):
        if isinstance(o, dict):
            a = o.get("attributes")
            if isinstance(a, dict) and "sys/static/manual/" in str(a.get("src", "")):
                used.add(a["src"].split("sys/static/manual/")[1].split("?")[0])
                if a.pop("rr_dataURL", None):
                    n[0] += 1
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(ev)
    raw = json.dumps(ev, ensure_ascii=False); open(path, "w", encoding="utf-8").write(raw)
    # 簡報資料夾裡已經有的那幾張不蓋掉：momo_side.jpg 是手動把「倉別資料」（MOMO 倉庫地址、電話）塗掉過的，
    # 從系統再複製一次會把沒塗的蓋回來（公開網址上不能有）。系統那邊換了新截圖要更新時，自己看過、該塗的塗好再放。
    dst = os.path.join(DECK, "sys", "static", "manual"); os.makedirs(dst, exist_ok=True); copied, kept = [], []
    for name in sorted(used):
        if name.rsplit(".", 1)[0] in MANUAL_OK:
            src, to = os.path.join(OMS, "static", "manual", name), os.path.join(dst, name)
            if os.path.exists(to):
                kept.append(name + ("" if open(src, "rb").read() == open(to, "rb").read() else "（跟系統現在那張不一樣，沒動）"))
            else:
                shutil.copyfile(src, to); copied.append(name)
    print(f"guide: 拿掉 {n[0]} 張內嵌截圖，檔案剩 {len(raw) / 1e6:.2f} MB；deck/sys/static/manual/ 新複製：{copied or '沒有'}；原本就有、沒動：{kept}；"
          f"頁面上其他 {len(used) - len(copied) - len(kept)} 張手冊截圖沒有放（不在畫面上）")


DEFAULT = ("portal", "stats", "guide")      # 不指定時錄這三段。survey（通路作業問卷）簡報已經不用（deck/rec/survey.json 已刪），要錄得明講：python rec_portal.py survey


def run(s, info, only=None):
    s.open()
    r = R(s)
    out = {}
    for name, fn in (("portal", rec_portal), ("stats", rec_stats), ("guide", rec_guide), ("survey", rec_survey)):
        if name not in (only or DEFAULT):
            continue
        out[name] = fn(r, info)
    s.close()
    return out
