import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import List, Dict
from config import SENDER_EMAIL, EMAIL_APP_PASSWORD, CRITERIA

def build_html_email(listings: List[Dict]) -> str:
    """
    Formats scraped listings into a highly-responsive, premium HTML layout.
    Features branded card templates for Yad2 and Facebook.
    """
    recipient_name = "Jerusalem Apartment Hunter"
    
    # Branded color schemes
    # Yad2: Amber/Sunset accent (#f57c00)
    # Facebook: Royal Blue (#1877f2)
    
    # Organize listings by source
    yad2_items = [item for item in listings if item["source"].startswith("Yad2")]
    fb_items = [item for item in listings if item["source"] == "Facebook Group"]
    
    # 1. Header and Intro HTML
    html = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Daily Apartment Digest - Jerusalem</title>
        <style>
            body {{
                font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
                background-color: #f3f4f6;
                color: #1f2937;
                margin: 0;
                padding: 0;
                -webkit-font-smoothing: antialiased;
            }}
            .container {{
                max-width: 600px;
                margin: 40px auto;
                background-color: #ffffff;
                border-radius: 16px;
                box-shadow: 0 10px 15px -3px rgba(0, 0, 0, 0.1), 0 4px 6px -2px rgba(0, 0, 0, 0.05);
                overflow: hidden;
            }}
            .header {{
                background: linear-gradient(135deg, #1e3a8a 0%, #3b82f6 100%);
                padding: 40px 30px;
                text-align: center;
                color: #ffffff;
            }}
            .header h1 {{
                font-size: 26px;
                font-weight: 800;
                margin: 0 0 10px 0;
                letter-spacing: -0.5px;
            }}
            .header p {{
                font-size: 15px;
                opacity: 0.9;
                margin: 0;
            }}
            .content {{
                padding: 30px;
            }}
            .section-title {{
                font-size: 18px;
                font-weight: 700;
                color: #111827;
                border-bottom: 2px solid #e5e7eb;
                padding-bottom: 8px;
                margin: 30px 0 15px 0;
                display: flex;
                align-items: center;
            }}
            .section-title.yad2 {{ border-color: #f57c00; color: #d84315; }}
            .section-title.fb {{ border-color: #1877f2; color: #0d47a1; }}
            
            .card {{
                background-color: #ffffff;
                border: 1px solid #e5e7eb;
                border-radius: 12px;
                padding: 20px;
                margin-bottom: 20px;
                box-shadow: 0 1px 3px 0 rgba(0, 0, 0, 0.05);
                transition: transform 0.2s, box-shadow 0.2s;
            }}
            .card-header {{
                display: flex;
                justify-content: space-between;
                align-items: flex-start;
                margin-bottom: 12px;
            }}
            .price-tag {{
                font-size: 18px;
                font-weight: 800;
                color: #059669;
                background-color: #ecfdf5;
                padding: 4px 10px;
                border-radius: 8px;
            }}
            .rooms-tag {{
                font-size: 13px;
                font-weight: 600;
                color: #4b5563;
                background-color: #f3f4f6;
                padding: 4px 10px;
                border-radius: 8px;
            }}
            .card-title {{
                font-size: 15px;
                font-weight: 600;
                color: #1f2937;
                line-height: 1.5;
                margin: 10px 0;
            }}
            .card-snippet {{
                font-size: 13px;
                color: #6b7280;
                line-height: 1.6;
                background-color: #f9fafb;
                padding: 12px;
                border-radius: 8px;
                border-left: 3px solid #d1d5db;
                margin: 12px 0;
                direction: rtl;
                text-align: right;
            }}
            .btn {{
                display: inline-block;
                padding: 10px 18px;
                font-size: 13px;
                font-weight: 700;
                text-decoration: none;
                border-radius: 8px;
                text-align: center;
                transition: background-color 0.2s;
            }}
            .btn-yad2 {{
                background-color: #f57c00;
                color: #ffffff;
            }}
            .btn-yad2:hover {{ background-color: #e65100; }}
            
            .btn-fb {{
                background-color: #1877f2;
                color: #ffffff;
            }}
            .btn-fb:hover {{ background-color: #0d47a1; }}
            
            /* No Listings Styling */
            .empty-state {{
                text-align: center;
                padding: 40px 20px;
            }}
            .empty-icon {{
                font-size: 48px;
                margin-bottom: 15px;
            }}
            .empty-title {{
                font-size: 18px;
                font-weight: 700;
                color: #374151;
                margin-bottom: 10px;
            }}
            .empty-desc {{
                font-size: 14px;
                color: #6b7280;
                max-width: 400px;
                margin: 0 auto;
                line-height: 1.5;
            }}
            
            .footer {{
                background-color: #f9fafb;
                padding: 24px;
                text-align: center;
                font-size: 12px;
                color: #9ca3af;
                border-top: 1px solid #e5e7eb;
            }}
        </style>
    </head>
    <body>
        <div class="container">
            <div class="header">
                <h1>Apartment Hunt 🏠</h1>
                <p>Curated Real-Time Matches &mdash; Jerusalem &amp; Modi&apos;in (Rent, 3-5 Rooms, Mamad Required)</p>
            </div>
            <div class="content">
    """
    
    # 2. Main Body Content
    if not listings:
        html += """
                <div class="empty-state">
                    <div class="empty-icon">📭</div>
                    <div class="empty-title">No New Listings Today</div>
                    <p class="empty-desc">We scraped Yad2 and all 8 target Facebook groups, but found no new properties matching your Mamad and rental criteria. We will check again on the next run!</p>
                </div>
        """
    else:
        # Render Yad2 Section
        if yad2_items:
            html += f'<div class="section-title yad2">🏡 Yad2 Matches ({len(yad2_items)})</div>'
            for item in yad2_items:
                price_str = f"{int(item['price']):,} ₪" if item['price'] else "Unspecified"
                rooms_str = f"{item['rooms']} Rooms" if item['rooms'] else "Unspecified"
                html += f"""
                <div class="card" style="border-left: 4px solid #f57c00;">
                    <div class="card-header">
                        <span class="price-tag">{price_str}</span>
                        <span class="rooms-tag">{rooms_str}</span>
                    </div>
                    <div style="font-size:12px; color:#9ca3af; margin-bottom:6px;">{item['source']}</div>
                    <div class="card-snippet">{item['raw_text'][:180]}...</div>
                    <a href="{item['url']}" target="_blank" class="btn btn-yad2">View on Yad2 &rarr;</a>
                </div>
                """
                
        # Render Facebook Section
        if fb_items:
            html += f'<div class="section-title fb">👥 Facebook Group Matches ({len(fb_items)})</div>'
            for item in fb_items:
                price_str = f"{int(item['price']):,} ₪" if item['price'] else "Unspecified"
                rooms_str = f"{item['rooms']} Rooms" if item['rooms'] else "Unspecified"
                html += f"""
                <div class="card" style="border-left: 4px solid #1877f2;">
                    <div class="card-header">
                        <span class="price-tag">{price_str}</span>
                        <span class="rooms-tag">{rooms_str}</span>
                    </div>
                    <div class="card-snippet">{item['raw_text'][:180]}...</div>
                    <a href="{item['url']}" target="_blank" class="btn btn-fb">View Post</a>
                </div>
                """
                
    # 3. Footer HTML
    html += f"""
            </div>
            <div class="footer">
                <p>This report was generated automatically by your Antigravity Apartment Hunting Agent.</p>
                <p>Tracking Jerusalem &amp; Modi&apos;in via Yad2 and 8 Facebook groups.</p>
                <p style="margin-top: 10px; font-size: 10px;">Generated by the Apartment Hunter Agent.</p>
            </div>
        </div>
    </body>
    </html>
    """
    return html

def send_digest(listings: List[Dict]) -> bool:
    """
    Sends the HTML digest to the RECIPIENT_EMAIL address configured in .env.
    If no new listings exist, sends the 'no listings' notification.
    """
    # 1. Enforce SMTP Settings existence
    if not SENDER_EMAIL or not EMAIL_APP_PASSWORD:
        print("[ERROR] SMTP Credentials missing in environment (.env file).")
        print("Please check SENDER_EMAIL and EMAIL_APP_PASSWORD are set.")
        return False

    recipient = CRITERIA.get("recipient_email", "").strip()
    if not recipient:
        print("[ERROR] 'recipient_email' not set in criteria.json.")
        return False
    
    # 2. Build the subject line
    if listings:
        city_labels = sorted(set(item.get("source", "") for item in listings))
        subject = f"🚨 {len(listings)} NEW Apartment Listings Found!"
    else:
        subject = "📭 Daily Apartment Digest: No New Listings Found"
        
    # 3. Compile MIME email
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = f"Apartment Hunting Agent <{SENDER_EMAIL}>"
    msg["To"] = recipient
    
    html_content = build_html_email(listings)
    msg.attach(MIMEText(html_content, "html"))
    
    # 4. Connect to SMTP and send
    try:
        print(f"Connecting to Gmail SMTP server for sending to {recipient}...")
        # Secure SMTP SSL
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(SENDER_EMAIL, EMAIL_APP_PASSWORD)
            server.sendmail(SENDER_EMAIL, recipient, msg.as_string())
        print("Email sent successfully!")
        return True
    except Exception as e:
        print(f"Failed to send email via SMTP: {e}")
        return False
