"""Annual performance fetch for Ez-Fred.

Builds one JSON file per entry in FRED_ANNUAL_CONFIG.
The file has a flat meta block and a series map. Each series holds a
history array of year records and a ytd block. A year record has year,
base_date, base, close_date, close, and change (flat percent).
When a prior year close is absent, the first entry of the year is the base.
"""

import json
import os
import sys
import time
from datetime import datetime, timezone

# --- PATH RESOLUTION ---
script_dir = os.path.dirname(os.path.abspath(__file__))
if script_dir not in sys.path:
    sys.path.insert(0, script_dir)

from config import FRED_ANNUAL_CONFIG
from runfred import DATA_DIR, FredEconFetch

# Earliest date to request. FRED returns the full available window.
HISTORY_START = "1900-01-01"


def window_start(current_year: int) -> str:
    """Returns the fetch start date. Two years back covers base, previous year, and current year."""
    return f"{current_year - 2}-01-01"


def fetch_observations(
    fetcher: FredEconFetch, series_id: str, start_date: str = HISTORY_START
) -> list[dict] | None:
    """Fetches the history of one series from start_date in a single request."""
    params = {
        "api_key": fetcher.api_key,
        "series_id": series_id,
        "file_type": "json",
        "sort_order": "asc",
        "observation_start": start_date,
        "units": "lin",
        "limit": 100000,
    }
    data = fetcher._fetch(params, series_id)
    if not data:
        return None
    return data.get("observations", [])


def group_by_year(observations: list[dict]) -> dict[int, list[tuple[str, float]]]:
    """Groups valid observations by year. Drops empty and DOT placeholders."""
    years: dict[int, list[tuple[str, float]]] = {}
    for obs in observations:
        value_str = obs.get("value", "")
        if value_str in ("", "."):
            continue
        try:
            value = float(value_str)
        except ValueError:
            continue
        year = int(obs["date"][:4])
        years.setdefault(year, []).append((obs["date"], value))
    for entries in years.values():
        entries.sort()
    return years


def percent_change(base: float, end: float) -> float | None:
    """Returns the percent change as a flat number, or None when the base is zero."""
    if base == 0:
        return None
    return round((end - base) / base * 100.0, 4)


def build_history(years: dict[int, list[tuple[str, float]]]) -> dict[str, dict]:
    """Builds per-year records keyed by year. Base is the prior year close when present."""
    result: dict[str, dict] = {}
    for year in sorted(years):
        entries = years[year]
        first_date, first_value = entries[0]
        close_date, close_value = entries[-1]

        prior = years.get(year - 1)
        if prior:
            base_date, base_value = prior[-1]
        else:
            base_date, base_value = first_date, first_value

        result[str(year)] = {
            "year": year,
            "base_date": base_date,
            "base": base_value,
            "close_date": close_date,
            "close": close_value,
            "change": percent_change(base_value, close_value),
        }
    return result


def build_ytd(years: dict[int, list[tuple[str, float]]], history: dict[str, dict]) -> dict:
    """Builds the year-to-date block for the current UTC year."""
    current_year = datetime.now(timezone.utc).year  # noqa: UP017

    if current_year in years:
        record = history[str(current_year)]
        base_date, base_value = record["base_date"], record["base"]
        latest_date, latest_value = years[current_year][-1]
        return {
            "year": current_year,
            "base_date": base_date,
            "base": base_value,
            "latest_date": latest_date,
            "latest": latest_value,
            "change": percent_change(base_value, latest_value),
        }

    # No trading day in the current year yet. Show the last close, change is null.
    last_year = max(years)
    last_date, last_value = years[last_year][-1]
    return {
        "year": current_year,
        "base_date": last_date,
        "base": last_value,
        "latest_date": last_date,
        "latest": last_value,
        "change": None,
    }


def date_range(records: list[dict]) -> tuple[str, str]:
    """Returns the earliest and latest date across the history records."""
    dates = []
    for record in records:
        dates.append(record["base_date"])
        dates.append(record["close_date"])
    return min(dates), max(dates)


def build_payload_from(cfg: dict, records: list[dict], ytd: dict) -> dict:
    """Assembles the final payload from ordered history records and the ytd block."""
    first_date, last_date = date_range(records)
    return {
        "meta": {
            "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),  # noqa: UP017
            "source": "FRED",
            "change_unit": "percent",
            "series_count": 1,
            "year_count": len(records),
            "first_date": first_date,
            "last_date": last_date,
        },
        "series": {
            cfg["series_id"]: {
                "name": cfg["name"],
                "prefix": cfg["prefix"],
                "history": records,
                "ytd": ytd,
            }
        },
    }


