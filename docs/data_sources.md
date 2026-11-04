# Data sources

For each provider: what is used, licence/terms status, rate limits, known limitations, and
review status. Rules from the specification: do not assume publicly viewable data is free to
republish; check licensing before any public release; keep source and retrieval timestamps for
every record.

## Summary

| Source | Use | Status |
|---|---|---|
| `yfinance` (unofficial Yahoo Finance wrapper) | Daily OHLCV for NIFTY 50, SENSEX and 20 NSE stocks (Phase 2) | **Prototype/learning use only.** Terms **not reviewed** for any public or commercial use. |
| NSE constituents CSV (`nsearchives.nseindia.com/content/indices/ind_nifty50list.csv`) | NIFTY 50 membership, sector, ISIN when selecting the universe | Read manually; values copied into `config/market_universe.toml`. Not redistributed. |
| NSE Indices NIFTY 50 factsheet | Top-10 index weights | Read manually. |
| Taurus Nifty 50 Index Fund constituent list (PDF) | Full index weights for ranks 11+ | Secondary source (an index fund), read manually. |

## yfinance

**What it is.** An open-source Python library that scrapes Yahoo Finance's public web endpoints.
It is not an official API, has no service-level guarantee, and is not affiliated with Yahoo or
NSE/BSE. Yahoo's terms have **not been reviewed** for redistribution, display to other users, or
commercial use. It must be replaced by a licensed source before any public release
(`docs/public_launch_checklist.md`).

**How it is called** (`pipelines/market_data/providers/yfinance_provider.py`):

| Setting | Value | Why |
|---|---|---|
| `auto_adjust` | `False` | Keep Yahoo's own OHLC instead of back-adjusting for dividends. |
| `repair` | `False` | yfinance must not "fix" suspected bad prices; validation decides. |
| `keepna` | `True` | Rows with missing prices are returned and quarantined, not silently dropped. |
| `actions` | `True` | Dividends and splits are kept in the raw snapshot. |
| `end` | requested end + 1 day | Yahoo's end date is exclusive. |

**Adjusted prices (how splits and dividends are treated).**

- Stored OHLC (`market_bars.price_adjustment = "split_adjusted"`) are Yahoo's prices with
  `auto_adjust=False`. These are **adjusted for splits and bonuses but not for dividends**, so
  they are not the raw prices printed on the day.
- When a new split happens, Yahoo rescales all earlier bars. The next ingestion sees different
  values and stores them as **new revisions**; earlier revisions are kept with
  `is_current = false`. Nothing is overwritten.
- Yahoo's dividend-adjusted close (`Adj Close`) is **not** stored in `market_bars`. Every
  dividend changes it for the whole history, which would create a new revision of every bar.
  It is kept in the raw Parquet snapshot along with the `Dividends` and `Stock Splits` columns.
  A `corporate_actions` table (spec section 7) is the planned way to derive total-return series.

**Timestamps.** Daily bars come as `00:00` Asia/Kolkata. Validation rejects bars without a
timezone or not at local midnight, and derives `session_date` in Asia/Kolkata.

**Observed data issues** (first full run, 2026-10-29, 2010-01-01 to 2026-10-29; updated
2026-11-04):

- **Fake "placeholder" bars on closed days.** For some days without trading Yahoo returns a
  bar with open = high = low = close and zero volume. 82 such equity bars were found, mostly on
  2026-01-15 (20 stocks), 2014-04-24, 2014-10-15 and 2025-03-18 (19 each), plus 5
  single-stock cases. They are now quarantined as `no_trades_placeholder`; the ones already
  stored were retracted (kept with `is_current = false`).
- **Placeholder rows with no prices.** Yahoo returns rows with empty OHLC on some dates. Some
  fall on exchange holidays, but on others the stocks traded normally. For example ^NSEI has
  empty rows on 2013-01-01, 2018-01-01 and 2019-01-01 while RELIANCE has normal bars. These rows
  are quarantined as `missing_price`; the gaps are real gaps in Yahoo's index data.
- **Weekend sessions.** Bars on Saturdays/Sundays, e.g. 2019-10-27, 2020-11-14, 2025-02-01,
  look like real special sessions (Muhurat trading, Budget-day sessions). They are quarantined
  as `weekend_session` until an official list of special sessions is added to
  `config/nse_trading_calendar.toml`.
- **SENSEX** has 5 sessions missing compared with NIFTY 50 sessions (2014-12-26, 2014-12-29,
  2020-01-01, 2021-05-07, 2024-01-01).
- Index volume can be zero or missing; volume is stored as NULL when missing.
- Yahoo may revise past bars, delay recent ones, or rate-limit requests.

**Rate limits and failures.** Requests are retried up to 3 times with exponential backoff
(2s, 4s) for rate limits, timeouts and network errors. "Symbol has no data" is not retried.
Failures are reported per instrument and do not stop the run.

## NSE trading calendar

`config/nse_trading_calendar.toml` lists holidays only for years with an **official NSE
source** (trading-holiday circulars). NSE's circular archive does not respond to scripted
requests (connection reset or timeout), so circulars are downloaded in a browser by the project
owner and copied in; dates must not be added from memory or third-party summaries.

Status as of 2026-11-04:

- **2026:** filled from circular NSE/CMTR/71775 (12 Dec 2025): 15 weekday holidays, 3 weekend
  holidays and the Muhurat session on Sunday 2026-11-08. **Incomplete:** circular NSE/CMTR/72260
  (12 Jan 2026) reportedly adds a holiday on 2026-01-15; its PDF has not been read, so it is not
  listed. The ingest report flags 2026-01-15 as a calendar conflict (0 of 22 instruments have a
  real bar), which supports the holiday.
- **2010-2025:** empty. Only weekends are known to be closed in those years.

**Consensus check.** In years without an official list, a date counts as a session when at
least 2/3 of the instruments trading at the time (between their first and last bar) have a
valid bar, with at least 3 such instruments. It uses every instrument's stored bars, so it also
checks the indices. In covered years, official sessions where most instruments have no valid
bar are reported as calendar conflicts (a missing holiday or a provider-wide gap).
Limits: if most of the universe is missing on the same day for a provider reason, the
consensus treats it as a closed day; it cannot tell holidays from provider-wide gaps.

Consequences for years without an official list:

- Weekday holidays are inferred from the consensus, not known.
- Staleness checks count weekdays, so they can flag a holiday as "stale" (marked `*`).
- Muhurat and other special sessions are quarantined as weekend sessions.

Limits even when filled in: unscheduled closures and special sessions must be added from later
circulars, and each new year's list has to be added manually.
