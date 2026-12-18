"""Clicks through the whole site with fake prices (no network). Run: python tests/regress.py"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
from streamlit.testing.v1 import AppTest

H = os.path.join(HERE, "harness.py")
FAILS = []


def ok(c, msg):
    print(("PASS " if c else "FAIL ") + msg)
    if not c:
        FAILS.append(msg)


def text(at):
    return " ".join(m.value for m in at.markdown)


def fresh():
    return AppTest.from_file(H, default_timeout=90).run()


at = fresh()
ok(not at.exception, "page loads without errors" + (f": {at.exception}" if at.exception else ""))
t = text(at)
ok("Trade Risk Lab" in t and "by <b>Hrishab Raj Bhatia</b>" in t, "brand and byline in the top bar")
ok(len(at.tabs) >= 5, "five main tabs")
ok("Position size" in t and "Break-even win rate" in t, "planner shows a size and break-even win rate")
ok("Against your rules" in t and "Costs in this plan" in t, "planner shows the rules check and costs")
ok("Buying power" in t and "Day trades" in t, "live dashboard renders")
ok("Order ticket" in t, "order ticket renders")
ok("The six order types" in t and "June 4, 2026" in t, "Learn tab covers order types and the new day-trade rule")

# planner: shares for 1% of $10,000, entry 100, stop 98 (5 bps stop slippage)
ok("25 shares<small>" in t and "By risk alone: 48" in t and "your max position size" in t,
   "planner: 1% risk allows 48 shares, the 25% position cap binds at 25")

# place a bracket order from the live ticket
go = at.button(key="t_go")
ok(not go.disabled, "default AAPL bracket order passes every rule")
go.click().run()
ok(not at.exception, "placing the order works" + (f": {at.exception}" if at.exception else ""))
acct = at.session_state["acct"]
ok(len([o for o in acct["orders"] if o["status"] in ("working", "pending", "filled")]) == 3,
   "bracket = entry + stop-loss + take-profit in the account")

# a rule-breaking size is blocked with a reason
at.number_input(key="t_qty").set_value(1000).run()
t = text(at)
ok(at.button(key="t_go").disabled and "max position size" in t, "1,000 shares is blocked by the max position size rule")
at.number_input(key="t_qty").set_value(10).run()

# rules tab edits the saved settings
at.slider(key="set_risk_pct").set_value(2.0).run()
ok(at.session_state["acct"]["settings"]["risk_pct"] == 2.0, "changing risk per trade updates the account rules")
at.radio(key="set_dt_rule").set_value("pdt").run()
ok("Old PDT rule" in text(at) and at.session_state["acct"]["settings"]["dt_rule"] == "pdt", "switching to the old PDT rule shows the 3-trade counter")

# replay: start a session, buy with a bracket, run to the close
at = fresh()
at.button(key="rp_start").click().run()
ok(not at.exception and "rp" in at.session_state, "replay starts" + (f": {at.exception}" if at.exception else ""))
at.number_input(key="r_qty").set_value(4).run()
at.number_input(key="r_sl").set_value(495.0).run()
at.number_input(key="r_tp").set_value(520.0).run()
ok(not at.button(key="r_go").disabled, "replay bracket passes the rules")
at.button(key="r_go").click().run()
at.button(key="rp_step_10000").click().run()
rp = at.session_state["rp"]
j = rp["acct"]["journal"]
ok(not at.exception and rp.get("ended"), "replay runs to the close")
ok(len(j) == 1 and j[0]["exit"] == "Take-profit" and j[0]["r"] and j[0]["r"] > 3, "the take-profit hits on the rally (+R recorded)")
ok("Session over" in text(at), "session-over summary shows")

# reset account
at = fresh()
at.checkbox(key="new_sure").check().run()
at.radio(key="new_kind").set_value("cash").run()
at.button(key="new_go").click().run()
ok(at.session_state["acct"]["settings"]["account_type"] == "cash", "reset to a cash account works")
ok("Settled cash" in text(at), "cash account buying power is settled cash")

# tabs keep their place: a button that reruns the page must not jump back to the first tab
at = fresh()
at.session_state["main_tab"] = "Practice · replay"
at.run()
at.button(key="rp_start").click().run()
ok(not at.exception and at.session_state["main_tab"] == "Practice · replay", "Start replay keeps you on the replay tab")
at.button(key="p_send").click().run()
ok(not at.exception and at.session_state["main_tab"] == "Practice · live", "sending a plan opens the live tab")
ok(at.session_state["t_br"] is True and at.session_state["t_sl"] == 98.0, "the sent plan fills the live ticket")
ok("105.00" in text(at) or at.session_state["p_target"] == 105.0, "default target is 5% (passes 1:2 after slippage)")

# a new ticker starts at the risk-sized amount, so the first ticket passes the rules
at = fresh()
q = at.session_state["t_qty"]
ok(1 < q <= 25 and not any(b.label == "Fix the issues above" for b in at.button), f"live ticket starts risk-sized ({q} shares) and placeable")
at.session_state["main_tab"] = "Practice · replay"
at.run()
at.button(key="rp_start").click().run()
ok(not any(b.label == "Fix the issues above" for b in at.button), f"replay ticket starts placeable ({at.session_state['r_qty']} shares)")

print(f"\n{len(FAILS)} failed" if FAILS else "\nall checks passed")
sys.exit(1 if FAILS else 0)
