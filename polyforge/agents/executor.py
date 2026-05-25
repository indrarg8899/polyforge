"""Executor agent — submits orders (paper or live) and journals trades."""
import asyncio
import logging
import os
import sqlite3
import time
from pathlib import Path
from typing import Dict, Any

logger = logging.getLogger(__name__)


class Executor:
    """Submits orders to Polymarket CLOB or logs paper trades."""

    def __init__(self, bus, mode: str = "paper", db_path: str = None):
        self.bus = bus
        self.mode = mode
        self.db_path = db_path or os.getenv("DB_PATH", "./data/trades.db")
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _init_db(self) -> None:
        conn = sqlite3.connect(self.db_path)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS trades (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts INTEGER NOT NULL,
                mode TEXT NOT NULL,
                market_id TEXT,
                question TEXT,
                side TEXT,
                price REAL,
                stake_usd REAL,
                edge_bps INTEGER,
                stop_loss REAL,
                take_profit REAL,
                time_stop_min INTEGER,
                thesis_summary TEXT,
                status TEXT,
                exit_price REAL,
                pnl_usd REAL
            )
        """)
        conn.commit()
        conn.close()

    def journal(self, payload: Dict[str, Any]) -> int:
        order = payload["order"]
        thesis = payload["thesis"]
        conn = sqlite3.connect(self.db_path)
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO trades
            (ts, mode, market_id, question, side, price, stake_usd, edge_bps,
             stop_loss, take_profit, time_stop_min, thesis_summary, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            int(time.time()), self.mode,
            payload.get("market_id"), payload.get("question"),
            order["side"], order["price"], order["stake_usd"], order["edge_bps"],
            order.get("stop_loss"), order.get("take_profit"), order.get("time_stop_min"),
            thesis.get("reasoning_summary", "")[:500],
            "open",
        ))
        conn.commit()
        trade_id = cur.lastrowid
        conn.close()
        return trade_id

    async def submit_live(self, payload: Dict[str, Any]) -> bool:
        # Live CLOB submission goes here. Stubbed to keep this module dependency-free.
        logger.warning("live mode not enabled — falling back to paper journal")
        return False

    async def run(self):
        logger.info(f"Executor started in {self.mode} mode")
        while True:
            payload = await self.bus.subscribe("orders")
            trade_id = self.journal(payload)
            if self.mode == "live":
                ok = await self.submit_live(payload)
                logger.info(f"live submit trade {trade_id}: {'OK' if ok else 'FAIL'}")
            else:
                logger.info(f"paper trade {trade_id} logged: {payload['order']}")
            await asyncio.sleep(0.1)
