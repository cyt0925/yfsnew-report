/* AI 流程再造 落實制度化 —— 簡報引擎
   （2026-12-14 起簡報不再重播錄影，系統畫面改用 rec/shots.py 從錄影截的圖；下面重播的程式留著備用）
   原本的做法：系統畫面不是影片也不是截圖，是用 rrweb 把「在本機假資料系統上的操作」錄成網頁事件，這裡重播。
   所以放大不會糊，而且每一步由講者按鍵才往下走。
   錄影檔在 rec/*.json，裡面的記號（mark）是每一步的分界；錄製腳本在 repo 的 tools/ 底下。 */
const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
const sleep = ms => new Promise(r => setTimeout(r, ms));
const el = (tag, cls) => { const e = document.createElement(tag); if (cls) e.className = cls; return e; };
const VER = ((document.currentScript || {}).src || '').split('v=')[1] || '1';   // 跟 deck.js 用同一個版本號，重錄後瀏覽器才會抓新的錄製檔
const load = name => fetch(`rec/${name}.json?v=${VER}`).then(r => r.json());
function swap(node, html) {                                // 換字：先淡出、換、再淡入
  if (!node || node.dataset.h === html) return; node.dataset.h = html;
  node.classList.add('swap'); setTimeout(() => { node.innerHTML = html; node.classList.remove('swap'); }, 280);
}

// ── 舞台縮放 ──
function fit() {
  const k = Math.min(innerWidth / 1920, innerHeight / 1080); $('#stage').style.transform = `scale(${k}) translate(-50%,-50%)`;
  // 封面的三色帶畫在舞台外面，視窗比 16:9 寬或高的時候顏色一路延伸到邊緣
  const sl = (innerWidth - 1920 * k) / 2, st = (innerHeight - 1080 * k) / 2, y1 = Math.round(st + 360 * k), y2 = Math.round(st + 720 * k);
  const b = document.querySelectorAll('#bleed i'); if (!b.length) return;
  document.getElementById('bleed').style.setProperty('--bx', Math.round(sl + 1220 * k) + 'px'); document.getElementById('bleed').style.setProperty('--k', k);
  b[0].style.top = '0'; b[0].style.height = y1 + 'px'; b[1].style.top = y1 + 'px'; b[1].style.height = (y2 - y1) + 'px'; b[2].style.top = y2 + 'px'; b[2].style.bottom = '0';
}
addEventListener('resize', fit); fit();

