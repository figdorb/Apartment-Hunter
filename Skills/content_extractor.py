"""
content_extractor.py — Content Extractor Skill
================================================
Given a list of raw HTML elements (e.g. from web_scraper), applies
configurable rules to extract structured fields and filter records.

STANDALONE — no imports from any other skill file.
Copy this single file anywhere and it works independently.

What it extracts per element:
    id        — SHA-256 hash of the URL or content
    url       — href from the first matching link
    title     — first heading or first 80 chars of text
    price     — numeric value matched by price_patterns
    rooms     — numeric value matched by rooms_patterns
    source    — value of source_label input
    raw_text  — full plain text (up to snippet_length chars)

Filters applied (all optional):
    min_price / max_price
    min_rooms / max_rooms
    required_keywords   — element must contain at least one
    excluded_keywords   — element must NOT contain any
    max_age_hours       — element must contain a recent date

Unified interface (same across all skills):
    result = ContentExtractorSkill().run(inputs: dict) -> dict
    result always contains {"ok": bool}
"""
import re
import hashlib
from abc import ABC, abstractmethod
from datetime import datetime, timedelta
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
class ContentExtractorSkill(Skill):

    name = "content_extractor"

    description = (
        "Parses raw HTML elements into structured records and applies filter rules. "
        "Extracts price, rooms, URL, and a text snippet from each element. "
        "Supports keyword inclusion/exclusion, numeric range filters, and recency filtering. "
        "Input elements typically come from the web_scraper skill."
    )

    _DEFAULT_PRICE_PATTERNS = [
        r"₪\s*([\d,]+)",
        r"([\d,]+)\s*₪",
        r"([\d,]+)\s*nis",
        r"price[:\s]*([\d,]+)",
    ]

    _DEFAULT_ROOMS_PATTERNS = [
        r"([\d.]+)\s*(?:חד|חדר|rooms?|rm)",
        r"(\d+(?:\.\d+)?)\s*rooms?",
    ]

    _HE_RECENT = ["היום", "אתמול", "לפני"]

    input_schema = {
        "type": "object",
        "required": ["elements", "source_label"],
        "properties": {
            "elements":       {"type": "array",  "items": {"type": "string"},
                               "description": "List of raw HTML strings, one per item to parse."},
            "source_label":   {"type": "string", "description": "Label for this data source, e.g. 'Yad2 – Jerusalem'."},
            "base_url":       {"type": "string", "description": "Base URL for resolving relative links.", "default": ""},
            "price_patterns": {"type": "array",  "items": {"type": "string"},
                               "description": "Regex patterns to match prices (first capture group = number)."},
            "rooms_patterns": {"type": "array",  "items": {"type": "string"},
                               "description": "Regex patterns to match room counts (first capture group = number)."},
            "snippet_length": {"type": "integer","description": "Max chars in raw_text.", "default": 500},
            "filters": {
                "type": "object",
                "properties": {
                    "min_price":         {"type": "number"},
                    "max_price":         {"type": "number"},
                    "min_rooms":         {"type": "number"},
                    "max_rooms":         {"type": "number"},
                    "required_keywords": {"type": "array", "items": {"type": "string"},
                                         "description": "Element must contain AT LEAST ONE of these."},
                    "excluded_keywords": {"type": "array", "items": {"type": "string"},
                                         "description": "Element must NOT contain ANY of these."},
                    "max_age_hours":     {"type": "integer",
                                         "description": "Skip elements with a parseable date older than N hours."},
                },
            },
        },
    }

    output_schema = {
        "type": "object",
        "properties": {
            "ok":             {"type": "boolean"},
            "matched":        {"type": "array",   "description": "Records that passed all filters."},
            "rejected_count": {"type": "integer"},
            "rejection_log":  {"type": "array",   "description": "Rejection reason per filtered element."},
            "error":          {"type": "string"},
        },
    }

    # ------------------------------------------------------------------
    def run(self, inputs: dict) -> dict:
        elements     = inputs.get("elements", [])
        source_label = inputs.get("source_label", "Unknown")
        base_url     = inputs.get("base_url", "")
        price_pats   = inputs.get("price_patterns") or self._DEFAULT_PRICE_PATTERNS
        rooms_pats   = inputs.get("rooms_patterns") or self._DEFAULT_ROOMS_PATTERNS
        snippet_len  = inputs.get("snippet_length", 500)
        filters      = inputs.get("filters", {})

        if not isinstance(elements, list):
            return self.error("'elements' must be a list of HTML strings.")

        matched, rejected_log = [], []

        for index, html in enumerate(elements):
            label = f"Element #{index + 1}"
            try:
                record = self._parse(html, source_label, base_url, price_pats, rooms_pats, snippet_len)
                reason = self._apply_filters(record, filters)
                if reason:
                    rejected_log.append(f"{label}: {reason}")
                else:
                    matched.append(record)
            except Exception as exc:
                rejected_log.append(f"{label}: Parse error — {exc}")

        return self.success(
            matched=matched,
            rejected_count=len(rejected_log),
            rejection_log=rejected_log,
        )

    def _parse(self, html, source_label, base_url, price_pats, rooms_pats, snippet_len) -> dict:
        soup = BeautifulSoup(html, "html.parser")
        text = soup.get_text(separator=" ", strip=True)

        url = ""
        link_tag = soup.find("a", href=True)
        if link_tag:
            href = link_tag["href"]
            url = href if href.startswith("http") else (base_url.rstrip("/") + "/" + href.lstrip("/") if base_url else href)

        unique_string = url or text
        item_id = hashlib.sha256(unique_string.encode("utf-8")).hexdigest()[:16]

        title = ""
        for tag in ["h1", "h2", "h3", "h4"]:
            h = soup.find(tag)
            if h:
                title = h.get_text(strip=True)[:120]
                break
        if not title and link_tag:
            title = link_tag.get_text(strip=True)[:120]
        if not title:
            title = text[:80]

        return {
            "id":       item_id,
            "url":      url,
            "title":    title,
            "price":    self._extract_number(text, price_pats),
            "rooms":    self._extract_number(text, rooms_pats),
            "source":   source_label,
            "raw_text": text[:snippet_len],
        }

    def _apply_filters(self, record: dict, filters: dict) -> Optional[str]:
        text_lower = record["raw_text"].lower()
        price, rooms = record["price"], record["rooms"]

        min_price = filters.get("min_price")
        max_price = filters.get("max_price")
        min_rooms = filters.get("min_rooms")
        max_rooms = filters.get("max_rooms")
        required  = [k.lower() for k in (filters.get("required_keywords") or [])]
        excluded  = [k.lower() for k in (filters.get("excluded_keywords") or [])]
        max_age   = filters.get("max_age_hours")

        if min_price is not None and price is not None and price < min_price:
            return f"Price {price} < min {min_price}"
        if max_price is not None and price is not None and price > max_price:
            return f"Price {price} > max {max_price}"
        if min_rooms is not None and rooms is not None and rooms < min_rooms:
            return f"Rooms {rooms} < min {min_rooms}"
        if max_rooms is not None and rooms is not None and rooms > max_rooms:
            return f"Rooms {rooms} > max {max_rooms}"
        if required and not any(kw in text_lower for kw in required):
            return f"None of required keywords found: {required}"
        for kw in excluded:
            if kw in text_lower:
                return f"Excluded keyword found: '{kw}'"
        if max_age is not None and not self._is_recent(record["raw_text"], max_age):
            return f"Older than {max_age} hours"

        return None

    @staticmethod
    def _extract_number(text: str, patterns: list) -> Optional[float]:
        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                try:
                    return float(match.group(1).replace(",", "").replace(" ", ""))
                except ValueError:
                    continue
        return None

    def _is_recent(self, text: str, max_age_hours: int) -> bool:
        for word in self._HE_RECENT:
            if word in text:
                return True
        cutoff = datetime.now() - timedelta(hours=max_age_hours)
        for pattern, fmt in [(r"\b(\d{2}/\d{2}/\d{4})\b", "%d/%m/%Y"), (r"(\d{4}-\d{2}-\d{2})", "%Y-%m-%d")]:
            for match in re.finditer(pattern, text):
                try:
                    dt = datetime.strptime(match.group(0)[:10], fmt)
                    return dt >= cutoff
                except ValueError:
                    continue
        return True


# ---------------------------------------------------------------------------
# CLI test
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import json
    skill = ContentExtractorSkill()
    sample = """
    <div class="listing-card">
        <h3>4-room apartment in Jerusalem</h3>
        <a href="https://example.com/listing/123">View</a>
        <p>Beautiful 4 room apartment, ₪7,500 per month. Has mamad. Available now.</p>
        <span class="date">היום</span>
    </div>"""
    result = skill.run({
        "elements":     [sample],
        "source_label": "Test Source",
        "filters": {
            "min_price": 5000, "max_price": 10000,
            "min_rooms": 3,    "max_rooms": 5,
            "required_keywords": ["mamad"],
            "max_age_hours": 24,
        },
    })
    print(json.dumps(result, ensure_ascii=False, indent=2))
