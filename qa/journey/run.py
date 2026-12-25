"""Browser release audit. Synthetic trades only. See README.md for the check matrix."""
import base64
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
import sys
from threading import Thread
from unittest.mock import patch

from playwright.sync_api import sync_playwright, expect
from werkzeug.serving import make_server, WSGIRequestHandler

from examples import QUIVER, PARTIAL
from wsgi import app
import prices

from qa.provenance import output_dir, record

RELEASE = None
CHANNEL = os.getenv("CRAFTPATH_BROWSER", "msedge")
AXE = os.getenv("CRAFTPATH_AXE")
OUT = output_dir("journey", os.getenv("JOURNEY_OUT"))
COLD = PARTIAL + "\nAdds 15 to 22 Cold Damage to Attacks"
BOTH = COLD + "\n39% increased Damage with Bow Skills"
DIV = "Divine Orb"
EX = "Exalted Orb"
MANA = "ManaGainedFromEnemyDeath6"
STAMP = datetime(2026, 12, 15, 12, tzinfo=timezone.utc)
RESULTS = []
SCANS = []


class Quiet(WSGIRequestHandler):
    def log(self, *args, **kwargs):
        pass


def synthetic_feed(*_):
    return {
        "core": {"primary": "exalted", "rates": {}, "items": [
            {"id": "exalted", "name": EX}, {"id": "divine", "name": DIV},
            {"id": "chaos", "name": "Chaos Orb"}, {"id": "trans", "name": "Orb of Transmutation"}
        ]},
        "lines": [{"id": k, "primaryValue": v}
                  for k, v in (("divine", 100), ("chaos", 2), ("trans", .5))]
    }


class Case:
    def __init__(self, browser, url, name, width=1440):
        self.name = name
        self.details = {}
        self.errors = []
        self.age = 0
        self.feed = prices.Market(fetch=synthetic_feed, clock=lambda: STAMP.timestamp() + self.age)
        self.feed.read(True)
        self.page = browser.new_page(viewport={"width": width, "height": 844 if width < 600 else 480 if width == 720 else 960},
                                     device_scale_factor=2 if width == 720 else 1,
                                     is_mobile=width < 600 and CHANNEL != "firefox", has_touch=width < 600, reduced_motion="reduce",
                                     timezone_id="UTC", locale="en-US")
        self.page.set_default_timeout(5000)
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        self.page.on("console", lambda msg: self.errors.append(msg.text) if msg.type in ("error", "warning")
                     and "Failed to load resource" not in msg.text else None)
        self.page.clock.install(time=STAMP)
        self.l = self.page.locator
        self.browser, self.url, self.width = browser, url, width

    def boot(self):
        self.page.goto(self.url)
        self.l("#raw").wait_for()
        self.l("#cancel").wait_for(state="hidden")

    def click(self, sel):
        self.l(sel).first.click()

    def submit(self, form):
        self.click(f"#{form} button[type=submit]")

    def export(self, modal=False):
        with self.page.expect_download() as event:
            self.click(("dialog " if modal else "#stage ") + "[data-action=export]")
        return json.loads(event.value.path().read_text(encoding="utf8"))

    def back(self, step):
        """0 is Setup, 3 is Compare, 4 is Craft."""
        self.click(f"[data-to='{step}']")

    def open(self, *ids):
        """Open collapsed sections through their own summaries."""
        for name in ids:
            if self.l(f"#{name}").get_attribute("open") is None:
                self.click(f"#{name} > summary")

    def edit_goal(self, i):
        control = self.l(f'[data-goal="{i}"]')
        if not control.is_visible():
            self.click(f'.slot:has([data-goal="{i}"]) .slot-head')
        control.wait_for()

    def find(self, side, term):
        self.l(f".slot.{side} .slot-head").filter(has_text="Any stat is fine").first.click()
        self.l("#search").fill(term)

    def money(self):
        """The audit's amounts are in Divine Orbs against a budget of 100."""
        self.open("more-budget")
        if self.l("#unit").is_enabled():
            self.l("#unit").select_option(DIV)
        self.l("#budget").fill("100")

    def setup(self):
        self.click("[data-key=quiver]")
        expect(self.l(".item").first).to_contain_text("Demon Needle")
        expect(self.l(".item").first).to_contain_text("Item level 82")
        assert self.l("[data-goal]").count() == 6
        self.l(f"[data-protect={MANA}]").uncheck()

    def constraints(self):
        self.money()
        self.open("more-prices")
        self.click("[data-action=partial]")
        self.l("#partial_price").fill("20")
        self.l("#base_price").fill("10")
        self.l("#finished_price").fill("90")

    def plan(self):
        self.click("[type=submit][form=options]")
        self.l("#step-info").wait_for()
        self.back(3)
        self.l(".strategy").first.wait_for()
        self.l("#cancel").wait_for(state="hidden")

    def compare(self):
        self.setup()
        self.constraints()
        self.plan()
        assert self.l(".strategy").count() == 6
        # Greater and Perfect marks may replace the released line. The basic mark still stops at 64.
        assert self.l("[data-id=modify]").count() == 1
        expect(self.l("#stage")).to_contain_text("Crimson Iron supports item level 64 or below")
        expect(self.l(".strategy").filter(has_text="Finish a partial")).to_contain_text("20.01 Div")

    def execute(self, key="partial"):
        self.click(f"[data-action=execute][data-id={key}]")
        self.l("#result").wait_for()
        if key == "partial":
            expect(self.l("#performed")).to_have_value(EX)
            expect(self.l(".item").first).to_contain_text("Frost Nock")
            assert not self.l("#action option").filter(has_text="Crimson Iron").count()

    def draft(self, text=COLD, amount="20.01"):
        self.l("#result-text").fill(text)
        self.l("#paid").fill(amount)

    def record(self, text=COLD, amount="20.01"):
        self.draft(text, amount)
        self.submit("result")
        self.proceed()
        self.back(3)
        self.l(".strategy").first.wait_for()
        self.l("#cancel").wait_for(state="hidden")

    def proceed(self):
        """Accept the item that was read. Only this records the payment."""
        self.l(".decide").wait_for()
        self.click("[data-action=continue]")
        self.l("#outcome .item").wait_for(state="detached")
        self.l("#cancel").wait_for(state="hidden")

    def price(self, value):
        self.click("[data-action=prices]")
        self.l('#rates [name="Divine Orb"]').fill(value)
        self.submit("rates")

    def shot(self, label, caption, full=True):
        p = self.page
        if os.getenv("JOURNEY_SHOTS") == "0":
            return
        p.wait_for_load_state("networkidle")
        p.evaluate("document.fonts.ready")
        assert not self.l("#cancel:visible, #dialog-cancel:visible").count()
        if full:
            self.l(".brand").scroll_into_view_if_needed()
        else:
            self.l("#dialog-title").scroll_into_view_if_needed()
        image = base64.b64encode(p.screenshot(full_page=full)).decode()
        # Put a caption OUTSIDE the unchanged capture in a separate document.
        sheet = self.browser.new_page(viewport=p.viewport_size)
        try:
            sheet.set_content(f"""<!doctype html><style>
            body{{margin:0;background:#0e1821;color:white;font:14px/1.4 Arial,sans-serif}}
            header{{padding:12px 18px;border-bottom:2px solid #d1b67e}}
            b{{color:#e4c284;font-size:17px}} img{{display:block}}</style>
            <header><b>{caption}</b><br>QA · {self.width} × {p.viewport_size['height']} CSS px · {CHANNEL}
            · {RELEASE[:12]} · Synthetic prices &amp; outcomes</header>
            <img src="data:image/png;base64,{image}">""")
            file = f"{label}-{self.width}.png"
            sheet.screenshot(path=OUT / "shots" / file, full_page=True)
            self.details.setdefault("shots", []).append(file)
        finally:
            sheet.close()


