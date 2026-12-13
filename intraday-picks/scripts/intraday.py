#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["yfinance>=0.2.40", "pandas>=2.0.0"]
# ///
"""Intraday toolkit for NSE stocks (shared by the intraday-picks and intraday-live skills).

Pre-market / next session (intraday-picks):
  pulse                               Global + India cues, session clock.
  screen [--top N]                    Rank long/short candidates from daily data.
  plan SYM... --capital C --risk R    Daily levels + next-session long/short plans + size.

In-session (intraday-live):
  live SYM... --capital C --risk R    5m VWAP/ORB/RS/setups + live conditional plan.
  scan [--top N]                      Live setups across the universe (max 5 shown by agent).
  check SYM --side L|S --entry E --qty Q [--stop S] [--price P]
                                      Verdict on an open position: HOLD / TIGHTEN / EXIT.

Data: Yahoo Finance, 15-20 min delayed. Times are IST.
"""
import argparse, json, math, sys, warnings
from datetime import datetime, timedelta, time as dtime
from zoneinfo import ZoneInfo
warnings.filterwarnings("ignore")
import pandas as pd
import yfinance as yf

IST = ZoneInfo("Asia/Kolkata")
OPEN, CLOSE = dtime(9, 15), dtime(15, 30)

UNIVERSE = """RELIANCE HDFCBANK ICICIBANK INFY TCS SBIN BHARTIARTL ITC LT KOTAKBANK AXISBANK HINDUNILVR
BAJFINANCE MARUTI SUNPHARMA M&M TITAN ULTRACEMCO ASIANPAINT NTPC POWERGRID ONGC TATASTEEL JSWSTEEL HCLTECH
WIPRO TECHM LTM ADANIENT ADANIPORTS COALINDIA BAJAJFINSV BAJAJ-AUTO NESTLEIND GRASIM HINDALCO CIPLA DRREDDY
DIVISLAB APOLLOHOSP EICHERMOT HEROMOTOCO BRITANNIA TATACONSUM SHRIRAMFIN INDUSINDBK SBILIFE HDFCLIFE TRENT
BEL HAL BPCL IOC GAIL VEDL NMDC SAIL JINDALSTEL TATAPOWER ADANIGREEN ADANIPOWER DLF GODREJPROP OBEROIRLTY
LODHA PNB BANKBARODA CANBK UNIONBANK IDFCFIRSTB FEDERALBNK AUBANK BANDHANBNK RBLBANK YESBANK IDEA INDUSTOWER
CHOLAFIN MUTHOOTFIN MANAPPURAM LICHSGFIN PFC RECLTD IRFC BHEL SIEMENS ABB CGPOWER POLYCAB HAVELLS DIXON
VOLTAS KAYNES PERSISTENT COFORGE MPHASIS LTTS TATAELXSI NAUKRI PAYTM POLICYBZR ETERNAL NYKAA IRCTC INDIGO
TVSMOTOR ASHOKLEY TMPV TMCV BHARATFORG MOTHERSON BOSCHLTD EXIDEIND ESCORTS BALKRISIND MRF LUPIN AUROPHARMA
BIOCON ZYDUSLIFE ALKEM TORNTPHARM GLENMARK LAURUSLABS MAXHEALTH PIDILITIND BERGEPAINT DABUR MARICO GODREJCP
COLPAL UBL UPL PIIND CHAMBLFERT DEEPAKNTR SRF AMBUJACEM ACC SHREECEM DALBHARAT JSWENERGY NHPC SJVN TATACHEM
TATACOMM HINDZINC NATIONALUM CONCOR MCX BSE CDSL ANGELONE HDFCAMC IEX OIL PETRONET IGL MGL ICICIGI ICICIPRULI
LICI JIOFIN SUZLON MAZDOCK BDL HINDPETRO""".split()

FNO = set(UNIVERSE)

