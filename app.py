"""
Trade Risk Lab: plan a trade, then practise it on live US prices (or a replayed session) with the
order types and risk guardrails a real account has. Practice money only.
"""
from __future__ import annotations

import copy
import hashlib
import importlib
import json
import os
import time
from datetime import datetime
from datetime import time as dtime

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import yfinance as yf

import engine as E
import ui

# Streamlit Cloud can keep an old copy of a module after a deploy: reload when the file changed.
for _m in (E, ui):
    if getattr(_m, "_MTIME", None) != os.path.getmtime(_m.__file__):
        importlib.reload(_m)
        _m._MTIME = os.path.getmtime(_m.__file__)

st.set_page_config(page_title="Trade Risk Lab · Paper trading with risk guardrails", page_icon=":material/shield:",
                   layout="wide", initial_sidebar_state="collapsed")

ss = st.session_state
ET = E.ET
POPULAR = ["SPY", "AAPL", "NVDA", "MSFT", "TSLA", "AMZN"]
LIVE_REFRESH = 20  # seconds between live price checks while the market is open


def show(html: str) -> None:
    st.markdown(html, unsafe_allow_html=True)


show(ui.CSS + "<style>[class*=\"st-key-storebox\"]{position:absolute;height:0;overflow:hidden;margin:0;padding:0}</style>")


# ------------------------------------------------------------------ market data (Yahoo Finance)
def market_open(t: float | None = None) -> bool:
    n = datetime.fromtimestamp(t or time.time(), ET)
    return n.weekday() < 5 and dtime(9, 30) <= n.time() < dtime(16, 0)


