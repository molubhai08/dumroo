"""Run against a fresh local demo database only. Uses generated test identities."""

import secrets, time, sys, json
from concurrent.futures import ThreadPoolExecutor
import ai_agent
import watch
from pathlib import Path
import httpx
from playwright.sync_api import sync_playwright
import runner

out = Path(".local")
live = "--codex" in sys.argv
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
    page = browser.new_page(
        viewport={"width": 1400, "height": 980},
        record_video_dir=str(out),
        record_video_size={"width": 1400, "height": 980},
    )
    page.context.add_cookies(
        [dict(name="sid", value=sessions[0].cookies["sid"], url=url, httpOnly=True)]
    )
    page.goto(url)
    page.locator("nav summary").click()
    page.get_by_label("Execution mode").select_option("codex" if live else "local")
    page.get_by_placeholder("New room").fill("Shipment audit")
    if live:
        page.get_by_label("Synthetic quantities").fill("17,4,2,26")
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
        if live and not getattr(setup, "observed", False):
            observation, setup.attempts = watch.regression(
                call(0, "state")["rooms"][0]["rows"]
            )
            print(observation, flush=True)
            setup.observed = True
            tick(0, **observation)
            for i in range(3):
                tick(i)
        elif not live and runner.detect(runner.probe()):
            tick(0, failures=3)

    def frame(n, label, scroll=False):
        page.reload()
        page.locator("nav summary").click()
        page.get_by_text("# Shipment audit",exact=True).click()
        page.get_by_text(label, exact=False).first.wait_for()
        page.wait_for_timeout(250)
        if scroll:
            page.get_by_placeholder("Message all members").scroll_into_view_if_needed()
        if scroll:
            page.get_by_text(label, exact=False).first.evaluate(
                "e=>e.scrollIntoView({block:'center'})"
            )
        if n == 6:
            page.get_by_text("Accept report").evaluate(
                "e=>e.scrollIntoView({block:'center'})"
            )
        page.wait_for_timeout(250)
        page.screenshot(path=str(out / f"frame{n:02}.png"))
        print(n, label, flush=True)
        page.wait_for_timeout(4000 if n in (1, 2, 6, 7) else 500)

    setup()
    frame(1, "three reported failures")
    page.get_by_text("Find team", exact=False).click()
    page.get_by_text("Approve for", exact=False).wait_for()
    frame(2, "Approve for")
    page.get_by_text("Approve for", exact=False).click()
    page.get_by_text("Approve for", exact=False).wait_for(state="hidden")
    for i in (1, 2):
        call(i, "approve", room=room)
    if live:
        with ThreadPoolExecutor(3) as pool:
            jobs = [
                pool.submit(ai_agent.run, room, c.headers["Authorization"].split()[1])
                for c in sessions
            ]
            try:
                for i in range(3):
                    while True:
                        for job in jobs:
                            if job.done():
                                job.result()
                        snapshot = call(0, "state")["rooms"][0]
                        if snapshot["state"] not in ("running", "verified"):
                            raise RuntimeError(snapshot["state"])
                        if len(snapshot["results"]) > i:
                            break
                        time.sleep(0.4)
                    frame(i + 3, "Passed")
                logs = [job.result(timeout=150) for job in jobs]
                final = call(0, "state")["rooms"][0]
                assert final["state"] == "verified" and all(
                    len(log) == 2 for log in logs
                )
                report = {
                    "runtime": "codex exec",
                    "rescue": final["observation"],
                    "attempts": setup.attempts,
                    "rows": final["rows"],
                    "agents": dict(zip(names, logs)),
                    "results": final["results"],
                    "reviews": final["reviews"],
                }
                (out / "evidence.json").write_text(json.dumps(report, indent=2))
            except BaseException:
                if call(0, "state")["rooms"][0]["state"] == "running":
                    call(0, "stop", room=room)
                raise
    else:
        for i in range(3):
            tick(i, **runner.reply(tick(i)))
            frame(i + 3, "Passed")
        for i in range(3):
            tick(i, **runner.reply(tick(i)))
    frame(6, "Accept report")
    if live:
        with page.expect_download() as download:
            page.get_by_text("Export my evidence", exact=False).click()
        exported = json.loads(download.value.path().read_text())
        assert len(exported["contributions"]) == len(exported["reviews"]) == 1
        assert all(name not in json.dumps(exported) for name in names)
    page.get_by_text("Accept report").click()
    page.get_by_text("v1 / accepted", exact=False).wait_for()
    tick(0, 403, sender=names[1])
    tick(1, 403, review=5)
    frame(7, "Rejected review", True)

    def layouts():
        for view in [
            "My agents",
            "Skills",
            "People",
            "Verified solutions",
            "# Shipment audit",
        ]:
            if view in ("Skills","Verified solutions","# Shipment audit") and not page.locator("nav details").evaluate("e=>e.open"):
                page.locator("nav summary").click()
            page.get_by_role("button", name=view, exact=True).click()
            for w in [390, 1400]:
                page.set_viewport_size({"width": w, "height": 980})
                assert page.evaluate(
                    "document.documentElement.scrollWidth<=innerWidth"
                ), view
                page.screenshot(path=str(out / f"{view}{w}.png"), full_page=True)

    for n, title in [(8, "Incorrect delivery"), (9, "Stopped shipment")]:
        room = call(0, "create", name=title)["id"]
        setup()
        call(0, "match", room=room)
        for i in range(3):
            call(i, "approve", room=room)
        page.reload()
        page.locator("nav summary").click()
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
        page.wait_for_timeout(4000)
    video = page.video
    video_path = video.path()
    layouts()
    page.context.close()
    print(video_path)
    browser.close()
