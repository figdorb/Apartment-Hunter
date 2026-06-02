import os
import json
from pathlib import Path
from dotenv import load_dotenv

# Set base directory
BASE_DIR = Path(__file__).resolve().parent

# Check for .env file with automatic Windows hidden .txt fallback!
env_path = BASE_DIR / ".env"
if not env_path.exists():
    env_path = BASE_DIR / ".env.txt"

# Load local environment variables
load_dotenv(env_path)

# Email credentials
SENDER_EMAIL = os.getenv("SENDER_EMAIL", "")
EMAIL_APP_PASSWORD = os.getenv("EMAIL_APP_PASSWORD", "")

# Playwright settings
PLAYWRIGHT_HEADLESS = os.getenv("PLAYWRIGHT_HEADLESS", "True").strip().lower() in ("true", "1", "yes")

# Criteria configuration file path
CRITERIA_PATH = BASE_DIR / "criteria.json"

def load_criteria():
    """Loads search criteria from criteria.json."""
    if not CRITERIA_PATH.exists():
        raise FileNotFoundError(f"criteria.json not found at {CRITERIA_PATH}. Please make sure it exists.")
    
    with open(CRITERIA_PATH, "r", encoding="utf-8") as f:
        return json.load(f)

# Global loaded criteria
try:
    CRITERIA = load_criteria()
except Exception as e:
    CRITERIA = {}
    print(f"Warning: Failed to load criteria.json: {e}")

# Paths for sessions and database
COOKIES_PATH = BASE_DIR / "facebook_cookies.json"
DATABASE_PATH = BASE_DIR / "listings.db"
