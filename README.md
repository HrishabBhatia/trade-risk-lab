# Trade Risk Lab

**Live site:** https://trade-risk-lab.streamlit.app · by Hrishab Raj Bhatia

A free paper-trading simulator for the most underrated part of trading: order types and risk parameters.
Plan a trade and see how many shares fit your risk, what it costs and what it pays. Then practise on live US
prices, or replay a recent session minute by minute, with guardrails that stop you when a real account would.
Practice money only. No sign-up, and no real orders are sent anywhere.

## What's in it

- **Order types:** market, limit, stop, stop-limit, trailing stop ($ or %), and bracket orders (an entry with a
  stop-loss and take-profit that cancel each other, OCO). Day or GTC time in force.
- **Position size calculator:** shares from account size × risk % ÷ (distance to the stop + slippage + fees),
  then capped by buying power and your max position size. It tells you which limit was binding.
- **Stop-loss and take-profit with reward:risk:** gross and after costs, plus the break-even win rate.
- **Max daily loss limit** (% of the day's starting equity) that cancels waiting entries and locks new ones
  until the next trading day. Optional: close everything when it trips.
- **Max trades per day, max open positions and max position size.**
- **Buying power, margin and the day-trade rule:** cash accounts (settled cash, T+1), margin accounts
  (Reg T 50% overnight, 25% maintenance, no leverage under $2,000), and both day-trading regimes:
  - FINRA's intraday margin standard, in force since **June 4, 2026** (no $25,000 minimum, no day-trade count;
    deficits must be met promptly, repeated misses can restrict the account).
  - The old pattern day trader rule (3 day trades in 5 business days under $25,000), which brokers may keep
    until **October 20, 2027**, with a counter and optional PDT protection.
- **Slippage and commission estimates:** zero-commission, per-share, flat or % commission; SEC Section 31 fee
  ($20.60 per $1M sold since April 4, 2026) and FINRA TAF ($0.000195/share, max $9.79, paused Oct 1 to Dec 31, 2026).
- **Trade journal** with results in R, win rate and expectancy. The practice account is saved in your browser.

## How fills work

Prices are 1-minute bars and quotes from Yahoo Finance (regular hours, may lag about a minute). An order only
sees prices from after it was placed. Market orders fill at the next price plus slippage; limits at the limit
or better; stops at the stop (or worse on a gap) plus slippage; stop-limits only within their limit. If a
stop-loss and take-profit could both fill in the same minute, the stop is assumed first. No partial fills and no
exchange-holiday calendar. Treat results as practice, not a promise.

## Run it yourself

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Tests

```bash
python tests/test_engine.py   # every order type and risk rule, on made-up prices
python tests/regress.py       # clicks through the whole site with fake Yahoo data (no network)
```

## Sources (checked December 2026)

- [FINRA Regulatory Notice 26-10](https://www.finra.org/rules-guidance/notices/26-10) and
  [Understanding the New Intraday Margin Requirements](https://www.finra.org/investors/insights/intraday-margin-requirements)
- [SEC Section 31 fee rate advisory, FY2026](https://www.sec.gov/rules-regulations/fee-rate-advisories/2026-2)
- [FINRA TAF schedule](https://www.finra.org/rules-guidance/rule-filings/sr-finra-2024-019/fee-adjustment-schedule),
  [TAF pause (SR-FINRA-2026-021)](https://www.finra.org/sites/default/files/2026-09/SR-FINRA-2026-021.pdf),
  [2027-28 fees at 2026 rates (SR-FINRA-2026-020)](https://www.finra.org/sites/default/files/2026-09/SR-FINRA-2026-020.pdf)

Educational simulator. Not investment advice. Also by me: [10-K Forensic Auditor](https://10k-forensic-auditor.streamlit.app).
