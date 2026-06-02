import sys
import argparse
from playwright.sync_api import sync_playwright
import database
from config import CRITERIA, PLAYWRIGHT_HEADLESS
from scrapers.facebook import FacebookScraper
from scrapers.yad2 import Yad2Scraper
from notifier import send_digest

def main():
    # 1. Parse command line arguments
    parser = argparse.ArgumentParser(description="Jerusalem Apartment Hunting Agent")
    parser.add_argument(
        "--force-email",
        action="store_true",
        help="Forces sending an email digest even if no new listings are found (ideal for daily reports)."
    )
    args = parser.parse_args()

    print("=" * 60)
    print("JERUSALEM APARTMENT HUNTING AGENT STARTING")
    print("=" * 60)

    # 2. Initialize the SQLite database
    print("Initializing local database...")
    database.init_db()

    # 3. Gather all listings from scraping sources
    all_listings = []
    
    with sync_playwright() as p:
        # Launch Chromium browser (configurable headless state)
        headless_mode = PLAYWRIGHT_HEADLESS
        print(f"Launching Chromium browser (headless={headless_mode})...")
        browser = p.chromium.launch(headless=headless_mode)
        
        # Initialize scrapers
        scrapers = [
            Yad2Scraper(CRITERIA),
            FacebookScraper(CRITERIA)
        ]
        
        # Run scrapers sequentially
        for scraper in scrapers:
            source_name = scraper.__class__.__name__
            print(f"\nRunning {source_name}...")
            try:
                listings = scraper.fetch_listings(browser)
                all_listings.extend(listings)
                print(f"Retrieved {len(listings)} listings from {source_name}.")
            except Exception as e:
                print(f"Error executing scraper {source_name}: {e}")
                
        # Close the browser
        print("\nClosing browser...")
        browser.close()

    print(f"\nTotal raw listings matched across all sources: {len(all_listings)}")

    # 4. Filter out already-seen listings using the database
    new_listings = []
    for listing in all_listings:
        listing_id = listing["id"]
        if not database.is_seen(listing_id):
            # Save to database immediately as unseen (emailed=0)
            database.add_listing(
                listing_id=listing_id,
                url=listing["url"],
                title=listing["title"],
                price=listing["price"],
                rooms=listing["rooms"],
                source=listing["source"]
            )
            new_listings.append(listing)
            
    print(f"New unseen listings found: {len(new_listings)}")

    # 5. Handle Notifications
    should_send = False
    
    if new_listings:
        print(f"Preparing to send digest with {len(new_listings)} new listings...")
        should_send = True
        listings_to_send = new_listings
    elif args.force_email:
        print("No new listings found, but --force-email is enabled. Sending empty status email...")
        should_send = True
        listings_to_send = []
    else:
        print("No new listings found. Silent run finished (email skipped).")

    if should_send:
        # Send the email
        success = send_digest(listings_to_send)
        if success and new_listings:
            # Mark only the sent listings as emailed in SQLite
            new_ids = [l["id"] for l in new_listings]
            database.mark_as_emailed(new_ids)
            print("Successfully updated database to mark listings as emailed.")

    print("\n=" * 60)
    print("AGENT RUN COMPLETED")
    print("=" * 60)

if __name__ == "__main__":
    main()
