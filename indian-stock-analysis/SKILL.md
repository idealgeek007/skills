---
name: indian-stock-analysis
description: Analyze NSE- and BSE-listed Indian equities and INR portfolios with India-specific benchmarks, valuation, momentum, liquidity, earnings timing, and risk context. Use for Indian stock research, NSE/BSE ticker comparisons, or Indian portfolio tracking. Do not use for trade execution, derivatives strategies, tax advice, or non-Indian listings.
---

# Indian Stock Analysis

Use the bundled scripts for reproducible market-data calculations, then explain the result in context. Treat every BUY/HOLD/SELL label as a research signal, not a personalized recommendation.

## Analyze equities

Pass only ticker symbols as positional arguments. Bare symbols default to NSE; use `--exchange BSE` or a `.BO` suffix for BSE. Preserve explicit Yahoo Finance suffixes.

```bash
uv run {baseDir}/scripts/analyze_indian_stock.py RELIANCE
uv run {baseDir}/scripts/analyze_indian_stock.py TCS INFY HDFCBANK
uv run {baseDir}/scripts/analyze_indian_stock.py 500325 --exchange BSE
uv run {baseDir}/scripts/analyze_indian_stock.py RELIANCE.NS --output json
```

Do not pass company names, headings, or prose as ticker arguments. For example, use `RELIANCE`, not `Reliance Industries`.

The analyzer scores eight available dimensions and renormalizes their weights when data is missing: fundamentals, growth quality, earnings surprise, analyst consensus, Indian market context, sector-relative performance, momentum, and liquidity/risk. It uses NIFTY 50, SENSEX, India VIX, USD/INR, and Indian sector indices where Yahoo Finance provides data.

## Manage an INR portfolio

```bash
uv run {baseDir}/scripts/portfolio.py create "Core India"
uv run {baseDir}/scripts/portfolio.py add RELIANCE --quantity 20 --cost 1425
uv run {baseDir}/scripts/portfolio.py add 500325 --exchange BSE --quantity 10 --cost 1400 --portfolio "Core India"
uv run {baseDir}/scripts/portfolio.py show --portfolio "Core India"
uv run {baseDir}/scripts/analyze_indian_stock.py --portfolio "Core India" --period monthly
```

Portfolio cost basis is per share in INR. State is stored under `$INDIAN_STOCK_ANALYSIS_STATE_DIR` when set, otherwise `$XDG_STATE_HOME/indian-stock-analysis` or `~/.local/state/indian-stock-analysis`.

## Interpret and verify

- Lead with the signal, confidence, price timestamp, and the strongest evidence.
- Distinguish unavailable data from neutral data. Low confidence means the model had weak or conflicting evidence.
- For a consequential decision, verify current exchange filings, corporate actions, results, shareholding, and material news from NSE/BSE/SEBI or the issuer. The script does not scrape these sources.
- Never invent promoter holdings, FII/DII flows, pledges, governance events, order-book data, or analyst coverage when unavailable.
- Flag that Yahoo Finance values may be delayed or incomplete for Indian listings, especially BSE securities and earnings calendars.
- Do not calculate Indian taxes or recommend F&O/leverage. If the user asks about derivatives, explain that this skill covers cash-equity research only.
- Always include: “Informational research only—not investment advice. Verify exchange filings and consult a SEBI-registered investment adviser for personalized advice.”

For ticker rules, benchmark mappings, and known data gaps, read [references/market-conventions.md](references/market-conventions.md).

## Errors

If a bare NSE ticker fails, do not silently switch exchanges. Ask for the exact NSE/BSE symbol or retry only when the user supplied the intended exchange. When data components are missing, report which ones were unavailable instead of filling them from memory.
