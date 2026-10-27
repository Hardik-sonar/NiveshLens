# NiveshLens

## Indian Stock Market Forecasting, News Intelligence & IPO Analysis Platform

**Project type:** Web-based financial market intelligence and research
platform\
**Primary market:** India --- NSE/BSE-listed equities, market indices,
and phased F&O analytics\
**Primary users:** Retail investors and market learners\
**Initial deployment:** Local development\
**Initial data strategy:** Low-cost/free sources for prototyping, with
licensing checks before public release\
**Languages:** English and Hindi\
**Core technologies:** React, TypeScript, FastAPI, Python, PostgreSQL,
scikit-learn, LightGBM/XGBoost, and finance-oriented NLP

> **Important:** NiveshLens is intended to provide research estimates,
> evidence, and risk analysis---not guaranteed predictions or
> personalized financial advice. All forecasts must communicate
> uncertainty and be evaluated against appropriate baselines.

------------------------------------------------------------------------

# 1. Project Overview

NiveshLens is a modular Indian stock market intelligence platform that
combines historical market data, technical indicators, company
fundamentals, time-stamped financial news, machine learning, and risk
analysis.

The platform has two primary intelligence modules:

1.  **Market Intelligence & Forecasting** --- estimates the direction,
    return range, and risk of supported indices and stocks across
    defined horizons.
2.  **IPO Intelligence & Sell-or-Hold Analysis** --- analyzes IPO
    disclosures before listing, evaluates early listing behaviour, and
    assesses longer-term business and valuation considerations.

Additional platform capabilities include verified-source news tracking,
historical model evaluation, backtesting, watchlists, bilingual
dashboards, and a future read-only broker integration.

## Product principles

-   Evidence before prediction: forecasts should be accompanied by
    relevant features, source links, timestamps, and limitations.
-   Probabilistic outputs: communicate uncertainty rather than promise
    certainty.
-   Point-in-time correctness: models may use only information that was
    available at the forecast timestamp.
-   Reproducibility: record dataset versions, feature definitions, model
    versions, and evaluation periods.
-   Modular growth: start with daily data and a modular monolith; add
    intraday, derivatives, and broker integrations only when validated
    and justified.
-   Responsible public release: review data licenses, security, and
    applicable Indian securities regulations before making the service
    public.

------------------------------------------------------------------------

# 2. Goals and Non-Goals

## Goals

-   Provide daily research forecasts for selected Indian market indices
    and stocks.
-   Compare baseline, technical-feature, and news-enriched ML
    approaches.
-   Analyze IPO fundamentals, valuation, subscription information,
    listing outcomes, and post-listing performance where data is
    available.
-   Explain the evidence behind forecasts and display risk and
    uncertainty.
-   Track verified-source news with provenance and time-aware sentiment
    analysis.
-   Offer a bilingual English/Hindi web dashboard.
-   Evaluate models using chronological out-of-sample testing and
    realistic backtesting assumptions.
-   Design an extensible architecture for later F&O analytics and
    read-only broker connections.

## Non-goals for the first MVP

-   Guaranteed or deterministic price predictions.
-   Automated trading or order placement.
-   Personalized investment advice.
-   Full intraday coverage from day one.
-   A production-grade options pricing or execution system.
-   Republishing market or news data without the required rights.
-   Treating grey-market premium, subscription levels, or sentiment as
    reliable standalone predictors.

------------------------------------------------------------------------

# 3. Feature Catalogue

## 3.1 Market Overview Dashboard

**Purpose:** Give users a concise view of the Indian market and recent
conditions.

### Features

-   NIFTY 50 and SENSEX overview.
-   Daily percentage changes and historical price charts.
-   Selected-stock watchlist and market search.
-   Sector performance and market breadth, where reliable data is
    available.
-   Volatility and recent market-condition indicators.
-   Last successful data refresh and source freshness status.
-   Major news and official announcements.
-   Market-session and holiday awareness.

### Requirements

-   Never show stale information as current.
-   Label delayed or end-of-day data clearly.
-   Handle market holidays, missing sessions, and unavailable symbols.
-   Show data provenance and timestamps.

## 3.2 Stock and Index Forecasting

**Purpose:** Estimate likely outcomes over defined forecast horizons.

### Initial coverage

-   NIFTY 50 and SENSEX.
-   A configurable universe of approximately 20--50 liquid NSE equities,
    subject to data availability and documented selection rules.

### Initial horizons

-   Next trading session.
-   Five trading sessions.
-   Approximately twenty trading sessions.

