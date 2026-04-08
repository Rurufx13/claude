#!/usr/bin/env python3
"""
22bet Auto-Bet v3 — Entry point

Usage:
  python main.py                             normal mode (DRY_RUN from .env)
  python main.py --dry-run                   force dry run
  python main.py --healthcheck               verify cookies + Telegram config
  python main.py --test-bet <URL> <odds>     simulate one signal end-to-end
"""

import asyncio
import argparse
import os
import sys
from loguru import logger
from telethon import TelegramClient

import config.settings as cfg
from core.api_client import LiveApiClient
from core.api_client_prematch import PrematchApiClient
from core.bet_executor import BetExecutor
from core.telegram_listener import DualChannelListener
from core.session_loader import load_cookies


# ── Logging ───────────────────────────────────────────────────────────────────

def _setup_logging() -> None:
    os.makedirs("logs", exist_ok=True)
    logger.remove()
    logger.add(
        sys.stdout,
        level="INFO",
        format="<green>{time:HH:mm:ss}</green> | <level>{level:<8}</level> | {message}",
        colorize=True,
    )
    logger.add(
        "logs/bot.log",
        level="DEBUG",
        rotation="10 MB",
        retention="7 days",
        compression="gz",
        encoding="utf-8",
    )


# ── Healthcheck ───────────────────────────────────────────────────────────────

async def _healthcheck() -> None:
    logger.info("── Healthcheck ──────────────────────────────────────────")

    # Cookies
    try:
        cookies = load_cookies()
        logger.info(f"  Cookies    : OK ({len(cookies)} loaded)")
        has_hdt = "hdt" in cookies
        logger.info(f"  hdt cookie : {'OK' if has_hdt else 'MISSING (x-hd will be empty)'}")
    except Exception as e:
        logger.error(f"  Cookies    : FAIL — {e}")
        return

    # API clients
    try:
        LiveApiClient()
        logger.info("  LiveApiClient     : OK")
    except Exception as e:
        logger.error(f"  LiveApiClient     : FAIL — {e}")

    try:
        PrematchApiClient()
        logger.info("  PrematchApiClient : OK")
    except Exception as e:
        logger.error(f"  PrematchApiClient : FAIL — {e}")

    # Telegram config
    if not cfg.TELEGRAM_API_ID or not cfg.TELEGRAM_API_HASH:
        logger.warning("  Telegram : API_ID/HASH not set in .env")
    else:
        logger.info(f"  Telegram : configured (phone={cfg.TELEGRAM_PHONE})")

    logger.info(f"  DRY_RUN        : {cfg.DRY_RUN}")
    logger.info(f"  STAKE_UNIT     : {cfg.STAKE_UNIT}€")
    logger.info(f"  MAX_STAKE      : {cfg.MAX_STAKE}€")
    logger.info(f"  ODDS_TOLERANCE : {cfg.ODDS_TOLERANCE}")
    logger.info(f"  LIVE group     : {cfg.TELEGRAM_GROUP_LIVE}")
    logger.info(f"  PREMATCH group : {cfg.TELEGRAM_GROUP_PREMATCH}")
    logger.info("── Healthcheck done ─────────────────────────────────────")


# ── Single-bet test ───────────────────────────────────────────────────────────

async def _test_bet(url: str, odds_str: str) -> None:
    """Parse and dry-execute one signal without connecting to Telegram."""
    import core.message_parser as lp
    import core.message_parser_1xbet as pp

    odds = float(odds_str.replace(",", "."))
    text = f"Test signal\n{url}\n@{odds}"

    signal = lp.parse(text) or pp.parse(text)
    if not signal:
        logger.error(f"Could not parse signal from URL: {url}")
        logger.info("Check that the URL matches expected format:")
        logger.info("  Live:     https://22best4play.com/.../live/.../<game_id>-...")
        logger.info("  Prematch: https://1xbet.es/.../line/.../<game_id>-...")
        return

    logger.info(f"Parsed: {signal}")

    if signal.source == "live":
        client = LiveApiClient()
    else:
        client = PrematchApiClient()

    executor = BetExecutor(client, dry_run=True)
    result   = await executor.execute(signal)
    logger.info(str(result))
    await client.close()


# ── Main bot ──────────────────────────────────────────────────────────────────

async def _run_bot() -> None:
    live_client     = LiveApiClient()
    prematch_client = PrematchApiClient()

    live_executor     = BetExecutor(live_client)
    prematch_executor = BetExecutor(prematch_client)

    listener  = DualChannelListener(live_executor, prematch_executor)
    tg_client = TelegramClient(
        cfg.SESSION_NAME,
        cfg.TELEGRAM_API_ID,
        cfg.TELEGRAM_API_HASH,
    )

    await tg_client.start(phone=cfg.TELEGRAM_PHONE)
    me = await tg_client.get_me()
    logger.info(f"Telegram logged in as: {me.username or me.first_name}")

    try:
        await listener.start(tg_client)
    finally:
        await live_client.close()
        await prematch_client.close()
        await tg_client.disconnect()


# ── Entry point ───────────────────────────────────────────────────────────────

def main() -> None:
    _setup_logging()

    ap = argparse.ArgumentParser(description="22bet Auto-Bet v3")
    ap.add_argument("--healthcheck", action="store_true",
                    help="Check cookies and configuration")
    ap.add_argument("--test-bet", nargs=2, metavar=("URL", "ODDS"),
                    help="Simulate one signal without placing a bet")
    ap.add_argument("--dry-run", action="store_true",
                    help="Force DRY_RUN=true regardless of .env")
    args = ap.parse_args()

    if args.dry_run:
        cfg.DRY_RUN = True
        logger.info("Forced DRY_RUN=true (--dry-run flag)")

    if args.healthcheck:
        asyncio.run(_healthcheck())

    elif args.test_bet:
        asyncio.run(_test_bet(args.test_bet[0], args.test_bet[1]))

    else:
        if cfg.DRY_RUN:
            logger.warning(
                "DRY_RUN=true — bot will run but NO real bets will be placed.\n"
                "Set DRY_RUN=false in .env only after full validation."
            )
        asyncio.run(_run_bot())


if __name__ == "__main__":
    main()
