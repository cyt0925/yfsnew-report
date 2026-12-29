"""從錄影裡截出系統畫面的重點區塊，給簡報當靜態截圖用（2026-12-14 起簡報不再現場重播錄影）。

用法：python shots.py            # 照下面 SHOTS 全部重截，存到 deck/img/shot_*.jpg
     python shots.py r_filled   # 只截某幾張

每一張：跳到錄影裡的某個記號 → 找出那個區塊（記號的 focus，或這裡另外指定的選擇器）→ 以兩倍解析度截下那一塊。
錄影是假資料、已經 sanitize 過；重錄之後重跑這支，簡報上的截圖就會跟著換。"""
import io, os, sys, json, http.server, threading, functools, socket
from PIL import Image
from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__)); DECK = os.path.join(os.path.dirname(HERE), "deck")

# 檔名：(錄影, 記號, 要截的區塊（None＝用記號的 focus；"page"＝整個畫面）, 外圍留白 px)
SHOTS = {
    "home":      ("portal", "p_today", "page", 0),
    "today":     ("portal", "p_today", None, 14),
    "rounds":    ("stats", "r_filled", None, 12),
    "fun":       ("stats", "f_fun", None, 12),
    "cats":      ("stats", "f_cats", "#st-cats", 2),         # 只截表格、留白 2：表格下面緊接著一行說明文字，留白大了會截到半行
    "reasons":   ("stats", "v2", None, 12),
    "help":      ("guide", "g_help", None, 0),
    "history":   ("guide", "g_history", None, 10),
    "due":       ("guide", "g_due", None, 14),
    # 中控台有什麼（12/28）：圖表、本月改單＋最近的動作
    "charts":    ("portal", "p_charts", None, 12),
    "bottom":    ("portal", "p_bottom", None, 12),
    # 三個通路上方那排格子（lanes.py 把這三張上下疊成 deck/img/lanes_same.jpg）
    "lane_momo":   ("momo", "s1_start", "#stages", 10),
    "lane_shopee": ("shopee", "s1_start", "#stages", 10),
    "lane_pchome": ("pchome", "h_start", "#stages", 10),
    # 四個平台在做什麼（12/29）：每個平台三格畫面（收單、清單、產出），簡報上同時輪播
    "plat_shopee_1": ("shopee", "s1_preview", "page", 0),
    "plat_shopee_2": ("shopee", "s3_list", "page", 0),
    "plat_shopee_3": ("shopee", "s5_ship", "page", 0),
    "plat_momo_1":   ("momo", "s1_preview", "page", 0),
    "plat_momo_2":   ("momo", "s3_list", "page", 0),
    "plat_momo_3":   ("momo", "s5_result", "page", 0),
    "plat_pchome_1": ("pchome", "h_preview", "page", 0),
    "plat_pchome_2": ("pchome", "h_list", "page", 0),
    "plat_pchome_3": ("pchome", "h_zy_done", "page", 0),
}

s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()


class H(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass


threading.Thread(target=http.server.ThreadingHTTPServer(("127.0.0.1", port), functools.partial(H, directory=DECK)).serve_forever, daemon=True).start()

PAGE = """<!doctype html><meta charset=utf-8><link rel=stylesheet href=lib/rrweb.css>
<style>body{margin:0;overflow:hidden}.replayer-mouse,.replayer-mouse-tail{display:none!important}</style>
<div id=c></div><script src=lib/rrweb.min.js></script><script>
window.go = name => fetch('rec/' + name + '.json').then(r => r.json()).then(ev => { const t0 = ev[0].timestamp;
  document.getElementById('c').innerHTML = '';
  window.rp = new rrweb.Replayer(ev, { root: document.getElementById('c'), mouseTail: false, showWarning: false, triggerFocus: false,
    insertStyleRules: ['#admin-box{visibility:hidden !important}', '.ch-f .ch-go{white-space:nowrap;flex:none}',
      ':focus-visible{outline:none !important}'] });   // 重播時視窗 showModal 會把焦點放到關閉鈕，2026-12-24 版 ui.css 的焦點框（藍框）就會截進去
  window.marks = Object.fromEntries(ev.filter(e => e.type === 5).map(e => [e.data.payload.id, { t: e.timestamp - t0, focus: e.data.payload.focus || [] }]));
  window.end = ev[ev.length - 1].timestamp - t0; return true; });
window.box = sels => { const d = rp.iframe.contentDocument, f = rp.iframe.getBoundingClientRect(); let b = null;
  for (const s of sels) for (const el of d.querySelectorAll(s)) { const r = el.getBoundingClientRect(); if (!r.width || !r.height) continue;
    b = b ? { l: Math.min(b.l, r.left), t: Math.min(b.t, r.top), r: Math.max(b.r, r.right), b: Math.max(b.b, r.bottom) } : { l: r.left, t: r.top, r: r.right, b: r.bottom }; }
  return b && { x: b.l + f.left, y: b.t + f.top, w: b.r - b.l, h: b.b - b.t }; };
</script>"""
tmp = os.path.join(DECK, "_shots.html")
open(tmp, "w", encoding="utf-8").write(PAGE)
want = sys.argv[1:] or list(SHOTS)
try:
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path="/opt/pw-browsers/chromium")
        pg = b.new_page(viewport={"width": 1440, "height": 810}, device_scale_factor=2)
        pg.goto(f"http://127.0.0.1:{port}/_shots.html"); pg.wait_for_function("typeof window.go === 'function'")   # 不能寫 "window.go"：Playwright 會把函式當條件直接呼叫
        cur = None
        for key in want:
            rec, mark, sel, pad = SHOTS[key]
            if rec != cur:
                pg.evaluate("n => { window.marks = null; return go(n); }", rec); pg.wait_for_function("!!window.marks"); cur = rec
            m = pg.evaluate("k => marks[k]", mark)
            pg.evaluate("([t, e]) => rp.pause(Math.min(t + 60, e))", [m["t"], pg.evaluate("end")]); pg.wait_for_timeout(700)
            if isinstance(sel, str) and sel != "page":
                sel = [sel]
            if sel == "page":
                clip = {"x": 0, "y": 0, "width": 1440, "height": 810}
            else:
                bx = pg.evaluate("s => box(s)", sel or m["focus"])
                if not bx: print(f"  {key}: 找不到區塊 {sel or m['focus']}"); continue
                x0, y0 = max(0, bx["x"] - pad), max(0, bx["y"] - pad)
                clip = {"x": x0, "y": y0, "width": min(1440, bx["x"] + bx["w"] + pad) - x0, "height": min(810, bx["y"] + bx["h"] + pad) - y0}
            im = Image.open(io.BytesIO(pg.screenshot(clip=clip))).convert("RGB")
            out = os.path.join(DECK, "img", f"shot_{key}.jpg"); im.save(out, quality=88, optimize=True)
            print(f"  {key:<11} {rec}/{mark:<10} {im.size[0]}×{im.size[1]}  {os.path.getsize(out) // 1024} KB")
        b.close()
finally:
    os.remove(tmp)
