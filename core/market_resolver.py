"""
Resolves market descriptions to API event IDs within GetGameZip JSON.

GetGameZip JSON structure (live and pre-match share the same format):
  {
    "GE": [                          ← main game markets
      {"T": 1,  "P": null, "C": 1.85, "Id": 111111},   # 1X2 home
      {"T": 2,  "P": null, "C": 3.40, "Id": 111112},   # draw
      {"T": 3,  "P": null, "C": 5.20, "Id": 111113},   # away
      {"T": 9,  "P": "2.5","C": 1.72, "Id": 111114},   # total over 2.5
      {"T": 10, "P": "2.5","C": 2.05, "Id": 111115},   # total under 2.5
      ...
    ],
    "SG": [                          ← subgames (corners, cards, etc.)
      {"I": 51234568, "TG": "Saques de esquina", "P": null},
      {"I": 51234569, "TG": "Saques de esquina", "P": "1"},   # 1st half
    ]
  }

Corners are in a subgame with TG containing "esquina" (Spanish, NOT "corner").
Resolution requires TWO GetGameZip calls: main game → subgame ID → subgame markets.

The JSON structure can vary slightly between API versions (flat list, grouped by
category, nested under "Value"). _extract_ge() handles known variations.
"""

from dataclasses import dataclass
from typing import Any
from loguru import logger


# ── Market type → (T value, needs_subgame) ───────────────────────────────────
MARKET_T: dict[str, tuple[int, bool]] = {
    "1x2_home":      (1,  False),
    "1x2_draw":      (2,  False),
    "1x2_away":      (3,  False),
    "ah_home":       (7,  False),
    "ah_away":       (8,  False),
    "total_over":    (9,  False),
    "total_under":   (10, False),
    "team1_over":    (11, False),
    "team1_under":   (12, False),
    "team2_over":    (13, False),
    "team2_under":   (14, False),
    "corners_over":  (9,  True),
    "corners_under": (10, True),
}


@dataclass
class ResolvedEvent:
    event_id: int
    game_id:  int    # may differ from signal game_id (subgame for corners)
    coef:     float
    market_type:  str
    market_param: float | None


class MarketResolver:
    def __init__(self, api_client):
        self._client = api_client

    async def resolve(
        self,
        game_id:      int,
        market_type:  str,
        market_param: float | None,
    ) -> ResolvedEvent | None:
        if market_type not in MARKET_T:
            logger.error(f"Unknown market type: '{market_type}'")
            return None

        target_t, needs_subgame = MARKET_T[market_type]

        if needs_subgame:
            return await self._resolve_subgame(
                game_id, target_t, market_param, market_type
            )

        data = await self._client.get_game_zip(game_id)
        if data is None:
            return None

        ev = self._find_event(data, target_t, market_param)
        if ev:
            return ResolvedEvent(
                event_id=ev["Id"], game_id=game_id,
                coef=ev["C"], market_type=market_type, market_param=market_param,
            )

        logger.warning(
            f"Event not found: T={target_t} P={market_param} in game {game_id}"
        )
        return None

    # ── Corners ───────────────────────────────────────────────────────────────

    async def _resolve_subgame(
        self,
        game_id:      int,
        target_t:     int,
        market_param: float | None,
        market_type:  str,
    ) -> ResolvedEvent | None:
        """Two-step resolution: find corners subgame ID, then resolve within it."""
        data = await self._client.get_game_zip(game_id)
        if data is None:
            return None

        subgame_id = self._find_corners_subgame(data)
        if not subgame_id:
            logger.warning(f"No corners subgame found for game {game_id}")
            return None

        logger.debug(f"Corners subgame ID: {subgame_id}")
        sub_data = await self._client.get_game_zip(subgame_id)
        if sub_data is None:
            return None

        ev = self._find_event(sub_data, target_t, market_param)
        if ev:
            return ResolvedEvent(
                event_id=ev["Id"], game_id=subgame_id,
                coef=ev["C"], market_type=market_type, market_param=market_param,
            )

        logger.warning(
            f"Corner event T={target_t} P={market_param} not found in subgame {subgame_id}"
        )
        return None

    def _find_corners_subgame(self, data: dict) -> int | None:
        """
        Find the general corners subgame ID.
        Prefers P=None (full match) over P="1" or P="2" (halves).
        TG field is in Spanish: 'Saques de esquina' — NOT 'corners'.
        """
        sg_list = self._extract_sg(data)
        if not sg_list:
            all_tgs = []
        else:
            all_tgs = [s.get("TG", "") for s in sg_list]

        candidates = [
            sg for sg in sg_list
            if "esquina" in str(sg.get("TG", "")).lower()
        ]

        if not candidates:
            if sg_list:
                logger.debug(f"No 'esquina' subgame. Available TGs: {all_tgs}")
            return None

        # Prefer general (P=None) over halves (P="1"/"2")
        general = next((sg for sg in candidates if sg.get("P") is None), None)
        chosen  = general or candidates[0]

        return chosen.get("I") or chosen.get("Id")

    # ── JSON parsing helpers ──────────────────────────────────────────────────

    def _find_event(
        self, data: dict, target_t: int, target_p: float | None
    ) -> dict | None:
        events = self._extract_ge(data)
        for ev in events:
            if not isinstance(ev, dict):
                continue
            t    = ev.get("T")
            p    = ev.get("P")
            c    = ev.get("C")
            eid  = ev.get("Id") or ev.get("I")

            if t != target_t:
                continue

            if target_p is None:
                if p is None:
                    return {"Id": eid, "C": float(c)}
            else:
                if p is not None:
                    try:
                        if abs(float(p) - float(target_p)) < 0.01:
                            return {"Id": eid, "C": float(c)}
                    except (ValueError, TypeError):
                        pass

        return None

    def _extract_ge(self, data: Any) -> list[dict]:
        """
        Extract flat list of market events from various known JSON structures.

        Known structures:
          A) {"GE": [{"T":1, "P":null, "C":1.85, "Id":111}, ...]}
          B) {"GE": [{"G": [{"T":1, ...}, ...]}, ...]}   (grouped by category)
          C) {"Value": {"GE": [...]}}                     (wrapped in Value key)
          D) {"GE": [[1, null, 1.85, 111], ...]}         (array-of-arrays)
        """
        if isinstance(data, dict) and "Value" in data:
            data = data["Value"]

        if not isinstance(data, dict):
            return []

        ge = data.get("GE", [])
        if not ge:
            return []

        result: list[dict] = []
        for item in ge:
            if isinstance(item, dict):
                if "T" in item:                      # Structure A
                    result.append(item)
                elif "G" in item:                    # Structure B
                    result.extend(
                        ev for ev in item["G"] if isinstance(ev, dict)
                    )
            elif isinstance(item, list) and len(item) >= 4:  # Structure D
                result.append({
                    "T": item[0], "P": item[1],
                    "C": item[2], "Id": item[3],
                })

        return result

    def _extract_sg(self, data: Any) -> list[dict]:
        if isinstance(data, dict) and "Value" in data:
            data = data["Value"]
        if isinstance(data, dict):
            return data.get("SG", [])
        return []
