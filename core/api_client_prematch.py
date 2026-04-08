"""
Pre-match betting API client for 22bet.

Key insight from CONTEXTO.md:
  22bet and 1xbet share the same backend infrastructure.
  Game IDs, market structures, and odds are identical.
  The message_parser_1xbet.py substitutes the domain before we get here,
  so this client only talks to 22best4play.com.

Differences vs live client:
  - Endpoint prefix: LineFeed  (not LiveFeed)
  - Bet payload:     Kind=3, Live=False
  - Referer:         /es/line/  (not /live/)

⚠ The exact pre-match endpoint paths below are educated guesses based on
  the live endpoints. Capture a real pre-match bet in DevTools and adjust
  if any endpoint returns 404.
"""

import json
from curl_cffi.requests import AsyncSession
from loguru import logger

from config.settings import BET22_BASE_URL, BET22_USER_ID
from core.session_loader import load_cookies, get_x_hd
from core.api_client import _BROWSER_HEADERS


class PrematchApiClient:
    def __init__(self):
        cookies = load_cookies()
        self._x_hd = get_x_hd(cookies)
        self._session = AsyncSession(impersonate="chrome")
        self._session.cookies.update(cookies)
        self._session.headers.update({
            **_BROWSER_HEADERS,
            "authority":    "22best4play.com",
            "origin":       BET22_BASE_URL,
            "referer":      f"{BET22_BASE_URL}/es/line/",
            "content-type": "application/json",
            "x-hd":         self._x_hd,
        })
        logger.debug("PrematchApiClient initialized")

    async def get_game_zip(self, game_id: int) -> dict | None:
        """Fetch pre-match game data."""
        url = f"{BET22_BASE_URL}/service-api/LineFeed/GetGameZip"
        params = {"id": game_id, "lng": "es", "cfmt": 1, "tz": 1}
        try:
            r = await self._session.get(url, params=params, timeout=10)
            r.raise_for_status()
            return r.json()
        except Exception as e:
            logger.error(f"Prematch GetGameZip({game_id}) failed: {e}")
            return None

    async def validate_coupon(
        self, game_id: int, event_id: int, coef: float
    ) -> dict | None:
        """Pre-validate pre-match bet."""
        url = f"{BET22_BASE_URL}/service-api/LineFeed/UpdateCoupon"
        payload = {
            "Bets": [{
                "GameId":  game_id,
                "EventId": event_id,
                "Coef":    coef,
                "UserId":  BET22_USER_ID,
                "Kind":    3,
                "Live":    False,
            }]
        }
        try:
            r = await self._session.post(url, json=payload, timeout=10)
            r.raise_for_status()
            return r.json()
        except Exception as e:
            logger.error(f"Prematch UpdateCoupon failed: {e}")
            return None

    async def place_bet(
        self, game_id: int, event_id: int, coef: float, stake: float
    ) -> dict | None:
        """
        Place pre-match bet.
        Same shadowban detection applies: Id=0 + betGUID = silent rejection.
        """
        url = f"{BET22_BASE_URL}/dataline/putbetscommon"
        payload = {
            "Bets": [{
                "GameId":  game_id,
                "EventId": event_id,
                "Coef":    coef,
                "UserId":  BET22_USER_ID,
                "Sum":     stake,
                "Kind":    3,
                "Live":    False,
            }]
        }
        try:
            r = await self._session.post(url, json=payload, timeout=15)
            r.raise_for_status()
            result = r.json()
            logger.debug(f"prematch putbetscommon → {json.dumps(result)}")
            return result
        except Exception as e:
            logger.error(f"Prematch place_bet failed: {e}")
            return None

    async def reload_cookies(self) -> None:
        cookies = load_cookies()
        self._x_hd = get_x_hd(cookies)
        self._session.cookies.update(cookies)
        self._session.headers.update({"x-hd": self._x_hd})
        logger.info("Prematch cookies reloaded")

    async def close(self) -> None:
        await self._session.close()