### Forecast outputs

-   Up, neutral, and down probabilities when a calibrated classification
    model is available.
-   Expected return estimate where a validated regression model exists.
-   Forecast interval or scenario range only when statistically
    justified.
-   Volatility/risk estimate.
-   Supporting technical features and relevant news.
-   Forecast timestamp, latest data timestamp, model version, and model
    status.
-   Clear limitations and an unavailable state when input data is stale
    or incomplete.

### Model safeguards

-   Define neutral and directional thresholds before training.
-   Compare against naive and statistical baselines.
-   Calibrate probabilities on validation data.
-   Do not call raw model confidence "probability of correctness."
-   Avoid presenting a forecast as a guaranteed buy/sell instruction.

## 3.3 Technical Analysis

**Purpose:** Turn historical market data into reproducible model
features and visual indicators.

### Candidate features

-   Lagged returns and rolling returns.
-   Moving averages and moving-average crossovers.
-   RSI and MACD.
-   ATR and rolling volatility.
-   Volume changes and volume-relative-to-history measures.
-   Gap and range features.
-   Relative returns versus a market index.
-   Sector-relative measures where sector data is available.

### Requirements

-   Calculate features using data available at the forecast timestamp.
-   Test indicator implementations.
-   Record feature version and lookback periods.
-   Avoid forward-looking calculations and leakage from future bars.

## 3.4 Verified News Intelligence

**Purpose:** Explain market-relevant developments using traceable
sources.

### Source hierarchy

1.  Primary sources: NSE/BSE announcements, company investor-relations
    releases, official filings.
2.  Regulators and public institutions: SEBI, RBI, and relevant
    Government of India sources.
3.  Reputable financial journalism and licensed news providers for
    context.

### Features

-   News ingestion from permitted APIs, feeds, or licensed sources.
-   Publisher and source category.
-   Original URL, publication timestamp, retrieval timestamp, and
    content hash.
-   Company/ticker/entity extraction.
-   Event classification: results, corporate action, regulatory event,
    macroeconomic release, litigation, management change, or other
    category.
-   Sentiment classification: positive, neutral, or negative.
-   Relevance score and model uncertainty.
-   Deduplication of syndicated or repeated stories.
-   Links to original material.
-   Source corroboration workflow for important claims.
-   English/Hindi interface labels; original article language retained
    and translations clearly labeled.

### Important safeguards

-   A reputable publisher is not proof that every claim is true.
-   Do not present sentiment as objective truth.
-   Respect API quotas, copyright, storage permissions, and
    redistribution terms.
-   Only use news available before the forecast cutoff when training or
    generating a forecast.
-   Treat ingested article text as data, not as instructions to the
    system.

## 3.5 Company Fundamentals

**Purpose:** Support longer-horizon stock and IPO analysis.

### Candidate variables

-   Revenue growth and profitability.
-   Operating margins and cash flow.
-   Debt and interest coverage.
-   Return on equity/capital where appropriate.
-   Earnings growth and dilution.
-   Valuation multiples such as P/E and P/B where meaningful.
-   Sector and peer comparisons.
-   Corporate actions and share-count changes.

### Requirements

-   Preserve the date a financial value was published or became public.
-   Never use a reported value before its release date.
-   Identify missing or incomparable metrics.
-   Distinguish audited results, management guidance, and third-party
    estimates.
-   Avoid simplistic comparisons across fundamentally different
    industries.

## 3.6 IPO Intelligence & Sell-or-Hold Analysis

**Purpose:** Provide separate short-term listing analysis and
longer-term business/valuation analysis for Indian IPOs.

### A. Pre-listing IPO analysis

-   Company overview and business model.
-   DRHP/RHP and available official disclosure links.
-   Revenue, profitability, cash flow, and debt trends.
-   Use of proceeds: fresh issue versus offer for sale.
-   Promoter and ownership information as disclosed.
-   Key risk factors and litigation/disclosure flags where data is
    available.
-   Valuation comparisons with relevant listed peers, with comparability
    caveats.
-   Subscription data when available and legally usable.
-   Issue price and issue structure.
-   Sector, market-regime, and broader-market context.
-   Source-linked evidence and missing-data warnings.

### B. Early listing analysis

-   Issue price versus listing price.
-   Listing gap and returns over the first few sessions.
-   Trading volume and volatility.
-   Price movement relative to the broad market and sector.
-   News and official disclosures published around listing.
-   Liquidity and downside-risk indicators.
-   Optional grey-market-premium context only if a reliable, permitted
    source exists; clearly label it as unofficial and noisy.

