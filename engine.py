"""
Order and risk engine for Trade Risk Lab, a paper-trading simulator.

Pure Python with no network or Streamlit calls, so every rule can be tested offline.
The whole account is one JSON-safe dict, so it can be saved in the visitor's browser.

Prices arrive as 1-minute bars {t, o, h, l, c} (t = bar start, Unix seconds, UTC) or as single
quotes, which are treated as a bar whose open, high, low and close are the same price.
An order only ever sees prices from after the moment it was placed.
"""
from __future__ import annotations

import copy
import math
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")

# ---- US rules and fees (as of December 2026; sources listed on the site's Learn tab) ----
SEC_FEE_PER_MILLION = 20.60            # SEC Section 31 fee on sales, from 4 Apr 2026
TAF_PER_SHARE, TAF_MAX = 0.000195, 9.79  # FINRA Trading Activity Fee on sales, 2026-2028 rate
TAF_PAUSE = ("2026-10-01", "2026-12-31")  # FINRA paused the TAF for Q4 2026
REG_T_INITIAL = 0.50                   # overnight positions need 50% equity (Regulation T)
MAINT_LONG, MAINT_SHORT = 0.25, 0.30   # FINRA 25% minimum for longs; 30% is the common short requirement
MARGIN_MIN_EQUITY = 2000.0             # below this a margin account trades unleveraged
PDT_MIN_EQUITY, PDT_MAX_DAY_TRADES = 25000.0, 3
RESTRICT_DAYS = 90

ORDER_TYPES = ["market", "limit", "stop", "stop_limit", "trailing"]
TYPE_LABEL = {"market": "Market", "limit": "Limit", "stop": "Stop", "stop_limit": "Stop-limit",
              "trailing": "Trailing stop"}

DEFAULT_SETTINGS = {
    "account_type": "margin",      # "margin" or "cash"
    "dt_rule": "intraday",         # "intraday" (FINRA since 4 Jun 2026) or "pdt" (old rule, some brokers to Oct 2027)
    "pdt_protection": True,        # block a 4th day trade instead of letting it flag the account
    "risk_pct": 1.0,               # % of equity at risk per trade
    "strict_risk": True,           # block entries that risk more than risk_pct
    "require_stop": True,          # every entry needs a stop-loss
    "min_rr": 2.0,                 # reward:risk you aim for
    "enforce_min_rr": False,       # block (not just warn) below min_rr
    "max_daily_loss_pct": 3.0,     # day loss (from the day's starting equity) that locks new entries
    "flatten_on_lock": False,      # also close everything when the lock trips
    "max_trades_day": 5,           # new entries per day
    "max_open_positions": 3,
    "max_position_pct": 25.0,      # largest single position, % of equity
    "slippage_bps": 5.0,           # applied to market, stop and trailing fills
    "commission": {"model": "zero", "per_share": 0.005, "min": 1.0, "max_pct": 1.0, "flat": 4.95, "pct": 0.10},
    "reg_fees": True,              # SEC + FINRA fees on sales
}


# ------------------------------------------------------------------ helpers
def et_dt(t: float) -> datetime:
    return datetime.fromtimestamp(t, ET)


def et_date(t: float) -> str:
    return et_dt(t).date().isoformat()


def _d(s: str) -> date:
    return date.fromisoformat(s)


def next_business_day(s: str) -> str:
    d = _d(s) + timedelta(days=1)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d.isoformat()


def business_days_back(s: str, n: int) -> list[str]:
    """The n business days ending on s (weekends skipped; exchange holidays are not modelled)."""
    out, d = [], _d(s)
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d -= timedelta(days=1)
    return out


def tick(px: float) -> float:
    return round(px, 2) if px >= 1 else round(px, 4)


def ceil_cent(x: float) -> float:
    return 0.0 if x <= 0 else math.ceil(round(x * 100, 6)) / 100


def slipped(px: float, buy: bool, bps: float) -> float:
    return tick(px * (1 + bps / 1e4) if buy else px * (1 - bps / 1e4))


def money(x: float) -> str:
    return f"-${abs(x):,.2f}" if x < 0 else f"${x:,.2f}"


# ------------------------------------------------------------------ costs
def commission(cfg: dict, qty: float, px: float) -> float:
    m, value = cfg.get("model", "zero"), qty * px
    if m == "per_share":
        fee = max(qty * cfg.get("per_share", 0.005), cfg.get("min", 1.0))
        if cfg.get("max_pct"):
            fee = min(fee, value * cfg["max_pct"] / 100)
        return round(fee, 2)
    if m == "flat":
        return round(cfg.get("flat", 0.0), 2)
    if m == "pct":
        return round(value * cfg.get("pct", 0.0) / 100, 2)
    return 0.0


def taf_paused(d: str) -> bool:
    return TAF_PAUSE[0] <= d <= TAF_PAUSE[1]


def reg_fees(side: str, qty: float, px: float, d: str) -> tuple[float, float]:
    """(SEC fee, FINRA TAF) on a sale. Buys pay neither."""
    if side != "sell":
        return 0.0, 0.0
    sec = ceil_cent(qty * px * SEC_FEE_PER_MILLION / 1e6)
    taf = 0.0 if taf_paused(d) else ceil_cent(min(qty * TAF_PER_SHARE, TAF_MAX))
    return sec, taf