// ── 重播器 ──
class Rec {
  constructor(events, host) {
    this.host = host; this.t0 = events[0].timestamp; this.end = events[events.length - 1].timestamp - this.t0;
    this.marks = {}; events.filter(e => e.type === 5).forEach(e => this.marks[e.data.payload.id] = { t: e.timestamp - this.t0, ...e.data.payload });
    this.rp = new rrweb.Replayer(events, { root: host, mouseTail: false, skipInactive: false, speed: 1, showWarning: false, triggerFocus: false, insertStyleRules: ['#admin-box{visibility:hidden !important}', '.ch-f .ch-go{white-space:nowrap;flex:none}'] });   // 第二條：首頁通路卡片的「進入後台」不要折行（系統在某些時間字串下會折成兩行）
    this.rp.pause(0); this.timer = null; this.at = null;
    host.inert = true; try { this.rp.iframe.setAttribute('tabindex', '-1'); } catch (e) {}
  }
  has(id) { return !!(id && this.marks[id]); }
  focusOf(id) { return this.has(id) ? (this.marks[id].focus || []) : []; }
  jump(id) { clearInterval(this.timer); if (!this.has(id)) return; this.at = id; this.rp.pause(Math.min(this.marks[id].t + 60, this.end)); }
  play(id, speed) {                                    // 從現在演到某個記號，演完停住
    return new Promise(done => {
      clearInterval(this.timer); if (!this.has(id)) return done();
      const to = Math.min(this.marks[id].t + 60, this.end - 5), now = this.rp.getCurrentTime();
      if (now >= to) { this.jump(id); return setTimeout(done, 120); }
      if (!speed) speed = Math.max(1, Math.min(5, (to - now) / 4500));
      const t0 = performance.now(), max = (to - now) / speed + 1500; this.at = id;
      this.rp.setConfig({ speed }); this.rp.play(now);
      this.timer = setInterval(() => { if (this.rp.getCurrentTime() >= to || performance.now() - t0 > max) { clearInterval(this.timer); this.rp.pause(); setTimeout(done, 120); } }, 20);
    });
  }
  left(id) { return this.has(id) ? Math.max(0, Math.min(this.marks[id].t + 60, this.end - 5) - this.rp.getCurrentTime()) : 0; }   // 離某個記號還有多久（錄影時間）
  box(sels) {                                              // 重播出來的網頁裡，這些元素合起來佔哪一塊（原始座標）
    let doc; try { doc = this.rp.iframe.contentDocument; } catch (e) { return null; }
    let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9, hit = 0;
    for (const s of sels || []) { let e; try { e = doc.querySelector(s); } catch (err) { continue; } if (!e) continue; const r = e.getBoundingClientRect(); if (!r.width && !r.height) continue;
      hit++; x0 = Math.min(x0, r.left); y0 = Math.min(y0, r.top); x1 = Math.max(x1, r.right); y1 = Math.max(y1, r.bottom); }
    if (!hit) return null;
    x0 = Math.max(0, x0); y0 = Math.max(0, y0); x1 = Math.min(1440, x1); y1 = Math.min(810, y1);
    return x1 > x0 && y1 > y0 ? [x0, y0, x1 - x0, y1 - y0] : null;
  }
}
// 鏡頭：把某一塊放進 vw×vh 的窗裡。沒有指定就看整頁上緣。
function zoomFor(vw, vh, box, { pad = 40, maxZ = 2.1 } = {}) {
  const base = vw / 1440; return box ? Math.max(base, Math.min(vw / (box[2] + pad * 2), vh / (box[3] + pad * 2), base * maxZ)) : base;
}
function aim(cam, vw, vh, box, opt = {}) {
  const z = opt.z || zoomFor(vw, vh, box, opt); let x = 0, y = 0;
  if (box) {                                                // 框比窗還高（或寬）時靠上（靠左）對齊，不要置中把開頭切掉
    x = box[2] > vw / z - 16 ? box[0] - 8 : box[0] + box[2] / 2 - vw / z / 2;
    y = box[3] > vh / z - 16 ? box[1] - 8 : box[1] + box[3] / 2 - vh / z / 2;
  }
  x = Math.max(0, Math.min(1440 - vw / z, x)); y = Math.max(0, Math.min(810 - vh / z, y));
  cam.style.transform = `scale(${z}) translate(${-x}px,${-y}px)`;
  return { z, x, y };
}