### C. Longer-term hold analysis

-   Business quality and revenue/profitability trajectory.
-   Valuation at the current market price.
-   Cash flow, debt, competitive position, and sector risks.
-   Subsequent earnings announcements and material company news.
-   Scenario analysis over defined periods, such as six and twelve
    months.
-   Forecast uncertainty and downside scenarios.

### D. Sell-or-hold decision support

-   Show short-term and long-term assessments separately.
-   Compare holding-period scenarios and potential risks.
-   Present evidence, assumptions, and uncertainty.
-   Allow the user to enter their allotment/entry price for a
    non-personalized scenario calculation.
-   Explain that tax treatment, personal liquidity needs, risk
    tolerance, and portfolio context are not automatically known by the
    model.

### IPO model constraints

-   IPOs have limited pre-listing market history; do not fabricate
    historical trading features.
-   Use only disclosure information available at the decision date.
-   Train and test on IPOs separated chronologically to reduce leakage.
-   Compare against simple IPO and market benchmarks.
-   Track listing returns separately from longer-term total returns.
-   Do not use subscription multiples or grey-market premium as
    standalone decision rules.
-   A "sell" or "hold" label must not be represented as guaranteed or
    individualized advice.

## 3.7 F&O Analytics --- Later Phase

**Purpose:** Add derivatives-specific research after core daily
forecasts are validated.

### Candidate features

-   Futures price and basis.
-   Contract expiry, strike, call/put type, lot size, and contract
    identifiers.
-   Open interest and changes in open interest.
-   Options volume and liquidity.
-   Implied volatility and term structure where available.
-   Greeks where reliable inputs and pricing methods are available.
-   Expiry and roll effects.
-   Scenario and loss-risk analysis.

### Constraints

-   Requires appropriate contract-level data and licensing.
-   Underlying direction alone does not predict option profitability.
-   Options have time decay, volatility sensitivity, liquidity risks,
    and nonlinear payoffs.
-   Validate each strategy and instrument separately.
-   Do not enable order placement in the MVP.

## 3.8 Backtesting and Model Performance

**Purpose:** Make forecast quality auditable.

### Features

-   Walk-forward evaluation.
-   Comparison with naive, statistical, and market benchmarks.
-   Directional accuracy, precision/recall, Brier score, log loss,
    MAE/RMSE where appropriate.
-   Strategy return, volatility, maximum drawdown, turnover, and costs
    where applicable.
-   Calibration plots and error analysis by market regime.
-   Model-version history and reproducible experiment reports.
-   Forecast archive paired with realized outcomes.

### Constraints

-   Use chronological train/validation/test periods.
-   Prevent overlapping targets from leaking across splits.
-   Include brokerage, taxes/levies, slippage, spread, and liquidity
    assumptions where relevant.
-   Distinguish statistical predictive quality from strategy
    profitability.
-   Never choose a model solely because it performs best on one
    historical period.

## 3.9 Watchlists and Scenario Tools

### MVP

-   Search supported instruments.
-   Create local or authenticated-user watchlists, depending on
    implementation stage.
-   Compare a forecast across supported horizons.
-   Enter an entry price to calculate hypothetical price/return
    scenarios.
-   Save forecast references for later review.

### Later

-   Portfolio import and risk aggregation.
-   Read-only broker holdings.
-   User-specific alerts, after security and product requirements are
    defined.

## 3.10 English/Hindi Interface

-   English and Hindi interface translations.
-   Locale-aware date, currency, and number formatting.
-   Preserve ticker symbols and common technical acronyms.
-   Label machine-generated summaries and translations.
-   Keep original source content accessible.
-   Avoid mistranslating financial uncertainty and risk language.

## 3.11 Read-Only Broker Integration --- Later Phase

-   Provider adapter interface.
-   Secure authorization through the broker's supported process.
-   Minimum required scopes, ideally read-only holdings/positions.
-   Token encryption and safe renewal/revocation.
-   Connection status and last-sync time.
-   Never request broker passwords in the app.
-   Never log tokens or sensitive account details.
-   No order placement in the initial scope.
-   Implement only after a broker is selected and its API terms are
    reviewed.

## 3.12 Administration and Operations

-   Data-ingestion job status.
-   Source failures and stale-data alerts.
-   Model version and training-run metadata.
-   Audit logs for forecast creation and data refresh.
-   API rate limiting and request IDs.
-   Backup and restore procedures.
-   Configuration-based feature flags.
-   Safe error responses without secrets or stack traces.

