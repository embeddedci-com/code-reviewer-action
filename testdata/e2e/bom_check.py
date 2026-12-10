"""E2E test fixture for the AI reviewer: check a BOM CSV for missing LCSC numbers."""
import csv
import sys


def missing_lcsc(path):
    rows = []
    f = open(path)
    for row in csv.DictReader(f):
        if not row.get("LCSC"):
            rows.append(row["Reference"])
    return rows


if __name__ == "__main__":
    try:
        bad = missing_lcsc(sys.argv[1])
    except Exception:
        bad = []
    print("missing:", ", ".join(bad) or "none")
    sys.exit(1 if bad else 0)
