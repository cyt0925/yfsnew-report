"""通路作業問卷的假答案（seed_portal.build 呼叫）：四個線別各一位同事填一份，「填寫結果總表」（/survey/result，2026-11-23 版新增）才有東西看。

全部是編的，照真的流程打 API（PUT /api/survey，跟問卷頁面存檔是同一支），一個人一個線別一份；時間用 seed_portal 換上去的假時鐘。
誰填哪一條線：寶僑＝小真、瑪氏＝Alice、紙品＝Becky、潔品＝Penny（都在 sanitize.py 的 NAMES 裡，上線前會換成「同仁Ｘ」）。
系統預設只有 Jerry、小真、Alice 三個帳號，Becky、Penny 是用帳號管理那支 API（POST /api/account/users）加的，密碼用環境變數 YFS_DEMO_PW，不寫在這裡。

答案是照系統後來真的做出來的 PChome 規則去編的（寶僑換成箱、紙潔照 PChome 的單位、瑪氏竹運出貨、PChome 幾乎不改單…），
留六題各線別答得不一樣，總表才看得到「答案不一致」的底色。

瑪氏那一份（Alice）預設**不在這裡填**，留到錄影中示範帳號答完前三題之後才送（record_portal.rec_survey 會叫 info["survey_late"]）：
問卷頁面對管理員會在每一題下面列出「這個線別誰選了什麼」，瑪氏先有人填的話，示範帳號選瑪氏那幾個畫面（q_step～q_saved）每一題下面都會多一行，
跟上一版錄的畫面不一樣、步驟 1 也放不進一個畫面（第 2 題會被最下面那一條擋住，rec_survey 的檢查會停下來）。
想改成事先填（看得到那幾行），設環境變數 SURVEY_MARS_LATE=0，並且要一起調 rec_survey 裡 q_step 的捲動位置。
"""
import os

MARS_LATE = os.environ.get("SURVEY_MARS_LATE", "1") != "0"          # 環境變數 SURVEY_MARS_LATE=0 就改成事先填

Q2_SAME, Q3_IMPORT, Q3_LIST = "不會變（跟 MOMO 一樣）", "匯入時就選（跟蝦皮特選一樣）", "匯入後在清單上改（跟 MOMO 一樣）"
DIFF_OK = "跟現在一樣：系統列出差異，人確認才往下"
CUT_BOX = "自動下修到整箱，少的算缺貨"
ON_SCREEN, EXTRA_COL, UPLOAD = "在系統畫面上改", "採購單多一欄下採數量（跟 MOMO 一樣）", "上傳改好的下採檔（跟蝦皮特選一樣）"
BY_LIFE, NO_MIX, BY_DATE = "照商品年限分級（跟蝦皮特選、MOMO 一樣）", "不行（跟 MOMO 一樣）", "照到貨日，不分通路"
RECV_FILE = "另外下載驗收檔（跟 MOMO 一樣）"

