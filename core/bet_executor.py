"""
BetExecutor — full bet placement flow per signal.

Steps:
  1. Resolve market  → event_id + live_coef from API
  2. Odds tolerance  → bail if market moved too much
  3. DRY_RUN guard   → log only, no money spent
  4. Place bet       → POST to 22bet API
  5. Classify result → success / shadowban / api_error

Shadowban detection:
  Real bet:  response["Id"] != 0
  Shadowban: response["Id"] == 0  AND  "betGUID" present in response
  The server lies — it returns 200 but silently discards the bet.
"""

from dataclasses import dataclass, field
from typing import Optional
from loguru import logger

import config.settings as cfg
from core.market_resolver import MarketResolver
from core.message_parser import BettingSignal


@dataclass
class ExecutionResult:
    success:   bool
    reason:    str
    bet_id:    Optional[int]   = None
    shadowban: bool            = False
    coef_used: float           = 0.0
    stake:     float           = 0.0
    bet_guid:  Optional[str]   = None
    # stats for logging
    signal_odds: float         = 0.0
    odds_drop:   float         = 0.0

    def __str__(self) -> str:
        if self.success:
            return (
                f"✓ PLACED  bet_id={self.bet_id}  "
                f"stake={self.stake}€ @{self.coef_used}  "
                f"(signal={self.signal_odds}, drop={self.odds_drop:.1%})"
            )
        if self.shadowban:
            return f"✗ SHADOWBAN  betGUID={self.bet_guid}"
        return f"– SKIP  reason={self.reason}"


class BetExecutor:
    def __init__(self, api_client, dry_run: bool = cfg.DRY_RUN):
        self._client   = api_client
        self._resolver = MarketResolver(api_client)
        self._dry_run  = dry_run

    async def execute(self, signal: BettingSignal) -> ExecutionResult:
        logger.info(
            f"[{signal.source.upper()}] {signal.market_type} "
            f"P={signal.market_param} @{signal.odds}  game={signal.game_id}"
        )

        # ── 1. Resolve market ─────────────────────────────────────────────────
        resolved = await self._resolver.resolve(
            signal.game_id, signal.market_type, signal.market_param
        )
        if resolved is None:
            return ExecutionResult(success=False, reason="market_not_found")

        live_coef      = resolved.coef
        event_id       = resolved.event_id
        actual_game_id = resolved.game_id   # corners use subgame id

        logger.debug(
            f"Resolved: event_id={event_id} live_coef={live_coef}  "
            f"(game_id={actual_game_id})"
        )

        # ── 2. Odds tolerance check ───────────────────────────────────────────
        drop = (signal.odds - live_coef) / signal.odds
        if drop > cfg.ODDS_TOLERANCE:
            logger.warning(
                f"Odds dropped {drop:.1%}: signal={signal.odds} → live={live_coef}  "
                f"(tolerance={cfg.ODDS_TOLERANCE:.1%})"
            )
            return ExecutionResult(
                success=False, reason="odds_dropped",
                signal_odds=signal.odds, coef_used=live_coef, odds_drop=drop,
            )

        stake = min(max(cfg.STAKE_UNIT, cfg.MIN_STAKE), cfg.MAX_STAKE)

        # ── 3. DRY_RUN ────────────────────────────────────────────────────────
        if self._dry_run:
            logger.info(
                f"[DRY RUN] Would bet {stake}€ @{live_coef}  "
                f"(signal={signal.odds}, drop={drop:.1%})"
            )
            return ExecutionResult(
                success=False, reason="dry_run",
                coef_used=live_coef, stake=stake,
                signal_odds=signal.odds, odds_drop=drop,
            )

        # ── 4. Place bet ──────────────────────────────────────────────────────
        response = await self._client.place_bet(
            actual_game_id, event_id, live_coef, stake
        )
        if response is None:
            return ExecutionResult(success=False, reason="api_error")

        result = _classify(response, live_coef, stake)
        result.signal_odds = signal.odds
        result.odds_drop   = drop
        return result


def _classify(response: dict, coef: float, stake: float) -> ExecutionResult:
    """
    Interpret raw API response.

    Known success format:   {"Id": 80050938415, "Balance": 93.18, ...}
    Known shadowban format: {"Id": 0, "Balance": 0, "betGUID": "...", ...}
    """
    bet_id   = response.get("Id",      0)
    balance  = response.get("Balance", 0)
    bet_guid = response.get("betGUID", "")

    if bet_id and int(bet_id) != 0:
        logger.success(
            f"BET PLACED  id={bet_id}  stake={stake}€ @{coef}  "
            f"balance={balance}€"
        )
        return ExecutionResult(
            success=True, reason="ok",
            bet_id=int(bet_id), coef_used=coef, stake=stake,
        )

    if bet_guid:
        logger.warning(
            f"SHADOWBAN  betGUID={bet_guid}  "
            f"(server accepted but will not process)"
        )
        return ExecutionResult(
            success=False, reason="shadowban",
            shadowban=True, bet_guid=bet_guid,
        )

    logger.error(f"Unknown API response: {response}")
    return ExecutionResult(success=False, reason=f"unknown:{response}")