def transaction(t, mode):
    t.compare()
    t.execute()
    t.record()
    t.execute("modify")
    before = t.export()
    assert before["input"]["spent"] == 20.01 and len(before["history"]) == 1
    assert before["input"]["text"] == COLD
    t.draft(BOTH, "0.01")
    held = []
    parses = []
    p = t.page
    p.on("response", lambda r: parses.append(r.status) if r.url.endswith("/parse-item") else None)

    def intercept(route):
        if mode == "validation":
            route.fulfill(status=422, json={"error": "QA validation rejected this plan."})
        elif mode == "disconnect":
            route.abort("connectionreset")
        else:
            held.append((route, route.fetch()))

    p.route("**/api/plan", intercept, times=1)
    submissions = []
    p.on("request", lambda r: submissions.append(r.post_data_json["spent"]) if r.url.endswith("/plan") else None)
    with p.expect_response("**/api/parse-item"):
        t.submit("result")
    t.l(".decide").wait_for()
    assert not submissions and t.export() == before, "reading a result must not record it"
    t.click("[data-action=continue]")
    if mode not in ("validation", "disconnect"):
        for _ in range(100):
            if held:
                break
            p.wait_for_timeout(25)
        assert held and held[0][1].status == 200
        expect(t.l("#status")).to_contain_text("Updating")
        assert t.l("#stage").get_attribute("inert") is not None
        if mode == "timeout":
            p.clock.fast_forward(31000)
        elif mode == "double":
            p.keyboard.press("Enter")
            pos = t.l("[data-action=continue]").bounding_box()
            p.mouse.click(pos["x"] + 3, pos["y"] + 3)
            held[0][0].fulfill(response=held[0][1])
        else:
            t.click("#cancel")
    t.details["parse_http"] = list(parses)
    assert parses == [200]
    if mode != "double":
        expected = {"validation": "QA validation", "disconnect": "connection", "timeout": "timed out"}
        expect(t.l("#error")).to_contain_text(expected.get(mode, "Cancelled"))
        t.details["error"] = t.l("#error").inner_text()
        expect(t.l("#result-text")).to_have_value(BOTH)
        expect(t.l("#paid")).to_have_value("0.01")
        assert t.export() == before, "snapshot changed on failure"
        t.details["original_export_preserved"] = True
        if mode == "late":
            # Distinguish the second in-flight payment from the older response.
            t.l("#paid").fill("0.02")
            assert not t.l(".decide").count(), "an edited payment must be read again"
            t.submit("result")
            t.l(".decide").wait_for()
        elif held:
            held[0][0].fulfill(response=held[0][1])
        t.click("[data-action=continue]")
    t.l("#outcome .item").wait_for(state="detached")
    if mode == "late":
        held[0][0].fulfill(response=held[0][1])
        p.wait_for_load_state("networkidle")
    final = t.export()
    t.details.update(submissions=submissions, spent=final["input"]["spent"], records=len(final["history"]))
    assert len(submissions) == (1 if mode == "double" else 2)
    assert final["history"][:1] == before["history"] and len(final["history"]) == 2
    assert final["history"][1]["after"]["text"] == BOTH
    assert final["input"]["spent"] == final["plan"]["spent"] == (20.03 if mode == "late" else 20.02)


def changes(t, field):
    t.compare()
    original = t.export()["input"]
    if field in ("item", "base", "level"):
        t.back(0)
        old, new = {"item": ("Demon Needle", "Other Needle"), "level": ("82", "83"),
                    "base": ("Serrated Quiver", "Broadhead Quiver")}[field]
        t.open("change")
        t.l("#raw").fill(QUIVER.replace(old, new))
        t.submit("start")
        expect(t.l(".item").first).to_contain_text(new)
    elif field in ("goal", "minimum", "protection"):
        t.back(0)
        if field == "goal":
            t.edit_goal(5)
            t.l('[data-goal="5"]').select_option("preferred")
        elif field == "minimum":
            t.edit_goal(0)
            t.l('[data-roll="0"]').fill("15")
        else:
            t.l(f"[data-protect={MANA}]").check()
    elif field == "prices":
        t.price("200")
    else:
        t.back(0)
        t.open("more-budget", "more-prices", "more-risk")
        if field in ("risk", "allowed"):
            if field == "risk":
                t.l("[name=risk]").check()
            else:
                t.l('[name=allowed][value="Exalted Orb"]').uncheck()
        elif field == "unit":
            t.l("#unit").select_option("Exalted Orb")
        elif field == "partial":
            t.l("#partial").fill(COLD)
        else:
            t.l("#" + field).fill({"budget": "20", "max_attempt": ".001"}[field])
    assert not t.l(".strategy, [data-action=execute], #result").count()
    assert t.l('[data-to="3"]').is_disabled()
    with t.page.expect_request("**/api/plan") as event:
        t.plan()
    exported = t.export()
    updated = exported["input"]
    key = {"item": "text", "level": "text", "base": "text", "goal": "goals", "minimum": "goals",
           "protection": "protected", "partial": "partial_text", "prices": "overrides"}.get(field, field)
    t.details["changed"] = [k for k in set(original) | set(updated) if original.get(k) != updated.get(k)]
    assert key in t.details["changed"] and updated == event.value.post_data_json
    steps = [s for s in exported["plan"]["steps"] if s["strategy"] == "partial"]
    if field in ("budget", "max_attempt"):
        assert not [s for s in steps if s["currency"] == EX]
    elif field == "allowed":
        assert all(EX not in s["materials"] for s in steps)
    elif field == "prices":
        assert exported["plan"]["quotes"][EX]["value"] == .005
    elif field == "unit":
        assert exported["plan"]["unit"] == EX and exported["plan"]["quotes"][EX]["value"] == 1
    elif field == "minimum":
        expect(t.l(".context")).to_contain_text("minimum 15")
    elif field == "risk":
        expect(t.l("#stage")).to_contain_text("allowed removal")
    elif field == "partial":
        assert len(exported["plan"]["starts"]["partial"]["matched"]) == 4
    elif field in ("item", "level", "base"):
        expect(t.l(".item").first).to_contain_text(new)


