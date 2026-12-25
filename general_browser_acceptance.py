"""Feature parity journeys through the public site, across equipment families."""
import json
import os
from pathlib import Path
import threading
from urllib.parse import parse_qs, urlparse

from playwright.sync_api import sync_playwright, expect
from werkzeug.serving import make_server

from browser_acceptance import Quiet, fixed_market
from test_scenario import SIX, SIX_GOALS
from wsgi import app


def check(browser, origin, width, library):
    page = browser.new_page(viewport={"width": width, "height": 900},
                            is_mobile=width < 600, has_touch=width < 600,
                            reduced_motion="reduce")
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("console", lambda message: errors.append(message.text)
            if "Content Security Policy" in message.text else None)
    page.set_default_timeout(8000)
    loc = page.locator
    templates = {row["token"]: row for row in library["templates"]}

    def screen(name):
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (width, name)
        if os.getenv("CRAFTPATH_GENERAL_SHOTS") and width in (1440, 390):
            target = Path(os.environ["CRAFTPATH_GENERAL_SHOTS"])
            target.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=target / f"{name}-{width}.png", full_page=True)

    def submit(form):
        loc(f"#{form} button[type=submit]").click()

    def start():
        """Start crafting, then open the comparison that names each route."""
        loc("[type=submit][form=options]").click()
        expect(loc("#step-info")).to_contain_text("This step costs")
        loc("[data-to='3']").click()

    def navigation():
        for path in ("/", "/equipment", "/guides", "/methods", "/lab"):
            expect(loc(f'#site-nav a[href="{path}"]')).to_have_count(1)

    page.goto(origin)
    loc("#raw").wait_for()
    navigation()
    screen("general-home")
    expect(loc("#base")).to_have_value("")
    expect(loc('#menu [aria-expanded="true"]')).to_have_count(0)

    # A visitor can start a non-bow craft through the public equipment picker.
    chosen = templates["boots_str"]
    loc("#level").fill("82")
    loc('#menu [data-level="family"][data-id="armour"]').click()
    loc('#menu [data-level="group"]').filter(has_text="Boots").click()
    loc('#menu [data-level="kind"][data-id="boots_str"]').click()
    screen("base-menu")
    loc(f'#menu [data-action="base"][data-name="{chosen["base_name"]}"]').click()
    expect(loc(".item").first).to_contain_text(chosen["base_name"])
    loc('[data-action="template-goal"]').click()
    expect(loc("[data-goal]")).to_have_count(3)
    start()
    expect(loc("#stage")).to_contain_text("Start a new " + chosen["base_name"])
    screen("armour-plan")

    # Templates carry the actual item and goals, not just a decorative card.
    tokens = ("ring", "wand", "one_hand_mace", "shield_str", "crossbow") if width == 1440 else ("ring", "wand")
    for token in tokens:
        template = templates[token]
        page.goto(origin + "/?template=" + template["id"])
        expect(loc(".item").first).to_contain_text(template["base_name"])
        expect(loc("[data-goal]")).to_have_count(3)
        start()
        expect(loc("#stage")).to_contain_text("Start a new " + template["base_name"])
        assert not loc("#error").inner_text().strip()

    # Browse an ordinary modifier, preserve the edited level in both links,
    # and pass a selected stat from the reference browser into the planner.
    page.goto(origin + "/equipment")
    loc("#equipment-menu").wait_for()
    navigation()
    # Types with one kind of base open straight away. Others need a third level.
    loc('#equipment-menu [data-level="family"][data-id="armour"]').click()
    loc('#equipment-menu [data-level="group"][data-id="Boots"]').click()
    loc('#equipment-menu [data-level="kind"][data-id="boots_int"]').click()
    expect(loc("#equipment-detail h2")).to_have_text("Boots (INT) modifiers")
    loc('#equipment-menu [data-level="family"][data-id="jewellery"]').click()
    loc('#equipment-menu [data-level="group"][data-id="Ring"]').click()
    loc('#equipment-menu [data-base="Topaz Ring"]').click()
    expect(loc('#equipment-menu [data-base="Topaz Ring"]')).to_be_focused()
    loc("#equipment-level").fill("70")
    loc("#modifier-search").fill("maximum life")
    loc('[data-add-goal]:not([disabled])').first.click()
    handoff = loc("#selected-goals a").get_attribute("href")
    assert parse_qs(urlparse(handoff).query)["level"] == ["70"]
    base_link = loc("#plan-base").get_attribute("href")
    assert parse_qs(urlparse(base_link).query)["level"] == ["70"]
    trade = loc('#base-trade').get_attribute("href")
    query = json.loads(parse_qs(urlparse(trade).query)["q"][0])["query"]
    assert query["type"] == "Topaz Ring"
    assert query["filters"]["misc_filters"]["filters"]["ilvl"]["min"] == 70
    if width < 600:
        # No horizontal overflow alone allowed unreadable 3-character columns.
        # Modifier text and actions must span the mobile row, with normal wrapping.
        readings = loc("#modifier-table .modifier-row").evaluate_all("""rows => rows.map(row => {
          const cell = row.querySelector('.modifier-cell-main');
          const text = row.querySelector('.modifier-text');
          const action = row.querySelector('[data-add-goal]');
          const range = document.createRange(); range.selectNodeContents(text);
          return {row:row.getBoundingClientRect().width, cell:cell.getBoundingClientRect().width,
            textLines:range.getClientRects().length, action:action.getBoundingClientRect().width,
            actionHeight:action.getBoundingClientRect().height,
            label:getComputedStyle(row.querySelector('.mobile-cell-label')).display};
        })""")
        assert readings and all(r["cell"] >= r["row"] * .85 and r["textLines"] <= 3
                                and r["action"] >= r["cell"] * .95 and r["actionHeight"] >= 44
                                and r["label"] != "none" for r in readings), readings
        expect(loc('#modifier-table table[role="table"]')).to_have_count(1)
        expect(loc('#modifier-table th[scope="col"]')).to_have_count(4)
    screen("equipment-modifiers")
    loc('[data-tab="desecrated"]').click()
    loc("#modifier-search").fill("")
    expect(loc("#modifier-count")).to_contain_text("reveal odds unknown")
    expect(loc("#modifier-table")).to_contain_text("Reference only")
    assert loc("[data-add-goal]").count() == 0
    page.goto(origin + handoff)
    expect(loc(".item").first).to_contain_text("Topaz Ring")
    expect(loc("[data-goal]")).to_have_count(1)
    start()
    expect(loc("#stage")).to_contain_text("Start a new Topaz Ring")

    page.goto(origin + "/guides")
    loc("#guide-count").wait_for()
    navigation()
    expect(loc("#guide-count")).to_have_text("63 current goal templates")
    loc("#guide-family").select_option("armour")
    assert loc("#guide-results a[href*='/?template=']").count() >= 4
    screen("equipment-guides")
    loc('[data-collection="historical"]').click()
    expect(loc("#guide-count")).to_have_text("39 historical recipes")
    loc("#guide-class").select_option("warrior")
    loc("#guide-slot").select_option("weapon")
    loc("#guide-budget").select_option("low")
    expect(loc("#guide-results article")).to_have_count(1)
    loc("#guide-results summary").first.click()
    expect(loc("#guide-results .recipe-steps")).to_be_visible()
    expect(loc("#guide-results .tag.historical")).to_contain_text("Historical")
    screen("historical-guide")

    page.goto(origin + "/methods")
    loc("#method-count").wait_for()
    navigation()
    loc("#method-search").fill("Crimson Iron")
    expect(loc("#method-results article")).to_have_count(1)
    loc("#method-results summary").click()
    expect(loc("#method-results")).to_contain_text("64")
    screen("crafting-methods")
    references = library["references"] if width == 1440 else [r for r in library["references"] if r["id"] in ("runes", "essences")]
    for ref in references:
        loc(f'[data-reference="{ref["id"]}"]').click()
        expect(loc("#reference-count")).to_have_text(str(ref["count"]) + " records")
        loc("#reference-rows details summary").first.click()
        assert loc("#reference-rows details").first.inner_text().strip()

    page.goto(origin + "/lab")
    loc('#lab[data-ready="true"]').wait_for()
    navigation()
    expect(loc("#lab-import-panel")).not_to_be_visible()
    screen("general-lab")
    # Picking a base while its modifiers are still loading must not discard them.
    held = []
    page.route("**/api/mods/quiver", lambda route: held.append(route))
    loc("#class").select_option("quiver")
    loc("#lab-base").select_option("Primed Quiver")
    expect(loc("#targets-lab select")).to_have_count(0)
    held[0].continue_()
    loc("#targets-lab select").first.select_option("ProjectileSpeed5")
    page.unroute("**/api/mods/quiver")
    if width in (1440, 390):
        # A six-goal owned item with a 4-prefix/2-suffix base must remain an
        # actual supported public workflow, not only an internal solver test.
        loc("#lab-mode").select_option("owned")
        expect(loc("#lab-import-panel")).to_be_visible()
        loc("#lab-raw").fill(SIX)
        loc("#lab-import").click()
        expect(loc("#lab-owned")).to_contain_text("Dusk Ring")
        loc('[data-lab-protect="Dexterity1"]').uncheck()
        for i, mid in enumerate(SIX_GOALS + ["Strength1", "FireResist1"]):
            loc(f'[data-lab-goal="{i}"]').select_option(mid)
        for name in ("Exalted Orb", "Orb of Annulment", "Omen of Dextral Annulment"):
            loc(f'#rates [name="{name}"]').fill("1")
        loc("#consent").check()
        submit("lab")
        expect(loc("#answer")).to_contain_text("35.625 Ex")
        expect(loc("#answer")).to_contain_text("Omen of Dextral Annulment")
        loc("#answer .lab-step details summary").first.click()
        screen("owned-six-goal-model")
        with page.expect_download() as event:
            loc("#lab-export").click()
        exported = json.loads(event.value.path().read_text(encoding="utf8"))
        assert len(exported["input"]["prefixes"]) == 4
        assert len(exported["input"]["suffixes"]) == 2
        assert len(exported["input"]["protected"]) == 5
        assert exported["result"]["example_reaches_goal"]
        assert exported["result"]["model"]["verified"] is False
    assert not errors, errors
    print(f"PASS {width}px: neutral entry, armour craft, {len(tokens)} other equipment templates, "
          f"modifier handoff, desecrated reference, class/slot/budget guides, {len(references)} material catalogues, navigation")
    page.close()


if __name__ == "__main__":
    library = app.test_client().get("/api/library").json
    server = make_server("127.0.0.1", 0, app, threaded=True, request_handler=Quiet)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with fixed_market(), sync_playwright() as pw:
            browser = pw.chromium.launch(channel=os.getenv("CRAFTPATH_BROWSER") or None, headless=True)
            for width in (1440, 768, 390):
                check(browser, f"http://127.0.0.1:{server.server_port}", width, library)
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
