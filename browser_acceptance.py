"""Exercise the real public WSGI entry on a temporary loopback port."""
import json
import os
from pathlib import Path
import threading
from unittest.mock import patch

from playwright.sync_api import sync_playwright, expect
from werkzeug.serving import make_server, WSGIRequestHandler
from examples import QUIVER, PARTIAL
import prices
from wsgi import app


class Quiet(WSGIRequestHandler):
    def log(self, *args, **kwargs):
        pass


def fixed_market():
    """The page loads prices by itself, so live rates would change which step is suggested."""
    feed = {"core": {"primary": "exalted", "rates": {}, "items": [
                {"id": "exalted", "name": "Exalted Orb"}, {"id": "divine", "name": "Divine Orb"},
                {"id": "chaos", "name": "Chaos Orb"}, {"id": "trans", "name": "Orb of Transmutation"}]},
            "lines": [{"id": "divine", "primaryValue": 100}, {"id": "chaos", "primaryValue": 2},
                      {"id": "trans", "primaryValue": .5}]}
    return patch.object(prices, "market", prices.Market(fetch=lambda *_: feed))


def routes(page, submit, screen):
    """Step back after one recorded result, try another route, then reload and continue."""
    loc = page.locator
    first, second = PARTIAL + "\nAdds 15 to 22 Cold Damage to Attacks", PARTIAL + "\nAdds 20 to 31 Fire Damage to Attacks"
    expect(loc(".step-bar")).to_contain_text("After step 1 · Exalted Orb")
    loc("[data-action=back]").click()
    expect(loc(".step-bar")).to_contain_text("Starting item")
    expect(loc("#stage .budget")).to_contain_text("Spent 0 Div")
    loc("[data-to='3']").click()
    expect(loc("#stage")).to_contain_text("Over budget")
    loc("[data-action=forward]").click()
    expect(loc("#stage .budget")).to_contain_text("79.99333333 Div")
    loc("[data-action=back]").click()
    expect(loc(".step-bar")).to_contain_text("Starting item")
    loc("[data-to='3']").click()
    loc("[data-action=execute][data-id=partial]").click()
    loc("#result-text").fill(second)
    loc("#paid").fill("20.5")
    submit("result")
    loc("[data-action=continue]").click()
    expect(loc("#stage .budget")).to_contain_text("79.5 Div")
    loc("#tools [data-action=history]").click()
    expect(loc("dialog .route-branch")).to_have_count(2)
    expect(loc("dialog [aria-current=step]")).to_contain_text("20.5 Div")
    screen("routes")
    loc("dialog [data-action=visit][data-id='1']").click()
    expect(loc("#stage .budget")).to_contain_text("79.99333333 Div")
    page.reload()
    expect(loc("#saved")).to_contain_text("Frost Nock")
    screen("saved")
    loc("#saved [data-action=resume]").first.click()
    expect(loc("#stage .budget")).to_contain_text("79.99333333 Div")
    loc("#tools [data-action=history]").click()
    expect(loc("dialog .route-branch")).to_have_count(2)
    loc("dialog details summary").first.click()
    assert first in loc("dialog .route-branch").first.inner_text().replace("\r", "")
    page.keyboard.press("Escape")
    # Damaged storage must not stop the page or be loaded as a craft.
    page.evaluate("""() => { const list = JSON.parse(localStorage['craftpath.crafts.v1']);
      list[0].points[1].parent = 7; localStorage['craftpath.crafts.v1'] = JSON.stringify([null, list[0]]); }""")
    page.evaluate("Object.defineProperty(Storage.prototype, 'setItem', {value() { throw Error('full'); }})")
    page.reload()
    loc("#saved [data-action=resume]").click()
    expect(loc("#error")).to_contain_text("damaged")
    loc("#saved [data-action=forget]").click()
    expect(loc("#saved")).to_have_count(0)


