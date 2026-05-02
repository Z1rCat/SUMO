from __future__ import annotations

import csv
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone as dt_timezone, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from src.data.simple_frame import SimpleDataFrame

try:
    import pandas as pd  # type: ignore
except ImportError:  # pragma: no cover - depends on local environment
    pd = None  # type: ignore


REQUIRED_FIELDS = {
    "record_id",
    "device_id",
    "plate_no",
    "pass_time",
    "direction",
    "confidence",
    "lon",
    "lat",
}

PLATE_RE = re.compile(r"^[A-Z0-9\u4e00-\u9fff-]{5,12}$")


@dataclass
class CleaningResult:
    data: Any
    report: dict[str, Any]


def _read_rows(path: str | Path) -> list[dict[str, Any]]:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Pass records file not found: {p}")
    if p.suffix.lower() == ".json":
        data = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data = data.get("records", [])
        if not isinstance(data, list):
            raise ValueError(f"JSON pass records must be a list or contain records list: {p}")
        return [dict(r) for r in data]
    with p.open("r", newline="", encoding="utf-8-sig") as f:
        return [dict(r) for r in csv.DictReader(f)]


def _make_frame(rows: list[dict[str, Any]]) -> Any:
    if pd is not None:
        return pd.DataFrame(rows)
    return SimpleDataFrame(rows)


def _parse_time(value: Any, timezone: str) -> str | None:
    if value in (None, ""):
        return None
    try:
        tz = ZoneInfo(timezone)
    except ZoneInfoNotFoundError:
        if timezone in {"Asia/Shanghai", "Asia/Chongqing", "UTC+08:00", "+08:00"}:
            tz = dt_timezone(timedelta(hours=8))
        elif timezone.upper() in {"UTC", "Z"}:
            tz = dt_timezone.utc
        else:
            raise ValueError(f"Unknown timezone and tzdata is unavailable: {timezone}")
    text = str(value).strip()
    try:
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=tz)
        else:
            dt = dt.astimezone(tz)
        return dt.replace(microsecond=0).isoformat()
    except Exception:
        return None


def _normalize_plate(value: Any) -> str:
    return str(value or "").strip().replace(" ", "").upper()


def _as_float(value: Any, field: str, record_id: Any) -> float:
    try:
        return float(value)
    except Exception as exc:
        raise ValueError(f"Invalid numeric field {field} for record_id={record_id}: {value!r}") from exc


def clean_pass_records(
    records_path: str | Path | None = None,
    *,
    timezone: str = "Asia/Shanghai",
    conf_min: float = 0.80,
    dedup_sec: int = 30,
    output_dir: str | Path | None = None,
    records: list[dict[str, Any]] | None = None,
) -> CleaningResult:
    """Validate, normalize, filter and deduplicate plate pass records."""
    raw_rows = [dict(r) for r in records] if records is not None else _read_rows(records_path or "")
    raw_count = len(raw_rows)
    if raw_rows:
        missing = sorted(REQUIRED_FIELDS - set(raw_rows[0].keys()))
        if missing:
            raise ValueError(f"Pass records missing required fields: {missing}")

    report = {
        "raw_count": raw_count,
        "valid_count": 0,
        "bad_plate_count": 0,
        "low_confidence_count": 0,
        "dedup_drop_count": 0,
        "time_parse_fail_count": 0,
    }

    valid_rows: list[dict[str, Any]] = []
    for row in raw_rows:
        missing = REQUIRED_FIELDS - set(row.keys())
        if missing:
            raise ValueError(f"Pass record {row.get('record_id')} missing required fields: {sorted(missing)}")
        rid = row.get("record_id")
        pass_time = _parse_time(row.get("pass_time"), timezone)
        if pass_time is None:
            report["time_parse_fail_count"] += 1
            continue

        plate = _normalize_plate(row.get("plate_no"))
        if not PLATE_RE.match(plate):
            report["bad_plate_count"] += 1
            continue

        conf = _as_float(row.get("confidence"), "confidence", rid)
        if conf < conf_min:
            report["low_confidence_count"] += 1
            continue

        clean = dict(row)
        clean["plate_no"] = plate
        clean["pass_time"] = pass_time
        clean["confidence"] = conf
        clean["lon"] = _as_float(row.get("lon"), "lon", rid)
        clean["lat"] = _as_float(row.get("lat"), "lat", rid)
        clean["device_id"] = str(row.get("device_id"))
        clean["direction"] = str(row.get("direction")).strip().upper()
        valid_rows.append(clean)

    valid_rows.sort(key=lambda r: (r["device_id"], r["plate_no"], r["direction"], r["pass_time"]))
    kept: list[dict[str, Any]] = []
    last_seen: dict[tuple[str, str, str], datetime] = {}
    for row in valid_rows:
        key = (row["device_id"], row["plate_no"], row["direction"])
        dt = datetime.fromisoformat(row["pass_time"])
        prev = last_seen.get(key)
        if prev is not None and (dt - prev).total_seconds() <= dedup_sec:
            report["dedup_drop_count"] += 1
            continue
        kept.append(row)
        last_seen[key] = dt

    kept.sort(key=lambda r: r["pass_time"])
    report["valid_count"] = len(kept)
    frame = _make_frame(kept)

    if output_dir is not None:
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        (out / "cleaning_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        with (out / "cleaning_report.csv").open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(report.keys()))
            writer.writeheader()
            writer.writerow(report)
        if hasattr(frame, "to_csv"):
            frame.to_csv(out / "clean_pass_records.csv", index=False)

    return CleaningResult(data=frame, report=report)
