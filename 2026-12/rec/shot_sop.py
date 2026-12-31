"""SOP 檢索、QA 手冊的畫面（本機假資料：內容是為簡報另外寫的，不是正式的 SOP）。密碼只從環境變數 YFS_DEMO_PW 讀。
輸出到環境變數 OUT 指定的資料夾，看過再裁進 deck/img。"""
import base64, io, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rec_common import Session, DECK, PW
OUT = os.environ["OUT"]; os.makedirs(OUT, exist_ok=True)
s = Session("sop"); tc = s.tc

def img(name):
    raw = open(os.path.join(DECK, "img", name), "rb").read()
    r = tc.post("/api/sop/edit", data=json.dumps({"action": "upload", "payload": {"code": "DEMO", "dataUrl": "data:image/jpeg;base64," + base64.b64encode(raw).decode()}}), content_type="text/plain").get_json()
    assert r["ok"], r; return r["url"]
U = {k: img(f"zoom_plat_shopee_{k}.jpg") for k in (1, 2, 3)}
pic = lambda k: f"\n[圖]{U[k]}"
SHOPEE = [["上傳採購單", "從蝦皮後台下載採購單，拖曳到訂單系統的上傳區，系統會自動辨識訂單、線別與到貨日。" + pic(1)],
          ["產出 EIP 採購單", "到「待產採購單」勾選訂單，確認檢查結果為可產出，再按「產出 EIP 採購單」。" + pic(2)],
          ["產出拋單檔", "到「待產拋單檔」確認可出貨數量，缺貨的品項會列入待通知清單。" + pic(3)],
          ["通知缺貨", "到「待通知蝦皮」複製缺貨清單，通知後標示為已通知。"]]
gen = lambda *t: [[x, f"{x}，完成後在系統確認狀態。"] for x in t]
D = [("DEMO-SH-001", "蝦皮特選訂單處理與出貨", "寶僑", "蝦皮", SHOPEE), ("DEMO-CP-001", "酷澎新單整理與拉單", "瑪氏", "酷澎", gen("上傳訂單彙總表", "確認異動訂單", "標示拉單")),
     ("DEMO-CP-002", "酷澎驗收單簽名", "寶僑", "酷澎", gen("上傳驗收單", "確認簽名位置", "下載簽名檔")), ("DEMO-CP-003", "酷澎改單與原因記錄", "紙潔", "酷澎", gen("開啟訂單", "填寫改單原因", "完成處理")),
     ("DEMO-MO-001", "MOMO 入庫單處理", "瑪氏", "MOMO", gen("上傳入庫單", "產出採購單", "核對缺貨與效期")), ("DEMO-MO-002", "MOMO 入庫通知單標示", "寶僑", "MOMO", gen("上傳通知單", "確認短出品項", "下載列印")),
     ("DEMO-PC-001", "PChome 採購單處理", "寶僑", "PChome", gen("上傳採購單", "確認出貨方式", "產出拋單檔")), ("DEMO-SH-002", "蝦皮缺貨通知", "紙潔", "蝦皮", gen("確認缺貨清單", "通知窗口")),
     ("DEMO-YH-001", "雅虎訂單處理", "紙潔", "雅虎", gen("下載訂單", "匯入系統")), ("DEMO-GN-001", "竹運進貨嘜頭製作", "瑪氏", "通用", gen("上傳效期表", "上傳嘜頭檔", "下載列印"))]
for code, title, brand, plat, steps in D:
    p = {"code": code, "title": title, "brand": brand, "platform": plat, "modes": ["出貨"], "version": "v1.0", "date": "2026/12/04", "status": "現行",
         "purpose": "讓支援或新接手的同仁，可以依照步驟完成作業。", "overview": "下載訂單 → 上傳系統 → 產出文件 → 安排出貨", "steps": steps,
         "exceptions": ["數量不符時，先與業務確認再處理", "檔案無法辨識時，確認是否為後台原始檔"], "roles": [["營運同仁", "處理訂單與產出文件"], ["業務同仁", "確認數量與到貨日"]]}
    r = tc.post("/api/sop/edit", data=json.dumps({"action": "save", "payload": p}), content_type="text/plain").get_json(); assert r["ok"], (code, r)
Q = [("蝦皮採購單數量和系統不一致，怎麼處理？", "flow", "訂單資料有誤", ["蝦皮"], "上傳採購單後，數量與後台不同。", "重新從後台下載最新的採購單\n再次上傳，系統會列出差異\n確認差異後按「確認匯入」"),
     ("出貨前發現缺貨，需要通知誰？", "flow", "缺貨與數量下修", ["酷澎", "蝦皮"], "核對庫存後，可出貨數量不足。", "先在系統確認缺貨品項與數量\n通知業務同仁\n記錄改單原因"),
     ("MOMO 商品效期不足，可以出貨嗎？", "flow", "效期與允收期", ["MOMO"], "效期低於通路的允收標準。", "確認系統顯示的最低效期\n改用其他批號\n沒有合格批號時標示不出貨"),
     ("到貨日需要改期，要怎麼操作？", "flow", "改期、改倉", ["酷澎"], "原訂到貨日無法送達。", "在後台提出改期\n收到確認後更新系統\n記錄改期原因"),
     ("嘜頭列印後，頁數不對怎麼辦？", "flow", "嘜頭、標籤與出貨文件", ["竹運"], "列印頁數與箱數不同。", "確認是否有雙效期\n缺貨品項不會產出嘜頭\n重新下載後列印"),
     ("通路反映少收一箱，如何處理？", "comp", "驗收差異與申訴", ["PChome"], "驗收數量少於出貨數量。", "查詢出貨文件與簽收紀錄\n確認差異數量\n依通路規定提出申訴")]