#        線別: (誰, 第幾天, 時間, 答案)。各線別答得不一樣的有六題：3（出貨方式何時決定）、6（下採單位）、8（業務怎麼改下採）、9（EIP 分檔）、19（跟貨的文件）、22（匯出欄位）
PEERS = {
    "寶僑": ("小真", -8, "15:20", {
        "q1": "Excel", "q2": Q2_SAME, "q3": Q3_IMPORT, "n1": "採購單（BY 開頭）和借貨單（BR 開頭）會在同一個檔裡，一列一張單。",
        "q4": "幾乎不會", "q5": DIFF_OK,
        "q6": "換成箱", "q7": CUT_BOX, "q8": [ON_SCREEN, UPLOAD], "q9": "都不一樣", "n3": "買斷和寄銷要分開下採，箱購的品項另外一份。",
        "q10": "可以", "q11": "一樣",
        "q12": BY_LIFE, "q13": NO_MIX, "q14": BY_DATE, "q15": "一樣",
        "q16": "照實際的量出", "q17": "不用",
        "q18": ["Email", "PChome 後台"], "q19": ["嘜頭"], "q20": "要",
        "q21": RECV_FILE, "q22": "跟現在一樣就好",
        "o2": "外箱要貼 PChome 的嘜頭，一張單一張。"}),
    "瑪氏": ("Alice", -7, "14:10", {
        "q1": "Excel", "q2": Q2_SAME, "q3": Q3_LIST, "n1": "寵物和糖巧是兩份檔，表頭的位置不一樣。",
        "q4": "幾乎不會", "q5": DIFF_OK,
        "q6": "照 PChome 的單位", "q7": CUT_BOX, "q8": [EXTRA_COL], "q9": "跟 MOMO 一樣", "n3": "目前都從竹運倉出貨，不用另外跟原廠下採。",
        "q10": "可以", "q11": "一樣",
        "q12": BY_LIFE, "q13": NO_MIX, "q14": BY_DATE, "q15": "一樣",
        "q16": "照實際的量出", "q17": "不用",
        "q18": ["Email", "PChome 後台"], "q19": ["入庫通知單", "嘜頭"], "q20": "要",
        "q21": RECV_FILE, "q22": "跟現在一樣就好"}),
    "紙品": ("Becky", -8, "16:40", {
        "q1": "Excel", "q2": Q2_SAME, "q3": Q3_IMPORT, "n1": "業務的補貨列表會列出全部商品，數量有填的才是這次要補的。",
        "q4": "幾乎不會", "q5": DIFF_OK,
        "q6": "照 PChome 的單位", "q7": CUT_BOX, "q8": [EXTRA_COL], "q9": "跟 MOMO 一樣",
        "q10": "可以", "q11": "一樣",
        "q12": BY_LIFE, "q13": NO_MIX, "q14": BY_DATE, "q15": "一樣",
        "q16": "照實際的量出", "q17": "不用",
        "q18": ["Email", "PChome 後台"], "q19": ["嘜頭", "箱單"], "q20": "要",
        "q21": RECV_FILE, "q22": "跟現在一樣就好"}),
    "潔品": ("Penny", -7, "09:25", {
        "q1": "Excel", "q2": Q2_SAME, "q3": Q3_IMPORT,
        "q4": "幾乎不會", "q5": DIFF_OK,
        "q6": "照 PChome 的單位", "q7": CUT_BOX, "q8": [ON_SCREEN, EXTRA_COL], "q9": "跟 MOMO 一樣",
        "q10": "可以", "q11": "一樣",
        "q12": BY_LIFE, "q13": NO_MIX, "q14": BY_DATE, "q15": "一樣",
        "q16": "照實際的量出", "q17": "不用",
        "q18": ["Email", "PChome 後台"], "q19": ["嘜頭"], "q20": "要",
        "q21": RECV_FILE, "q22": "要多加欄位", "n8": "匯出想多一欄借貨單號，對帳比較快。",
        "o3": "補貨的頻率不固定，有時候一個星期補兩次。"}),
}
NEW_ACCOUNTS = ("Becky", "Penny")


class Survey:
    def __init__(self, app, db, ck, WD, T, admin, verbose=True):
        """admin：管理員的 test client（加帳號用）。"""
        self.app, self.db, self.ck, self.WD, self.T, self.verbose = app, db, ck, WD, T, verbose
        self.fail, self.clients = 0, {}
        for name in NEW_ACCOUNTS:
            r = admin.post("/api/account/users", json={"username": name, "password": os.environ["YFS_DEMO_PW"]})
            if r.status_code != 200:
                self.fail += 1; print("   [API 失敗] 新增帳號", name, r.status_code, r.get_data(as_text=True)[:200])

    def _client(self, name):
        if name not in self.clients:
            c = self.app.test_client()
            assert c.post("/login", data={"username": name, "password": os.environ["YFS_DEMO_PW"]}).status_code == 302, name
            self.clients[name] = c
        return self.clients[name]

    def save(self, line):
        """替這個線別的同事存一份（時間是呼叫當下系統的時間）。"""
        who, _off, _when, answers = PEERS[line]
        r = self._client(who).put("/api/survey", json={"line": line, "answers": answers})
        got = (r.get_json() or {}).get("count")
        if r.status_code != 200 or got != len(answers):                   # 選項打錯字的話系統會默默丟掉那一題，所以對一下存進去幾題
            self.fail += 1; print("   [API 失敗] 問卷", line, who, r.status_code, got, len(answers))
        return r

    def run(self, k):
        import datetime as dt
        for line, (who, off, when, _a) in PEERS.items():
            if off != k - self.T or (line == "瑪氏" and MARS_LATE):
                continue
            hh, mm = map(int, when.split(":"))
            D = self.WD[k]
            self.ck.t = dt.datetime(D.year, D.month, D.day, hh, mm, 20 + hh, tzinfo=self.db.TAIPEI_TZ)
            self.save(line)

    def late(self):
        """錄影中才送的那一份（瑪氏）。回一個函式，叫了才送；已經事先填好就回 None。"""
        return (lambda: self.save("瑪氏")) if MARS_LATE else None
