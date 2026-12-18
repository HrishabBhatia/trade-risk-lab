"""Runs app.py with a fake Yahoo Finance, so the tests need no network."""
import math, os, runpy, sys, types
from datetime import datetime
from zoneinfo import ZoneInfo
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [ROOT]
ET = ZoneInfo("America/New_York")
BASE = {"AAPL": 100.0, "SPY": 500.0, "NVDA": 120.0}


def session(day: str, base: float) -> pd.DataFrame:
    y, m, d = map(int, day.split("-"))
    start = datetime(y, m, d, 9, 30, tzinfo=ET)
    idx = pd.date_range(start, periods=390, freq="1min")
    # rises about 6% by late morning, then drifts back down
    path = [base * (1 + 0.06 * math.sin(math.pi * i / 260)) for i in range(390)]
    rows = []
    for i, c in enumerate(path):
        o = path[i - 1] if i else base
        rows.append({"Open": o, "High": max(o, c) * 1.0004, "Low": min(o, c) * 0.9996, "Close": c, "Volume": 1000})
    return pd.DataFrame(rows, index=idx)


class T:
    def __init__(self, t):
        self.t = t.upper()

    @property
    def fast_info(self):
        if self.t not in BASE:
            raise KeyError(self.t)
        return types.SimpleNamespace(last_price=BASE[self.t])

    def history(self, period="1d", interval="1m", **kw):
        if self.t not in BASE:
            return pd.DataFrame()
        days = ["2026-12-16", "2026-12-17", "2026-12-18"] if period == "5d" else ["2026-12-18"]
        return pd.concat([session(d, BASE[self.t]) for d in days])


fake = types.ModuleType("yfinance")
fake.Ticker = T
sys.modules["yfinance"] = fake
runpy.run_path(os.path.join(ROOT, "app.py"), run_name="__main__")