PULSE = {
    "NIFTY 50": "^NSEI", "BANK NIFTY": "^NSEBANK", "INDIA VIX": "^INDIAVIX", "NIFTY IT": "^CNXIT",
    "S&P 500": "^GSPC", "NASDAQ": "^IXIC", "DOW": "^DJI", "US 10Y yield": "^TNX", "Dollar index": "DX-Y.NYB",
    "Nikkei": "^N225", "Hang Seng": "^HSI", "Shanghai": "000001.SS", "KOSPI": "^KS11",
    "Brent crude": "BZ=F", "Gold": "GC=F", "Copper": "HG=F", "USD/INR": "INR=X",
}

# ---------- clock ----------
def now_ist():
    return datetime.now(IST)

def session_window(n=None):
    n = n or now_ist()
    t = n.time()
    if n.weekday() >= 5: return "CLOSED_WEEKEND"
    if t < dtime(9, 0): return "PRE_MARKET"
    if t < OPEN: return "PRE_OPEN"
    if t < dtime(9, 30): return "OPENING_RANGE"       # observe only
    if t < dtime(11, 30): return "MORNING"
    if t < dtime(13, 0): return "MIDDAY_CHOP"         # low-odds
    if t < dtime(14, 30): return "AFTERNOON"
    if t < dtime(15, 15): return "LAST_HOUR"          # no fresh entries
    if t < CLOSE: return "SQUARE_OFF"
    return "POST_CLOSE"

WINDOW_RULES = {
    "CLOSED_WEEKEND": "Market closed. Plan the next session.",
    "PRE_MARKET": "No entries. Read gap vs plans.",
    "PRE_OPEN": "No entries. Read pre-open gap vs plans.",
    "OPENING_RANGE": "Observe only until 09:30. Opening range forming.",
    "MORNING": "Best window. Full setups allowed.",
    "MIDDAY_CHOP": "Low-odds chop. Only A+ setups, half size.",
    "AFTERNOON": "Setups allowed; trend continuation preferred.",
    "LAST_HOUR": "No fresh entries. Manage and exit only.",
    "SQUARE_OFF": "Exit everything now (broker auto square-off ~15:20).",
    "POST_CLOSE": "Market closed. Review the day; plan the next session.",
}

def market_open(n=None):
    n = n or now_ist()
    return n.weekday() < 5 and OPEN <= n.time() < CLOSE

def next_session(n=None):
    n = n or now_ist()
    d = n.date()
    if n.weekday() < 5 and n.time() < OPEN:
        return d.isoformat()
    d += timedelta(days=1)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d.isoformat()

# ---------- data ----------
def sym(s):
    s = s.upper().strip()
    return s if ("." in s or s.startswith("^") or "=" in s) else s + ".NS"

DROPPED = []

def hist(tickers, period="6mo", interval="1d"):
    df = yf.download(tickers, period=period, interval=interval, group_by="ticker",
                     auto_adjust=False, progress=False, threads=True)
    out = {}
    for t in tickers:
        try:
            d = df[t] if len(tickers) > 1 else df
            if isinstance(d.columns, pd.MultiIndex):
                d = d.droplevel(0, axis=1) if t in d.columns.get_level_values(0) else d.droplevel(1, axis=1)
            d = d.dropna(subset=["Close"])
            if interval == "1d" and len(d) and market_open():
                if d.index[-1].date() == now_ist().date():
                    d = d.iloc[:-1]            # drop today's partial daily bar while market is open
            if len(d) >= 2:
                out[t] = d
            else:
                DROPPED.append(t)
        except Exception:
            DROPPED.append(t)
    return out

def r2(x):
    return None if x is None or (isinstance(x, float) and math.isnan(x)) else round(float(x), 2)

def atr(d, n=14):
    pc = d["Close"].shift(1)
    tr = pd.concat([d["High"] - d["Low"], (d["High"] - pc).abs(), (d["Low"] - pc).abs()], axis=1).max(axis=1)
    return tr.rolling(n).mean()

def rsi(c, n=14):
    delta = c.diff()
    up = delta.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-delta.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn)

