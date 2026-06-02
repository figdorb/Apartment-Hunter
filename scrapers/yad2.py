import re
import json
import time
import random
import hashlib
import threading
import requests
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from datetime import datetime, timedelta
from typing import List, Dict
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright
from scrapers.base import BaseScraper
from config import PLAYWRIGHT_HEADLESS

# ---------------------------------------------------------------------------
# Yad2 API candidate endpoints — tried in order until one returns 200
# ---------------------------------------------------------------------------
YAD2_API_CANDIDATES = [
    "https://gw.yad2.co.il/feed-search-legacy/realestate/rent",
    "https://gw.yad2.co.il/realestate/rent",
    "https://gw.yad2.co.il/api/pre-load/getFeedIndex/realestate/rent",
]

# Headers that mimic a real browser making an XHR request from yad2.co.il
API_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "he-IL,he;q=0.9,en-US;q=0.8,en;q=0.7",
    "Referer": "https://www.yad2.co.il/",
    "Origin": "https://www.yad2.co.il",
    "mainSite": "true",
}


class Yad2Scraper(BaseScraper):
    """
    Yad2 Real Estate Rent Scraper.
    
    Strategy (in order):
    1. Call Yad2's internal JSON API directly — no browser, no CAPTCHA.
       Parameters are extracted from the exact URLs in criteria.json.
    2. If the API fails, fall back to a Playwright browser session with
       playwright-stealth applied to hide all automation signals.
    
    Only extracts listings from the last 24 hours.
    """

    def __init__(self, criteria: Dict):
        super().__init__(criteria)

    # ------------------------------------------------------------------
    # Public entry point
    # ------------------------------------------------------------------
    def fetch_listings(self, browser) -> List[Dict]:
        listings = []

        yad2_urls = self.criteria.get("yad2_urls", [])
        if not yad2_urls:
            print("  [WARNING] No yad2_urls defined in criteria.json. Skipping Yad2.")
            return []

        # Build a requests Session loaded with the best available cookies.
        # Priority: 1) saved yad2_cookies.json  2) browser_cookie3 from real Chrome
        session = self._build_cookie_session()

        for entry in yad2_urls:
            label = entry.get("label", "Yad2")
            search_url = entry.get("url", "")
            if not search_url:
                print(f"  [WARNING] Empty URL for '{label}', skipping.")
                continue

            print(f"\n--- Yad2 [{label}] ---")
            params = self._params_from_url(search_url)

            # Attempt 1: API with cookies
            results = self._fetch_via_api(params, label, session)

            # Attempt 2: Raw HTML request with cookies (bypasses ShieldSquare without browser)
            if results is None:
                print(f"  [FALLBACK] Trying cookie-based HTML request for [{label}]...")
                results = self._fetch_via_cookie_request(search_url, label, session)

            # Attempt 3: Browser (last resort — likely to hit CAPTCHA without real cookies)
            if results is None:
                print(f"  [FALLBACK] Trying browser for [{label}]...")
                results = self._fetch_via_browser(browser, search_url, label)

            if results:
                listings.extend(results)

            time.sleep(random.uniform(2.0, 4.0))

        return listings

    # ------------------------------------------------------------------
    # Helper: extract query params from a Yad2 search URL
    # ------------------------------------------------------------------
    def _params_from_url(self, url: str) -> Dict:
        parsed = urlparse(url)
        qs = parse_qs(parsed.query)
        return {k: v[0] for k, v in qs.items()}

    # ------------------------------------------------------------------
    # Build a requests Session with the best available Yad2 cookies
    # ------------------------------------------------------------------
    def _build_cookie_session(self) -> requests.Session:
        session = requests.Session()
        session.headers.update(API_HEADERS)

        cookies_file = Path(__file__).resolve().parent.parent / "yad2_cookies.json"

        # Priority 1: saved yad2_cookies.json (from setup_yad2_session.py)
        if cookies_file.exists():
            try:
                raw = json.loads(cookies_file.read_text(encoding="utf-8"))
                for c in raw:
                    session.cookies.set(c["name"], c["value"], domain=c.get("domain", ".yad2.co.il"))
                print(f"  [COOKIES] Loaded {len(raw)} cookies from yad2_cookies.json ✓")
                return session
            except Exception as e:
                print(f"  [COOKIES] Could not load yad2_cookies.json: {e}")

        # Priority 2: browser_cookie3 — reads cookies directly from Chrome's store
        try:
            import browser_cookie3
            jar = browser_cookie3.chrome(domain_name="yad2.co.il")
            count = 0
            for cookie in jar:
                session.cookies.set(cookie.name, cookie.value, domain=cookie.domain)
                count += 1
            if count > 0:
                print(f"  [COOKIES] Loaded {count} cookies from Chrome via browser_cookie3 ✓")
                return session
            else:
                print("  [COOKIES] browser_cookie3 found no Yad2 cookies in Chrome.")
        except ImportError:
            print("  [COOKIES] browser_cookie3 not installed.")
        except Exception as e:
            print(f"  [COOKIES] browser_cookie3 error: {e}")

        print("  [COOKIES] No cookies available. Run: python scripts/setup_yad2_session.py")
        return session  # Return session without cookies; requests will still be attempted

    # ------------------------------------------------------------------
    # Attempt 2b: Raw HTML request using cookies (no browser needed)
    # ------------------------------------------------------------------
    def _fetch_via_cookie_request(self, search_url: str, label: str, session: requests.Session) -> List[Dict]:
        """
        Makes a plain HTTP GET to the Yad2 search page with real cookies.
        If ShieldSquare cookies are present, this returns the real HTML
        without triggering the CAPTCHA page.
        """
        try:
            resp = session.get(search_url, timeout=20)
            print(f"  [COOKIE-REQ] HTTP {resp.status_code} for [{label}]")

            if resp.status_code != 200:
                return None

            # If we got the CAPTCHA page instead of real results, bail out
            if "ShieldSquare" in resp.text or "Are you for real" in resp.text:
                print(f"  [COOKIE-REQ] Got CAPTCHA page — cookies may be stale.")
                print(f"  [TIP] Re-run: python scripts/setup_yad2_session.py")
                return None

            soup = BeautifulSoup(resp.text, "html.parser")

            cards = soup.find_all("div", class_=lambda c: c and ("feed-item" in c or "feed_item" in c))
            if not cards:
                cards = soup.find_all("div", attrs={"data-testid": re.compile(r"feed-item|feed_item")})
            if not cards:
                cards = soup.find_all("div", class_=re.compile(r"item-card|item_card"))

            print(f"  [COOKIE-REQ] Found {len(cards)} listing elements.")
            if not cards:
                print(f"  [COOKIE-REQ] No cards found. The page may use client-side rendering (JS required).")
                return None

            listings = []
            for index, card in enumerate(cards):
                parsed = self._parse_card(card, index + 1, label)
                if parsed:
                    listings.append(parsed)

            print(f"  [COOKIE-REQ] Extracted {len(listings)} listings from [{label}].")
            return listings

        except Exception as e:
            print(f"  [COOKIE-REQ] Error: {e}")
            return None

    # ------------------------------------------------------------------
    # Attempt 1: Direct API call
    # ------------------------------------------------------------------
    def _fetch_via_api(self, params: Dict, label: str, session: requests.Session = None) -> List[Dict]:
        """
        Hits the Yad2 internal JSON API with the same query parameters as
        the user's search URL. Returns a list of matching listings, or None
        if the API call fails so the caller can try the browser fallback.
        """

        try:
            print(f"  Trying Yad2 API for [{label}]...")
            resp = None
            for endpoint in YAD2_API_CANDIDATES:
                try:
                    requester = session if session else requests
                    r = requester.get(endpoint, params=params, headers=API_HEADERS, timeout=20)
                    print(f"  [API] {endpoint} → HTTP {r.status_code}")
                    if r.status_code == 200:
                        resp = r
                        break
                except Exception as e:
                    print(f"  [API] {endpoint} → Error: {e}")

            if resp is None:
                print(f"  [API] All endpoints failed — falling back to browser.")
                return None

            data = resp.json()

            # Navigate the response envelope
            feed_items = (
                data.get("data", {})
                    .get("feed", {})
                    .get("feed_items", [])
            )

            if not feed_items:
                print(f"  [API] Response OK but no feed_items found. Raw keys: {list(data.keys())}")
                return None

            print(f"  [API] Received {len(feed_items)} items from API.")

            listings = []
            for index, item in enumerate(feed_items):
                # Skip non-listing rows (ads, banners etc. — they lack an id)
                if not item.get("id"):
                    continue

                parsed = self._parse_api_item(item, index + 1, label)
                if parsed:
                    listings.append(parsed)

            print(f"  [API] Extracted {len(listings)} matching listings from [{label}].")
            return listings

        except Exception as e:
            print(f"  [API] Error: {e} — falling back to browser.")
            return None

    # ------------------------------------------------------------------
    # Parse one API JSON item
    # ------------------------------------------------------------------
    def _parse_api_item(self, item: Dict, index: int, label: str) -> Dict:
        # Flatten all text for keyword and date checks
        text_parts = [
            str(item.get("title_1", "")),
            str(item.get("title_2", "")),
            str(item.get("info_text", "")),
            str(item.get("city_text", "")),
            str(item.get("neighborhood", "")),
            str(item.get("street", "")),
        ]
        text_content = " ".join(text_parts)

        # 1. 24-hour check
        date_str = item.get("date_added", "") or item.get("updated_at", "")
        if not self._api_item_is_recent(date_str, index):
            return None

        # 2. Exclusion keywords (still useful — e.g. למכירה appearing in description)
        exclusions = self.criteria.get("excluded_keywords", [])
        for exc in exclusions:
            if exc in text_content:
                print(f"    - Item #{index} skipped: Contains excluded keyword '{exc}'")
                return None

        # NOTE: No ממ"ד check needed — shelter=1 in the URL guarantees it server-side.

        # 3. Price check
        price = None
        raw_price = item.get("price")
        if raw_price:
            try:
                price = float(str(raw_price).replace(",", "").strip())
            except ValueError:
                pass

        min_p = self.criteria.get("min_price", 5000)
        max_p = self.criteria.get("max_price", 10000)
        if price is not None and (price < min_p or price > max_p):
            print(f"    - Item #{index} skipped: Price {int(price):,} ₪ outside range")
            return None

        # 4. Rooms check
        rooms = None
        raw_rooms = item.get("rooms")
        if raw_rooms:
            try:
                rooms = float(str(raw_rooms))
            except ValueError:
                pass

        min_r = self.criteria.get("min_rooms", 3.0)
        max_r = self.criteria.get("max_rooms", 5.0)
        if rooms is not None and (rooms < min_r or rooms > max_r):
            print(f"    - Item #{index} skipped: Rooms ({rooms}) outside range")
            return None

        # 5. Build URL
        link_token = item.get("link_token", "")
        item_id = str(item.get("id", ""))
        if link_token:
            item_url = f"https://www.yad2.co.il/item/{link_token}"
        elif item_id:
            item_url = f"https://www.yad2.co.il/item/{item_id}"
        else:
            item_url = "https://www.yad2.co.il/"

        # 6. Build title
        price_str = f"{int(price):,} ₪" if price else "Price Unspecified"
        rooms_str = f"{rooms} Rooms" if rooms else "Rooms Unspecified"
        address = f"{item.get('street', '')} {item.get('house_num', '')}, {item.get('neighborhood', '')}, {item.get('city_text', '')}".strip(", ")
        title = f"[Yad2 – {label}] {price_str} | {rooms_str} | {address}"

        print(f"    + Item #{index} MATCHED! [{label}] {address} | {price_str}")

        return {
            "id": f"yad2_{item_id or hashlib.md5(text_content.encode()).hexdigest()[:12]}",
            "url": item_url,
            "title": title,
            "price": price,
            "rooms": rooms,
            "source": f"Yad2 – {label}",
            "raw_text": text_content,
        }

    # ------------------------------------------------------------------
    # 24-hour check for API items (uses ISO date string from API)
    # ------------------------------------------------------------------
    def _api_item_is_recent(self, date_str: str, index: int) -> bool:
        if not date_str:
            return True  # No date info — don't discard
        try:
            # Yad2 API returns dates like "2025-05-27T18:00:00" or "27/05/2025"
            for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d", "%d/%m/%Y"):
                try:
                    listing_dt = datetime.strptime(date_str[:19], fmt)
                    cutoff = datetime.now() - timedelta(hours=24)
                    if listing_dt < cutoff:
                        print(f"    - Item #{index} skipped: Older than 24 hours ({date_str})")
                        return False
                    return True
                except ValueError:
                    continue
        except Exception:
            pass
        return True  # Unparseable date — don't discard

    # ------------------------------------------------------------------
    # Attempt 2: Stealth browser fallback
    # ------------------------------------------------------------------
    def _fetch_via_browser(self, browser, search_url: str, label: str) -> List[Dict]:
        """
        Launches the user's real Google Chrome installation with a dedicated
        persistent profile. This bypasses ShieldSquare (Radware Bot Manager)
        because:
          - Real Chrome has a different TLS fingerprint than Playwright's Chromium
          - A persistent profile accumulates real cookies/history over time
          - No automation flags are set in the Chrome binary itself
        """
        # Dedicated profile dir stored alongside the project
        profile_dir = Path(__file__).resolve().parent.parent / "yad2_chrome_profile"
        profile_dir.mkdir(exist_ok=True)

        # sync_playwright() cannot be called inside an asyncio event loop.
        # Running it in a separate thread sidesteps that restriction cleanly.
        listings = []
        errors = []

        def _run():
            with sync_playwright() as pw:
                context = None

                for attempt, kwargs in [
                    ("Google Chrome", {"channel": "chrome"}),
                    ("Chromium", {}),
                ]:
                    try:
                        context = pw.chromium.launch_persistent_context(
                            str(profile_dir),
                            headless=False,
                            viewport={"width": 1280, "height": 900},
                            user_agent=(
                                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                                "AppleWebKit/537.36 (KHTML, like Gecko) "
                                "Chrome/122.0.0.0 Safari/537.36"
                            ),
                            args=["--disable-blink-features=AutomationControlled"],
                            **kwargs,
                        )
                        print(f"  [BROWSER] Launched {attempt} with persistent profile.")
                        break
                    except Exception as e:
                        print(f"  [BROWSER] {attempt} unavailable: {e}")
                        context = None

                if context is None:
                    errors.append("Could not launch any browser.")
                    return

                context.add_init_script("""
                    Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
                """)

                page = context.new_page()
                try:
                    print(f"  [BROWSER] Navigating to {search_url}")
                    page.goto(search_url, wait_until="load", timeout=45000)
                    time.sleep(random.uniform(5.0, 8.0))

                    page_title = page.title()
                    print(f"  [BROWSER] Page title: '{page_title}'")

                    if any(kw in page_title for kw in ["Captcha", "ShieldSquare", "Are you for real", "robot"]):
                        print(f"  [BROWSER] Still hitting CAPTCHA. Skipping [{label}].")
                        print(f"  [TIP] Open Chrome normally, visit https://www.yad2.co.il once,")
                        print(f"        then re-run the agent. The profile will cache the session.")
                        return

                    page.evaluate("window.scrollBy(0, window.innerHeight * 0.5)")
                    time.sleep(random.uniform(2.0, 3.5))
                    page.evaluate("window.scrollBy(0, window.innerHeight * 0.5)")
                    time.sleep(random.uniform(1.5, 2.5))

                    html = page.content()
                    soup = BeautifulSoup(html, "html.parser")

                    cards = soup.find_all("div", class_=lambda c: c and ("feed-item" in c or "feed_item" in c))
                    if not cards:
                        cards = soup.find_all("div", attrs={"data-testid": re.compile(r"feed-item|feed_item")})
                    if not cards:
                        cards = soup.find_all("div", class_=re.compile(r"item-card|item_card"))

                    print(f"  [BROWSER] Found {len(cards)} listing elements.")

                    for index, card in enumerate(cards):
                        parsed = self._parse_card(card, index + 1, label)
                        if parsed:
                            listings.append(parsed)

                    print(f"  [BROWSER] Extracted {len(listings)} listings from [{label}].")

                except Exception as e:
                    errors.append(str(e))
                    print(f"  [BROWSER] Error: {e}")
                finally:
                    context.close()

        thread = threading.Thread(target=_run, daemon=True)
        thread.start()
        thread.join(timeout=120)  # 2-minute hard timeout per city

        if errors:
            print(f"  [BROWSER] Encountered errors: {errors}")

        return listings

    # ------------------------------------------------------------------
    # Browser card parser (fallback path)
    # ------------------------------------------------------------------
    def _is_within_24_hours(self, text: str) -> bool:
        if "היום" in text or "אתמול" in text or "לפני" in text:
            return True
        date_pattern = r'\b(\d{2})/(\d{2})/(\d{4})\b'
        matches = re.findall(date_pattern, text)
        if matches:
            for d, m, y in matches:
                try:
                    listing_date = datetime(int(y), int(m), int(d)).date()
                    today = datetime.now().date()
                    yesterday = today - timedelta(days=1)
                    if listing_date >= yesterday:
                        return True
                except ValueError:
                    pass
            return False
        return True

    def _parse_card(self, card, card_index: int, label: str = "Yad2") -> Dict:
        card_text = card.get_text(" ", strip=True)
        if not card_text:
            return None

        if not self._is_within_24_hours(card_text):
            print(f"    - Card #{card_index} skipped: Older than 24 hours")
            return None

        exclusions = self.criteria.get("excluded_keywords", [])
        for exc in exclusions:
            if exc in card_text:
                print(f"    - Card #{card_index} skipped: Contains excluded keyword '{exc}'")
                return None

        # NOTE: No ממ"ד check — shelter=1 in the URL handles this server-side.

        price = self._extract_price(card_text)
        min_p = self.criteria.get("min_price", 5000)
        max_p = self.criteria.get("max_price", 10000)
        if price is not None and (price < min_p or price > max_p):
            print(f"    - Card #{card_index} skipped: Price {int(price):,} ₪ outside range")
            return None

        rooms = self._extract_rooms(card_text)
        min_r = self.criteria.get("min_rooms", 3.0)
        max_r = self.criteria.get("max_rooms", 5.0)
        if rooms is not None and (rooms < min_r or rooms > max_r):
            print(f"    - Card #{card_index} skipped: Rooms ({rooms}) outside range")
            return None

        listing_id = card.get("id") or card.get("data-id")
        if not listing_id:
            listing_id = f"yad2_{hashlib.md5(card_text.encode()).hexdigest()[:16]}"
        else:
            listing_id = f"yad2_{listing_id.replace('feed_item_', '')}"

        link_elem = card.find("a", href=True)
        item_url = "https://www.yad2.co.il/"
        if link_elem:
            href = link_elem["href"]
            item_url = f"https://www.yad2.co.il{href}" if href.startswith("/") else href
        item_url = item_url.split("?")[0]

        snippet = card_text[:60].replace("\n", " ") + "..."
        price_str = f"{int(price):,} ₪" if price else "Price Unspecified"
        rooms_str = f"{rooms} Rooms" if rooms else "Rooms Unspecified"
        title = f"[Yad2 – {label}] {price_str} | {rooms_str} | {snippet}"

        print(f"    + Card #{card_index} MATCHED! [{label}] {snippet}")

        return {
            "id": listing_id,
            "url": item_url,
            "title": title,
            "price": price,
            "rooms": rooms,
            "source": f"Yad2 – {label}",
            "raw_text": card_text,
        }

    def _extract_price(self, text: str) -> float:
        cleaned = text.replace(",", "")
        matches = re.findall(r'\b([5-9]\d{3}|10000)\b', cleaned)
        return float(matches[0]) if matches else None

    def _extract_rooms(self, text: str) -> float:
        match = re.search(r'(\b[3-5](?:\.5)?\b)\s*(?:חדרים|חדש?|חד\b)', text)
        return float(match.group(1)) if match else None