def trade_costs(settings: dict, side: str, qty: float, px: float, d: str) -> dict:
    com = commission(settings["commission"], qty, px)
    sec, taf = reg_fees(side, qty, px, d) if settings.get("reg_fees", True) else (0.0, 0.0)
    return {"commission": com, "sec": sec, "taf": taf, "total": round(com + sec + taf, 2)}


# ------------------------------------------------------------------ account
def new_account(cash: float = 10000.0, settings: dict | None = None) -> dict:
    s = copy.deepcopy(DEFAULT_SETTINGS)
    for k, v in (settings or {}).items():
        s[k] = copy.deepcopy(v)
    return {
        "v": 1, "cash": float(cash), "deposits": float(cash), "unsettled": [], "positions": {}, "orders": [],
        "fills": [], "journal": [], "log": [], "prices": {}, "last_bar": {},
        "day": {"date": None, "start_equity": float(cash), "locked": False, "lock_reason": ""},
        "day_trades": [], "pdt_flag": False, "restricted_until": None, "restrict_reason": "",
        "deficit": None, "unmet_deficits": 0, "regt_call": False, "seq": 0, "settings": s,
    }


def _log(st: dict, t: float, kind: str, text: str) -> None:
    st["log"].append({"t": t, "kind": kind, "text": text})
    del st["log"][:-150]


def values(st: dict) -> dict:
    """Market values, equity and margin numbers at the latest known prices."""
    long_mv = short_mv = unreal = 0.0
    for sym, p in st["positions"].items():
        px = st["prices"].get(sym, p["avg"])
        if p["qty"] > 0:
            long_mv += p["qty"] * px
        else:
            short_mv += -p["qty"] * px
        unreal += p["qty"] * (px - p["avg"])
    equity = st["cash"] + long_mv - short_mv
    maint = MAINT_LONG * long_mv + MAINT_SHORT * short_mv
    return {"long_mv": long_mv, "short_mv": short_mv, "gross": long_mv + short_mv, "equity": equity,
            "unrealized": unreal, "maint": maint, "iml": equity - maint}


def settled_cash(st: dict) -> float:
    return st["cash"] - sum(u["amt"] for u in st["unsettled"])


def leverage_allowed(st: dict, equity: float | None = None) -> bool:
    eq = values(st)["equity"] if equity is None else equity
    return st["settings"]["account_type"] == "margin" and eq >= MARGIN_MIN_EQUITY


def buying_power(st: dict) -> dict:
    """Long buying power and a plain-English note on where it comes from."""
    s, v = st["settings"], values(st)
    if s["account_type"] == "cash":
        return {"bp": max(0.0, settled_cash(st)), "basis": "Settled cash. Sale proceeds settle the next business day (T+1)."}
    if v["equity"] < MARGIN_MIN_EQUITY:
        return {"bp": max(0.0, st["cash"]), "basis": "Under $2,000 equity a margin account can't borrow: cash only."}
    if s["dt_rule"] == "pdt" and v["equity"] < PDT_MIN_EQUITY:
        bp = max(0.0, v["equity"] - REG_T_INITIAL * v["gross"]) / REG_T_INITIAL
        return {"bp": bp, "basis": "2x (Reg T). Under the old PDT rule, 4x day-trading power needs $25,000."}
    bp = max(0.0, v["iml"]) / MAINT_LONG
    basis = ("Up to 4x intraday: positions must stay inside the 25% maintenance margin."
             if s["dt_rule"] == "intraday" else "4x day-trading buying power (equity of $25,000 or more).")
    return {"bp": bp, "basis": basis + " Anything held overnight needs 50% equity (Reg T)."}


def day_trades_5d(st: dict) -> int:
    if not st["day"]["date"]:
        return 0
    window = set(business_days_back(st["day"]["date"], 5))
    return sum(1 for x in st["day_trades"] if x["date"] in window)


def restricted(st: dict) -> bool:
    if not st["restricted_until"]:
        return False
    if st["pdt_flag"] and values(st)["equity"] >= PDT_MIN_EQUITY:
        return False
    return True


def entry_orders_today(st: dict) -> int:
    d = st["day"]["date"]
    return sum(1 for o in st["orders"] if o["role"] == "entry" and o["session"] == d
               and o["status"] in ("working", "filled"))


def reserved_bp(st: dict) -> float:
    """Buying power held back for entry orders that haven't filled yet."""
    tot = 0.0
    for o in st["orders"]:
        if o["role"] == "entry" and o["status"] == "working":
            px = o.get("limit") or o.get("stop") or st["prices"].get(o["sym"], 0.0)
            tot += o["qty"] * px
    return tot


def summary(st: dict) -> dict:
    s, v = st["settings"], values(st)
    bp = buying_power(st)
    start = st["day"]["start_equity"]
    limit = start * s["max_daily_loss_pct"] / 100
    open_pos = sum(1 for p in st["positions"].values() if p["qty"] != 0)
    return {**v, "cash": st["cash"], "settled": settled_cash(st), "bp": bp["bp"], "bp_avail": max(0.0, bp["bp"] - reserved_bp(st)),
            "bp_basis": bp["basis"], "day_pnl": v["equity"] - start, "loss_limit": limit, "locked": st["day"]["locked"],
            "lock_reason": st["day"]["lock_reason"], "entries_today": entry_orders_today(st),
            "open_positions": open_pos, "day_trades_5d": day_trades_5d(st), "restricted": restricted(st),
            "deficit": st["deficit"], "regt_call": st["regt_call"],
            "total_pnl": v["equity"] - st["deposits"]}