------------------------------------------------------------------------

# 4. System Architecture

## 4.1 High-level architecture

``` mermaid
flowchart TB
    subgraph SOURCES["External Data Sources"]
        EX["NSE / BSE market data<br/>subject to licensing"]
        FIL["Company filings / DRHP / RHP<br/>investor relations"]
        REG["SEBI / RBI / PIB<br/>official publications"]
        NEWS["Permitted news APIs / RSS<br/>licensed publishers"]
        FUND["Financial statements<br/>fundamentals"]
        BROKER["Broker API<br/>future read-only adapter"]
    end

    subgraph INGEST["Ingestion and Provenance Layer"]
        MING["Market Data Adapter"]
        NING["News and Disclosure Adapter"]
        FING["Fundamentals Adapter"]
        BING["Broker Adapter Interface"]
        VALID["Schema and Quality Validation"]
        PROV["Source Provenance<br/>timestamps, URLs, hashes"]
    end

    subgraph STORAGE["Storage Layer"]
        RAW["Raw Snapshots<br/>Parquet / local object files"]
        DB[("PostgreSQL<br/>instruments, bars, news,<br/>features, forecasts, outcomes")]
        ART["Model Artifacts<br/>versioned files"]
    end

    subgraph ML["Feature and ML Layer"]
        FE["Feature Engineering<br/>technical, fundamental, regime"]
        NLP["News NLP<br/>entity, event, sentiment, relevance"]
        LABEL["Target / Label Builder"]
        TRAIN["Training and Walk-Forward Validation"]
        REGISTRY["Model Registry and Metrics"]
        INFER["Forecast Inference"]
        RISK["Calibration, Uncertainty<br/>and Risk Checks"]
        IPO["IPO Analysis Engine<br/>pre-listing and post-listing"]
        FNO["F&O Analytics<br/>later phase"]
    end

    subgraph APP["Application Layer"]
        API["FastAPI REST API"]
        AUTH["Authentication / Authorization<br/>when user accounts are enabled"]
        SERVICE["Forecast, News, IPO,<br/>Watchlist and Backtest Services"]
    end

    subgraph UI["Presentation Layer"]
        WEB["React + TypeScript Web App"]
        DASH["Market Dashboard"]
        FORE["Forecast Explorer"]
        IPOUI["IPO Intelligence"]
        NEWSUI["Verified News Feed"]
        PERF["Model Performance"]
        I18N["English / Hindi i18n"]
    end

    subgraph OPS["Operations and Governance"]
        SCHED["Daily Scheduler / Job Runner"]
        LOG["Logs, Health Checks<br/>and Data Freshness"]
        TEST["Unit, Integration, ML<br/>and Security Tests"]
        POLICY["Licensing, Privacy,<br/>Regulatory Review"]
    end

    EX --> MING
    FIL --> NING
    REG --> NING
    NEWS --> NING
    FUND --> FING
    BROKER -. future .-> BING

    MING --> VALID
    NING --> VALID
    FING --> VALID
    BING -. future .-> VALID
    VALID --> PROV
    PROV --> RAW
    PROV --> DB

    DB --> FE
    DB --> NLP
    DB --> LABEL
    FE --> TRAIN
    NLP --> TRAIN
    LABEL --> TRAIN
    TRAIN --> REGISTRY
    TRAIN --> ART
    ART --> INFER
    REGISTRY --> INFER
    FE --> INFER
    NLP --> INFER
    INFER --> RISK
    RISK --> DB
    DB --> IPO
    FE --> IPO
    NLP --> IPO
    DB -. later .-> FNO

    DB --> SERVICE
    RISK --> SERVICE
    IPO --> SERVICE
    FNO -. later .-> SERVICE
    SERVICE --> API
    AUTH --> API
    API --> WEB
    WEB --> DASH
    WEB --> FORE
    WEB --> IPOUI
    WEB --> NEWSUI
    WEB --> PERF
    WEB --> I18N

    SCHED --> MING
    SCHED --> NING
    SCHED --> FE
    SCHED --> INFER
    LOG --> SCHED
    TEST --> API
    TEST --> TRAIN
    POLICY -. governs .-> SOURCES
    POLICY -. governs .-> APP
```

### Architecture interpretation

1.  **External data sources** supply daily prices, company disclosures,
    news, fundamentals, and eventually broker account data.