def bucket(sec: int) -> int:
    return int(time.time() // sec)


def _bars(df) -> list[dict]:
    out = []
    if df is None or getattr(df, "empty", True):
        return out
    for ts, r in df.iterrows():
        try:
            b = {"t": int(pd.Timestamp(ts).timestamp()), "o": E.tick(float(r["Open"])), "h": E.tick(float(r["High"])),
                 "l": E.tick(float(r["Low"])), "c": E.tick(float(r["Close"]))}
        except (TypeError, ValueError, KeyError):
            continue
        if all(v == v and v > 0 for v in (b["o"], b["h"], b["l"], b["c"])):
            out.append(b)
    return out


@st.cache_data(ttl=45, max_entries=500, show_spinner=False)
def quote(sym: str, _b: int) -> float | None:
    try:
        px = yf.Ticker(sym).fast_info.last_price
        return E.tick(float(px)) if px and px == px and px > 0 else None
    except Exception:
        return None


@st.cache_data(ttl=70, max_entries=300, show_spinner=False)
def bars_today(sym: str, _b: int) -> list[dict]:
    """1-minute bars of the latest regular session (today once it opens)."""
    try:
        return _bars(yf.Ticker(sym).history(period="1d", interval="1m", prepost=False, auto_adjust=False))
    except Exception:
        return []


@st.cache_data(ttl=3600, max_entries=100, show_spinner=False)
def sessions(sym: str, _b: int) -> dict[str, list[dict]]:
    """Recent complete sessions of 1-minute bars, for replay."""
    try:
        bars = _bars(yf.Ticker(sym).history(period="5d", interval="1m", prepost=False, auto_adjust=False))
    except Exception:
        return {}
    days: dict[str, list[dict]] = {}
    for b in bars:
        days.setdefault(E.et_date(b["t"]), []).append(b)
    today = datetime.now(ET).date().isoformat()
    return {d: v for d, v in days.items() if len(v) >= 60 and not (d == today and market_open())}


def live_price(sym: str) -> float | None:
    if not sym:
        return None
    q = quote(sym, bucket(LIVE_REFRESH))
    if q:
        return q
    b = bars_today(sym, bucket(60))
    return b[-1]["c"] if b else None


# ------------------------------------------------------------------ the practice account (saved in the browser)
@st.cache_resource
def _register_store(version: str):
    return st.components.v2.component("trl_store", html="<span></span>", js=ui.STORE_JS)


store = _register_store(hashlib.sha1(ui.STORE_JS.encode()).hexdigest())


def _noop():
    pass


def migrate(a: dict) -> dict | None:
    if not isinstance(a, dict) or not {"cash", "positions", "orders", "settings"} <= set(a):
        return None
    base = E.new_account(a.get("deposits", 10000.0))
    for k, v in base.items():
        a.setdefault(k, v)
    for k, v in E.DEFAULT_SETTINGS.items():
        a["settings"].setdefault(k, copy.deepcopy(v))
    for k, v in E.DEFAULT_SETTINGS["commission"].items():
        a["settings"]["commission"].setdefault(k, v)
    return a


def forget_setting_widgets() -> None:
    for k in [k for k in ss.keys() if str(k).startswith("set_")]:
        del ss[k]


if "acct" not in ss:
    ss.acct = E.new_account(10000.0)
if not ss.get("loaded"):
    with st.container(key="storebox_load"):
        res = store(key="store_load", data={"mode": "load"}, on_loaded_change=_noop)
    raw = getattr(res, "loaded", None)
    if raw is not None:
        ss.loaded = True
        if raw:
            try:
                got = migrate(json.loads(raw))
            except (ValueError, TypeError):
                got = None
            if got:
                ss.acct = got
                forget_setting_widgets()


def save_account(key: str) -> None:
    if ss.get("loaded"):
        with st.container(key=f"storebox_{key}"):
            store(key=key, data={"mode": "save", "payload": json.dumps(ss.acct, separators=(",", ":"))})


# ------------------------------------------------------------------ small formatting helpers
def m(x: float) -> str:
    return E.money(x)


def signed(x: float) -> str:
    return ("+" if x >= 0 else "") + E.money(x)


def tone(x: float) -> str:
    return "pos" if x > 0 else ("neg" if x < 0 else "")


def clock(t: float) -> str:
    d = datetime.fromtimestamp(t, ET)
    return d.strftime("%-I:%M %p") if d.date() == datetime.now(ET).date() else d.strftime("%b %-d %-I:%M %p")


def px_of(o: dict) -> float | None:
    if o["type"] == "trailing":
        return E.trail_stop(o)
    return o["limit"] if o["type"] == "limit" else (o["stop"] if o["type"] in ("stop", "stop_limit") else None)


def set_state(**kw) -> None:
    for k, v in kw.items():
        ss[k] = v


# ------------------------------------------------------------------ shared views
def dashboard(a: dict) -> None:
    s, sm = a["settings"], E.summary(a)
    if sm["locked"]:
        show(ui.banner("bad", f"<b>Locked for the rest of the day.</b> {ui.e(sm['lock_reason'])} You can still close or "
                              "protect open positions. The lock lifts at the next trading day."))
    if sm["restricted"]:
        show(ui.banner("bad", f"<b>Restricted to closing trades until {a['restricted_until']}.</b> "
                              f"{ui.e(a['restrict_reason']).capitalize()}."))
    if sm["deficit"]:
        lbl = "Intraday margin deficit" if s["dt_rule"] == "intraday" else "Maintenance margin call"
        show(ui.banner("bad", f"<b>{lbl}: {m(sm['deficit']['amount'])}.</b> Equity has fallen below the 25% maintenance "
                              "requirement. Deposit practice money or reduce positions; only closing trades are allowed until then."))
    if sm["regt_call"]:
        show(ui.banner("warn", "<b>Reg T call.</b> Positions held overnight need at least 50% equity. "
                               "New entries are blocked until you deposit or reduce."))
    eq, start = sm["equity"], a["deposits"]
    used = max(0.0, -sm["day_pnl"]) / sm["loss_limit"] if sm["loss_limit"] > 0 else 0
    lt = "bad" if sm["locked"] or used >= .8 else ("warn" if used >= .5 else "ok")
    tr = sm["entries_today"] / max(1, s["max_trades_day"])
    op = sm["open_positions"] / max(1, s["max_open_positions"])
    pdt_mode = s["account_type"] == "margin" and s["dt_rule"] == "pdt" and eq < E.PDT_MIN_EQUITY
    if pdt_mode:
        dt_val, dt_frac = f"{sm['day_trades_5d']} / 3", sm["day_trades_5d"] / 3
        dt_foot = "Old PDT rule: a 4th in 5 business days flags the account under $25,000."
        dt_tone = "bad" if sm["day_trades_5d"] >= 3 else ("warn" if sm["day_trades_5d"] == 2 else "ok")
    else:
        dt_val, dt_frac, dt_tone = f"{sm['day_trades_5d']}", None, ""
        dt_foot = ("No count limit for cash accounts (watch settlement)." if s["account_type"] == "cash" else
                   "No count limit under FINRA's intraday margin rule (since Jun 4, 2026)." if s["dt_rule"] == "intraday"
                   else "No limit with $25,000+ equity.")
    cards = [
        ui.meter("Equity", m(eq), f'Total P&amp;L <b class="{tone(sm["total_pnl"])}">{signed(sm["total_pnl"])}</b> '
                 f'({sm["total_pnl"] / start:+.2%})' if start else ""),
        ui.meter("Today's P&L", signed(sm["day_pnl"]),
                 ("LOCKED · " if sm["locked"] else "") + f"Loss limit {m(-sm['loss_limit'])} ({s['max_daily_loss_pct']:g}%)",
                 used, lt, tone(sm["day_pnl"])),
        ui.meter("Trades today", f"{sm['entries_today']} / {s['max_trades_day']}", "New entries, incl. working orders",
                 tr, "bad" if tr >= 1 else ("warn" if tr >= .6 else "ok")),
        ui.meter("Open positions", f"{sm['open_positions']} / {s['max_open_positions']}", "Max at once",
                 op, "bad" if op >= 1 else ("warn" if op >= .6 else "ok")),
        ui.meter("Day trades · 5 days", dt_val, dt_foot, dt_frac, dt_tone),
        ui.meter("Buying power", m(sm["bp_avail"]), ui.e(sm["bp_basis"].split(".")[0]) + "."),
    ]
    show('<div class="grid g6">' + "".join(cards) + "</div>")


def chart(a: dict, sym: str, bars: list[dict], key: str) -> None:
    if not bars:
        show(ui.banner("info", f"No 1-minute prices for <b>{ui.e(sym)}</b> yet. Check the ticker, or try again once US markets open."))
        return
    df = pd.DataFrame(bars)
    x = pd.to_datetime(df["t"], unit="s", utc=True).dt.tz_convert(ET)
    fig = go.Figure(go.Candlestick(x=x, open=df["o"], high=df["h"], low=df["l"], close=df["c"], name=sym, showlegend=False,
                                   increasing=dict(line=dict(color="#0F9F6E"), fillcolor="#0F9F6E"),
                                   decreasing=dict(line=dict(color="#DC3545"), fillcolor="#DC3545")))
    colors = {"entry": "#0E66F0", "stop_loss": "#DC3545", "take_profit": "#0F9F6E", "exit": "#64748B"}
    names = {"entry": "Entry", "stop_loss": "Stop", "take_profit": "Target", "exit": "Exit"}
    for o in a["orders"]:
        if o["sym"] != sym or o["status"] not in ("working", "pending"):
            continue
        p = px_of(o)
        if p is None:
            continue
        c = "#DC3545" if o["type"] in ("stop", "trailing") and o["role"] == "exit" else colors[o["role"]]
        fig.add_hline(y=p, line=dict(color=c, width=1.5, dash="dot" if o["status"] == "pending" else "dash"),
                      annotation=dict(text=f"{names[o['role']]} {p:,.2f}", font=dict(color=c, size=11), bgcolor="rgba(255,255,255,.85)"),
                      annotation_position="top left")
    pos = a["positions"].get(sym)
    if pos and pos["qty"]:
        fig.add_hline(y=pos["avg"], line=dict(color="#0F172A", width=1.2, dash="dot"),
                      annotation=dict(text=f"Avg {pos['avg']:,.2f} ({pos['qty']:+,})", font=dict(size=11), bgcolor="rgba(255,255,255,.85)"),
                      annotation_position="bottom left")
    t0, t1 = bars[0]["t"], bars[-1]["t"] + 60
    fl = [f for f in a["fills"] if f["sym"] == sym and t0 <= f["t"] <= t1]
    for side, sym_m, col in (("buy", "triangle-up", "#0F9F6E"), ("sell", "triangle-down", "#DC3545")):
        pts = [f for f in fl if f["side"] == side]
        if pts:
            fig.add_trace(go.Scatter(x=pd.to_datetime([f["t"] for f in pts], unit="s", utc=True).tz_convert(ET),
                                     y=[f["px"] for f in pts], mode="markers", name=side.title(), showlegend=False,
                                     marker=dict(symbol=sym_m, size=12, color=col, line=dict(color="#fff", width=1)),
                                     hovertemplate=f"{side.title()} %{{y:,.2f}}<extra></extra>"))
    fig.update_layout(height=420, margin=dict(l=8, r=8, t=26, b=8), plot_bgcolor="#fff", paper_bgcolor="#fff",
                      font=dict(family="Inter, sans-serif", color="#334155"), hovermode="x unified",
                      title=dict(text=f"{sym} · 1-minute", x=0.01, font=dict(size=13)),
                      xaxis=dict(rangeslider=dict(visible=False), gridcolor="#EEF2F6", showline=False),
                      yaxis=dict(side="right", gridcolor="#EEF2F6", tickformat=",.2f"))
    st.plotly_chart(fig, config={"displayModeBar": False}, key=key)


def ticket(a: dict, mode: str, now_t: float, ref_fn, fixed_sym: str | None = None) -> None:
    """Order ticket with a live dry-run against every rule before you place anything."""
    P = "t_" if mode == "live" else "r_"
    s = a["settings"]
    show('<div class="card-t">Order ticket</div>')
    if fixed_sym:
        sym = fixed_sym
        st.caption(f"Replaying **{sym}**")
    else:
        ss.setdefault(P + "sym", "AAPL")
        sym = st.text_input("Ticker", key=P + "sym", max_chars=10, placeholder="e.g. AAPL").strip().upper()
    ref = ref_fn(sym) if sym else None
    if not ref:
        show(ui.banner("warn", f"No price found for <b>{ui.e(sym or '?')}</b>. US-listed tickers only (e.g. AAPL, SPY)."))
        return
    if mode == "live":
        a["prices"][sym] = ref
    pos = a["positions"].get(sym, {}).get("qty", 0)
    ss.setdefault(P + "side", "Buy")
    side_lbl = st.segmented_control("Side", ["Buy", "Sell"], key=P + "side") or "Buy"
    side = side_lbl.lower()
    buy = side == "buy"
    if ss.get(P + "_last") != (sym, side):
        same_sym = ss.get(P + "_last", ("", ""))[0] == sym
        ss[P + "_last"] = (sym, side)
        if not same_sym:
            # Start new tickers at the size your risk rule allows (2% stop), so the first ticket passes the rules.
            qty0 = abs(pos) if pos else 1
            if not pos:
                sm0 = E.summary(a)
                p0 = E.plan(sm0["equity"], sm0["bp_avail"], s, side, E.est_fill("market", side, ref, ref, ref, s["slippage_bps"]),
                            E.tick(ref * (0.98 if buy else 1.02)), None, "limit", a["day"]["date"])
                qty0 = max(1, p0.get("shares", 0)) if p0.get("valid") else 1
            set_state(**{P + "limit": ref, P + "stop": ref, P + "trail": 2.0, P + "qty": qty0})
        set_state(**{P + "sl": E.tick(ref * (0.98 if buy else 1.02)), P + "tp": E.tick(ref * (1.05 if buy else 0.95))})
    closing = bool(pos) and ((pos > 0) != buy)
    if pos:
        st.caption(f"You hold **{pos:+,}** {sym} at {a['positions'][sym]['avg']:,.2f}. "
                   + ("This order closes (part of) it." if closing else "This order adds to it."))
    elif not buy:
        st.caption("No position: selling opens a **short** (margin accounts with $2,000+ only).")
    types = E.ORDER_TYPES
    typ = st.selectbox("Order type", types, format_func=lambda t: E.TYPE_LABEL[t], key=P + "type")
    limit = stop = trail = None
    trail_kind = "pct"
    if typ in ("limit", "stop_limit") or typ in ("stop",):
        c1, c2 = st.columns(2)
        if typ in ("stop", "stop_limit"):
            stop = c1.number_input("Stop (trigger)", min_value=0.0001, step=0.01, format="%.2f", key=P + "stop")
        if typ in ("limit", "stop_limit"):
            limit = (c2 if typ == "stop_limit" else c1).number_input("Limit price", min_value=0.0001, step=0.01,
                                                                    format="%.2f", key=P + "limit")
    if typ == "trailing":
        c1, c2 = st.columns(2)
        trail_kind = "pct" if c1.radio("Trail by", ["%", "$"], horizontal=True, key=P + "tk") == "%" else "amt"
        trail = c2.number_input("Trail amount", min_value=0.01, step=0.25, key=P + "trail")
    c1, c2 = st.columns([1.3, 1])
    qty = int(c1.number_input("Shares", min_value=1, step=1, key=P + "qty"))
    tif = c2.radio("Time in force", ["day", "gtc"], format_func=lambda x: {"day": "Day", "gtc": "GTC"}[x],
                   horizontal=True, key=P + "tif", help="Day: expires at today's 4:00 pm ET close. GTC: good until canceled.")
    sl = tp = None
    if not closing:
        ss.setdefault(P + "br", True)
        if st.toggle("Attach stop-loss and take-profit (bracket)", key=P + "br",
                     help="Both exits are placed when the entry fills. When one fills, the other is canceled (OCO)."):
            c1, c2 = st.columns(2)
            sl = c1.number_input("Stop-loss", min_value=0.0001, step=0.01, format="%.2f", key=P + "sl") or None
            tp = c2.number_input("Take-profit", min_value=0.0, step=0.01, format="%.2f", key=P + "tp",
                                 help="0 = no target") or None
    spec = {"sym": sym, "side": side, "qty": qty, "type": typ, "limit": limit, "stop": stop, "trail_kind": trail_kind,
            "trail": trail, "tif": tif, "sl": sl, "tp": tp}
    e_px = ref if typ == "trailing" else E.est_fill(typ, side, ref, limit, stop, s["slippage_bps"])
    sm = E.summary(a)
    if sl and not closing:
        p = E.plan(sm["equity"], sm["bp_avail"], s, side, e_px, sl, tp, "limit", a["day"]["date"])
        if p.get("valid") and p.get("shares", 0) > 0 and p["shares"] != qty:
            st.button(f"Size it from my {s['risk_pct']:g}% risk: {p['shares']:,} shares", key=P + "size",
                      on_click=set_state, kwargs={P + "qty": p["shares"]}, width="stretch")
    dry = E.place(copy.deepcopy(a), spec, now_t, quote=ref)
    rows = [("Price now", f"{ref:,.2f}"), ("Estimated fill", f"{e_px:,.2f}" + (" (incl. slippage)" if typ in ("market", "stop") else "")),
            ("Order value", m(qty * e_px))]
    if sl and not closing:
        risk = qty * (abs(e_px - sl) + sl * s["slippage_bps"] / 1e4)
        rows.append(("Risk to stop", f"{m(risk)} · {risk / sm['equity']:.2%} of equity" if sm["equity"] > 0 else m(risk)))
        if tp:
            rows.append(("Reward to target", f"{m(qty * abs(tp - e_px))} · 1:{abs(tp - e_px) / abs(e_px - sl):.2f}"))
    c = E.trade_costs(s, side, qty, e_px, a["day"]["date"] or E.et_date(now_t))
    rows.append(("Estimated costs", m(c["total"])))
    show(ui.kv(rows))
    for msg in dry["errors"]:
        show(ui.banner("bad", ui.e(msg)))
    for msg in dry["warnings"]:
        show(ui.banner("warn", ui.e(msg)))
    if st.button("Place order" if dry["ok"] else "Fix the issues above", type="primary", disabled=not dry["ok"],
                 key=P + "go", width="stretch"):
        r = E.place(a, spec, now_t, quote=ref)
        if r["ok"] and mode == "live" and market_open(now_t):
            E.process_quote(a, sym, ref, now_t + 0.001)
        ss[P + "flash"] = ("good", "Order placed.") if r["ok"] else ("bad", " ".join(r["errors"]))
        st.rerun(scope="fragment")
    fl = ss.pop(P + "flash", None)
    if fl:
        st.toast(fl[1])
    if mode == "live" and not market_open(now_t):
        st.caption("Market's closed: orders wait for the next session and fill on its first prices (9:30 am ET).")


def positions_view(a: dict, mode: str, now_t: float) -> None:
    P = "t_" if mode == "live" else "r_"
    pos = {k: v for k, v in a["positions"].items() if v["qty"]}
    if not pos:
        show('<p class="note">No open positions.</p>')
        return
    rows = []
    for sym, p in pos.items():
        last = a["prices"].get(sym, p["avg"])
        pnl = p["qty"] * (last - p["avg"])
        exits = [o for o in a["orders"] if o["sym"] == sym and o["status"] == "working" and o["role"] != "entry"]
        stops = [px_of(o) for o in exits if o["type"] in ("stop", "trailing", "stop_limit")]
        tgts = [px_of(o) for o in exits if o["type"] == "limit"]
        r_now = pnl / p["risk0"] if p.get("risk0") else None
        rows.append([ui.logo(sym) + f"<b>{ui.e(sym)}</b>",
                     f'<span class="tag {"long" if p["qty"] > 0 else "short"}">{"Long" if p["qty"] > 0 else "Short"}</span>',
                     f"{abs(p['qty']):,}", f"{p['avg']:,.2f}", f"{last:,.2f}",
                     f'<b class="{tone(pnl)}">{signed(pnl)}</b>', f'<span class="{tone(pnl)}">{(last / p["avg"] - 1) * (1 if p["qty"] > 0 else -1):+.2%}</span>',
                     f"{r_now:+.2f}R" if r_now is not None else "–",
                     ", ".join(f"{x:,.2f}" for x in stops if x) or '<span class="neg">none</span>',
                     ", ".join(f"{x:,.2f}" for x in tgts if x) or "–"])
    show(ui.table(["Symbol", "Side", "Shares", "Avg", "Last", "P&L", "P&L %", "Open R", "Stop", "Target"], rows))
    c1, c2, c3 = st.columns([1.4, 1, 1], vertical_alignment="bottom")
    pick = c1.selectbox("Position", list(pos), key=P + "pospick")
    if c2.button("Close at market", key=P + "close", width="stretch"):
        E.close_position(a, pick, now_t)
        if mode == "live" and market_open(now_t):
            q = live_price(pick)
            if q:
                E.process_quote(a, pick, q, now_t + 0.001)
        st.rerun(scope="fragment")
    with c3.popover("Protect (stop / target)", width="stretch"):
        p, last = pos[pick], a["prices"].get(pick, pos[pick]["avg"])
        lg = p["qty"] > 0
        sl = st.number_input("Stop-loss", min_value=0.0, step=0.01, format="%.2f", value=E.tick(last * (0.98 if lg else 1.02)),
                             key=P + "psl_" + pick)
        tp = st.number_input("Take-profit (0 = none)", min_value=0.0, step=0.01, format="%.2f",
                             value=E.tick(last * (1.05 if lg else 0.95)), key=P + "ptp_" + pick)
        st.caption("Replaces any stop or target already on this position. The two are linked: one fills, the other cancels.")
        if st.button("Save protection", key=P + "psave", type="primary"):
            r = E.protect(a, pick, sl or None, tp or None, now_t)
            ss[P + "flash"] = ("good", "Protection saved.") if r["ok"] else ("bad", " ".join(r["errors"]))
            st.rerun(scope="fragment")


def orders_view(a: dict, mode: str, now_t: float) -> None:
    P = "t_" if mode == "live" else "r_"
    live_orders = [o for o in a["orders"] if o["status"] in ("working", "pending")]
    if not live_orders:
        show('<p class="note">No open orders.</p>')
    else:
        role = {"entry": "Entry", "stop_loss": "Stop-loss", "take_profit": "Take-profit", "exit": "Exit"}
        rows = []
        for o in sorted(live_orders, key=lambda o: o["id"]):
            p = px_of(o)
            extra = (f" · trail {o['trail']:g}{'%' if o['trail_kind'] == 'pct' else '$'}" if o["type"] == "trailing" else "")
            if o["type"] == "stop_limit":
                extra = f" → limit {o['limit']:,.2f}" + (" (triggered)" if o["triggered"] else "")
            rows.append([f"#{o['id']}", f"<b>{ui.e(o['sym'])}</b>",
                         f'<span class="tag {"long" if o["side"] == "buy" else "short"}">{o["side"].title()}</span>',
                         f"{o['qty']:,}", E.TYPE_LABEL[o["type"]], (f"{p:,.2f}" if p else "market") + extra,
                         o["tif"].upper(), role[o["role"]] + (f" (OCO #{o['oco']})" if o["oco"] else ""),
                         "Waiting for entry" if o["status"] == "pending" else "Working", clock(o["placed_t"])])
        show(ui.table(["#", "Symbol", "Side", "Qty", "Type", "Price", "TIF", "Role", "Status", "Placed (ET)"], rows))
        c1, c2, c3 = st.columns([1.4, 1, 1], vertical_alignment="bottom")
        ids = [o["id"] for o in sorted(live_orders, key=lambda o: o["id"]) if o["status"] == "working" or o["role"] == "entry"]
        pick = c1.selectbox("Order", ids, format_func=lambda i: f"#{i}", key=P + "ordpick")
        if c2.button("Cancel order", key=P + "cancel", width="stretch"):
            E.cancel(a, pick, now_t)
            st.rerun(scope="fragment")
        if c3.button("Cancel all entries", key=P + "cancelall", width="stretch"):
            for o in live_orders:
                if o["role"] == "entry" and o["status"] == "working":
                    E.cancel(a, o["id"], now_t)
            st.rerun(scope="fragment")
    done = [o for o in a["orders"] if o["status"] in ("filled", "canceled", "expired")][-12:]
    if done:
        with st.expander(f"Recent filled, canceled and expired orders ({len(done)})"):
            show(ui.table(["#", "Symbol", "Side", "Qty", "Type", "Status", "Fill", "Note"],
                          [[f"#{o['id']}", ui.e(o["sym"]), o["side"].title(), f"{o['qty']:,}", E.TYPE_LABEL[o["type"]],
                            o["status"].title(), f"{o['fill_px']:,.2f}" if o["fill_px"] else "–", ui.e(o["note"] or "")]
                           for o in reversed(done)]))


def journal_view(a: dict) -> None:
    j = a["journal"]
    if not j:
        show('<p class="note">Closed trades show up here with their result in R (profit ÷ the risk you planned). '
             'Trades opened with a stop-loss get an R value.</p>')
        return
    wins = [x for x in j if x["pnl"] > 0]
    rs = [x["r"] for x in j if x["r"] is not None]
    net = sum(x["pnl"] for x in j)
    show('<div class="grid g4">' + "".join([
        ui.meter("Closed trades", f"{len(j)}"),
        ui.meter("Win rate", f"{len(wins) / len(j):.0%}", f"{len(wins)} won, {len(j) - len(wins)} lost or flat"),
        ui.meter("Average R", f"{sum(rs) / len(rs):+.2f}R" if rs else "–", "Expectancy per trade, in units of risk",
                 vcls=tone(sum(rs)) if rs else ""),
        ui.meter("Net P&L (after costs)", signed(net), vcls=tone(net)),
    ]) + "</div>")
    show(ui.table(["Closed (ET)", "Symbol", "Side", "Shares", "P&L", "R", "Exit"],
                  [[clock(x["closed_t"]), f"<b>{ui.e(x['sym'])}</b>", x["side"].title(), f"{x['qty']:,}",
                    f'<b class="{tone(x["pnl"])}">{signed(x["pnl"])}</b>', f"{x['r']:+.2f}R" if x["r"] is not None else "–",
                    ui.e(x["exit"])] for x in reversed(j[-30:])]))


def activity_view(a: dict) -> None:
    items = [(clock(x["t"]), x["kind"], x["text"]) for x in reversed(a["log"][-30:])]
    show(ui.activity(items) if items else '<p class="note">Nothing yet.</p>')


def practice_body(a: dict, mode: str, now_t: float, ref_fn, bars_fn, fixed_sym: str | None = None) -> None:
    dashboard(a)
    P = "t_" if mode == "live" else "r_"
    left, right = st.columns([1.75, 1], gap="medium")
    with right:
        with st.container(key="ticket" if mode == "live" else "r_ticket"):
            ticket(a, mode, now_t, ref_fn, fixed_sym)
    with left:
        if fixed_sym:
            csym = fixed_sym
        else:
            active = sorted({o["sym"] for o in a["orders"] if o["status"] in ("working", "pending")} | set(a["positions"]))
            opts = list(dict.fromkeys([ss.get("t_sym", "AAPL").strip().upper() or "AAPL"] + active))
            csym = st.selectbox("Chart", opts, key=P + "chartsym", label_visibility="collapsed") if len(opts) > 1 else opts[0]
        chart(a, csym, bars_fn(csym), key=P + "chart")
    # Fixed labels plus a key keep the chosen tab across reruns (labels with counts in them reset it).
    t1, t2, t3, t4 = st.tabs(["Positions", "Open orders", "Trade journal", "Activity"], key=P + "book", on_change="rerun")
    with t1:
        positions_view(a, mode, now_t)
    with t2:
        orders_view(a, mode, now_t)
    with t3:
        journal_view(a)
    with t4:
        activity_view(a)


# ------------------------------------------------------------------ live practice
def refresh_live(a: dict, now_t: float) -> None:
    syms = {o["sym"] for o in a["orders"] if o["status"] in ("working", "pending")} | set(a["positions"])
    is_open = market_open(now_t)
    for sym in sorted(syms):
        bars = bars_today(sym, bucket(60))
        if bars:
            E.process_bars(a, sym, bars, now_t)
        if is_open:
            q = quote(sym, bucket(LIVE_REFRESH))
            if q:
                E.process_quote(a, sym, q, now_t)
        elif bars:
            a["prices"][sym] = bars[-1]["c"]
    E.sync_day(a, E.session_for(now_t), now_t)
    E.check_risk(a, now_t)


def live_tab() -> None:
    show(ui.section_head("Practice · live", "Trade live US prices with practice money",
                         "Every order is checked against your rules before it's placed. Fills use Yahoo Finance prices "
                         "(they can lag by a minute), with your slippage and costs. Your account is saved in this browser."))

    @st.fragment(run_every=LIVE_REFRESH if market_open() else None)
    def live() -> None:
        a, now_t = ss.acct, time.time()
        refresh_live(a, now_t)
        if market_open(now_t):
            show(ui.live_badge(True, f"Market open · {datetime.fromtimestamp(now_t, ET):%-I:%M %p} ET · "
                                     f"prices refresh every {LIVE_REFRESH} s"))
        else:
            show(ui.live_badge(False, f"Market closed · {datetime.fromtimestamp(now_t, ET):%a %-I:%M %p} ET · "
                                      "next session opens 9:30 am ET. Want to practise now? Use Replay."))
        practice_body(a, "live", now_t, live_price, lambda s: bars_today(s, bucket(60)))
        save_account("store_save_live")

    live()


# ------------------------------------------------------------------ replay
def start_replay(sym: str, d: str, bars: list[dict], cash: float) -> None:
    a = E.new_account(cash, copy.deepcopy(ss.acct["settings"]))
    E.sync_day(a, d, bars[0]["t"])
    a["prices"][sym] = bars[0]["c"]
    a["last_bar"][sym] = bars[0]["t"]
    for k in [k for k in ss.keys() if str(k).startswith("r_")]:
        del ss[k]
    ss.rp = {"sym": sym, "date": d, "bars": bars, "i": 1, "acct": a, "play": False}


def advance(n: int) -> None:
    rp = ss.rp
    a, bars, sym = rp["acct"], rp["bars"], rp["sym"]
    for _ in range(n):
        if rp["i"] >= len(bars):
            break
        E.process_bar(a, sym, bars[rp["i"]])
        a["last_bar"][sym] = bars[rp["i"]]["t"]
        rp["i"] += 1
    if rp["i"] >= len(bars) and not rp.get("ended"):
        rp["ended"] = True
        rp["play"] = False
        E.end_session(a, bars[-1]["t"] + 60)


def replay_tab() -> None:
    show(ui.section_head("Practice · replay", "Replay a recent session, minute by minute",
                         "Pick a stock and one of the last few trading days, then step through it. Orders fill on the "
                         "next minute's prices, just like live. Great for practising when US markets are closed."))
    rp = ss.get("rp")
    if not rp:
        with st.container(key="rpin"):
            c1, c2, c3 = st.columns([1, 1.2, 1], vertical_alignment="bottom")
            ss.setdefault("rp_sym", "SPY")
            sym = c1.text_input("Ticker", key="rp_sym", max_chars=10).strip().upper()
            days = sessions(sym, bucket(3600)) if sym else {}
            if not days:
                c2.selectbox("Session", ["No recent 1-minute data"], disabled=True, key="rp_none")
                st.caption("Yahoo keeps 1-minute prices for about a week. Try SPY, AAPL or NVDA.")
                return
            ds = sorted(days, reverse=True)
            d = c2.selectbox("Session", ds, format_func=lambda x: datetime.fromisoformat(x).strftime("%a %-d %b %Y"), key="rp_date")
            cash = c3.number_input("Practice money ($)", min_value=500.0, value=float(ss.acct["deposits"]), step=500.0, key="rp_cash")
            st.caption("Uses the rules from the Your rules tab. The replay account is separate from your live one.")
            if st.button("Start replay", type="primary", key="rp_start"):
                start_replay(sym, d, days[d], cash)
                st.rerun()
        return

    bars, i = rp["bars"], rp["i"]
    c = st.columns([1, 1, 1, 1, 1.2, 1.3, 1.1], vertical_alignment="center")
    steps = [("+1 min", 1), ("+5 min", 5), ("+15 min", 15), ("+1 hour", 60), ("To the close", 10_000)]
    for col, (label, n) in zip(c[:5], steps):
        if col.button(label, key=f"rp_step_{n}", width="stretch", disabled=i >= len(bars)):
            advance(n)
            st.rerun()
    if i >= len(bars):
        play = c[5].toggle("Auto-play", value=False, key="rp_play_done", disabled=True)
    else:
        play = c[5].toggle("Auto-play", value=rp["play"], key="rp_play_t", help="Moves one minute per second.")
    if play != rp["play"] and i < len(bars):
        rp["play"] = play
        st.rerun()
    if c[6].button("New replay", key="rp_new", width="stretch"):
        del ss["rp"]
        st.rerun()

    @st.fragment(run_every=1.0 if rp["play"] else None)
    def view() -> None:
        r = ss.rp
        if r["play"] and r["i"] < len(r["bars"]):
            advance(1)
        a, bars_, k = r["acct"], r["bars"], r["i"]
        now_t = bars_[k - 1]["t"] + 59
        clock_s = datetime.fromtimestamp(bars_[k - 1]["t"] + 60, ET).strftime("%-I:%M %p")
        done = k >= len(bars_)
        show(ui.live_badge(r["play"], f"Replay · {r['sym']} · {datetime.fromisoformat(r['date']):%a %-d %b %Y} · "
                                      + ("session over (4:00 pm ET)" if done else f"{clock_s} ET · minute {k} of {len(bars_)}")))
        if done:
            sm = E.summary(a)
            show(ui.banner("info", f"<b>Session over.</b> Day P&amp;L {signed(sm['day_pnl'])}, "
                                   f"{len(a['journal'])} closed trade(s), {sm['open_positions']} still open. "
                                   "Day orders expired at the close. Start a new replay to try another day."))
        practice_body(a, "replay", now_t, lambda s: bars_[k - 1]["c"], lambda s: bars_[:k], fixed_sym=r["sym"])

    view()


# ------------------------------------------------------------------ plan a trade
def plan_tab() -> None:
    a = ss.acct
    s = a["settings"]
    show(ui.section_head("Plan a trade", "How many shares, what it risks, what it pays",
                         "Enter where you'd get in, where you're proven wrong (stop) and where you'd take profit. "
                         "The size comes from your risk per trade, then gets capped by buying power and your max position size. "
                         "Slippage and fees are included."))
    left, right = st.columns([1, 1.4], gap="large")
    with left:
        with st.container(key="planin"):
            ss.setdefault("p_sym", "AAPL")
            sym = st.text_input("Ticker (optional, fills in the price)", key="p_sym", max_chars=10).strip().upper()
            ref = live_price(sym) if sym else None
            ss.setdefault("p_side", "Long")
            side_lbl = st.segmented_control("Direction", ["Long", "Short"], key="p_side") or "Long"
            buy = side_lbl == "Long"
            if ss.get("p__last") != (sym, side_lbl) and ref:
                ss["p__last"] = (sym, side_lbl)
                set_state(p_entry=ref, p_stop=E.tick(ref * (0.98 if buy else 1.02)),
                          p_target=E.tick(ref * (1.05 if buy else 0.95)))
            for k, v in (("p_entry", 100.0), ("p_stop", 98.0 if buy else 102.0), ("p_target", 105.0 if buy else 95.0)):
                ss.setdefault(k, v)
            if ref:
                st.caption(f"{sym} last price: **{ref:,.2f}**")
            etype = st.selectbox("Entry order", ["limit", "market", "stop"], format_func=lambda t: E.TYPE_LABEL[t], key="p_type",
                                 help="Market and stop entries include slippage; a limit fills at its price.")
            c1, c2, c3 = st.columns(3)
            entry = c1.number_input("Entry", min_value=0.0001, step=0.01, format="%.2f", key="p_entry")
            stop = c2.number_input("Stop-loss", min_value=0.0001, step=0.01, format="%.2f", key="p_stop")
            target = c3.number_input("Target", min_value=0.0, step=0.01, format="%.2f", key="p_target") or None
            c4, c5 = st.columns(2)
            ss.setdefault("p_eq", float(round(E.values(a)["equity"], 2)))
            equity = c4.number_input("Account size ($)", min_value=100.0, step=500.0, key="p_eq")
            ss.setdefault("p_risk", float(s["risk_pct"]))
            risk_pct = c5.number_input("Risk per trade (%)", min_value=0.05, max_value=10.0, step=0.25, key="p_risk",
                                       help="Commonly 0.5% to 2%. Your saved default lives on the Your rules tab.")
    s2 = dict(s, risk_pct=risk_pct)
    tmp = E.new_account(equity, copy.deepcopy(s2))
    bp = E.buying_power(tmp)["bp"]
    d = datetime.now(ET).date().isoformat()
    p = E.plan(equity, bp, s2, "buy" if buy else "sell", entry, stop, target, etype, d)
    with right:
        if not p["valid"]:
            show(ui.banner("bad", f"<b>Can't size this trade.</b> {ui.e(p['why'])}"))
            return
        n = p["shares"]
        show(f'<div class="card"><div class="l note" style="margin:0">Position size</div>'
             f'<div class="big">{n:,} shares<small>≈ {m(p["notional"])}</small></div>'
             f'<p style="margin-top:6px">Limited by <b>{ui.e(p["bound"])}</b>. Risk budget {m(p["budget"])} '
             f'({risk_pct:g}% of {m(equity)}). By risk alone: {p["n_risk"]:,} · by buying power: {p["n_bp"]:,} · '
             f'by max position ({s["max_position_pct"]:g}%): {p["n_cap"]:,}.</p></div>')
        rr = p.get("rr_net")
        tiles = [ui.meter("Risk if stopped", m(p["risk"]), f"{p['risk'] / equity:.2%} of the account · this is 1R", None, "", "neg")]
        if target:
            ok_rr = rr >= s["min_rr"]
            tiles += [ui.meter("Reward at target", m(p["reward"]), "After fees", None, "", "pos"),
                      ui.meter("Reward : risk", f"1 : {rr:.2f}", f"Before costs 1 : {p['rr_gross']:.2f} · aim for 1:{s['min_rr']:g}+",
                               None, "ok" if ok_rr else "warn"),
                      ui.meter("Break-even win rate", f"{p['breakeven_winrate']:.1%}", "Win more often than this and the trade pays over time")]
        show('<div class="grid g4" style="margin-top:12px">' + "".join(tiles) + "</div>")
        show('<div class="card" style="margin-top:12px">' + ui.ladder("buy" if buy else "sell", p["fill"], stop, target, p["risk"],
                                                                      p.get("reward"), rr, n) + "</div>")
        cs, ct = p["costs_stop"], p.get("costs_target")
        crow = [("Entry commission", m(cs["entry"]["commission"])),
                ("Exit commission", m(cs["exit"]["commission"])),
                ("SEC fee (on the sale)", m(cs["exit" if buy else "entry"]["sec"])),
                ("FINRA TAF (on the sale)", m(cs["exit" if buy else "entry"]["taf"]) + (" · paused to Dec 31, 2026" if E.taf_paused(d) else "")),
                ("Slippage, entry + stop", m(cs["slippage"])),
                ("Round trip if stopped", f"<b>{m(cs['entry']['total'] + cs['exit']['total'] + cs['slippage'])}</b>")]
        if ct:
            crow.append(("Round trip if target hits", m(cs["entry"]["total"] + ct["total"])))
        streak = 5 * p["risk"]
        c1, c2 = st.columns(2)
        with c1:
            show('<div class="card"><div class="card-t">Costs in this plan</div>' + ui.kv(crow) + "</div>")
        with c2:
            chk = [("ok" if p["risk"] <= p["budget"] + 1e-6 else "bad", f"Risk {m(p['risk'])} is within your {risk_pct:g}% budget"),
                   ("ok", "Stop-loss set (it's what makes the size possible)")]
            if target:
                chk.append(("ok" if rr >= s["min_rr"] else "warn",
                            f"Reward:risk 1:{rr:.2f} " + ("meets" if rr >= s["min_rr"] else "is below") + f" your 1:{s['min_rr']:g} minimum"))
            chk.append(("ok" if n > 0 else "bad", "Fits buying power and your max position size" if n > 0 else
                        "Not even 1 share fits: widen the budget or tighten the stop"))
            chk.append(("warn" if streak / equity > 0.1 else "ok",
                        f"Five stops in a row would cost {m(streak)} ({streak / equity:.1%} of the account)"))
            show('<div class="card"><div class="card-t">Against your rules</div>' + ui.checks(chk) + "</div>")
        if n > 0:
            def load_ticket():
                set_state(t_sym=sym or "AAPL", t_side="Buy" if buy else "Sell", t_type=etype, t_qty=n, t_limit=entry, t_stop=entry,
                          t_br=True, t_sl=stop, t_tp=target or 0.0, t__last=(sym or "AAPL", "buy" if buy else "sell"))
                ss.plan_loaded = True
                ss.main_tab = "Practice · live"
            st.button("Send this plan to the live order ticket", on_click=load_ticket, type="primary", key="p_send")
            if ss.pop("plan_loaded", False):
                st.toast("Plan sent: the live order ticket is filled in.")


# ------------------------------------------------------------------ rules
def rules_tab() -> None:
    a = ss.acct
    s = a["settings"]
    show(ui.section_head("Your rules", "The guardrails every order is checked against",
                         "These are the order and risk parameters most beginners skip. Set them once; the planner and both "
                         "practice accounts use them. Changes save automatically in this browser."))

    def bind(key: str, widget, *args, path: tuple = (), **kw):
        """A settings widget whose change lands in the account before the page re-renders,
        so every tab sees the new rule in the same run."""
        tgt = s
        for p in path:
            tgt = tgt[p]
        ss.setdefault("set_" + key, tgt[key])

        def apply(key=key, path=path):
            t = ss.acct["settings"]
            for p in path:
                t = t[p]
            t[key] = ss["set_" + key]

        return widget(*args, key="set_" + key, on_change=apply, **kw)

    c1, c2, c3 = st.columns(3, gap="medium")
    with c1:
        show(ui.sec("Risk per trade"))
        bind("risk_pct", st.slider, "Risk per trade (% of equity)", 0.25, 5.0, step=0.25,
             help="Commonly 0.5% to 2%. At 1%, ten losses in a row cost about 10%.")
        bind("strict_risk", st.toggle, "Block trades that risk more than this")
        bind("require_stop", st.toggle, "Every entry needs a stop-loss")
        bind("min_rr", st.number_input, "Minimum reward:risk (1 : x)", 0.5, 10.0, step=0.5)
        bind("enforce_min_rr", st.toggle, "Block trades below the minimum (otherwise warn)")
    with c2:
        show(ui.sec("Daily and position limits"))
        bind("max_daily_loss_pct", st.slider, "Max daily loss (% of the day's starting equity)", 0.5, 10.0, step=0.5,
             help="Hit it and new entries lock until the next trading day.")
        bind("flatten_on_lock", st.toggle, "Also close every position when the lock trips")
        bind("max_trades_day", st.number_input, "Max new trades per day", 1, 100, step=1)
        bind("max_open_positions", st.number_input, "Max open positions", 1, 50, step=1)
        bind("max_position_pct", st.number_input, "Max size of one position (% of equity)", 5.0, 400.0, step=5.0,
             help="Above 100% only works in a margin account.")
    with c3:
        show(ui.sec("Costs"))
        models = {"zero": "Zero-commission app", "per_share": "Per share", "flat": "Flat per order", "pct": "% of trade value"}
        bind("model", st.selectbox, "Commission", list(models), path=("commission",), format_func=models.get)
        cm = s["commission"]["model"]
        if cm == "per_share":
            bind("per_share", st.number_input, "$ per share", 0.0, 0.1, step=0.001, format="%.3f", path=("commission",))
            bind("min", st.number_input, "Minimum per order ($)", 0.0, 20.0, step=0.5, path=("commission",))
            bind("max_pct", st.number_input, "Cap (% of trade value)", 0.0, 5.0, step=0.5, path=("commission",))
        elif cm == "flat":
            bind("flat", st.number_input, "$ per order", 0.0, 50.0, step=0.5, path=("commission",))
        elif cm == "pct":
            bind("pct", st.number_input, "% of trade value", 0.0, 2.0, step=0.05, path=("commission",))
        bind("slippage_bps", st.select_slider, "Slippage on market and stop fills",
             options=[0.0, 1.0, 2.0, 5.0, 10.0, 20.0, 30.0, 50.0, 100.0],
             format_func=lambda b: f"{b:g} bps ({b / 100:g}%)",
             help="About 1-2 bps for the most liquid stocks and ETFs, 10+ for small or volatile ones.")
        bind("reg_fees", st.toggle, "Include SEC and FINRA fees on sales")

    show(ui.sec("Account and day-trading rules"))
    c1, c2 = st.columns(2, gap="medium")
    with c1:
        rules = {"intraday": "FINRA intraday margin (current, since Jun 4, 2026)",
                 "pdt": "Old pattern day trader rule (some brokers until Oct 20, 2027)"}
        bind("dt_rule", st.radio, "Day-trading rule for margin accounts", list(rules), format_func=rules.get)
        if s["dt_rule"] == "pdt":
            bind("pdt_protection", st.toggle, "PDT protection: block a 4th day trade instead of letting it flag the account")
        sm = E.summary(a)
        show(f'<p class="note">Account type: <b>{"Margin" if s["account_type"] == "margin" else "Cash"}</b> · '
             f'equity {m(sm["equity"])} · buying power {m(sm["bp"])}. {ui.e(sm["bp_basis"])}</p>')
    with c2:
        with st.expander("Add or withdraw practice money"):
            amt = st.number_input("Amount ($)", min_value=0.0, value=1000.0, step=500.0, key="dep_amt")
            d1, d2 = st.columns(2)
            if d1.button("Deposit", key="dep_in", width="stretch"):
                E.deposit(a, amt, time.time())
                st.rerun()
            if d2.button("Withdraw", key="dep_out", width="stretch"):
                if amt <= E.settled_cash(a) and amt <= E.values(a)["equity"]:
                    E.deposit(a, -amt, time.time())
                    st.rerun()
                else:
                    st.error("You can only withdraw settled cash you actually have.")
        with st.expander("Start over (new practice account)"):
            cash = st.number_input("Starting balance ($)", min_value=500.0, value=10000.0, step=500.0, key="new_cash")
            kind = st.radio("Account type", ["margin", "cash"], horizontal=True, key="new_kind",
                            format_func=lambda k: {"margin": "Margin", "cash": "Cash"}[k],
                            help="Cash: no borrowing or shorting, and sale proceeds settle the next business day. "
                                 "Margin: borrowing and shorting with $2,000+ equity.")
            sure = st.checkbox("Yes, erase my practice positions, orders and journal", key="new_sure")
            if st.button("Reset account", disabled=not sure, key="new_go", type="primary"):
                keep = copy.deepcopy(s)
                keep["account_type"] = kind
                ss.acct = E.new_account(cash, keep)
                forget_setting_widgets()
                ss.pop("new_sure", None)
                st.rerun()
        with st.expander("Back up or restore"):
            st.download_button("Download my practice account (.json)", json.dumps(a, indent=1), "trade-risk-lab-account.json",
                               mime="application/json", key="bk_dl")
            up = st.file_uploader("Restore from a backup", type=["json"], key="bk_up")
            if up is not None and st.button("Restore", key="bk_go"):
                try:
                    got = migrate(json.loads(up.getvalue().decode("utf-8")))
                except (ValueError, UnicodeDecodeError):
                    got = None
                if got:
                    ss.acct = got
                    forget_setting_widgets()
                    st.rerun()
                else:
                    st.error("That file isn't a Trade Risk Lab backup.")


# ------------------------------------------------------------------ learn
def learn_tab() -> None:
    show(ui.section_head("Learn", "Order types and risk parameters, explained",
                         "The most underrated part of trading isn't finding trades. It's the plumbing: how orders fill, "
                         "how much you risk, and when you stop.", anchor="how-it-works"))
    show(ui.sec("The six order types"))
    show(ui.order_cards())
    show(ui.sec("Position sizing"))
    show('<div class="formula"><b>Shares</b> = (account × risk %) ÷ (distance from entry to stop + slippage + fees per share)'
         '<br>Example: $10,000 × 1% = $100 risk. Entry $50, stop $48 → $2 a share → <b>50 shares</b> ($2,500 position). '
         'Then it is capped by buying power and your max position size.</div>')
    show(ui.sec("Reward : risk and the win rate you need"))
    rows = []
    for r in (1, 1.5, 2, 3, 4):
        rows.append([f"1 : {r:g}", f"{1 / (1 + r):.1%}", f"{(0.5 * r - 0.5):+.2f}R"])
    c1, c2 = st.columns([1, 1.2], gap="medium")
    with c1:
        show(ui.table(["Reward : risk", "Break-even win rate", "Result per trade at 50% wins"], rows))
    with c2:
        show('<div class="card"><div class="card-t">Why 1:2 or better</div><p>At 1:2, a win pays twice what a loss costs, so '
             'you can be wrong two times out of three and still break even (before costs). Costs and slippage shave the '
             'real ratio, which is why the planner shows both. R is one unit of planned risk: a trade that gains twice what '
             'it risked is +2R.</p></div>')
    show(ui.sec("Daily loss limit, trade caps and position caps"))
    show('<div class="grid g3">'
         '<div class="card"><div class="card-t">Max daily loss</div><p>A fixed % of the day\'s starting equity. When you hit it, '
         'the simulator cancels waiting entries and locks new ones until the next trading day; exits still work. The idea is '
         'to stop a bad day before it turns into a bad month.</p></div>'
         '<div class="card"><div class="card-t">Max trades per day</div><p>Counts new entries, including ones still waiting to '
         'fill. Overtrading is how small edges get eaten by costs and emotion.</p></div>'
         '<div class="card"><div class="card-t">Max open positions and size</div><p>Caps how many bets are open at once and how big '
         'any one can be. Five positions in the same sector are closer to one big bet than five small ones.</p></div></div>')
    show(ui.sec("Buying power, margin and the day-trade rule"))
    show('<div class="grid g2">'
         '<div class="card"><div class="card-t">Cash vs margin</div><p>A <b>cash account</b> spends settled cash only. US stock trades '
         'settle the next business day (T+1), so sale proceeds can\'t be reused until then, and there\'s no shorting. A '
         '<b>margin account</b> can borrow: positions held overnight need 50% equity (Regulation T), and equity must stay at '
         'least 25% of the market value of your longs (FINRA\'s maintenance minimum; many brokers ask for more). Under $2,000 of '
         'equity, a margin account trades cash only.</p></div>'
         '<div class="card"><div class="card-t">The pattern day trader rule is gone (mostly)</div><p>For 25 years, a margin account '
         'under $25,000 was limited to 3 day trades in 5 business days. The SEC approved FINRA\'s replacement on April 14, 2026, '
         'and it took effect on <b>June 4, 2026</b>: no $25,000 minimum and no day-trade count. Instead, an account must stay '
         'inside its maintenance margin all day; a shortfall is an <b>intraday margin deficit</b> that must be met promptly, and '
         'repeated misses can restrict the account for up to 90 days. Brokers may keep the old rule until <b>October 20, 2027</b>, '
         'so the simulator offers both (Your rules tab).</p></div></div>')
    show(ui.sec("Costs: commission, regulatory fees and slippage"))
    show('<div class="grid g3">'
         '<div class="card"><div class="card-t">Commission</div><p>Most US apps charge $0 per stock trade. Others charge per share '
         '(for example $0.005 with a $1 minimum) or a flat fee. Pick yours on the Your rules tab.</p></div>'
         f'<div class="card"><div class="card-t">Regulatory fees (sales only)</div><p><b>SEC fee:</b> ${E.SEC_FEE_PER_MILLION:.2f} per '
         f'$1 million sold (since April 4, 2026). <b>FINRA TAF:</b> ${E.TAF_PER_SHARE:.6f} a share, max ${E.TAF_MAX:.2f} a trade; '
         'FINRA paused it from October 1 to December 31, 2026, and it resumes at the same rate in 2027. Both are tiny on small '
         'trades.</p></div>'
         '<div class="card"><div class="card-t">Slippage</div><p>The gap between the price you expected and the one you got. Market '
         'and stop orders pay it; limit orders don\'t (they risk not filling instead). It grows with volatility and shrinks '
         'with liquidity: 1-2 bps (0.01-0.02%) for SPY, far more for small caps.</p></div></div>')
    show(ui.sec("How the simulator fills orders"))
    show('<div class="card"><p>'
         '• Prices are 1-minute bars and live quotes from Yahoo Finance (regular hours, 9:30 am to 4:00 pm ET). An order only '
         'uses prices from after you placed it.<br>'
         '• Market orders fill at the next price, plus slippage. Limits fill at the limit or better once price reaches it. '
         'Stops fill at the stop (or worse on a gap) plus slippage.<br>'
         '• If a stop-loss and a take-profit could both have filled inside the same minute, the simulator assumes the stop '
         'filled first. That\'s the cautious choice.<br>'
         '• Orders fill in full (no partial fills), there are no exchange holidays in the calendar, and the old PDT count '
         'treats each same-day close as one day trade. Real brokers differ in the details, so treat the results as '
         'practice, not a promise.</p></div>')
    show('<p class="note src" style="margin-top:14px">Sources: '
         '<a href="https://www.finra.org/rules-guidance/notices/26-10" target="_blank" rel="noopener">FINRA Regulatory Notice 26-10</a> · '
         '<a href="https://www.finra.org/investors/insights/intraday-margin-requirements" target="_blank" rel="noopener">FINRA: Understanding the New Intraday Margin Requirements</a> · '
         '<a href="https://www.sec.gov/rules-regulations/fee-rate-advisories/2026-2" target="_blank" rel="noopener">SEC Section 31 fee rate advisory (FY2026)</a> · '
         '<a href="https://www.finra.org/rules-guidance/rule-filings/sr-finra-2024-019/fee-adjustment-schedule" target="_blank" rel="noopener">FINRA TAF schedule</a> · '
         '<a href="https://www.finra.org/sites/default/files/2026-09/SR-FINRA-2026-021.pdf" target="_blank" rel="noopener">FINRA TAF pause (SR-FINRA-2026-021)</a> · '
         '<a href="https://www.finra.org/sites/default/files/2026-09/SR-FINRA-2026-020.pdf" target="_blank" rel="noopener">2027-28 fees at 2026 rates (SR-FINRA-2026-020)</a>. '
         'Rules checked December 2026.</p>')


# ------------------------------------------------------------------ page
with st.container(key="hero"):
    show(ui.nav() + ui.hero_copy())

# key + on_change="rerun" keeps the selected tab on the server, so buttons that rerun the page don't send people
# back to the first tab. Every tab still renders each run, so widget values in hidden tabs are kept.
tab_plan, tab_live, tab_replay, tab_rules, tab_learn = st.tabs(
    ["Plan a trade", "Practice · live", "Practice · replay", "Your rules", "Learn"], key="main_tab", on_change="rerun")
with tab_plan:
    plan_tab()
with tab_live:
    live_tab()
with tab_replay:
    replay_tab()
with tab_rules:
    rules_tab()
with tab_learn:
    learn_tab()
show(ui.footer())
save_account("store_save")