# ------------------------------------------------------------------ day roll, locks, margin checks
def sync_day(st: dict, d: str, t: float | None = None) -> None:
    """Start a new trading day if the date moved on."""
    if st["day"]["date"] == d or (st["day"]["date"] and d < st["day"]["date"]):
        return
    t = t or datetime.now(ET).timestamp()
    if st["day"]["date"] is None:
        st["day"] = {"date": d, "start_equity": values(st)["equity"], "locked": False, "lock_reason": ""}
        return
    for o in st["orders"]:
        if o["tif"] == "day" and o["status"] in ("working", "pending") and o["session"] < d:
            o["status"] = "expired"
    st["unsettled"] = [u for u in st["unsettled"] if u["settles"] > d]
    v = values(st)
    if st["settings"]["account_type"] == "margin" and v["gross"] > 0 and v["equity"] < REG_T_INITIAL * v["gross"]:
        if not st["regt_call"]:
            _log(st, t, "warn", f"Reg T call: positions held overnight need at least 50% equity "
                                f"(you had {v['equity'] / v['gross']:.0%}). New entries are blocked until you deposit or reduce.")
        st["regt_call"] = True
    if st["deficit"] and d > next_business_day(st["deficit"]["date"]):
        st["unmet_deficits"] += 1
        if st["unmet_deficits"] >= 2:
            _restrict(st, d, t, "repeated unmet intraday margin deficits")
        else:
            _log(st, t, "warn", "An intraday margin deficit wasn't met by the end of the next day. "
                                "Repeated misses can restrict an account for up to 90 days.")
        st["deficit"] = None
    if st["restricted_until"] and d >= st["restricted_until"]:
        st["restricted_until"], st["pdt_flag"] = None, False
        _log(st, t, "info", "The 90-day restriction has ended.")
    st["day"] = {"date": d, "start_equity": v["equity"], "locked": False, "lock_reason": ""}
    _log(st, t, "info", f"New trading day {d}. Day P&L, trade count and the daily loss lock reset.")


def _restrict(st: dict, d: str, t: float, why: str) -> None:
    st["restricted_until"] = (_d(d) + timedelta(days=RESTRICT_DAYS)).isoformat()
    st["restrict_reason"] = why
    _log(st, t, "bad", f"Account restricted to closing trades until {st['restricted_until']} ({why}).")


def session_for(t: float) -> str:
    """The trading session an order placed at time t belongs to: today until the 4:00 pm ET close,
    then the next business day (weekends roll to Monday)."""
    n = et_dt(t)
    d = n.date().isoformat()
    if n.weekday() >= 5 or (n.hour, n.minute) >= (16, 0):
        return next_business_day(d)
    return d


def end_session(st: dict, t: float) -> None:
    """Close of a replayed session: day orders expire, GTC orders stay."""
    hit = 0
    for o in st["orders"]:
        if o["tif"] == "day" and o["status"] in ("working", "pending"):
            o["status"], hit = "expired", hit + 1
    _log(st, t, "info", "4:00 pm ET: the session is over." + (f" {hit} day order(s) expired." if hit else ""))


def check_risk(st: dict, t: float) -> None:
    s, v = st["settings"], values(st)
    day = st["day"]
    limit = day["start_equity"] * s["max_daily_loss_pct"] / 100
    if not day["locked"] and v["equity"] - day["start_equity"] <= -limit and limit > 0:
        day["locked"] = True
        day["lock_reason"] = (f"Down {money(v['equity'] - day['start_equity'])} today, past your "
                              f"{s['max_daily_loss_pct']:g}% daily loss limit ({money(-limit)}).")
        dead = {o["id"] for o in st["orders"] if o["status"] == "working" and o["role"] == "entry"}
        for o in st["orders"]:
            if o["id"] in dead or (o["status"] == "pending" and o["parent"] in dead):
                o["status"], o["note"] = "canceled", "canceled by the daily loss lock"
        _log(st, t, "bad", "Daily loss limit hit. New entries are locked until the next trading day. " + day["lock_reason"])
        if s["flatten_on_lock"]:
            for sym, p in list(st["positions"].items()):
                if p["qty"]:
                    close_position(st, sym, t, note="flattened by the daily loss lock")
    if s["account_type"] == "margin":
        if v["iml"] < -0.005 and v["gross"] > 0:
            if not st["deficit"]:
                st["deficit"] = {"date": day["date"], "amount": -v["iml"]}
                label = "Intraday margin deficit" if s["dt_rule"] == "intraday" else "Maintenance margin call"
                _log(st, t, "bad", f"{label}: equity is {money(-v['iml'])} below the maintenance requirement. "
                                   "Only closing trades are allowed until you deposit or reduce positions.")
            else:
                st["deficit"]["amount"] = max(st["deficit"]["amount"], -v["iml"])
        elif st["deficit"]:
            st["deficit"] = None
            _log(st, t, "good", "Margin deficit cleared.")
        if st["regt_call"] and (v["gross"] == 0 or v["equity"] >= REG_T_INITIAL * v["gross"]):
            st["regt_call"] = False
            _log(st, t, "good", "Reg T call met.")


