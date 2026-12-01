"""Live PREVIEW probe (free, no attempt used). Saves the raw result page for parser work."""
from pathlib import Path
from playwright.sync_api import sync_playwright
from webwork_bot import auth, selectors as S
from webwork_bot.config import load_config
from webwork_bot.navigation import Navigator

cfg = load_config()
url = cfg.base_url + "/Differential_Equations/1/"
with sync_playwright() as pw:
    s = auth.WebworkSession(cfg, pw, creds=auth.load_creds("secrets/webwork_creds"))
    nav = Navigator(s)
    res = nav.preview(url, {"AnSwEr0001": "ln(x^2+C)/2"})
    Path("data/capture_raw/04_preview.html").write_text(s.page.content())
    print(res)
    s.close()