r = tc.post("/api/qa/import", json={"list": [dict(question=q, cat=c, sub=b, platforms=pf, situation=si, steps=st, cause="", aliases="", sop_ref="") for q, c, b, pf, si, st in Q]}).get_json(); print(r)
# 動畫的每一格：存 sop_f<n>.jpg，並印出游標要移到哪裡（百分比）。deck.js 的 SOPDEMO 照這份填
W, H = 860, 430
from playwright.sync_api import sync_playwright
from PIL import Image
with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/opt/pw-browsers/chromium")
    pg = b.new_context(viewport={"width": W, "height": 900}, device_scale_factor=2.8, locale="zh-TW", timezone_id="Asia/Taipei").new_page()
    pg.set_default_timeout(8000)
    pg.on("pageerror", lambda e: print("page error", (e.stack or str(e))[:700]))
    pg.goto(s.base + "/login"); pg.fill("input[name=username]", "Jerry"); pg.fill("input[name=password]", PW); pg.click("button[type=submit]"); pg.wait_for_load_state()
    n, out = 0, []
    def top(loc, pad):                                  # 把某個元素捲到畫面上方
        loc.evaluate("(e, p) => window.scrollTo(0, e.getBoundingClientRect().top + scrollY - p)", pad); pg.wait_for_timeout(500)
    def tidy():                                         # 示範畫面收起篩選區，搜尋結果才會直接在搜尋框下面
        pg.evaluate("""() => { document.body.style.paddingBottom = '1500px'; document.getElementById('filters').style.setProperty('display', 'none', 'important');
          const k = document.getElementById('kwSuggest').parentElement; k.style.boxSizing = 'border-box'; k.style.paddingLeft = k.style.paddingRight = '22px';
          for (const root of [document, document.getElementById('view-qa')?.shadowRoot]) { if (!root) continue;
          for (const h of root.querySelectorAll('h2, .mobile-filter-toggle')) if (h.textContent.includes('篩選條件')) (h.matches('h2') ? h.parentElement : h).style.setProperty('display', 'none', 'important'); }
          for (const n of document.querySelectorAll('*')) if (n.childElementCount < 3 && n.textContent.startsWith('資料來源：YFS')) { let r = n; while (r && !r.textContent.includes('編輯模式')) r = r.parentElement; if (r && r.offsetHeight < 90) r.style.setProperty('display', 'none', 'important'); } }"""); pg.wait_for_timeout(200)
    def frame(cap, tab, target=None, dx=None):          # 截一格；target＝游標接下來要點的地方
        global n
        im = Image.open(io.BytesIO(pg.screenshot(clip=dict(x=0, y=0, width=W, height=H)))).convert("RGB"); im.save(f"{OUT}/sop_f{n}.jpg", quality=86, optimize=True)
        c = None
        if target:
            r = target.evaluate("e => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.width, r.height] }")
            c = [round((r[0] + (dx if dx else r[2] / 2)) / W * 100, 1), round((r[1] + r[3] / 2) / H * 100, 1)]
        out.append([n, tab, cap, c]); n += 1
    pg.goto(s.base + "/sop/"); pg.wait_for_load_state("networkidle"); pg.wait_for_timeout(800)
    q = pg.locator("input:visible").first; tidy(); top(q, 24)
    frame("輸入關鍵字", 0, q, 120)
    q.click(); pg.keyboard.type("蝦皮"); pg.wait_for_timeout(700); tidy(); top(q, 24)
    card = pg.locator("text=蝦皮特選訂單處理與出貨").first
    frame("找到需要的 SOP", 0, card)
    card.click(); pg.wait_for_timeout(900); tidy(); top(card, 40)
    frame("打開 SOP", 0)
    st = pg.locator(".step:visible", has_text="產出 EIP 採購單").first; top(pg.locator(".step:visible").first, 60)
    frame("選擇作業步驟", 0, st.locator(".step-t"))
    st.locator(".step-h").click(); pg.wait_for_timeout(900); tidy(); top(st, 14)
    frame("依圖文步驟操作", 0)
    pg.goto(s.base + "/sop/qa"); pg.wait_for_load_state("networkidle"); pg.wait_for_timeout(800)
    q = pg.locator("#view-qa input:visible").first; tidy(); top(q, 24)
    frame("輸入遇到的問題", 1, q, 120)
    q.click(); pg.keyboard.type("缺貨"); pg.wait_for_timeout(700); tidy(); top(q, 24)
    card = pg.locator("text=出貨前發現缺貨，需要通知誰？").first
    frame("找到相同問題", 1, card)
    card.click(); pg.wait_for_timeout(900); tidy(); top(card, 24)
    frame("依處理方式執行", 1)
    print(json.dumps(out, ensure_ascii=False)); b.close()
