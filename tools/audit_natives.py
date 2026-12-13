#!/usr/bin/env python3
"""Audit Native constants used by gta6master against a GTA VI Native database.

Usage:
  python tools/audit_natives.py --database C:\\path\\gta6-hash-database-main \
      --output analysis/native-audit-scarlett-1.0.2.1.tsv

The database contains 64-bit Native hashes. The local Scarlett handler table is
read when present, so its Xbox handler and extracted call shape are reported
alongside the database metadata. No hash or signature is changed by this tool.
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from collections import Counter
from pathlib import Path


CONSTANT_RE = re.compile(
    r"(?P<type>std::uint64_t|std::int64_t|uint64_t|int64_t|"
    r"unsigned\s+long\s+long)\s+"
    r"(?P<symbol>k[A-Za-z0-9_]+)\s*=\s*0x(?P<hash>[0-9A-Fa-f]{16})\b"
)

OUTPUT_FIELDS = (
    "hash",
    "symbol",
    "source_file",
    "source_line",
    "usage_count",
    "database_names",
    "database_namespace",
    "database_sources",
    "database_confidence",
    "database_params",
    "database_return",
    "database_ps5_handler",
    "scarlett_name",
    "scarlett_namespace",
    "scarlett_confidence",
    "scarlett_handler_rva",
    "scarlett_params",
    "scarlett_return",
    "audit_status",
)


def read_tsv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream, delimiter="\t"))


def non_placeholder_name(value: str) -> bool:
    return bool(value) and not value.lower().startswith("_0x")


def index_rows(rows: list[dict[str, str]]) -> dict[str, dict[str, str]]:
    indexed: dict[str, dict[str, str]] = {}
    for row in rows:
        key = row.get("hash", "").strip().lower().removeprefix("0x")
        if not re.fullmatch(r"[0-9a-f]{16}", key):
            continue
        if key not in indexed:
            indexed[key] = row
            continue
        # Keep duplicate source names visible without inventing a preferred one.
        current = indexed[key]
        for field in ("names", "namespace", "sources", "confidence"):
            values = {part for part in (current.get(field, "") + " | " + row.get(field, "")).split(" | ") if part}
            current[field] = " | ".join(sorted(values))
    return indexed


def find_constants(repo: Path) -> list[dict[str, str | int]]:
    constants: list[dict[str, str | int]] = []
    source_root = repo / "src"
    for path in sorted(source_root.rglob("*")):
        if path.suffix.lower() not in {".c", ".cc", ".cpp", ".h", ".hpp", ".inc"}:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for match in CONSTANT_RE.finditer(text):
            line = text.count("\n", 0, match.start()) + 1
            constants.append({
                "hash": match.group("hash").lower(),
                "symbol": match.group("symbol"),
                "source_file": path.relative_to(repo).as_posix(),
                "source_line": line,
                "text": text,
            })
    return constants


def audit(repo: Path, database: Path) -> list[dict[str, str | int]]:
    native_path = database / "data" / "natives" / "natives.tsv"
    if not native_path.is_file():
        raise FileNotFoundError(f"Native database not found: {native_path}")

    database_rows = index_rows(read_tsv(native_path))
    local_path = repo / "analysis" / "native-handlers-scarlett-1.0.2.1.tsv"
    local_rows = index_rows(read_tsv(local_path)) if local_path.is_file() else {}
    result: list[dict[str, str | int]] = []

    for item in find_constants(repo):
        key = str(item["hash"])
        database_row = database_rows.get(key, {})
        local_row = local_rows.get(key, {})
        text = str(item["text"])
        symbol = str(item["symbol"])
        usage_count = len(re.findall(rf"\b{re.escape(symbol)}\b", text)) - 1
        database_named = non_placeholder_name(database_row.get("names", ""))
        local_named = non_placeholder_name(local_row.get("name", ""))
        has_signature = bool(database_row.get("params") or local_row.get("parameters"))
        if not database_row and not local_row:
            status = "not-found"
        elif has_signature:
            status = "signature"
        elif database_named or local_named:
            status = "name-only"
        else:
            status = "unnamed"

        result.append({
            "hash": "0x" + key.upper(),
            "symbol": symbol,
            "source_file": item["source_file"],
            "source_line": item["source_line"],
            "usage_count": usage_count,
            "database_names": database_row.get("names", ""),
            "database_namespace": database_row.get("namespace", ""),
            "database_sources": database_row.get("sources", ""),
            "database_confidence": database_row.get("confidence", ""),
            "database_params": database_row.get("params", ""),
            "database_return": database_row.get("return", ""),
            "database_ps5_handler": database_row.get("ps5_handler", ""),
            "scarlett_name": local_row.get("name", ""),
            "scarlett_namespace": local_row.get("namespace", ""),
            "scarlett_confidence": local_row.get("database_confidence", ""),
            "scarlett_handler_rva": local_row.get("image_rva", ""),
            "scarlett_params": local_row.get("parameters", ""),
            "scarlett_return": local_row.get("return_type", ""),
            "audit_status": status,
        })
    return result


def write_rows(rows: list[dict[str, str | int]], output: Path | None) -> None:
    stream = output.open("w", encoding="utf-8", newline="") if output else sys.stdout
    try:
        writer = csv.DictWriter(stream, fieldnames=OUTPUT_FIELDS, delimiter="\t", extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    finally:
        if output:
            stream.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True, type=Path, help="gta6-hash-database-main directory")
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output", type=Path, help="write the TSV report to this path")
    args = parser.parse_args()

    try:
        rows = audit(args.repo.resolve(), args.database.resolve())
    except (OSError, csv.Error, ValueError) as error:
        print(f"audit failed: {error}", file=sys.stderr)
        return 2

    write_rows(rows, args.output)
    counts = Counter(str(row["audit_status"]) for row in rows)
    destination = str(args.output) if args.output else "stdout"
    print(
        f"audited {len(rows)} Native constants: "
        f"signature={counts['signature']}, name-only={counts['name-only']}, "
        f"unnamed={counts['unnamed']}, not-found={counts['not-found']} -> {destination}",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
