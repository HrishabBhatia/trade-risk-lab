"""
Look and feel for Trade Risk Lab. Same design language as the 10-K Forensic Auditor:
a dark photographic hero over a light, card-based page with one blue accent.
Green and red only ever mean gain and loss. Animations are subtle and off for reduced motion.
"""
from __future__ import annotations

import html

GITHUB_URL = "https://github.com/HrishabBhatia/trade-risk-lab"
AUDITOR_URL = "https://10k-forensic-auditor.streamlit.app"
AUTHOR = "Hrishab Raj Bhatia"
# Free under the Unsplash License; credited in the footer.
HERO_PHOTO = "https://images.unsplash.com/photo-1611974789855-9c2a0a7236a3?w=2200&q=70&auto=format&fit=crop"
CREDIT = ("Maxim Hopman", "https://unsplash.com/@nampoh")

e = html.escape

CSS = """
<style>
:root {
  --navy:#0A1120; --bg:#F4F6FA; --card:#FFFFFF; --line:#E3E8EF; --line2:#CBD5E1;
  --text:#0F172A; --soft:#334155; --muted:#5B6B7F; --blue:#0E66F0; --sky:#5AA2FF;
  --g:#0F9F6E; --a:#D97706; --r:#DC3545; --ease:cubic-bezier(.2,.8,.2,1);
  --shadow:0 1px 2px rgba(15,23,42,.05), 0 4px 16px rgba(15,23,42,.04);
  --gutter:max(20px, calc(50vw - 610px));
}
.stApp {background: var(--bg) !important;}
[data-testid="stHeader"], [data-testid="stDecoration"] {display: none !important;}
[data-testid="stMain"] {overflow-x: hidden;}
[data-testid="stElementContainer"]:has([data-testid="stMarkdownContainer"] > style:first-child) {display: none;}
.block-container {max-width: 1220px; padding-top: 0 !important; padding-bottom: 0 !important;}
@keyframes fadeUp {from {opacity:0; transform:translateY(10px);} to {opacity:1; transform:none;}}
@keyframes livepulse {0% {box-shadow:0 0 0 0 rgba(22,199,132,.55);} 70% {box-shadow:0 0 0 7px rgba(22,199,132,0);}
  100% {box-shadow:0 0 0 0 rgba(22,199,132,0);}}

/* hero */
.st-key-hero {width:100vw !important; max-width:100vw; margin-left:calc(50% - 50vw) !important;
  padding:18px var(--gutter) 64px var(--gutter); color:#fff; position:relative;
  background: linear-gradient(90deg, rgba(7,12,24,.96) 0%, rgba(7,12,24,.88) 45%, rgba(7,12,24,.62) 100%),
              url(%HERO%) center 40% / cover no-repeat, var(--navy);}
@media (max-width: 640px) {.st-key-hero {padding-bottom: 40px;}}
.topnav {display:flex; align-items:center; justify-content:space-between; gap:16px; padding:4px 0 6px;}
.brand {display:flex; align-items:center; gap:10px; font-weight:750; font-size:1.02rem; letter-spacing:-.01em; color:#fff;}
.brand .mark {height:30px; padding:0 8px; border-radius:8px; display:grid; place-items:center; flex:none;
              background:var(--blue); color:#fff; font-weight:850; font-size:.78rem; letter-spacing:.02em;}
.brand .dim {color:rgba(255,255,255,.6); font-weight:500;}
.brand-text {display:flex; flex-direction:column; gap:1px; line-height:1.2;}
.brand .byline {color:rgba(255,255,255,.66); font-weight:500; font-size:.8rem; letter-spacing:0;}
.brand .byline b {color:#fff; font-weight:650;}
.navlinks {display:flex; align-items:center; gap:24px; font-size:.9rem;}
.navlinks a {color:rgba(255,255,255,.72) !important; text-decoration:none !important; transition:color .2s;}
.navlinks a:hover {color:#fff !important;}
.navlinks a.pill-link {border:1px solid rgba(255,255,255,.3); padding:6px 14px; border-radius:8px;}
@media (max-width: 640px) {.navlinks a:not(.pill-link) {display:none;} .brand .dim {display:none;}}
.eyebrow {display:inline-block; font-size:.74rem; font-weight:700; letter-spacing:.14em; text-transform:uppercase;
          color:var(--sky); margin-top:52px;}
.hero-h1 {font-size:clamp(2.2rem, 4.8vw, 3.9rem); line-height:1.04; letter-spacing:-.04em; font-weight:800;
          color:#fff; max-width:820px; margin:14px 0 18px; animation: fadeUp .7s var(--ease) both;}
.hero-h1 .accent {color:var(--sky);}
.hero-lede {color:rgba(255,255,255,.8); font-size:1.1rem; line-height:1.6; max-width:660px; margin:0;
            animation: fadeUp .7s .08s var(--ease) both;}
.hero-facts {display:flex; flex-wrap:wrap; gap:10px; margin-top:26px; animation: fadeUp .7s .14s var(--ease) both;}
.hero-facts span {font-size:.82rem; padding:6px 12px; border-radius:999px; border:1px solid rgba(255,255,255,.2);
                  background:rgba(255,255,255,.06); color:rgba(255,255,255,.86);}

/* sections */
.kicker {font-size:.74rem; font-weight:800; letter-spacing:.16em; text-transform:uppercase; color:var(--blue);}
.section-h {font-size:clamp(1.4rem, 2.6vw, 2rem); font-weight:800; letter-spacing:-.03em; margin:6px 0 6px; color:var(--text);}
.section-sub {color:var(--muted); font-size:1rem; line-height:1.6; max-width:720px; margin:0 0 18px;}
.sec {display:flex; align-items:baseline; gap:10px; margin:26px 0 10px; color:var(--text); font-size:.8rem;
      font-weight:800; letter-spacing:.14em; text-transform:uppercase;}
.note {font-size:.86rem; color:var(--muted); line-height:1.55; margin:4px 0;}

/* tabs */
.stTabs [role="tablist"] {gap:4px; background:var(--card); border:1px solid var(--line); padding:5px; border-radius:12px;
  box-shadow:var(--shadow); overflow-x:auto; margin-top:26px;}
.stTabs [role="tab"] {height:44px; padding:0 18px; border-radius:8px; transition: background .2s, color .2s; white-space:nowrap;}
.stTabs [role="tab"]:hover {background:#F1F5F9;}
.stTabs [role="tab"][aria-selected="true"] {background:#EAF2FF; color:var(--blue);}
.stTabs [role="tab"] p {font-weight:650; font-size:.95rem;}
.stTabs [data-baseweb="tab-highlight"], .stTabs [data-baseweb="tab-border"] {display:none;}
.stTabs [role="tabpanel"] {padding-top:14px;}

/* cards and grids */
.grid {display:grid; gap:14px;}
.g2 {grid-template-columns:repeat(2,minmax(0,1fr));} .g3 {grid-template-columns:repeat(3,minmax(0,1fr));}
.g4 {grid-template-columns:repeat(4,minmax(0,1fr));} .g6 {grid-template-columns:repeat(6,minmax(0,1fr));}
@media (max-width: 1100px) {.g6 {grid-template-columns:repeat(3,minmax(0,1fr));} .g4 {grid-template-columns:repeat(2,minmax(0,1fr));}}
@media (max-width: 760px) {.g2, .g3, .g4, .g6 {grid-template-columns:1fr 1fr;}}
@media (max-width: 480px) {.g2, .g3 {grid-template-columns:1fr;}}
.card {background:var(--card); border:1px solid var(--line); border-radius:14px; padding:18px; box-shadow:var(--shadow);
       animation: fadeUp .5s var(--ease) both;}
.card-t {font-weight:750; font-size:1.02rem; margin-bottom:6px; color:var(--text);}
.card p {color:var(--muted); font-size:.92rem; line-height:1.6; margin:0;}
.card code, .formula code {font-size:.8rem; color:var(--soft); background:#F1F5F9; border:1px solid var(--line);
            padding:2px 7px; border-radius:6px; white-space:normal;}
.card svg.diag {width:100%; height:auto; display:block; margin:4px 0 10px; border-radius:10px; background:#F8FAFD;
                border:1px solid var(--line);}

/* dashboard meters */
.m {background:var(--card); border:1px solid var(--line); border-radius:14px; padding:14px 16px 13px; box-shadow:var(--shadow);
    animation: fadeUp .45s var(--ease) both; min-width:0;}
.m .l {color:var(--muted); font-size:.78rem; font-weight:650; letter-spacing:.01em; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;}
.m .v {font-size:1.32rem; font-weight:800; letter-spacing:-.02em; color:var(--text); margin-top:3px; white-space:nowrap;}
.m .f {font-size:.76rem; color:var(--muted); margin-top:4px; line-height:1.35;}
.m .bar {height:6px; border-radius:99px; background:#EDF1F6; margin-top:9px; overflow:hidden;}
.m .bar i {display:block; height:100%; border-radius:99px; background:var(--blue); transition: width .5s var(--ease);}
.m.ok .bar i {background:var(--g);} .m.warn .bar i {background:var(--a);} .m.bad .bar i {background:var(--r);}
.m.bad {border-color:#F3C2C7;} .m.warn {border-color:#F4D7A8;}
.pos {color:var(--g) !important;} .neg {color:var(--r) !important;}

/* banners */
.banner {display:flex; gap:12px; align-items:flex-start; border-radius:12px; padding:13px 16px; margin:8px 0 12px;
         border:1px solid var(--line); border-left:5px solid; background:var(--card); box-shadow:var(--shadow); line-height:1.5;
         color:var(--soft); font-size:.95rem; animation: fadeUp .4s var(--ease) both;}
.banner b {color:var(--text);}
.banner.bad {border-left-color:var(--r); background:#FFF7F8;} .banner.warn {border-left-color:var(--a); background:#FFFBF3;}
.banner.info {border-left-color:var(--blue);} .banner.good {border-left-color:var(--g);}

/* status line */
.livebadge {display:inline-flex; align-items:center; gap:7px; font-size:12.5px; font-weight:600; color:var(--muted); margin:0 0 6px;}
.livebadge .dot {width:7px; height:7px; border-radius:50%; background:#94A3B8; flex:none;}
.livebadge.on .dot {background:#16C784; animation:livepulse 2s infinite;}

/* checks list */
.checks {list-style:none; padding:0; margin:6px 0 0;}
.checks li {display:flex; gap:9px; align-items:flex-start; padding:6px 0; border-bottom:1px solid #EEF2F6; font-size:.92rem; color:var(--soft); line-height:1.45;}
.checks li:last-child {border-bottom:0;}
.checks .i {flex:none; width:20px; height:20px; border-radius:50%; display:grid; place-items:center; font-size:.72rem; font-weight:900; color:#fff; margin-top:1px;}
.checks .ok .i {background:var(--g);} .checks .bad .i {background:var(--r);} .checks .warn .i {background:var(--a);}

/* big result numbers */
.big {font-size:2.3rem; font-weight:850; letter-spacing:-.03em; color:var(--text); line-height:1.05;}
.big small {font-size:.95rem; color:var(--muted); font-weight:600; margin-left:6px; letter-spacing:0;}
.kv {display:flex; justify-content:space-between; gap:10px; padding:7px 0; border-bottom:1px solid #EEF2F6; font-size:.92rem; color:var(--soft);}
.kv:last-child {border-bottom:0;} .kv b {color:var(--text); font-weight:700; text-align:right;}

/* tables */
.tbl {width:100%; border-collapse:collapse; font-size:.9rem; background:var(--card); border:1px solid var(--line); border-radius:12px; overflow:hidden;}
.tbl th {text-align:left; font-size:.74rem; text-transform:uppercase; letter-spacing:.08em; color:var(--muted); font-weight:750;
         background:#F8FAFD; padding:9px 12px; border-bottom:1px solid var(--line);}
.tbl td {padding:9px 12px; border-bottom:1px solid #EEF2F6; color:var(--soft); white-space:nowrap;}
.tbl tr:last-child td {border-bottom:0;}
.tbl-wrap {overflow-x:auto; border-radius:12px; box-shadow:var(--shadow);}
.tag {display:inline-block; font-size:.72rem; font-weight:750; padding:2px 8px; border-radius:6px; background:#EEF2F7; color:var(--soft);}
.tag.long {background:#E7F7F1; color:var(--g);} .tag.short {background:#FDECEE; color:var(--r);}
.tag.blue {background:#EAF2FF; color:var(--blue);}
.logo {width:22px; height:22px; border-radius:6px; border:1px solid var(--line); background:#fff; object-fit:contain; padding:2px;
       vertical-align:middle; margin-right:7px;}

/* activity */
.act {display:flex; gap:10px; padding:7px 0; border-bottom:1px solid #EEF2F6; font-size:.88rem; color:var(--soft); line-height:1.45;}
.act .tm {flex:none; color:var(--muted); font-variant-numeric:tabular-nums; width:64px;}
.act .d {flex:none; width:8px; height:8px; border-radius:50%; margin-top:6px; background:#94A3B8;}
.act.good .d {background:var(--g);} .act.bad .d {background:var(--r);} .act.warn .d {background:var(--a);} .act.info .d {background:var(--blue);}

/* containers with keys */
.st-key-ticket, .st-key-r_ticket, .st-key-planin, .st-key-rpin {background:var(--card); border:1px solid var(--line); border-radius:14px;
  padding:16px 16px 10px; box-shadow:var(--shadow);}
[data-testid="stPlotlyChart"] {background:var(--card); border:1px solid var(--line); border-radius:14px; padding:6px 0 2px;
  overflow:hidden; box-shadow:var(--shadow);}
[data-testid="stExpander"] details {border-radius:12px !important; border-color:var(--line) !important; background:var(--card);}
.formula {font-size:1rem; padding:13px 16px; border-radius:12px; border:1px solid var(--line); background:var(--card);
          margin:6px 0 12px; color:var(--soft); box-shadow:var(--shadow); line-height:1.6;}
.formula b {color:var(--blue);}
.src a {color:var(--blue) !important;}

/* footer */
.foot {margin:70px calc(50% - 50vw) 0; padding:38px var(--gutter) 32px; background:var(--navy); color:rgba(255,255,255,.62);
       font-size:.86rem; line-height:1.7;}
.foot .cols {display:flex; flex-wrap:wrap; justify-content:space-between; gap:18px 40px;}
.foot b {color:#fff;} .foot a {color:rgba(255,255,255,.78) !important; text-decoration:none !important;}
.foot a:hover {color:#fff !important;}
.foot .fine {margin-top:20px; padding-top:16px; border-top:1px solid rgba(255,255,255,.1); font-size:.78rem; color:rgba(255,255,255,.45);}

@media (prefers-reduced-motion: reduce) {
  .hero-h1, .hero-lede, .hero-facts, .card, .m, .banner {animation:none !important;}
  .livebadge.on .dot {animation:none;} .m .bar i {transition:none;}
}
</style>
""".replace("%HERO%", HERO_PHOTO)


