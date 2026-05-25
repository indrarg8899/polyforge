"""PolyForge runtime — wires all agents together."""
import argparse
import asyncio
import logging
import os
from dotenv import load_dotenv

from polyforge.bus import EventBus
from polyforge.agents.scout import Scout
from polyforge.agents.analyst import Analyst
from polyforge.agents.reasoner import Reasoner
from polyforge.agents.risk import RiskManager
from polyforge.agents.executor import Executor


def setup_logging(level: str = "INFO") -> None:
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(name)-22s | %(levelname)-7s | %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )


async def main(mode: str) -> None:
    load_dotenv()
    setup_logging(os.getenv("LOG_LEVEL", "INFO"))
    bus = EventBus()
    scout = Scout(bus)
    analyst = Analyst(bus)
    reasoner = Reasoner(bus)
    risk = RiskManager(bus)
    executor = Executor(bus, mode=mode)

    logging.info(f"PolyForge starting in {mode} mode")
    await asyncio.gather(
        scout.run(), analyst.run(), reasoner.run(), risk.run(), executor.run(),
    )


def cli() -> None:
    p = argparse.ArgumentParser(prog="polyforge")
    p.add_argument("--mode", choices=["paper", "live"], default="paper")
    args = p.parse_args()
    asyncio.run(main(args.mode))


if __name__ == "__main__":
    cli()