def build_payload(key: str, cfg: dict, observations: list[dict]) -> dict | None:
    """Builds the full JSON payload from full history (bootstrap)."""
    years = group_by_year(observations)
    if not years:
        return None

    history = build_history(years)
    records = [history[key] for key in sorted(history, key=int)]
    ytd = build_ytd(years, history)
    return build_payload_from(cfg, records, ytd)


def load_existing_payload(path: str) -> dict | None:
    """Reads a previous JSON file. Returns None when it is absent or unreadable."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as e:
        print(f"[!] Cannot read previous data at {path}: {e}")
        return None
    return payload if isinstance(payload, dict) else None


def update_payload(existing: dict, cfg: dict, observations: list[dict]) -> dict:
    """Updates only the current and previous UTC year. Other years stay unchanged."""
    series_id = cfg["series_id"]
    existing_records = existing["series"][series_id].get("history", [])
    stored = {str(record["year"]): record for record in existing_records}

    fresh_years = group_by_year(observations)
    fresh_records = build_history(fresh_years)
    current_year = datetime.now(timezone.utc).year  # noqa: UP017

    # Start from stored records, then overwrite only the two refreshed years.
    merged = dict(stored)
    for year in (current_year, current_year - 1):
        key = str(year)
        if key in fresh_records:
            merged[key] = fresh_records[key]

    records = [merged[key] for key in sorted(merged, key=int)]
    ytd = build_ytd(fresh_years, fresh_records)
    return build_payload_from(cfg, records, ytd)


def _scalar(value: object) -> str:
    """Renders a scalar value as JSON."""
    return json.dumps(value, ensure_ascii=False)


def _inline_object(record: dict) -> str:
    """Renders a record as a single line, like the reference layout."""
    items = ", ".join(
        f"{json.dumps(k, ensure_ascii=False)}: {_scalar(v)}" for k, v in record.items()
    )
    return "{ " + items + " }"


def _format(value: object, depth: int) -> str:
    """Formats a value with 1-space indent and inline list records."""
    inner_pad = " " * (depth + 1)
    close_pad = " " * depth
    if isinstance(value, dict):
        if not value:
            return "{}"
        lines = [
            f"{inner_pad}{json.dumps(k, ensure_ascii=False)}: {_format(v, depth + 1)}"
            for k, v in value.items()
        ]
        return "{\n" + ",\n".join(lines) + "\n" + close_pad + "}"
    if isinstance(value, list):
        if not value:
            return "[]"
        lines = []
        for item in value:
            if isinstance(item, dict):
                lines.append(inner_pad + _inline_object(item))
            else:
                lines.append(inner_pad + _format(item, depth + 1))
        return "[\n" + ",\n".join(lines) + "\n" + close_pad + "]"
    return _scalar(value)


def write_json(payload: dict, path: str) -> None:
    """Writes the payload in the reference layout: 1-space indent, inline records."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(_format(payload, 0))
        handle.write("\n")


if __name__ == "__main__":
    print("======================================================================")
    print("                      EZ-FRED ANNUAL FETCH RUN")
    print("======================================================================")

    fetcher = FredEconFetch()
    if not fetcher.api_key:
        print("[!] Critical: FRED API key missing. Set FRED_API_KEY or add Script/fred_key.py.")
        sys.exit(1)

    failed = False
    current_year = datetime.now(timezone.utc).year  # noqa: UP017
    for key, cfg in FRED_ANNUAL_CONFIG.items():
        series_id = cfg["series_id"]
        path = os.path.join(DATA_DIR, f"{key}.json")

        existing = load_existing_payload(path)
        has_history = bool(
            existing and existing.get("series", {}).get(series_id, {}).get("history")
        )
        start_date = window_start(current_year) if has_history else HISTORY_START

        time.sleep(0.5)
        observations = fetch_observations(fetcher, series_id, start_date)

        if has_history:
            payload = update_payload(existing, cfg, observations) if observations else None
            mode = "incremental"
        else:
            payload = build_payload(key, cfg, observations) if observations else None
            mode = "bootstrap"

        if payload is None:
            failed = True
            kept = " (previous file kept)" if os.path.exists(path) else ""
            print(f"  [!] {series_id}: no data after retries{kept}")
            continue

        write_json(payload, path)
        meta = payload["meta"]
        ytd = payload["series"][series_id]["ytd"]
        print(f"  [{key}] {series_id} ({mode}): {meta['year_count']} years, "
              f"{meta['first_date']} to {meta['last_date']} -> {key}.json")
        print(f"      YTD {ytd['year']}: {ytd['change']}")

    print(f"[*] Files written to   : {DATA_DIR}")
    print("======================================================================")

    if failed:
        sys.exit(1)

