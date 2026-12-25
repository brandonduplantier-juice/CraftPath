"""Extra visual regression for B3. Exits nonzero when the warning is missing."""
import json
import os
import threading

from qa.provenance import output_dir, record

from playwright.sync_api import sync_playwright, expect
from werkzeug.serving import make_server
from browser_acceptance import fixed_market
from wsgi import app

from .cases import EXPECTED
from .journey import Quiet, add_goal, screen, start_base


def main():
    out = output_dir("inventory", os.getenv("QA_INVENTORY_OUT"))
    audit = record("warning", out)
    candidate = audit["head"]
    server = make_server("127.0.0.1", 0, app, threaded=True, request_handler=Quiet)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with fixed_market(), sync_playwright() as pw:
            browser = pw.chromium.launch(channel=os.getenv("CRAFTPATH_BROWSER") or None, headless=True)
            page = browser.new_page(viewport={"width": 1440, "height": 960}, reduced_motion="reduce")
            loc = page.locator
            page.goto(f"http://127.0.0.1:{server.server_port}")
            name = "Runefather's Grasping Mail"
            start_base(loc, name)
            target = EXPECTED["pools"]["body_str_dex_int_ring"]["sample"]["Prefix"][0]
            add_goal(loc, "Prefix", target)
            for section in ("budget", "prices"):
                loc(f"#more-{section} > summary").click()
            loc("#unit").select_option("Exalted Orb")
            loc("#base_price").fill("2")
            loc("#options [data-action=prices]").click()
            loc('#rates [name="Orb of Transmutation"]').fill("1")
            loc("#rates button[type=submit]").click()
            loc("[type=submit][form=options]").click()
            # The warning belongs on the step page, which opens first, and on Compare.
            expect(loc("#step-info")).to_contain_text("Conversion costs")
            loc("[data-to='3']").click()
            expect(loc("#stage")).to_contain_text("First action · Orb of Transmutation")
            expect(loc("#stage")).to_contain_text(target[3])
            expect(loc("#stage")).to_contain_text("Base plus first action · 3 Ex")
            expect(loc(".item").first).to_contain_text(name)
            missing = page.evaluate("!document.querySelector('#stage').innerText.includes('Conversion costs')")
            screen(page, out, f"B3 | {name} | 1440 × 960 | {candidate[:12]} | synthetic prices | " +
                   ("missing conversion warning" if missing else "warning found"), "transformed-warning")
            result = dict(provenance=audit, name=name, browser=browser.version,
                          status="fail" if missing else "pass")
            (out / "warning.json").write_text(json.dumps(result, indent=2)+"\n", encoding="utf8")
            browser.close()
            if missing:
                raise SystemExit("B3: No conversion-cost warning despite runeforged metadata")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


if __name__ == "__main__":
    main()
