import os
from dotenv import load_dotenv

load_dotenv()

# ── Telegram ─────────────────────────────────────────────────────────────────
TELEGRAM_API_ID     = int(os.getenv("TELEGRAM_API_ID", "0"))
TELEGRAM_API_HASH   = os.getenv("TELEGRAM_API_HASH", "")
TELEGRAM_PHONE      = os.getenv("TELEGRAM_PHONE", "")
TELEGRAM_GROUP_LIVE     = int(os.getenv("TELEGRAM_GROUP_LIVE",    "-1003323450701"))
TELEGRAM_GROUP_PREMATCH = int(os.getenv("TELEGRAM_GROUP_PREMATCH", "-1003826795511"))

# ── 22bet ─────────────────────────────────────────────────────────────────────
BET22_BASE_URL = "https://22best4play.com"
BET22_USER_ID  = int(os.getenv("BET22_USER_ID", "0"))

# ── Stakes ───────────────────────────────────────────────────────────────────
STAKE_UNIT     = float(os.getenv("STAKE_UNIT",    "0.75"))
MIN_STAKE      = float(os.getenv("MIN_STAKE",     "0.20"))
MAX_STAKE      = float(os.getenv("MAX_STAKE",     "2.00"))
ODDS_TOLERANCE = float(os.getenv("ODDS_TOLERANCE","0.20"))

# ── Safety ────────────────────────────────────────────────────────────────────
DRY_RUN = os.getenv("DRY_RUN", "true").lower() == "true"

# ── Paths ─────────────────────────────────────────────────────────────────────
COOKIES_PATH = "session/cookies.txt"
SESSION_NAME = "session/telegram"

# ── Sequential queue delays (seconds) ────────────────────────────────────────
QUEUE_DELAY_MIN = 5
QUEUE_DELAY_MAX = 12