def launch():
    for m in ["validation", "timeout", "cancel", "disconnect", "double", "late"]:
        yield f"transaction/{m}", 1440, transaction, (m,)
    for m in ("goal", "minimum", "protection", "risk", "allowed", "item", "base", "level", "budget",
              "max_attempt", "unit", "prices", "partial"):
        yield f"change/{m}", 1440, changes, (m,)
    yield from extra()


def run():
    from traceback import extract_tb
    if AXE:
        assert sha256(Path(AXE).read_bytes()).hexdigest() == (
            "20c09fe157a8a34a30e241aaa1fcdade657734f08ab379ecfbeb7d45cc46e878")
    global RELEASE
    audit = record("journey", OUT)
    RELEASE = audit["head"]
    server = make_server("127.0.0.1", 0, app, threaded=True, request_handler=Quiet)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with sync_playwright() as pw:
            engine = CHANNEL if CHANNEL in ("firefox", "webkit") else "chromium"
            browser = getattr(pw, engine).launch(headless=True, **(
                {"channel": CHANNEL} if engine == "chromium" and CHANNEL else {}))
            meta = dict(candidate=RELEASE, channel=CHANNEL, engine=engine, browser=browser.version,
                        os=platform.system(), python=platform.python_version(), playwright=version("playwright"),
                        axe="4.14.0" if AXE else "not run", emulated=True, prices="synthetic",
                        tested=datetime.now(timezone.utc).isoformat())
            print(meta)
            for name, width, check, args in launch():
                if len(sys.argv) > 1 and not any(name.startswith(k) for k in sys.argv[1:]):
                    continue
                t = Case(browser, f"http://127.0.0.1:{server.server_port}", name, width)
                result = dict(name=name, viewport=width, evidence=t.details)
                try:
                    with patch.object(prices, "market", t.feed):
                        t.boot()
                        check(t, *args)
                        assert not t.errors, t.errors
                    result["status"] = "pass"
                except Exception as exc:
                    result["status"] = "fail" if isinstance(exc, AssertionError) else "blocked"
                    line = [f for f in extract_tb(exc.__traceback__) if f.filename == __file__][-1]
                    result["check"] = f"{line.name} · {line.line}"
                    result["issue"] = str(exc)[:400]
                    result["alert"] = t.l("#error").text_content() if t.l("#error").count() else None
                    print(result)
                finally:
                    t.page.close()
                RESULTS.append(result)
                print(name, result["status"], flush=True)
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(5)
    summary = dict(Counter(row["status"] for row in RESULTS))
    report = dict(provenance=audit, environment=meta, summary=summary, cases=RESULTS, scans=SCANS)
    (OUT / "results.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf8")
    print(summary)
    return int(not RESULTS or summary.get("pass") != len(RESULTS))


def expire(t):
    t.compare()
    t.execute()
    t.click(".sources summary")
    expect(t.l("#stage")).to_contain_text("This step costs 0.01 Div")
    prior = t.export()["plan"]["quotes"][EX]
    assert prior["provenance"] == "derived" and prior["retrieved_at"]
    t.age = 961
    t.page.clock.fast_forward(961000)
    expect(t.l("#sources")).to_contain_text("Stale")
    t.details["footer"] = t.l("#sources").inner_text()
    display = t.l("#stage").inner_text()
    t.details["execution"] = display[:750]
    t.details["exported_quote"] = t.export()["plan"]["quotes"][EX]
    snapshot = t.export()
    assert not t.details["exported_quote"]["available"] and t.details["exported_quote"]["value"] is None
    assert snapshot["historicalPlan"]["plan"]["quotes"][EX] == prior
    assert snapshot["market"]["stale"] and DIV not in snapshot["market"]["prices"]
    assert snapshot["market"]["quotes"][EX]["value"] == 1
    assert not snapshot["market"]["quotes"][DIV]["available"]
    assert snapshot["market"]["quotes"][DIV]["ex_per_currency"] is None
    assert t.details["exported_quote"]["ex_per_unit"] is None
    assert snapshot["plan"]["quotes"][DIV]["value"] == 1
    partial = next(a for a in snapshot["plan"]["strategies"] if a["id"] == "partial")
    assert partial["cost"] == 20 and partial["entry_with_step"] is None and "expired" in partial["status"]
    assert all(s["cost"] is None and s["conditional"] for s in snapshot["plan"]["steps"] if EX in s["materials"])
    t.shot("expired", "Expired conversion · Frost Nock · 16 min later")
    t.click("[data-action=prices]")
    expect(t.l("#rates")).to_contain_text("Stale prices")
    t.page.keyboard.press("Escape")
    t.back(0)
    t.plan()
    t.execute()
    expect(t.l("#stage")).to_contain_text("This step costs Unknown")
    t.details["after_recompute"] = t.export()["plan"]["quotes"][EX]
    screen = display.lower()
    assert "0.01 div" not in screen or "stale" in screen or "expired" in screen, (
        "Expired conversion still priced as current in execution")


