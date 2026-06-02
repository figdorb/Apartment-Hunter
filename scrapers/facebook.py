import re
import time
import random
import hashlib
from datetime import datetime, timedelta
from typing import List, Dict
from bs4 import BeautifulSoup
from scrapers.base import BaseScraper
from config import COOKIES_PATH, PLAYWRIGHT_HEADLESS

class FacebookScraper(BaseScraper):
    """
    Facebook Group Scraper.
    Loads session cookies to bypass login, scroll-reads posts,
    applies strict keyword filters (Mamad), and parses prices/rooms.
    Only extracts posts from the last 24 hours.
    """
    
    def __init__(self, criteria: Dict):
        super().__init__(criteria)
        self.cookies_exist = COOKIES_PATH.exists()
        
    def fetch_listings(self, browser) -> List[Dict]:
        """
        Fetches listings from the configured Facebook groups.
        """
        if not self.cookies_exist:
            print(f"Warning: Facebook cookies not found at {COOKIES_PATH}.")
            print("Please run 'python scripts/setup_session.py' first to authenticate.")
            return []

        listings = []
        
        # Open a new context with the saved session cookies
        print("Initializing Facebook scraper context...")
        context = browser.new_context(
            storage_state=str(COOKIES_PATH),
            viewport={"width": 1280, "height": 800},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        
        page = context.new_page()
        
        for group_url in self.criteria.get("facebook_groups", []):
            try:
                print(f"Scraping Facebook Group: {group_url}")
                # Use wait_until="load" instead of "networkidle" because Facebook streams telemetry endlessly
                page.goto(group_url, wait_until="load", timeout=30000)
                
                # Human-like delay after navigation
                time.sleep(random.uniform(3.0, 5.0))
                
                # Perform a couple of human-like scrolls to load dynamic content
                for i in range(2):
                    page.evaluate("window.scrollBy(0, window.innerHeight * 0.8)")
                    print(f"  Scrolling feed... ({i+1}/2)")
                    time.sleep(random.uniform(2.5, 4.0))
                
                # Extract page source for parsing
                html = page.content()
                soup = BeautifulSoup(html, "html.parser")
                
                # Stage 1: Find all div elements with role="article"
                all_articles = soup.find_all("div", attrs={"role": "article"})
                
                # Stage 2: Keep only articles that contain a genuine post permalink link.
                # Real Facebook posts always have a clickable timestamp anchor that links to the post URL.
                # Story bubbles, sponsored blocks, and sidebars do NOT have these links.
                def has_post_link(article):
                    for a in article.find_all("a", href=True):
                        href = a["href"]
                        if any(sig in href for sig in ["/posts/", "/permalink/", "story_fbid=", "?id="]):
                            return True
                    return False
                
                articles = [a for a in all_articles if has_post_link(a)]
                
                print(f"  Found {len(all_articles)} role=article elements → {len(articles)} confirmed post cards (with permalink links).")

                
                group_listings_count = 0
                for index, article in enumerate(articles):
                    parsed = self._parse_article(article, group_url, index + 1)
                    if parsed:
                        listings.append(parsed)
                        group_listings_count += 1
                        
                print(f"  Successfully extracted {group_listings_count} matching listings from this group.")
                
                # Random delay between groups to emulate human browsing
                time.sleep(random.uniform(4.0, 7.0))
                
            except Exception as e:
                print(f"Error scraping Facebook group {group_url}: {e}")
                
        # Close the context to clean up
        context.close()
        return listings

    def _is_within_24_hours(self, article, post_index: int) -> bool:
        """Checks if a Facebook post is within the last 24 hours."""
        # 1. Gather all small text snippets (links and spans) inside the article which usually hold the timestamp
        candidates = []
        for elem in article.find_all(["a", "span"]):
            txt = elem.get_text(" ", strip=True)
            if txt and len(txt) < 30:
                candidates.append(txt)
                
        # 2. Check for explicit relative time indicators that are older than 24 hours
        old_relative_regexes = [
            r'\b([2-9]|\d{2,})d\b',                        # 2d, 3d, etc. (relative days)
            r'\b([1-9]|\d{2,})w\b',                        # 1w, 2w, etc. (relative weeks)
            r'\b([1-9]|\d{2,})y\b',                        # 1y, etc. (relative years)
            r'\b([2-9]|\d{2,})\s*(?:days?|weeks?|months?|years?)\s*(?:ago)?\b',
            r'\b([2-9]|\d{2,})\s*(?:ימים|שבועות|חודשים|שנים)\b',
            r'\bיומיים\b',                                  # 2 days (Hebrew)
            r'\bשלשום\b',                                   # 3 days ago (Hebrew)
            r'\bלפני\s*(?:יומיים|שבוע|חודש|שנה)\b'
        ]
        
        for cand in candidates:
            for pattern in old_relative_regexes:
                if re.search(pattern, cand, re.IGNORECASE):
                    print(f"    - Post #{post_index} skipped: Older than 24 hours (found relative time: '{cand}')")
                    return False
                     
        # 3. Check for explicit calendar dates (older than today and yesterday)
        today = datetime.now()
        
        old_dates = []
        months_english = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
        months_hebrew = ["ינואר", "פברואר", "מרץ", "אפריל", "מאי", "יוני", "יולי", "אוגוסט", "ספטמבר", "אוקטובר", "נובמבר", "דצמבר"]
        
        for i in range(2, 30):
            past_day = today - timedelta(days=i)
            day_num = past_day.day
            month_idx = past_day.month - 1
            
            # Formats like: "May 23", "23 May", "23 במאי", "23/5", "23.5"
            old_dates.append(f"{months_english[month_idx]} {day_num}")
            old_dates.append(f"{day_num} {months_english[month_idx]}")
            old_dates.append(f"{day_num} ב{months_hebrew[month_idx]}")
            old_dates.append(f"{day_num}/{past_day.month}")
            old_dates.append(f"{day_num}.{past_day.month}")
            
        for cand in candidates:
            cand_lower = cand.lower()
            for old_date in old_dates:
                if old_date.lower() in cand_lower:
                    print(f"    - Post #{post_index} skipped: Older than 24 hours (found calendar date: '{cand}')")
                    return False
                    
        return True

    def _parse_article(self, article, group_url: str, post_index: int) -> Dict:
        """
        Parses a single role="article" element.
        Extracts text, checks Mamad and exclusion keywords, parses rooms and price.
        Provides detailed diagnostic prints for skipped items.
        """
        # 1. Extract all text
        text_content = article.get_text(" ", strip=True)
        if not text_content:
            print(f"    - Post #{post_index} skipped: Empty article element (likely a UI shell component)")
            return None
        
        # Minimum content length — real posts are typically much longer than 40 chars
        if len(text_content) < 40:
            print(f"    - Post #{post_index} skipped: Too short to be a real listing ({len(text_content)} chars: '{text_content[:40]}')")
            return None
            
        # 2. Enforce 24-hour limit
        if not self._is_within_24_hours(article, post_index):
            return None
        
        # 3. Check exclusions
        exclusions = self.criteria.get("excluded_keywords", [])
        for exc in exclusions:
            if exc in text_content:
                print(f"    - Post #{post_index} skipped: Contains excluded keyword '{exc}'")
                return None
        
        # 4. Check for mandatory keywords (Mamad)
        required = self.criteria.get("required_keywords", [])
        has_required = False
        for req in required:
            if req.lower() in text_content.lower():
                negatives = ["ללא", "בלי", "אין", "לא ממד", "לא ממ\"ד"]
                is_negative = False
                for neg in negatives:
                    if f"{neg} {req}" in text_content or f"{neg}  {req}" in text_content:
                        is_negative = True
                        break
                if not is_negative:
                    has_required = True
                    break
        
        if not has_required:
            print(f"    - Post #{post_index} skipped: Missing required Mamad keywords ('ממד' / 'ממ\"ד')")
            return None
            
        # 5. Extract Price
        price = self._extract_price(text_content)
        min_p = self.criteria.get("min_price", 5000)
        max_p = self.criteria.get("max_price", 10000)
        
        if price is not None:
            if price < min_p or price > max_p:
                print(f"    - Post #{post_index} skipped: Price {int(price):,} ₪ outside range ({min_p}-{max_p} ₪)")
                return None

        # 6. Extract Room Count
        rooms = self._extract_rooms(text_content)
        min_r = self.criteria.get("min_rooms", 3.0)
        max_r = self.criteria.get("max_rooms", 5.0)
        
        if rooms is not None:
            if rooms < min_r or rooms > max_r:
                print(f"    - Post #{post_index} skipped: Rooms ({rooms}) outside range ({min_r}-{max_r})")
                return None
        
        # 7. Find post URL
        post_url = self._extract_post_url(article, group_url)
        
        # 8. Generate a unique ID based on the post URL or text hash
        unique_hash = hashlib.md5(text_content.encode("utf-8")).hexdigest()
        post_id = f"fb_{unique_hash[:16]}"
        if post_url and "/posts/" in post_url:
            match = re.search(r'/posts/(\d+)', post_url)
            if match:
                post_id = f"fb_{match.group(1)}"
        
        # Format a short descriptive title
        short_title = text_content[:60].replace("\n", " ") + "..."
        price_str = f"{int(price):,} ₪" if price else "Price Unspecified"
        rooms_str = f"{rooms} Rooms" if rooms else "Rooms Unspecified"
        
        title = f"[FB Group] {price_str} | {rooms_str} | {short_title}"
        print(f"    + Post #{post_index} MATCHED! Address/Snippet: {short_title}")
        
        return {
            "id": post_id,
            "url": post_url or group_url,
            "title": title,
            "price": price,
            "rooms": rooms,
            "source": "Facebook Group",
            "raw_text": text_content
        }

    def _extract_price(self, text: str) -> float:
        cleaned = text.replace(",", "")
        thousand_word_pattern = r'(\d+(?:\.\d+)?)\s*(?:אלף|אלפים|k\b|K\b)'
        thousand_match = re.search(thousand_word_pattern, cleaned)
        if thousand_match:
            try:
                num = float(thousand_match.group(1))
                if 1 <= num <= 20:
                    return num * 1000.0
            except ValueError:
                pass
                
        digits_pattern = r'\b([5-9]\d{3}|10000)\b'
        digit_matches = re.findall(digits_pattern, cleaned)
        if digit_matches:
            try:
                return float(digit_matches[0])
            except ValueError:
                pass
        return None

    def _extract_rooms(self, text: str) -> float:
        cleaned = text.lower()
        number_map = {
            "שלוש": 3.0, "שלושה": 3.0,
            "ארבע": 4.0, "ארבעה": 4.0,
            "חמש": 5.0, "חמישה": 5.0
        }
        for word, val in number_map.items():
            if f"{word} חדר" in cleaned or f"{word} חד" in cleaned:
                return val
                
        digit_pattern = r'(\b[3-5](?:\.5)?\b)\s*(?:חדרים|חדש?|חד\b)'
        match = re.search(digit_pattern, cleaned)
        if match:
            try:
                return float(match.group(1))
            except ValueError:
                pass
        return None

    def _extract_post_url(self, article, group_url: str) -> str:
        links = article.find_all("a", href=True)
        for link in links:
            href = link["href"]
            if "/posts/" in href or "/permalink/" in href or "story_fbid=" in href:
                if href.startswith("/"):
                    return f"https://www.facebook.com{href.split('?')[0]}"
                else:
                    return href.split("?")[0]
        return None
