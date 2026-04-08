"""
Loads cookies from session/cookies.txt and derives the x-hd header.

Supports two formats:
  1. Raw DevTools string:  "key=val; key2=val2; ..."   (copied from F12 → Headers)
  2. Netscape tab-format:  from browser extensions like EditThisCookie
"""

import urllib.parse
from pathlib import Path
from loguru import logger

from config.settings import COOKIES_PATH


def load_cookies(path: str = COOKIES_PATH) -> dict[str, str]:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(
            f"Cookies not found: {path}\n"
            "  → Open 22bet in Brave (with mobile data)\n"
            "  → F12 → Network → any request → Headers → Cookie\n"
            "  → Paste full value into session/cookies.txt"
        )

    raw = p.read_text(encoding="utf-8").strip()
    if not raw:
        raise ValueError(f"Cookies file is empty: {path}")

    cookies: dict[str, str] = {}
    first_line = raw.splitlines()[0]

    # ── Format 1: raw cookie string ───────────────────────────────────────────
    if "\t" not in first_line and "=" in first_line:
        for chunk in raw.replace("\n", ";").split(";"):
            chunk = chunk.strip()
            if not chunk or "=" not in chunk:
                continue
            key, _, val = chunk.partition("=")
            cookies[key.strip()] = val.strip()
        logger.debug(f"Parsed raw cookie string ({len(cookies)} cookies)")
        return cookies

    # ── Format 2: Netscape tab-separated ──────────────────────────────────────
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) >= 7:
            cookies[parts[5]] = parts[6]

    if not cookies:
        raise ValueError(
            "Could not parse cookies. Paste the raw DevTools cookie string "
            "(F12 → Network → Headers → Cookie) into session/cookies.txt"
        )

    logger.info(f"Loaded {len(cookies)} cookies")
    return cookies


def get_x_hd(cookies: dict[str, str]) -> str:
    """
    Derive the x-hd header from the hdt cookie.
    22bet validates this header server-side; without it most requests fail.
    The value is simply the URL-decoded hdt cookie (%2F → /).
    """
    hdt = cookies.get("hdt", "")
    if not hdt:
        logger.warning("Cookie 'hdt' missing — x-hd will be empty (requests may fail)")
    return urllib.parse.unquote(hdt)
