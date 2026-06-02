"""
web_scraper.py — Web Scraper Skill
====================================
Fetches raw HTML from a target URL using a layered strategy that
gracefully handles bot-protected sites.

STANDALONE — no imports from any other skill file.
Copy this single file anywhere and it works independently.

Strategy ladder (tried in order for 'auto'):
    1. http          — plain requests.get with browser-like headers
    2. http_cookies  — same GET but with cookies from a JSON file
    3. browser       — real Google Chrome with a persistent profile
                       directory; runs in a separate thread to avoid
                       asyncio conflicts

Unified interface (same across all skills):
    result = WebScraperSkill().run(inputs: dict) -> dict
    result always contains {"ok": bool}
"""
import re
import json
import time
import random
import hashlib
import threading
import requests
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional
from bs4 import BeautifulSoup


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


# ---------------------------------------------------------------------------
# Skill implementation
# ---------------------------------------------------------------------------
class WebScraperSkill(Skill):

    name = "web_scraper"

    description = (
        "Fetches content from a URL using a layered strategy: "
        "plain HTTP → HTTP with saved cookies → real Chrome browser with persistent profile. "
        "Automatically escalates to the next strategy if blocked. "
        "Returns raw HTML element strings matching provided CSS selectors, or the full page HTML."
    )

    _BROWSER_UA = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/122.0.0.0 Safari/537.36"
    )

    _BASE_HEADERS = {
        "User-Agent":      "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
        "Accept":          "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "he-IL,he;q=0.9,en-US;q=0.8,en;q=0.7",
        "Referer":         "https://www.google.com/",
    }

    _DEFAULT_CAPTCHA_SIGNALS = ["ShieldSquare", "Captcha", "Are you for real", "robot", "Access Denied"]

    input_schema = {
        "type": "object",
        "required": ["url"],
        "properties": {
            "url":                {"type": "string", "description": "The URL to fetch."},
            "cookies_file":       {"type": "string", "description": "Path to a JSON cookies file (from session_setup)."},
            "strategy":           {"type": "string", "enum": ["auto", "http", "http_cookies", "browser"],
                                   "default": "auto",
                                   "description": "'auto' tries http → http_cookies → browser in order."},
            "selectors":          {"type": "array",  "items": {"type": "string"},
                                   "description": "CSS selectors to extract specific elements. Omit = return full HTML."},
            "browser_profile_dir":{"type": "string", "description": "Directory for persistent Chrome profile."},
            "headless":           {"type": "boolean","default": False,
                                   "description": "Run browser headless. Default False (required for ShieldSquare sites)."},
            "extra_headers":      {"type": "object", "description": "Additional HTTP headers."},
            "captcha_signals":    {"type": "array",  "items": {"type": "string"},
                                   "description": "Page title substrings indicating a CAPTCHA/block page."},
        },
    }

    output_schema = {
        "type": "object",
        "properties": {
            "ok":            {"type": "boolean"},
            "strategy_used": {"type": "string"},
            "status_code":   {"type": "integer"},
            "page_title":    {"type": "string"},
            "elements":      {"type": "array", "items": {"type": "string"}},
            "element_count": {"type": "integer"},
            "blocked":       {"type": "boolean"},
            "error":         {"type": "string"},
        },
    }

    # ------------------------------------------------------------------
    def run(self, inputs: dict) -> dict:
        url             = inputs.get("url", "").strip()
        cookies_file    = inputs.get("cookies_file")
        strategy        = inputs.get("strategy", "auto")
        selectors       = inputs.get("selectors") or []
        profile_dir     = inputs.get("browser_profile_dir") or str(
            Path(__file__).resolve().parent / "chrome_profile"
        )
        headless        = inputs.get("headless", False)
        extra_headers   = inputs.get("extra_headers") or {}
        captcha_signals = inputs.get("captcha_signals") or self._DEFAULT_CAPTCHA_SIGNALS

        if not url:
            return self.error("'url' is required.")

        headers    = {**self._BASE_HEADERS, **extra_headers}
        strategies = (
            ["http", "http_cookies", "browser"] if strategy == "auto" else [strategy]
        )

        for strat in strategies:
            print(f"  [WEB_SCRAPER] Trying '{strat}' for {url}")

            if strat == "http":
                raw = self._fetch_http(url, headers, None)
            elif strat == "http_cookies":
                raw = self._fetch_http(url, headers, cookies_file)
            elif strat == "browser":
                raw = self._fetch_browser(url, headers, profile_dir, headless, captcha_signals)
            else:
                return self.error(f"Unknown strategy '{strat}'.")

            if not raw["ok"]:
                print(f"  [WEB_SCRAPER] '{strat}' failed: {raw.get('error')}")
                continue
            if raw.get("blocked"):
                print(f"  [WEB_SCRAPER] '{strat}' returned a CAPTCHA/block page.")
                continue

            elements = self._extract_elements(raw["html"], selectors)
            return self.success(
                strategy_used=strat,
                status_code=raw.get("status_code", 200),
                page_title=raw.get("page_title", ""),
                elements=elements,
                element_count=len(elements),
                blocked=False,
            )

        return self.error(
            f"All strategies exhausted for {url}. "
            "For CAPTCHA-protected sites run session_setup.py first.",
            blocked=True,
            strategy_used=strategies[-1],
        )

    # ------------------------------------------------------------------
    def _fetch_http(self, url: str, headers: dict, cookies_file: Optional[str]) -> dict:
        session = requests.Session()
        session.headers.update(headers)
        if cookies_file:
            if not self._load_cookies(session, cookies_file):
                return {"ok": False, "error": f"Could not load cookies from '{cookies_file}'."}
        try:
            resp    = session.get(url, timeout=20)
            html    = resp.text
            soup    = BeautifulSoup(html, "html.parser")
            title   = soup.title.string.strip() if soup.title else ""
            blocked = any(s.lower() in title.lower() or s in html[:2000]
                         for s in ["ShieldSquare", "Captcha", "Are you for real"])
            return {"ok": True, "html": html, "status_code": resp.status_code,
                    "page_title": title, "blocked": blocked or resp.status_code in (403, 429, 503)}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def _fetch_browser(self, url, headers, profile_dir, headless, captcha_signals) -> dict:
        Path(profile_dir).mkdir(parents=True, exist_ok=True)
        result = {}

        def _run():
            from playwright.sync_api import sync_playwright
            with sync_playwright() as pw:
                context = None
                for label, kw in [("Google Chrome", {"channel": "chrome"}), ("Chromium", {})]:
                    try:
                        context = pw.chromium.launch_persistent_context(
                            profile_dir, headless=headless,
                            viewport={"width": 1280, "height": 900},
                            user_agent=headers.get("User-Agent", self._BROWSER_UA),
                            args=["--disable-blink-features=AutomationControlled"],
                            **kw,
                        )
                        print(f"  [WEB_SCRAPER] Browser: {label}")
                        break
                    except Exception as exc:
                        print(f"  [WEB_SCRAPER] {label} unavailable — {exc}")
                        context = None

                if context is None:
                    result.update({"ok": False, "error": "No browser available."})
                    return

                context.add_init_script(
                    "Object.defineProperty(navigator,'webdriver',{get:()=>undefined});"
                )
                page = context.new_page()
                try:
                    page.goto(url, wait_until="load", timeout=45000)
                    time.sleep(random.uniform(4.0, 7.0))
                    title   = page.title()
                    blocked = any(s.lower() in title.lower() for s in captcha_signals)
                    page.evaluate("window.scrollBy(0, window.innerHeight * 0.6)")
                    time.sleep(random.uniform(1.5, 3.0))
                    result.update({"ok": True, "html": page.content(),
                                   "status_code": 200, "page_title": title, "blocked": blocked})
                except Exception as exc:
                    result.update({"ok": False, "error": str(exc)})
                finally:
                    context.close()

        thread = threading.Thread(target=_run, daemon=True)
        thread.start()
        thread.join(timeout=120)
        return result if result else {"ok": False, "error": "Browser thread timed out."}

    def _extract_elements(self, html: str, selectors: list) -> list:
        if not selectors:
            return [html]
        soup = BeautifulSoup(html, "html.parser")
        for selector in selectors:
            try:
                found = soup.select(selector)
                if found:
                    return [str(el) for el in found]
            except Exception:
                continue
        return []

    @staticmethod
    def _load_cookies(session: requests.Session, cookies_file: str) -> bool:
        try:
            raw = json.loads(Path(cookies_file).read_text(encoding="utf-8"))
            for c in raw:
                session.cookies.set(c["name"], c["value"], domain=c.get("domain", ""))
            print(f"  [WEB_SCRAPER] Loaded {len(raw)} cookies from {cookies_file}")
            return True
        except Exception as exc:
            print(f"  [WEB_SCRAPER] Cookie load error: {exc}")
            return False


# ---------------------------------------------------------------------------
# CLI test
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import sys, json
    url = sys.argv[1] if len(sys.argv) > 1 else "https://httpbin.org/html"
    skill = WebScraperSkill()
    result = skill.run({"url": url, "strategy": "http", "selectors": ["h1", "p"]})
    printable = {k: v for k, v in result.items() if k != "elements"}
    printable["element_count"] = result.get("element_count", 0)
    print(json.dumps(printable, ensure_ascii=False, indent=2))
