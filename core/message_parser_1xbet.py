"""
Parser for "1XBET EV 2.0" Telegram channel (pre-match bets).

Critical transformation:
  1xbet.es domain  →  22best4play.com
  The backends are shared: same game IDs, same markets, same structure.
  Only the domain changes — the rest of the URL path is kept as-is.

Supported URL format (input):
  https://1xbet.es/es/line/football/51234567-sporting-vs-arsenal
                                    ↑ game_id extracted from here

After substitution:
  https://22best4play.com/es/line/football/51234567-sporting-vs-arsenal
"""

import re
from typing import Optional
from loguru import logger

from core.message_parser import (
    BettingSignal,
    _extract_market,
    _extract_odds,
)


_URL_1XBET = re.compile(
    r"https?://[^\s]*1xbet\.es[^\s]*/line/[^\s]+?/(\d+)[^\s]*",
    re.IGNORECASE,
)
_DOMAIN_SUB = re.compile(r"https?://[^\s]*1xbet\.es", re.IGNORECASE)


def parse(text: str) -> Optional[BettingSignal]:
    url_m = _URL_1XBET.search(text)
    if not url_m:
        return None

    raw_url  = url_m.group(0)
    game_id  = int(url_m.group(1))
    norm_url = _DOMAIN_SUB.sub("https://22best4play.com", raw_url)

    logger.debug(f"1xbet URL substituted: {raw_url} → {norm_url}")

    market_type, market_param = _extract_market(text)
    if not market_type:
        logger.warning(f"[prematch] market not detected in: {text[:100]!r}")
        return None

    odds = _extract_odds(text)
    if not odds:
        logger.warning(f"[prematch] odds not detected in: {text[:100]!r}")
        return None

    return BettingSignal(
        game_id=game_id, url=norm_url,
        market_type=market_type, market_param=market_param,
        odds=odds, source="prematch", raw_text=text,
    )
