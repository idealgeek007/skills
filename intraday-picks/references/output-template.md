# Output template (markdown in chat)

Reader has ADHD: verdict first, tables over prose, max 5 bullets per list, no preamble.

```
**Next session: <Day DD Mon> · Mood: <Bullish/Bearish/Choppy/Event-risk> · Data as of <date>**
Capital ₹<x> · Risk <y>% (₹<z>/trade)

| # | Stock | Side | Grade | Trigger | Stop | T1 | T2 | Qty | Max loss |
|---|---|---|---|---|---|---|---|---|---|
| 1 | ... | 🟢 LONG | A | ... | ... | ... (R:R) | ... (R:R) | ... | ... |

## Market mood
| Cue | Value | Impact on India |   (US, Asia, GIFT Nifty, VIX, Brent, INR, FII/DII)
- Nifty support / resistance
- Events today (results, RBI, expiry, macro prints)

## <N>. <SYMBOL> (<Company>) — <side> · Grade <A/B>
**Verdict:** one line — what to do and when.

### Trade plan
| | 🟢 LONG | 🔴 SHORT (alt) |
| Entry trigger | Stop | T1 | T2 | Qty | Max loss | Void if | Exit by 15:15 |
- Booking rule (50% at T1, stop to entry), hurdles, capital-cap note

### Technicals
| Metric | Value | Read |   (close/chg, trend score, RVOL, RS vs Nifty, ATR, pivots/CPR, RSI)

### News impact
| Layer | Headline (linked source, date) | Impact 🟢/🔴/⚪ | Strength | Why it moves price |
(one row per layer; "nothing found" rows allowed)

### Bull vs bear
- 🟢 Bull: ...
- 🔴 Bear: ...

## Dropped
| Stock | Reason |

## Check at 08:45 before trading
1. GIFT Nifty  2. FII/DII  3. F&O ban list  4. <stock-specific item>

Not financial advice. Prices from Yahoo, 15–20 min delayed.
```