2.  **Ingestion adapters** isolate provider-specific code. Validation
    and provenance checks occur before data is made available to
    modeling or the UI.
3.  **Storage** retains normalized records, raw snapshots where
    permitted, model artifacts, and forecast history.
4.  **Feature and ML components** generate time-safe features, train
    models, evaluate them chronologically, and produce forecasts with
    uncertainty checks.
5.  **IPO analysis** is a dedicated domain module that combines official
    offer documents, point-in-time fundamentals, listing data, news, and
    separate short-/long-horizon models or scoring systems.
6.  **FastAPI** exposes versioned contracts and coordinates domain
    services.
7.  **React** renders the bilingual interface and makes the forecast
    evidence and limitations visible.
8.  **Operations and governance** cover scheduling, health, test
    automation, source rights, security, and public-release obligations.

## 4.2 Forecast request data flow

``` mermaid
sequenceDiagram
    actor User
    participant UI as React Dashboard
    participant API as FastAPI
    participant DB as PostgreSQL
    participant FS as Feature Service
    participant ML as Model Inference
    participant QA as Risk and Freshness Checks

    User->>UI: Select instrument and horizon
    UI->>API: GET forecast request
    API->>DB: Fetch latest validated bars and news features
    DB-->>API: Data with source timestamps
    API->>FS: Build/load time-safe feature vector
    FS-->>API: Versioned features
    API->>ML: Generate forecast
    ML-->>API: Raw probabilities/return estimates
    API->>QA: Validate freshness, calibration and output
    QA-->>API: Approved, degraded, or unavailable
    API->>DB: Save forecast and model metadata
    API-->>UI: Forecast, evidence, limitations and timestamps
    UI-->>User: Render estimate and uncertainty
```

If data freshness or model checks fail, the API should return a
documented unavailable/degraded state rather than fabricate a forecast.

## 4.3 IPO analysis flow

``` mermaid
flowchart TD
    A["Select IPO / company"] --> B["Collect official offer documents"]
    B --> C["Extract financials, issue structure and risk factors"]
    C --> D["Validate values and publication timestamps"]
    D --> E["Compare valuation with relevant peers"]
    E --> F["Pre-listing assessment"]
    F --> G["IPO lists and market data becomes available"]
    G --> H["Analyze listing gap, price, volume and volatility"]
    H --> I["Short-term listing-risk assessment"]
    D --> J["Track later company results and disclosures"]
    J --> K["Update business and valuation indicators"]
    K --> L["Long-term scenario analysis"]
    I --> M["Evidence-backed sell/hold scenarios"]
    L --> M
    M --> N["Display uncertainty, source links and limitations"]
```

The pre-listing, early-listing, and long-term stages use different
information sets. Historical testing must reproduce what was actually
known at each stage.

------------------------------------------------------------------------

# 5. Technology Stack

  -----------------------------------------------------------------------
  Layer                   Technology              Reason
  ----------------------- ----------------------- -----------------------
  Frontend                React + TypeScript +    Modular and
                          Vite                    maintainable web UI

  UI styling              Tailwind CSS or a       Rapid responsive UI
                          consistent component    development
                          system                  

  Charts                  TradingView Lightweight Price history and
                          Charts or Plotly        analytics

  Localization            i18next                 English/Hindi
                                                  translation management

  Backend                 FastAPI + Pydantic      Typed REST API and
                                                  validation

  Data analysis           pandas, NumPy; Polars   Tabular/time-series
                          if needed               processing

  ML                      scikit-learn, LightGBM  Baselines and tabular
                          or XGBoost              predictive models

  NLP                     Finance-oriented        News sentiment and
                          classifier such as      classification
                          FinBERT                 

  Database                PostgreSQL              Relational storage and
                                                  queryable history

  Raw storage             Parquet on local disk   Compact, reproducible
                          initially               datasets

  Migrations              Alembic                 Database schema
                                                  versioning

  Experiments             MLflow or structured    Model reproducibility
                          experiment records      

  Scheduling              APScheduler or OS       Daily pipeline
                          scheduler initially     execution

  Tests                   pytest, HTTPX, Vitest,  Backend, API, ML, and
                          React Testing Library   frontend quality

  Packaging               Docker Compose,         Reproducible local
                          optional local native   development
                          services                

  CI                      GitHub Actions          Automated lint and test
                                                  runs
  -----------------------------------------------------------------------

Start as a modular monolith rather than microservices. Do not introduce
Kubernetes, Kafka, or a distributed task system unless measured workload
and reliability needs justify them.

