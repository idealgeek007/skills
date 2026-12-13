# News playbook (shared by intraday-picks and intraday-live)

Every news item must come from a fresh WebSearch this run. Never fill from memory.
Record the publish date. Drop items older than 72h unless they are a scheduled event.

## The 6 layers

| Layer | What to search | Example queries |
|---|---|---|
| 1. Direct | Results, orders, block/bulk deals, promoter pledge, mgmt change, guidance, rating change, litigation, SEBI order | `"<COMPANY>" news today`, `"<SYMBOL>" block deal`, `"<COMPANY>" order win` |
| 2. Indirect | Peers' results/news, suppliers & customers, input commodity moves, sector rotation | `<sector> stocks India today`, `<peer> results`, `<commodity> price today` |
| 3. International | US close, US data (CPI, jobs), Fed, ECB/BoJ, China data, global sector moves (Nasdaq → IT, LME → metals) | `Wall Street close`, `GIFT Nifty today`, `Asian markets today` |
| 4. Geopolitical | Wars, sanctions, Middle East/Hormuz/Red Sea, India–China/Pakistan, US tariffs on India, elections | `India tariff news`, `Middle East oil supply`, `<country> sanctions India` |
| 5. Govt / regulatory | RBI policy & liquidity, SEBI circulars, GST/duty changes, PLI, tenders, defence orders, state policy | `RBI today`, `SEBI circular`, `customs duty <product>`, `government order <sector>` |
| 6. Flows & calendar | FII/DII cash numbers, F&O ban list, results calendar, ex-dates, expiry, macro prints (CPI, IIP, GDP), holidays | `FII DII data`, `NSE F&O ban list`, `results today NSE` |

## Transmission map (indirect → stocks)

| Trigger | Positive for | Negative for |
|---|---|---|
| Crude ↓ | OMCs (BPCL, IOC, HINDPETRO), paints, INDIGO, tyres, chemicals | ONGC, OIL |
| Crude ↑ | ONGC, OIL, RELIANCE (upstream) | OMCs, paints, aviation, tyres |
| USD/INR ↑ (rupee weak) | IT, pharma exporters | Importers, OMCs, aviation |
| US yields ↑ / DXY ↑ | — | FII-heavy largecaps, banks, rate-sensitive (realty, NBFC) |
| Nasdaq ↑ / US IT guidance ↑ | INFY, TCS, HCLTECH, TECHM, COFORGE, PERSISTENT | — |
| LME metals ↑ / China stimulus | TATASTEEL, JSWSTEEL, HINDALCO, VEDL, NMDC, SAIL | — |
| China steel dumping / safeguard duty | Duty ↑ → domestic steel ↑ | Duty ↓ → steel ↓ |
| RBI cut / liquidity ↑ | Banks, NBFCs, realty, autos | — |
| US tariff / H-1B tightening | — | IT services, textiles, gems, shrimp exporters |
| Defence orders / budget capex | HAL, BEL, BDL, MAZDOCK, L&T | — |
| Monsoon weak | — | FMCG rural, tractors, fertilisers |
| Gold ↑ | MUTHOOTFIN, MANAPPURAM (loan book) | Jewellers' margins (TITAN mixed) |

## Impact tag per item

Every news row uses this shape:

| Stock/Sector | Headline (source, date) | Layer | Impact | Strength | Why it moves price |
|---|---|---|---|---|---|
| ONGC | Brent −8% on … (Reuters, 11 Dec) | Intl/Indirect | 🔴 Negative | High | Realisation falls; OMC margins rise |

- Impact: 🟢 Positive / 🔴 Negative / ⚪ Mixed.
- Strength: High (likely sets direction for the day) / Med / Low (background).
- Priced-in check: if the stock already moved >1 ATR on this news, mark "likely priced in".

## Red flags → drop the pick

- Stock is in the F&O ban list for the session (no fresh F&O positions; cash shorts still risky).
- Results or board meeting on the trade day (binary gap risk) — unless the trade IS the results reaction.
- Pending SEBI/court/regulatory order with a date this week.
- ASM/GSM stage, or a circuit-limit stock (shorts can get stuck).
- News is contradictory and High-strength on both sides.
