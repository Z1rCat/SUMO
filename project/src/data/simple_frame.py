from __future__ import annotations

import csv
from pathlib import Path
from typing import Any, Iterable


class SimpleDataFrame:
    """Small table facade used when pandas is not installed.

    It intentionally implements only the methods used by this project. If
    pandas is available, the cleaner returns a real pandas DataFrame instead.
    """

    def __init__(self, rows: Iterable[dict[str, Any]]):
        self.rows = [dict(r) for r in rows]
        cols: list[str] = []
        for row in self.rows:
            for key in row:
                if key not in cols:
                    cols.append(key)
        self.columns = cols

    def __len__(self) -> int:
        return len(self.rows)

    def __iter__(self):
        return iter(self.rows)

    def to_dict(self, orient: str = "records") -> list[dict[str, Any]]:
        if orient != "records":
            raise ValueError("SimpleDataFrame only supports orient='records'")
        return [dict(r) for r in self.rows]

    def to_csv(self, path: str | Path, index: bool = False) -> None:
        del index
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=self.columns)
            writer.writeheader()
            for row in self.rows:
                writer.writerow(row)


def rows_from_table(table: Any) -> list[dict[str, Any]]:
    if hasattr(table, "to_dict"):
        return [dict(r) for r in table.to_dict(orient="records")]
    if isinstance(table, SimpleDataFrame):
        return table.to_dict("records")
    return [dict(r) for r in table]

