"""The system update on the room's screens (spec 2026-12-14 automatic system updates), in the Playwright Chromium: Settings › Software's
System card (how the last run went, Check now and Update now, the bar while one runs, the restart an update needs, what went wrong), the
line in the table screen's top bar and the TV's badge with its bar. Each fits the touch Pi's 1280 by 800. The root helper is a scripted
stand-in whose system record a test sets: nothing here runs apt or a reboot."""

import time

import pytest

from openroom.meeting.providers.base import MeetingState
from tests.unit.control.test_page import PageServer, browser, fits, open_page  # noqa: F401  (browser is a fixture)
from tests.unit.control.test_settings_page import unlocked_page
from tests.unit.control.test_settings_software_page import ScriptedHelper, github, open_software

playwright = pytest.importorskip("playwright.sync_api")


class SystemHelper(ScriptedHelper):
    """ScriptedHelper with the system jobs: `system` is what system_status answers."""

    def __init__(self, system=None):
        super().__init__()
        self.system = dict(system or {"state": "none", "reboot_required": False, "reboot_why": []})

    async def call(self, job, **args):
        if job in ("system_status", "system_check", "system_upgrade"):
            self.calls.append((job, args))
            if job == "system_upgrade":
                self.system.update(state="updating", action="upgrade", percent=0.0, words="")
                return {"ok": True, "updating": True}
            if job == "system_check":
                self.system.update(state="checking", action="check", percent=0.0)
                return {"ok": True, "checking": True}
            return {"ok": True, **self.system}
        return await super().call(job, **args)


def open_system(page):
    open_software(page)
    page.wait_for_selector(".system-card .system-state:not(:empty)", timeout=5000)
    page.wait_for_function("document.querySelector('.system-state').textContent !== 'Loading'", timeout=5000)


def text(page, selector):
    return page.locator(selector).inner_text().strip()


def test_the_system_card_says_how_it_updates_and_update_now_shows_the_bar(browser):  # noqa: F811
    helper = SystemHelper()
    with PageServer(admin=helper, github=github()) as server:
        page = unlocked_page(browser, server)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        open_system(page)
        assert text(page, ".system-title") == "System"
        assert text(page, ".system-state") == "No system update has run yet"
        assert text(page, ".system-plan") == "Updates by itself between 02:00 and 05:00 while the room is idle"
        assert not page.locator(".system-progress").is_visible() and not page.locator(".system-notice").is_visible()
        assert fits(page)
        page.click(".system-update")
        page.wait_for_function("document.querySelector('.system-message').textContent === 'Updating'", timeout=5000)
        assert ("system_upgrade", {}) in helper.calls
        helper.system.update(percent=42.4, words="Unpacking curl (amd64)")
        page.wait_for_function("document.querySelector('.system-progress').value === 42", timeout=8000)
        assert page.locator(".system-progress").is_visible()
        assert text(page, ".system-state") == "Updating the system… 42 % (Unpacking curl (amd64))"
        assert page.locator(".system-update").is_disabled() and page.locator(".system-check").is_disabled()
        assert fits(page)
        helper.system = {"state": "done", "upgraded": 12, "at": "2026-12-15T02:41:00+01:00", "reboot_required": True,
                         "reboot_why": ["linux-image-amd64", "libc6"]}
        page.wait_for_function("!document.querySelector('.system-progress').checkVisibility()", timeout=8000)
        assert text(page, ".system-state").startswith("12 packages updated")
        assert text(page, ".system-plan") == ("A restart is needed to finish the update (linux-image-amd64, libc6): it restarts between "
                                              "02:00 and 05:00 while the room is idle, or tap Reboot")
        assert fits(page)
        assert errors == []
        page.close()


def test_a_failed_update_says_why_and_that_the_next_one_finishes_it(browser):  # noqa: F811
    helper = SystemHelper({"state": "failed", "interrupted": True, "reboot_required": False, "reboot_why": [],
                           "why": "The system update was cut short (the computer or the helper stopped): the next one finishes it first"})
    with PageServer(admin=helper, github=github()) as server:
        page = unlocked_page(browser, server)
        open_system(page)
        assert text(page, ".system-state") == "The last system update did not finish"
        assert text(page, ".system-notice") == ("The system update was cut short (the computer or the helper stopped): the next one "
                                                "finishes it first. The next update finishes it first.")
        assert fits(page)
        page.close()


def test_check_now_lists_what_would_be_installed(browser):  # noqa: F811
    helper = SystemHelper()
    with PageServer(admin=helper, github=github()) as server:
        page = unlocked_page(browser, server)
        open_system(page)
        page.click(".system-check")
        page.wait_for_function("document.querySelector('.system-message').textContent === 'Checking'", timeout=5000)
        helper.system = {"state": "checked", "available": 2, "packages": ["libc6", "curl"], "reboot_required": False, "reboot_why": []}
        page.wait_for_function("document.querySelector('.system-state').textContent === '2 system updates to install'", timeout=8000)
        assert text(page, ".system-notice") == "To install: libc6, curl"
        assert ("system_check", {}) in helper.calls and ("system_upgrade", {}) not in helper.calls
        assert fits(page)
        page.close()


def test_update_now_waits_while_a_meeting_is_on(browser):  # noqa: F811
    helper = SystemHelper()
    with PageServer(admin=helper, github=github()) as server:
        page = unlocked_page(browser, server)
        server.meeting.state = MeetingState.CONNECTED
        open_system(page)
        assert page.locator(".system-update").is_disabled() and page.locator(".system-check").is_enabled()
        page.close()


def test_without_the_helper_the_card_says_so(browser):  # noqa: F811
    with PageServer(admin=None, github=github()) as server:
        page = unlocked_page(browser, server)
        page.click("#settings-menu [data-page='software']")
        page.wait_for_function("document.querySelector('.system-state') && "
                               "document.querySelector('.system-state').textContent === 'Not available on this device'", timeout=5000)
        assert not page.locator(".system-update").is_visible()
        page.close()


def test_the_table_screen_and_the_tv_say_the_update_and_the_restart(browser):  # noqa: F811
    with PageServer(admin=SystemHelper()) as server:
        updates = server.service.system_updates
        updates._record = {"state": "updating", "percent": 42.4, "words": "Unpacking curl (amd64)"}
        page = open_page(browser, server)
        page.wait_for_function("document.querySelector('#system-update-note') && "
                               "!document.querySelector('#system-update-note').hidden", timeout=5000)
        assert text(page, "#system-update-note") == "Updating the system… 42 %"
        assert fits(page)
        tv = browser.new_page(viewport={"width": 1280, "height": 720})
        tv.goto(f"http://127.0.0.1:{server.port}/tv", wait_until="networkidle")
        tv.wait_for_function("!document.querySelector('#system-badge').hidden", timeout=5000)
        assert text(tv, "#system-badge-words") == "Updating the system… 42 %"
        assert tv.evaluate("document.querySelector('#system-bar-fill').style.width") == "42%"
        updates._record = {"state": "done"}
        updates._reboot_at = time.time() + 120
        page.wait_for_function("document.querySelector('#system-update-note').textContent === "
                               "'The room restarts in a moment to finish a system update'", timeout=5000)
        tv.wait_for_function("document.querySelector('#system-badge-words').textContent === "
                             "'The room restarts in a moment to finish a system update'", timeout=5000)
        assert fits(page)
        updates._reboot_at = None
        page.wait_for_function("document.querySelector('#system-update-note').hidden", timeout=5000)
        tv.wait_for_function("document.querySelector('#system-badge').hidden", timeout=5000)
        tv.close()
        page.close()
