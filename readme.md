<p align="center">
  <img src="logo/FRED_Logo_Home_Page_a.svg" alt="ez-fred">
</p>


![Fetch FRED data](https://github.com/DOCKPORT/Ez-Fred/actions/workflows/fetch.yml/badge.svg)


# Ez-Fred

Free, no-limit and keyless API for most common FRED (Federal Reserve Economic Data) endpoints.

## What this repo solves

To use FRED API directly, you would have to create an account and request an API key. And you would have to deal with their strict limits. You would have to spend time scripting safe connections, and dealing with an API key. With this repo, it solves all that. It handles the scripting, safe connections, keys and organize endpoints. All you would have to do is call an endpoint. No key, no limits and super fast connections.
You also get year-over-year data for each series. 

## Auto-fetch

This repo fetches and updates every weekday and is easily accessible in JSON format.


## Endpoints

One JSON file per category, served via raw.githubusercontent.com:

- https://raw.githubusercontent.com/DOCKPORT/Ez-Fred/main/Data/monetary.json
- https://raw.githubusercontent.com/DOCKPORT/Ez-Fred/main/Data/inflation.json
- https://raw.githubusercontent.com/DOCKPORT/Ez-Fred/main/Data/ustreasuries.json
- https://raw.githubusercontent.com/DOCKPORT/Ez-Fred/main/Data/sentiment.json
- https://raw.githubusercontent.com/DOCKPORT/Ez-Fred/main/Data/commodities.json
- https://raw.githubusercontent.com/DOCKPORT/Ez-Fred/main/Data/equities.json
- https://raw.githubusercontent.com/DOCKPORT/Ez-Fred/main/Data/labor.json
- https://raw.githubusercontent.com/DOCKPORT/Ez-Fred/main/Data/sp500_annual.json

One JSON file per US Treasury yield series, in the ustreasuries folder:

- https://raw.githubusercontent.com/DOCKPORT/Ez-Fred/main/Data/ustreasuries/DGS1MO.json
- https://raw.githubusercontent.com/DOCKPORT/Ez-Fred/main/Data/ustreasuries/DGS3MO.json
- https://raw.githubusercontent.com/DOCKPORT/Ez-Fred/main/Data/ustreasuries/DGS6MO.json
- https://raw.githubusercontent.com/DOCKPORT/Ez-Fred/main/Data/ustreasuries/DGS1.json
- https://raw.githubusercontent.com/DOCKPORT/Ez-Fred/main/Data/ustreasuries/DGS2.json
- https://raw.githubusercontent.com/DOCKPORT/Ez-Fred/main/Data/ustreasuries/DGS3.json
- https://raw.githubusercontent.com/DOCKPORT/Ez-Fred/main/Data/ustreasuries/DGS5.json
- https://raw.githubusercontent.com/DOCKPORT/Ez-Fred/main/Data/ustreasuries/DGS7.json
- https://raw.githubusercontent.com/DOCKPORT/Ez-Fred/main/Data/ustreasuries/DGS10.json
- https://raw.githubusercontent.com/DOCKPORT/Ez-Fred/main/Data/ustreasuries/DGS20.json
- https://raw.githubusercontent.com/DOCKPORT/Ez-Fred/main/Data/ustreasuries/DGS30.json

## JSON format

Each file has two top-level keys: `meta` and `series`.

### meta
- `category` — the category name.
- `generated_utc` — the time of the fetch, in UTC.
- `series_count` — how many series the file holds.
- `stale_series` — the series IDs that kept an older value, because the fetch failed. Empty when every fetch succeeded.

### series
Each key is a FRED series ID. Each value holds:
- `name` — the series name.
- `display` — `prefix` and `suffix`, the symbols to show around the number.
- `latest` — `date` and `value`, the newest observation.
- `YoY` — `date` and `value`, the same series about one year back.
- `change` — `type` and `value`, the change from one year ago. It compares `latest.value` with `YoY.value`.
  - `type` is `percent` for index and price series.
  - `type` is `absolute` for rate series.
- If no year-ago value exists, then `YoY` and `change` are null.

### How to read a change
- CPI `change` of `3.35` with `type` percent means the index rose 3.35 percent over one year.
- DGS10 `change` of `1.18` with `type` absolute means the yield rose 1.18 percentage points over one year.

## Data Series

The repo fetches 40 series from FRED, split into one JSON file per category. Each entry stores the latest value and the value from one year ago.

When a fetch fails, the script retries the request four times. If every attempt fails, the file keeps the previous value for that series. `meta.stale_series` lists the affected series IDs. The workflow then fails, but it still commits the data.

### Monetary Policy (monetary.json)
- DFEDTARU — Fed Funds Upper Target
- EFFR — Effective Federal Funds Rate
- DFEDTARL — Fed Funds Lower Target

### Inflation (inflation.json)
- CPIAUCSL — Consumer Price Index
- PPIFIS — Producer Price Index
- PCEPILFE — Core PCE Price Index
- CPILFESL — Core CPI
- PCEPI — PCE Price Index

### US Treasury Yields (ustreasuries.json)
- DGS1MO — US 1-Month Bond Yield
- DGS3MO — US 3-Month Bond Yield
- DGS6MO — US 6-Month Bond Yield
- DGS1 — US 1-Year Bond Yield
- DGS2 — US 2-Year Bond Yield
- DGS3 — US 3-Year Bond Yield
- DGS5 — US 5-Year Bond Yield
- DGS7 — US 7-Year Bond Yield
- DGS10 — US 10-Year Bond Yield
- DGS20 — US 20-Year Bond Yield
- DGS30 — US 30-Year Bond Yield

### Sentiment (sentiment.json)
- VIXCLS — CBOE Volatility Index (VIX)
- STLFSI4 — Fed Financial Stress Index
- UMCSENT — Consumer Sentiment Index

### Labor Market (labor.json)
- UNRATE — Unemployment Rate
- PAYEMS — Nonfarm Payrolls
- ICSA — Initial Jobless Claims
- CCSA — Continuing Jobless Claims
- JTSJOL — Job Openings (JOLTS)
- CIVPART — Labor Force Participation Rate
- U6RATE — U-6 Unemployment Rate

### Commodities (commodities.json)
- DCOILBRENTEU — Brent Crude Oil
- DCOILWTICO — WTI Crude Oil
- GASREGW — US Gasoline Price
- PCOPPUSDM — Copper Global Price
- PALUMUSDM — Aluminum Global Price
- PZINCUSDM — Zinc Global Price
- PNICKUSDM — Nickel Global Price

### Equity Indexes (equities.json)
- SP500 — S&P 500 Index
- NASDAQ100 — NASDAQ 100 Index
- DJIA — Dow Jones Ind. Avg.
- NIKKEI225 — Nikkei 225


## SP500 Annual Performance (sp500_annual.json)

Calendar-year returns for the S&P 500 index. This file has a different shape than the category files.

- `meta`: generated_utc, source (`FRED`), change_unit (`percent`), series_count, year_count, first_date, last_date.
- `series.SP500`: name, prefix, `history`, `ytd`.
- `history`: one record per year. Each record holds year, base_date, base, close_date, close, change.
- Base is the prior year close. For 2017 it is the first entry of 2017. Change is a percent.
- `ytd`: the current year so far, with year, base_date, base, latest_date, latest, change. Change is null until the first trading day.
- Each run updates the current year and the previous year only.

## US Treasury Daily Yields (ustreasuries/)

One JSON file per series, at `Data/ustreasuries/<series_id>.json`. Each file holds every daily yield value from FRED.

- `meta`: generated_utc, source (`FRED`), series_id, name, unit (`percent`), count, first_date, last_date, columns (`date`, `value`).
- `history`: one compact pair per line, `[ "date", value ]`, sorted by date.
- Placeholders are dropped. Each run fetches from the last stored date and appends new entries.

## Data source
Source: https://fred.stlouisfed.org/

## Stack
- Python scripting
- GitHub Actions