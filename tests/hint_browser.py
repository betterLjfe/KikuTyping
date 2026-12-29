"""Check sample hints on the production build. Use --synced to include local hints."""
import json
import os
import sqlite3
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "apps/server"))
from hint_display import hint_blocks

db = root / "apps/kikusync/local-data/database/kikutyping.sqlite"
hints = ["Gợi ý ngắn", "<b>① 雨</b><div>Trời mưa</div>", "<table><tr><td>例</td></tr></table>"]
if "--synced" in sys.argv:
    with sqlite3.connect(db.as_uri() + "?mode=ro", uri=True) as conn:
        hints.extend(json.loads(f)["Hint"] for f, in conn.execute("select fields from notes")
                     if json.loads(f).get("Hint"))
hints.sort(key=lambda raw: "受け止める" not in raw)
cards = []
for i, raw in enumerate(hints):
    note = {"modelName": "VideoBasic", "fields": {"Hint": {"value": raw}}}
    blocks = hint_blocks(note)
    assert blocks
    cards.append(dict(note_id=str(i), expression="例", sentence="例", reading="",
                      meaning="Nghĩa riêng" if raw == "Gợi ý ngắn" else "", hint=[b.model_dump() for b in blocks]))

def reply(route):
    path = route.request.url.split("/api/")[-1]
    data = {"decks": ["Video"]} if path == "decks" else (
        dict(id="test",deck_name="Video",cards=cards) if path == "sessions" else
        {} if path.endswith("/answers") else None)
    route.fulfill(json=data,headers={"Access-Control-Allow-Origin":"*",
                                   "Access-Control-Allow-Headers":"Content-Type",
                                   "Access-Control-Allow-Methods":"GET, POST, OPTIONS"})

with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome",headless=True)
    for width in [390, 1200]:
        page = browser.new_page(viewport={"width":width,"height":900})
        page.set_default_timeout(4000)
        page.route("**/api/**",reply)
        def assets(route):
            name = route.request.url.split("https://testserver/")[1].split("?")[0]
            route.fulfill(path=root / "apps/web/dist" / ("index.html" if name == "learning" else name))
        page.route("https://testserver/assets/**", assets)
        page.route("https://testserver/learning", assets)
        page.goto("https://testserver/learning")
        page.locator(".primary-button").click()
        for i, raw in enumerate(hints):
            if i:
                page.locator(".questions button").nth(i).click()
            page.locator("textarea").fill("例")
            page.locator("textarea").press("Enter")
            hint = page.locator(".hint")
            hint.wait_for()
            assert not hint.evaluate("el => el.open")
            if raw == "Gợi ý ngắn":
                assert page.get_by_text("Nghĩa riêng").is_visible()
                assert not page.get_by_text(raw).is_visible()
            hint.locator("summary").first.click()
            if raw == "Gợi ý ngắn":
                assert page.get_by_text(raw).is_visible()
            assert hint.evaluate("el => el.scrollWidth <= el.clientWidth + 1")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            if "<table" in raw:
                assert hint.locator("table").count()
            if "受け止める" in raw:
                assert hint.locator(".hint-number").count()==4
                assert hint.locator(".hint-example").count()==7
                assert hint.locator(".hint-example [lang=ja]").count()==7
                assert hint.locator(".hint-context").count()==1
                if os.getenv("HINT_PREVIEW"):
                    hint.screenshot(path=Path(os.environ["HINT_PREVIEW"])/f"hint-{width}.png")
                hint.locator("details summary").first.click()
                assert not hint.locator(".hint-example").first.is_visible()
        print(width,len(hints),"hints OK")
        page.close()
    browser.close()
