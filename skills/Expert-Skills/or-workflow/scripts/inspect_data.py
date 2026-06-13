#!/usr/bin/env python3
"""Preview optimization data schemas without loading large delimited files."""

from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path
from typing import Any, Iterable


SUPPORTED = {".csv", ".tsv", ".json", ".jsonl", ".ndjson"}


def truncate_value(value: Any, max_chars: int, depth: int = 0) -> Any:
    if depth >= 3:
        return "<nested value omitted>"
    if isinstance(value, str):
        return value if len(value) <= max_chars else value[:max_chars] + "..."
    if isinstance(value, list):
        items = [
            truncate_value(item, max_chars, depth + 1) for item in value[:20]
        ]
        if len(value) > 20:
            items.append(f"<{len(value) - 20} more items>")
        return items
    if isinstance(value, dict):
        items = list(value.items())
        result = {
            str(key): truncate_value(item, max_chars, depth + 1)
            for key, item in items[:50]
        }
        if len(items) > 50:
            result["<omitted>"] = f"{len(items) - 50} more keys"
        return result
    return value


def scalar_type(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int):
        return "int"
    if isinstance(value, float):
        return "float"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return type(value).__name__


def merge_types(values: Iterable[Any]) -> str:
    types = sorted({scalar_type(value) for value in values})
    return "|".join(types) if types else "unknown"


def preview_delimited(path: Path, rows: int, count_rows: bool) -> dict:
    delimiter = "\t" if path.suffix.lower() == ".tsv" else ","
    sample: list[dict[str, str]] = []
    total_rows = 0
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, delimiter=delimiter)
        columns = reader.fieldnames or []
        if rows == 0 and not count_rows:
            return {
                "format": path.suffix.lower().lstrip("."),
                "columns": columns,
                "sample_types": {column: "unknown" for column in columns},
                "sample_rows": [],
                "row_count": None,
                "row_count_note": "not counted; pass --count-rows",
            }
        for row in reader:
            total_rows += 1
            if len(sample) < rows:
                sample.append(dict(row))
            if not count_rows and len(sample) >= rows:
                break
    column_types = {
        column: merge_types(
            infer_text_value(sample_row.get(column)) for sample_row in sample
        )
        for column in columns
    }
    return {
        "format": path.suffix.lower().lstrip("."),
        "columns": columns,
        "sample_types": column_types,
        "sample_rows": sample,
        "row_count": total_rows if count_rows else None,
        "row_count_note": None if count_rows else "not counted; pass --count-rows",
    }


def infer_text_value(value: str | None) -> Any:
    if value is None or value == "":
        return None
    stripped = value.strip()
    lowered = stripped.lower()
    if lowered in {"true", "false"}:
        return lowered == "true"
    if re.fullmatch(r"[+-]?0\d+", stripped):
        return value
    try:
        return int(stripped)
    except ValueError:
        pass
    try:
        return float(stripped)
    except ValueError:
        return value


def preview_json_lines(path: Path, rows: int, count_rows: bool) -> dict:
    sample: list[Any] = []
    total_rows = 0
    if rows == 0 and not count_rows:
        return {
            "format": path.suffix.lower().lstrip("."),
            "columns": [],
            "sample_types": {},
            "sample_rows": [],
            "row_count": None,
            "row_count_note": "not counted; pass --count-rows",
        }
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            total_rows += 1
            if len(sample) < rows:
                try:
                    sample.append(json.loads(line))
                except json.JSONDecodeError as exc:
                    raise ValueError(f"invalid JSON on line {line_number}: {exc}") from exc
            if not count_rows and len(sample) >= rows:
                break
    columns = sorted(
        {key for item in sample if isinstance(item, dict) for key in item}
    )
    return {
        "format": path.suffix.lower().lstrip("."),
        "columns": columns,
        "sample_types": {
            column: merge_types(
                item.get(column) for item in sample if isinstance(item, dict)
            )
            for column in columns
        },
        "sample_rows": sample,
        "row_count": total_rows if count_rows else None,
        "row_count_note": None if count_rows else "not counted; pass --count-rows",
    }