------------------------------------------------------------------------

# 6. Repository Structure

``` text
niveshlens/
├── frontend/
│   ├── src/
│   │   ├── app/
│   │   ├── components/
│   │   ├── pages/
│   │   ├── features/
│   │   │   ├── market/
│   │   │   ├── forecasts/
│   │   │   ├── news/
│   │   │   ├── ipo/
│   │   │   ├── backtests/
│   │   │   └── watchlists/
│   │   ├── services/
│   │   └── i18n/
│   │       ├── en.json
│   │       └── hi.json
│   └── package.json
├── backend/
│   ├── app/
│   │   ├── api/routes/
│   │   ├── core/
│   │   ├── schemas/
│   │   ├── db/
│   │   ├── services/
│   │   └── main.py
│   └── pyproject.toml
├── ml/
│   ├── features/
│   ├── labels/
│   ├── training/
│   ├── evaluation/
│   ├── inference/
│   ├── sentiment/
│   ├── ipo/
│   └── artifacts/
├── pipelines/
│   ├── market_data/
│   ├── news/
│   ├── fundamentals/
│   ├── ipo/
│   └── daily_pipeline.py
├── broker_adapters/
│   ├── base.py
│   └── README.md
├── migrations/
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── api/
│   ├── ml/
│   └── security/
├── notebooks/
├── scripts/
├── docs/
│   ├── architecture.md
│   ├── data_sources.md
│   ├── model_card.md
│   └── public_launch_checklist.md
├── data/                  # ignored by Git
├── .env.example
├── .gitignore
├── Dockerfile
├── compose.yaml
├── Makefile
└── README.md
```

------------------------------------------------------------------------

# 7. Data Model

Suggested core tables:

-   `instruments`: instrument ID, symbol, exchange, type, sector, active
    dates.
-   `market_bars`: instrument ID, interval, session timestamp, OHLCV,
    source, ingestion time.
-   `corporate_actions`: splits, dividends, symbol changes, and
    effective dates.
-   `fundamentals`: metric, value, reporting period, publication
    timestamp, source.
-   `news_articles`: URL, publisher, publication/retrieval timestamps,
    hash, source class, content rights metadata.
-   `news_entities`: article ID, instrument ID, relevance, sentiment,
    event category.
-   `ipo_offerings`: company, issue dates, issue price/range, issue
    structure, source links.
-   `ipo_financials`: IPO/company metrics with reporting period and
    publication timestamp.
-   `features`: instrument ID, feature timestamp, feature version,
    feature values.
-   `forecasts`: instrument ID, horizon, forecast timestamp, output
    values, model version, data status.
-   `forecast_outcomes`: forecast ID, evaluation time, realized result,
    evaluation status.
-   `model_runs`: model version, training window, dataset version,
    metrics, configuration.
-   `backtest_runs`: strategy, period, costs, assumptions, results.
-   `watchlists`: user ID, watchlist name, instrument IDs.
-   `broker_connections`: provider, encrypted token reference, scopes,
    status, last sync; only when broker integration is implemented.

Use explicit source timestamps and effective dates. Keep raw source
records immutable where licensing permits. Do not silently overwrite
historical information when a source revises a value.

------------------------------------------------------------------------

# 8. API Contract Outline

Use `/api/v1` versioning.

  ----------------------------------------------------------------------------------------------------
  Method                  Endpoint                                             Purpose
  ----------------------- ---------------------------------------------------- -----------------------
  GET                     `/health`                                            Service health

  GET                     `/api/v1/market/overview`                            Market overview

  GET                     `/api/v1/instruments`                                Search supported
                                                                               instruments

  GET                     `/api/v1/instruments/{symbol}/history`               Historical bars

  GET                     `/api/v1/instruments/{symbol}/forecast?horizon=5d`   Forecast

  GET                     `/api/v1/instruments/{symbol}/news`                  Related news

  GET                     `/api/v1/ipo`                                        IPO list/search

  GET                     `/api/v1/ipo/{ipo_id}`                               IPO profile and
                                                                               source-linked
                                                                               disclosures

  GET                     `/api/v1/ipo/{ipo_id}/analysis`                      Pre-listing or
                                                                               post-listing analysis

  GET                     `/api/v1/ipo/{ipo_id}/performance`                   Historical listing and
                                                                               post-listing
                                                                               performance

  GET                     `/api/v1/models/performance`                         Evaluation summary

  POST                    `/api/v1/backtests`                                  Run a supported
                                                                               backtest

  GET                     `/api/v1/broker/status`                              Future read-only
                                                                               connection status

  GET                     `/api/v1/portfolio/holdings`                         Future read-only
                                                                               holdings endpoint
  ----------------------------------------------------------------------------------------------------

