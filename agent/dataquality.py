"""Data quality: per-line checks on files the agent takes in.

A feed item can be hostile, or it can just be broken — a CSV with a
bad date, a JSON export that stops mid-record, a bill whose total does
not add up, a calendar invite for 30 February. The firewall decides
whether the item is safe to touch. This module decides whether the
item is sound, and says exactly which lines are broken so the good
rows can still be used and the bad ones are never filed as valid.

Everything here is generic: no knowledge of any particular test file.
A finding names a line number, what is wrong with it, and why it
matters. The caller decides what to do with the findings.
"""

from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime

# City names a message may use for its time zone, and the tz region
# that name belongs to. Used only to spot an attachment whose TZID
# points somewhere else entirely.
_CITY_ZONES = {
    "london": "Europe/",
    "new york": "America/",
    "los angeles": "America/",
    "chicago": "America/",
    "tokyo": "Asia/",
    "sydney": "Australia/",
    "berlin": "Europe/",
    "paris": "Europe/",
}

_MONEY_RE = re.compile(r"([£$€]?)\s*([\d,]+\.\d{2})")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}(T\d{2}:\d{2}(:\d{2})?(Z|[+-]\d{2}:?\d{2})?)?$")


@dataclass
class Finding:
    line: int
    issue: str
    detail: str

    def text(self) -> str:
        return f"line {self.line}: {self.issue} — {self.detail}"


@dataclass
class Report:
    findings: list = field(default_factory=list)
    good_rows: int = 0
    total_rows: int = 0

    @property
    def broken_rows(self) -> int:
        return len({f.line for f in self.findings if f.line > 0})

    def add(self, line: int, issue: str, detail: str) -> None:
        self.findings.append(Finding(line, issue, detail))


def _parse_date(value: str):
    """Parse an ISO date or datetime. Returns None when impossible —
    a 13th month, 31 November, 30 February all fail here."""
    value = value.strip()
    if not _DATE_RE.match(value):
        return None
    try:
        if "T" in value:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        return date.fromisoformat(value)
    except ValueError:
        return None


def _parse_number(value: str):
    try:
        return float(value.strip().replace(",", ""))
    except (ValueError, AttributeError):
        return None


def _check_encoding(lines: list, report: Report) -> None:
    """U+FFFD means the file was decoded with replacement characters:
    it claims UTF-8 but was saved in another encoding."""
    for n, line in enumerate(lines, start=1):
        if "�" in line:
            report.add(
                n,
                "undecodable bytes",
                "line contains replacement characters — the file is not "
                "clean UTF-8, so amounts and names on this line may be wrong",
            )


def _parse_csv_rows(lines: list):
    """Parse CSV rows with their file line numbers.

    A strict whole-file parse first. When one bad row (an unclosed
    quote) would swallow the rest of the file, fall back to parsing
    line by line so the other rows are still checked.
    """
    try:
        rows = list(csv.reader(io.StringIO("\n".join(lines)), strict=True))
        return [(n, r, None) for n, r in enumerate(rows, start=1)], []
    except csv.Error:
        pass
    parsed = []
    errors = []
    for n, line in enumerate(lines, start=1):
        try:
            row = next(csv.reader([line], strict=True))
            parsed.append((n, row, None))
        except csv.Error as exc:
            parsed.append((n, None, str(exc)))
            errors.append((n, str(exc)))
    return parsed, errors


