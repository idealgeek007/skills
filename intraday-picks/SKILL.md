---
name: intraday-picks
description: >
  Plan NSE intraday trades for the next session: market mood, 5 long/short picks, entry
  trigger, stop, targets, position size, and a 6-layer news impact sweep (direct, indirect,
  international, geopolitical, govt/regulatory, flows/calendar). Use when the user asks for
  intraday stocks for tomorrow / Monday / next session, pre-market picks, or a deep intraday
  analysis of a named stock before the open. For analysis during market hours use intraday-live.
metadata: {"requires":{"bins":["uv"]}}
---

# Intraday picks: next NSE session

Every number comes from the script. Every news item comes from a fresh WebSearch this run.
State the data date. This is analysis, not financial advice. Say so once, in the last line.

Script: `uv run <this-skill-dir>/scripts/intraday.py <cmd>` (prints JSON; `--help` for flags).

## Steps

### 1. Clock and settings
- Run `pulse`. Read `clock.window` and `clock.next_session_guess`.
- Verify the next session is not an NSE holiday (search "NSE holiday <month year>").
- Capital and risk %: use the user's numbers; else `~/.config/intraday-trading/settings.json`
  (`{"capital": 200000, "risk_pct": 1, "leverage": 1}`); else ask once, then offer to save that file.
- Done when: target session date, capital, risk %, leverage are fixed.

### 2. Market mood
- From `pulse`: US close, Asia, India VIX, Brent, USD/INR, DXY, US 10Y.
- Search: GIFT Nifty, FII/DII cash flows, overnight global/geopolitical events, India macro
  calendar for the session (RBI, CPI, results, expiry).
- Done when: one-word mood (Bullish / Bearish / Choppy / Event-risk) with 3 reasons and
  Nifty support/resistance.

### 3. Screen
- Run `screen --top 10`. If the user named stocks, skip the screen and use those.
- Shortlist up to 8 names, long and short mixed, favouring: trend ±4/5, RVOL ≥ 1.5, a
  catalyst, alignment with the market mood.
- Done when: shortlist exists and `dropped_symbols` (if any) is reported.

### 4. News sweep: the 6 layers
- Follow [`references/news-playbook.md`](references/news-playbook.md) for every shortlisted stock.
- Fan out: one `sonnet-worker` subagent per 2–3 stocks, each given the playbook path and told
  to return impact rows with source URL and publish date.
- Drop any stock hitting a red flag in the playbook; note why.
- Done when: every surviving stock has at least one row per layer, or "nothing found" for that layer.

### 5. Plans
- Run `plan <SYMBOLS> --capital C --risk R --leverage L` on the survivors.
- Pick the side from the trend score + news net impact. When they conflict, grade C or drop.
- Grade: **A** = trend ±4/5, news agrees, R:R to T1 ≥ 1.5. **B** = one of these weak. **C** = two weak → drop.
- Keep at most 5. Fewer is fine. "No good trades" is a valid answer.
- Done when: each pick has side, grade, trigger, stop, T1, T2, qty, max loss, void rule.

### 6. Report
Use [`references/output-template.md`](references/output-template.md) exactly. Done when every
pick section is filled, every news row has a linked source and date, and the "check at
08:45" list names what was unavailable at run time.

## Level logic (from the script; explain it when asked)
- Trigger = previous-day high/low ± 0.05 ATR, valid only on a 5m close after 09:30.
- Stop = 0.35 ATR (floor 0.25% of price). T1/T2 = 2R/3R, capped at the next pivot/CPR/20-day level.
  Levels inside 1R become "hurdles".
- Any open beyond the trigger voids the plan: re-plan with the intraday-live skill.
- Qty = capital × risk% ÷ risk-per-share, capped at capital × leverage.
