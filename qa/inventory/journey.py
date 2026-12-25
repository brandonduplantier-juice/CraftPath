"""One real public-WSGI, DOM-driven creation through exported history per pool."""
import json
import os
import threading

from playwright.sync_api import sync_playwright, expect
from werkzeug.serving import make_server, WSGIRequestHandler
from browser_acceptance import fixed_market
from wsgi import app

from .cases import ACTIONS, EXPECTED, SPENDS, fixture, goals


class Quiet(WSGIRequestHandler):
    def log(self, *args, **kwargs):
        pass


def screen(page, out, stamp, stem):
    # Add a caption only after the assertions. No app values or controls are changed.
    page.evaluate("""stamp => {
        let caption = document.createElement('p');
        caption.style.cssText = 'background:#192831;color:white;padding:14px;margin:0;text-align:center';
        caption.textContent = stamp;
        document.body.prepend(caption);
    }""", stamp)
    page.screenshot(path=out / (stem + ".png"), full_page=True)


def start_base(loc, name):
    """Pick an exact base. The item level comes first because picking starts at once."""
    loc("#level").fill("82")
    loc("#base").fill(name)
    loc("#base").press("Enter")
    expect(loc(".item").first).to_contain_text(name)


def add_goal(loc, side, row):
    """Open an empty slot on one side, search for the stat and take the exact tier."""
    loc(f".slot.{side} .slot-head").filter(has_text="Any stat is fine").first.click()
    loc("#search").fill(row[3])
    loc(f'[data-action=add][data-id="{row[1]}"]').press("Enter")
    expect(loc("#targets")).to_contain_text(row[3])


def exercise(page, origin, token, trace):
    name, rows, starts = fixture(token)
    loc = page.locator

    def submit(form):
        loc(f"#{form} button[type=submit]").click()

    def start():
        loc("[type=submit][form=options]").click()

    page.goto(origin)
    if EXPECTED["pools"][token]["status"] == "unconfirmed":
        loc("#raw").fill(f"Rarity: Normal\n{name}\nItem Level: 82")
        submit("start")
        expect(loc(".item").first).to_contain_text("not confirmed available")
        expect(loc(".item").first).to_contain_text("Modification blocked")
        add_goal(loc, *rows[0])
        start()
        expect(loc("#error")).to_contain_text("unconfirmed")
        expect(loc("[data-action=execute]")).to_have_count(0)
        trace.append("withheld")
        return
    start_base(loc, name)
    expect(loc(".item").first).to_contain_text("Normal")
    for side, row in rows:
        add_goal(loc, side, row)
    trace.append("goals")
    for section in ("budget", "prices", "risk"):
        loc(f"#more-{section} > summary").click()
    loc("#unit").select_option("Exalted Orb")
    loc("#base_price").fill("2")
    loc("#budget").fill("100")
    loc("[data-action=none]").click()
    for action in ACTIONS:
        loc(f'[name=allowed][value="{action}"]').click()
    loc("#options [data-action=prices]").click()
    for action in ACTIONS[:2]:
        loc(f'#rates [name="{action}"]').fill("1")
    submit("rates")
    start()
    strategies = ["scratch", "modify", "modify"]
    for i, action in enumerate(ACTIONS):
        loc("[data-to='3']").click()
        loc(f'[data-action=execute][data-id={strategies[i]}]').click()
        expect(loc("#performed")).to_have_value(action)
        expect(loc("#stage")).to_contain_text("This step costs 1 Ex")
        expect(loc("#step-info")).not_to_contain_text("Experimental chance")
        expect(loc("#step-info .wrong")).to_contain_text("miss")
        loc("#result-text").fill(starts[i + 1]["text"])
        loc("#paid").fill(str(SPENDS[i]))
        submit("result")
        loc("[data-action=continue]").click()
        expect(loc("#outcome .item")).to_have_count(0)
        expect(loc(".budget")).to_contain_text(f"{100 - sum(SPENDS[:i+1])} Ex")
        expect(loc(".item").first).to_contain_text(name)
        expect(loc(".item").first).to_contain_text("Magic" if i == 0 else "Rare")
        expect(loc(".item").first.locator(".affix:not(.empty)")).to_have_count(i + 1)
        trace.append(action)
    expect(loc("#stage")).to_contain_text("Required goals met")
    loc("[data-action=history]").first.click()
    expect(loc("dialog")).to_contain_text("Exalted Orb")
    with page.expect_download() as event:
        loc("dialog [data-action=export]").click()
    export = json.loads(event.value.path().read_text(encoding="utf8"))
    assert export["revision"] == EXPECTED["revision"][:7]
    assert export["plan"]["spent"] == 5 and export["plan"]["remaining"] == 95
    assert export["input"]["goals"] == goals(rows)
    assert set(export["input"]["protected"]) == {row[1] for _, row in rows}
    assert export["input"]["text"] == starts[-1]["text"]
    assert export["probabilityModel"] == "eligibility_only"
    assert len(export["history"]) == 3
    for i, event in enumerate(export["history"]):
        assert (event["strategy"], event["action"], event["spent"]) == (strategies[i], ACTIONS[i], SPENDS[i])
        assert event["unit"] == "Exalted Orb" and event["goals"] == goals(rows)
        assert event["before"] == starts[i] and event["after"] == starts[i + 1]
        assert set(event["protected"]) == {row[1] for _, row in rows[:i]}
    page.keyboard.press("Escape")
    trace.append("export")


def browser_cases(tokens, out, revision):
    server = make_server("127.0.0.1", 0, app, threaded=True, request_handler=Quiet)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with fixed_market(), sync_playwright() as pw:
            browser = pw.chromium.launch(channel=os.getenv("CRAFTPATH_BROWSER") or None, headless=True)
            shots = set()
            for token in tokens:
                trace, errors = [], []
                page = browser.new_page(viewport={"width": 1440, "height": 960}, reduced_motion="reduce")
                page.set_default_timeout(5500)
                page.on("pageerror", lambda exc: errors.append(str(exc)))
                caption = f"{token} | 1440 × 960 | {revision[:12]} | simulated outcomes and synthetic prices"
                status, detail = "pass", ""
                try:
                    exercise(page, f"http://127.0.0.1:{server.server_port}", token, trace)
                    assert not errors, errors
                    if token in ("crossbow_cannon", "bow"):
                        screen(page, out, "Replanned and exported | " + caption, token)
                except Exception as exc:
                    status = "fail"
                    detail = (type(exc).__name__ + " " + str(exc).split("Call log:")[0])[:400].strip()
                    if (len(shots) < 4 and tuple(trace) not in shots):
                        shots.add(tuple(trace))
                        screen(page, out, "Failed at " + str(len(trace)) + " | " + caption, "failure-" + token)
                finally:
                    page.close()
                yield dict(token=token, version=browser.version, status=status, completed=trace, detail=detail)
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)