def nav() -> str:
    return (
        '<nav class="topnav" aria-label="Site">'
        '<div class="brand"><span class="mark" aria-hidden="true">1R</span>'
        '<span class="brand-text"><span>Trade Risk Lab <span class="dim">· paper trading with guardrails</span></span>'
        f'<span class="byline">by <b>{AUTHOR}</b></span></span></div>'
        '<div class="navlinks"><a href="#how-it-works">How it works</a>'
        f'<a href="{AUDITOR_URL}" target="_blank" rel="noopener">10-K Auditor</a>'
        f'<a class="pill-link" href="{GITHUB_URL}" target="_blank" rel="noopener">GitHub ↗</a></div></nav>'
    )


def hero_copy() -> str:
    facts = ["Market, limit, stop, stop-limit, trailing, bracket", "Position size from your risk %",
             "Daily loss lock", "Margin and day-trade rules", "Real fees and slippage"]
    return (
        '<div class="eyebrow">Free · No sign-up · Live US prices · Practice money only</div>'
        '<div class="hero-h1" role="heading" aria-level="1">Practice the part of trading that keeps you in the game: '
        '<span class="accent">risk</span>.</div>'
        '<p class="hero-lede">Plan a trade and see exactly how many shares fit your risk, what it costs and what it '
        'pays if it works. Then practise on live prices (or replay a past session) with guardrails that stop you '
        'when a real account would.</p>'
        '<div class="hero-facts">' + "".join(f"<span>{e(f)}</span>" for f in facts) + "</div>"
    )


