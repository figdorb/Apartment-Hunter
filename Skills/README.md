# Skills — Reusable Agent Skills

A self-contained Python package of reusable skills for building data-gathering agents.
**Zero dependency on the apartment hunting agent** — works independently as standalone scripts,
MCP tools in Antigravity, or MCP tools in Claude Desktop.

## Skills

| File | MCP Tool Name | Description |
|---|---|---|
| `web_scraper.py` | `web_scraper` | Fetch HTML from any URL — plain HTTP, cookies, or real Chrome |
| `content_extractor.py` | `content_extractor` | Parse HTML → structured records with filter rules |
| `dedup_store.py` | `dedup_store` | SQLite deduplication — track seen/sent items across runs |
| `email_sender.py` | `email_sender` | Branded HTML digest via Gmail SMTP |
| `session_setup.py` | *(CLI only)* | One-time interactive session — saves cookies for web_scraper |
| `mcp_server.py` | — | FastMCP server exposing the 4 tools above |

## Unified Interface

Every skill shares the same contract:

```python
result = skill.run(inputs: dict) -> dict
# result always contains: {"ok": bool, ...fields}
# on error:               {"ok": False, "error": "..."}
```

## Install Dependencies

```powershell
cd "c:\Users\<you>\OneDrive\Documents\Antigravity\Skills"
pip install -r requirements.txt
```

## Platform Registration

### Antigravity
Copy the plugin to the Antigravity plugins directory:
```powershell
xcopy /E /I "c:\Users\<you>\OneDrive\Documents\Antigravity\Skills" "C:\Users\<you>\.gemini\config\plugins\apartment-skills"
```
Or create a symlink so changes take effect immediately:
```powershell
New-Item -ItemType Junction -Path "C:\Users\<you>\.gemini\config\plugins\apartment-skills" -Target "c:\Users\<you>\OneDrive\Documents\Antigravity\Skills"
```
Then restart Antigravity. The tools will appear as `apartment-agent-skills/web_scraper` etc.

### Claude Desktop
Add to `C:\Users\<you>\AppData\Roaming\Claude\claude_desktop_config.json`:
```json
{
  "mcpServers": {
    "apartment-agent-skills": {
      "command": "python",
      "args": ["c:/Users/<you>/OneDrive/Documents/Antigravity/Skills/mcp_server.py"]
    }
  }
}
```
Restart Claude Desktop. The tools will appear in Claude's tool palette.

## One-Time Session Setup

For bot-protected sites (Yad2, Facebook), run once to save cookies:

```powershell
# Yad2
python session_setup.py --url https://www.yad2.co.il --output yad2_cookies.json

# Facebook
python session_setup.py --url https://www.facebook.com --output fb_cookies.json
```

Pass the output file path as `cookies_file` to `web_scraper`.

## Example: Full Pipeline

```python
from web_scraper       import WebScraperSkill
from content_extractor import ContentExtractorSkill
from dedup_store       import DedupStoreSkill
from email_sender      import EmailSenderSkill

# 1. Fetch
scrape = WebScraperSkill().run({
    "url": "https://www.yad2.co.il/realestate/rent/jerusalem-area?...",
    "cookies_file": "yad2_cookies.json",
    "selectors": ["div.feed-item", "div[data-testid*='feed-item']"],
})

# 2. Extract & filter
extract = ContentExtractorSkill().run({
    "elements": scrape["elements"],
    "source_label": "Yad2 – Jerusalem",
    "filters": {
        "min_price": 5000, "max_price": 10000,
        "min_rooms": 3,    "max_rooms": 5,
        "max_age_hours": 24,
    },
})

# 3. Deduplicate
dedup = DedupStoreSkill().run({
    "operation": "check",
    "records": extract["matched"],
})
new_records = dedup["new_records"]

# 4. Save & email
if new_records:
    DedupStoreSkill().run({"operation": "save",       "records": new_records})
    EmailSenderSkill().run({
        "records":   new_records,
        "recipient": "you@gmail.com",
        "smtp":      {"sender_email": "bot@gmail.com", "app_password": "xxxx"},
        "template":  {"title": "Apartment Digest", "source_colors": {"Yad2": "#f57c00"}},
    })
    DedupStoreSkill().run({"operation": "mark_sent",  "records": new_records})
```

## File Structure

```
Skills/
├── base.py              — Abstract Skill class (shared interface)
├── web_scraper.py       — Skill 1
├── content_extractor.py — Skill 2
├── dedup_store.py       — Skill 3
├── email_sender.py      — Skill 4
├── session_setup.py     — Skill 5 (CLI only)
├── mcp_server.py        — FastMCP server
├── requirements.txt     — Python dependencies
├── plugin.json          — Antigravity plugin descriptor
└── README.md            — This file
```