// ── 單一示範視窗（中控台、改單統計、習慣） ──
class Demo {
  constructor(root) {
    this.root = root; this.win = $('.win', root); this.cam = $('.cam', root); this.recs = {}; this.cur = null; this.z = 1; this.x = 0; this.y = 0;
    this.ring = el('div', 'ring'); this.cam.append(this.ring); this.sayEl = el('div', 'say'); root.append(this.sayEl);
  }
  async add(name) { const host = el('div', 'rr-host'); this.cam.insertBefore(host, this.ring); this.recs[name] = new Rec(await load(name), host); }
  use(name) { for (const k in this.recs) this.recs[k].host.classList.toggle('on', k === name); this.cur = this.recs[name]; }
  get vw() { return this.win.offsetWidth; } get vh() { return this.win.offsetHeight; }
  frame(sels, opt) { const box = this.cur && sels && sels.length ? this.cur.box(sels) : null; Object.assign(this, aim(this.cam, this.vw, this.vh, box, opt));
    this.ring.style.borderWidth = (3 / this.z) + 'px'; this.ring.style.borderRadius = (12 / this.z) + 'px'; return box; }
  spot(sels) { const b = this.cur && sels && sels.length ? this.cur.box(sels) : null; this.ring.classList.toggle('on', !!b);
    if (b) Object.assign(this.ring.style, { left: b[0] - 8 + 'px', top: b[1] - 8 + 'px', width: b[2] + 16 + 'px', height: b[3] + 16 + 'px' }); return b; }
  say(note, box, at) {                                     // at: 'br' = 固定放右下角、'tl' = 左上角（框佔滿畫面、上下都放不下時用）
    const s = this.sayEl; if (!note) { s.classList.remove('on'); return; }
    s.innerHTML = `<b>${note[0]}</b>${note[1]}`;
    const b = box ? [(box[0] - this.x) * this.z, (box[1] - this.y) * this.z, box[2] * this.z, box[3] * this.z] : [30, 30, 0, 0];
    const w = s.offsetWidth, h = s.offsetHeight; let top = b[1] + b[3] + 28;
    if (top + h > this.vh - 16) top = b[1] - h - 28;
    if (top < 16) top = Math.max(16, this.vh - h - 24);
    let left = Math.max(20, Math.min(this.vw - w - 20, b[0]));
    if (at === 'br') { left = this.vw - w - 24; top = this.vh - h - 24; }
    if (at === 'tl') { left = 24; top = 24; }
    s.style.left = left + 'px'; s.style.top = top + 'px'; s.classList.add('on');
  }
}
// 照劇本走的示範場景。每一步：play 演到哪個記號（往前走時）／at 直接停在哪個記號；focus 鏡頭看哪裡（預設用記號自己帶的）；note 說明。
function demoScene(sec, demo, steps, hook) {
  return { el: sec, steps: steps.length, script: steps, async go(i, fwd) {
    const st = steps[i]; sec.classList.toggle('mini', !!st.mini);
    if (st.sub !== undefined) swap($('.dsub', sec), st.sub);
    if (hook) hook(i, st, fwd);
    if (st.rec) demo.use(st.rec);
    const rec = demo.cur, mark = st.play || st.at; demo.say(null);
    if (fwd && st.play && rec.has(st.play)) { demo.spot(null); if (st.pre) demo.frame(st.pre, st); await rec.play(st.play, st.speed); }
    else if (rec.has(mark)) { rec.jump(mark); await sleep(220); }
    const focus = st.wide ? null : (st.focus || rec.focusOf(mark));
    demo.frame(focus, st);
    const b = demo.spot(st.ring === false ? null : (st.ring || focus));
    demo.say(st.note, b, st.noteAt);
  } };
}
// 數字跳動：<span class="cnt" data-from="1" data-to="3">，所在的卡片出現時從 from 一格一格跳到 to
function countUp(el) {
  const from = +el.dataset.from || 0, to = +el.dataset.to, n = Math.abs(to - from), dir = to > from ? 1 : -1;
  const fmt = v => el.dataset.plain != null ? String(v) : v.toLocaleString('en-US');
  if (!n) return; clearTimeout(el._t); el.textContent = fmt(from);
  const hops = Math.min(n, 28), inc = Math.ceil(n / hops), gap = Math.max(40, Math.min(450, 900 / hops)); let v = from;
  const step = () => { v = dir > 0 ? Math.min(to, v + inc) : Math.max(to, v - inc); el.textContent = fmt(v); el.classList.remove('tick'); void el.offsetWidth; el.classList.add('tick'); if (v !== to) el._t = setTimeout(step, gap); };
  el._t = setTimeout(step, 700);
}
// 純文字的場景：一頁只按一次。有 data-at="n" 的元素會依 n 的順序自己出現，不用逐一點擊（使用者指定）
function staticScene(sec) {
  const els = $$('[data-at]', sec); let timers = [];
  const clear = () => { timers.forEach(clearTimeout); timers = []; };
  return { el: sec, steps: 1, async go() {                 // 只有一步：按一下進到這頁，內容自己依 data-at 的順序出現
      clear(); sec.classList.add('go');
      els.forEach(e => { if (!e.classList.contains('in')) timers.push(setTimeout(() => { e.classList.add('in'); $$('.cnt', e).forEach(countUp); }, 250 + (+e.dataset.at - 1) * 320)); }); },
    leave() { clear(); sec.classList.remove('go'); setTimeout(() => { if (!sec.classList.contains('on')) els.forEach(e => e.classList.remove('in')); }, 500); } };
}

