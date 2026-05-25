"""Risk Manager agent — sizing, correlation, daily loss cap."""
import logging
import os
from typing import Dict, Any
from datetime import datetime, timezone

logger = logging.getLogger(__name__)


class RiskManager:
    """Translates a trade thesis into a sized order with hard risk caps."""

    def __init__(self, bus,
                 max_position_usd: float = 50.0,
                 daily_loss_cap_usd: float = 20.0,
                 kelly_fraction: float = 0.25,
                 min_edge_bps: int = 200):
        self.bus = bus
        self.max_position_usd = float(os.getenv("MAX_POSITION_USD", max_position_usd))
        self.daily_loss_cap_usd = float(os.getenv("DAILY_LOSS_CAP_USD", daily_loss_cap_usd))
        self.kelly_fraction = float(os.getenv("KELLY_FRACTION", kelly_fraction))
        self.min_edge_bps = int(os.getenv("MIN_EDGE_BPS", min_edge_bps))
        self._daily_pnl: Dict[str, float] = {}

    def _today_key(self) -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m-%d")

    def update_pnl(self, realized_usd: float) -> None:
        k = self._today_key()
        self._daily_pnl[k] = self._daily_pnl.get(k, 0.0) + realized_usd

    def is_blocked(self) -> bool:
        return self._daily_pnl.get(self._today_key(), 0.0) <= -self.daily_loss_cap_usd

    def size_position(self, thesis: Dict[str, Any], signal: Dict[str, Any]) -> Dict[str, Any]:
        confidence = float(thesis.get("confidence", 0.0))
        side = thesis.get("side")
        price = signal["best_ask"] if side == "YES" else (1.0 - signal["best_bid"])
        if price <= 0 or price >= 1:
            return {"action": "PASS", "reason": "degenerate price"}

        # Edge: confidence vs implied probability
        implied = price
        edge = confidence - implied
        edge_bps = int(edge * 10000)
        if edge_bps < self.min_edge_bps:
            return {"action": "PASS", "reason": f"edge {edge_bps} bps below {self.min_edge_bps}"}

        # Kelly with fraction
        kelly = max(0.0, edge / (1.0 - price))
        stake_frac = min(kelly * self.kelly_fraction, 1.0)
        stake_usd = round(stake_frac * self.max_position_usd, 2)
        if stake_usd < 1.0:
            return {"action": "PASS", "reason": "stake below $1"}

        return {
            "action": "TRADE",
            "side": side,
            "price": round(price, 4),
            "stake_usd": stake_usd,
            "edge_bps": edge_bps,
            "stop_loss": thesis.get("stop_loss"),
            "take_profit": thesis.get("take_profit"),
            "time_stop_min": thesis.get("time_stop_min"),
        }

    async def run(self):
        logger.info(f"RiskManager started — max ${self.max_position_usd} / daily cap ${self.daily_loss_cap_usd}")
        while True:
            payload = await self.bus.subscribe("theses")
            if self.is_blocked():
                logger.warning("daily loss cap hit — skipping")
                continue
            thesis = payload["thesis"]
            order = self.size_position(thesis, payload)
            if order["action"] == "TRADE":
                await self.bus.publish("orders", {**payload, "order": order})
            else:
                logger.info(f"skip: {order['reason']}")