def deposit(st: dict, amount: float, t: float) -> None:
    st["cash"] += amount
    st["deposits"] += amount
    st["day"]["start_equity"] += amount
    _log(st, t, "info", f"{'Deposited' if amount >= 0 else 'Withdrew'} {money(abs(amount))} (practice money).")
    check_risk(st, t)


# ------------------------------------------------------------------ orders
def _order(st: dict, oid: int) -> dict | None:
    return next((o for o in st["orders"] if o["id"] == oid), None)


def _new_order(st: dict, **kw) -> dict:
    st["seq"] += 1
    o = {"id": st["seq"], "sym": "", "side": "buy", "qty": 0, "type": "market", "limit": None, "stop": None,
         "trail_kind": None, "trail": None, "hwm": None, "triggered": False, "tif": "day", "status": "working",
         "placed_t": 0.0, "session": st["day"]["date"], "parent": None, "oco": None, "role": "entry",
         "sl": None, "tp": None, "fill_px": None, "fill_t": None, "note": ""}
    o.update(kw)
    st["orders"].append(o)
    return o


def trail_stop(o: dict) -> float | None:
    if o["hwm"] is None:
        return None
    off = o["hwm"] * o["trail"] / 100 if o["trail_kind"] == "pct" else o["trail"]
    return tick(o["hwm"] - off if o["side"] == "sell" else o["hwm"] + off)


def est_fill(o_type: str, side: str, ref: float, limit, stop, bps: float) -> float:
    buy = side == "buy"
    if o_type == "limit":
        return limit
    if o_type == "stop":
        return slipped(stop, buy, bps)
    if o_type == "stop_limit":
        return limit
    return slipped(ref, buy, bps)