// SOP 與 QA 手冊那頁的操作動畫：八格截圖（rec/shot_sop.py）依序播，游標先移過去再點。[第幾個分頁, 說明, 游標位置 %, 停多久]
const SOPDEMO = [
  [0, '輸入關鍵字', [16.5, 11], 1300], [0, '找到需要的 SOP', [16, 57.3], 1700], [0, '打開 SOP', null, 1500], [0, '選擇作業步驟', [13.5, 32.7], 1600], [0, '依圖文步驟操作', null, 3400],
  [1, '輸入遇到的問題', [16.5, 11], 1400], [1, '找到相同問題', [18.7, 38.3], 1700], [1, '依處理方式執行', null, 3600],
];
// 第 17 頁：沒選原因按不下去 → 點選 → 完成。畫面與游標位置由 rec/shot_reason.py 產生
const RDDEMO = [
  [0, '無法結案', [86.6, 75.2], 3600, 1100], [1, '點選改單原因', [5, 51.4], 1500], [1, '可選多個原因', [16.8, 61.1], 1500], [1, '按下完成', [86.6, 75.2], 1700], [2, '原因已記錄', null, 3800],
];
// 第 20 頁：兩個工具輪流播，一次只動一邊。畫面與游標位置由 rec/shot_tools.py 產生
const PGDEMO = [
  [0, '上傳寶僑缺貨信', [68.3, 21.4], 1500], [0, '系統自動讀取缺貨品項', null, 1900], [1, '一鍵將出貨量更新為核單量', [15.4, 66.8], 2800, 2200, [45.5, 4.5, 23.5, 50]],
  [2, '核對通過，直接下載 PDF、Word', [76.9, 36.2], 1900], [2, '嘜頭已填好數量與箱數', null, 3000, 0, [1, 77.3, 98, 22.9]],
], ZYDEMO = [
  [0, '上傳勇信效期表與竹運嘜頭', [25.2, 39.8], 1500], [0, '系統自動辨識檔案', null, 1800], [1, '雙效期分頁產出，缺貨品項不產出', null, 3400, 0, [.6, 26, 97.4, 26]],
  [2, '下載填好的嘜頭', [77.9, 19.8], 1700], [2, '雙效期第 1 張：4 箱', null, 2400, 0, [49.6, 23, 49.2, 66]], [2, '雙效期第 2 張：1 箱', null, 2600, 0, [49.6, 23, 49.2, 66]],
];
// 播一段截圖動畫。每格：[第幾個分頁, 說明, 游標位置 %, 停多久, 幾毫秒時點下去（不寫＝換格前）, 橘框 左上寬高 %]；end＝播完一輪要做什麼（不給＝重頭播）
function reel(win, D, nums = [], end) {
  const im = $$('.sds img', win), cur = $('.sdc', win), tabs = $$('.sdt span', win), cap = $('.sdt em, .sdcap', win), ring = $('.rdx:not(.r0):not(.r1)', win); let ts = [];
  const at = (f, ms) => ts.push(setTimeout(f, ms)), stop = () => { ts.forEach(clearTimeout); ts = []; };
  const show = (n, still) => {
    ts = []; const [tab, text, to, hold, hit, box] = D[n]; win.dataset.n = n;
    im.forEach((e, i) => e.classList.toggle('on', i === n)); [tabs, nums].forEach(l => l.forEach((e, i) => e.classList.toggle('on', i === tab)));
    cap.textContent = text; cur.classList.remove('hit'); cur.style.opacity = to && !still ? 1 : 0;   // 看內容的時候游標收起來，不要擋字
    if (ring) { ring.classList.remove('on'); if (box) { ['left', 'top', 'width', 'height'].forEach((k, i) => ring.style[k] = box[i] + '%'); at(() => ring.classList.add('on'), 450); } }
    if (still) return;
    if (to) { at(() => { cur.style.left = to[0] + '%'; cur.style.top = to[1] + '%'; }, 200); at(() => cur.classList.add('hit'), hit || hold - 280); }
    at(() => n + 1 < D.length || !end ? show((n + 1) % D.length) : end(), hold);
  };
  return { stop, show, start() { stop(); cur.style.left = '60%'; cur.style.top = '70%'; show(0); } };
}
function demoShots(sec, D) {
  const base = staticScene(sec), r = reel($('.sdw', sec), D, $$('.sdn > div', sec));
  return { ...base, async go() { r.start(); await base.go(); }, leave() { r.stop(); base.leave(); } };
}
function twinShots(sec, Ds) {                              // 兩個視窗輪流：左邊播完換右邊，再回到左邊
  const base = staticScene(sec), ws = $$('.sdw', sec), turn = i => { ws.forEach((w, k) => w.classList.toggle('now', k === i)); rs[i].start(); };
  const rs = ws.map((w, i) => reel(w, Ds[i], [], () => turn((i + 1) % ws.length)));
  return { ...base, async go() { rs.forEach(r => { r.stop(); r.show(0, true); }); turn(0); await base.go(); }, leave() { rs.forEach(r => r.stop()); base.leave(); } };
}

