"""READ-ONLY capture of real pages (GET only after the single login). Raw output -> data/capture_raw (gitignored)."""
import re, sys, json
from pathlib import Path
from playwright.sync_api import sync_playwright
from webwork_bot import auth, selectors as S
from webwork_bot.config import load_config
from webwork_bot.redact import setup_logging

cfg = load_config()
setup_logging(cfg.logs_dir)
out = Path("data/capture_raw"); out.mkdir(parents=True, exist_ok=True)
def save(name, html): (out / name).write_text(html)
with sync_playwright() as pw:
    s = auth.WebworkSession(cfg, pw, creds=auth.load_creds("secrets/webwork_creds"))
    try:
        s.page.goto(cfg.base_url + "/")
        save("00_root_prelogin.html", s.page.content())
        s.login()
        s.page.goto(cfg.base_url + "/")
        html = s.page.content(); save("01_sets.html", html)
        sets = S.parse_sets(html, cfg.base_url + "/")
        print("sets:", json.dumps(sets, indent=1)[:3000])
        opened = [x for x in sets if x["status"] == "open"][:2]
        closed = [x for x in sets if x["status"] == "closed"][:3]
        for i, st in enumerate(opened + closed):
            h = s.goto(st["url"]); save(f"02_set_{i}_{st['status']}.html", h)
            probs = S.parse_problem_list(h, st["url"])
            print(st["name"], st["status"], len(probs), "problems")
            for j, p in enumerate(probs[:4]):
                save(f"03_set{i}_{st['status']}_p{j}.html", s.goto(p["url"]))
    finally:
        s.close()