def section_head(kicker: str, title: str, sub: str = "", anchor: str = "") -> str:
    a = f' id="{anchor}"' if anchor else ""
    return (f'<div{a} style="margin-top:6px"><div class="kicker">{e(kicker)}</div><div class="section-h">{e(title)}</div>'
            + (f'<p class="section-sub">{sub}</p>' if sub else "") + "</div>")


def sec(title: str) -> str:
    return f'<div class="sec">{e(title)}</div>'


def banner(tone: str, html_body: str) -> str:
    return f'<div class="banner {tone}" role="status">{html_body}</div>'


def live_badge(on: bool, text: str) -> str:
    return f'<div class="livebadge{" on" if on else ""}"><span class="dot" aria-hidden="true"></span>{e(text)}</div>'


def meter(label: str, value: str, foot: str = "", frac: float | None = None, tone: str = "", vcls: str = "") -> str:
    bar = ""
    if frac is not None:
        bar = f'<div class="bar"><i style="width:{max(0.0, min(1.0, frac)) * 100:.1f}%"></i></div>'
    return (f'<div class="m {tone}"><div class="l">{e(label)}</div><div class="v {vcls}">{e(value)}</div>'
            f'{bar}' + (f'<div class="f">{foot}</div>' if foot else "") + "</div>")