def provenance(t):
    t.setup()
    t.constraints()
    t.click("[data-action=prices]")
    expect(t.l("#rates")).to_contain_text("poe.ninja")
    rate = t.l('#rates [name="Divine Orb"]')
    expect(rate.locator("..")).to_contain_text("100 Ex")
    for bad in ("0", "-1"):
        rate.fill(bad)
        t.submit("rates")
        assert rate.evaluate("e=>!e.validity.valid")
    rate.fill("200")
    t.click("[data-action=refresh]")
    t.l("#dialog-cancel").wait_for(state="hidden")
    expect(rate).to_have_value("200")
    t.submit("rates")
    t.plan()
    expect(t.l("#sources")).to_contain_text("Manual")
    section = t.l(".strategy").filter(has_text="Finish a partial")
    expect(section).to_contain_text("20.005 Div")
    t.details["comparison"] = section.inner_text()
    t.execute()
    t.click(".sources summary")
    expect(t.l("#stage")).to_contain_text("Exalted Orb · 0.005 Div · manual")
    manual = t.export()["plan"]["quotes"][EX]
    t.details["override"] = manual
    assert manual["provenance"] == "manual" and manual["ex_per_unit"] == 200
    t.price("")
    t.plan()
    t.execute()
    t.click(".sources summary")
    expect(t.l("#stage")).to_contain_text("poe.ninja")
    q = t.export()["plan"]["quotes"][EX]
    t.details["cleared"] = q
    assert q["provenance"] == "derived" and q["value"] == .01 and q["retrieved_at"]


def commitment(t, kind):
    t.compare()
    t.execute(kind)
    if kind == "partial":
        t.record()
        expected, spent, first = COLD, 20.01, {"text": PARTIAL}
    else:
        expect(t.l("#performed")).to_have_value("Orb of Transmutation")
        expected = ("Item Class: Quivers\nRarity: Magic\nPrimed Quiver\n--------\nItem Level: 82\n"
                    "--------\n9% increased Attack Speed (implicit)\n--------\n38% increased Projectile Speed")
        t.record(expected, "10.005")
        spent, first = 10.005, {"base_name": "Primed Quiver", "item_level": 82}
    current = t.export()
    assert len(current["history"]) == 1 and current["history"][0]["before"] == first
    assert current["input"]["text"] == expected and current["input"]["spent"] == spent
    assert not (kind == "partial" and "partial_text" in current["input"])
    assert current["history"][0]["unit"] == DIV
    t.back(0)
    assert t.l("#unit").is_disabled() and t.l("#unit").input_value() == DIV
    t.plan()
    assert t.export()["input"]["spent"] == spent
    t.execute("modify")
    expect(t.l(".item").first).to_contain_text("Primed Quiver")
    t.details.update(first=first, charged=spent, next=t.l("#performed").input_value())
    assert "Acquire and verify" not in t.l("#stage").inner_text()
    if kind == "partial":
        t.record(BOTH, "0.01")
        snapshot = t.export()
        t.details["total"] = snapshot["input"]["spent"]
        assert snapshot["history"][1]["before"]["text"] == COLD
        assert len(snapshot["history"]) == 2 and t.details["total"] == 20.02
        assert snapshot["plan"]["remaining"] == 79.98


def pending(t):
    t.compare()
    t.execute()
    t.draft()
    t.back(0)
    t.open("more-budget")
    t.l("#unit").select_option(EX)
    t.plan()
    t.execute("scratch")
    t.details.update(unit=t.l("#paid").locator("..").inner_text(), payment=t.l("#paid").input_value(),
                     item=t.l("#result-text").input_value(), action=t.l("#performed").input_value())
    if t.details["payment"] and t.details["item"]:
        t.submit("result")
        t.proceed()
        t.details["record"] = t.export()["history"][0]
    assert not t.details["payment"] and not t.details["item"], "Draft carried across strategy and currency change"


def tiny(t):
    t.compare()
    t.execute()
    before = t.export()
    t.draft(COLD, "0.00000000004")
    t.submit("result")
    expect(t.l("#error")).to_contain_text("8 decimal places")
    expect(t.l("#paid")).to_have_value("0.00000000004")
    assert t.export() == before
    t.record(COLD, "0.00000001")
    doc = t.export()
    t.details.update(history=doc["history"][0]["spent"], spent=doc["input"]["spent"])
    assert t.details["spent"] == t.details["history"] == .00000001
    assert doc["plan"]["remaining"] == 99.99999999
    expect(t.l(".budget")).to_contain_text("0.00000001 Div")


def stale_export(t):
    t.compare()
    t.execute()
    t.record()
    prior = t.export()
    t.back(0)
    t.open("more-budget")
    t.l("#budget").fill("21")
    t.click("[data-action=history]")
    expect(t.l("dialog .budget")).to_contain_text("21 Div")
    t.details["history"] = t.l("dialog .budget").inner_text()
    expect(t.l("dialog .budget")).to_contain_text("0.99 Div")
    expect(t.l("dialog")).to_contain_text("Historical plan · 100 Div budget")
    snap = t.export(modal=True)
    t.details.update(exported_budget=snap["input"]["budget"], exported_remaining=snap["remaining"])
    assert snap["plan"] is None and snap["input"] == dict(prior["input"], budget=21)
    assert snap["item"] == prior["item"] and snap["history"] == prior["history"]
    assert snap["input"]["spent"] == 20.01 and snap["remaining"] == .99
    assert snap["historicalPlan"] == {"input": prior["input"], "plan": prior["plan"]}
    assert prior["plan"]["budget"] == 100 and prior["plan"]["remaining"] == 79.99
    t.page.keyboard.press("Escape")
    t.plan()
    assert t.export()["plan"]["remaining"] == .99


def navigation(t):
    t.compare()
    before = t.export()
    t.click("[data-action=reset]")
    expect(t.l("dialog")).to_contain_text("stays under Saved crafts")
    t.page.keyboard.press("Escape")
    assert t.export() == before
    t.execute()
    t.record()
    t.click("[data-action=reset]")
    t.click("[data-action=confirm]")
    expect(t.l("#raw")).to_have_value("")
    expect(t.l("#saved [data-action=resume]")).to_have_count(1)
    t.click("[data-action=history]")
    expect(t.l("dialog")).to_contain_text("Record a result")
    t.page.keyboard.press("Escape")
    t.setup()
    t.page.goto(t.url + "/legacy")
    t.l("#lab").wait_for()
    t.page.go_back()
    t.l("h1").wait_for()
    t.details["back"] = t.l("h1").first.inner_text()
    assert t.l("#goal:visible").count() == 1 and t.l("#raw").count() == 1
    t.page.go_forward()
    t.l("#lab").wait_for()
    t.page.go_back()
    t.l("h1").wait_for()
    t.page.reload()
    expect(t.l("#raw")).to_have_value("")
    assert not t.l("#stage [data-action=execute]").count()


