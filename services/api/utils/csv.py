"""CSV files that are safe to open in a spreadsheet."""
import csv
import io
from collections.abc import Iterable


def write_csv(columns: list[str], rows: Iterable[dict]) -> str:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(columns)
    for row in rows:
        # A leading quote stops spreadsheets from running someone's text as a formula.
        writer.writerow([f"'{v}" if isinstance(v, str) and v[:1] in "=+-@\t\r" and v else v for v in (row[c] for c in columns)])
    return out.getvalue()
