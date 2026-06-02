"""
setup_yad2_session.py
---------------------
Run this ONCE to create a saved Yad2 session.

It opens a visible Chrome window pointed at Yad2. Once the page loads
(and you solve any CAPTCHA if prompted), press ENTER in this terminal
and the session cookies are saved to yad2_cookies.json.

Future agent runs load those cookies silently — no browser required.
"""

import json
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

COOKIES_FILE = Path(__file__).resolve().parent.parent / "yad2_cookies.json"
YAD2_URL = "https://www.yad2.co.il/realestate/rent"

def main():
    print("=" * 60)
    print("  Yad2 One-Time Session Setup")
    print("=" * 60)
    print()
    print("A Chrome window will open and navigate to Yad2.")
    print("If a CAPTCHA appears, solve it manually in the browser.")
    print("Once the Yad2 search results page has loaded,")
    print("come back here and press ENTER to save the session.")
    print()
    input("Press ENTER to open Chrome...")

    with sync_playwright() as pw:
        # Launch real Chrome visible so you can solve any CAPTCHA
        try:
            browser = pw.chromium.launch(
                channel="chrome",
                headless=False,
                args=["--disable-blink-features=AutomationControlled"],
            )
            print("Launched Google Chrome.")
        except Exception:
            browser = pw.chromium.launch(
                headless=False,
                args=["--disable-blink-features=AutomationControlled"],
            )
            print("Launched Chromium (Chrome not found).")

        context = browser.new_context(
            viewport={"width": 1280, "height": 900},
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/122.0.0.0 Safari/537.36"
            ),
        )
        page = context.new_page()
        page.goto(YAD2_URL, wait_until="load", timeout=30000)

        print()
        print(f"Chrome is now open at: {YAD2_URL}")
        print("Solve any CAPTCHA if shown, then wait for listings to appear.")
        print()
        input("Once listings are visible, press ENTER here to save cookies...")

        cookies = context.cookies()
        COOKIES_FILE.write_text(json.dumps(cookies, ensure_ascii=False, indent=2), encoding="utf-8")
        print()
        print(f"✓ Saved {len(cookies)} cookies to: {COOKIES_FILE}")

        context.close()
        browser.close()

    print()
    print("Done! The agent will now use these cookies automatically.")
    print("Re-run this script if Yad2 starts blocking again (usually after ~1-2 weeks).")

if __name__ == "__main__":
    main()