def place(st: dict, spec: dict, now_t: float, quote: float | None = None) -> dict:
    """Check an order against the account's rules and, if it passes, add it.

    spec: sym, side (buy/sell), qty, type, limit, stop, trail_kind (amt/pct), trail, tif (day/gtc),
          sl (stop-loss price, entries only), tp (take-profit price, entries only).
    Returns {"ok", "errors", "warnings", "ids"}.
    """
    s = st["settings"]
    errs, warns = [], []
    sym = (spec.get("sym") or "").strip().upper()
    side, typ = spec.get("side", "buy"), spec.get("type", "market")
    qty = int(spec.get("qty") or 0)
    limit, stop = spec.get("limit"), spec.get("stop")
    trail_kind, trail = spec.get("trail_kind") or "pct", spec.get("trail")
    sl, tp, tif = spec.get("sl"), spec.get("tp"), spec.get("tif", "day")
    ref = quote if quote else st["prices"].get(sym)
    if not sym:
        errs.append("Pick a ticker.")
    if not ref:
        errs.append(f"No price for {sym or 'that ticker'} yet.")
    if qty <= 0:
        errs.append("Quantity must be at least 1 share.")
    if typ in ("limit", "stop_limit") and not (limit and limit > 0):
        errs.append("Enter a limit price.")
    if typ in ("stop", "stop_limit") and not (stop and stop > 0):
        errs.append("Enter a stop price.")
    if typ == "trailing" and not (trail and trail > 0 and (trail_kind == "amt" or trail < 100)):
        errs.append("Enter a trail amount ($ or %, under 100%).")
    if errs:
        return {"ok": False, "errors": errs, "warnings": warns, "ids": []}

    v = values(st)
    pos = st["positions"].get(sym, {}).get("qty", 0)
    closing = (pos > 0 and side == "sell") or (pos < 0 and side == "buy")
    buy = side == "buy"
    e_px = est_fill(typ, side, ref, limit, stop, s["slippage_bps"])
    if typ == "trailing":
        e_px = ref

    # price sanity (marketable limits and stops that trigger at once are allowed, with a note)
    if typ == "limit" and ((buy and limit >= ref) or (not buy and limit <= ref)):
        warns.append(f"This limit is at or through the current price ({ref:,.2f}), so it should fill right away.")
    if typ in ("stop", "stop_limit") and ((buy and stop <= ref) or (not buy and stop >= ref)):
        warns.append(f"The stop is already through the current price ({ref:,.2f}), so it triggers right away.")
    if typ == "stop_limit" and ((buy and limit < stop) or (not buy and limit > stop)):
        warns.append("Usually a buy stop-limit's limit sits at or above the stop (and a sell's at or below), "
                     "otherwise it may trigger and never fill.")

    if closing:
        if qty > abs(pos):
            errs.append(f"You hold {abs(pos):,} shares, so this order can close at most {abs(pos):,} "
                        "(flipping long to short in one order isn't allowed here).")
        if sl or tp:
            errs.append("Stop-loss and take-profit attach to entries. To protect an open position, use "
                        "'Protect' on it in the positions list.")
        if s["account_type"] == "margin" and s["dt_rule"] == "pdt" and v["equity"] < PDT_MIN_EQUITY:
            p = st["positions"][sym]
            if p["today"]["date"] == st["day"]["date"] and p["today"]["opened"] > 0 and day_trades_5d(st) >= PDT_MAX_DAY_TRADES:
                msg = (f"Closing today would be your 4th day trade in 5 business days with under $25,000 equity. "
                       "Under the old PDT rule that flags the account and restricts it for 90 days.")
                (errs if s["pdt_protection"] else warns).append(
                    ("Blocked by PDT protection. " + msg + " Hold until tomorrow, or turn protection off under Rules.")
                    if s["pdt_protection"] else msg)
    else:
        short = side == "sell"
        if short and not leverage_allowed(st, v["equity"]):
            errs.append("Short selling needs a margin account with at least $2,000 equity.")
        if st["day"]["locked"]:
            errs.append("Locked for today: " + st["day"]["lock_reason"] + " Closing trades still work.")
        if restricted(st):
            errs.append(f"Account restricted to closing trades until {st['restricted_until']} ({st['restrict_reason']}).")
        if st["deficit"]:
            errs.append("There's an unmet margin deficit. Only closing trades until it's cleared.")
        if st["regt_call"]:
            errs.append("There's an open Reg T call. Deposit or reduce positions before new entries.")
        if pos == 0:
            working_new = {o["sym"] for o in st["orders"] if o["role"] == "entry" and o["status"] == "working"
                           and not st["positions"].get(o["sym"], {}).get("qty") and o["sym"] != sym}
            open_n = sum(1 for p in st["positions"].values() if p["qty"] != 0) + len(working_new)
            if open_n >= s["max_open_positions"]:
                errs.append(f"Max open positions reached ({s['max_open_positions']}, counting entry orders still waiting).")
        if entry_orders_today(st) >= s["max_trades_day"]:
            errs.append(f"Max trades for today reached ({s['max_trades_day']}).")
        if s["require_stop"] and not sl:
            errs.append("Your rules need a stop-loss on every entry. Add one, or switch that rule off under Rules.")
        if sl and ((buy and sl >= e_px) or (short and sl <= e_px)):
            errs.append("The stop-loss must be " + ("below" if buy else "above") + f" the entry (about {e_px:,.2f}).")
        if tp and ((buy and tp <= e_px) or (short and tp >= e_px)):
            errs.append("The take-profit must be " + ("above" if buy else "below") + f" the entry (about {e_px:,.2f}).")
        cost_rt = trade_costs(s, side, qty, e_px, st["day"]["date"] or et_date(now_t))["total"] + \
            trade_costs(s, "buy" if short else "sell", qty, sl or tp or e_px, st["day"]["date"] or et_date(now_t))["total"]
        if sl:
            risk = qty * (abs(e_px - sl) + sl * s["slippage_bps"] / 1e4) + cost_rt
            budget = v["equity"] * s["risk_pct"] / 100
            if risk > budget * 1.0001:
                per = abs(e_px - sl) + sl * s["slippage_bps"] / 1e4 + cost_rt / qty
                fit = int(budget // per) if per > 0 else 0
                msg = (f"This trade risks {money(risk)} ({risk / v['equity']:.2%} of equity); your limit is "
                       f"{s['risk_pct']:g}% ({money(budget)}). At this stop, {fit:,} shares fits.")
                (errs if s["strict_risk"] else warns).append(msg)
            if tp:
                rr = abs(tp - e_px) / abs(e_px - sl)
                if rr + 1e-9 < s["min_rr"]:
                    msg = f"Reward:risk is 1:{rr:.2f}, below your 1:{s['min_rr']:g} minimum."
                    (errs if s["enforce_min_rr"] else warns).append(msg)
        elif not s["require_stop"]:
            warns.append("No stop-loss: the loss on this trade has no limit.")
        notional = qty * e_px
        held = abs(pos) * ref
        cap = v["equity"] * s["max_position_pct"] / 100
        if held + notional > cap * 1.0001:
            errs.append(f"Position would be {money(held + notional)}, over your {s['max_position_pct']:g}% "
                        f"max position size ({money(cap)}).")
        bp = buying_power(st)
        avail = bp["bp"] - reserved_bp(st)
        need = notional * (MAINT_SHORT / MAINT_LONG if short and s["account_type"] == "margin" else 1)
        if need + cost_rt > avail + 0.005:
            errs.append(f"Not enough buying power: needs about {money(need + cost_rt)}, available {money(max(0, avail))}.")
        if s["account_type"] == "margin" and s["dt_rule"] == "pdt" and v["equity"] < PDT_MIN_EQUITY \
                and day_trades_5d(st) >= PDT_MAX_DAY_TRADES:
            warns.append("You've used 3 day trades in 5 business days. If this position closes today "
                         "(including by its stop or target), the old PDT rule would flag the account.")
    if errs:
        return {"ok": False, "errors": errs, "warnings": warns, "ids": []}

    role = "exit" if closing else "entry"
    o = _new_order(st, sym=sym, side=side, qty=qty, type=typ, limit=limit, stop=stop,
                   trail_kind=trail_kind if typ == "trailing" else None, trail=trail if typ == "trailing" else None,
                   hwm=ref if typ == "trailing" else None, tif=tif, placed_t=now_t, role=role,
                   sl=None if closing else sl, tp=None if closing else tp)
    ids = [o["id"]]
    if not closing and (sl or tp):
        exit_side = "sell" if buy else "buy"
        kids = []
        if sl:
            kids.append(_new_order(st, sym=sym, side=exit_side, qty=qty, type="stop", stop=sl, tif="gtc",
                                   status="pending", placed_t=now_t, parent=o["id"], role="stop_loss"))
        if tp:
            kids.append(_new_order(st, sym=sym, side=exit_side, qty=qty, type="limit", limit=tp, tif="gtc",
                                   status="pending", placed_t=now_t, parent=o["id"], role="take_profit"))
        if len(kids) == 2:
            kids[0]["oco"], kids[1]["oco"] = kids[1]["id"], kids[0]["id"]
        ids += [k["id"] for k in kids]
    what = f"{side.title()} {qty:,} {sym} {TYPE_LABEL[typ].lower()}"
    _log(st, now_t, "info", f"Placed: {what}" + (f" with stop {sl:,.2f}" if sl and not closing else "")
         + (f" and target {tp:,.2f}" if tp and not closing else "") + ".")
    return {"ok": True, "errors": [], "warnings": warns, "ids": ids}


def protect(st: dict, sym: str, sl: float | None, tp: float | None, now_t: float, tif: str = "gtc") -> dict:
    """Attach a stop-loss and/or take-profit (OCO) to an open position."""
    p = st["positions"].get(sym)
    if not p or not p["qty"]:
        return {"ok": False, "errors": ["No open position."], "ids": []}
    long = p["qty"] > 0
    ref = st["prices"].get(sym, p["avg"])
    errs = []
    if sl and ((long and sl >= ref) or (not long and sl <= ref)):
        errs.append("The stop must be " + ("below" if long else "above") + f" the current price ({ref:,.2f}).")
    if tp and ((long and tp <= ref) or (not long and tp >= ref)):
        errs.append("The target must be " + ("above" if long else "below") + f" the current price ({ref:,.2f}).")
    if not (sl or tp):
        errs.append("Enter a stop, a target, or both.")
    if errs:
        return {"ok": False, "errors": errs, "ids": []}
    for o in st["orders"]:
        if o["sym"] == sym and o["status"] == "working" and o["role"] in ("stop_loss", "take_profit"):
            o["status"], o["note"] = "canceled", "replaced"
    side, qty, kids = ("sell" if long else "buy"), abs(p["qty"]), []
    if sl:
        kids.append(_new_order(st, sym=sym, side=side, qty=qty, type="stop", stop=sl, tif=tif, placed_t=now_t, role="stop_loss"))
    if tp:
        kids.append(_new_order(st, sym=sym, side=side, qty=qty, type="limit", limit=tp, tif=tif, placed_t=now_t, role="take_profit"))
    if len(kids) == 2:
        kids[0]["oco"], kids[1]["oco"] = kids[1]["id"], kids[0]["id"]
    if sl and not p.get("risk0"):
        p["risk0"] = abs(p["qty"]) * abs(p["avg"] - sl)
    _log(st, now_t, "info", f"Protected {sym}" + (f": stop {sl:,.2f}" if sl else "") + (f", target {tp:,.2f}" if tp else "") + ".")
    return {"ok": True, "errors": [], "ids": [k["id"] for k in kids]}


def cancel(st: dict, oid: int, t: float) -> bool:
    o = _order(st, oid)
    if not o or o["status"] not in ("working", "pending"):
        return False
    o["status"] = "canceled"
    for k in st["orders"]:
        if k["parent"] == oid and k["status"] == "pending":
            k["status"] = "canceled"
    _log(st, t, "info", f"Canceled order #{oid} ({o['sym']}).")
    return True


def close_position(st: dict, sym: str, t: float, note: str = "") -> dict:
    p = st["positions"].get(sym)
    if not p or not p["qty"]:
        return {"ok": False, "errors": ["No open position."], "ids": []}
    for o in st["orders"]:
        if o["sym"] == sym and o["status"] == "working" and o["role"] in ("stop_loss", "take_profit", "exit"):
            o["status"], o["note"] = "canceled", "replaced by a close"
    o = _new_order(st, sym=sym, side="sell" if p["qty"] > 0 else "buy", qty=abs(p["qty"]), type="market",
                   tif="day", placed_t=t, role="exit", note=note)
    _log(st, t, "info", f"Close {sym} at market" + (f" ({note})" if note else "") + ".")
    return {"ok": True, "errors": [], "ids": [o["id"]]}


# ------------------------------------------------------------------ fills
def _try_fill(o: dict, bar: dict, bps: float) -> float | None:
    buy = o["side"] == "buy"
    op, hi, lo, cl = bar["o"], bar["h"], bar["l"], bar["c"]
    typ = o["type"]
    if typ == "market":
        return slipped(op, buy, bps)
    if typ == "limit" or (typ == "stop_limit" and o["triggered"]):
        L = o["limit"]
        if buy and lo <= L:
            return tick(min(L, op))
        if not buy and hi >= L:
            return tick(max(L, op))
        return None
    if typ == "stop":
        S = o["stop"]
        if buy and hi >= S:
            return slipped(max(S, op), True, bps)
        if not buy and lo <= S:
            return slipped(min(S, op), False, bps)
        return None
    if typ == "stop_limit":
        S, L = o["stop"], o["limit"]
        if buy and hi >= S:
            o["triggered"] = True
            px = max(S, op)
            return tick(px) if px <= L else None
        if not buy and lo <= S:
            o["triggered"] = True
            px = min(S, op)
            return tick(px) if px >= L else None
        return None
    if typ == "trailing":
        stop_px = trail_stop(o)
        if buy:
            if stop_px is not None and hi >= stop_px:
                return slipped(max(stop_px, op), True, bps)
            o["hwm"] = min(o["hwm"], lo) if o["hwm"] is not None else lo
            stop_px = trail_stop(o)
            return slipped(cl, True, bps) if cl >= stop_px else None
        if stop_px is not None and lo <= stop_px:
            return slipped(min(stop_px, op), False, bps)
        o["hwm"] = max(o["hwm"], hi) if o["hwm"] is not None else hi
        stop_px = trail_stop(o)
        return slipped(cl, False, bps) if cl <= stop_px else None
    return None


def _apply_fill(st: dict, o: dict, px: float, t: float) -> None:
    s = st["settings"]
    d = st["day"]["date"] or et_date(t)
    sym, qty, buy = o["sym"], o["qty"], o["side"] == "buy"
    p = st["positions"].get(sym) or {"qty": 0, "avg": 0.0, "realized": 0.0, "costs": 0.0, "risk0": 0.0,
                                      "opened_t": t, "today": {"date": d, "opened": 0}, "entry_qty": 0}
    pos = p["qty"]
    closing = bool(pos) and ((pos > 0) != buy)
    if closing and qty > abs(pos):
        qty = abs(pos)
    if not pos:
        p.update({"realized": 0.0, "costs": 0.0, "risk0": 0.0, "opened_t": t, "entry_qty": 0})
    delta = qty if buy else -qty
    c = trade_costs(s, o["side"], qty, px, d)
    realized = 0.0
    day_trade = False
    if p["today"]["date"] != d:
        p["today"] = {"date": d, "opened": 0}
    if closing:
        realized = qty * (px - p["avg"]) * (1 if pos > 0 else -1)
        p["realized"] += realized
        if p["today"]["opened"] > 0:
            day_trade = True
            p["today"]["opened"] = max(0, p["today"]["opened"] - qty)
        p["qty"] = pos + delta
    else:
        new_qty = pos + delta
        p["avg"] = (abs(pos) * p["avg"] + qty * px) / abs(new_qty)
        p["qty"] = new_qty
        p["today"]["opened"] += qty
        p["entry_qty"] += qty
        if o.get("sl"):
            p["risk0"] += qty * abs(px - o["sl"])
    p["costs"] += c["total"]
    st["cash"] -= delta * px + c["total"]
    if s["account_type"] == "cash" and not buy:
        st["unsettled"].append({"amt": qty * px - c["total"], "settles": next_business_day(d)})
    st["positions"][sym] = p
    o.update({"status": "filled", "fill_px": px, "fill_t": t, "qty": qty})
    st["fills"].append({"t": t, "sym": sym, "side": o["side"], "qty": qty, "px": px, "costs": c["total"],
                        "order": o["id"], "role": o["role"], "type": o["type"], "realized": realized,
                        "day_trade": day_trade})
    del st["fills"][:-200]
    label = {"entry": "Entry", "stop_loss": "Stop-loss", "take_profit": "Take-profit", "exit": "Exit"}[o["role"]]
    _log(st, t, "good" if (not closing or realized - c["total"] >= 0) else "bad",
         f"{label} filled: {o['side']} {qty:,} {sym} at {px:,.2f}" + (f", costs {money(c['total'])}" if c["total"] else "")
         + (f", P&L {money(realized - c['total'])}" if closing else "") + ".")

    if day_trade:
        st["day_trades"].append({"date": d, "sym": sym})
        n = day_trades_5d(st)
        if s["account_type"] == "margin" and s["dt_rule"] == "pdt" and n > PDT_MAX_DAY_TRADES \
                and values(st)["equity"] < PDT_MIN_EQUITY and not st["pdt_flag"]:
            st["pdt_flag"] = True
            _restrict(st, d, t, "flagged as a pattern day trader with under $25,000 equity")

    # bracket children start working once the entry fills; OCO siblings cancel each other
    for k in st["orders"]:
        if k["parent"] == o["id"] and k["status"] == "pending":
            k.update({"status": "working", "qty": qty, "placed_t": t, "session": d})
    if o["oco"]:
        sib = _order(st, o["oco"])
        if sib and sib["status"] in ("working", "pending"):
            sib["status"], sib["note"] = "canceled", "OCO: the other leg filled"
    if p["qty"] == 0:
        for k in st["orders"]:
            if k["sym"] == sym and k["status"] in ("working", "pending") and k["role"] in ("stop_loss", "take_profit", "exit"):
                k["status"], k["note"] = "canceled", "position closed"
        net = p["realized"] - p["costs"]
        st["journal"].append({"sym": sym, "side": "long" if pos > 0 else "short", "qty": p["entry_qty"],
                              "opened_t": p["opened_t"], "closed_t": t, "pnl": net,
                              "r": (net / p["risk0"]) if p["risk0"] else None, "exit": label})
        del st["journal"][:-300]
        del st["positions"][sym]
    elif closing:
        for k in st["orders"]:
            if k["sym"] == sym and k["status"] == "working" and k["role"] in ("stop_loss", "take_profit") and k["qty"] > abs(p["qty"]):
                k["qty"] = abs(p["qty"])


def process_bar(st: dict, sym: str, bar: dict) -> int:
    """Run one price bar through every working order on sym. Returns the number of fills."""
    d = et_date(bar["t"])
    sync_day(st, d, bar["t"])
    bps = st["settings"]["slippage_bps"]
    fills = 0
    rank = {"entry": 0, "exit": 1, "stop_loss": 2, "take_profit": 3}
    todo = sorted((o for o in st["orders"] if o["sym"] == sym and o["status"] == "working" and o["placed_t"] < bar["t"]),
                  key=lambda o: (rank[o["role"]], o["id"]))
    for o in todo:
        if o["status"] != "working":
            continue
        if o["role"] in ("stop_loss", "take_profit", "exit") and not st["positions"].get(sym, {}).get("qty"):
            o["status"], o["note"] = "canceled", "no position"
            continue
        px = _try_fill(o, bar, bps)
        if px is not None:
            _apply_fill(st, o, px, bar["t"])
            fills += 1
    st["prices"][sym] = bar["c"]
    check_risk(st, bar["t"])
    return fills


def process_quote(st: dict, sym: str, px: float, t: float) -> int:
    return process_bar(st, sym, {"t": t, "o": px, "h": px, "l": px, "c": px})


def process_bars(st: dict, sym: str, bars: list[dict], now_t: float | None = None) -> int:
    """Run completed 1-minute bars that this account hasn't seen yet."""
    last = st["last_bar"].get(sym, 0)
    n = 0
    for b in bars:
        if b["t"] <= last or (now_t is not None and b["t"] + 60 > now_t):
            continue
        n += process_bar(st, sym, b)
        st["last_bar"][sym] = b["t"]
    return n


# ------------------------------------------------------------------ trade planner
def plan(equity: float, bp: float, s: dict, side: str, entry: float, stop: float, target: float | None,
         entry_type: str = "limit", d: str | None = None) -> dict:
    """Position size and reward:risk for one trade, with costs and slippage included."""
    d = d or date.today().isoformat()
    buy = side == "buy"
    bps = s["slippage_bps"]
    fill = slipped(entry, buy, bps) if entry_type in ("market", "stop") else entry
    stop_fill = slipped(stop, not buy, bps)
    gross_r = abs(fill - stop)
    exit_side, entry_side = ("sell", "buy") if buy else ("buy", "sell")
    out = {"fill": fill, "stop_fill": stop_fill, "budget": equity * s["risk_pct"] / 100, "valid": True, "why": ""}
    if (buy and stop >= fill) or (not buy and stop <= fill):
        out.update(valid=False, why="The stop must be " + ("below" if buy else "above") + " the entry.")
        return out
    if target is not None and ((buy and target <= fill) or (not buy and target >= fill)):
        out.update(valid=False, why="The target must be " + ("above" if buy else "below") + " the entry.")
        return out

    def risk_for(n: int) -> float:
        if n <= 0:
            return 0.0
        c = trade_costs(s, entry_side, n, fill, d)["total"] + trade_costs(s, exit_side, n, stop_fill, d)["total"]
        return n * abs(fill - stop_fill) + c

    budget = out["budget"]

    def most(hi: int, fits) -> int:
        lo = 0
        while lo < hi:
            mid = (lo + hi + 1) // 2
            lo, hi = (mid, hi) if fits(mid) else (lo, mid - 1)
        return lo

    n_risk = most(int(budget // abs(fill - stop_fill)) if abs(fill - stop_fill) > 0 else 0,
                  lambda n: risk_for(n) <= budget + 1e-9)
    n_bp = most(int(bp // fill) if fill > 0 else 0,
                lambda n: n * fill + trade_costs(s, entry_side, n, fill, d)["total"] <= bp + 1e-9)
    n_cap = int((equity * s["max_position_pct"] / 100) // fill) if fill > 0 else 0
    n = max(0, min(n_risk, n_bp, n_cap))
    bound = "your risk per trade" if n == n_risk else ("buying power" if n == n_bp else "your max position size")
    out.update({"shares": n, "n_risk": n_risk, "n_bp": n_bp, "n_cap": n_cap, "bound": bound,
                "notional": n * fill, "risk": risk_for(n), "per_share_risk": gross_r})
    entry_c = trade_costs(s, entry_side, n, fill, d) if n else {"total": 0.0, "commission": 0, "sec": 0, "taf": 0}
    stop_c = trade_costs(s, exit_side, n, stop_fill, d) if n else entry_c
    out["costs_stop"] = {"entry": entry_c, "exit": stop_c,
                         "slippage": n * (abs(fill - entry) + abs(stop - stop_fill))}
    if target is not None:
        tp_c = trade_costs(s, exit_side, n, target, d) if n else {"total": 0.0}
        reward = n * abs(target - fill) - entry_c["total"] - tp_c["total"]
        rr_gross = abs(target - entry) / abs(entry - stop)
        rr_net = (reward / out["risk"]) if out["risk"] > 0 else rr_gross
        out.update({"reward": reward, "rr_gross": rr_gross, "rr_net": rr_net,
                    "breakeven_winrate": 1 / (1 + rr_net) if rr_net > 0 else 1.0,
                    "costs_target": tp_c})
    return out