// ───────── 一條線：上 MOMO、下蝦皮特選 ─────────
// ───────── 同一條線 三個通路 ─────────
// 三個通路上下並排，只講共同點：一個重點一個畫面，三邊同時演。每一步：
//   h／p 這個重點的標題與說明；only 各通路自己不一樣的地方；go 三邊各演到哪個記號；from 先跳到哪個記號再開始演；focus 鏡頭看哪裡
const KS = ['momo', 'shopee', 'pchome'], TV = { w: 1570, h: 224 };
const TRIO = window.__LSTEPS = [
  { no: 1, auto: 4200, h: '一個上傳區　一排格子', p: '三個通路的畫面是同一個樣子：上面放檔案，中間的格子照作業順序排，數字歸零就是做完。',
    at: { momo: 's1_start', shopee: 's1_start', pchome: 'h_start' }, focus: { momo: ['#stages'], shopee: ['#stages'], pchome: ['#stages'] },
    only: { momo: '六格。多了核缺貨效期、畫入庫通知單。', shopee: '六格。多了差異待確認、待通知蝦皮。', pchome: '四格。幾乎不改單，流程最短。' } },
  { no: 2, auto: 1500, h: '檔案放進來　系統自己認', p: '系統辨識是哪一種檔案，先列出預覽，確認之後才寫入。匯入完，格子上就出現要處理的數量。',
    go: { momo: 's1_preview', shopee: 's1_preview', pchome: 'h_preview' },
    only: { momo: '一次可以放多份未出貨清單。', shopee: '同一張單重傳，只標出有變的地方。', pchome: '業務的檔與後台原檔都收。' } },
  { no: 2, auto: 3200, go: { momo: 's1_done', shopee: 's1_done', pchome: 'h_list' }, focus: { momo: ['#stages'], shopee: ['#stages'], pchome: ['#stages'] } },
  { no: 3, auto: 3800, h: '勾選訂單　一次產出採購單', p: '系統依價格本換算箱數，產出公司 EIP 系統要用的採購單，不必再用 Excel 查表。',
    from: { momo: 's3_list', shopee: 's3_list', pchome: 'h_eip_pick' }, go: { momo: 's3_done', shopee: 's3_done', pchome: 'h_eip' },
    focus: { momo: ['#stages'], shopee: ['#stages'], pchome: ['#stages'] },
    only: { momo: '多張入庫單合併成一張採購單。', shopee: '勾選的訂單合併產出。', pchome: '買斷與寄銷分開產出。' } },
  { no: 4, h: '同一份竹運庫存　同一套算法', p: '三個通路共用同一份竹運庫存，誰先拋單就先扣。系統依庫存與效期算出可以出貨的數量，缺貨直接列出來。',
    from: { momo: 'z_drop', shopee: 's5_drop', pchome: 'h_zy_drop' }, go: { momo: 'z_list', shopee: 's5_result', pchome: 'h_zy' },
    only: { momo: '原廠直出的訂單另外核對勇信明細。', shopee: '缺貨的品項列入「待通知蝦皮」。', pchome: '不換箱，依出貨數下單。' } },
];
const L = { recs: {}, i: 0 };
function trioMark(n, k) {                                   // 第 n 步時，某一邊應該停在哪個記號
  for (let i = n; i >= 0; i--) { const s = TRIO[i], id = (s.go && s.go[k]) || (s.at && s.at[k]); if (id && L.recs[k] && L.recs[k].has(id)) return id; }
  return L.recs[k] ? Object.keys(L.recs[k].marks)[0] : null;
}
function trioAim(focusOf) {                                 // 三邊用同一個倍率，畫面大小才一致
  const info = KS.filter(k => L.recs[k]).map(k => ({ k, box: L.recs[k].box(focusOf(k)) }));
  const zs = info.filter(i => i.box).map(i => zoomFor(TV.w, TV.h, i.box, { pad: 10, maxZ: 1.6 }));
  const z = zs.length ? Math.min(...zs) : null;
  for (const i of info) aim($('#cam-' + i.k), TV.w, TV.h, i.box, { pad: 10, z });
}
function trioTexts(n) {
  const step = TRIO[n]; let t = n; while (t > 0 && !TRIO[t].h) t--;
  const s = TRIO[t]; $('#tk-no').textContent = s.no; swap($('#tk-h'), s.h); swap($('#tk-p'), s.p);
  for (const k of KS) swap($('#only-' + k), `<b>這個通路</b>${s.only[k]}`);
  $('#lanes-big').classList.toggle('on', !!step.big);
}
const lanesScene = { el: $('#s-lanes'), steps: TRIO.length, script: TRIO, async go(n, fwd) {
  const step = TRIO[n], ks = KS.filter(k => L.recs[k]); L.i = n; trioTexts(n);
  const end = k => (step.focus && step.focus[k]) || L.recs[k].focusOf(trioMark(n, k));
  if (fwd && step.go) {
    if (step.from) { for (const k of ks) L.recs[k].jump(step.from[k]); await sleep(260); trioAim(k => L.recs[k].focusOf(step.from[k])); await sleep(500); }
    // 三邊用同樣的時間演完（長的加速、短的放慢），看起來才是一起跑
    const go = ks.filter(k => step.go[k] && L.recs[k].has(step.go[k])), left = k => L.recs[k].left(step.go[k]);
    const wall = Math.min(Math.max(1, ...go.map(left)), 4500);
    await Promise.all(go.map(k => L.recs[k].play(step.go[k], Math.max(.5, Math.min(6, left(k) / wall)))));
  } else { for (const k of ks) { const m = trioMark(n, k); if (m) L.recs[k].jump(m); } await sleep(220); }
  trioAim(end); setTimeout(() => { if (L.i === n) trioAim(end); }, 500);
} };

