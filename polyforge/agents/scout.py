"""Scout agent — polls Polymarket markets and surfaces candidates."""
import asyncio
import logging
from typing import List, Dict, Any
import httpx

logger = logging.getLogger(__name__)


class Scout:
    """Polls Polymarket Gamma API and pushes candidate markets to bus."""

    GAMMA_BASE = "https://gamma-api.polymarket.com"

    def __init__(self, bus, poll_interval: int = 15,
                 min_volume_usd: float = 10000,
                 max_time_to_resolve_h: float = 24):
        self.bus = bus
        self.poll_interval = poll_interval
        self.min_volume_usd = min_volume_usd
        self.max_time_to_resolve_h = max_time_to_resolve_h
        self._client = httpx.AsyncClient(timeout=10.0)

    async def fetch_active_markets(self) -> List[Dict[str, Any]]:
        try:
            r = await self._client.get(
                f"{self.GAMMA_BASE}/markets",
                params={"active": "true", "closed": "false", "limit": 200},
            )
            r.raise_for_status()
            return r.json()
        except Exception as e:
            logger.error(f"Scout fetch error: {e}")
            return []

    def filter_candidates(self, markets: List[Dict]) -> List[Dict]:
        out = []
        for m in markets:
            try:
                vol = float(m.get("volume24hr") or 0)
                if vol < self.min_volume_usd:
                    continue
                spread = float(m.get("spread") or 1.0)
                if spread > 0.05:
                    continue
                out.append(m)
            except (TypeError, ValueError):
                continue
        return out

    async def run(self):
        logger.info("Scout started")
        while True:
            markets = await self.fetch_active_markets()
            candidates = self.filter_candidates(markets)
            for c in candidates:
                await self.bus.publish("candidates", c)
            logger.info(f"Scout cycle: {len(candidates)} candidates from {len(markets)} markets")
            await asyncio.sleep(self.poll_interval)