def preview_json(path: Path, rows: int, max_json_bytes: int) -> dict:
    size = path.stat().st_size
    if size > max_json_bytes:
        return {
            "format": "json",
            "columns": [],
            "sample_types": {},
            "sample_rows": [],
            "warning": (
                f"JSON file is {size} bytes, above --max-json-bytes="
                f"{max_json_bytes}; inspect with a targeted streaming parser"
            ),
        }
    with path.open("r", encoding="utf-8") as handle:
        value = json.load(handle)
    if isinstance(value, list):
        sample = value[:rows]
        columns = sorted(
            {key for item in sample if isinstance(item, dict) for key in item}
        )
        return {
            "format": "json-array",
            "columns": columns,
            "sample_types": {
                column: merge_types(
                    item.get(column) for item in sample if isinstance(item, dict)
                )
                for column in columns
            },
            "sample_rows": sample,
            "row_count": len(value),
        }
    if isinstance(value, dict):
        return {
            "format": "json-object",
            "top_level_keys": list(value)[:100],
            "top_level_types": {
                key: scalar_type(item) for key, item in list(value.items())[:100]
            },
            "sample_rows": [value],
        }
    return {
        "format": "json-scalar",
        "sample_rows": [value],
        "sample_types": {"value": scalar_type(value)},
    }


def inspect_file(
    path: Path,
    rows: int,
    count_rows: bool,
    max_json_bytes: int,
    max_cell_chars: int,
) -> dict:
    result = {"path": str(path)}
    try:
        result["size_bytes"] = path.stat().st_size
        suffix = path.suffix.lower()
        if suffix in {".csv", ".tsv"}:
            result.update(preview_delimited(path, rows, count_rows))
        elif suffix in {".jsonl", ".ndjson"}:
            result.update(preview_json_lines(path, rows, count_rows))
        elif suffix == ".json":
            result.update(preview_json(path, rows, max_json_bytes))
        else:
            result["warning"] = f"unsupported format: {suffix or '<none>'}"
    except (OSError, UnicodeError, csv.Error, json.JSONDecodeError, ValueError) as exc:
        result["error"] = str(exc)
    if result.get("sample_rows"):
        result["sample_rows"] = truncate_value(
            result["sample_rows"],
            max_cell_chars,
        )
    return result


def collect_files(paths: list[Path]) -> list[Path]:
    files = []
    for path in paths:
        if path.is_file():
            files.append(path)
        elif path.is_dir():
            files.extend(
                candidate
                for candidate in path.rglob("*")
                if candidate.is_file() and candidate.suffix.lower() in SUPPORTED
            )
        else:
            files.append(path)
    return sorted(set(files), key=lambda item: str(item))


def markdown_report(results: list[dict]) -> str:
    lines = ["# Data Inventory", ""]
    for result in results:
        lines.append(f"## `{result['path']}`")
        lines.append("")
        lines.append(f"- Size: `{result.get('size_bytes', 0)}` bytes")
        if "format" in result:
            lines.append(f"- Format: `{result['format']}`")
        if result.get("row_count") is not None:
            lines.append(f"- Rows: `{result['row_count']}`")
        elif result.get("row_count_note"):
            lines.append(f"- Rows: {result['row_count_note']}")
        if result.get("columns"):
            lines.append("- Columns:")
            for column in result["columns"]:
                inferred = result.get("sample_types", {}).get(column, "unknown")
                lines.append(f"  - `{column}`: `{inferred}`")
        if result.get("top_level_keys"):
            lines.append(
                "- Top-level keys: "
                + ", ".join(f"`{key}`" for key in result["top_level_keys"])
            )
        if result.get("warning"):
            lines.append(f"- Warning: {result['warning']}")
        if result.get("error"):
            lines.append(f"- Error: {result['error']}")
        samples = result.get("sample_rows", [])
        if samples:
            lines.extend(["", "Sample:", "", "```json"])
            lines.append(json.dumps(samples, ensure_ascii=False, indent=2))
            lines.extend(["```", ""])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Preview CSV, TSV, JSON, and JSONL optimization data"
    )
    parser.add_argument("paths", nargs="+", type=Path)
    parser.add_argument("--rows", type=int, default=5)
    parser.add_argument("--count-rows", action="store_true")
    parser.add_argument("--format", choices=("markdown", "json"), default="markdown")
    parser.add_argument("--max-files", type=int, default=200)
    parser.add_argument("--max-json-bytes", type=int, default=10_000_000)
    parser.add_argument("--max-cell-chars", type=int, default=300)
    args = parser.parse_args()
    if args.rows < 0:
        raise SystemExit("--rows must be nonnegative")
    files = collect_files(args.paths)
    if len(files) > args.max_files:
        raise SystemExit(
            f"found {len(files)} supported files; raise --max-files if intentional"
        )
    results = [
        inspect_file(
            path,
            args.rows,
            args.count_rows,
            args.max_json_bytes,
            args.max_cell_chars,
        )
        for path in files
    ]
    if args.format == "json":
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        print(markdown_report(results))
    return 1 if any("error" in result for result in results) else 0


if __name__ == "__main__":
    raise SystemExit(main())