// ───────── 各場景的劇本 ─────────
const PORTAL = [
  { auto: 1700, rec: 'portal', at: 'p_start', mini: true, wide: true, ring: false },
  { auto: 2600, at: 'p_start', wide: true, ring: false, sub: '每天上班先開這一頁：今天的事、各通路、本月改單，一頁看完。' },
  { auto: 3400, at: 'p_today', sub: '今天該處理的事，系統先列出來。' },
  { auto: 3400, at: 'p_channels', sub: '各通路的狀況放在同一頁。' },
  { play: 'p_bottom', sub: '本月改單的比例，以及誰在什麼時候做了什麼。' },
];
const STATS = [   // 先給結果再看做法（Great Demo! 的 do the last thing first）。記號見 rec/record_portal.py
  { auto: 4000, rec: 'stats', at: 'f_fun', ring: false, sub: '結果先看：酷澎原本下單多少、實際出貨多少，少了幾箱。（示範資料）' },
  { at: 'f_cats', ring: false, sub: '少出集中在哪些品類、哪些商品，點開就看得到。' },
  { auto: 2200, at: 'r_list', wide: true, ring: false, sub: '這些數字從哪裡來：同仁每處理完一次改單，就記一筆。' },
  { auto: 2000, play: 'r_open', ring: false, sub: '打開訂單，系統已經列出改了哪些地方。' },
  { auto: 2200, play: 'r_filled', ring: false, sub: '點選階段與原因，不必打字。' },
  { play: 'r_done', ring: false, sub: '沒有記錄就不能結案。' },
];
const HABITS = [
  { rec: 'guide', at: 'g_due' }, { rec: 'stats', at: 'r_filled' }, { rec: 'guide', at: 'g_help' }, { rec: 'guide', at: 'g_history' },
];

