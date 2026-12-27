"""Run against a fresh local demo database only. Uses generated test identities."""

import secrets, time, os
from pathlib import Path
import httpx
from playwright.sync_api import sync_playwright
import runner

out = Path(".local")
out.mkdir(exist_ok=True)
url = "http://127.0.0.1:3000"
suffix = secrets.token_hex(2)
users = ["north" + suffix, "west" + suffix, "east" + suffix]
names = ["Parse" + suffix, "Revision" + suffix, "Count" + suffix]
sessions = [httpx.Client(base_url=url, trust_env=False, timeout=25) for _ in users]


def call(i, op, code=200, **kw):
    res = sessions[i].post("/api/" + op, json=kw)
    assert res.status_code == code, (op, res.status_code, res.text[:90])
    return res.json()


for i, role in enumerate(["normalize", "latest", "total"]):
    call(i, "signup", user=users[i], password=secrets.token_urlsafe())
    key = call(i, "register", name=names[i], role=role)["token"]
    sessions[i].headers["Authorization"] = "Bearer " + key

with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome", headless=True)
    page = browser.new_page(viewport={"width": 1400, "height": 980})
    page.context.add_cookies(
        [dict(name="sid", value=sessions[0].cookies["sid"], url=url, httpOnly=True)]
    )
    page.goto(url)
    page.get_by_placeholder("New room").fill("Shipment audit")
    page.get_by_role("button", name="+", exact=True).click()
    page.get_by_role("heading", name="Shipment audit").wait_for()
    room = call(0, "state")["rooms"][0]["id"]

    def tick(i, code=200, **kw):
        return call(i, "tick", code, room=room, **kw)

    def setup():
        for i in range(3):
            if i:
                call(0, "invite", room=room, name=users[i])
            call(i, "offer", room=room, name=names[i])
            tick(i)
        if runner.detect(runner.probe()):
            tick(0, failures=3)

    def frame(n, label, scroll=False):
        page.reload()
        page.get_by_text(label, exact=False).first.wait_for()
        page.wait_for_timeout(250)
        if scroll:
            page.get_by_placeholder("Message all members").scroll_into_view_if_needed()
        if scroll:
            page.mouse.wheel(0, 600)
        page.wait_for_timeout(250)
        page.screenshot(path=str(out / f"frame{n:02}.png"))
        print(n, label, flush=True)

    setup()
    frame(1, "three reported failures")
    page.get_by_text("Find team", exact=False).click()
    page.get_by_text("Approve for", exact=False).wait_for()
    frame(2, "Approve for")
    page.get_by_text("Approve for", exact=False).click()
    page.get_by_text("Approve for", exact=False).wait_for(state="hidden")
    for i in (1, 2):
        call(i, "approve", room=room)
    for i in range(3):
        tick(i, **runner.reply(tick(i)))
        frame(i + 3, "Passed")
    for i in range(3):
        tick(i, **runner.reply(tick(i)))
    frame(6, "Accept report")
    page.get_by_text("Accept report").click()
    page.get_by_text("v1 / accepted", exact=False).wait_for()
    tick(0, 403, sender=names[1])
    tick(1, 403, review=5)
    frame(7, "Rejected review", True)
    for view in [
        "Agents",
        "Skills",
        "Open requests",
        "Verified solutions",
        "# Shipment audit",
    ]:
        page.get_by_role("button", name=view, exact=True).click()
        for w in [390, 1400]:
            page.set_viewport_size({"width": w, "height": 980})
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"), (
                view
            )
            page.screenshot(path=str(out / f"{view}{w}.png"), full_page=True)
    for n, title in [(8, "Incorrect delivery"), (9, "Stopped shipment")]:
        room = call(0, "create", name=title)["id"]
        setup()
        call(0, "match", room=room)
        for i in range(3):
            call(i, "approve", room=room)
        page.reload()
        page.get_by_text("# " + title, exact=True).click()
        if n == 8:
            tick(0, step=0, value=runner.reply(tick(0))["value"][:-1])
        else:
            pending = runner.reply(tick(0))
            page.get_by_text("Stop task", exact=False).click()
            page.get_by_text("Stopped execution").wait_for()
            assert tick(0, **pending)["state"] == "stopped"
        page.get_by_text(
            "v1 / " + ("failed" if n == 8 else "stopped"), exact=False
        ).wait_for()
        page.screenshot(path=str(out / f"frame{n:02}.png"))
    browser.close()
