"""
Parser for "22 Bet LIVES V2" Telegram channel (live bets).

Extracts:
  - game_id  from the 22best4play.com URL
  - market   from keywords in the message body
  - odds     from various @odds / cuota: X.XX / [X.XX] patterns

The parser is intentionally permissive — it logs warnings for partial
matches so you can refine the regex for your actual channel format.

Supported URL format:
  https://22best4play.com/es/live/football/51234567-real-madrid-vs-bayern
                                                    ↑ game_id
"""

import re
from dataclasses import dataclass
from typing import Optional
from loguru import logger


@dataclass
class BettingSignal:
    game_id:      int
    url:          str
    market_type:  str           # e.g. "total_under", "corners_over", "1x2_away"
    market_param: Optional[float]  # e.g. 2.5 for totals, None for 1X2
    odds:         float
    source:       str           # "live" | "prematch"
    raw_text:     str


# ── URL ───────────────────────────────────────────────────────────────────────
_URL_LIVE = re.compile(
    r"https?://[^\s]*22best4play\.com[^\s]*/live/[^\s]+?/(\d+)[^\s]*",
    re.IGNORECASE,
)

# ── Odds ──────────────────────────────────────────────────────────────────────
_ODDS_PATTERNS = [
    re.compile(r"@\s*(\d+[.,]\d+)"),
    re.compile(r"cuota[:\s]+(\d+[.,]\d+)", re.IGNORECASE),
    re.compile(r"coef(?:iciente)?[:\s]+(\d+[.,]\d+)", re.IGNORECASE),
    re.compile(r"odds?[:\s]+(\d+[.,]\d+)", re.IGNORECASE),
    re.compile(r"[\[\(](\d+[.,]\d+)[\]\)]"),
]

# ── Market keywords ───────────────────────────────────────────────────────────
_CORNERS   = re.compile(r"corner|esquina|saque\s+de", re.IGNORECASE)
_T_OVER    = re.compile(r"(?:total\s+)?(?:over|más\s+de|mas\s+de|o)\s+(\d+[.,]?\d*)", re.IGNORECASE)
_T_UNDER   = re.compile(r"(?:total\s+)?(?:under|menos\s+de|u)\s+(\d+[.,]?\d*)", re.IGNORECASE)
_AH_NEG    = re.compile(r"(?:ah|hc|handicap)[^\d]*(-\d+[.,]?\d*)", re.IGNORECASE)
_AH_POS    = re.compile(r"(?:ah|hc|handicap)[^\d]*\+(\d+[.,]?\d*)", re.IGNORECASE)
_1X2       = re.compile(r"\b(1x2|home|away|local|visitante|\b1\b|\bX\b|\b2\b)\b", re.IGNORECASE)


def parse(text: str) -> Optional[BettingSignal]:
    url_m = _URL_LIVE.search(text)
    if not url_m:
        return None

    game_id = int(url_m.group(1))
    url     = url_m.group(0)

    market_type, market_param = _extract_market(text)
    if not market_type:
        logger.warning(f"[live] market not detected in: {text[:100]!r}")
        return None

    odds = _extract_odds(text)
    if not odds:
        logger.warning(f"[live] odds not detected in: {text[:100]!r}")
        return None

    return BettingSignal(
        game_id=game_id, url=url,
        market_type=market_type, market_param=market_param,
        odds=odds, source="live", raw_text=text,
    )


# ── Shared helpers (imported by message_parser_1xbet) ────────────────────────

def _extract_market(text: str) -> tuple[str | None, float | None]:
    is_corners = bool(_CORNERS.search(text))

    # Under before Over (to avoid "Total Under 9.5" matching Over pattern)
    m = _T_UNDER.search(text)
    if m:
        return ("corners_under" if is_corners else "total_under"), _p(m.group(1))

    m = _T_OVER.search(text)
    if m:
        return ("corners_over" if is_corners else "total_over"), _p(m.group(1))

    m = _AH_NEG.search(text)
    if m:
        return "ah_home", abs(_p(m.group(1)))

    m = _AH_POS.search(text)
    if m:
        return "ah_away", _p(m.group(1))

    m = _1X2.search(text)
    if m:
        sel = m.group(1).lower()
        if sel in ("1", "home", "local"):
            return "1x2_home", None
        if sel in ("x",):
            return "1x2_draw", None
        if sel in ("2", "away", "visitante"):
            return "1x2_away", None

    return None, None


def _extract_odds(text: str) -> float | None:
    for pat in _ODDS_PATTERNS:
        m = pat.search(text)
        if m:
            val = float(m.group(1).replace(",", "."))
            if 1.01 < val < 200:
                return val
    return None


def _p(s: str) -> float:
    """Parse param string to float, handling comma decimals."""
    return float(s.replace(",", "."))
