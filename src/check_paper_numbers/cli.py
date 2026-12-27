from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from pathlib import Path

from . import __version__
from .core import CANNOT_CHECK, MATCH, NO_MATCH, Claim, check, extract_numbers
from .reader import UnreadableFile, decode, delimiter_of, load

FIELDS = ("label", "published", "sheet", "cells", "operation", "of", "scale", "decimals")
EXAMPLE = Path(__file__).parent / "example"


def read_claims(path) -> list:
    text = decode(Path(path).read_bytes()).replace("\r\n", "\n").replace("\r", "\n")
    rows = list(csv.reader(io.StringIO(text), delimiter=delimiter_of(text)))
    rows = [r for r in rows if any(c.strip() for c in r)]
    if not rows:
        raise UnreadableFile("the list of numbers is empty")
    header = [h.strip().lower() for h in rows[0]]
    missing = [name for name in ("published", "cells") if name not in header]
    if missing:
        raise UnreadableFile("missing column in the list of numbers: " + ", ".join(missing))
    claims = []
    for row in rows[1:]:
        record = {h: v.strip() for h, v in zip(header, row) if h in FIELDS}
        claims.append(Claim(**{"published": "", "cells": "", **record}))
    if not claims:
        raise UnreadableFile("the list of numbers is empty")
    return claims


def result_rows(results):
    for r in results:
        c = r.claim
        yield {"label": c.label, "published": c.published, "sheet": c.sheet, "cells": c.cells,
               "operation": c.operation or "value", "of": c.of, "status": r.status, "recomputed": r.rounded,
               "unrounded": "" if r.computed is None else repr(r.computed), "numbers used": r.n, "notes": r.note_text()}


def print_table(results) -> None:
    rows = list(result_rows(results))
    for row in rows:
        name = row["label"] or f"{row['cells']}"
        line = f"{row['status'].upper():<13} {name}: published {row['published']}"
        if row["recomputed"]:
            line += f", recomputed {row['recomputed']} ({row['operation']} of {row['cells']}"
            line += f", over {row['of']})" if row["of"] else ")"
        print(line)
        if row["notes"]:
            print(f"{'':<13} {row['notes']}")
    total = {s: sum(r.status == s for r in results) for s in (MATCH, NO_MATCH, CANNOT_CHECK)}
    print(f"\n{total[MATCH]} match, {total[NO_MATCH]} no match, {total[CANNOT_CHECK]} cannot check")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="check-paper-numbers",
        description="Check the numbers in a paper against the Excel workbook or CSV behind them.",
        epilog="Exit code: 0 all match, 1 at least one does not match, 3 none is wrong but at least one cannot be checked, 2 usage error.")
    parser.add_argument("spreadsheet", nargs="?", help=".xlsx or .csv file with the source data")
    parser.add_argument("numbers", nargs="?", help="CSV list of published numbers: published, cells, operation, sheet, label, of, scale, decimals")
    parser.add_argument("--decimal", choices=[".", ","], default=".", help="decimal mark used in the paper (default: .)")
    parser.add_argument("--data-decimal", choices=[".", ","], default=".", help="decimal mark used inside a CSV spreadsheet (default: .)")
    parser.add_argument("--out", metavar="FILE", help="also write the results to a CSV file")
    parser.add_argument("--json", action="store_true", help="print the results as JSON")
    parser.add_argument("--example", action="store_true", help="run the published example")
    parser.add_argument("--numbers-in", metavar="TEXT_FILE", help="list the numbers of a pasted passage as a CSV to fill in")
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args(argv)
    try:
        if args.numbers_in:
            writer = csv.writer(sys.stdout, lineterminator="\n")
            writer.writerow(("label", "published", "sheet", "cells", "operation"))
            for number, context in extract_numbers(decode(Path(args.numbers_in).read_bytes()), args.decimal):
                writer.writerow((context, number, "", "", ""))
            return 0
        if args.example:
            args.spreadsheet, args.numbers = EXAMPLE / "figure-3a.csv", EXAMPLE / "numbers.csv"
        if not args.spreadsheet or not args.numbers:
            parser.error("give a spreadsheet and a list of numbers, or use --example")
        workbook = load(args.spreadsheet, args.data_decimal)
        results = [check(workbook, claim, args.decimal) for claim in read_claims(args.numbers)]
        if args.out:
            with open(args.out, "w", newline="", encoding="utf-8-sig") as handle:
                rows = list(result_rows(results))
                writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
    except (OSError, UnreadableFile) as exc:
        print(f"check-paper-numbers: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(list(result_rows(results)), ensure_ascii=False, indent=2))
    else:
        print_table(results)
    statuses = {r.status for r in results}
    return 1 if NO_MATCH in statuses else 3 if CANNOT_CHECK in statuses else 0