def warn(t):
    t.setup()
    t.constraints()
    t.open("more-risk")
    t.l("[name=risk]").check()
    t.plan()
    t.execute("modify")
    step = next(s for s in t.export()["plan"]["steps"] if s["strategy"] == "modify")
    t.details.update(currency=step["currency"], risks=step["risks"])
    expect(t.l(".item").first).to_contain_text("Demon Needle")
    expect(t.l("#stage")).to_contain_text("allowed removal")
    assert step["risks"] and any(line in step["risks"] for line in QUIVER.splitlines())
    for line in step["risks"]:
        expect(t.l("#stage .warning").filter(has_text=line).first).to_be_visible()
    if step["irreversible"]:
        expect(t.l("#step-info p.risk")).to_contain_text("irreversible")


def complete(t):
    t.compare()
    t.click("[data-action=track]")
    t.l("#performed").fill("Bought verified finished listing")
    t.record(BOTH, "100")
    snap = t.export()
    t.details.update(summary=snap["plan"]["summary"], remaining=snap["plan"]["remaining"])
    assert not snap["plan"]["steps"] and snap["plan"]["remaining"] == 0
    expect(t.l("#stage")).to_contain_text("Budget exhausted")
    assert snap["history"][0]["action"] == "Bought verified finished listing"
    assert any(row["id"] == "modify" and row["status"] == "Requirements met" for row in snap["plan"]["strategies"])


def extra():
    for fault in ("parse", "affix", "start", "step", "quote", "cost", "dps", "prepare", "render"):
        yield "malformed/" + fault, 1440, malformed, (fault,)
    for change in ("action", "strategy", "partial", "item", "manual", "denomination"):
        yield "pending/" + change, 1440, draft_context, (change,)
    yield "pending/manual-typing", 1440, manual_action_typing, ()
    for trigger in ("focus", "visibility", "open", "export"):
        yield "expire/" + trigger, 1440, freshness, (trigger,)
    for fn in (repeated, partial_dps):
        yield fn.__name__, 1440, fn, ()
    for fn in (expire, provenance, pending, tiny, stale_export, navigation, warn, complete):
        yield fn.__name__, 1440, fn, ()
    for kind in ("partial", "scratch"):
        yield "acquire/" + kind, 1440, commitment, (kind,)
    for fn in (malformed, mixed, combo, zoom, boot_retry):
        yield fn.__name__, 1440, fn, ()
    yield from visual_checks()


def irreversible(t):
    fixture = """Item Class: Quivers
Rarity: Rare
Silent Fang
Serrated Quiver
--------
Item Level: 64
--------
Attacks have 17% chance to Maim on Hit (implicit)
--------
+6 to Dexterity
12% increased Projectile Speed
Gain 5 Mana per enemy killed"""
    t.l("#raw").fill(fixture)
    t.submit("start")
    t.l("[data-protect=ManaGainedFromEnemyDeath2]").uncheck()
    t.find("Suffix", "attack speed")
    t.click("[data-action=add][data-id=IncreasedAttackSpeed2]")
    t.open("more-risk")
    t.click("[data-action=none]")
    t.l('[name=allowed][value="Crimson Iron"]').check()
    t.plan()
    t.execute("modify")
    expect(t.l(".item").first).to_contain_text("Silent Fang")
    expect(t.l("#step-info p.risk")).to_contain_text("irreversible")
    expect(t.l("#stage .warning").filter(has_text="Gain 5 Mana")).to_be_visible()
    t.details["warning"] = t.l("#stage").inner_text()[:650]


def axe(t, view):
    if not AXE:
        return
    audit = t.page.evaluate("""async () => {
        let x = await axe.run(document, {runOnly: {type:'tag', values:
            ['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa','best-practice']}});
        return {passRules:x.passes.length, incomplete:x.incomplete.map(n=>n.id),
          contrast:x.passes.find(v=>v.id==='color-contrast')?.nodes.length || 0,
          violations:x.violations.map(v=>({id:v.id,impact:v.impact, count:v.nodes.length,
          samples:v.nodes.slice(0,3).map(n=>[n.target,n.failureSummary])}))};
    }""")
    SCANS.append(dict(view=view, width=t.width, **audit))


def inspect(t, view, selector, scan=True):
    p = t.page
    p.evaluate("document.fonts.ready")
    p.evaluate("new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(true))))")
    control = t.l(selector).first
    control.scroll_into_view_if_needed()
    bounds = control.bounding_box()
    assert bounds and bounds["width"] > 0
    overflow = p.evaluate("""() => [innerWidth,document.documentElement.scrollWidth,
      ...Array.from(document.querySelectorAll('dialog[open], .rates, .choices, #results, .pool'))
        .filter(e=>e.clientWidth && e.scrollWidth>e.clientWidth+1).map(e=>[e.className,e.scrollWidth,e.clientWidth])]""")
    t.details[view] = overflow
    if overflow[0] != t.width or overflow[1] > t.width or len(overflow) > 2 or (
            bounds["x"] < -1 or bounds["x"] + bounds["width"] > t.width + 1):
        t.details.setdefault("overflow", []).append([view, bounds])
    if scan and t.width in (390, 1440):
        axe(t, view)


