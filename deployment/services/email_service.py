import logging
import requests as http_requests
from config import Config

logger = logging.getLogger(__name__)

BREVO_ENDPOINT = "https://api.brevo.com/v3/smtp/email"

# the page's palette, so the message looks like the site it came from
INK, GROUND, EDGE, MUTED, ACTION = "#1b2a4a", "#eef2f8", "#d8e0ec", "#5a6b85", "#007bff"

TEXTS = {
    "ron": {
        "subject": "Codul tău AroTranslate: {code}",
        "heading": "Confirmă adresa de email",
        "intro": "Ai lăsat o recenzie pe AroTranslate. Introdu codul de mai jos ca să confirmi adresa.",
        "footer": "Codul expiră în {minutes} minute. Dacă nu ai cerut tu acest cod, ignoră mesajul.",
        "plain": "Codul tau AroTranslate este {code}. Expira in {minutes} minute.",
    },
    "en": {
        "subject": "Your AroTranslate code: {code}",
        "heading": "Confirm your email address",
        "intro": "You left a review on AroTranslate. Enter the code below to confirm your address.",
        "footer": "The code expires in {minutes} minutes. If you did not request it, ignore this message.",
        "plain": "Your AroTranslate code is {code}. It expires in {minutes} minutes.",
    },
}
TEXTS["rup"] = TEXTS["en"]  # English until a native speaker supplies the Aromanian wording


def mask_email(address):
    """Keep logs useful without writing full addresses into them."""
    local, _, domain = str(address).partition("@")
    if not domain:
        return "***"
    return f"{local[:1]}***@{domain}"


def background_attribute():
    """Gmail throws away any style attribute containing url(), so the woven tile
    travels in the HTML background attribute, which it does honour."""
    url = Config.EMAIL_BACKGROUND_URL
    return f' background="{url}"' if url else ""


def render_message(code, lang):
    text = TEXTS.get(lang, TEXTS["en"])
    minutes = max(1, Config.EMAIL_CODE_TTL // 60)
    font = "font-family:sans-serif;"  # what the page itself asks for
    ground = f"background-color:{GROUND};"  # no url() here, or the attribute is dropped
    html = f"""<!doctype html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"></head>
<body style="margin:0;padding:0;{ground}{font}">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="{GROUND}"{background_attribute()} style="{ground}">
<tr><td align="center" style="padding:32px 16px;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:480px;background:#ffffff;border:1px solid {EDGE};border-radius:16px;">
<tr><td style="padding:32px;{font}color:{INK};">
<div style="{font}font-size:15px;font-weight:700;color:{ACTION};padding-bottom:20px;">AroTranslate</div>
<h1 style="margin:0 0 8px;{font}font-size:20px;font-weight:700;color:{INK};">{text["heading"]}</h1>
<p style="margin:0 0 24px;{font}font-size:14px;line-height:1.5;color:{MUTED};">{text["intro"]}</p>
<div style="{font}font-size:34px;font-weight:700;letter-spacing:8px;text-align:center;padding:18px;background:{GROUND};border-radius:12px;color:{INK};">{code}</div>
<p style="margin:24px 0 0;{font}font-size:13px;line-height:1.5;color:{MUTED};">{text["footer"].format(minutes=minutes)}</p>
</td></tr></table>
</td></tr></table>
</body></html>"""
    return (
        text["subject"].format(code=code),
        html,
        text["plain"].format(code=code, minutes=minutes),
    )


def send_verification_code(to_email, code, lang="en"):
    """Send one verification code. Returns False on any failure, never raises."""
    subject, html, plain = render_message(code, lang)

    if Config.EMAIL_BACKEND == "console":
        logger.warning(f"EMAIL_BACKEND=console, code for {mask_email(to_email)} is {code}")
        return True

    if not Config.BREVO_API_KEY or not Config.BREVO_SENDER_EMAIL:
        logger.error("Cannot send verification code: BREVO_API_KEY or BREVO_SENDER_EMAIL is not set")
        return False

    payload = {
        "sender": {"name": Config.BREVO_SENDER_NAME, "email": Config.BREVO_SENDER_EMAIL},
        "to": [{"email": to_email}],
        "subject": subject,
        "htmlContent": html,
        "textContent": plain,
    }

    try:
        resp = http_requests.post(
            BREVO_ENDPOINT,
            json=payload,
            headers={"api-key": Config.BREVO_API_KEY, "content-type": "application/json"},
            timeout=10,
        )
    except Exception as e:
        logger.error(f"Failed to reach Brevo: {e}")
        return False

    if resp.status_code in (200, 201):
        logger.info(f"Verification code sent to {mask_email(to_email)}")
        return True

    logger.error(f"Brevo rejected the message ({resp.status_code}): {resp.text[:200]}")
    return False