// ───────── 導覽 ─────────
const CHAPTERS = ['課題與現況', '建置成果', '課題一：幫助同仁', '課題二：願意使用', '數據與改單分析', 'AI 與後續規劃'];   // 要和 index.html 的目錄頁（s-toc）一致
const SC = [];            // { id, ch 章節, topic 回應哪個課題, scene }
let si = 0, step = 0, busy = false, queued = 0;
function chrome() {
  const s = SC[si]; $('#foot').classList.toggle('hide', s.ch < 0); document.body.dataset.scene = s.id; document.body.dataset.step = step;
  $$('#chapters span').forEach((e, i) => e.classList.toggle('now', i === s.ch));
  $('#tp1').classList.toggle('on', (s.topic || []).includes(1)); $('#tp2').classList.toggle('on', (s.topic || []).includes(2));
  const main = SC.filter(x => !x.appx).length;   // 頁碼只算正文；附錄顯示「附錄」
  $('#pageno').textContent = s.appx ? '附錄' : `${si + 1} / ${main}`;
}
let autoT = 0;                                            // 「自動接下一步」的計時器
async function goto(i, st, fwd) {
  if (i < 0 || i >= SC.length) return;
  busy = true; clearTimeout(autoT);
  // 換章節時，一條細的三色直條掃過畫面（跟封面同一組顏色）；同一章裡換頁只做淡入
  const sw = document.getElementById('sweep'), wipe = i !== si && SC[i].ch !== SC[si].ch && SC[i].ch >= 0 && (SC[si].ch >= 0 || SC[si].id === 's-cover');
  if (wipe && sw) { sw.classList.remove('run'); void sw.offsetWidth; sw.classList.add('run'); await sleep(240); }
  if (i !== si || !SC[i].scene.el.classList.contains('on')) { SC[si].scene.leave && SC[si].scene.leave(); $$('.scene').forEach(e => e.classList.toggle('on', e === SC[i].scene.el)); }
  si = i; step = st; chrome();
  try { await SC[i].scene.go(st, !!fwd); } catch (err) { console.error(err); }
  busy = false;
  if (queued) { const q = queued; queued = 0; q > 0 ? next() : prev(); return; }
  // 劇本裡標了 auto 的步驟：往前演完後停一下就自己接下一步（中途按 → 可以直接跳過等待）
  const sc = SC[i].scene.script, ms = fwd && !window.__noauto && sc && sc[st] && sc[st].auto;
  if (ms) autoT = setTimeout(() => { if (si === i && step === st && !busy) next(); }, ms);
}
function next() { if (busy) { queued = 1; return; } if (step < SC[si].scene.steps - 1) goto(si, step + 1, true); else if (si < SC.length - 1 && !(SC[si + 1].appx && !SC[si].appx)) goto(si + 1, 0, true); }   // 謝謝大家是最後一頁：附錄不在按鍵的順序裡
function prev() {
  if (busy) { queued = -1; return; }
  if (step > 0) { const sc = SC[si].scene.script; let s = step - 1; while (s > 0 && sc && sc[s - 1] && sc[s - 1].auto) s--; goto(si, s, false); }   // 往回時跳過自動接上的那幾步，回到上一次按的地方
  else if (si > 0) goto(si - 1, SC[si - 1].scene.steps - 1, false);
}
addEventListener('keydown', e => {
  if (e.ctrlKey || e.metaKey || e.altKey) return;
  if (document.body.classList.contains('black') && !['b', 'B', '.'].includes(e.key)) document.body.classList.remove('black');
  if (['ArrowRight', 'ArrowDown', ' ', 'PageDown', 'Enter'].includes(e.key)) { e.preventDefault(); next(); }
  else if (['ArrowLeft', 'ArrowUp', 'PageUp', 'Backspace'].includes(e.key)) { e.preventDefault(); prev(); }
  else if (e.code === 'KeyF') { e.preventDefault(); document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen?.(); }
  else if (e.key === 'b' || e.key === 'B' || e.key === '.') { e.preventDefault(); document.body.classList.toggle('black'); }   // 簡報筆的黑畫面鍵
  else if (e.key === 'g' || e.key === 'G' || e.key === 'o' || e.key === 'O') { e.preventDefault(); overview(); }             // 全部頁面，點一下跳過去
  else if (e.key === 'Escape' && document.body.classList.contains('ov')) { e.preventDefault(); overview(false); }
  else if (e.key === 'Home') goto(0, 0, false);
  else if (e.key === 'End') goto(SC.length - 1, 0, false);
});
setInterval(() => { const ae = document.activeElement; if (ae && ae.tagName === 'IFRAME') { ae.blur(); window.focus(); } }, 200);
addEventListener('click', e => { if (document.body.classList.contains('ov') || e.target.closest('#ov')) return; if (e.clientX < innerWidth * .15) prev(); else next(); });
function overview(show = !document.body.classList.contains('ov')) {   // 全部頁面一覽：按 G 打開，點一頁跳過去，Esc 關掉
  let ov = $('#ov');
  if (!ov) { ov = document.createElement('div'); ov.id = 'ov'; document.body.appendChild(ov);
    ov.addEventListener('click', e => { const b = e.target.closest('button'); if (b) { overview(false); goto(+b.dataset.i, 0, true); } else overview(false); }); }
  if (show) ov.innerHTML = '<div class="g">' + SC.map((s, i) => { const t = s.scene.el.querySelector('h2, h1, h3'); const name = (t ? t.innerHTML.replace(/<br\s*\/?>|<\/span>/g, ' ').replace(/<[^>]+>/g, '') : s.id).replace(/\s+/g, ' ').trim();
    return `<button data-i="${i}" class="${i === si ? 'now' : ''}"><small>${i + 1}${s.ch >= 0 ? '　' + CHAPTERS[s.ch] : ''}</small>${name}</button>`; }).join('') + '</div>';
  document.body.classList.toggle('ov', show);
}

