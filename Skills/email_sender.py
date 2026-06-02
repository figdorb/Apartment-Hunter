"""
email_sender.py — HTML Email Sender Skill
==========================================
Renders a list of structured records into a branded HTML digest email
and delivers it via Gmail SMTP (or any SMTP provider).

STANDALONE — no imports from any other skill file.
Copy this single file anywhere and it works independently.

Template is fully configurable so this skill works for any kind of
digest: apartments, jobs, prices alerts, news summaries, etc.

Unified interface (same across all skills):
    result = EmailSenderSkill().run(inputs: dict) -> dict
    result always contains {"ok": bool}
"""
import smtplib
from abc import ABC, abstractmethod
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText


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
class EmailSenderSkill(Skill):

    name = "email_sender"

    description = (
        "Builds a branded HTML digest email from a list of records and sends "
        "it via Gmail SMTP. Works for any type of structured listing — "
        "apartments, jobs, news, price alerts, etc. "
        "If the records list is empty, sends a 'nothing found' status email."
    )

    input_schema = {
        "type": "object",
        "required": ["records", "recipient", "smtp"],
        "properties": {
            "records": {
                "type": "array",
                "description": (
                    "List of records to display. Each record should have: "
                    "id, url, title, source, and optionally price, rooms, raw_text."
                ),
            },
            "recipient": {"type": "string", "description": "Recipient email address."},
            "smtp": {
                "type": "object",
                "required": ["sender_email", "app_password"],
                "properties": {
                    "sender_email": {"type": "string"},
                    "app_password": {"type": "string", "description": "Gmail App Password."},
                },
            },
            "template": {
                "type": "object",
                "description": "Controls the look and copy of the email.",
                "properties": {
                    "title":               {"type": "string",  "default": "Daily Digest"},
                    "subtitle":            {"type": "string",  "default": "Your curated results"},
                    "empty_message":       {"type": "string",  "default": "No new items found this run."},
                    "footer_note":         {"type": "string",  "default": "Generated automatically."},
                    "source_colors":       {"type": "object",  "default": {},
                                           "description": "Map source prefix → hex color. e.g. {\"Yad2\": \"#f57c00\"}"},
                    "source_button_labels":{"type": "object",  "default": {},
                                           "description": "Map source prefix → button text. e.g. {\"Yad2\": \"View on Yad2\"}"},
                },
            },
        },
    }

    output_schema = {
        "type": "object",
        "properties": {
            "ok":           {"type": "boolean"},
            "subject":      {"type": "string"},
            "recipient":    {"type": "string"},
            "records_sent": {"type": "integer"},
            "error":        {"type": "string"},
        },
    }

    _DEFAULT_COLOR = "#4f46e5"

    # ------------------------------------------------------------------
    def run(self, inputs: dict) -> dict:
        records   = inputs.get("records", [])
        recipient = inputs.get("recipient", "").strip()
        smtp_cfg  = inputs.get("smtp", {})
        template  = inputs.get("template", {})

        if not recipient:
            return self.error("'recipient' email address is required.")
        if not smtp_cfg.get("sender_email"):
            return self.error("'smtp.sender_email' is required.")
        if not smtp_cfg.get("app_password"):
            return self.error("'smtp.app_password' is required.")

        subject = self._build_subject(records, template)
        html    = self._build_html(records, template)

        try:
            msg = MIMEMultipart("alternative")
            msg["Subject"] = subject
            msg["From"]    = f"Digest Agent <{smtp_cfg['sender_email']}>"
            msg["To"]      = recipient
            msg.attach(MIMEText(html, "html"))

            with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
                server.login(smtp_cfg["sender_email"], smtp_cfg["app_password"])
                server.sendmail(smtp_cfg["sender_email"], recipient, msg.as_string())

            return self.success(subject=subject, recipient=recipient, records_sent=len(records))
        except Exception as exc:
            return self.error(f"SMTP error: {exc}", subject=subject)

    def _build_subject(self, records: list, template: dict) -> str:
        title = template.get("title", "Daily Digest")
        return f"🔔 {len(records)} New {title} Results" if records else f"📭 {title}: No New Results"

    def _build_html(self, records: list, template: dict) -> str:
        title        = template.get("title", "Daily Digest")
        subtitle     = template.get("subtitle", "Your curated results")
        empty_msg    = template.get("empty_message", "No new items found this run.")
        footer_note  = template.get("footer_note", "Generated automatically.")
        src_colors   = template.get("source_colors", {})
        src_btns     = template.get("source_button_labels", {})

        # Group by source
        by_source = {}
        for r in records:
            by_source.setdefault(r.get("source", "Other"), []).append(r)

        cards_html = ""
        if not records:
            cards_html = f"""
            <div style="text-align:center;padding:50px 20px;">
                <div style="font-size:48px;margin-bottom:16px;">📭</div>
                <div style="font-size:18px;font-weight:700;color:#374151;margin-bottom:8px;">No New Results</div>
                <p style="font-size:14px;color:#6b7280;max-width:380px;margin:0 auto;line-height:1.6;">{empty_msg}</p>
            </div>"""
        else:
            for source, items in by_source.items():
                accent    = self._accent(source, src_colors)
                btn_label = self._btn_label(source, src_btns)
                cards_html += f"""
                <div style="font-size:18px;font-weight:700;color:{accent};
                            border-bottom:2px solid {accent};padding-bottom:6px;
                            margin:28px 0 16px 0;">
                    {source} <span style="font-weight:400;font-size:14px;color:#6b7280;">
                    ({len(items)} result{'s' if len(items) != 1 else ''})</span>
                </div>"""
                for item in items:
                    price   = item.get("price")
                    rooms   = item.get("rooms")
                    url     = item.get("url", "#")
                    snippet = (item.get("raw_text") or item.get("title") or "")[:200]
                    p_str   = f"{int(price):,} ₪" if price else ""
                    r_str   = f"{rooms} Rooms" if rooms else ""
                    cards_html += f"""
                    <div style="border:1px solid #e5e7eb;border-radius:12px;border-left:4px solid {accent};
                                padding:18px;margin-bottom:16px;background:#fff;">
                        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;">
                            {"<span style='font-size:17px;font-weight:800;color:#059669;background:#ecfdf5;padding:4px 10px;border-radius:7px;'>" + p_str + "</span>" if p_str else ""}
                            {"<span style='font-size:13px;font-weight:600;color:#4b5563;background:#f3f4f6;padding:4px 10px;border-radius:7px;'>" + r_str + "</span>" if r_str else ""}
                        </div>
                        <div style="font-size:13px;color:#6b7280;background:#f9fafb;padding:10px;border-radius:7px;
                                    border-left:3px solid #d1d5db;margin-bottom:12px;direction:rtl;text-align:right;line-height:1.6;">
                            {snippet}{"..." if len(snippet) == 200 else ""}
                        </div>
                        <a href="{url}" target="_blank"
                           style="display:inline-block;padding:9px 16px;font-size:13px;font-weight:700;
                                  text-decoration:none;border-radius:7px;background:{accent};color:#fff;">
                            {btn_label} &rarr;
                        </a>
                    </div>"""

        return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1.0">
