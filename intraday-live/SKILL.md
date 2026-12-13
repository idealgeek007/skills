---
name: intraday-live
description: >
  Live NSE intraday analysis at any time of day: what to trade right now (VWAP, opening range,
  relative strength vs Nifty, setups), a deep read of a named stock mid-session with entry/stop/
  targets/size, or a HOLD / TIGHTEN / EXIT verdict on an open position. Use when the user asks
  during or around market hours — "what to trade now", "check my <stock> trade", "should I exit",
  "analyse <stock> now". For next-session planning use intraday-picks.
metadata: {"requires":{"bins":["uv"]}}
---

# Intraday live: any time of day

Every number comes from the script. Every news item comes from a fresh WebSearch.
Prices are Yahoo, 15–20 min delayed: stamp `last_bar` time on every answer, and ask for the
user's live price before any exit/entry verdict. This is analysis, not financial advice.

Script: `uv run <this-skill-dir>/scripts/intraday.py <cmd>` (prints JSON; `--help` for flags).
Capital/risk: user's numbers, else `~/.config/intraday-trading/settings.json`, else ask once.

## 1. Read the clock first
Run any command; read `clock.window` and obey its `rule`:

| Window (IST) | Allowed |
|---|---|
| Before 09:15 | No entries. Gap read against the morning plan. |
| 09:15–09:30 | Observe only. Opening range forming. |
| 09:30–11:30 | Best window. Full setups. |
| 11:30–13:00 | Midday chop. A-grade only, half size. |
| 13:00–14:30 | Setups allowed; trend continuation preferred. |
| 14:30–15:15 | No fresh entries. Manage and exit. |
| After 15:15 / closed | Review the session; hand off to intraday-picks for the next one. |

## 2. Pick the branch

### A. "What to trade now" → `scan --top 10`
1. Keep names whose `live_bias` matches `daily_bias` and the Nifty direction.
2. Run `live <up to 5 symbols> --capital C --risk R`.
3. Quick news check per pick: last 24h direct + sector headlines only (one search each).
4. Report up to 5, each with its `condition` ("long only on a 5m close above X"). Done when
   each pick has setup, condition, stop, T1, T2, qty, and one news line.

### B. "Analyse <stock> now" → `live <SYM>`
1. Read VWAP position, opening range, gap/fill, RS vs Nifty, `setups`, time-of-day RVOL.
2. Full 6-layer news sweep from [`references/news-playbook.md`](references/news-playbook.md),
   weighted to the last 24h.
3. Report with the template below. Done when every template row is filled.

### C. "Check my position" → `check <SYM> --side L|S --entry E --qty Q [--stop S] [--price P]`
1. Ask for entry, qty, stop and live price if missing. Pass `--trades-done` / `--day-pnl-r` if known.
2. One headline search for fresh news against the position.
3. Lead with the verdict: **HOLD**, **TIGHTEN to ₹X**, or **EXIT**, then R now, P&L, reasons.
   Guardrails: 3 trades/day max; stop for the day at −3R; exit everything by 15:15.

## Output template (branches A and B)

```
**<SYMBOL> · <window> · last bar <HH:MM> (<age> min old)** — Verdict in one line

| Live | Value | Read |
| Price / % day | VWAP (±1σ) | Opening range 30m | Gap & fill | RS vs Nifty | Time-of-day RVOL | Setups |

| Plan | 🟢 LONG | 🔴 SHORT |
| Condition | Stop | T1 (R:R) | T2 (R:R) | Qty | Max loss | Notes (hurdles) |

| News (last 24h) | Impact | Strength | Why |

Next check: <time or price level that changes the call>
```

## Setup meanings (script flags)
- **ORB long/short**: price outside the 30-min opening range.
- **VWAP reclaim/reject**: crossed VWAP on the last bar.
- **Pullback to VWAP in trend**: >70% of bars on one side of VWAP; last bar touched it.
- **Gap filled**: gap >0.5% fully retraced; fade risk for gap-direction trades.
- Stops anchor to VWAP or the 5m swing, between 1× and 3× the 5m ATR (floor 0.25%).
