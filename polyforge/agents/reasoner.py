"""Reasoner agent — long-chain CoT via Xiaomi MiMo V2.5 Pro."""
import json
import logging
import os
from typing import Dict, Any, Optional
from openai import AsyncOpenAI

logger = logging.getLogger(__name__)


REASONING_PROMPT = """You are the trading reasoner for a Polymarket multi-agent system.
Given the market signal below, perform LONG-CHAIN reasoning in this exact order:

1. RESTATE the binary question and the resolution rule.
2. IDENTIFY the oracle / settlement source (price feed, judge, smart contract).
3. CROSS-CHECK anchor price vs market-implied price; flag any gap > 50 bps as suspicious.
4. SEARCH for counter-evidence (settlement timing, oracle desync, narrative shift).
5. PROPOSE a directional thesis (BUY YES, BUY NO, or PASS) with confidence 0.0-1.0.
6. DEFINE exit conditions: stop-loss price, take-profit price, time-stop minutes.
7. RETURN a JSON object with keys: thesis, side, confidence, stop_loss, take_profit, time_stop_min, reasoning_summary.

Be ruthless about PASS — most markets have no edge. Only return BUY YES/NO when steps 3-4 produce a concrete asymmetry.

Signal:
{signal}

Respond with ONLY the JSON object, no prose."""


class Reasoner:
    """Wraps MiMo V2.5 Pro for trade thesis generation."""

    def __init__(self, bus, model: Optional[str] = None):
        self.bus = bus
        self.model = model or os.getenv("MIMO_MODEL", "mimo-v2.5-pro")
        self._client = AsyncOpenAI(
            api_key=os.getenv("MIMO_API_KEY", ""),
            base_url=os.getenv("MIMO_BASE_URL", "https://api.moonshot.cn/v1"),
        )

    async def reason(self, signal: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        try:
            resp = await self._client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "You output strict JSON only."},
                    {"role": "user", "content": REASONING_PROMPT.format(signal=json.dumps(signal, indent=2))},
                ],
                temperature=0.2,
                max_tokens=1500,
            )
            text = resp.choices[0].message.content.strip()
            if text.startswith("```"):
                text = text.split("```")[1]
                if text.startswith("json"):
                    text = text[4:]
            return json.loads(text)
        except Exception as e:
            logger.error(f"Reasoner failed: {e}")
            return None

    async def run(self):
        logger.info("Reasoner started")
        while True:
            signal = await self.bus.subscribe("signals")
            thesis = await self.reason(signal)
            if thesis and thesis.get("side") in ("YES", "NO"):
                payload = {**signal, "thesis": thesis}
                await self.bus.publish("theses", payload)
                logger.info(f"thesis: {thesis.get('side')} @ confidence {thesis.get('confidence')}")
