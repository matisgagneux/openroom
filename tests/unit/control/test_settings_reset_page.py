"""Settings › Reset on the room page, and the TV's notice of a room that kept stopping at its start (spec 2026-12-14 system reset): the three
levels with their second tap, the factory reset's PIN and typed word, what the last reset did, the notice and Hide this notice; the page
fits the touch Pi's 1280 by 800 without scrolling, and says "Not available on this device" without the root helper. The helper is its real
jobs on a temporary folder whose work in the background is never run: nothing is stopped, deleted or rebooted. Driven with the Playwright
Chromium, as test_page.py is."""

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from tests.unit.admin.refusing import refusing_path  # noqa: F401  (an autouse fixture)
from tests.unit.control.test_page import PageServer, browser, fits  # noqa: F401  (browser is a fixture)
from tests.unit.control.test_reset_api import Helper
from tests.unit.control.test_settings_page import unlocked_page

playwright = pytest.importorskip("playwright.sync_api")

PIN = "2468"


def open_reset(page):
    page.click("#settings-menu [data-page='reset']")
    page.wait_for_selector("#settings-page .reset-page", timeout=5000)
    page.wait_for_function("document.querySelector('.reset-last').textContent !== ''", timeout=5000)


def resets(helper):
    """What the helper was asked to reset (the page's readings of the last reset and of the watch are left out)."""
    return [args for job, args in helper.calls if job == "reset"]


def box_fits(page):
    """Nothing scrolls: not the page, not the screen under the top bar, and not the Settings page's own box."""
    return fits(page) and page.evaluate("""() => { const b = document.getElementById('settings-page');
        return b.scrollHeight <= b.clientHeight + 1; }""")


def test_the_reset_page_has_the_three_levels_and_fits_the_touch_pi(browser, tmp_path):  # noqa: F811
    helper = Helper(tmp_path)
    with PageServer(admin=helper) as server:
        page = unlocked_page(browser, server, pin=PIN)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        open_reset(page)
        assert [r.get_attribute("data-level") for r in page.locator(".reset-row").all()] == ["repair", "settings", "factory"]
        assert [b.inner_text().strip() for b in page.locator(".reset-go").all()] == ["Repair", "Reset settings", "Factory reset"]
        switches = [b.inner_text().strip() for b in page.locator(".reset-row[data-level='settings'] .setting-switch").all()]
        assert switches == ["Keep the keys: No", "Keep the PIN: Yes", "Keep the HTTPS authority: Yes"]
        assert page.locator(".reset-last").inner_text() == "No reset has been done on this room yet."
        assert page.locator(".reset-notice").is_hidden()
        assert box_fits(page), "the Reset page scrolls at 1280 by 800"
        assert page.locator("#settings-menu .menu-item").count() == 14
        assert errors == []
        page.close()


def test_a_settings_reset_asks_a_second_tap_and_sends_what_is_kept(browser, tmp_path):  # noqa: F811
    helper = Helper(tmp_path)
    with PageServer(admin=helper) as server:
        page = unlocked_page(browser, server, pin=PIN)
        open_reset(page)
        page.click(".reset-row[data-level='settings'] .setting-switch >> nth=0")      # keep the keys
        go = page.locator(".reset-row[data-level='settings'] .reset-go")
        go.click()
        assert go.inner_text().strip() == "Tap again: the settings go back" and resets(helper) == []
        go.click()
        page.wait_for_function("document.querySelector('.reset-message').textContent.startsWith('Resetting the settings')", timeout=5000)
        assert ("reset", {"level": "settings", "keep_keys": True, "keep_pin": True, "keep_https": True}) in helper.calls
        assert len(helper.queued) == 1                                     # the work itself is never run here
        page.close()


