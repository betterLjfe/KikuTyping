"""Exercise tile gestures against the production frontend with synthetic cards."""
from pathlib import Path

from playwright.sync_api import sync_playwright

dist = Path(__file__).resolve().parents[1] / "apps/web/dist"
card = dict(note_id="1", expression="猫と犬と鳥", reading="", meaning="", sentence="",
            display=dict(lines=[[dict(text=text)] for text in ("猫と", "犬と鳥")], words=[]))


def serve(route):
    path = route.request.url.split("https://testserver/")[-1].split("?")[0]
    if path.startswith("api/"):
        data = {"decks": ["Video"]} if path == "api/decks" else (
            dict(id="test", deck_name="Video", cards=[card]) if path == "api/sessions" else {})
        route.fulfill(json=data)
    else:
        route.fulfill(path=dist / ("index.html" if path == "learning" else path))


with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome")
    page = browser.new_page(has_touch=True, viewport={"width": 390, "height": 900})
    page.set_default_timeout(3000)
    page.route("https://testserver/**", serve)
    page.goto("https://testserver/learning")
    page.locator(".primary-button").click()
    page.get_by_role("button", name="Ghép thẻ").click()
    bank = page.locator('[data-zone="bank"]')
    answer = page.locator('[data-zone="answer"]')
    picked = answer.locator("button")
    cat = bank.get_by_text("猫", exact=True)
    dog = bank.get_by_text("犬", exact=True)
    assert bank.locator(":scope > button").count() == 5
    bank_top = bank.bounding_box()["y"]
    cat.drag_to(answer)
    dog.click()
    assert picked.all_text_contents() == ["猫", "犬"]
    picked.first.drag_to(picked.last, target_position={"x": 36, "y": 15})
    assert picked.all_text_contents() == ["犬", "猫"]
    picked.last.drag_to(bank)
    assert picked.all_text_contents() == ["犬"] and cat.is_enabled()
    picked.first.tap()
    assert picked.count() == 0

    touch = page.context.new_cdp_session(page)
    for action, element in [("touchStart", cat), ("touchMove", answer)]:
        box = element.bounding_box()
        point = dict(x=box["x"] + box["width"] / 2, y=box["y"] + box["height"] / 2)
        touch.send("Input.dispatchTouchEvent", dict(type=action, touchPoints=[point]))
    touch.send("Input.dispatchTouchEvent", dict(type="touchEnd", touchPoints=[]))
    assert picked.all_text_contents() == ["猫"]
    bank.get_by_text("と", exact=True).first.click()
    bank.get_by_text("と", exact=True).last.click()
    assert picked.all_text_contents() == ["猫", "と", "と"]
    assert picked.nth(0).bounding_box()["y"] == picked.nth(1).bounding_box()["y"]
    assert picked.nth(2).bounding_box()["y"] > picked.nth(1).bounding_box()["y"]
    assert bank.bounding_box()["y"] == bank_top
    page.get_by_role("button", name="Gỡ hết").click()
    assert bank.bounding_box()["y"] == bank_top
    assert picked.count() == 0
    browser.close()
