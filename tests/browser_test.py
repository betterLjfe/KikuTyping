"""Optional end-to-end smoke test with installed Chrome and Playwright."""

import os, secrets, sys, tempfile, threading, socket, time
from pathlib import Path
import uvicorn
from playwright.sync_api import sync_playwright, expect

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "apps/server"))

with tempfile.TemporaryDirectory() as data:
    os.environ["KIKU_DATA"] = data
    import hosted

    password = secrets.token_hex()
    os.environ.update(
        PASSWORD_HASH="salt." + hosted.password_hash(password, "salt"),
        TOKEN_HASH=secrets.token_hex(32),
    )
    import main

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    server = uvicorn.Server(uvicorn.Config(main.app, log_level="error"))
    worker = threading.Thread(
        target=server.run, kwargs={"sockets": [sock]}, daemon=True
    )
    worker.start()
    try:
        for i in range(100):
            if server.started:
                break
            time.sleep(0.05)
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="chrome", headless=True)
            base = "http://127.0.0.1:" + str(sock.getsockname()[1])

            def login():
                page = browser.new_page(viewport={"width": 390, "height": 844})
                page.set_default_timeout(6000)
                page.goto(base)
                page.locator("form input[type=password]").fill(password)
                page.locator("form button").click()
                page.wait_for_url(base + "/learning")
                page.locator('a[href="/admin"]').wait_for()
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                return page

            page = login()
            page.locator('a[href="/admin"]').click()
            from apkg_fixture import package
            package(root / "docs/Selected Notes.apkg", True)
            page.reload()
            assert page.locator("[type=file]").count() == 0
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            with page.expect_download() as download:
                page.get_by_text("Xuất APKG", exact=True).click()
            assert package(download.value.path())["notes"] == 1
            page.goto(base)
            page.wait_for_url(base + "/learning")
            page.locator(".selection-field select").select_option("unseen")
            page.get_by_role("button", name="5", exact=True).click()
            expect(page.get_by_text("Gõ / Nói", exact=True)).to_have_attribute("aria-pressed", "true")
            page.get_by_text("Ghép thẻ", exact=True).click()
            with page.expect_request("**/api/sessions") as req:
                page.locator(".primary-button").click()
            assert req.value.post_data_json["limit"] == 5
            assert req.value.post_data_json["selection"] == "unseen"
            field = page.locator("textarea")
            expect(page.locator(".tiles")).to_be_visible()
            expect(field).to_have_count(0)
            bank = page.locator('.tiles [aria-label="Thẻ từ"] button')
            chosen = page.locator('.tiles [aria-label="Câu đã ghép"] button')
            bank.first.click()
            expect(bank.first).to_be_disabled()
            expect(chosen).to_have_count(1)
            chosen.first.click()
            expect(bank.first).to_be_enabled()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.get_by_text("Gõ / Nói", exact=True).click()
            for shortcut in ("Shift+Enter", "Alt+Enter"):
                field.fill("あ")
                field.press(shortcut)
                expect(field).to_have_value("あ\n")
            field.fill("")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert page.locator(".speed-select option:checked").inner_text() == "1×"
            page.locator(".speed-select select").select_option("1.25")
            assert page.request.get(base+"/favicon.svg?v=kiku").ok
            page.locator(".replay-button").click()
            for i in range(60):
                if (
                    page.locator("audio").evaluate("el=>el.currentTime") > 0
                    and page.locator(".video-frame").evaluate("el=>el.naturalWidth") > 0
                ):
                    break
                time.sleep(0.1)
            else:
                raise AssertionError("Media failed")
            second = login()
            second.locator(".review-link").click()
            second.locator("textarea").fill("あ")
            second.locator("textarea").press("Enter")
            second.get_by_text("Thử lại").click()
            from storage import provider
            from main import extract_card_fields

            ids = provider("findNotes", {"deck": "Video"})
            sentence = extract_card_fields(provider("notesInfo", {"notes": ids})[0])[
                "expression"
            ]
            second.locator("textarea").fill(sentence)
            second.locator("textarea").press("Enter")
            second.locator(".correct-label").wait_for()
            print(
                "Browser login, export, audio playback, image, resume, Japanese retry and grading OK"
            )
            page.goto(base+"/admin")
            page.get_by_text("Lịch sử", exact=True).click()
            page.wait_for_url(base + "/history")
            expect(page.locator(".history article").first).to_contain_text("100%")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.goto(base+"/admin")
            page.get_by_text("Câu đã học", exact=True).click()
            page.locator(".q-expand").wait_for()
            page.goto(base+"/admin")
            viewer_password = secrets.token_hex()
            page.locator("#viewer").fill(viewer_password)
            page.locator("#save-viewer").click()
            expect(page.locator("section").last.locator("[role=status]")).to_contain_text("Đã đặt")
            reader = browser.new_page(viewport={"width":390,"height":844})
            reader.set_default_timeout(6000)
            reader.goto(base+"/questions")
            reader.locator("form input").fill(viewer_password)
            reader.locator("form button").click()
            reader.wait_for_url(base+"/questions")
            colors = reader.locator(".q-legend [data-status]")
            expect(colors).to_have_count(4)
            assert len(set(colors.evaluate_all("els => els.map(e => getComputedStyle(e).color)"))) == 4
            expect(reader.locator(".q-sentence [data-status=learning]").first).to_be_visible()
            reader.locator(".q-expand").click()
            expect(reader.locator(".q-preview img")).to_be_visible()
            assert reader.locator(".q-dialog").evaluate("el => el.scrollWidth <= el.clientWidth")
            reader.get_by_label("Tốc độ nghe").select_option("0.75")
            reader.get_by_text("↺ Nghe lại").click()
            assert reader.locator(".q-player audio").evaluate("el => el.playbackRate") == 0.75
            reader.get_by_role("button",name="Đóng").click()
            reader.get_by_role("button",name="Danh sách").click()
            reader.locator(".q-list .q-expand").click()
            expect(reader.locator(".q-preview img")).to_be_visible()
            reader.reload()
            reader.locator(".q-list .q-expand").wait_for()
            reader.get_by_role("button",name="Lưới").click()
            expect(reader.locator(".q-thumb img")).to_be_visible()
            assert reader.locator(".q-action").count() == 0
            assert reader.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.goto(base+"/questions")
            expect(page.get_by_text("Tải CSV", exact=True)).to_be_visible()
            page.route("**/api/vocabulary.csv?*", lambda route: route.fulfill(status=404))
            page.get_by_text("Tải CSV", exact=True).click()
            expect(page.locator(".q-export [role=alert]")).to_contain_text("404")
            page.unroute("**/api/vocabulary.csv?*")
            with page.expect_download() as csv_download:
                page.get_by_text("Tải CSV", exact=True).click()
            assert csv_download.value.suggested_filename == "kiku-all.csv"
            page.on("dialog",lambda dialog: dialog.accept())
            page.locator(".q-action").click()
            page.locator(".q-empty").wait_for()
            page.get_by_text("Thùng rác", exact=True).click()
            page.locator(".q-action").click()
            page.locator(".q-empty").wait_for()
            reader.reload()
            reader.locator(".q-expand").wait_for()
            print("Viewer and administrator UI OK")
            browser.close()
    finally:
        server.should_exit = True
        worker.join(5)
        main.engine.dispose()