# ---------- daily metrics ----------
def metrics(d, nifty=None):
    c, h, l, o, v = d["Close"], d["High"], d["Low"], d["Open"], d["Volume"]
    H, L, C, O = h.iloc[-1], l.iloc[-1], c.iloc[-1], o.iloc[-1]
    A = atr(d).iloc[-1]
    P = (H + L + C) / 3
    BC = (H + L) / 2
    TC = 2 * P - BC
    rng = h - l
    m = {
        "date": str(d.index[-1].date()), "open": r2(O), "high": r2(H), "low": r2(L), "close": r2(C),
        "chg_pct": r2((C / c.iloc[-2] - 1) * 100), "chg5_pct": r2((C / c.iloc[-6] - 1) * 100) if len(c) > 6 else None,
        "atr14": r2(A), "atr_pct": r2(A / C * 100),
        "rvol": r2(v.iloc[-1] / v.iloc[-21:-1].mean()) if len(v) > 21 else None,
        "turnover_cr_20d": r2((c * v).iloc[-20:].mean() / 1e7),
        "ema20": r2(c.ewm(span=20).mean().iloc[-1]), "ema50": r2(c.ewm(span=50).mean().iloc[-1]),
        "rsi14": r2(rsi(c).iloc[-1]),
        "hi20": r2(h.iloc[-21:-1].max()), "lo20": r2(l.iloc[-21:-1].min()),
        "period_hi": r2(h.max()), "period_lo": r2(l.min()), "period_days": len(d),
        "close_loc": r2((C - L) / (H - L)) if H > L else 0.5,
        "nr7": bool(rng.iloc[-1] == rng.iloc[-7:].min()),
        "inside_day": bool(H <= h.iloc[-2] and L >= l.iloc[-2]),
        "pivots": {"R2": r2(P + (H - L)), "R1": r2(2 * P - L), "P": r2(P), "S1": r2(2 * P - H), "S2": r2(P - (H - L))},
        "cpr": {"TC": r2(max(TC, BC)), "BC": r2(min(TC, BC)), "width_pct": r2(abs(TC - BC) / C * 100)},
    }
    if nifty is not None and len(nifty) > 6 and len(c) > 6:
        m["rs5_vs_nifty"] = r2(m["chg5_pct"] - (nifty["Close"].iloc[-1] / nifty["Close"].iloc[-6] - 1) * 100)
    t = 0
    t += 1 if C > m["ema20"] else -1
    t += 1 if m["ema20"] > m["ema50"] else -1
    t += 1 if m["rsi14"] > 55 else (-1 if m["rsi14"] < 45 else 0)
    t += 1 if m["close_loc"] > 0.7 else (-1 if m["close_loc"] < 0.3 else 0)
    t += 1 if (m.get("rs5_vs_nifty") or 0) > 1 else (-1 if (m.get("rs5_vs_nifty") or 0) < -1 else 0)
    m["trend_score"] = t
    m["bias"] = "LONG" if t >= 2 else ("SHORT" if t <= -2 else "NEUTRAL")
    return m

def levels_beyond(levels, ref, s):
    v = sorted({x for x in levels if x and (x - ref) * s > 0})
    return v if s > 0 else v[::-1]