def layout(t):
    p = t.page
    if AXE and t.width in (390, 1440):
        p.add_init_script(path=AXE)
        t.boot()
    assert p.evaluate("matchMedia('(prefers-reduced-motion: reduce)').matches")
    assert p.evaluate("document.getAnimations().length") == 0
    if t.width == 720:
        assert p.evaluate("devicePixelRatio === 2 && innerHeight === 480")
    inspect(t, "start", "#start [type=submit]")
    t.l("#raw").fill("Unrecognized ❄")
    t.submit("start")
    expect(t.l("#error")).to_contain_text("base")
    assert t.l("#error").get_attribute("role") == "alert"
    inspect(t, "invalid", "#error")
    t.l("#raw").fill(QUIVER.replace("Demon Needle", "Snow" * 40) + "\n<img src=x onerror=alert(1)>" + "X" * 300)
    t.submit("start")
    expect(t.l(".item").first).to_contain_text("Modification blocked")
    assert not t.l(".item img[src=x]").count()
    inspect(t, "long unsafe paste", "[data-action=edit]")
    t.open("change")
    t.l("#raw").fill(QUIVER)
    t.submit("start")
    expect(t.l("[data-protect]:checked")).to_have_count(6)
    t.find("Suffix", "zzz")
    expect(t.l("#found")).to_contain_text("No matching")
    t.l("#search").fill("attack speed")
    t.click("[data-action=add][data-id=IncreasedAttackSpeed4]")
    t.edit_goal(0)
    t.l("[data-roll]").fill("15")
    t.l("[data-goal]").select_option("preferred")
    t.click("[type=submit][form=options]")
    expect(t.l("#error")).to_contain_text("required")
    t.click("[data-action=preset]")
    expect(t.l("#error")).to_be_empty()
    assert t.l('[data-goal]').evaluate_all("rows => rows.filter(e=>e.value==='required').length") == 5
    t.l(f"[data-protect={MANA}]").uncheck()
    expect(t.l(".item").first).to_contain_text("Demon Needle")
    expect(t.l("[data-goal]")).to_have_count(6)
    t.edit_goal(0)
    inspect(t, "goal", "[type=submit][form=options]")
    if t.width == 768:
        t.shot("goals", "Demon Needle · level 82 · mana expendable")
    t.constraints()
    t.open("more-risk")
    inspect(t, "constraints", "[type=submit][form=options]")
    t.click("[data-action=prices]")
    expect(t.l("#rates")).to_contain_text("100 Ex")
    inspect(t, "rates", "#rates [type=submit]")
    if t.width <= 400:
        assert t.l(".rates label").evaluate_all("""labels => labels.length > 0 &&
          labels.every(el => el.clientWidth >= el.parentElement.clientWidth * .9)""")
    if t.width == 320:
        t.shot("rates", "Price dialog · Divine = 100 Ex", False)
    p.keyboard.press("Escape")
    t.plan()
    doc = t.export()
    assert doc["input"]["text"] == QUIVER and len(doc["input"]["goals"]) == 6
    assert doc["plan"]["remaining"] == 100 and EX in doc["plan"]["quotes"]
    assert not any("Crimson Iron" in step["materials"] for step in doc["plan"]["steps"])
    expect(t.l(".strategy").filter(has_text="Finish a partial")).to_contain_text("20.01 Div")
    inspect(t, "compare", "[data-id=partial]")
    if t.width == 1440:
        t.shot("compare", "Demon Needle · compare keeping, buying or crafting")
    t.execute()
    expect(t.l("#stage")).to_contain_text("This step costs 0.01 Div")
    t.click(".sources summary")
    inspect(t, "execute", "#result [type=submit]")
    if t.width == 390:
        t.shot("execute", "Frost Nock · partial · Exalted Orb")
    t.draft()
    t.submit("result")
    t.l(".decide").wait_for()
    inspect(t, "outcome", "[data-action=undo]")
    t.click("[data-action=brick]")
    inspect(t, "bricked", "[data-action=restart]")
    t.click("[data-action=unbrick]")
    t.proceed()
    expect(t.l(".budget")).to_contain_text("79.99 Div")
    t.click("[data-action=history]")
    t.click("dialog summary")
    expect(t.l("dialog")).to_contain_text("Frost Nock")
    inspect(t, "history", "dialog [data-action=export]")
    if t.width == 768:
        t.shot("history", "Frost Nock · 20.01 Div paid", False)
    assert t.export(modal=True)["history"][0]["after"]["text"] == COLD
    p.keyboard.press("Escape")
    t.click("[data-action=reset]")
    t.click("[data-action=confirm]")
    t.click("[data-key=bow]")
    expect(t.l(".item").first).to_contain_text("367.08 physical")
    expect(t.l(".item").first).to_contain_text("Winter Flight")
    assert t.l("[data-goal]").count() == 6
    inspect(t, "bow", "[type=submit][form=options]")
    t.money()
    t.plan()
    expect(t.l("#stage")).to_contain_text("Weapon DPS uses displayed properties")
    expect(t.l("#stage")).to_contain_text("character damage require a separate build calculation")
    assert t.export()["plan"]["remaining"] == 100
    inspect(t, "bow comparison", "[data-id=modify]")
    if t.width == 390:
        t.shot("bow", "Physical bow · Winter Flight · 100 Div")
    p.goto(t.url + "/legacy")
    t.l("#class").select_option("quiver")
    t.l("#lab-base").select_option("Primed Quiver")
    t.l("#targets-lab select").first.select_option("ProjectileSpeed5")
    t.l('[name="White Base"]').fill("1")
    t.l('[name="Orb of Transmutation"]').fill("0.1")
    t.l("#budget").fill("100")
    t.l("#consent").check()
    t.submit("lab")
    expect(t.l("#answer")).to_contain_text("90th percentile")
    inspect(t, "lab", "#lab [type=submit]")
    assert not t.details.get("overflow"), t.details.get("overflow")


def keyboard(t):
    p = t.page
    press = p.keyboard.press
    t.details["stops"] = 0
    t.details["focus_issues"] = []

    def tab(target, key=None):
        for _ in range(150):
            if p.evaluate("sel=>document.activeElement.matches(sel)", target):
                if key:
                    press(key)
                return
            press("Tab")
            t.details["stops"] += 1
            failing = p.evaluate("""() => {
                let e=document.activeElement, s=getComputedStyle(e);
                if (e===document.body) return null;
                if (!e.matches(':focus-visible') || s.outlineStyle==='none' || parseFloat(s.outlineWidth)<1)
                  return e.outerHTML.slice(0,100);
            }""")
            if failing:
                t.details["focus_issues"].append(failing)
        raise AssertionError("Tab did not reach " + target)

    tab("[data-key=quiver]", "Enter")
    t.l("#targets").wait_for()
    tab('.slot:has([data-goal="5"]) .slot-head', "Enter")
    tab('[data-goal="5"]', "ArrowUp")
    expect(t.l('[data-goal="5"]')).to_have_value("preferred")
    tab("#more-budget summary", "Enter")
    tab("#budget")
    p.keyboard.insert_text("100")
    tab("#unit", "ArrowUp")
    expect(t.l("#unit")).to_have_value(DIV)
    tab("#options [data-action=prices]", "Space")
    expect(t.l("dialog")).to_be_visible()
    tab('#rates [name="Divine Orb"]')
    assert "Currency prices" in t.l("dialog").aria_snapshot()
    press("Escape")
    expect(t.l("#options [data-action=prices]")).to_be_focused()
    tab("#more-prices summary", "Enter")
    tab("[data-action=partial]", "Enter")
    tab("[type=submit][form=options]", "Enter")
    t.l("#step-info").wait_for()
    tab("[data-to='3']", "Enter")
    t.l(".strategy").first.wait_for()
    tab("[data-id=partial]", "Enter")
    tab("#result-text")
    p.keyboard.insert_text(COLD)
    tab("#paid")
    p.keyboard.insert_text("20.01")
    tab("#result [type=submit]", "Enter")
    t.l(".decide").wait_for()
    tab("[data-action=continue]", "Enter")
    expect(t.l(".budget")).to_contain_text("79.99 Div")
    with p.expect_download() as event:
        tab("#stage [data-action=export]", "Enter")
    data = json.loads(event.value.path().read_text(encoding="utf8"))
    assert len(data["history"]) == 1
    tab("#tools [data-action=history]", "Space")
    tab("dialog summary", "Enter")
    expect(t.l("dialog pre").first).to_be_visible()
    press("Escape")
    expect(t.l("[data-action=history]")).to_be_focused()
    assert not t.details["focus_issues"]