// ───────── 啟動 ─────────
(async function boot() {
  $('#chapters').innerHTML = CHAPTERS.map(c => `<span>${c}</span>`).join('');
  $('#chapters').addEventListener('click', e => {             // 點章節名稱直接跳到那一章的第一頁
    const sp = e.target.closest('span'); if (!sp) return; e.stopPropagation();
    const i = SC.findIndex(s => s.ch === [...sp.parentNode.children].indexOf(sp)); if (i >= 0 && !busy) goto(i, 0, true);
  });
  // 2026-12-14 起不再現場重播錄影：系統畫面改成截圖（rec/shots.py），每按一次就是下一頁
  const S = id => staticScene($('#' + id));
  // 分類頁：每一類開頭一張，內容從目錄的便利貼複製（顏色、圖示、名稱），右邊的清單在下面用各頁標題填
  $$('#s-toc li').forEach((li, n) => {
    const s = document.createElement('section'); s.className = 'scene sec6'; s.id = 's-sec' + (n + 1);
    const hue = li.className.match(/hue-\w/)[0];
    s.innerHTML = `<div class="sec-n nt ${hue}" data-at="1"><i>${n + 1}</i>${li.querySelector('svg').outerHTML}<h2>${li.querySelector('b').textContent}</h2></div>
      <div class="sec-b bbl" data-at="2"><small>這個部分會說明</small><ol></ol></div>
      <div class="sec-s" data-at="3">${$$('#s-toc li').map((x, k) => `<span class="${k === n ? 'on ' + hue : ''}">${k + 1}　${x.querySelector('b').textContent}</span>`).join('')}</div>`;
    $('#s-toc').after(s);
  });
  SC.push(
    { ch: -1, scene: S('s-cover') },
    { ch: -1, scene: S('s-toc') },
    { ch: 0, scene: S('s-sec1') },
    { ch: 0, scene: S('s-before') }, { ch: 0, scene: S('s-topics') },
    { ch: 1, scene: S('s-sec2') },
    { ch: 1, scene: S('s-nums') }, { ch: 1, scene: S('s-plat') }, { ch: 1, scene: S('s-speed') },
    { ch: 2, scene: S('s-sec3') },
    { ch: 2, scene: S('s-cmp') }, { ch: 2, scene: demoShots($('#s-habit1'), RDDEMO) }, { ch: 2, scene: demoShots($('#s-sop'), SOPDEMO) },
    { ch: 3, scene: S('s-sec4') },
    { ch: 3, scene: S('s-fit') }, { ch: 3, scene: twinShots($('#s-tools'), [PGDEMO, ZYDEMO]) }, { ch: 3, scene: S('s-gain') }, { ch: 3, scene: S('s-answer') },
    { ch: 4, scene: S('s-sec5') },
    { ch: 4, scene: S('s-dash') }, { ch: 4, scene: S('s-chain') }, { ch: 4, scene: S('s-issue') }, { ch: 4, scene: S('s-impact') },
    { ch: 5, scene: S('s-sec6') },
    { ch: 5, scene: S('s-ai1') }, { ch: 5, scene: S('s-ai3') }, { ch: 5, scene: S('s-ai4') }, { ch: 5, scene: S('s-next') }, { ch: 5, scene: S('s-close') },
    { ch: -1, scene: S('s-thanks') },
  );
  SC.forEach(s => s.id = s.scene.el.id);
  $$('.sec6').forEach((sec, n) => {                          // 清單＝這一類每一頁的標題
    const k = +sec.id.slice(5) - 1;
    sec.querySelector('ol').innerHTML = SC.filter(s => s.ch === k && s.id !== sec.id).map(s => `<li>${s.scene.el.querySelector('h2, h3').textContent}</li>`).join('');
  });
  $$('#s-toc li').forEach(li => { li.querySelector('em').textContent = '第 ' + (SC.findIndex(s => s.ch === +li.dataset.ch) + 1) + ' 頁'; });   // 目錄頁碼自動算
  // 網址後面加 #場景/步驟 可以直接跳過去（排練用），例如 #s-lanes/4
  const m = location.hash.match(/^#([\w-]+)(?:\/(\d+))?/); const start = m ? Math.max(0, SC.findIndex(s => s.id === m[1])) : 0;
  await goto(start, m && m[2] ? Math.min(+m[2], SC[start].scene.steps - 1) : 0, false);
  Object.assign(window, { __ready: true, __next: next, __prev: prev, __goto: goto, __busy: () => busy, __SC: SC, __pos: () => [si, step] });
})();
