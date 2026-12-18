"""Offline checks for the order and risk engine. Run: python tests/test_engine.py"""
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import engine as E  # noqa: E402

FAILS = []


def ok(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        FAILS.append(msg)


def T(day, hh, mm):
    return datetime(2026, 12, day, hh, mm, tzinfo=E.ET).timestamp()


def bar(t, o, h, l, c):
    return {"t": t, "o": o, "h": h, "l": l, "c": c}


def acct(cash=10000.0, **kw):
    base = {"slippage_bps": 0.0, "require_stop": False, "strict_risk": False, "max_position_pct": 100.0,
            "max_trades_day": 50, "max_open_positions": 10, "reg_fees": False}
    base.update(kw)
    st = E.new_account(cash, base)
    E.sync_day(st, "2026-12-16", T(16, 9, 0))
    return st


def put(st, sym, px):
    st["prices"][sym] = px


# ---------------- order types
st = acct(); put(st, "AAA", 100.0)
r = E.place(st, {"sym": "AAA", "side": "buy", "qty": 10, "type": "market"}, T(16, 9, 31))
ok(r["ok"], "market buy accepted")
E.process_bar(st, "AAA", bar(T(16, 9, 31), 100, 101, 99, 100.5))
ok(st["orders"][-1]["status"] == "working", "a bar that began before the order doesn't fill it")
E.process_bar(st, "AAA", bar(T(16, 9, 32), 100.2, 101, 99, 100.5))
ok(st["positions"]["AAA"]["qty"] == 10 and abs(st["cash"] - (10000 - 1002)) < 1e-6, "market fills at the next bar's open")

st = acct(slippage_bps=10); put(st, "AAA", 100.0)
E.place(st, {"sym": "AAA", "side": "buy", "qty": 10, "type": "market"}, T(16, 9, 31))
E.process_bar(st, "AAA", bar(T(16, 9, 32), 100.0, 101, 99, 100.5))
ok(st["fills"][-1]["px"] == 100.10, "market buy pays 10 bps slippage (100.10)")

st = acct(); put(st, "AAA", 100.0)
E.place(st, {"sym": "AAA", "side": "buy", "qty": 10, "type": "limit", "limit": 98.0}, T(16, 9, 31))
E.process_bar(st, "AAA", bar(T(16, 9, 32), 99.5, 100, 98.5, 99))
ok("AAA" not in st["positions"], "buy limit 98 waits while the low is 98.50")
E.process_bar(st, "AAA", bar(T(16, 9, 33), 99, 99.2, 97.5, 98))
ok(st["fills"][-1]["px"] == 98.0, "buy limit fills at 98 when the low reaches it")
E.process_bar(st, "AAA", bar(T(16, 9, 34), 98, 98, 98, 98))
r = E.place(st, {"sym": "AAA", "side": "buy", "qty": 5, "type": "limit", "limit": 97.0}, T(16, 9, 34))
E.process_bar(st, "AAA", bar(T(16, 9, 35), 96.0, 96.5, 95.5, 96))
ok(st["fills"][-1]["px"] == 96.0, "a gap below the limit fills at the better open (96)")

st = acct(slippage_bps=10); put(st, "AAA", 100.0)
E.place(st, {"sym": "AAA", "side": "buy", "qty": 10, "type": "market"}, T(16, 9, 31))
E.process_bar(st, "AAA", bar(T(16, 9, 32), 100, 100, 100, 100))
E.place(st, {"sym": "AAA", "side": "sell", "qty": 10, "type": "stop", "stop": 95.0}, T(16, 9, 32))
E.process_bar(st, "AAA", bar(T(16, 9, 33), 99, 99, 96, 97))
ok(st["positions"]["AAA"]["qty"] == 10, "sell stop 95 holds while the low is 96")
E.process_bar(st, "AAA", bar(T(16, 9, 34), 93.0, 94, 92, 93))
ok(st["fills"][-1]["px"] == E.tick(93.0 * 0.999), "a gap through the stop fills at the open minus slippage (92.91)")

st = acct(); put(st, "AAA", 100.0)
E.place(st, {"sym": "AAA", "side": "buy", "qty": 10, "type": "market"}, T(16, 9, 31))
E.process_bar(st, "AAA", bar(T(16, 9, 32), 100, 100, 100, 100))
E.place(st, {"sym": "AAA", "side": "sell", "qty": 10, "type": "stop_limit", "stop": 95.0, "limit": 94.5}, T(16, 9, 32))
E.process_bar(st, "AAA", bar(T(16, 9, 33), 93.0, 93.5, 92, 93))
o = st["orders"][-1]
ok(o["triggered"] and o["status"] == "working", "stop-limit triggers on a gap to 93 but doesn't fill below its 94.50 limit")
E.process_bar(st, "AAA", bar(T(16, 9, 34), 93.5, 94.8, 93.4, 94.6))
ok(o["status"] == "filled" and o["fill_px"] == 94.5, "then fills at 94.50 when price climbs back")

st = acct(); put(st, "AAA", 100.0)
E.place(st, {"sym": "AAA", "side": "buy", "qty": 10, "type": "market"}, T(16, 9, 31))
E.process_bar(st, "AAA", bar(T(16, 9, 32), 100, 100, 100, 100))
E.place(st, {"sym": "AAA", "side": "sell", "qty": 10, "type": "trailing", "trail_kind": "pct", "trail": 5}, T(16, 9, 32))
o = st["orders"][-1]
E.process_bar(st, "AAA", bar(T(16, 9, 33), 100, 110, 99, 109))
ok(o["hwm"] == 110 and E.trail_stop(o) == 104.5, "trailing stop follows the high to 110 (stop 104.50)")
E.process_bar(st, "AAA", bar(T(16, 9, 34), 108, 108, 104, 105))
ok(o["status"] == "filled" and o["fill_px"] == 104.5, "and sells at 104.50 when price falls back 5%")

# ---------------- bracket / OCO and the journal
st = acct(); put(st, "BBB", 50.0)
r = E.place(st, {"sym": "BBB", "side": "buy", "qty": 20, "type": "limit", "limit": 50.0, "sl": 48.0, "tp": 54.0}, T(16, 9, 31))
ok(r["ok"] and len(r["ids"]) == 3, "bracket creates entry + stop-loss + take-profit")
E.process_bar(st, "BBB", bar(T(16, 9, 32), 50.2, 50.4, 49.8, 50.1))
kids = [o for o in st["orders"] if o["parent"] == r["ids"][0]]
ok(all(k["status"] == "working" for k in kids), "children start working once the entry fills")
E.process_bar(st, "BBB", bar(T(16, 9, 33), 51, 54.5, 50.5, 54))
ok(kids[1]["status"] == "filled" and kids[0]["status"] == "canceled", "take-profit fills and the stop is canceled (OCO)")
j = st["journal"][-1]
ok(abs(j["pnl"] - 80.0) < 1e-6 and abs(j["r"] - 2.0) < 1e-6, "journal records +$80 and +2.0R")

st = acct(); put(st, "BBB", 50.0)
r = E.place(st, {"sym": "BBB", "side": "buy", "qty": 20, "type": "limit", "limit": 50.0, "sl": 48.0, "tp": 54.0}, T(16, 9, 31))
E.process_bar(st, "BBB", bar(T(16, 9, 32), 50, 50, 50, 50))
E.process_bar(st, "BBB", bar(T(16, 9, 33), 50, 55, 47, 50))
ok(st["journal"][-1]["exit"] == "Stop-loss", "if stop and target are both hit in one bar, the stop is assumed first")

# ---------------- costs
st = acct(reg_fees=True)
ok(E.reg_fees("sell", 100, 100.0, "2026-12-18") == (0.21, 0.0), "SEC fee $0.21 on a $10,000 sale; TAF paused in Q4 2026")
ok(E.reg_fees("sell", 100, 100.0, "2027-01-05") == (0.21, 0.02), "TAF back in 2027: $0.02 on 100 shares")
ok(E.reg_fees("sell", 100000, 1.0, "2027-01-05")[1] == 9.79, "TAF capped at $9.79")
ok(E.reg_fees("buy", 100, 100.0, "2027-01-05") == (0.0, 0.0), "buys pay no SEC fee or TAF")
ps = {"model": "per_share", "per_share": 0.005, "min": 1.0, "max_pct": 1.0}
ok(E.commission(ps, 100, 50) == 1.0 and E.commission(ps, 1000, 50) == 5.0 and E.commission(ps, 1000, 0.3) == 3.0,
   "per-share commission: $1 minimum, $0.005/share, capped at 1% of value")

# ---------------- position sizing
s = dict(E.DEFAULT_SETTINGS, slippage_bps=0.0, reg_fees=False, max_position_pct=100.0)
p = E.plan(10000, 40000, s, "buy", 50.0, 48.0, 54.0)
ok(p["shares"] == 50 and abs(p["risk"] - 100) < 1e-6 and abs(p["rr_gross"] - 2) < 1e-9,
   "1% of $10,000 with a $2 stop = 50 shares, risking $100, 1:2")
ok(abs(p["breakeven_winrate"] - 1 / 3) < 1e-9, "1:2 breaks even at a 33.3% win rate")
s2 = dict(s, slippage_bps=5.0)
p2 = E.plan(10000, 40000, s2, "buy", 50.0, 48.0, 54.0)
ok(p2["shares"] == 49, "stop slippage (5 bps) trims the size to 49 shares")
s3 = dict(s, max_position_pct=25.0)
p3 = E.plan(10000, 40000, s3, "buy", 50.0, 49.5, None)
ok(p3["shares"] == 50 and p3["bound"] == "your max position size", "a tight stop is capped by max position size (25% = 50 sh)")
p4 = E.plan(10000, 1000, s, "buy", 50.0, 48.0, None)
ok(p4["shares"] == 20 and p4["bound"] == "buying power", "and by buying power")
ok(not E.plan(10000, 1000, s, "buy", 50.0, 51.0, None)["valid"], "a long's stop above entry is rejected")

# ---------------- pre-trade guardrails
st = acct(strict_risk=True, require_stop=True, max_position_pct=100.0); put(st, "CCC", 50.0)
r = E.place(st, {"sym": "CCC", "side": "buy", "qty": 10, "type": "limit", "limit": 50.0}, T(16, 9, 31))
ok(not r["ok"] and "stop-loss" in r["errors"][0], "entries without a stop are blocked when the rule is on")
r = E.place(st, {"sym": "CCC", "side": "buy", "qty": 100, "type": "limit", "limit": 50.0, "sl": 48.0}, T(16, 9, 31))
ok(not r["ok"] and any("50 shares fits" in e for e in r["errors"]), "risking $200 with a 1% limit is blocked and says 50 fits")
r = E.place(st, {"sym": "CCC", "side": "buy", "qty": 50, "type": "limit", "limit": 50.0, "sl": 48.0, "tp": 51.0}, T(16, 9, 31))
ok(r["ok"] and any("1:0.50" in w for w in r["warnings"]), "1:0.5 reward:risk warns")
st["settings"]["enforce_min_rr"] = True
r = E.place(st, {"sym": "CCC", "side": "buy", "qty": 10, "type": "limit", "limit": 50.0, "sl": 48.0, "tp": 51.0}, T(16, 9, 31))
ok(not r["ok"], "and blocks when the minimum is enforced")

st = acct(max_trades_day=2, max_open_positions=2)
for sym in ("D1", "D2", "D3"):
    put(st, sym, 10.0)
ok(E.place(st, {"sym": "D1", "side": "buy", "qty": 1, "type": "market"}, T(16, 9, 31))["ok"], "trade 1 ok")
ok(E.place(st, {"sym": "D2", "side": "buy", "qty": 1, "type": "market"}, T(16, 9, 31))["ok"], "trade 2 ok")
r = E.place(st, {"sym": "D3", "side": "buy", "qty": 1, "type": "market"}, T(16, 9, 31))
ok(not r["ok"] and any("Max open positions" in e for e in r["errors"]) and any("Max trades" in e for e in r["errors"]),
   "a 3rd entry hits both max open positions (2) and max trades (2)")

st = acct(max_position_pct=10.0); put(st, "EEE", 100.0)
r = E.place(st, {"sym": "EEE", "side": "buy", "qty": 20, "type": "market"}, T(16, 9, 31))
ok(not r["ok"] and "max position size" in r["errors"][0], "a $2,000 position breaks a 10% cap on $10,000")

# ---------------- daily loss lock
st = acct(max_daily_loss_pct=3.0); put(st, "FFF", 100.0)
E.place(st, {"sym": "FFF", "side": "buy", "qty": 50, "type": "market"}, T(16, 9, 31))
E.process_bar(st, "FFF", bar(T(16, 9, 32), 100, 100, 100, 100))
E.process_bar(st, "FFF", bar(T(16, 9, 33), 99, 99, 93, 93.5))
ok(st["day"]["locked"], "losing $325 (3.25%) trips the 3% daily loss lock")
put(st, "GGG", 10.0)
r = E.place(st, {"sym": "GGG", "side": "buy", "qty": 1, "type": "market"}, T(16, 9, 34))
ok(not r["ok"] and "Locked" in r["errors"][0], "new entries are refused while locked")
ok(E.close_position(st, "FFF", T(16, 9, 34))["ok"], "closing still works while locked")
E.process_bar(st, "FFF", bar(T(16, 9, 35), 93.5, 94, 93, 93.8))
ok("FFF" not in st["positions"], "the close fills")
E.process_bar(st, "GGG", bar(T(17, 9, 30), 10, 10, 10, 10))
ok(not st["day"]["locked"] and st["day"]["date"] == "2026-12-17", "the lock clears on the next trading day")

st = acct(max_daily_loss_pct=3.0, flatten_on_lock=True); put(st, "FFF", 100.0)
E.place(st, {"sym": "FFF", "side": "buy", "qty": 50, "type": "market"}, T(16, 9, 31))
E.process_bar(st, "FFF", bar(T(16, 9, 32), 100, 100, 100, 100))
E.process_bar(st, "FFF", bar(T(16, 9, 33), 99, 99, 93, 93.5))
E.process_bar(st, "FFF", bar(T(16, 9, 34), 93.5, 93.5, 93, 93.2))
ok("FFF" not in st["positions"], "flatten-on-lock closes everything")

# ---------------- buying power, margin, cash settlement
st = acct(); ok(abs(E.buying_power(st)["bp"] - 40000) < 1e-6, "margin, new intraday rule: $10,000 equity = $40,000 (4x)")
st = acct(dt_rule="pdt"); ok(abs(E.buying_power(st)["bp"] - 20000) < 1e-6, "old PDT rule under $25,000: 2x = $20,000")
st = acct(30000, dt_rule="pdt"); ok(abs(E.buying_power(st)["bp"] - 120000) < 1e-6, "old PDT rule at $30,000: 4x")
st = acct(1500); ok(abs(E.buying_power(st)["bp"] - 1500) < 1e-6, "margin under $2,000 = cash only")
st = acct(account_type="cash"); put(st, "HHH", 50.0)
E.place(st, {"sym": "HHH", "side": "buy", "qty": 100, "type": "market"}, T(16, 9, 31))
E.process_bar(st, "HHH", bar(T(16, 9, 32), 50, 50, 50, 50))
E.place(st, {"sym": "HHH", "side": "sell", "qty": 100, "type": "market"}, T(16, 9, 32))
E.process_bar(st, "HHH", bar(T(16, 9, 33), 51, 51, 51, 51))
ok(abs(E.buying_power(st)["bp"] - 5000) < 1e-6, "cash account: $5,100 of sale proceeds isn't usable until it settles")
E.sync_day(st, "2026-12-17", T(17, 9, 0))
ok(abs(E.buying_power(st)["bp"] - 10100) < 1e-6, "and settles the next business day (T+1)")
r = E.place(st, {"sym": "HHH", "side": "sell", "qty": 10, "type": "market"}, T(17, 9, 31))
ok(not r["ok"] and "Short selling" in r["errors"][0], "cash accounts can't short")

st = acct(); put(st, "SSS", 100.0)
r = E.place(st, {"sym": "SSS", "side": "sell", "qty": 20, "type": "market"}, T(16, 9, 31))
E.process_bar(st, "SSS", bar(T(16, 9, 32), 100, 100, 100, 100))
E.place(st, {"sym": "SSS", "side": "buy", "qty": 20, "type": "market"}, T(16, 9, 32))
E.process_bar(st, "SSS", bar(T(16, 9, 33), 95, 95, 95, 95))
ok(r["ok"] and abs(st["journal"][-1]["pnl"] - 100) < 1e-6, "short 20 at 100, cover at 95 = +$100")

st = acct(max_position_pct=500.0); put(st, "MMM", 100.0)
r = E.place(st, {"sym": "MMM", "side": "buy", "qty": 390, "type": "market"}, T(16, 9, 31))
E.process_bar(st, "MMM", bar(T(16, 9, 32), 100, 100, 100, 100))
ok(r["ok"] and st["positions"]["MMM"]["qty"] == 390 and st["deficit"] is None, "$39,000 long on $10,000 fits inside 25% maintenance")
E.process_bar(st, "MMM", bar(T(16, 9, 33), 99, 99, 98, 98))
ok(st["deficit"] is not None, "a 2% drop opens an intraday margin deficit")
put(st, "NNN", 10.0)
r = E.place(st, {"sym": "NNN", "side": "buy", "qty": 1, "type": "market"}, T(16, 9, 34))
ok(not r["ok"] and any("deficit" in e for e in r["errors"]), "and blocks new entries")
E.deposit(st, 1000.0, T(16, 9, 35))
ok(st["deficit"] is None, "a deposit clears it")
E.sync_day(st, "2026-12-17", T(17, 9, 0))
ok(st["regt_call"], "holding 3.4x overnight triggers a Reg T call at the next day")

# ---------------- old PDT rule
st = acct(dt_rule="pdt"); put(st, "PPP", 10.0)
for i in range(3):
    E.place(st, {"sym": "PPP", "side": "buy", "qty": 10, "type": "market"}, T(16, 10, i * 2))
    E.process_bar(st, "PPP", bar(T(16, 10, i * 2 + 1) - 30, 10, 10, 10, 10))
    E.place(st, {"sym": "PPP", "side": "sell", "qty": 10, "type": "market"}, T(16, 10, i * 2 + 1) - 20)
    E.process_bar(st, "PPP", bar(T(16, 10, i * 2 + 1), 10, 10, 10, 10))
ok(E.day_trades_5d(st) == 3, "three round trips in one day = 3 day trades")
E.place(st, {"sym": "PPP", "side": "buy", "qty": 10, "type": "market"}, T(16, 11, 0))
E.process_bar(st, "PPP", bar(T(16, 11, 1), 10, 10, 10, 10))
r = E.place(st, {"sym": "PPP", "side": "sell", "qty": 10, "type": "market"}, T(16, 11, 2))
ok(not r["ok"] and "PDT protection" in r["errors"][0], "a 4th same-day close is blocked by PDT protection")
st["settings"]["pdt_protection"] = False
ok(E.place(st, {"sym": "PPP", "side": "sell", "qty": 10, "type": "market"}, T(16, 11, 2))["ok"], "with protection off it's allowed")
E.process_bar(st, "PPP", bar(T(16, 11, 3), 10, 10, 10, 10))
ok(st["pdt_flag"] and E.restricted(st), "and the account is flagged and restricted for 90 days")
st["settings"]["dt_rule"] = "intraday"
st2 = acct(); put(st2, "PPP", 10.0)
for i in range(5):
    E.place(st2, {"sym": "PPP", "side": "buy", "qty": 10, "type": "market"}, T(16, 10, i * 2))
    E.process_bar(st2, "PPP", bar(T(16, 10, i * 2 + 1) - 30, 10, 10, 10, 10))
    E.place(st2, {"sym": "PPP", "side": "sell", "qty": 10, "type": "market"}, T(16, 10, i * 2 + 1) - 20)
    E.process_bar(st2, "PPP", bar(T(16, 10, i * 2 + 1), 10, 10, 10, 10))
ok(E.day_trades_5d(st2) == 5 and not E.restricted(st2), "the new intraday rule has no day-trade limit")

# ---------------- sessions and time in force
ok(E.session_for(T(18, 17, 0)) == "2026-12-21", "after Friday's close, orders are for Monday's session")
ok(E.session_for(T(16, 9, 0)) == "2026-12-16", "before the open, orders are for today's session")
st = acct(); put(st, "QQQ", 10.0)
E.place(st, {"sym": "QQQ", "side": "buy", "qty": 1, "type": "limit", "limit": 5.0, "tif": "day"}, T(16, 9, 31))
E.place(st, {"sym": "QQQ", "side": "buy", "qty": 1, "type": "limit", "limit": 5.0, "tif": "gtc"}, T(16, 9, 31))
E.sync_day(st, "2026-12-17", T(16, 16, 1))
ok([o["status"] for o in st["orders"]] == ["expired", "working"], "day orders expire at the close; GTC stays")

st = acct(); put(st, "RRR", 10.0)
E.place(st, {"sym": "RRR", "side": "buy", "qty": 1, "type": "market"}, T(16, 9, 31))
n = E.process_bars(st, "RRR", [bar(T(16, 9, 32), 10, 10, 10, 10), bar(T(16, 9, 33), 11, 11, 11, 11)], now_t=T(16, 9, 33) + 30)
ok(n == 1 and st["last_bar"]["RRR"] == T(16, 9, 32), "the still-forming minute bar is skipped")
ok(E.process_bars(st, "RRR", [bar(T(16, 9, 32), 10, 10, 10, 10)]) == 0, "bars already seen aren't processed twice")

print(f"\n{len(FAILS)} failed" if FAILS else "\nall engine checks passed")
sys.exit(1 if FAILS else 0)
