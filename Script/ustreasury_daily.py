"""US Treasury daily yield fetch for Ez-Fred.

Writes one JSON file per series in Data/ustreasuries/<series_id>.json.
Each file holds a compact history array of [date, value] pairs, sorted by date.
Bootstrap fetches full history. Later runs fetch from the last stored date
and merge new entries, so old entries stay unchanged.
Placeholders (empty and DOT values) are dropped.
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

from config import FRED_SERIES_CONFIG
from runfred import DATA_DIR, FredEconFetch

HISTORY_START = "1900-01-01"
OUTPUT_SUBDIR = "ustreasuries"


def fetch_observations(
    fetcher: FredEconFetch, series_id: str, start_date: str
) -> list[dict] | None:
    """Fetches observations for one series from start_date in a single request."""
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


def parse_observations(observations: list[dict]) -> list[list]:
    """Converts observations to sorted [date, value] pairs. Drops placeholders."""
    pairs: list[list] = []
    for obs in observations:
        value_str = obs.get("value", "")
        if value_str in ("", "."):
            continue
        try:
            value = float(value_str)
        except ValueError:
            continue
        pairs.append([obs["date"], value])
    pairs.sort(key=lambda pair: pair[0])
    return pairs


def load_existing_history(path: str) -> list[list] | None:
    """Reads a previous series file and returns its history. None when absent."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as e:
        print(f"[!] Cannot read previous data at {path}: {e}")
        return None
    history = payload.get("history") if isinstance(payload, dict) else None
    return history if isinstance(history, list) else None


def merge_history(existing: list[list], fresh: list[list]) -> list[list]:
    """Merges old and new pairs by date. Fresh values win on a shared date."""
    merged: dict[str, float] = {pair[0]: pair[1] for pair in existing}
    for pair in fresh:
        merged[pair[0]] = pair[1]
    return [[date, merged[date]] for date in sorted(merged)]


def build_payload(series_id: str, name: str, pairs: list[list]) -> dict:
    """Builds the JSON payload for one series."""
    return {
        "meta": {
            "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),  # noqa: UP017
            "source": "FRED",
            "series_id": series_id,
            "name": name,
            "unit": "percent",
            "count": len(pairs),
            "first_date": pairs[0][0],
            "last_date": pairs[-1][0],
            "columns": ["date", "value"],
        },
        "history": pairs,
    }


def _scalar(value: object) -> str:
    """Renders a scalar value as JSON."""
    return json.dumps(value, ensure_ascii=False)


def _is_pair(value: object) -> bool:
    """True when the value is a flat list of scalars."""
    return isinstance(value, list) and value and all(
        not isinstance(item, (dict, list)) for item in value
    )


def _pair_text(pair: list) -> str:
    """Renders a compact pair on one line."""
    return "[ " + ", ".join(_scalar(item) for item in pair) + " ]"


def _format(value: object, depth: int) -> str:
    """Formats a value with 1-space indent and inline pairs."""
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
        if _is_pair(value):
            return _pair_text(value)
        if not value:
            return "[]"
        lines = []
        for item in value:
            if _is_pair(item):
                lines.append(inner_pad + _pair_text(item))
            else:
                lines.append(inner_pad + _format(item, depth + 1))
        return "[\n" + ",\n".join(lines) + "\n" + close_pad + "]"
    return _scalar(value)


def write_json(payload: dict, path: str) -> None:
    """Writes the payload in the compact layout: 1-space indent, inline pairs."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(_format(payload, 0))
        handle.write("\n")


if __name__ == "__main__":
    print("======================================================================")
    print("               EZ-FRED US TREASURY DAILY FETCH RUN")
    print("======================================================================")

    fetcher = FredEconFetch()
    if not fetcher.api_key:
        print("[!] Critical: FRED API key missing. Set FRED_API_KEY or add Script/fred_key.py.")
        sys.exit(1)

    out_dir = os.path.join(DATA_DIR, OUTPUT_SUBDIR)
    series_group = FRED_SERIES_CONFIG["ustreasuries"]["series"]
    failed = False

    for series_id, cfg in series_group.items():
        path = os.path.join(out_dir, f"{series_id}.json")
        existing = load_existing_history(path)
        has_history = bool(existing)

        start_date = existing[-1][0] if has_history else HISTORY_START
        mode = "incremental" if has_history else "bootstrap"

        time.sleep(0.5)
        observations = fetch_observations(fetcher, series_id, start_date)
        pairs = parse_observations(observations) if observations else []

        if observations is None or (not pairs and not has_history):
            failed = True
            kept = " (previous file kept)" if os.path.exists(path) else ""
            print(f"  [!] {series_id}: no data after retries{kept}")
            continue

        merged = merge_history(existing, pairs) if has_history else pairs
        payload = build_payload(series_id, cfg["name"], merged)
        write_json(payload, path)

        meta = payload["meta"]
        added = len(merged) - len(existing) if has_history else len(merged)
        print(f"  [{mode}] {series_id}: {meta['count']} entries, +{added} new, "
              f"{meta['first_date']} to {meta['last_date']} -> {OUTPUT_SUBDIR}/{series_id}.json")

    print(f"[*] Files written to   : {out_dir}")
    print("======================================================================")

    if failed:
        sys.exit(1)