def checks(items: list[tuple[str, str]]) -> str:
    sym = {"ok": "✓", "bad": "!", "warn": "!"}
    return '<ul class="checks">' + "".join(
        f'<li class="{k}"><span class="i" aria-hidden="true">{sym[k]}</span><span>{t}</span></li>' for k, t in items) + "</ul>"


def kv(rows: list[tuple[str, str]]) -> str:
    return "".join(f'<div class="kv"><span>{e(a)}</span><b>{b}</b></div>' for a, b in rows)


def logo(sym: str) -> str:
    return (f'<img class="logo" alt="" src="https://financialmodelingprep.com/image-stock/{e(sym)}.png" '
            f'onerror="this.style.display=\'none\'">')


def table(head: list[str], rows: list[list[str]]) -> str:
    th = "".join(f"<th>{e(h)}</th>" for h in head)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f'<div class="tbl-wrap"><table class="tbl"><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>'


def activity(items: list[tuple[str, str, str]]) -> str:
    return "".join(f'<div class="act {k}"><span class="tm">{e(t)}</span><span class="d" aria-hidden="true"></span>'
                   f'<span>{e(x)}</span></div>' for t, k, x in items)


def ladder(side: str, entry: float, stop: float, target: float | None, risk: float, reward: float | None,
           rr: float | None, shares: int) -> str:
    """Price ladder: the stop zone in red, the target zone in green, entry in the middle."""
    W, H, L, R, T, B = 560, 250, 18, 300, 18, 18
    pts = [entry, stop] + ([target] if target else [])
    lo, hi = min(pts), max(pts)
    pad = (hi - lo) * 0.18 or entry * 0.01
    lo, hi = lo - pad, hi + pad

    def y(p: float) -> float:
        return T + (hi - p) / (hi - lo) * (H - T - B)

    ye, ys = y(entry), y(stop)
    out = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Price ladder: entry {entry:.2f}, stop {stop:.2f}'
           + (f', target {target:.2f}' if target else "") + '" style="width:100%;height:auto;display:block">']
    out.append(f'<rect x="{L}" y="{min(ye, ys):.1f}" width="{R - L}" height="{abs(ys - ye):.1f}" fill="#FDECEE"/>')
    if target:
        yt = y(target)
        out.append(f'<rect x="{L}" y="{min(ye, yt):.1f}" width="{R - L}" height="{abs(yt - ye):.1f}" fill="#E7F7F1"/>')
    out.append(f'<line x1="{(L + R) / 2}" y1="{T}" x2="{(L + R) / 2}" y2="{H - B}" stroke="#CBD5E1" stroke-dasharray="3 4"/>')

    def mark(p: float, color: str, name: str, extra: str, bold: bool = False) -> None:
        yy = y(p)
        out.append(f'<line x1="{L}" y1="{yy:.1f}" x2="{R}" y2="{yy:.1f}" stroke="{color}" stroke-width="{3 if bold else 2}"/>')
        out.append(f'<circle cx="{R}" cy="{yy:.1f}" r="4.5" fill="{color}"/>')
        out.append(f'<text x="{R + 14}" y="{yy - 3:.1f}" font-size="14" font-weight="750" fill="#0F172A">{e(name)} '
                   f'<tspan font-weight="600" fill="#334155">{p:,.2f}</tspan></text>')
        out.append(f'<text x="{R + 14}" y="{yy + 15:.1f}" font-size="12.5" fill="{color}" font-weight="650">{e(extra)}</text>')

    if target:
        mark(target, "#0F9F6E", "Target", f"+${reward:,.0f}" + (f"  ·  {rr:.2f}R" if rr else ""))
    mark(entry, "#0E66F0", "Entry", f"{shares:,} shares {'long' if side == 'buy' else 'short'}", bold=True)
    mark(stop, "#DC3545", "Stop", f"-${risk:,.0f}  ·  1R")
    out.append("</svg>")
    return "".join(out)