def contrast(t):
    def luminance(rgb):
        normalized = [n / 255 for n in rgb]
        return sum(co * (x / 12.92 if x <= .04045 else ((x+.055)/1.055)**2.4)
                   for x, co in zip(normalized, (.2126, .7152, .0722)))

    def ratio(x, y):
        a, b = sorted([luminance(x), luminance(y)])
        return round((b+.05)/(a+.05), 3)

    colors = t.l("#raw").evaluate("""e=> {
        let panel=e.closest('.panel'), s=getComputedStyle(e);
        return [s.borderTopColor,s.backgroundColor,getComputedStyle(panel).backgroundColor,s.color]
          .map(rgb=>rgb.match(/[0-9]+/g).map(Number));
    }""")
    border, field, panel, fg = colors
    t.details.update(colors=colors, border_panel=ratio(border, panel), field_panel=ratio(field, panel),
                     text_field=ratio(fg, field), border_field=ratio(border, field))
    t.l("#raw").focus()
    assert t.l("#raw").evaluate("e=>parseFloat(getComputedStyle(e).outlineWidth)>=3")
    t.shot("field-focus", "Shared field boundary and focus")
    t.page.emulate_media(forced_colors="active")
    assert t.page.evaluate("matchMedia('(forced-colors: active)').matches")
    t.compare()
    t.execute()
    inspect(t, "high contrast", "#result [type=submit]", scan=False)
    t.l("#paid").focus()
    t.shot("forced", "Forced colors · payment focus")
    t.record()
    t.back(0)
    t.open("more-budget")
    t.page.emulate_media(forced_colors="none")
    assert t.l("#unit").is_disabled()
    assert t.l("#unit").evaluate("e=>getComputedStyle(e).borderStyle==='dashed'")
    t.l("#budget").focus()
    t.shot("locked", "Budget focus · locked currency after a payment")
    assert not t.details.get("overflow")
    assert min(t.details["border_field"], t.details["border_panel"]) >= 3, "Field boundary contrast below 3:1"


def visual_checks():
    for width in (1440, 768, 390, 320, 720):
        yield "layout/" + str(width), width, layout, ()
    yield "keyboard", 1440, keyboard, ()
    yield "irreversible", 390, irreversible, ()
    yield "contrast", 1440, contrast, ()
    if AXE:
        yield "axe", 1440, verify_axe, ()


def verify_axe(t):
    t.details["scans"] = len(SCANS)
    assert len(SCANS) == 28 and not any(scan["violations"] for scan in SCANS)


def canonical(doc):
    return {key: doc[key] for key in ("input", "item", "plan", "history", "remaining", "historicalPlan")}


def malformed(t, fault="unexpected"):
    t.compare()
    t.execute()
    t.draft()
    before = t.export()
    def inject(route):
        response = route.fetch()
        assert response.status == 200
        obj = response.json()
        if fault in ("unexpected", "parse"):
            obj = {"unexpected": 1}
        elif fault == "affix":
            obj["matched"][0]["mod_id"] = None
        elif fault == "start":
            obj["starts"]["scratch"]["item_level"] = "82"
        elif fault == "step":
            obj["steps"][0]["materials"] = ["unquoted"]
        elif fault == "quote":
            obj["quotes"][EX]["retrieved_at"] = None
        elif fault == "cost":
            obj["steps"][0]["cost"] = 1
        elif fault == "dps":
            obj["dps_status"] = "complete"
        route.fulfill(status=200, json=obj)

    if fault in ("prepare", "render"):
        # One-shot fault before the swap and after inserting the candidate.
        t.page.evaluate("""phase => {
          const stage = document.querySelector('#stage');
          const method = phase === 'prepare' ? 'cloneNode' : 'replaceChildren';
          const original = stage[method];
          stage[method] = function(...args) {
            delete stage[method];
            original.apply(this,args);
            throw new Error('Injected ' + phase);
          };
        }""", fault)
    else:
        endpoint = "parse-item" if fault in ("parse", "affix") else "plan"
        t.page.route("**/api/" + endpoint, inject, times=1)
    with t.page.expect_response("**/api/parse-item") as response:
        t.submit("result")
    assert response.value.status == 200
    if fault not in ("parse", "affix"):
        t.l(".decide").wait_for()
        t.click("[data-action=continue]")
    expect(t.l("#error")).not_to_be_empty()
    after = t.export()
    if fault == "unexpected":
        t.shot("malformed", "Frost Nock · simulated malformed response · before retry")
    t.details.update(alert=t.l("#error").inner_text(), records_after=len(after["history"]),
                     spent_after=after["input"]["spent"], plan_keys=list(after["plan"]))
    expect(t.l("#paid")).to_have_value("20.01")
    expect(t.l("#result-text")).to_have_value(COLD)
    if fault in ("parse", "affix"):
        assert not t.l(".decide").count()
        t.submit("result")
    t.proceed()
    retry = t.export()
    t.details.update(records_retry=len(retry["history"]), spent_retry=retry["input"]["spent"])
    assert canonical(before) == canonical(after) and retry["input"]["spent"] == 20.01 and len(retry["history"]) == 1, (
        "HTTP 200 wrong-shape response committed state before rendering failed")


def mixed(t):
    t.setup()
    t.constraints()
    t.click("[data-action=prices]")
    t.l('#rates [name="Orb of Transmutation"]').fill("5")
    t.submit("rates")
    t.plan()
    quotes = t.export()["plan"]["quotes"]
    assert quotes[EX]["provenance"] == "derived" and quotes["Orb of Transmutation"]["provenance"] == "manual"
    cards = {kind: t.l(f'[data-strategy="{kind}"]').inner_text().lower() for kind in ("partial", "scratch")}
    t.details.update(footer=t.l("#sources").inner_text(), cards=cards)
    assert "20.01 div" in cards["partial"] and "derived" in cards["partial"] and "manual" not in cards["partial"]
    assert "10.05 div" in cards["scratch"] and "transmutation via manual" in cards["scratch"]
    for card in cards.values():
        assert "user-entered ask" in card and "divine orb via poe.ninja" in card and "15 min" in card
    t.age = 901
    t.page.clock.fast_forward(901000)
    expect(t.l('[data-strategy="scratch"]')).to_contain_text("Quote expired")
    assert t.export()["plan"]["quotes"]["Orb of Transmutation"]["value"] is None


