"""第 17 頁「改單要選原因才能結案」的動畫畫面：從 deck/rec/stats.json（假資料）重播，取四個時間點。
收窄 #po-rounds 讓字放大；截到環境變數 OUT 指定的資料夾，並印出游標要移到哪裡（百分比），deck.js 的 RDDEMO 照這份填。"""
import http.server, io, json, os, socket, sys, threading, functools
from PIL import Image
from playwright.sync_api import sync_playwright
HERE = os.path.dirname(os.path.abspath(__file__)); DECK = os.path.join(os.path.dirname(HERE), "deck"); OUT = os.environ["OUT"]
W, H = int(os.environ.get("RW", 760)), int(os.environ.get("RH", 432))
class Hd(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        if self.path != "/_r.html": return super().do_GET()
        self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8"); self.end_headers(); self.wfile.write(PAGE.encode())
PAGE = """<!doctype html><meta charset=utf-8><link rel=stylesheet href=lib/rrweb.css><style>body{margin:0;overflow:hidden}iframe{border:0!important}.replayer-mouse,.replayer-mouse-tail{display:none!important}</style>
<div id=c></div><script src=lib/rrweb.min.js></script><script>window.boot = () => fetch('rec/stats.json').then(r => r.json()).then(ev => { const t0 = ev[0].timestamp; window.ev = ev;
 window.rp = new rrweb.Replayer(ev, { root: document.getElementById('c'), mouseTail: false, showWarning: false, triggerFocus: false, insertStyleRules: [':focus-visible{outline:none !important}'] });
 window.marks = Object.fromEntries(ev.filter(e => e.type === 5).map(e => [e.data.payload.id, e.timestamp - t0]));
 window.inputs = ev.filter(e => e.type === 3 && e.data.source === 5).map(e => [e.timestamp - t0, e.data.text, e.data.isChecked]); return true; });
window.tidy = top => { const d = rp.iframe.contentDocument, b = d.querySelector('#po-rounds'); document.body.style.background = '#fff';
 let x = d.getElementById('zz'); if (!x) { x = d.createElement('style'); x.id = 'zz'; d.head.appendChild(x); }
 x.textContent = '#po-rounds{position:fixed!important;left:0!important;top:' + top + 'px!important;width:%dpx!important;min-height:%dpx!important;box-sizing:border-box;margin:0!important;padding:14px 18px!important;background:#fff!important;z-index:2147483647}'; return b.getBoundingClientRect().height; };
window.at = s => { const r = rp.iframe.contentDocument.querySelector(s).getBoundingClientRect(); return [r.left, r.top, r.width, r.height]; };</script>""" % (W, H + 130)
s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
threading.Thread(target=http.server.ThreadingHTTPServer(("127.0.0.1", port), functools.partial(Hd, directory=DECK)).serve_forever, daemon=True).start()
with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/opt/pw-browsers/chromium")
    pg = b.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=2.4)
    pg.goto(f"http://127.0.0.1:{port}/_r.html"); pg.evaluate("boot()"); m = pg.evaluate("marks")
    ins = [i for i in pg.evaluate("inputs") if m["r_open"] < i[0] < m["r_filled"]]; print([i for i in ins if i[2]])
    ticks = [i[0] for i in ins if i[2]]                       # 勾選的時間：改交期、產能不及、約倉問題
    R = "#po-rounds .rd-reason[value='%s']"
    # (說明, 時間, 往上捲多少, 游標點哪裡, 要框起來的區塊)。前四格捲過上面的空表格，按鈕才在畫面裡
    plan = [("沒選原因", ticks[-2] - 60, -108, "#rd-ok", "#rd-reasons"), ("點選原因", ticks[-2] - 30, -108, R % "產能不及", None), ("再選一個", ticks[-1] - 30, -108, R % "約倉問題", None),
            ("選好原因", m["r_filled"], -108, "#rd-ok", None), ("完成", m["r_done"], 0, None, "#po-rounds tbody tr")]
    pct = lambda r: [round(r[0] / W * 100, 1), round(r[1] / H * 100, 1), round(r[2] / W * 100, 1), round(r[3] / H * 100, 1)]
    for n, (name, t, top, tgt, ring) in enumerate(plan):
        pg.evaluate("t => rp.pause(t)", t); pg.wait_for_timeout(700); pg.evaluate("t => tidy(t)", top); pg.wait_for_timeout(250)
        Image.open(io.BytesIO(pg.screenshot(clip=dict(x=0, y=0, width=W, height=H)))).convert("RGB").save(f"{OUT}/rd_f{n}.jpg", quality=88, optimize=True)
        r = pg.evaluate("s => at(s)", tgt) if tgt else None
        print(n, name, "cursor", r and [round((r[0] + r[2] / 2) / W * 100, 1), round((r[1] + r[3] / 2) / H * 100, 1)], "ring", ring and pct(pg.evaluate("s => at(s)", ring)), "off", pg.evaluate("rp.iframe.contentDocument.querySelector('#rd-ok').disabled"))
    b.close()
