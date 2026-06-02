import sys
import shutil
from pathlib import Path

# Add the parent directory to system path to import config
sys.path.append(str(Path(__file__).resolve().parent.parent))

from playwright.sync_api import sync_playwright
from config import COOKIES_PATH

def setup_facebook_session():
    """
    Opens a persistent browser context with advanced stealth arguments to hide the
    navigator.webdriver flag, ensuring Facebook's 2FA rendering script doesn't block loading.
    """
    print("=" * 60)
    print("FACEBOOK SESSION COOKIE GENERATOR (STEALTH MODE)")
    print("=" * 60)
    print("This script will open a real browser window.")
    print("Please log in to Facebook manually in that window.")
    print("Once you are fully logged in and can see your feed, return here")
    print("and press Enter to save your login session.\n")
    
    base_dir = Path(__file__).resolve().parent.parent
    temp_profile_dir = base_dir / "temp_browser_profile"
    
    # Ensure any old temp profile directory is cleaned up
    if temp_profile_dir.exists():
        try:
            shutil.rmtree(temp_profile_dir)
        except Exception:
            pass

    with sync_playwright() as p:
        context = None
        
        # We pass arguments that turn off the browser's "I am an automated test" flags
        stealth_args = [
            "--disable-blink-features=AutomationControlled",  # Disables navigator.webdriver flag
            "--disable-infobars",
            "--start-maximized"
        ]
        
        # Try launching using the user's actual Chrome first, then Edge, then default Chromium
        for channel in ["chrome", "msedge", None]:
            try:
                channel_str = f"'{channel}'" if channel else "default Chromium"
                print(f"Attempting to launch browser via {channel_str} with persistent context...")
                
                context = p.chromium.launch_persistent_context(
                    user_data_dir=str(temp_profile_dir),
                    headless=False,
                    channel=channel,
                    viewport=None,  # maximizes or respects standard sizing
                    args=stealth_args,
                    ignore_default_args=["--enable-automation"]  # Stops the browser showing "Chrome is controlled by automated test software" bar
                )
                break  # Successful launch
            except Exception as launch_err:
                print(f"  Launch via {channel} failed, trying next option... ({launch_err})")
                continue
                
        if not context:
            print("[ERROR] Failed to launch any browser. Please ensure you have Chrome or Edge installed.")
            return

        page = context.new_page()
        
        # Extra JavaScript injection to hide the webdriver flag in case the browser argument is bypassed
        page.add_init_script("const newProto = navigator.__proto__; delete newProto.webdriver; navigator.__proto__ = newProto;")
        
        # Navigate to Facebook
        print("Navigating to Facebook...")
        try:
            page.goto("https://www.facebook.com/", wait_until="load")
        except Exception as nav_err:
            print(f"Navigation warning: {nav_err}")
        
        # Wait for user input in the console
        input("\n--> LOG IN MANUALLY (2FA should load normally now!).\n--> Once you see your Facebook Feed, return here and press [ENTER]...")
        
        # Save storage state (cookies + local storage)
        print(f"Saving session data to {COOKIES_PATH}...")
        context.storage_state(path=str(COOKIES_PATH))
        
        print("\nSession saved successfully! Closing browser...")
        context.close()
        
    # Clean up the temporary browser profile to save disk space
    if temp_profile_dir.exists():
        try:
            shutil.rmtree(temp_profile_dir)
            print("Cleaned up temporary browser profile.")
        except Exception as rmtree_err:
            print(f"Notice: Temporary profile directory will be deleted on next run ({rmtree_err}).")
            
    print("=" * 60)
    print("SETUP COMPLETE!")
    print("=" * 60)

if __name__ == "__main__":
    setup_facebook_session()
