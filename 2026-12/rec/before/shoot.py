"""把 mock.html 的四張示意圖截成 deck/img/before_1~4.png（2 倍）。"""
import pathlib
from playwright.sync_api import sync_playwright
H = pathlib.Path(__file__).resolve().parent; OUT = H.parent.parent / "deck" / "img"
with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/opt/pw-browsers/chromium")
    pg = b.new_page(viewport={"width": 420, "height": 900}, device_scale_factor=2)
    pg.goto((H / "mock.html").as_uri()); pg.wait_for_timeout(400)
    for i in range(1, 5):
        pg.locator(f"#m{i}").screenshot(path=str(OUT / f"before_{i}.png"))
    b.close()
print("ok")