def size(capital, risk_pct, leverage, entry, per):
    risk_amt = capital * risk_pct / 100
    q = int(risk_amt // per) if per > 0 else 0
    cap_q = int(capital * leverage // entry)
    qty = min(q, cap_q)
    return {"qty": qty, "exposure": r2(qty * entry), "max_loss": r2(qty * per), "capped_by_capital": qty == cap_q and q > cap_q}

def build_plan(side, entry, stop, levels, capital, risk_pct, leverage, symbol):
    s = 1 if side == "LONG" else -1
    per = abs(entry - stop)
    floor = entry * 0.0025                                   # min stop 0.25% for costs/slippage
    if per < floor:
        stop, per = entry - s * floor, floor
    raw_t1, raw_t2 = entry + s * 2 * per, entry + s * 3 * per
    lv = levels_beyond(levels, entry, s)
    t1, t2, note = raw_t1, raw_t2, []
    hurdles = [x for x in lv if abs(x - entry) < per]          # levels inside 1R: flag, don't target
    if hurdles: note.append(f"hurdle(s) inside 1R: {hurdles} — expect a stall there")
    lv = [x for x in lv if abs(x - entry) >= per]
    if lv and (lv[0] - raw_t1) * s < 0:                       # a level blocks before 2R
        t1 = lv[0]; note.append(f"T1 capped at level {lv[0]}")
    blockers = [x for x in lv if (x - t1) * s > 0]
    if blockers and (blockers[0] - raw_t2) * s < 0:
        t2 = blockers[0]; note.append(f"T2 capped at level {blockers[0]}")
    if (t2 - t1) * s <= 0:
        t2 = raw_t2
    p = {"side": side, "trigger": r2(entry), "stop": r2(stop), "t1": r2(t1), "t2": r2(t2),
         "risk_per_share": r2(per), "rr_t1": r2(abs(t1 - entry) / per), "rr_t2": r2(abs(t2 - entry) / per),
         **size(capital, risk_pct, leverage, entry, per), "notes": note}
    if p["rr_t1"] < 1.5: p["notes"].append("R:R to T1 below 1.5 — weak, consider skipping")
    if side == "SHORT" and symbol not in FNO:
        p["notes"].append("WARNING: short outside F&O universe — circuit-lock risk")
    return p

def next_session_plans(m, capital, risk_pct, leverage, symbol):
    A, H, L = m["atr14"], m["high"], m["low"]
    levels = [*m["pivots"].values(), m["cpr"]["TC"], m["cpr"]["BC"], m["hi20"], m["lo20"], H, L]
    out = {}
    for side in ("LONG", "SHORT"):
        s = 1 if side == "LONG" else -1
        trig = (H if s > 0 else L) + s * 0.05 * A
        stop = trig - s * 0.35 * A
        p = build_plan(side, trig, stop, levels, capital, risk_pct, leverage, symbol)
        p["gap_rule"] = (f"VOID if open {'above' if s > 0 else 'below'} {r2(trig)} — re-plan from 15-min opening range "
                         f"(run `live`). Valid only if price crosses trigger after 09:30 on a 5m close.")
        out[side] = p
    return out

# ---------- intraday (5m) metrics ----------
def intraday(d5, prev_close, nifty5=None, pdh=None, pdl=None):
    d5 = d5.copy()
    d5.index = d5.index.tz_convert(IST)
    days = sorted({x.date() for x in d5.index})
    today = days[-1]
    t = d5[d5.index.date == today]
    n = now_ist()
    forming = market_open(n) and today == n.date() and len(t) and t.index[-1] + timedelta(minutes=5) > n
    if forming:
        t = t.iloc[:-1]
    if len(t) < 1:
        return {"error": "no completed 5m bars yet today"}
    tp = (t["High"] + t["Low"] + t["Close"]) / 3
    cv = t["Volume"].cumsum().replace(0, float("nan"))
    vwap = (tp * t["Volume"]).cumsum() / cv
    V = vwap.iloc[-1]
    sd = float(((tp - vwap) ** 2 * t["Volume"]).sum() / t["Volume"].sum()) ** 0.5 if t["Volume"].sum() else 0
    last = t["Close"].iloc[-1]
    O = t["Open"].iloc[0]
    a5 = atr(d5, 14).iloc[-1]
    or15, or30 = t.iloc[:3], t.iloc[:6]
    prior_days = [x for x in days[:-1]][-20:]
    k = len(t)
    base = [d5[d5.index.date == dd]["Volume"].iloc[:k].sum() for dd in prior_days]
    base = [b for b in base if b > 0]
    tod_rvol = t["Volume"].sum() / (sum(base) / len(base)) if base else None
    gap = (O / prev_close - 1) * 100
    gap_filled = (gap > 0 and t["Low"].min() <= prev_close) or (gap < 0 and t["High"].max() >= prev_close)
    above_frac = float((t["Close"] > vwap).mean())
    sw = t.iloc[-7:-1] if len(t) > 6 else t
    m = {
        "session_date": str(today), "last_bar": t.index[-1].strftime("%H:%M"),
        "bar_age_min": r2((n - t.index[-1]).total_seconds() / 60) if today == n.date() else None,
        "bars": k, "missing_bars_warn": (market_open(n) and today == n.date() and k < ((n.hour*60+n.minute) - 555)//5 * 0.95),
        "open": r2(O), "day_high": r2(t["High"].max()), "day_low": r2(t["Low"].min()), "last": r2(last),
        "pct_from_open": r2((last / O - 1) * 100), "pct_day": r2((last / prev_close - 1) * 100),
        "gap_pct": r2(gap), "gap_filled": bool(gap_filled),
        "vwap": r2(V), "vwap_upper": r2(V + sd), "vwap_lower": r2(V - sd), "pct_bars_above_vwap": r2(above_frac * 100),
        "or15_high": r2(or15["High"].max()), "or15_low": r2(or15["Low"].min()),
        "or30_high": r2(or30["High"].max()) if k >= 6 else None, "or30_low": r2(or30["Low"].min()) if k >= 6 else None,
        "atr5m": r2(a5), "tod_rvol": r2(tod_rvol),
        "swing_high": r2(sw["High"].max()), "swing_low": r2(sw["Low"].min()),
        "last_bar_high": r2(t["High"].iloc[-1]), "last_bar_low": r2(t["Low"].iloc[-1]),
    }
    if nifty5 is not None:
        nx = nifty5.copy(); nx.index = nx.index.tz_convert(IST)
        nt = nx[nx.index.date == today]
        if len(nt):
            nl = nt[nt.index <= t.index[-1]]["Close"]
            if len(nl):
                m["nifty_pct_from_open"] = r2((nl.iloc[-1] / nt["Open"].iloc[0] - 1) * 100)
                m["rs_vs_nifty_today"] = r2(m["pct_from_open"] - m["nifty_pct_from_open"])
    orh, orl = m["or30_high"] or m["or15_high"], m["or30_low"] or m["or15_low"]
    flags = []
    if last > orh: flags.append("ORB long (above opening range)")
    if last < orl: flags.append("ORB short (below opening range)")
    if len(t) >= 2:
        pc, pv = t["Close"].iloc[-2], vwap.iloc[-2]
        if pc < pv and last > V: flags.append("VWAP reclaim (bullish)")
        if pc > pv and last < V: flags.append("VWAP reject (bearish)")
    if above_frac > 0.7 and abs(t["Low"].iloc[-1] - V) <= 0.3 * a5 and last > V: flags.append("pullback to VWAP in uptrend")
    if above_frac < 0.3 and abs(t["High"].iloc[-1] - V) <= 0.3 * a5 and last < V: flags.append("pullback to VWAP in downtrend")
    if pdh and last > pdh: flags.append("above previous-day high")
    if pdl and last < pdl: flags.append("below previous-day low")
    if gap_filled and abs(gap) > 0.5: flags.append("gap filled")
    if (m.get("rs_vs_nifty_today") or 0) > 1: flags.append("strong vs Nifty")
    if (m.get("rs_vs_nifty_today") or 0) < -1: flags.append("weak vs Nifty")
    m["setups"] = flags
    sc = 0
    sc += 1 if last > V else -1
    sc += 1 if last > orh else (-1 if last < orl else 0)
    sc += 1 if (m.get("rs_vs_nifty_today") or 0) > 0.5 else (-1 if (m.get("rs_vs_nifty_today") or 0) < -0.5 else 0)
    sc += 1 if above_frac > 0.7 else (-1 if above_frac < 0.3 else 0)
    m["live_score"] = sc
    m["live_bias"] = "LONG" if sc >= 2 else ("SHORT" if sc <= -2 else "NEUTRAL")
    return m

def live_plan(im, dm, capital, risk_pct, leverage, symbol):
    a5 = im["atr5m"] or 0
    levels = [im["day_high"], im["day_low"], im["vwap_upper"], im["vwap_lower"], im["or30_high"], im["or30_low"],
              dm["high"], dm["low"], *dm["pivots"].values()]
    out = {}
    for side in ("LONG", "SHORT"):
        s = 1 if side == "LONG" else -1
        trig = (im["last_bar_high"] if s > 0 else im["last_bar_low"]) + s * 0.1 * a5
        anchor = min(im["swing_low"], im["vwap"]) if s > 0 else max(im["swing_high"], im["vwap"])
        stop = anchor - s * 0.1 * a5
        per = abs(trig - stop)
        per = min(max(per, a5), 3 * a5) if a5 else per
        stop = trig - s * per
        p = build_plan(side, trig, stop, levels, capital, risk_pct, leverage, symbol)
        p["condition"] = f"{side.lower()} only on a 5m close {'above' if s > 0 else 'below'} {r2(trig)}"
        out[side] = p
    return out

# ---------- commands ----------
def emit(obj):
    obj["clock"] = {"now_ist": now_ist().strftime("%Y-%m-%d %H:%M"), "window": session_window(),
                    "rule": WINDOW_RULES[session_window()], "next_session_guess": next_session(),
                    "note": "Weekday guess only; verify NSE holiday list. Prices 15-20 min delayed."}
    if DROPPED: obj["dropped_symbols"] = sorted(set(DROPPED))
    print(json.dumps(obj, indent=1, default=str))

def cmd_pulse(a):
    data = hist(list(PULSE.values()), period="1mo")
    rows = []
    for name, t in PULSE.items():
        d = data.get(t)
        if d is None:
            rows.append({"name": name, "ticker": t, "error": "no data"}); continue
        c = d["Close"]
        rows.append({"name": name, "date": str(d.index[-1].date()), "last": r2(c.iloc[-1]),
                     "chg1d_pct": r2((c.iloc[-1] / c.iloc[-2] - 1) * 100),
                     "chg5d_pct": r2((c.iloc[-1] / c.iloc[-6] - 1) * 100) if len(c) > 6 else None})
    emit({"cues": rows})

def cmd_screen(a):
    tick = [sym(s) for s in UNIVERSE]
    data = hist(tick + ["^NSEI"], period="6mo")
    nifty = data.get("^NSEI")
    rows = []
    for t in tick:
        d = data.get(t)
        if d is None or len(d) < 60: continue
        m = metrics(d, nifty)
        if m["turnover_cr_20d"] < a.min_turnover or not (1.2 <= m["atr_pct"] <= 6): continue
        sig = []
        if m["rvol"] and m["rvol"] >= 1.5: sig.append(f"RVOL {m['rvol']}x")
        if m["nr7"]: sig.append("NR7")
        if m["inside_day"]: sig.append("inside day")
        if m["close"] > m["hi20"]: sig.append("20d breakout")
        if m["close"] < m["lo20"]: sig.append("20d breakdown")
        if m["cpr"]["width_pct"] < 0.25: sig.append("narrow CPR")
        if abs(m["chg_pct"]) >= 3: sig.append(f"big move {m['chg_pct']}%")
        score = abs(m["trend_score"]) * 2 + len(sig) * 1.5 + min(m["rvol"] or 0, 4) + min(m["atr_pct"], 4) * 0.5
        rows.append({"symbol": t.replace(".NS", ""), "bias": m["bias"], "trend": m["trend_score"], "score": r2(score),
                     "close": m["close"], "chg%": m["chg_pct"], "atr%": m["atr_pct"], "rvol": m["rvol"],
                     "rs5": m.get("rs5_vs_nifty"), "rsi": m["rsi14"], "turnover_cr": m["turnover_cr_20d"], "signals": sig})
    rows.sort(key=lambda r: -r["score"])
    emit({"data_date": str(nifty.index[-1].date()) if nifty is not None else None, "scanned": len(tick),
          "passed_filters": len(rows),
          "long_candidates": [r for r in rows if r["bias"] == "LONG"][: a.top],
          "short_candidates": [r for r in rows if r["bias"] == "SHORT"][: a.top]})

def cmd_plan(a):
    tick = [sym(s) for s in a.symbols]
    data = hist(tick + ["^NSEI"], period="1y")
    out = []
    for t in tick:
        d = data.get(t)
        if d is None: out.append({"symbol": t, "error": "no data"}); continue
        m = metrics(d, data.get("^NSEI")); sy = t.replace(".NS", "")
        m["symbol"] = sy; m["in_fno_universe"] = sy in FNO
        m["plans"] = next_session_plans(m, a.capital, a.risk, a.leverage, sy)
        out.append(m)
    emit({"capital": a.capital, "risk_pct": a.risk, "risk_amount": a.capital * a.risk / 100,
          "leverage_cap": a.leverage, "stocks": out})

def prev_daily(dd, d5):
    """Daily bars strictly before the 5m session date (so 'previous day' is correct at any hour)."""
    sd = d5.index.tz_convert(IST)[-1].date()
    return dd[[x.date() < sd for x in dd.index]]

def _live_data(tick):
    daily = hist(tick + ["^NSEI"], period="6mo")
    d5 = hist(tick + ["^NSEI"], period="1mo", interval="5m")
    return daily, d5

def cmd_live(a):
    tick = [sym(s) for s in a.symbols]
    daily, d5 = _live_data(tick)
    out = []
    for t in tick:
        sy = t.replace(".NS", "")
        if t not in daily or t not in d5: out.append({"symbol": sy, "error": "no data"}); continue
        dd = prev_daily(daily[t], d5[t])
        dm = metrics(dd, daily.get("^NSEI"))
        im = intraday(d5[t], dm["close"], d5.get("^NSEI"), dm["high"], dm["low"])
        r = {"symbol": sy, "in_fno_universe": sy in FNO, "prev_day": {k: dm[k] for k in
             ("date", "high", "low", "close", "atr14", "atr_pct", "bias", "trend_score", "pivots", "cpr")}, "live": im}
        if "error" not in im:
            r["plans"] = live_plan(im, dm, a.capital, a.risk, a.leverage, sy)
        out.append(r)
    emit({"capital": a.capital, "risk_pct": a.risk, "stocks": out})

def cmd_scan(a):
    tick = [sym(s) for s in UNIVERSE]
    daily = hist(tick + ["^NSEI"], period="3mo")
    d5 = hist(tick + ["^NSEI"], period="5d", interval="5m")
    rows = []
    for t in tick:
        if t not in daily or t not in d5 or len(daily[t]) < 30: continue
        dd = prev_daily(daily[t], d5[t])
        dm = metrics(dd, daily.get("^NSEI"))
        if dm["turnover_cr_20d"] < a.min_turnover: continue
        try:
            im = intraday(d5[t], dm["close"], d5.get("^NSEI"), dm["high"], dm["low"])
        except Exception:
            continue
        if "error" in im or im["live_bias"] == "NEUTRAL": continue
        agree = (im["live_bias"] == dm["bias"])
        score = abs(im["live_score"]) * 2 + len(im["setups"]) + min(im["tod_rvol"] or 0, 4) + (2 if agree else 0)
        rows.append({"symbol": t.replace(".NS", ""), "live_bias": im["live_bias"], "daily_bias": dm["bias"],
                     "score": r2(score), "last": im["last"], "pct_day": im["pct_day"], "vs_vwap": r2((im["last"] / im["vwap"] - 1) * 100),
                     "rs_vs_nifty": im.get("rs_vs_nifty_today"), "tod_rvol": im["tod_rvol"], "setups": im["setups"],
                     "session_date": im["session_date"], "last_bar": im["last_bar"]})
    rows.sort(key=lambda r: -r["score"])
    emit({"scanned": len(tick), "candidates": rows[: a.top]})

def cmd_check(a):
    t = sym(a.symbol); sy = t.replace(".NS", "")
    daily, d5 = _live_data([t])
    dd = prev_daily(daily[t], d5[t])
    dm = metrics(dd, daily.get("^NSEI"))
    im = intraday(d5[t], dm["close"], d5.get("^NSEI"), dm["high"], dm["low"])
    s = 1 if a.side.upper().startswith("L") else -1
    px = a.price or im["last"]
    a5 = im["atr5m"]
    stop = a.stop or (a.entry - s * max(a5, a.entry * 0.0025))
    risk = abs(a.entry - stop)
    R = (px - a.entry) * s / risk if risk else 0
    pnl = (px - a.entry) * s * a.qty
    n = now_ist(); win = session_window(n)
    reasons, verdict, new_stop = [], "HOLD", None
    if (px - stop) * s <= 0:
        verdict = "EXIT"; reasons.append("price at/through stop")
    elif market_open(n) and n.time() >= dtime(15, 10):
        verdict = "EXIT"; reasons.append("after 15:10 — square off before broker auto-exit")
    elif (px - im["vwap"]) * s < 0 and R < 0:
        verdict = "EXIT"; reasons.append("wrong side of VWAP and in loss — thesis broken")
    elif R >= 2:
        trail = max(im["vwap"], im["swing_low"]) if s > 0 else min(im["vwap"], im["swing_high"])
        new_stop = r2(trail); verdict = "TIGHTEN"; reasons.append("≥2R — trail to VWAP/5m swing")
    elif R >= 1:
        new_stop = r2(a.entry); verdict = "TIGHTEN"; reasons.append("≥1R — move stop to breakeven")
    else:
        reasons.append("within plan; stop intact")
    if (a.trades_done or 0) >= 3: reasons.append("3 trades done today — no new trades after this")
    if a.day_pnl_r is not None and a.day_pnl_r <= -3: reasons.append("daily loss cap −3R hit — stop trading today")
    emit({"symbol": sy, "side": "LONG" if s > 0 else "SHORT", "entry": a.entry, "qty": a.qty, "stop_used": r2(stop),
          "price_used": r2(px), "price_source": "user" if a.price else "yahoo (delayed)",
          "R_now": r2(R), "pnl": r2(pnl), "verdict": verdict, "new_stop": new_stop, "reasons": reasons,
          "minutes_to_1515": max(0, (15 * 60 + 15) - (n.hour * 60 + n.minute)) if market_open(n) else None,
          "context": {k: im.get(k) for k in ("vwap", "day_high", "day_low", "or30_high", "or30_low", "swing_high",
                                             "swing_low", "rs_vs_nifty_today", "setups", "last_bar", "session_date")}})

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    sp = p.add_subparsers(dest="cmd", required=True)
    sp.add_parser("pulse")
    for name in ("screen", "scan"):
        s = sp.add_parser(name); s.add_argument("--top", type=int, default=10); s.add_argument("--min-turnover", type=float, default=100)
    for name in ("plan", "live"):
        pl = sp.add_parser(name); pl.add_argument("symbols", nargs="+")
        pl.add_argument("--capital", type=float, required=True); pl.add_argument("--risk", type=float, required=True)
        pl.add_argument("--leverage", type=float, default=1.0)
    c = sp.add_parser("check"); c.add_argument("symbol"); c.add_argument("--side", required=True)
    c.add_argument("--entry", type=float, required=True); c.add_argument("--qty", type=int, required=True)
    c.add_argument("--stop", type=float); c.add_argument("--price", type=float)
    c.add_argument("--trades-done", type=int); c.add_argument("--day-pnl-r", type=float)
    a = p.parse_args()
    {"pulse": cmd_pulse, "screen": cmd_screen, "plan": cmd_plan, "live": cmd_live, "scan": cmd_scan, "check": cmd_check}[a.cmd](a)