<title>{title}</title></head>
<body style="font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Arial,sans-serif;background:#f3f4f6;color:#1f2937;margin:0;padding:0;">
  <div style="max-width:600px;margin:36px auto;background:#fff;border-radius:16px;box-shadow:0 10px 15px -3px rgba(0,0,0,.1);overflow:hidden;">
    <div style="background:linear-gradient(135deg,#1e3a8a 0%,#3b82f6 100%);padding:40px 30px;text-align:center;color:#fff;">
      <h1 style="font-size:26px;font-weight:800;margin:0 0 10px;letter-spacing:-0.5px;">{title}</h1>
      <p style="font-size:15px;opacity:.9;margin:0;">{subtitle}</p>
    </div>
    <div style="padding:28px;">{cards_html}</div>
    <div style="background:#f9fafb;padding:20px;text-align:center;font-size:12px;color:#9ca3af;border-top:1px solid #e5e7eb;">
      <p style="margin:0;">{footer_note}</p>
    </div>
  </div>
</body></html>"""

    def _accent(self, source: str, source_colors: dict) -> str:
        for prefix, color in source_colors.items():
            if source.startswith(prefix):
                return color
        return self._DEFAULT_COLOR

    def _btn_label(self, source: str, source_button_labels: dict) -> str:
        for prefix, label in source_button_labels.items():
            if source.startswith(prefix):
                return label
        return "View"


# ---------------------------------------------------------------------------
# CLI test
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import os, json
    skill = EmailSenderSkill()
    result = skill.run({
        "records": [],
        "recipient": os.getenv("TEST_RECIPIENT", "test@example.com"),
        "smtp": {
            "sender_email": os.getenv("SENDER_EMAIL", ""),
            "app_password":  os.getenv("EMAIL_APP_PASSWORD", ""),
        },
        "template": {
            "title":         "Test Digest",
            "subtitle":      "Testing the email_sender skill",
            "empty_message": "This is a standalone test.",
            "footer_note":   "Skills/email_sender.py",
        },
    })
    print(json.dumps(result, ensure_ascii=False, indent=2))
