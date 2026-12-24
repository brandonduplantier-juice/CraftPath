"""Exercise the real public WSGI entry on a temporary loopback port."""
import json
import os
from pathlib import Path
import threading

from playwright.sync_api import sync_playwright, expect
from werkzeug.serving import make_server, WSGIRequestHandler
from examples import QUIVER, PARTIAL
from wsgi import app


class Quiet(WSGIRequestHandler):
    def log(self, *args, **kwargs):
        pass


def check(browser, origin, width):
    mobile = width < 600
    page = browser.new_page(viewport={"width": width, "height": 844 if mobile else 960},
                            is_mobile=mobile, has_touch=mobile, reduced_motion="reduce")
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on("console", lambda msg: errors.append(msg.text) if "Content Security Policy" in msg.text else None)
    page.set_default_timeout(6500)
    loc = page.locator

    def screen(view):
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (view, width)
        if width in (1440, 390) and os.getenv("CRAFTPATH_SHOTS"):
            out = Path(os.environ["CRAFTPATH_SHOTS"])
            out.mkdir(exist_ok=True, parents=True)
            page.screenshot(path=out / f"{view}-{width}.png", full_page=True)

    def submit(form):
        loc(f"#{form} button[type=submit]").click()

    page.goto(origin)
    loc("#raw").wait_for()
    screen("item")
    page.keyboard.press("Tab")
    assert page.evaluate("document.activeElement !== document.body")
    loc("#raw").fill("Not an item")
    submit("start")
    expect(loc("#error")).to_contain_text("base")
    loc("#raw").fill(QUIVER + "\n<img src=x onerror=alert(1)>")
    submit("start")
    expect(loc(".item")).to_contain_text("Modification blocked")
    assert loc(".item img[src=x]").count() == 0
    page.get_by_role("button", name="Edit item").click()
    loc("#raw").fill(QUIVER)
    submit("start")
    expect(loc(".item")).to_contain_text("Demon Needle")
    assert loc("[data-protect]:checked").count() == 6
    loc("#search").fill("attack speed")
    loc("[data-action=add][data-id=IncreasedAttackSpeed4]").press("Enter")
    expect(loc("#targets")).to_contain_text("14-16")
    loc("[data-action=preset]").click()
    loc("[data-protect=ManaGainedFromEnemyDeath6]").uncheck()
    screen("goals")
    submit("goal")
    loc("#budget").fill("100")
    loc("#finished_price").fill("120")
    loc("[data-action=partial]").click()
    loc("#partial_price").fill("20")
    loc("[data-action=prices]").first.click()
    loc('#rates [name="Divine Orb"]').fill("150")
    # A cheap price must not make the ilvl-64 currency legal on Demon Needle.
    loc('#rates [name="Crimson Iron"]').fill("30")
    submit("rates")
    submit("options")
    expect(loc(".strategy")).to_have_count(6)
    expect(loc("#stage")).to_contain_text("Over budget")
    expect(loc("#stage")).to_contain_text("No seventh")
    screen("comparison")
    loc("[data-action=execute][data-id=modify]").click()
    options = loc("#action option").all_inner_texts()
    assert options and all(o.startswith(("Sanguine Iron", "Sovereign Iron")) for o in options), options
    expect(loc("#step-info")).to_contain_text("Read its tooltip before using it")
    page.get_by_role("button", name="Plan", exact=True).last.click()
    expect(loc("#stage")).to_contain_text("Crimson Iron supports item level 64 or below")
    loc("[data-action=execute][data-id=partial]").click()
    expect(loc("#performed")).to_have_value("Exalted Orb")
    expect(loc("#stage")).to_contain_text("Frost Nock")
    assert loc("#action option").filter(has_text="Crimson Iron").count() == 0
    screen("execute")
    loc("#result-text").fill(PARTIAL + "\nAdds 15 to 22 Cold Damage to Attacks")
    # Synthetic ask + actual Exalted spend in the scenario's manually set unit.
    loc("#paid").fill("20.00666667")
    submit("result")
    expect(loc(".budget")).to_contain_text("79.99333333 Div")
    expect(loc("#stage")).to_contain_text("Frost Nock")
    expect(loc("#stage")).not_to_contain_text("Required goals met")
    loc("[data-action=history]").first.click()
    expect(loc("dialog")).to_contain_text("Exalted Orb")
    with page.expect_download() as event:
        loc("dialog [data-action=export]").click()
    exported = json.loads(event.value.path().read_text(encoding="utf8"))
    assert len(exported["history"]) == 1
    assert exported["plan"]["remaining"] == 79.99333333
    assert exported["history"][0]["spent"] == exported["plan"]["spent"] == 20.00666667
    assert exported["history"][0]["action"] == "Exalted Orb"
    assert len(exported["input"]["goals"]) == 6
    page.keyboard.press("Escape")
    page.reload()
    loc("[data-key=bow]").click()
    expect(loc(".item")).to_contain_text("367.08")
    screen("bow")
    submit("goal")
    loc("#unit").select_option("Chaos Orb")
    submit("options")
    expect(loc("#stage")).to_contain_text("Weapon DPS")
    loc("[data-action=execute][data-id=modify]").click()
    expect(loc("#result")).to_be_visible()
    page.reload()
    loc("[data-mode=build]").click()
    loc("#base").fill("Primed Quiver")
    loc("#level").fill("82")
    submit("start")
    loc("[data-action=preset]").click()
    submit("goal")
    submit("options")
    loc("[data-action=execute][data-id=scratch]").click()
    expect(loc("#stage")).to_contain_text("Orb of Transmutation")
    page.goto(origin + "/legacy")
    loc("#class").select_option("quiver")
    loc("#lab-base").select_option("Primed Quiver")
    loc("#targets-lab select").first.select_option("ProjectileSpeed5")
    loc('[name="White Base"]').fill("1")
    loc('[name="Orb of Transmutation"]').fill("0.1")
    loc("#budget").fill("100")
    loc("#consent").check()
    submit("lab")
    expect(loc("#answer")).to_contain_text("105.7 Ex")
    expect(loc("#answer")).to_contain_text("90th percentile")
    screen("lab")
    assert not errors, errors
    print(f"PASS {width}px - import, keyboard, pricing, plans, replan, history, export, bow, scratch, lab")
    page.close()


if __name__ == "__main__":
    server = make_server("127.0.0.1", 0, app, threaded=True, request_handler=Quiet)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel=os.getenv("CRAFTPATH_BROWSER") or None, headless=True)
            for width in (1440, 390, 768):
                check(browser, f"http://127.0.0.1:{server.server_port}", width)
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