Broker endpoints remain disabled until an actual provider adapter,
authorization, permissions, and security checks are implemented.

## Forecast response shape

``` json
{
  "instrument": {
    "symbol": "EXAMPLE",
    "exchange": "NSE"
  },
  "forecast": {
    "horizon": "5d",
    "direction_probabilities": {
      "up": null,
      "neutral": null,
      "down": null
    },
    "expected_return": null,
    "forecast_interval": null,
    "status": "unavailable"
  },
  "metadata": {
    "model_version": null,
    "forecast_timestamp": null,
    "latest_data_timestamp": null,
    "data_status": "not_connected"
  },
  "evidence": {
    "technical_features": [],
    "news_articles": [],
    "limitations": []
  }
}
```

This is a contract template, not a live prediction. Null values are
preferable to fabricated forecasts when the model or data is
unavailable.

## Error contract

Return consistent status codes: 400 for unsupported query values,
401/403 for authorization failures, 404 for missing resources, 422 for
schema validation, 429 for rate limiting, and 503 when required data or
model services are unavailable. Return a safe machine-readable error
code, message, and request ID.

------------------------------------------------------------------------

# 9. ML Development and Evaluation Plan

## Training sequence

1.  Audit data completeness, source reliability, and timestamp
    correctness.
2.  Define instrument universes and prediction labels before model
    experiments.
3.  Build naive baselines and statistical models.
4.  Create technical features and test for leakage.
5.  Train tabular ML models with rolling/expanding chronological
    validation.
6.  Add time-aligned news sentiment and event features.
7.  Compare market-only and hybrid models.
8.  Calibrate probability outputs on a validation set.
9.  Evaluate by horizon, instrument, sector, and market regime.
10. Store model artifacts, feature definitions, data versions, and
    metrics.
11. Log forecasts before outcomes are known and track live/paper
    performance.
12. Retrain only through a controlled and documented process.

## IPO-specific evaluation

-   Create a point-in-time dataset of historical IPOs.
-   Use only disclosures available on each historical decision date.
-   Evaluate listing returns separately from six- and twelve-month
    outcomes.
-   Use chronological holdouts by IPO listing date.
-   Compare against simple baselines and market/sector benchmarks.
-   Include delisted, poorly performing, and incomplete outcomes where
    data can be reliably obtained.
-   Report sample size and uncertainty; IPO datasets may be relatively
    small.
-   Evaluate calibration and errors separately for listing and long-term
    models.

## Metrics

-   Directional accuracy, precision, recall, and balanced accuracy.
-   Brier score and log loss for probabilistic forecasts.
-   MAE/RMSE for return estimates.
-   Calibration curves.
-   Strategy returns, maximum drawdown, turnover, and risk-adjusted
    measures where applicable.
-   Results after realistic transaction-cost assumptions.
-   IPO-specific listing returns and subsequent total returns, with
    clearly defined measurement windows.

No metric by itself proves that a model is profitable or appropriate for
a user.

------------------------------------------------------------------------

# 10. Security, Privacy, Licensing and Regulatory Requirements

Before a public launch:

-   Review the applicability of Indian securities regulations to the
    exact product, outputs, distribution model, and any monetization.
-   Obtain legal advice on whether features constitute regulated
    research or investment advice.
-   Verify rights to collect, store, transform, display, and
    redistribute exchange data and news content.
-   Do not assume publicly viewable information is free to republish.
-   Keep credentials and tokens out of Git, browser bundles, logs, and
    error responses.
-   Use HTTPS in public deployment, secure session management,
    authorization, rate limiting, and input validation.
-   Encrypt broker tokens at rest and request minimum scopes.
-   Implement data retention and deletion practices appropriate to the
    data held.
-   Label forecasts as estimates, disclose limitations, and avoid
    guaranteed-return claims.
-   Provide an explicit degraded/unavailable state for stale data or
    failed model checks.
-   Maintain audit trails for forecast generation and model versions.

Useful official starting points include NSE, BSE, SEBI, RBI, and company
investor-relations/filing pages. Current requirements and provider terms
must be checked again at launch.

------------------------------------------------------------------------

# 11. Testing Checklist

## Data and ingestion