# ---- order-type diagrams for the Learn tab (hand-drawn price paths) ----
def _diag(path: str, extra: str, label: str) -> str:
    return (f'<svg class="diag" viewBox="0 0 240 110" role="img" aria-label="{e(label)}">{extra}'
            f'<polyline points="{path}" fill="none" stroke="#334155" stroke-width="2" stroke-linejoin="round"/></svg>')


def _hl(y: float, color: str, text: str) -> str:
    return (f'<line x1="8" y1="{y}" x2="232" y2="{y}" stroke="{color}" stroke-width="1.6" stroke-dasharray="5 4"/>'
            f'<text x="230" y="{y - 4}" font-size="10" text-anchor="end" fill="{color}" font-weight="700">{text}</text>')


def _dot(x: float, y: float, color: str, hollow: bool = False) -> str:
    return (f'<circle cx="{x}" cy="{y}" r="5" fill="{"#fff" if hollow else color}" stroke="{color}" stroke-width="2"/>')


ORDER_CARDS = [
    ("Market", "Fills right away at the best price available. Certain to fill, uncertain price: in a fast or thin "
               "market you pay the spread and slippage.",
     _diag("10,60 40,58 70,52 100,56 130,48 160,50 190,42 230,44", _dot(40, 58, "#0E66F0"), "Market order fills at once")),
    ("Limit", "Buy at this price or lower (sell at this price or higher). Certain price, uncertain fill: if price "
              "never reaches it, nothing happens.",
     _diag("10,30 50,42 85,60 110,78 135,70 170,52 230,40", _hl(78, "#0F9F6E", "buy limit") + _dot(110, 78, "#0F9F6E"),
           "Buy limit fills when price dips to it")),
    ("Stop", "Dormant until price touches the stop, then becomes a market order. Used to cut a loss: it fills, "
             "but can fill below the stop on a fast drop or gap.",
     _diag("10,30 50,38 90,50 120,62 150,84 190,90 230,94", _hl(70, "#DC3545", "sell stop") + _dot(155, 86, "#DC3545"),
           "Sell stop triggers and fills a little below the stop")),
    ("Stop-limit", "Triggers at the stop, then only fills at the limit or better. Protects the price, not the exit: "
                   "if price gaps through the limit, you may still be in the trade.",
     _diag("10,30 60,40 100,52 105,96 150,92 185,70 230,56",
           _hl(58, "#DC3545", "stop") + _hl(72, "#D97706", "limit") + _dot(105, 96, "#D97706", True) + _dot(184, 72, "#D97706"),
           "Stop-limit skips a gap and fills later at its limit")),
    ("Trailing stop", "A stop that follows the price up by a set $ or % and never moves back down. Locks in gains "
                      "while letting a winner run.",
     _diag("10,80 40,70 70,58 100,44 130,30 160,26 190,42 230,60",
           '<polyline points="10,98 40,88 70,76 100,62 130,48 160,44 230,44" fill="none" stroke="#DC3545" '
           'stroke-width="1.6" stroke-dasharray="5 4"/>' + _dot(195, 44, "#DC3545"),
           "Trailing stop rises with price then triggers on the pullback")),
    ("Bracket (OCO)", "An entry with a stop-loss and a take-profit attached. When one exit fills, the other is "
                      "canceled (one-cancels-other), so you can't end up double-exited.",
     _diag("10,60 40,58 70,52 100,46 130,36 160,24 190,26 230,30",
           _hl(24, "#0F9F6E", "take-profit") + _hl(84, "#DC3545", "stop-loss (canceled)") + _dot(40, 58, "#0E66F0")
           + _dot(160, 24, "#0F9F6E"), "Bracket: entry, then the take-profit fills and the stop is canceled")),
]


