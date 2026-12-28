"""把三個通路上方那排格子疊成一張圖：deck/img/lanes_same.jpg（簡報「新通路一週就能上線」那頁用）。
先跑 python shots.py（會截出 shot_lane_momo／shot_lane_shopee／shot_lane_pchome），再跑這支：
    python lanes.py
由上而下 MOMO、蝦皮特選、PChome；每排左邊一個通路色的小標籤（白字），排與排之間留白，白底、寬 1440。"""
import os
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__)); IMG = os.path.join(os.path.dirname(HERE), "deck", "img")
LANES = [("momo", "MOMO", "#e4007f"), ("shopee", "蝦皮特選", "#ee4d2d"), ("pchome", "PChome", "#0046bf")]
W, MARGIN, LABEL, GAP, ROW_GAP = 1440, 24, 150, 14, 22
FONT = next((f for f in ("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc") if os.path.exists(f)), None)

iw = W - MARGIN * 2 - LABEL - GAP
rows = []
for key, name, color in LANES:
    im = Image.open(os.path.join(IMG, f"shot_lane_{key}.jpg")).convert("RGB")
    rows.append((im.resize((iw, round(im.height * iw / im.width)), Image.LANCZOS), name, color))
H = MARGIN * 2 + sum(r[0].height for r in rows) + ROW_GAP * (len(rows) - 1)
out = Image.new("RGB", (W, H), "white"); d = ImageDraw.Draw(out)
font = ImageFont.truetype(FONT, 26) if FONT else ImageFont.load_default()
y = MARGIN
for im, name, color in rows:
    d.rounded_rectangle((MARGIN, y, MARGIN + LABEL, y + im.height), radius=12, fill=color)
    tb = d.textbbox((0, 0), name, font=font, stroke_width=1)
    d.text((MARGIN + (LABEL - (tb[2] - tb[0])) / 2 - tb[0], y + (im.height - (tb[3] - tb[1])) / 2 - tb[1]), name, font=font, fill="white", stroke_width=1, stroke_fill="white")
    out.paste(im, (MARGIN + LABEL + GAP, y))
    y += im.height + ROW_GAP
path = os.path.join(IMG, "lanes_same.jpg"); out.save(path, quality=90, optimize=True)
print(f"lanes_same.jpg {W}×{H}  {os.path.getsize(path) // 1024} KB")
