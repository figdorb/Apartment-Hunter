"""
mcp_server.py — MCP Server for all Skills
==========================================
Exposes the four automatable skills as MCP (Model Context Protocol) tools.
SessionSetupSkill is NOT exposed — it is interactive-only.

Both Antigravity and Claude Desktop discover tools through this server.
Register it in each platform's config (see README.md) and both will see
the same set of tools without any code duplication.

Run directly to test:
    python mcp_server.py

Or register in:
    - Antigravity: via plugin.json mcpServers entry
    - Claude Desktop: via claude_desktop_config.json mcpServers entry
"""
import sys
from pathlib import Path

# Ensure skills are importable
sys.path.insert(0, str(Path(__file__).resolve().parent))

from mcp.server.fastmcp import FastMCP

from web_scraper       import WebScraperSkill
from content_extractor import ContentExtractorSkill
from dedup_store       import DedupStoreSkill
from email_sender      import EmailSenderSkill


mcp = FastMCP(
    name="apartment-agent-skills",
    instructions=(
        "This server exposes four reusable skills: web_scraper, content_extractor, "
        "dedup_store, and email_sender. "
        "Use them together to build data-gathering agents that fetch content from "
        "websites, extract structured records, avoid duplicates, and deliver results "
        "by email. Each tool accepts a single JSON object of inputs and returns a "
        "JSON object with at minimum {'ok': bool}."
    ),
)


# ---------------------------------------------------------------------------
# Register each skill as an MCP tool
# ---------------------------------------------------------------------------

_web_scraper       = WebScraperSkill()
_content_extractor = ContentExtractorSkill()
_dedup_store       = DedupStoreSkill()
_email_sender      = EmailSenderSkill()


@mcp.tool(
    name=_web_scraper.name,
    description=_web_scraper.description,
)
def web_scraper(inputs: dict) -> dict:
    """
    Fetch raw HTML or JSON from a URL using layered strategies.

    Strategies (tried in order for 'auto'):
      1. http          — plain GET with browser-like headers
      2. http_cookies  — GET with cookies loaded from a JSON file
      3. browser       — real Chrome with persistent profile (runs in thread)

    Returns:
      ok, strategy_used, status_code, page_title, elements (list of HTML strings),
      element_count, blocked (bool if CAPTCHA detected), error
    """
    return _web_scraper.run(inputs)


@mcp.tool(
    name=_content_extractor.name,
    description=_content_extractor.description,
)
def content_extractor(inputs: dict) -> dict:
    """
    Parse raw HTML elements into structured records and apply filter rules.

    Extracts per element: id, url, title, price, rooms, source, raw_text
    Filters: min/max price, min/max rooms, required keywords, excluded keywords,
             recency (max_age_hours)

    Returns:
      ok, matched (list of records), rejected_count, rejection_log, error
    """
    return _content_extractor.run(inputs)


@mcp.tool(
    name=_dedup_store.name,
    description=_dedup_store.description,
)
def dedup_store(inputs: dict) -> dict:
    """
    Persistent SQLite deduplication store.

    Operations:
      check      — filter records list to only previously-unseen items
      save       — persist records to the store
      mark_sent  — mark records as delivered (sent=1)

    Returns:
      ok, new_records (for check), duplicate_count (for check),
      rows_affected (for save/mark_sent), error
    """
    return _dedup_store.run(inputs)


@mcp.tool(
    name=_email_sender.name,
    description=_email_sender.description,
)
def email_sender(inputs: dict) -> dict:
    """
    Render a list of structured records into a branded HTML digest email
    and deliver it via Gmail SMTP.

    Supports fully configurable templates (title, subtitle, colors, button labels).
    Sends a 'nothing found' email if records list is empty.

    Returns:
      ok, subject, recipient, records_sent, error
    """
    return _email_sender.run(inputs)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    print("Starting MCP server: apartment-agent-skills")
    print("Tools registered:")
    for skill in [_web_scraper, _content_extractor, _dedup_store, _email_sender]:
        print(f"  • {skill.name}")
    print()
    mcp.run()
