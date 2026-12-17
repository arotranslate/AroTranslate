import os

class Config:
    MODEL_LOAD_NAME = os.getenv("MODEL_LOAD_NAME", "NLLB-rup-ron-eng-ct2-v2")
    MAX_INPUT_TOKENS = int(os.getenv("MAX_INPUT_TOKENS", "1024"))
    BATCH_SIZE = int(os.getenv("BATCH_SIZE", "4"))
    MAX_OUTPUT_TOKENS = int(os.getenv("MAX_OUTPUT_TOKENS", "1024"))
    RATE_LIMIT = os.getenv("FLASK_RATE_LIMIT", "50 per minute")
    MEMCACHED_URI = os.getenv("MEMCACHED_URI") 
    if MEMCACHED_URI:
        STORAGE_URI = MEMCACHED_URI
    else:
        STORAGE_URI = "memory://"
    TALISMAN = bool(os.getenv("TALISMAN", "False") == "True")
    MONGODB_URI = os.getenv("MONGODB_URI", "mongodb://mongodb:27017/")
    MONGODB_DATABASE = os.getenv("MONGODB_DATABASE", "arotranslate")
    DEFAULT_ADMIN_USERNAME = os.getenv("DEFAULT_ADMIN_USERNAME")
    DEFAULT_ADMIN_PASSWORD = os.getenv("DEFAULT_ADMIN_PASSWORD")
    SECRET_KEY = os.getenv("SECRET_KEY")
    TURNSTILE_SITE_KEY = os.getenv("TURNSTILE_SITE_KEY", "")
    TURNSTILE_SECRET_KEY = os.getenv("TURNSTILE_SECRET_KEY", "")

    # Email verification
    BREVO_API_KEY = os.getenv("BREVO_API_KEY", "")
    BREVO_SENDER_EMAIL = os.getenv("BREVO_SENDER_EMAIL", "")
    BREVO_SENDER_NAME = os.getenv("BREVO_SENDER_NAME", "AroTranslate")
    EMAIL_BACKEND = os.getenv("EMAIL_BACKEND", "brevo")  # brevo | console
    EMAIL_BACKGROUND_URL = os.getenv("EMAIL_BACKGROUND_URL", "")
    VERIFICATION_SESSION_DAYS = int(os.getenv("VERIFICATION_SESSION_DAYS", "7"))
    EMAIL_CODE_TTL = int(os.getenv("EMAIL_CODE_TTL", "600"))
    EMAIL_MAX_ATTEMPTS = int(os.getenv("EMAIL_MAX_ATTEMPTS", "5"))
    EMAIL_RESEND_COOLDOWN = int(os.getenv("EMAIL_RESEND_COOLDOWN", "60"))
    EMAIL_PER_ADDRESS_DAILY = int(os.getenv("EMAIL_PER_ADDRESS_DAILY", "10"))
    EMAIL_DAILY_CAP = int(os.getenv("EMAIL_DAILY_CAP", "250"))
    VERIFY_REQUEST_RATE = os.getenv("VERIFY_REQUEST_RATE", "30 per hour")
    VERIFY_CONFIRM_RATE = os.getenv("VERIFY_CONFIRM_RATE", "60 per hour")
