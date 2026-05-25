"""Analyst agent — enriches candidate markets with signals."""
import asyncio
import logging
from typing import Dict, Any, Optional
import httpx

logger = logging.getLogger(__name__)


class Analyst:
    """Pulls orderbook depth, anchor prices, computes structural signals."""

    CLOB_BASE = "https://clob.polymarket.com"
    COINBASE_BASE = "https://api.coinbase.com/v2"

    def __init__(self, bus):
        self.bus = bus
        self._client = httpx.AsyncClient(timeout=10.0)

    async def get_orderbook(self, token_id: str) -> Optional[Dict[str, Any]]:
        try:
            r = await self._client.get(f"{self.CLOB_BASE}/book", params={"token_id": token_id})
            return r.json() if r.status_code == 200 else None
        except Exception as e:
            logger.warning(f"orderbook fetch fail: {e}")
            return None

    async def get_coinbase_spot(self, pair: str = "BTC-USD") -> Optional[float]:
        try:
            r = await self._client.get(f"{self.COINBASE_BASE}/prices/{pair}/spot")
            if r.status_code == 200:
                return float(r.json()["data"]["amount"])
        except Exception:
            pass
        return None

    def compute_signals(self, market: Dict, orderbook: Optional[Dict],
                        anchor_price: Optional[float]) -> Dict[str, Any]:
        bids = orderbook.get("bids", []) if orderbook else []
        asks = orderbook.get("asks", []) if orderbook else []

        bid_depth = sum(float(b.get("size", 0)) for b in bids[:5])
        ask_depth = sum(float(a.get("size", 0)) for a in asks[:5])

        best_bid = float(bids[0]["price"]) if bids else 0.0
        best_ask = float(asks[0]["price"]) if asks else 1.0

        return {
            "market_id": market.get("id"),
            "question": market.get("question", "")[:200],
            "best_bid": best_bid,
            "best_ask": best_ask,
            "spread_bps": int((best_ask - best_bid) * 10000),
            "bid_depth_usd": bid_depth * best_bid,
            "ask_depth_usd": ask_depth * best_ask,
            "anchor_price": anchor_price,
            "volume_24h": float(market.get("volume24hr") or 0),
            "end_time": market.get("endDate"),
        }

    async def run(self):
        logger.info("Analyst started")
        while True:
            market = await self.bus.subscribe("candidates")
            tokens = market.get("clobTokenIds") or []
            token_id = tokens[0] if tokens else None
            ob = await self.get_orderbook(token_id) if token_id else None

            anchor = None
            q = (market.get("question") or "").lower()
            if "btc" in q or "bitcoin" in q:
                anchor = await self.get_coinbase_spot("BTC-USD")
            elif "eth" in q or "ethereum" in q:
                anchor = await self.get_coinbase_spot("ETH-USD")

            signals = self.compute_signals(market, ob, anchor)
            await self.bus.publish("signals", signals)
