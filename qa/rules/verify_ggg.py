"""Optional online evidence check. No game/session or credentials. Not part of offline CI."""
import argparse
import re

from playwright.sync_api import sync_playwright


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--channel", default="msedge")
    channel = parser.parse_args().channel
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=channel, headless=True)
        try:
            page = browser.new_page()
            page.goto("https://pathofexile2.com/fullrelease#conquerors", wait_until="domcontentloaded")
            for item, target in [("Crimson Iron", "Weapon or Quiver"), ("Scarlet Hide", "Armour or Belt"),
                                 ("Vermilion Gold", "Amulet or Ring")]:
                key = item.replace(" ", "")
                page.locator(f'img[src*="{key}.png"]').first.hover()
                page.get_by_text(item, exact=True).last.wait_for(timeout=10000)
                text = page.locator("body").inner_text().replace("\r", "")
                tip = text[text.rindex(item):].split("Right click", 1)[0]
                details = " ".join(tip.split())
                if ("Maximum Item Level: 64" not in details or "on a Rare " + target not in details
                        or "Forgemark" not in details):
                    raise ValueError(f"Check the latest live tooltip for {item}")
                print(item, "Maximum Item Level: 64", target)
            page.goto("https://pathofexile2.com/en/community/post/683/comment/1569", wait_until="domcontentloaded")
            page.get_by_text(re.compile("Fracturing Orbs can now only")).first.wait_for(state="attached")
            patch = page.locator("body").inner_text().split("Show comments")[0]
            for needle in ["4 Fracturable Modifiers", "Desecrated Modifiers now state that they cannot be Fractured",
                           "Essence of the Breach now applies +20% to Maximum Quality as a Fractured Modifier",
                           "renamed to the Forgemaster's Bench", "transform a single random modifier",
                           "increased Critical Hit Chance when used on Martial Weapons"]:
                if needle not in patch:
                    raise ValueError("Check launch notes for " + needle)
            print("Matched 6 launch changes")
            page.goto("https://pathofexile2.com/en/community", wait_until="domcontentloaded")
            page.get_by_text("Patch Notes", exact=True).first.click()
            page.wait_for_url("**/community/patch-notes")
            page.get_by_text("1.0.0b Hotfix 2", exact=True).first.wait_for(state="attached")
            latest = page.locator("a").filter(has_text=re.compile(r"^1\.\d+\.\d+")).first
            latest.wait_for()
            print(latest.inner_text().splitlines()[0], latest.get_attribute("href"))
        finally:
            browser.close()


if __name__ == "__main__":
    main()