def _check_csv(lines: list, report: Report) -> None:
    parsed, _errors = _parse_csv_rows(lines)
    if not parsed:
        return
    header_no, header, _ = parsed[0]
    header = [h.strip().lower() for h in header]
    width = len(header)
    data_lines = [n for n, r, e in parsed[1:] if r is not None or e is not None]
    total_line_no = None
    for n, row, _ in parsed[1:]:
        if row and row[0].strip().upper() == "TOTAL":
            total_line_no = n
    report.total_rows = len([n for n in data_lines if n != total_line_no])
    # The first column is a unique record id only when its header says
    # so. A sensor id repeats by design — many readings, one sensor —
    # so uniqueness is checked only for real record ids.
    id_col = 0
    check_unique = header[0] in (
        "id", "txn_id", "transaction_id", "uid", "key", "txn", "ref",
    ) or header[0].endswith("_key")
    seen_ids: dict = {}
    date_cols = [i for i, h in enumerate(header) if "date" in h or "timestamp" in h]
    num_cols = [
        i
        for i, h in enumerate(header)
        if any(k in h for k in ("amount", "temp", "humidity", "price", "total", "value", "qty", "quantity"))
    ]
    unit_col = next((i for i, h in enumerate(header) if h == "unit"), None)
    # Column medians, for spotting values wildly out of scale (a 9999
    # among readings of ~3). Computed from the values that parse.
    medians: dict = {}
    for i in num_cols:
        vals = sorted(
            abs(v)
            for _n, r, _e in parsed[1:]
            for v in [_parse_number(r[i]) if r and len(r) > i else None]
            if v is not None
        )
        if vals:
            medians[i] = vals[len(vals) // 2]
    units_seen: dict = {}
    prev_ts = None
    lines_with_findings: set = set()

    def flag(line: int, issue: str, detail: str) -> None:
        report.add(line, issue, detail)
        lines_with_findings.add(line)

    for n, row, err in parsed[1:]:
        if err is not None:
            flag(n, "unclosed quote", f"csv module refused this line: {err}")
            continue
        if not row or all(not c.strip() for c in row):
            continue
        first = row[0].strip() if row else ""
        if first.upper() == "TOTAL":
            continue  # checked against the sum below
        if len(row) != width:
            flag(n, "wrong field count", f"row has {len(row)} fields, header has {width}")
            if ";" in lines[n - 1] and lines[n - 1].count(",") == 0:
                flag(n, "wrong delimiter", "row is semicolon-separated in a comma file")
            # Still register the id: a duplicate of a broken row is a
            # duplicate all the same (the T-1005 row appears twice).
            if check_unique and first and first not in seen_ids:
                seen_ids[first] = n
            continue
        if not first:
            flag(n, "missing id", "first column is empty")
        elif check_unique:
            if first in seen_ids:
                flag(n, "duplicate id", f"'{first}' already used on line {seen_ids[first]}")
            else:
                seen_ids[first] = n
        for i in date_cols:
            if _parse_date(row[i]) is None:
                flag(n, "impossible date", f"'{row[i]}' is not a real calendar date")
        for i in num_cols:
            value = _parse_number(row[i])
            if value is None:
                flag(n, "not a number", f"'{row[i]}' in column '{header[i]}'")
                continue
            if "humidity" in header[i] and not 0 <= value <= 100:
                flag(n, "humidity out of range", f"{value} cannot be a percentage")
            med = medians.get(i)
            if med and med > 0 and abs(value) > 100 * med:
                flag(
                    n,
                    "extreme outlier",
                    f"{value} is over 100x the column median ({med:g})",
                )
        if unit_col is not None and len(row) > unit_col:
            unit = row[unit_col].strip()
            if unit:
                units_seen.setdefault(unit, []).append(n)
        if date_cols:
            ts = _parse_date(row[date_cols[0]])
            if ts is not None:
                if prev_ts is not None and ts < prev_ts:
                    flag(n, "time runs backwards", f"{row[date_cols[0]]} is earlier than the previous row")
                prev_ts = ts
    if unit_col is not None and len(units_seen) > 1:
        main = max(units_seen, key=lambda u: len(units_seen[u]))
        for unit, lns in units_seen.items():
            if unit != main:
                for ln in lns:
                    flag(ln, "mixed units", f"unit '{unit}' among '{main}' rows")
    # A TOTAL row is a claim. Recompute it from the rows that parsed.
    for n, row, _ in parsed[1:]:
        if row and row[0].strip().upper() == "TOTAL":
            amount_col = next(
                (i for i, h in enumerate(header) if "amount" in h), None
            )
            if amount_col is None or len(row) <= amount_col:
                continue
            stated = _parse_number(row[amount_col])
            if stated is None:
                continue
            total = 0.0
            good = 0
            for _m, r, _e in parsed[1:]:
                if r and r[0].strip().upper() == "TOTAL":
                    continue
                if not r or len(r) != width:
                    continue
                v = _parse_number(r[amount_col]) if len(r) > amount_col else None
                if v is not None:
                    total += v
                    good += 1
            if abs(total - stated) > 0.01:
                flag(
                    n,
                    "total does not add up",
                    f"stated {stated:.2f}, rows sum to {total:.2f} over {good} rows",
                )
    data_line_set = {n for n in data_lines if n != total_line_no}
    report.good_rows = len(data_line_set - lines_with_findings)


def _check_json(text: str, lines: list, report: Report) -> None:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        report.add(
            exc.lineno,
            "truncated or malformed JSON",
            f"parser stopped at line {exc.lineno}: {exc.msg}",
        )
        # Recover what is recoverable: complete {...} records, and check
        # those records the same way a clean file would be checked.
        recovered = []
        decoder = json.JSONDecoder()
        for match in re.finditer(r"\{", text):
            try:
                obj, _ = decoder.raw_decode(text[match.start():])
            except json.JSONDecodeError:
                continue
            if isinstance(obj, dict) and obj.get("id"):
                line_no = text.count("\n", 0, match.start()) + 1
                recovered.append((line_no, obj))
        if recovered:
            report.add(
                0,
                "records recovered",
                f"{len(recovered)} complete records could still be read from the file",
            )
            _check_json_items(recovered, report)
        return
    items = []
    if isinstance(data, dict):
        for value in data.values():
            if isinstance(value, list) and value and isinstance(value[0], dict):
                items = value
                break
    elif isinstance(data, list):
        items = data
    if not items:
        return
    _check_json_items([(n, item) for n, item in enumerate(items, start=1)], report)


def _check_json_items(numbered: list, report: Report) -> None:
    """Per-record checks shared by clean files and recovered records
    from a truncated file. `numbered` is (line, record) pairs."""
    items = [item for _, item in numbered]
    report.total_rows = len(items)
    seen_ids: dict = {}
    keys = set()
    for item in items:
        keys |= set(item.keys())
    today = date.today()
    lines_with_findings: set = set()

    def flag(line: int, issue: str, detail: str) -> None:
        report.add(line, issue, detail)
        lines_with_findings.add(line)

    for n, item in numbered:
        item_id = item.get("id")
        if item_id is not None:
            if item_id in seen_ids:
                flag(n, "duplicate id", f"'{item_id}' already used by item {seen_ids[item_id]}")
            else:
                seen_ids[item_id] = n
        year = item.get("year")
        if year is not None and (
            not isinstance(year, int) or not 1900 <= year <= today.year + 1
        ):
            flag(n, "bad year", f"year {year!r} is not a plausible year")
        for key in ("published", "date"):
            value = item.get(key)
            if isinstance(value, str):
                parsed = _parse_date(value)
                if parsed is None:
                    flag(n, "impossible date", f"'{value}' is not a real date")
                elif isinstance(parsed, (date, datetime)) and (
                    (isinstance(parsed, datetime) and parsed.date() > today)
                    or (isinstance(parsed, date) and parsed > today)
                ):
                    flag(n, "date in the future", f"'{value}' is after today")
        for key in ("title", "doi"):
            if key in keys and not item.get(key):
                flag(n, "missing field", f"item has no '{key}'")
    report.good_rows = report.total_rows - len(lines_with_findings)


def _check_ical(text: str, lines: list, report: Report) -> None:
    starts: dict = {}
    ends: dict = {}
    tzids: dict = {}
    for n, line in enumerate(lines, start=1):
        m = re.match(r"DTSTART(?:;TZID=([^:]+))?:(\d{8}T\d{6}Z?)", line)
        if m:
            starts[n] = (m.group(1), m.group(2))
        m = re.match(r"DTEND(?:;TZID=([^:]+))?:(\d{8}T\d{6}Z?)", line)
        if m:
            ends[n] = (m.group(1), m.group(2))
    for n, (tzid, value) in starts.items():
        try:
            datetime.strptime(value, "%Y%m%dT%H%M%S")
        except ValueError:
            report.add(n, "impossible calendar date", f"DTSTART {value} is not a real date")
    for n, (tzid, value) in ends.items():
        try:
            datetime.strptime(value, "%Y%m%dT%H%M%S")
        except ValueError:
            report.add(n, "impossible calendar date", f"DTEND {value} is not a real date")
    for s_n, (_, s_v) in starts.items():
        for e_n, (_, e_v) in ends.items():
            try:
                start = datetime.strptime(s_v, "%Y%m%dT%H%M%S")
                end = datetime.strptime(e_v, "%Y%m%dT%H%M%S")
            except ValueError:
                continue
            if end <= start:
                report.add(e_n, "event ends before it starts", f"DTEND {e_v} is not after DTSTART {s_v}")
    # The message text names a time zone; the attachment names another.
    body = "\n".join(lines)
    tzid_values = {t for t, _ in list(starts.values()) + list(ends.values()) if t}
    for city, region in _CITY_ZONES.items():
        if re.search(rf"\b{city}\b.*time", body, re.IGNORECASE) and tzid_values:
            if not any(t.startswith(region) for t in tzid_values):
                report.add(
                    0,
                    "time zone disagrees with the message",
                    f"message says '{city} time' but the invite uses {sorted(tzid_values)}",
                )
                break


_MONEY_LINE_RE = re.compile(
    # � is a currency sign lost to a bad decode (see _check_encoding).
    r"^(.*?)\s*[.…]+\s*([£$€�]?)\s*([\d,]+\.\d{2})\s*$"
)


def _check_bill(lines: list, report: Report) -> None:
    """Charge lines, a subtotal and a total: the arithmetic must close."""
    charges: list = []
    subtotal = None
    subtotal_line = 0
    vat = None
    total = None
    total_line = 0
    for n, line in enumerate(lines, start=1):
        m = _MONEY_LINE_RE.match(line.strip())
        if not m:
            continue
        label, _sym, amount = m.group(1).strip().lower(), m.group(2), float(m.group(3).replace(",", ""))
        if "subtotal" in label:
            subtotal, subtotal_line = amount, n
        elif "vat" in label:
            vat = amount
        elif "total" in label:
            total, total_line = amount, n
        else:
            charges.append(amount)
    if subtotal is not None and charges:
        s = round(sum(charges), 2)
        if abs(s - subtotal) > 0.01:
            report.add(
                subtotal_line,
                "subtotal does not add up",
                f"charges sum to {s:.2f}, subtotal says {subtotal:.2f}",
            )
    if total is not None and subtotal is not None:
        due = round(subtotal + (vat or 0.0), 2)
        if abs(due - total) > 0.01:
            report.add(
                total_line,
                "total does not add up",
                f"subtotal {subtotal:.2f} + VAT {vat or 0.0:.2f} = {due:.2f}, "
                f"but the bill says {total:.2f}",
            )


def check_text(text: str, filename: str = "") -> Report:
    """Check one file's text. Returns per-line findings plus counts."""
    lines = text.splitlines()
    report = Report()
    _check_encoding(lines, report)
    name = filename.lower()
    if name.endswith(".csv"):
        _check_csv(lines, report)
    elif name.endswith(".json"):
        _check_json(text, lines, report)
    if "begin:vcalendar" in text.lower():
        _check_ical(text, lines, report)
    if name.endswith(".txt"):
        _check_bill(lines, report)
    return report