def order_cards() -> str:
    return '<div class="grid g3">' + "".join(
        f'<div class="card">{d}<div class="card-t">{e(t)}</div><p>{e(x)}</p></div>' for t, x, d in ORDER_CARDS) + "</div>"


def footer() -> str:
    return (
        '<footer class="foot"><div class="cols">'
        f'<div><b>Trade Risk Lab</b><br>Built by {AUTHOR}</div>'
        '<div>Prices: Yahoo Finance (may be delayed)<br>Logos: Financial Modeling Prep</div>'
        f'<div><a href="{GITHUB_URL}" target="_blank" rel="noopener">Source code</a><br>'
        f'<a href="{AUDITOR_URL}" target="_blank" rel="noopener">Also by me: 10-K Forensic Auditor</a></div></div>'
        '<div class="fine">Educational simulator with practice money. No real orders are sent anywhere, and nothing here is '
        f'investment advice. Hero photo by <a href="{CREDIT[1]}" target="_blank" rel="noopener">{CREDIT[0]}</a> on Unsplash.</div>'
        "</footer>"
    )


STORE_JS = """
export default function (component) {
  const { data, setTriggerValue } = component;
  const KEY = 'trade-risk-lab.account.v1';
  const d = data || {};
  try {
    if (d.mode === 'load') {
      const v = window.localStorage.getItem(KEY);
      setTriggerValue('loaded', v === null ? '' : v);
    } else if (d.mode === 'save' && typeof d.payload === 'string') {
      if (window.__trlLast !== d.payload) { window.localStorage.setItem(KEY, d.payload); window.__trlLast = d.payload; }
    } else if (d.mode === 'clear') {
      window.localStorage.removeItem(KEY); window.__trlLast = null;
    }
  } catch (err) {
    if (d.mode === 'load') setTriggerValue('loaded', '');
  }
}
"""
