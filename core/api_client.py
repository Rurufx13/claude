"""
Live betting API client for 22bet.

Uses curl_cffi with Chrome TLS impersonation to bypass TLS fingerprinting.
Plain httpx/requests fail at 0% because 22bet checks the TLS Client Hello.

Endpoints:
  GET  /service-api/LiveFeed/GetGameZip   → game markets JSON
  POST /service-api/LiveBet-update/Open/UpdateCoupon  → pre-validate bet
  POST /datalinelive/putbetscommon         → place real bet

Anti-shadowban note:
  Success response:   {"Id": 80050938415, "Balance": 93.18, ...}
  Shadowban response: {"Id": 0, "Balance": 0, "betGUID": "abc-...", ...}
  The server silently accepts shadowbanned bets but never processes them.
"""

import json
from curl_cffi.requests import AsyncSession
from loguru import logger

from config.settings import BET22_BASE_URL, BET22_USER_ID
from core.session_loader import load_cookies, get_x_hd


_BROWSER_HEADERS = {
    "accept":             "application/json, text/plain, */*",
    "accept-language":    "es-ES,es;q=0.9,en;q=0.8",
    "sec-fetch-dest":     "empty",
    "sec-fetch-mode":     "cors",
    "sec-fetch-site":     "same-origin",
    "sec-ch-ua":          '"Chromium";v="124", "Google Chrome";v="124", "Not-A.Brand";v="99"',
    "sec-ch-ua-mobile":   "?0",
    "sec-ch-ua-platform": '"Windows"',
    "user-agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
}


class LiveApiClient:
    def __init__(self):
        cookies = load_cookies()
        self._x_hd = get_x_hd(cookies)
        self._session = AsyncSession(impersonate="chrome")
        self._session.cookies.update(cookies)
        self._session.headers.update({
            **_BROWSER_HEADERS,
            "authority":    "22best4play.com",
            "origin":       BET22_BASE_URL,
            "referer":      f"{BET22_BASE_URL}/es/live/",
            "content-type": "application/json",
            "x-hd":         self._x_hd,
        })
        logger.debug("LiveApiClient initialized")

    async def get_game_zip(self, game_id: int) -> dict | None:
        """Fetch live game data (markets, odds, event IDs)."""
        url = f"{BET22_BASE_URL}/service-api/LiveFeed/GetGameZip"
        params = {"id": game_id, "lng": "es", "cfmt": 1, "tz": 1}
        try:
            r = await self._session.get(url, params=params, timeout=10)
            r.raise_for_status()
            return r.json()
        except Exception as e:
            logger.error(f"GetGameZip({game_id}) failed: {e}")
            return None

    async def validate_coupon(
        self, game_id: int, event_id: int, coef: float
    ) -> dict | None:
        """
        Pre-validate bet before placing.
        Useful to detect odds changes without risking the actual bet.
        """
        url = f"{BET22_BASE_URL}/service-api/LiveBet-update/Open/UpdateCoupon"
        payload = {
            "Bets": [{
                "GameId":  game_id,
                "EventId": event_id,
                "Coef":    coef,
                "UserId":  BET22_USER_ID,
                "Kind":    1,
                "Live":    True,
            }]
        }
        try:
            r = await self._session.post(url, json=payload, timeout=10)
            r.raise_for_status()
            return r.json()
        except Exception as e:
            logger.error(f"UpdateCoupon failed: {e}")
            return None

    async def place_bet(
        self, game_id: int, event_id: int, coef: float, stake: float
    ) -> dict | None:
        """
        Place real bet.
        Returns raw API response — caller must check for shadowban.
        """
        url = f"{BET22_BASE_URL}/datalinelive/putbetscommon"
        payload = {
            "Bets": [{
                "GameId":  game_id,
                "EventId": event_id,
                "Coef":    coef,
                "UserId":  BET22_USER_ID,
                "Sum":     stake,
                "Kind":    1,
                "Live":    True,
            }]
        }
        try:
            r = await self._session.post(url, json=payload, timeout=15)
            r.raise_for_status()
            result = r.json()
            logger.debug(f"putbetscommon → {json.dumps(result)}")
            return result
        except Exception as e:
            logger.error(f"place_bet failed: {e}")
            return None

    async def reload_cookies(self) -> None:
        """Reload cookies from disk. Call when session expires (~6-12h)."""
        cookies = load_cookies()
        self._x_hd = get_x_hd(cookies)
        self._session.cookies.update(cookies)
        self._session.headers.update({"x-hd": self._x_hd})
        logger.info("Live cookies reloaded")

    async def close(self) -> None:
        await self._session.close()
