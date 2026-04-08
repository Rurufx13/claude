#!/usr/bin/env python3
"""
List all Telegram chats / groups / channels you belong to.
Use this to find the numeric IDs for TELEGRAM_GROUP_LIVE and
TELEGRAM_GROUP_PREMATCH in your .env file.

Usage:
  python list_chats.py
  python list_chats.py --filter 22bet
"""

import asyncio
import argparse
from loguru import logger
from telethon import TelegramClient
import config.settings as cfg


async def list_chats(name_filter: str = "") -> None:
    client = TelegramClient(
        cfg.SESSION_NAME,
        cfg.TELEGRAM_API_ID,
        cfg.TELEGRAM_API_HASH,
    )
    await client.start(phone=cfg.TELEGRAM_PHONE)

    print(f"\n{'ID':<22} {'Type':<16} Name")
    print("─" * 72)

    async for dialog in client.iter_dialogs():
        name  = dialog.name or "(no name)"
        dtype = type(dialog.entity).__name__

        if name_filter and name_filter.lower() not in name.lower():
            continue

        print(f"{dialog.id:<22} {dtype:<16} {name}")

    await client.disconnect()


def main() -> None:
    ap = argparse.ArgumentParser(description="List Telegram chats")
    ap.add_argument("--filter", default="", help="Filter by name (case-insensitive)")
    args = ap.parse_args()
    asyncio.run(list_chats(args.filter))


if __name__ == "__main__":
    main()
