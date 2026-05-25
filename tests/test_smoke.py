"""Smoke tests — no network calls, just structural checks."""
import asyncio
import pytest

from polyforge.bus import EventBus
from polyforge.agents.risk import RiskManager


def test_bus_pubsub():
    bus = EventBus()

    async def roundtrip():
        await bus.publish("t", {"x": 1})
        msg = await bus.subscribe("t")
        return msg["x"]

    assert asyncio.run(roundtrip()) == 1


def test_risk_pass_when_no_edge():
    bus = EventBus()
    rm = RiskManager(bus, max_position_usd=50, min_edge_bps=200)
    thesis = {"side": "YES", "confidence": 0.55}
    signal = {"best_bid": 0.50, "best_ask": 0.54}
    out = rm.size_position(thesis, signal)
    assert out["action"] == "PASS"


def test_risk_trade_when_edge():
    bus = EventBus()
    rm = RiskManager(bus, max_position_usd=50, min_edge_bps=200)
    thesis = {"side": "YES", "confidence": 0.80, "stop_loss": 0.4, "take_profit": 0.9, "time_stop_min": 30}
    signal = {"best_bid": 0.48, "best_ask": 0.50}
    out = rm.size_position(thesis, signal)
    assert out["action"] == "TRADE"
    assert out["stake_usd"] > 0
    assert out["stake_usd"] <= rm.max_position_usd
    assert out["edge_bps"] >= rm.min_edge_bps


def test_daily_cap_blocks():
    bus = EventBus()
    rm = RiskManager(bus, max_position_usd=50, daily_loss_cap_usd=20)
    rm.update_pnl(-25)
    assert rm.is_blocked() is True