def bench(page, submit, screen):
    """A bench step says where to go. A miss can be undone, or marked bricked and restarted."""
    loc = page.locator
    item = ("Item Class: Bows\nRarity: Rare\nWinter Flight\nWarmonger Bow\n--------\nItem Level: 64\n--------\n"
            "140% increased Physical Damage\n12% increased Attack Speed\n+22 to Dexterity")
    loc("#raw").fill(item)
    submit("start")
    for side, term, stat in (("Prefix", "increased physical", "LocalIncreasedPhysicalDamagePercent6"),
                             ("Suffix", "attack speed", "LocalIncreasedAttackSpeed3"),
                             ("Suffix", "critical hit chance", "LocalIncreasedCriticalStrikeChance3")):
        loc(f".slot.{side} .slot-head").filter(has_text="Any stat is fine").first.click()
        loc("#search").fill(term)
        loc(f"[data-action=add][data-id={stat}]").click()
    expect(loc("#preview")).to_contain_text("Critical Hit Chance")
    loc("[data-protect=Dexterity5]").uncheck()
    loc("#more-risk > summary").click()
    loc("[data-action=none]").click()
    loc('[name=allowed][value="Crimson Iron"]').check()
    loc("[type=submit][form=options]").click()
    expect(loc("#place")).to_contain_text("Go to Varric's Reforging Bench")
    expect(loc("#place")).to_contain_text("not in your inventory")
    assert page.evaluate("document.body.dataset.place") == "forge"
    images = loc("#stage img.art").evaluate_all("els => els.map(e => e.complete && e.naturalWidth > 0)")
    assert images and all(images), "a game picture did not load"
    screen("bench")
    loc("#result-text").fill(item.replace("+22 to Dexterity", "+6 to Strength"))
    loc("#paid").fill("2")
    submit("result")
    expect(loc(".decide")).to_contain_text("Missed")
    expect(loc(".budget").first).to_contain_text("Spent 0")
    loc("[data-action=undo]").click()
    expect(loc("#stage")).to_contain_text("+22 to Dexterity")
    expect(loc(".budget").first).to_contain_text("Spent 0")
    loc("#tools [data-action=history]").click()
    expect(loc("dialog")).to_contain_text("Crimson Iron")
    page.keyboard.press("Escape")
    loc("#result-text").fill(item.replace("+22 to Dexterity", "+6 to Strength"))
    loc("#paid").fill("2")
    submit("result")
    loc("[data-action=brick]").click()
    screen("bricked")
    loc("[data-action=restart]").click()
    expect(loc(".step-bar")).to_contain_text("New base")
    expect(loc(".budget").first).to_contain_text("Spent 2")
    expect(loc(".item").first).to_contain_text("Normal")
    assert page.evaluate("document.body.dataset.place") == ""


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
    expect(loc(".item").first).to_contain_text("Modification blocked")
    assert loc(".item img[src=x]").count() == 0
    page.get_by_role("button", name="Edit item").click()
    loc("#raw").fill(QUIVER)
    submit("start")
    expect(loc(".item").first).to_contain_text("Demon Needle")
    assert loc("[data-protect]:checked").count() == 6
    loc(".slot.Suffix .slot-head").first.click()
    loc("#search").fill("attack speed")
    loc("[data-action=add][data-id=IncreasedAttackSpeed4]").press("Enter")
    expect(loc("#targets")).to_contain_text("14-16")
    loc("[data-action=preset]").click()
    loc("[data-protect=ManaGainedFromEnemyDeath6]").uncheck()
    screen("goals")
    loc("#more-budget > summary").click()
    loc("#more-prices > summary").click()
    loc("#unit").select_option("Divine Orb")
    loc("#budget").fill("100")
    loc("#finished_price").fill("120")
    loc("[data-action=partial]").click()
    loc("#partial_price").fill("20")
    loc("[data-action=prices]").first.click()
    loc('#rates [name="Divine Orb"]').fill("150")
    # A cheap price must not make the ilvl-64 currency legal on Demon Needle.
    loc('#rates [name="Crimson Iron"]').fill("30")
    submit("rates")
    loc("[type=submit][form=options]").click()
    loc("[data-to='3']").click()
    expect(loc(".strategy")).to_have_count(6)
    expect(loc("#stage")).to_contain_text("Over budget")
    expect(loc("#stage")).to_contain_text("No seventh")
    screen("comparison")
    loc("[data-action=execute][data-id=modify]").click()
    options = loc("#action option").all_inner_texts()
    assert options and all(o.startswith(("Sanguine Iron", "Sovereign Iron")) for o in options), options
    expect(loc("#step-info")).to_contain_text("Read its tooltip before using it")
    loc("[data-to='3']").click()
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
    expect(loc("#outcome")).to_contain_text("New goal")
    loc("[data-action=continue]").click()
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
    routes(page, submit, screen)
    page.reload()
    loc("[data-key=bow]").click()
    expect(loc(".item").first).to_contain_text("367.08")
    screen("bow")
    loc("#more-budget > summary").click()
    loc("#unit").select_option("Chaos Orb")
    loc("[type=submit][form=options]").click()
    loc("[data-to='3']").click()
    expect(loc("#stage")).to_contain_text("Weapon DPS")
    loc("[data-action=execute][data-id=modify]").click()
    expect(loc("#result")).to_be_visible()
    page.reload()
    loc("#base").fill("Primed Quiver")
    loc("#level").fill("82")
    loc("#base").press("Enter")
    loc("[data-action=preset]").click()
    loc("[type=submit][form=options]").click()
    # A base picked from the menu goes straight to its first step.
    expect(loc("#step-info")).to_contain_text("Orb of Transmutation")
    page.goto(origin)
    bench(page, submit, screen)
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
    print(f"PASS {width}px - import, keyboard, pricing, plans, replan, step back, routes, saved crafts, export, bow, scratch, bench, bricked, lab")
    page.close()


if __name__ == "__main__":
    server = make_server("127.0.0.1", 0, app, threaded=True, request_handler=Quiet)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with fixed_market(), sync_playwright() as pw:
            browser = pw.chromium.launch(channel=os.getenv("CRAFTPATH_BROWSER") or None, headless=True)
            for width in (1440, 390, 768):
                check(browser, f"http://127.0.0.1:{server.server_port}", width)
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
