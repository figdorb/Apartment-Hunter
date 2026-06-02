"""
session_setup.py — Session Setup Skill
========================================
One-time interactive script that authenticates a human session for a
bot-protected site and saves the resulting cookies to a JSON file for
automated reuse by the web_scraper skill.

STANDALONE — no imports from any other skill file.
Copy this single file anywhere and it works independently.

Usage:
    python session_setup.py
    python session_setup.py --url https://www.yad2.co.il --output yad2_cookies.json
    python session_setup.py --url https://www.facebook.com --output fb_cookies.json

This skill is intentionally interactive — it opens a visible browser
window so a human can solve CAPTCHAs or complete a login. It is NOT
wrapped in the MCP server (it cannot be called silently from an LLM).

After running this script once, the web_scraper skill can reuse the
saved cookies file indefinitely until it expires (typically 1-2 weeks).

Unified interface (same across all skills):
    result = SessionSetupSkill().run(inputs: dict) -> dict
    result always contains {"ok": bool}
"""
import json
import argparse
from abc import ABC, abstractmethod
from pathlib import Path


# ---------------------------------------------------------------------------
# Inline base class — keeps this file fully self-contained
# ---------------------------------------------------------------------------
class Skill(ABC):
    name: str = ""
    description: str = ""
    input_schema: dict = {}
    output_schema: dict = {}

    @abstractmethod
    def run(self, inputs: dict) -> dict: ...

    @staticmethod
    def success(**fields) -> dict:
        return {"ok": True, **fields}

    @staticmethod
    def error(message: str, **extra) -> dict:
        return {"ok": False, "error": message, **extra}



class SessionSetupSkill(Skill):
    """
    Interactive session setup. Not exposed as an MCP tool.
    Programmatic interface available via run() for integration testing.
    """

    name = "session_setup"

    description = (
        "INTERACTIVE — opens a visible browser so a human can authenticate "
        "to a bot-protected site (solve CAPTCHA, log in, etc.). "
        "Saves the resulting cookies to a JSON file for use by web_scraper. "
        "Not available as an MCP tool because it requires human interaction."
    )

    input_schema = {
        "type": "object",
        "required": ["target_url", "output_file"],
        "properties": {
            "target_url": {
                "type": "string",
                "description": "URL to open in the browser. The user completes any authentication needed.",
            },
            "output_file": {
                "type": "string",
                "description": "Path to save the cookies JSON file.",
            },
            "browser": {
                "type": "string",
                "enum": ["chrome", "chromium"],
                "default": "chrome",
                "description": "Browser to open. 'chrome' uses the real installed Chrome.",
            },
        },
    }

    output_schema = {
        "type": "object",
        "properties": {
            "ok":            {"type": "boolean"},
            "cookies_saved": {"type": "integer"},
            "output_file":   {"type": "string"},
            "error":         {"type": "string"},
        },
    }

    def run(self, inputs: dict) -> dict:
        """
        Opens a browser, waits for the user to press ENTER, then saves cookies.
        Designed to be called from the CLI (see __main__ below).
        """
        target_url  = inputs.get("target_url", "").strip()
        output_file = inputs.get("output_file", "").strip()
        browser     = inputs.get("browser", "chrome")

        if not target_url:
            return self.error("'target_url' is required.")
        if not output_file:
            return self.error("'output_file' is required.")

        output_path = Path(output_file)

        try:
            from playwright.sync_api import sync_playwright

            with sync_playwright() as pw:
                # Prefer real Chrome for the most authentic session
                context = None
                if browser == "chrome":
                    try:
                        context = pw.chromium.launch(
                            channel="chrome",
                            headless=False,
                            args=["--disable-blink-features=AutomationControlled"],
                        ).new_context(
                            viewport={"width": 1280, "height": 900},
                        )
                        print("[SESSION_SETUP] Launched Google Chrome.")
                    except Exception as exc:
                        print(f"[SESSION_SETUP] Chrome unavailable ({exc}), trying Chromium.")
                        context = None

                if context is None:
                    context = pw.chromium.launch(
                        headless=False,
                        args=["--disable-blink-features=AutomationControlled"],
                    ).new_context(
                        viewport={"width": 1280, "height": 900},
                    )
                    print("[SESSION_SETUP] Launched Chromium.")

                page = context.new_page()
                page.goto(target_url, wait_until="load", timeout=30000)

                print()
                print(f"[SESSION_SETUP] Browser is open at: {target_url}")
                print("[SESSION_SETUP] Complete any login or CAPTCHA in the browser.")
                print("[SESSION_SETUP] Wait until the page fully loads.")
                print()
                input("[SESSION_SETUP] >>> Press ENTER here when ready to save cookies...")

                cookies = context.cookies()
                output_path.parent.mkdir(parents=True, exist_ok=True)
                output_path.write_text(
                    json.dumps(cookies, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
                context.close()

            print(f"[SESSION_SETUP] ✓ Saved {len(cookies)} cookies to: {output_path}")
            return self.success(
                cookies_saved=len(cookies),
                output_file=str(output_path.resolve()),
            )

        except Exception as exc:
            return self.error(f"Session setup failed: {exc}")


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="One-time interactive session setup — saves browser cookies for automated reuse."
    )
    parser.add_argument(
        "--url",
        default="https://www.yad2.co.il",
        help="URL to open in the browser (default: https://www.yad2.co.il)"
    )
    parser.add_argument(
        "--output",
        default=None,
        help="Output cookies file path (default: <domain>_cookies.json)"
    )
    parser.add_argument(
        "--browser",
        choices=["chrome", "chromium"],
        default="chrome",
        help="Browser to use (default: chrome)"
    )
    args = parser.parse_args()

    # Default output filename based on domain
    if not args.output:
        from urllib.parse import urlparse
        domain = urlparse(args.url).netloc.replace("www.", "").split(".")[0]
        args.output = str(Path(__file__).resolve().parent / f"{domain}_cookies.json")

    print("=" * 60)
    print("  Session Setup — Save Cookies for Automated Reuse")
    print("=" * 60)
    print(f"  Target URL : {args.url}")
    print(f"  Output file: {args.output}")
    print(f"  Browser    : {args.browser}")
    print("=" * 60)
    print()
    input("Press ENTER to open the browser...")
    print()

    skill = SessionSetupSkill()
    result = skill.run({
        "target_url":  args.url,
        "output_file": args.output,
        "browser":     args.browser,
    })

    if result["ok"]:
        print()
        print(f"Done! Re-run your agent now — it will use {args.output} automatically.")
        print("Cookies typically stay valid for 1-2 weeks before needing refresh.")
    else:
        print(f"Error: {result['error']}")