def test_a_factory_reset_wants_the_pin_and_the_word_before_its_second_tap(browser, tmp_path):  # noqa: F811
    helper = Helper(tmp_path)
    with PageServer(admin=helper) as server:
        page = unlocked_page(browser, server, pin=PIN)
        open_reset(page)
        row = ".reset-row[data-level='factory']"
        go = page.locator(f"{row} .reset-go")
        go.click()
        assert page.locator(".reset-message").inner_text() == "Enter the PIN again to confirm"
        page.fill(f"{row} input[type='password']", PIN)
        page.fill(f"{row} input[type='text']", "reset")
        go.click()
        assert page.locator(".reset-message").inner_text() == "Type RESET to confirm"
        page.fill(f"{row} input[type='text']", "RESET")
        go.click()
        assert go.inner_text().strip() == "Tap again: everything goes" and resets(helper) == []
        go.click()
        page.wait_for_function("document.querySelector('.reset-message').textContent.startsWith('Resetting to factory settings')",
                               timeout=5000)
        assert ("reset", {"level": "factory"}) in helper.calls
        assert page.locator(f"{row} input[type='password']").input_value() == ""   # the PIN is not left on the screen
        assert box_fits(page)
        page.close()


def test_a_wrong_pin_refuses_the_factory_reset(browser, tmp_path):  # noqa: F811
    helper = Helper(tmp_path)
    with PageServer(admin=helper) as server:
        page = unlocked_page(browser, server, pin=PIN)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        open_reset(page)
        row = ".reset-row[data-level='factory']"
        go = page.locator(f"{row} .reset-go")
        page.fill(f"{row} input[type='password']", "1357")
        page.fill(f"{row} input[type='text']", "RESET")
        go.click()
        assert go.inner_text().strip() == "Tap again: everything goes"
        go.click()
        page.wait_for_function("document.querySelector('.reset-message').textContent.includes('PIN')", timeout=10000)
        assert page.locator(".reset-message").inner_text().startswith("Wrong PIN"), (page.locator(".reset-message").inner_text(), errors)
        assert resets(helper) == [] and errors == []
        page.close()


def test_the_notice_of_a_room_that_recovered_shows_on_the_page_and_the_tv_until_it_is_hidden(browser, tmp_path):  # noqa: F811
    helper = Helper(tmp_path)
    with PageServer(admin=helper) as server:
        at = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
        (Path(server._settings_dir.name) / "recovery-notice.json").write_text(json.dumps({"state": "recovered", "what": "config", "at": at}))
        tv = browser.new_page(viewport={"width": 1920, "height": 1080})
        tv.goto(f"http://127.0.0.1:{server.port}/tv")
        tv.wait_for_selector("#recovery-notice:not([hidden])", timeout=5000)
        assert tv.locator("#recovery-notice").inner_text().startswith(
            "The room kept stopping as it started: it went back to the settings it last started with.")
        assert "Options, Settings, Reset" in tv.locator("#recovery-notice").inner_text()
        page = unlocked_page(browser, server, pin=PIN)
        open_reset(page)
        assert page.locator(".reset-notice").is_visible()
        assert "put back the settings it last started with" in page.locator(".reset-notice").inner_text()
        assert page.locator(".reset-page > .tool-note").is_hidden()          # the notice takes the lead line's place
        assert box_fits(page)
        page.click(".reset-hide")
        page.wait_for_selector(".reset-notice", state="hidden", timeout=5000)
        tv.wait_for_selector("#recovery-notice", state="hidden", timeout=10000)
        tv.close()
        page.close()


def test_without_the_helper_the_page_says_so(browser):  # noqa: F811
    with PageServer() as server:
        page = unlocked_page(browser, server, pin=PIN)
        page.click("#settings-menu [data-page='reset']")
        page.wait_for_function("document.querySelector('.reset-message') && document.querySelector('.reset-message').textContent !== ''",
                               timeout=5000)
        assert page.locator(".reset-message").inner_text() == "Not available on this device"
        assert all(b.is_disabled() for b in page.locator(".reset-go").all())
        page.close()