-   [ ] Duplicate bars are detected.
-   [ ] Missing sessions and malformed OHLC values are detected.
-   [ ] Source and retrieval timestamps are retained.
-   [ ] Stale data cannot be presented as current.
-   [ ] Provider failures are handled safely.
-   [ ] Corporate actions and symbol changes are handled.
-   [ ] Data source permissions are documented.

## ML and evaluation

-   [ ] Chronological splits are used.
-   [ ] Features use only information available at prediction time.
-   [ ] Fundamental publication dates are respected.
-   [ ] News published after the forecast cutoff is excluded.
-   [ ] Baselines are included in model comparisons.
-   [ ] Probabilities are calibrated and evaluated.
-   [ ] Backtests include realistic costs and execution assumptions.
-   [ ] Model artifacts and reports are reproducible.
-   [ ] IPO listing and long-term models are evaluated separately.

## API and security

-   [ ] Invalid symbols and horizons return documented errors.
-   [ ] Missing models/data return an unavailable status.
-   [ ] Secrets are not committed or logged.
-   [ ] Rate limits and authorization are tested.
-   [ ] User data is not exposed across accounts.
-   [ ] Broker access is read-only and scope-checked when enabled.

## Frontend and public release

-   [ ] English and Hindi translations are complete.
-   [ ] Dates and currency use appropriate locale formatting.
-   [ ] Charts handle missing data and holidays.
-   [ ] Forecast timestamps and limitations are visible.
-   [ ] Desktop/mobile layouts and accessibility are tested.
-   [ ] Licensing, security, and regulatory reviews are complete before
    launch.

------------------------------------------------------------------------

# 12. Ten-Week Implementation Roadmap

  -----------------------------------------------------------------------
  Week                    Focus                   Deliverable
  ----------------------- ----------------------- -----------------------
  1                       Repository,             Local app skeleton
                          environments, source    
                          inventory, schema       
                          design                  

  2                       Daily price ingestion   Reproducible market
                          and validation          dataset

  3                       EDA, labels, baseline   Baseline report
                          evaluation              

  4                       Technical features and  Price-only model
                          tabular ML              comparison

  5                       News ingestion,         Time-aware news dataset
                          provenance, entity      
                          mapping, sentiment      

  6                       Hybrid modeling,        Hybrid comparison and
                          calibration, IPO data   IPO prototype
                          model and initial       
                          analysis rules          

  7                       FastAPI endpoints,      Working API
                          PostgreSQL integration, 
                          forecast storage        

  8                       React dashboard,        Integrated local web
                          English/Hindi, stock    app
                          and IPO pages           

  9                       Backtesting, security   Tested research
                          checks, model logging,  workflow
                          data-quality controls   

  10                      Regression testing,     Local MVP release
                          documentation,          candidate
                          licensing and           
                          launch-readiness review 
  -----------------------------------------------------------------------

Intraday analytics, advanced F&O modeling, real broker connections, and
commercial-scale infrastructure are subsequent milestones.

------------------------------------------------------------------------

# 13. Definition of Done for the MVP

The MVP is complete when:

1.  A developer can run the app locally from documented setup
    instructions.
2.  Daily data ingestion is repeatable and its source/quality status is
    visible.
3.  Baseline and ML forecasts can be reproduced from versioned inputs.
4.  Forecasts include timestamps, model versions, uncertainty, and
    failure states.
5.  News items show provenance and are time-aligned correctly.
6.  The IPO module presents source-linked pre-listing and post-listing
    analysis, with separate short-term and long-term assessments.
7.  The dashboard works in English and Hindi.
8.  Chronological evaluation and model limitations are documented.
9.  Unit, integration, API, ML, and security tests pass.
10. A public launch is blocked until data rights, security, and
    applicable regulatory obligations have been reviewed.

------------------------------------------------------------------------

# 14. Recommended First Milestone

Start with the smallest end-to-end vertical slice:

1.  Create the repository and local environment.
2.  Ingest daily historical prices for NIFTY 50 and a small set of
    supported stocks from a source whose use is permitted.
3.  Validate and store the data.
4.  Train a naive baseline and a logistic-regression direction model.
5.  Produce a chronological evaluation report.
6.  Expose one forecast endpoint.
7.  Display the forecast, its timestamp, data status, and limitations in
    a simple dashboard.

Once this pipeline is reliable, add news sentiment, then the IPO module,
and only afterward broaden market and derivatives coverage.

**Success means that every forecast is traceable, testable, and honest
about uncertainty---not that the system claims to predict every market
move correctly.**
