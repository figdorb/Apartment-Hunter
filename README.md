# 🏠 Apartment Hunter Agent

An automated apartment hunting agent that scrapes **Yad2** and **Facebook Groups**
for rental listings matching your criteria, deduplicates results across runs, and
delivers a daily HTML digest to your email.

Built for the Israeli rental market (Jerusalem / Modi'in), but the architecture is
generic enough to adapt to any city or real-estate platform.

---

## Features

- 🔍 **Yad2 scraping** — uses your exact search URL with filters (price, rooms, shelter/mamad)
- 👥 **Facebook Group scraping** — monitors multiple groups simultaneously
- 🛡️ **Anti-bot bypass** — layered strategy: direct API → cookie-authenticated requests → real Chrome with persistent profile
- 🔁 **Deduplication** — SQLite database ensures you never see the same listing twice
- 📧 **HTML email digest** — branded, card-based email with clickable links to each listing
- 🧩 **Reusable Skills** — all core capabilities are extracted as standalone MCP tools, usable from Claude Desktop or Antigravity

---

## Project Structure

```
Apartment-Hunter/
├── main.py                  — Orchestrator: runs scrapers, deduplicates, sends email
├── config.py                — Loads .env and criteria.json
├── database.py              — SQLite deduplication store
├── notifier.py              — HTML email builder + Gmail SMTP sender
├── criteria.json            — Your search criteria (cities, price, rooms, keywords)
├── run_agent.bat            — One-click runner (Windows)
├── requirements.txt         — Python dependencies
│
├── scrapers/
│   ├── base.py              — Abstract scraper interface
│   ├── yad2.py              — Yad2 scraper (API + browser fallback)
│   └── facebook.py          — Facebook group scraper
│
└── scripts/
    ├── setup_session.py         — One-time Facebook cookie login
    └── setup_yad2_session.py    — One-time Yad2 CAPTCHA bypass

Skills/                      — Standalone reusable MCP tools (see Skills/README.md)
├── web_scraper.py
├── content_extractor.py
├── dedup_store.py
├── email_sender.py
├── session_setup.py
└── mcp_server.py
```

---

## Quick Start

### 1. Clone the repo

```bash
git clone https://github.com/YOUR_USERNAME/Apartment-Hunter.git
cd Apartment-Hunter
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
playwright install chromium
```

### 3. Configure your credentials

Copy the example env file and fill in your details:

```bash
cp .env.example .env
```

Edit `.env`:

```env
SENDER_EMAIL=your-gmail@gmail.com
EMAIL_APP_PASSWORD=your-gmail-app-password
PLAYWRIGHT_HEADLESS=True
```

> **Getting a Gmail App Password:**
> Go to [Google Account → Security → 2-Step Verification → App Passwords](https://myaccount.google.com/apppasswords).
> Create a new app password for "Mail". Use that 16-character code here — NOT your Gmail login password.

### 4. Configure your search criteria

Edit `criteria.json` to match what you're looking for:

```json
{
  "cities":             ["ירושלים", "מודיעין"],
  "min_price":          5000,
  "max_price":          10000,
  "min_rooms":          3.0,
  "max_rooms":          5.0,
  "required_keywords":  ["ממד", "ממ\"ד"],
  "excluded_keywords":  ["מקלט", "ממק", "למכירה"],
  "yad2_urls": [
    {
      "label": "Jerusalem",
      "url": "https://www.yad2.co.il/realestate/rent/jerusalem-area?minPrice=5000&maxPrice=10000&minRooms=3&maxRooms=5&shelter=1&area=7&city=3000"
    }
  ],
  "facebook_groups": [
    "https://www.facebook.com/groups/YOUR_GROUP_ID/"
  ],
  "recipient_email": "your-email@gmail.com"
}
```

> **Tip:** Get your Yad2 URL by running a search on yad2.co.il with your filters and copying the URL from the browser.

### 5. Set up sessions (one-time)

**Facebook** — you need to save a logged-in session so the agent can read group posts:
```bash
python scripts/setup_session.py
```
A browser will open. Log in to Facebook, then press ENTER in the terminal.

**Yad2** — if the agent hits a CAPTCHA (ShieldSquare):
```bash
python scripts/setup_yad2_session.py
```
A browser will open Yad2. Wait for listings to load, then press ENTER.

### 6. Run the agent

```bash
python main.py
# or on Windows:
run_agent.bat
```

Force an email even if there are no new listings (useful for testing):
```bash
python main.py --force-email
```

---

## Scheduling (Daily Runs)

### Windows Task Scheduler
1. Open Task Scheduler → Create Basic Task
2. Trigger: Daily at your preferred time
3. Action: Start a program → `python` → Arguments: `main.py` → Start in: your project folder

### Linux / macOS (cron)
```cron
0 8 * * * cd /path/to/Apartment-Hunter && python main.py
```

---

## How the Anti-Bot Bypass Works

Yad2 uses **ShieldSquare/Radware Bot Manager**, which detects automated browsers.
The agent uses a layered approach:

1. **Direct API call** — fastest, works if ShieldSquare isn't active
2. **Cookie-authenticated HTTP request** — uses cookies saved from a real browser session
3. **Real Chrome with persistent profile** — launches your actual installed Chrome browser
   with a saved profile directory so it looks like a returning human user

The `setup_yad2_session.py` script handles the one-time human authentication step.
Cookies typically stay valid for 1–2 weeks.

---

## Reusable Skills (MCP Tools)

The `Skills/` folder contains standalone versions of each capability, exposed
as MCP (Model Context Protocol) tools. These work in both **Antigravity** and
**Claude Desktop** without any modification.

See [Skills/README.md](Skills/README.md) for setup instructions.

---

## Requirements

- Python 3.9+
- Google Chrome installed (for the browser fallback strategy)
- Gmail account with App Passwords enabled
- Active Facebook account (for Facebook group scraping)

---

## Contributing

Pull requests welcome. If you adapt this for a different city or platform,
consider opening a PR to add your `criteria.json` as an example.

---

## License

MIT License — see [LICENSE](LICENSE) for details.
