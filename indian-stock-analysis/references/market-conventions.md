# Indian market conventions

Read this reference when resolving tickers, explaining benchmark choices, or diagnosing missing data.

## Yahoo Finance symbols

| Instrument | Convention / symbol |
|---|---|
| NSE equity or ETF | `<SYMBOL>.NS` |
| BSE equity | `<SC_CODE>.BO` or the explicit Yahoo symbol |
| NIFTY 50 | `^NSEI` |
| S&P BSE SENSEX | `^BSESN` |
| NIFTY Bank | `^NSEBANK` |
| India VIX | `^INDIAVIX` |
| USD/INR | `INR=X` |

Bare symbols default to NSE. Never guess that a failed NSE lookup is the same issuer on BSE: share-class and symbol mappings can differ.

## Sector proxies

Yahoo's issuer sector labels do not map exactly to NSE index classifications. The analyzer uses these directional proxies and omits the sector component when the proxy has no usable history.

| Yahoo sector | Preferred proxy |
|---|---|
| Financial Services / Financials | `^NSEBANK` |
| Technology | `^CNXIT` |
| Healthcare | `^CNXPHARMA` |
| Consumer Cyclical | `^CNXAUTO` |
| Consumer Defensive | `^CNXFMCG` |
| Basic Materials | `^CNXMETAL` |
| Real Estate | `^CNXREALTY` |
| Energy / Utilities | `^CNXENERGY` |
| Industrials | `^CNXINFRA` |
| Communication Services | `^CNXMEDIA` |

Describe these as proxies, not exact peer groups. For serious peer valuation, compare the issuer with a user-approved set of Indian listed peers and use current exchange filings.

## Interpretation boundaries

- Fundamental thresholds are broad heuristics, not sector-normalized intrinsic valuation. Bank and NBFC leverage is not scored using ordinary corporate debt-to-equity thresholds.
- Yahoo analyst targets and earnings calendars can be sparse for Indian securities. Missing data is excluded and weights are renormalized.
- India VIX is an implied-volatility indicator, not a direction forecast. The script combines it with NIFTY/SENSEX trends and USD/INR rather than treating it as a standalone signal.
- Exchange announcements, results, promoter pledges, bulk/block deals, insider disclosures, and FII/DII flows require separate current-source verification.
- Prices may be delayed. The timestamp describes when analysis ran, not guaranteed exchange real time.
- BSE coverage may be thinner than NSE coverage. Prefer the user's intended venue rather than whichever venue happens to return more fields.

## Authoritative verification

For consequential decisions, prefer the issuer's filings and official sources:

- NSE corporate filings and announcements
- BSE corporate announcements
- SEBI regulations, circulars, and investor guidance
- Issuer investor-relations results and presentations

Do not treat search snippets, social posts, or generated summaries as substitutes for the underlying filing.
