"""
Dual-channel Telegram listener with sequential bet queue.

Architecture:
  ┌─────────────────────┐     ┌──────────────────────────┐
  │  22 Bet LIVES V2    │ ──► │                          │
  │  (live channel)     │     │   asyncio.Queue          │──► _consumer()
  │                     │     │                          │      (one at a time)
  │  1XBET EV 2.0       │ ──► │                          │
  │  (prematch channel) │     └──────────────────────────┘
  └─────────────────────┘

Why sequential:
  Parallel API calls from the same account are a strong bot signal.
  Sequential + random 5-12s delay between real bets mimics human behavior.
  Signals that fail odds check don't add delay (never reached the server).
"""

import asyncio
import random
from loguru import logger
from telethon import TelegramClient, events
from telethon.errors import FloodWaitError

import config.settings as cfg
import core.message_parser as live_parser
import core.message_parser_1xbet as prematch_parser
from core.bet_executor import BetExecutor, ExecutionResult
from core.message_parser import BettingSignal


class DualChannelListener:
    def __init__(
        self,
        live_executor:     BetExecutor,
        prematch_executor: BetExecutor,
    ):
        self._live_exec     = live_executor
        self._prematch_exec = prematch_executor
        self._queue: asyncio.Queue[tuple[BettingSignal, BetExecutor]] = (
            asyncio.Queue()
        )

    async def start(self, client: TelegramClient) -> None:
        logger.info(
            f"Listening:\n"
            f"  LIVE     → group {cfg.TELEGRAM_GROUP_LIVE}\n"
            f"  PREMATCH → group {cfg.TELEGRAM_GROUP_PREMATCH}\n"
            f"  DRY_RUN  = {cfg.DRY_RUN}"
        )

        @client.on(events.NewMessage(chats=cfg.TELEGRAM_GROUP_LIVE))
        async def on_live(event: events.NewMessage.Event) -> None:
            text   = event.raw_text or ""
            signal = live_parser.parse(text)
            if signal:
                qsize = self._queue.qsize()
                logger.info(
                    f"LIVE signal queued  market={signal.market_type} "
                    f"@{signal.odds}  game={signal.game_id}  "
                    f"(queue depth: {qsize})"
                )
                await self._queue.put((signal, self._live_exec))
            else:
                logger.debug(f"LIVE msg ignored: {text[:80]!r}")

        @client.on(events.NewMessage(chats=cfg.TELEGRAM_GROUP_PREMATCH))
        async def on_prematch(event: events.NewMessage.Event) -> None:
            text   = event.raw_text or ""
            signal = prematch_parser.parse(text)
            if signal:
                qsize = self._queue.qsize()
                logger.info(
                    f"PREMATCH signal queued  market={signal.market_type} "
                    f"@{signal.odds}  game={signal.game_id}  "
                    f"(queue depth: {qsize})"
                )
                await self._queue.put((signal, self._prematch_exec))
            else:
                logger.debug(f"PREMATCH msg ignored: {text[:80]!r}")

        consumer = asyncio.create_task(self._consumer())
        logger.info("Bot running — Ctrl+C to stop")
        try:
            await client.run_until_disconnected()
        except FloodWaitError as e:
            logger.error(f"Telegram flood wait: {e.seconds}s")
            await asyncio.sleep(e.seconds)
        finally:
            consumer.cancel()
            logger.info("Listener stopped")

    async def _consumer(self) -> None:
        """Process signals one at a time. Add delay only after server-reached bets."""
        while True:
            signal, executor = await self._queue.get()
            try:
                result: ExecutionResult = await executor.execute(signal)
                logger.info(str(result))

                # Only slow down when the server actually processed something
                # (success OR shadowban means we hit the API)
                if result.success or result.shadowban:
                    delay = random.uniform(cfg.QUEUE_DELAY_MIN, cfg.QUEUE_DELAY_MAX)
                    logger.debug(f"Delay {delay:.1f}s before next bet...")
                    await asyncio.sleep(delay)

            except Exception:
                logger.exception("Unhandled error in consumer")
            finally:
                self._queue.task_done()