def manual_action_typing(t):
    t.compare()
    t.click("[data-action=track]")
    expect(t.l("#performed")).to_have_value("")
    t.draft()
    # fill() emits one input event and missed the ordinary typing regression.
    t.l("#performed").press_sequentially("Bought partial quiver")
    expect(t.l("#result-text")).to_have_value(COLD)
    expect(t.l("#paid")).to_have_value("20.01")
    t.submit("result")
    t.proceed()
    snapshot = t.export()
    assert len(snapshot["history"]) == 1
    assert snapshot["history"][0]["action"] == "Bought partial quiver"
    assert snapshot["history"][0]["spent"] == snapshot["input"]["spent"] == 20.01
    assert snapshot["input"]["text"] == COLD and snapshot["remaining"] == 79.99
    t.details.update(action=snapshot["history"][0]["action"], spent=snapshot["input"]["spent"])


def draft_context(t, change):
    t.compare()
    t.execute()
    t.draft()
    if change == "action":
        t.l("#action").select_option(index=1)
    elif change in ("strategy", "manual"):
        t.back(3)
        if change == "strategy":
            t.execute("scratch")
        else:
            t.click("[data-action=track]")
            expect(t.l("#paid")).to_have_value("")
            expect(t.l("#result-text")).to_have_value("")
            t.l("#performed").fill("Bought listing")
            t.draft()
            t.l("#performed").fill("Another action")
    else:
        if change == "item":
            t.back(0)
            t.open("change")
            t.l("#raw").fill(QUIVER.replace("Demon Needle", "New Needle"))
            t.submit("start")
            expect(t.l(".item").first).to_contain_text("New Needle")
        else:
            t.back(0)
            t.open("more-budget", "more-prices")
            if change == "partial":
                t.l("#partial").fill(PARTIAL.replace("Frost Nock", "New Nock"))
            else:
                t.l("#unit").select_option(EX)
        t.plan()
        t.click("[data-action=execute][data-id=partial]")
    expect(t.l("#paid")).to_have_value("")
    expect(t.l("#result-text")).to_have_value("")
    assert not t.export()["history"]


def freshness(t, trigger):
    t.setup()
    t.constraints()
    manual = trigger == "export"
    if manual:
        t.click("[data-action=prices]")
        t.l('#rates [name="Orb of Transmutation"]').fill("5")
        t.l('#rates [name="Divine Orb"]').fill("100")
        t.submit("rates")
    t.plan()
    if trigger != "open":
        t.execute()
        t.draft()
    t.age = 901
    # Jump wall time without firing interval callbacks.
    t.page.clock.set_fixed_time(STAMP.timestamp() + 901)
    if trigger == "open":
        t.execute()
    elif trigger == "focus":
        t.page.evaluate("window.dispatchEvent(new Event('focus'))")
    elif trigger == "visibility":
        t.page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    expect(t.l("#step-info")).to_contain_text("This step costs " + ("0.01 Div" if manual else "Unknown"))
    snap = t.export()
    quotes = snap["plan"]["quotes"]
    assert quotes[EX]["value"] == (.01 if manual else None) and quotes[DIV]["value"] == 1
    assert quotes["Orb of Transmutation"]["value"] == (.05 if manual else None)
    assert quotes["Chaos Orb"]["value"] is None
    assert snap["historicalPlan"]["plan"]["quotes"]["Chaos Orb"]["value"] == .02
    if trigger != "open":
        expect(t.l("#paid")).to_have_value("20.01")
        expect(t.l("#result-text")).to_have_value(COLD)
    t.record()
    assert t.export()["history"][0]["spent"] == 20.01


def repeated(t):
    t.compare()
    for _ in range(2):
        t.click("[data-action=track]")
        t.l("#performed").fill("Paid for identical result")
        t.record(COLD, "0.1")
    doc = t.export()
    assert [r["spent"] for r in doc["history"]] == [.1, .1]
    assert doc["input"]["spent"] == .2 and doc["remaining"] == 99.8


def partial_dps(t):
    from examples import BOW
    text = "\n".join(line for line in BOW.splitlines() if not line.startswith("Physical Damage:"))
    t.l("#raw").fill(text)
    t.submit("start")
    expect(t.l(".item").first).to_contain_text("Weapon DPS · Partial")
    expect(t.l(".item").first).to_contain_text("Total unavailable")
    t.click("[data-action=preset]")
    t.plan()
    expect(t.l(".item").first).to_contain_text("Total unavailable")
    doc = t.export()
    for obj in (doc["item"], doc["plan"]):
        assert obj["dps_status"] == "partial" and obj["dps"]["total"] is None
        assert obj["dps"]["elemental"] == 77.28


def combo(t):
    t.compare()
    t.execute()
    t.l("#action").select_option(label="Omen of Sinistral Exaltation + Exalted Orb · Unknown")
    t.click(".sources summary")
    expect(t.l("#stage")).to_contain_text("This step costs Unknown")
    expect(t.l("#stage")).to_contain_text("Unpriced. Confirm")
    expect(t.l("#stage")).to_contain_text("Omen of Sinistral Exaltation · Unknown")
    expect(t.l("#stage")).to_contain_text("Exalted Orb · 0.01 Div")
    t.details["conditional"] = t.l("#performed").input_value()


def zoom(t):
    t.compare()
    t.execute()
    cdp = t.page.context.new_cdp_session(t.page)
    try:
        cdp.send("Emulation.setPageScaleFactor", {"pageScaleFactor": 2})
        t.details["zoom"] = t.page.evaluate("visualViewport.scale")
        assert t.details["zoom"] == 2
        t.draft()
        button = t.l("#result button[type=submit]")
        button.press("Enter")
        t.l("[data-action=continue]").press("Enter")
        expect(t.l(".budget")).to_contain_text("79.99 Div")
    finally:
        cdp.detach()


def boot_retry(t):
    t.page.route("**/api/workspace", lambda r: r.abort("connectionreset"), times=1)
    t.page.reload()
    expect(t.l("#error")).to_contain_text("connection")
    t.click("[data-action=retry]")
    t.l("#raw").wait_for()
    t.click("[data-action=history]")
    expect(t.l("dialog")).to_contain_text("Record a result")


if __name__ == "__main__":
    raise SystemExit(run())
