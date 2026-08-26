#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = [
#   "yfinance>=0.2.54",
#   "pandas>=2.0.0",
# ]
# ///
"""India-focused NSE/BSE equity research using Yahoo Finance data."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any, Literal

import pandas as pd
import yfinance as yf

Exchange = Literal["NSE", "BSE"]
Recommendation = Literal["BUY", "HOLD", "SELL"]

DISCLAIMER = (
    "Informational research only—not investment advice. Verify exchange filings and "
    "consult a SEBI-registered investment adviser for personalized advice."
)

WEIGHTS = {
    "fundamentals": 0.25,
    "growth_quality": 0.15,
    "earnings_surprise": 0.10,
    "analyst_consensus": 0.10,
    "india_market": 0.10,
    "sector_relative": 0.10,
    "momentum": 0.15,
    "liquidity_risk": 0.05,
}

SECTOR_PROXIES = {
    "Financial Services": "^NSEBANK",
    "Financials": "^NSEBANK",
    "Technology": "^CNXIT",
    "Healthcare": "^CNXPHARMA",
    "Consumer Cyclical": "^CNXAUTO",
    "Consumer Defensive": "^CNXFMCG",
    "Basic Materials": "^CNXMETAL",
    "Real Estate": "^CNXREALTY",
    "Energy": "^CNXENERGY",
    "Utilities": "^CNXENERGY",
    "Industrials": "^CNXINFRA",
    "Communication Services": "^CNXMEDIA",
}


@dataclass
class StockData:
    ticker: str
    ticker_obj: Any
    info: dict[str, Any]
    history: pd.DataFrame
    earnings_dates: pd.DataFrame | None


@dataclass
class Component:
    score: float
    summary: str
    metrics: dict[str, Any]


@dataclass
class Signal:
    ticker: str
    company_name: str
    exchange: str
    currency: str
    current_price: float
    recommendation: Recommendation
    confidence: float
    final_score: float
    data_coverage: float
    supporting_points: list[str]
    caveats: list[str]
    unavailable_components: list[str]
    components: dict[str, dict[str, Any]]
    generated_at: str


def finite_number(value: Any) -> float | None:
    """Return a finite float or None."""
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def normalize_ticker(symbol: str, exchange: Exchange = "NSE") -> str:
    """Normalize a user-provided Yahoo Finance ticker for an Indian exchange."""
    ticker = symbol.strip().upper()
    if not ticker or any(char.isspace() for char in ticker):
        raise ValueError(f"Ticker must be one symbol, got {symbol!r}")
    if ticker.startswith("^") or ticker.endswith((".NS", ".BO")):
        return ticker
    if re.search(r"\.[A-Z]{1,4}$", ticker):
        return ticker
    return f"{ticker}.{'NS' if exchange == 'NSE' else 'BO'}"


def exchange_name(ticker: str, info: dict[str, Any]) -> str:
    if ticker.endswith(".NS"):
        return "NSE"
    if ticker.endswith(".BO"):
        return "BSE"
    return str(info.get("exchange") or "Unknown")


def fetch_stock_data(ticker: str, verbose: bool = False) -> StockData | None:
    """Fetch quote, history, and earnings data with bounded retries."""
    for attempt in range(3):
        try:
            if verbose:
                print(f"Fetching {ticker} (attempt {attempt + 1}/3)", file=sys.stderr)
            stock = yf.Ticker(ticker)
            history = stock.history(period="1y", auto_adjust=False)
            if history is None or history.empty or "Close" not in history:
                return None
            info = stock.info or {}
            price = finite_number(
                info.get("regularMarketPrice") or info.get("currentPrice")
            )
            if price is None:
                price = finite_number(history["Close"].dropna().iloc[-1])
                if price is not None:
                    info["regularMarketPrice"] = price
            if price is None:
                return None
            try:
                earnings_dates = stock.earnings_dates
            except Exception:
                earnings_dates = None
            return StockData(ticker, stock, info, history, earnings_dates)
        except Exception as exc:
            if verbose:
                print(f"Fetch failed: {exc}", file=sys.stderr)
            if attempt < 2:
                time.sleep(2**attempt)
    return None


def average_score(items: list[float]) -> float:
    return max(-1.0, min(1.0, sum(items) / len(items)))


def analyze_fundamentals(data: StockData) -> Component | None:
    info = data.info
    scores: list[float] = []
    notes: list[str] = []
    metrics: dict[str, Any] = {}

    pe = finite_number(info.get("trailingPE") or info.get("forwardPE"))
    if pe is not None and pe > 0:
        metrics["pe_ratio"] = round(pe, 2)
        if pe < 15:
            scores.append(0.65)
            notes.append(f"P/E {pe:.1f}x is low on a broad-market heuristic")
        elif pe <= 25:
            scores.append(0.25)
            notes.append(f"P/E {pe:.1f}x is moderate")
        elif pe <= 40:
            scores.append(-0.15)
        else:
            scores.append(-0.55)
            notes.append(f"P/E {pe:.1f}x is elevated")

    pb = finite_number(info.get("priceToBook"))
    if pb is not None and pb > 0:
        metrics["price_to_book"] = round(pb, 2)
        scores.append(0.3 if pb < 2 else (-0.35 if pb > 8 else 0.0))

    roe = finite_number(info.get("returnOnEquity"))
    if roe is not None:
        metrics["return_on_equity_pct"] = round(roe * 100, 2)
        if roe >= 0.18:
            scores.append(0.65)
            notes.append(f"ROE {roe * 100:.1f}%")
        elif roe < 0.08:
            scores.append(-0.45)

    margin = finite_number(info.get("profitMargins"))
    if margin is not None:
        metrics["profit_margin_pct"] = round(margin * 100, 2)
        scores.append(0.45 if margin >= 0.15 else (-0.45 if margin < 0.03 else 0.0))

    sector = str(info.get("sector") or "")
    debt_equity = finite_number(info.get("debtToEquity"))
    if debt_equity is not None and sector not in {"Financial Services", "Financials"}:
        ratio = debt_equity / 100
        metrics["debt_to_equity"] = round(ratio, 2)
        if ratio < 0.5:
            scores.append(0.35)
        elif ratio > 2:
            scores.append(-0.65)
            notes.append(f"Debt/equity {ratio:.1f}x is high")

    if not scores:
        return None
    return Component(
        average_score(scores),
        "; ".join(notes) or "Mixed valuation and quality metrics",
        metrics,
    )


def analyze_growth_quality(data: StockData) -> Component | None:
    info = data.info
    scores: list[float] = []
    notes: list[str] = []
    metrics: dict[str, Any] = {}

    for key, label in (
        ("revenueGrowth", "Revenue growth"),
        ("earningsGrowth", "Earnings growth"),
        ("earningsQuarterlyGrowth", "Quarterly earnings growth"),
    ):
        value = finite_number(info.get(key))
        if value is None:
            continue
        metrics[f"{key}_pct"] = round(value * 100, 2)
        if value >= 0.20:
            scores.append(0.7)
        elif value >= 0.08:
            scores.append(0.3)
        elif value >= 0:
            scores.append(0.0)
        elif value > -0.10:
            scores.append(-0.3)
        else:
            scores.append(-0.7)
        notes.append(f"{label} {value * 100:+.1f}%")

    free_cashflow = finite_number(info.get("freeCashflow"))
    operating_cashflow = finite_number(info.get("operatingCashflow"))
    if free_cashflow is not None:
        metrics["free_cash_flow_inr"] = round(free_cashflow, 2)
        scores.append(0.2 if free_cashflow > 0 else -0.45)
    if operating_cashflow is not None:
        metrics["operating_cash_flow_inr"] = round(operating_cashflow, 2)

    if not scores:
        return None
    return Component(
        average_score(scores), "; ".join(notes) or "Cash-flow data available", metrics
    )


def analyze_earnings_surprise(data: StockData) -> Component | None:
    dates = data.earnings_dates
    if dates is None or dates.empty:
        return None
    try:
        recent = dates.sort_index(ascending=False).head(12)
        for _, row in recent.iterrows():
            actual = finite_number(row.get("Reported EPS"))
            estimate = finite_number(row.get("EPS Estimate"))
            if actual is None or estimate in (None, 0):
                continue
            surprise = (actual - estimate) / abs(estimate) * 100
            score = max(-1.0, min(1.0, surprise / 15))
            verb = "beat" if surprise >= 0 else "missed"
            return Component(
                score,
                f"Latest reported EPS {verb} estimate by {abs(surprise):.1f}%",
                {
                    "reported_eps": round(actual, 4),
                    "estimated_eps": round(estimate, 4),
                    "surprise_pct": round(surprise, 2),
                },
            )
    except Exception:
        return None
    return None


def analyze_analysts(data: StockData) -> Component | None:
    info = data.info
    current = finite_number(info.get("regularMarketPrice") or info.get("currentPrice"))
    target = finite_number(info.get("targetMeanPrice"))
    recommendation = str(info.get("recommendationKey") or "").lower()
    analysts = finite_number(info.get("numberOfAnalystOpinions"))
    if current is None or target is None or target <= 0:
        return None
    upside = (target - current) / current * 100
    rec_scores = {
        "strong_buy": 0.8,
        "buy": 0.55,
        "hold": 0.0,
        "underperform": -0.45,
        "sell": -0.7,
        "strong_sell": -0.9,
    }
    score = rec_scores.get(recommendation, 0.0) + max(-0.35, min(0.35, upside / 60))
    score = max(-1.0, min(1.0, score))
    count = int(analysts) if analysts is not None else None
    summary = f"Analyst target implies {upside:+.1f}%"
    if recommendation:
        summary += f"; consensus {recommendation.replace('_', ' ')}"
    if count:
        summary += f" ({count} analysts)"
    return Component(
        score,
        summary,
        {
            "target_mean_price_inr": round(target, 2),
            "upside_pct": round(upside, 2),
            "recommendation": recommendation or None,
            "analyst_count": count,
        },
    )


def close_return(history: pd.DataFrame, sessions: int) -> float | None:
    try:
        close = history["Close"].dropna()
        if len(close) < 2:
            return None
        start = finite_number(close.iloc[-min(sessions + 1, len(close))])
        end = finite_number(close.iloc[-1])
        if start in (None, 0) or end is None:
            return None
        return (end - start) / start * 100
    except Exception:
        return None


def ticker_history(ticker: str, period: str = "3mo") -> pd.DataFrame | None:
    try:
        history = yf.Ticker(ticker).history(period=period, auto_adjust=False)
        return history if history is not None and not history.empty else None
    except Exception:
        return None


def analyze_india_market(verbose: bool = False) -> Component | None:
    symbols = {
        "nifty": "^NSEI",
        "sensex": "^BSESN",
        "india_vix": "^INDIAVIX",
        "usd_inr": "INR=X",
    }
    histories: dict[str, pd.DataFrame] = {}
    for name, ticker in symbols.items():
        history = ticker_history(ticker, "1mo")
        if history is not None:
            histories[name] = history
        elif verbose:
            print(f"Market indicator unavailable: {ticker}", file=sys.stderr)

    scores: list[float] = []
    notes: list[str] = []
    metrics: dict[str, Any] = {}

    for name in ("nifty", "sensex"):
        history = histories.get(name)
        if history is None:
            continue
        change = close_return(history, 10)
        if change is None:
            continue
        metrics[f"{name}_10d_pct"] = round(change, 2)
        scores.append(max(-0.8, min(0.8, change / 6)))
        notes.append(f"{name.title()} {change:+.1f}% over 10 sessions")

    vix_history = histories.get("india_vix")
    if vix_history is not None:
        vix_close = vix_history["Close"].dropna()
        vix = finite_number(vix_close.iloc[-1]) if not vix_close.empty else None
        if vix is not None:
            metrics["india_vix"] = round(vix, 2)
            if vix < 13:
                scores.append(0.2)
                status = "calm"
            elif vix < 20:
                scores.append(0.0)
                status = "normal"
            elif vix < 30:
                scores.append(-0.45)
                status = "elevated"
            else:
                scores.append(-0.8)
                status = "stressed"
            notes.append(f"India VIX {vix:.1f} ({status})")

    fx_history = histories.get("usd_inr")
    if fx_history is not None:
        fx_change = close_return(fx_history, 10)
        if fx_change is not None:
            metrics["usd_inr_10d_pct"] = round(fx_change, 2)
            if fx_change > 1.5:
                scores.append(-0.35)
                notes.append(f"INR weakened {fx_change:.1f}% vs USD")
            elif fx_change < -1.5:
                scores.append(0.2)

    if not scores:
        return None
    return Component(average_score(scores), "; ".join(notes), metrics)


def analyze_sector_relative(data: StockData, verbose: bool = False) -> Component | None:
    sector = str(data.info.get("sector") or "")
    proxy = SECTOR_PROXIES.get(sector)
    if not proxy:
        return None
    proxy_history = ticker_history(proxy, "3mo")
    stock_return = close_return(data.history, 22)
    proxy_return = (
        close_return(proxy_history, 22) if proxy_history is not None else None
    )
    if stock_return is None or proxy_return is None:
        if verbose:
            print(f"Sector proxy unavailable: {proxy}", file=sys.stderr)
        return None
    excess = stock_return - proxy_return
    score = max(-1.0, min(1.0, excess / 15))
    return Component(
        score,
        (
            f"{stock_return:+.1f}% over 1 month vs {sector} proxy "
            f"{proxy_return:+.1f}% ({excess:+.1f} pp)"
        ),
        {
            "sector": sector,
            "proxy_ticker": proxy,
            "stock_1m_pct": round(stock_return, 2),
            "proxy_1m_pct": round(proxy_return, 2),
            "excess_return_pp": round(excess, 2),
        },
    )


def calculate_rsi(close: pd.Series, period: int = 14) -> float | None:
    try:
        prices = close.dropna()
        if len(prices) <= period:
            return None
        delta = prices.diff()
        gain = delta.clip(lower=0).ewm(alpha=1 / period, adjust=False).mean()
        loss = (-delta.clip(upper=0)).ewm(alpha=1 / period, adjust=False).mean()
        denominator = loss.iloc[-1]
        if denominator == 0:
            return 100.0
        rs = gain.iloc[-1] / denominator
        return float(100 - 100 / (1 + rs))
    except Exception:
        return None


def analyze_momentum(data: StockData) -> Component | None:
    history = data.history
    close = history["Close"].dropna()
    if len(close) < 20:
        return None
    scores: list[float] = []
    notes: list[str] = []
    metrics: dict[str, Any] = {}

    rsi = calculate_rsi(close)
    if rsi is not None:
        metrics["rsi_14"] = round(rsi, 2)
        if rsi > 75:
            scores.append(-0.55)
            notes.append(f"RSI {rsi:.0f} is overbought")
        elif rsi > 60:
            scores.append(0.25)
        elif rsi < 25:
            scores.append(0.35)
            notes.append(f"RSI {rsi:.0f} is deeply oversold")
        elif rsi < 40:
            scores.append(-0.15)
        else:
            scores.append(0.0)

    for sessions, key in ((22, "return_1m_pct"), (63, "return_3m_pct")):
        change = close_return(history, sessions)
        if change is not None:
            metrics[key] = round(change, 2)
            scores.append(max(-0.7, min(0.7, change / (12 if sessions == 22 else 25))))

    high = finite_number(data.info.get("fiftyTwoWeekHigh")) or finite_number(
        close.max()
    )
    low = finite_number(data.info.get("fiftyTwoWeekLow")) or finite_number(close.min())
    current = finite_number(close.iloc[-1])
    if high and low and current is not None and high > low:
        position = (current - low) / (high - low) * 100
        metrics["position_in_52w_range_pct"] = round(position, 2)
        if position >= 95 and rsi is not None and rsi > 70:
            scores.append(-0.4)
            notes.append("Price and RSI are stretched near the 52-week high")
        elif position <= 10:
            notes.append("Price is near the 52-week low; trend risk remains")

    if not scores:
        return None
    return Component(
        average_score(scores), "; ".join(notes) or "Momentum is mixed", metrics
    )


def analyze_liquidity_risk(data: StockData) -> Component | None:
    info = data.info
    current = finite_number(info.get("regularMarketPrice") or info.get("currentPrice"))
    avg_volume = finite_number(
        info.get("averageDailyVolume10Day") or info.get("averageVolume")
    )
    market_cap = finite_number(info.get("marketCap"))
    scores: list[float] = []
    notes: list[str] = []
    metrics: dict[str, Any] = {}

    if current is not None and avg_volume is not None:
        traded_value = current * avg_volume
        metrics["avg_daily_traded_value_inr"] = round(traded_value, 2)
        if traded_value >= 1_000_000_000:
            scores.append(0.6)
            notes.append("High average traded value")
        elif traded_value >= 100_000_000:
            scores.append(0.25)
        elif traded_value < 10_000_000:
            scores.append(-0.8)
            notes.append("Low average traded value raises liquidity/slippage risk")
        else:
            scores.append(-0.2)

    if market_cap is not None:
        metrics["market_cap_inr"] = round(market_cap, 2)
        if market_cap >= 1_000_000_000_000:
            scores.append(0.45)
        elif market_cap < 50_000_000_000:
            scores.append(-0.45)
            notes.append("Smaller market capitalization increases volatility risk")

    if not scores:
        return None
    return Component(
        average_score(scores), "; ".join(notes) or "Liquidity is adequate", metrics
    )


def earnings_timing_caveats(data: StockData) -> list[str]:
    dates = data.earnings_dates
    if dates is None or dates.empty:
        return []
    today = pd.Timestamp.now(tz=None).normalize()
    parsed: list[pd.Timestamp] = []
    for value in dates.index:
        try:
            stamp = pd.Timestamp(value)
            if stamp.tzinfo is not None:
                stamp = stamp.tz_localize(None)
            parsed.append(stamp.normalize())
        except Exception:
            continue
    future = sorted(stamp for stamp in parsed if stamp >= today)
    if not future:
        return []
    days = (future[0] - today).days
    if days <= 14:
        return [
            f"Yahoo calendar shows results/earnings in {days} days; "
            "verify the date with exchange filings"
        ]
    return []


def synthesize(data: StockData, components: dict[str, Component | None]) -> Signal:
    available = {name: value for name, value in components.items() if value is not None}
    unavailable = [name for name, value in components.items() if value is None]
    total_weight = sum(WEIGHTS[name] for name in available)
    if total_weight:
        final_score = (
            sum(value.score * WEIGHTS[name] for name, value in available.items())
            / total_weight
        )
    else:
        final_score = 0.0
    coverage = total_weight / sum(WEIGHTS.values())

    if len(available) < 2:
        recommendation: Recommendation = "HOLD"
        final_score = 0.0
    elif final_score > 0.28:
        recommendation = "BUY"
    elif final_score < -0.28:
        recommendation = "SELL"
    else:
        recommendation = "HOLD"

    confidence = min(0.95, (0.25 + 0.75 * abs(final_score)) * coverage)
    caveats = earnings_timing_caveats(data)
    momentum = available.get("momentum")
    if momentum and momentum.metrics.get("rsi_14", 0) > 75 and recommendation == "BUY":
        recommendation = "HOLD"
        confidence *= 0.75
        caveats.append("BUY signal moderated because RSI is overbought")
    liquidity = available.get("liquidity_risk")
    if liquidity and liquidity.score <= -0.5:
        caveats.append(
            "Thin liquidity can materially increase slippage and price-impact risk"
        )
    if coverage < 0.6:
        caveats.append("Low data coverage; do not rely on the composite signal")
    caveats.extend(
        [
            "Yahoo Finance data may be delayed or incomplete for Indian listings",
            (
                "Verify results, corporate actions, shareholding, pledges, "
                "material announcements with NSE/BSE/issuer filings"
            ),
        ]
    )

    ranked = sorted(
        available.items(), key=lambda item: abs(item[1].score), reverse=True
    )
    supporting = [
        f"{name.replace('_', ' ').title()}: {component.summary}"
        for name, component in ranked[:5]
    ]
    info = data.info
    current = finite_number(info.get("regularMarketPrice") or info.get("currentPrice"))
    assert current is not None
    return Signal(
        ticker=data.ticker,
        company_name=str(info.get("longName") or info.get("shortName") or data.ticker),
        exchange=exchange_name(data.ticker, info),
        currency=str(info.get("currency") or "INR"),
        current_price=round(current, 2),
        recommendation=recommendation,
        confidence=round(confidence, 4),
        final_score=round(final_score, 4),
        data_coverage=round(coverage, 4),
        supporting_points=supporting,
        caveats=list(dict.fromkeys(caveats))[:6],
        unavailable_components=unavailable,
        components={name: asdict(value) for name, value in available.items()},
        generated_at=datetime.now(timezone.utc).isoformat(),
    )


def analyze_ticker(ticker: str, verbose: bool = False) -> Signal | None:
    data = fetch_stock_data(ticker, verbose)
    if data is None:
        return None
    if (
        data.ticker.endswith((".NS", ".BO"))
        and str(data.info.get("currency") or "INR") != "INR"
    ):
        if verbose:
            print(f"Warning: {ticker} did not report INR currency", file=sys.stderr)

    components: dict[str, Component | None] = {
        "fundamentals": analyze_fundamentals(data),
        "growth_quality": analyze_growth_quality(data),
        "earnings_surprise": analyze_earnings_surprise(data),
        "analyst_consensus": analyze_analysts(data),
        "india_market": analyze_india_market(verbose),
        "sector_relative": analyze_sector_relative(data, verbose),
        "momentum": analyze_momentum(data),
        "liquidity_risk": analyze_liquidity_risk(data),
    }
    return synthesize(data, components)


def format_inr(value: float) -> str:
    sign = "-" if value < 0 else ""
    absolute = abs(value)
    whole, decimal = f"{absolute:.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups: list[str] = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups + [tail])
    return f"{sign}₹{whole}.{decimal}"


def format_text(signal: Signal) -> str:
    price = (
        format_inr(signal.current_price)
        if signal.currency == "INR"
        else f"{signal.current_price:.2f} {signal.currency}"
    )
    lines = [
        "=" * 78,
        f"INDIAN EQUITY RESEARCH: {signal.ticker} — {signal.company_name}",
        "=" * 78,
        (
            f"Signal: {signal.recommendation} | "
            f"Confidence: {signal.confidence * 100:.0f}% | "
            f"Coverage: {signal.data_coverage * 100:.0f}%"
        ),
        f"Price: {price} | Exchange: {signal.exchange}",
        f"Generated: {signal.generated_at}",
        "",
        "Evidence:",
    ]
    lines.extend(f"- {point}" for point in signal.supporting_points)
    if signal.unavailable_components:
        lines.extend(["", "Unavailable: " + ", ".join(signal.unavailable_components)])
    lines.extend(["", "Caveats:"])
    lines.extend(f"- {caveat}" for caveat in signal.caveats)
    lines.extend(["", DISCLAIMER, "=" * 78])
    return "\n".join(lines)


def period_days(period: str) -> int:
    return {"daily": 1, "weekly": 5, "monthly": 22, "quarterly": 63, "yearly": 252}[
        period
    ]


def portfolio_summary(
    signals: list[Signal],
    assets: list[tuple[str, float, float]],
    period: str | None,
) -> dict[str, Any]:
    signal_map = {signal.ticker: signal for signal in signals}
    total_cost = sum(quantity * cost for _, quantity, cost in assets)
    total_value = sum(
        quantity * signal_map[ticker].current_price
        for ticker, quantity, _ in assets
        if ticker in signal_map
    )
    holdings = []
    for ticker, quantity, cost in assets:
        signal = signal_map.get(ticker)
        if signal is None:
            continue
        value = quantity * signal.current_price
        holdings.append(
            {"ticker": ticker, "value_inr": round(value, 2), "weight_pct": 0.0}
        )
    for holding in holdings:
        holding["weight_pct"] = (
            round(holding["value_inr"] / total_value * 100, 2) if total_value else 0.0
        )

    result: dict[str, Any] = {
        "total_cost_inr": round(total_cost, 2),
        "current_value_inr": round(total_value, 2),
        "pnl_inr": round(total_value - total_cost, 2),
        "pnl_pct": round((total_value - total_cost) / total_cost * 100, 2)
        if total_cost
        else 0.0,
        "holdings": holdings,
        "concentration_warnings": [
            f"{item['ticker']}: {item['weight_pct']:.1f}%"
            for item in holdings
            if item["weight_pct"] > 30
        ],
    }
    if period:
        start_value = 0.0
        end_value = 0.0
        sessions = period_days(period)
        for ticker, quantity, _ in assets:
            history = ticker_history(ticker, "2y" if period == "yearly" else "1y")
            if history is None:
                continue
            close = history["Close"].dropna()
            if len(close) < 2:
                continue
            start = finite_number(close.iloc[-min(sessions + 1, len(close))])
            end = finite_number(close.iloc[-1])
            if start is not None and end is not None:
                start_value += quantity * start
                end_value += quantity * end
        result[f"{period}_return_pct"] = (
            round((end_value - start_value) / start_value * 100, 2)
            if start_value
            else None
        )
    return result


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Analyze NSE/BSE equities in Indian-market context"
    )
    parser.add_argument(
        "tickers", nargs="*", help="Ticker symbols only; bare symbols default to NSE"
    )
    parser.add_argument(
        "--exchange",
        choices=["NSE", "BSE"],
        default="NSE",
        help="Exchange for bare symbols",
    )
    parser.add_argument("--output", choices=["text", "json"], default="text")
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument(
        "--portfolio", "-p", help="Analyze every holding in a saved portfolio"
    )
    parser.add_argument(
        "--period", choices=["daily", "weekly", "monthly", "quarterly", "yearly"]
    )
    args = parser.parse_args()

    assets: list[tuple[str, float, float]] = []
    portfolio_name: str | None = None
    if args.portfolio:
        try:
            from portfolio import PortfolioStore

            portfolio = PortfolioStore().get_portfolio(args.portfolio)
            if portfolio is None:
                print(f"Error: portfolio {args.portfolio!r} not found", file=sys.stderr)
                return 1
            portfolio_name = portfolio.name
            assets = [
                (asset.ticker, asset.quantity, asset.cost_basis)
                for asset in portfolio.assets
            ]
            args.tickers = [asset.ticker for asset in portfolio.assets]
        except Exception as exc:
            print(f"Error loading portfolio: {exc}", file=sys.stderr)
            return 1

    if not args.tickers:
        parser.print_help()
        return 1

    normalized: list[str] = []
    try:
        normalized = [
            normalize_ticker(ticker, args.exchange) for ticker in args.tickers
        ]
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    signals: list[Signal] = []
    failures: list[str] = []
    for ticker in normalized:
        signal = analyze_ticker(ticker, args.verbose)
        if signal is None:
            failures.append(ticker)
        else:
            signals.append(signal)

    if failures:
        print(
            f"Error: no usable data for {', '.join(failures)}; "
            "verify the exact NSE/BSE symbol",
            file=sys.stderr,
        )
    if not signals:
        return 2

    if args.output == "json":
        payload: Any = (
            asdict(signals[0])
            if len(signals) == 1 and not assets
            else [asdict(signal) for signal in signals]
        )
        if assets:
            payload = {
                "portfolio": portfolio_name,
                "assets": [asdict(signal) for signal in signals],
                "summary": portfolio_summary(signals, assets, args.period),
                "disclaimer": DISCLAIMER,
            }
        elif isinstance(payload, dict):
            payload["disclaimer"] = DISCLAIMER
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        for index, signal in enumerate(signals):
            if index:
                print()
            print(format_text(signal))
        if assets:
            summary = portfolio_summary(signals, assets, args.period)
            print("\n" + "=" * 78)
            print(f"PORTFOLIO SUMMARY: {portfolio_name}")
            print(f"Cost: {format_inr(summary['total_cost_inr'])}")
            print(f"Value: {format_inr(summary['current_value_inr'])}")
            print(f"P&L: {format_inr(summary['pnl_inr'])} ({summary['pnl_pct']:+.1f}%)")
            if summary["concentration_warnings"]:
                print(
                    "Concentration >30%: "
                    + ", ".join(summary["concentration_warnings"])
                )
            print(DISCLAIMER)

    return 2 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
