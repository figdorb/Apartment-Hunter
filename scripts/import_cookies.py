import json
import sys
from pathlib import Path

# Add parent directory to path
sys.path.append(str(Path(__file__).resolve().parent.parent))
from config import COOKIES_PATH

def convert_cookies():
    """
    Reads a standard exported cookie JSON file (e.g. from Cookie-Editor extension)
    and formats it into Playwright's storageState format.
    Handles Windows hidden .txt extension fallbacks and None values in cookie keys.
    """
    base_dir = Path(__file__).resolve().parent.parent
    
    # Check standard path
    raw_cookies_path = base_dir / "raw_cookies.json"
    
    # Fallback 1: Windows saved it as raw_cookies.json.txt
    if not raw_cookies_path.exists():
        raw_cookies_path = base_dir / "raw_cookies.json.txt"
        
    # Fallback 2: Windows saved it as raw_cookies.txt
    if not raw_cookies_path.exists():
        raw_cookies_path = base_dir / "raw_cookies.txt"
    
    print("=" * 60)
    print("FACEBOOK COOKIE CONVERTER")
    print("=" * 60)
    
    if not raw_cookies_path.exists():
        expected_path = base_dir / "raw_cookies.json"
        print(f"[ERROR] Could not find raw cookies file: {expected_path}")
        print("\nPlease follow these simple steps:")
        print("1. In your regular daily Google Chrome/Edge browser, install the extension 'Cookie-Editor'.")
        print("2. Navigate to https://www.facebook.com (where you are already logged in).")
        print("3. Click the Cookie-Editor icon in your extensions toolbar.")
        print("4. Click 'Export' at the bottom right, and select 'JSON'.")
        print(f"5. Create a new file at {expected_path} and paste the clipboard content there.")
        print("6. Run this script again!\n")
        return

    try:
        print(f"Found cookie file at: {raw_cookies_path.name}")
        with open(raw_cookies_path, "r", encoding="utf-8") as f:
            raw_data = json.load(f)
            
        print("Successfully read raw cookies. Formatting for Playwright...")
        
        formatted_cookies = []
        
        # In case the JSON is already formatted as storageState
        if isinstance(raw_data, dict) and "cookies" in raw_data:
            formatted_cookies = raw_data["cookies"]
        elif isinstance(raw_data, list):
            for cookie in raw_data:
                # Map standard extension keys to Playwright keys
                expires = cookie.get("expirationDate") or cookie.get("expires")
                
                # Safe sameSite parsing: handles missing keys or key = None
                same_site_val = cookie.get("sameSite")
                same_site_raw = str(same_site_val).lower() if same_site_val is not None else "none"
                
                same_site = "None"
                if "lax" in same_site_raw:
                    same_site = "Lax"
                elif "strict" in same_site_raw:
                    same_site = "Strict"
                
                formatted_cookies.append({
                    "name": cookie.get("name"),
                    "value": cookie.get("value"),
                    "domain": cookie.get("domain"),
                    "path": cookie.get("path", "/"),
                    "expires": float(expires) if expires is not None else -1,
                    "httpOnly": cookie.get("httpOnly") is True,
                    "secure": cookie.get("secure") is True,
                    "sameSite": same_site
                })
        else:
            print("[ERROR] Unknown cookie JSON format. Please ensure it's a list or a Playwright state.")
            return

        storage_state = {
            "cookies": formatted_cookies,
            "origins": []
        }
        
        with open(COOKIES_PATH, "w", encoding="utf-8") as f:
            json.dump(storage_state, f, indent=2)
            
        print(f"\n[SUCCESS] Cookies converted and saved to {COOKIES_PATH}!")
        print("The Facebook scraper is now ready to run in headless mode.")
        
        # Clean up the raw file for security
        try:
            raw_cookies_path.unlink()
            print(f"Cleaned up temporary {raw_cookies_path.name} file.")
        except Exception:
            pass
            
    except Exception as e:
        print(f"[ERROR] Failed to convert cookies: {e}")
        
    print("=" * 60)

if __name__ == "__main__":
    convert_cookies()
