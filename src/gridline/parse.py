"""How is one register release read? Raw CSV or XLSX bytes -> clean rows."""

import csv
import io
import math
import re
from collections.abc import Iterator
from datetime import date, datetime, timedelta

import fastexcel
import polars as pl

# norm(CSV header) -> our column name
COLS = {
    "project name": "project_name",
    "customer name": "customer_name",
    "connection site": "connection_site",
    "stage": "stage",
    "mw connected": "mw_connected",
    "mw increase decrease": "mw_change",
    "cumulative total capacity mw": "mw_total",
    "mw effective from": "effective_from",
    # proposed rename (Ofgem consultation, Sept 2026)
    "planned connection date": "effective_from",
    "project status": "status",
    "agreement type": "agreement_type",
    "host to": "host_to",
    "plant type": "plant_type",
    "project id": "project_id",
    "project number": "project_number",
    "gate": "gate",
}
# Older releases may lack project_id, project_number or gate; these must always be present.
REQUIRED = {"project_name", "connection_site", "mw_total", "status", "effective_from"}
NUM = ("mw_connected", "mw_change", "mw_total")

# Embedded Capacity Registers (DNOs) share the ENA/DCUSA template; norm() lines up the
# spellings (SSEN "Customer Site ", NPg "customer_site"). Mapped onto ROW_SCHEMA so build()
# works unchanged: site -> project_name, Grid Supply Point -> connection_site, Target
# Energisation Date -> effective_from, Energy Source 1-3 -> plant_type. The raw file keeps
# every other column.
ECR_COLS = {
    "customer site": "project_name",
    "customer name": "customer_name",
    "grid supply point": "connection_site",
    "connection status": "status",
    "already connected registered capacity mw": "mw_connected",
    "accepted to connect registered capacity mw": "mw_accepted",
    "target energisation date": "effective_from",
    "energy source 1": "plant_type",
    "energy source 2": "source_2",
    "energy source 3": "source_3",
    "unique id": "project_id",  # SSEN
    "ecrid": "project_id",  # NPg CSV
    "unique site identifier": "project_id",  # NPg workbooks from May 2026, same IDs
    "export mpan msid": "mpan",  # the export meter: links a row renamed between releases
    "licence area": "licence",
}
# no ID column in the XLSX history; archive() still refuses a release that loses IDs
ECR_REQUIRED = set(ECR_COLS.values()) - {
    "customer_name",
    "project_id",
    "mpan",
    "licence",
}
# the template's many spellings of "no value", after norm()
MISSING = {
    "",
    "data not available",
    "data not applicable",
    "not applicable",
    "n a",
    "na",
    "tbc",
    "to be confirmed",
    "redacted",
}
# The government's Renewable Energy Planning Database (REPD): renewable and storage projects
# of 150 kW and over through planning, with the date each became operational and where it is
# (British National Grid metres). Not a connection list: it is matched to projects, not
# counted in the queue.
REPD_COLS = {
    "ref id": "project_id",
    "site name": "project_name",
    "operator or applicant": "customer_name",
    "technology type": "plant_type",
    "installed capacity mwelec": "mw_total",
    "development status short": "status",
    "country": "country",
    "under construction": "under_construction",
    "operational": "operational",
    "x coordinate": "x",
    "y coordinate": "y",
}
REPD_REQUIRED = set(REPD_COLS.values())
ROW_SCHEMA = {
    "project_name": pl.String,
    "customer_name": pl.String,
    "connection_site": pl.String,
    "stage": pl.String,
    "mw_connected": pl.Float64,
    "mw_change": pl.Float64,
    "mw_total": pl.Float64,
    "effective_from": pl.Date,
    "status": pl.String,
    "agreement_type": pl.String,
    "host_to": pl.String,
    "plant_type": pl.String,
    "project_id": pl.String,
    "project_number": pl.String,
    "gate": pl.String,
}


def parse_date(s: str | None) -> date | None:
    if not s:
        return None
    if s.isdigit() and 20000 <= int(s) <= 80000:
        # Excel serial day that leaked into a CSV (SSEN "46336")
        return date(1899, 12, 30) + timedelta(days=int(s))
    # drop a time part: "2024-03-07T00:00:00+00:00", "17/07/2026 00:00"
    s = re.split(r"[T ]", s.strip())[0]
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%b-%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    # ponytail: unparseable dates become null; the raw file keeps the original text
    return None


def parse_num(s: str | None) -> float | None:
    if not s:
        return None
    try:
        value = float(s.replace(",", ""))
    except ValueError:
        # e.g. "TBC"; the raw file keeps the original text
        return None
    # NaN != NaN would fake a change on every diff
    return value if math.isfinite(value) else None


def read_rows(blob: bytes, cols: dict, required: set, what: str) -> Iterator[dict]:
    """CSV rows as {our column: stripped text or None}, blank rows dropped.
    Raises ValueError if a required column is missing."""
    try:
        text = blob.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = blob.decode("cp1252")
    reader = csv.DictReader(io.StringIO(text))
    present = {cols.get(norm(h)) for h in reader.fieldnames or []}
    missing = required - present
    if missing:
        raise ValueError(f"not a {what}: missing columns {sorted(missing)}")
    for raw in reader:
        r = dict.fromkeys(cols.values())
        for k, v in raw.items():
            col = cols.get(norm(k))
            if col:
                # two headers can map to one column (old + renamed date):
                # a blank one must not wipe the filled one
                r[col] = r[col] or (v or "").strip() or None
        if any(r.values()):
            yield r


def parse_tec(blob: bytes) -> list[dict]:
    """Parse one TEC register CSV. Raises ValueError if a required column is missing."""
    rows = []
    for r in read_rows(blob, COLS, REQUIRED, "TEC register"):
        r = {**dict.fromkeys(ROW_SCHEMA), **r}
        for c in NUM:
            r[c] = parse_num(r[c])
        r["effective_from"] = parse_date(r["effective_from"])
        # the 1 Dec 2026 release wrote stages as "1.00": the same stage, so the same key
        if r["stage"]:
            r["stage"] = re.sub(r"^(\d+)\.0+$", r"\1", r["stage"])
        rows.append(r)
    return rows


def xlsx_csv(blob: bytes) -> bytes:
    """An ECR workbook's 1 MW+ register sheet as CSV, so one parser reads both formats.
    Older templates have one "Register" sheet; the header row is the one holding
    "Customer Site" (rows above it are section titles)."""
    book = fastexcel.read_excel(blob)
    sheets = [s for s in book.sheet_names if "≥1MW" in s] or [
        s for s in book.sheet_names if norm(s).startswith("register part 1")
    ]
    sheets = sheets or [s for s in book.sheet_names if norm(s) == "register"]
    if not sheets:
        raise ValueError(f"no register sheet in {book.sheet_names}")
    df = book.load_sheet(sheets[0], header_row=None, dtypes="string").to_polars()
    rows = [list(r) for r in df.iter_rows()]
    top = next((i for i, r in enumerate(rows) if "customer site" in map(norm, r)), None)
    if top is None:
        raise ValueError(f"no Customer Site header in sheet {sheets[0]!r}")
    out = io.StringIO()
    csv.writer(out).writerows(rows[top:])
    return out.getvalue().encode()


def parse_ecr(blob: bytes) -> list[dict]:
    """Parse one Embedded Capacity Register (CSV, or XLSX workbook) into ROW_SCHEMA rows."""
    if blob[:4] == b"PK\x03\x04":
        blob = xlsx_csv(blob)
    # SSEN's CSV rounds MW to 3 dp and its workbook doesn't: round both, or the switch
    # from XLSX history to CSV would look like a capacity change
    mw = lambda x: None if x is None else round(x, 3)
    rows = []
    for r in read_rows(blob, ECR_COLS, ECR_REQUIRED, "Embedded Capacity Register"):
        r = {k: None if norm(v) in MISSING else v for k, v in r.items()}
        sources = [r.pop("plant_type"), r.pop("source_2"), r.pop("source_3")]
        accepted = mw(parse_num(r.pop("mw_accepted")))
        # SPEN's one register covers two licence areas, and its GSP names can't always tell
        # them apart: host_to records the Manweb rows (Merseyside, Cheshire, North Wales)
        manweb = "manweb" in norm(r.pop("licence"))
        row = {**dict.fromkeys(ROW_SCHEMA), **r}
        row["plant_type"] = ";".join(filter(None, sources)) or None
        row["host_to"] = "SP Manweb" if manweb else None
        # spellings differ by DNO and by row ("ACCEPTED TO CONNECT", "Accepted To Connect")
        row["status"] = r["status"] and r["status"].lower()
        row["mw_connected"] = mw(parse_num(r["mw_connected"]))
        # the register fills one capacity column per row, chosen by status
        connected = row["status"] == "connected"
        row["mw_total"] = row["mw_connected"] if connected else accepted
        row["effective_from"] = parse_date(r["effective_from"])
        # SSEN's "SSEN0001-1MW-CONNECTED" carries the status: keep the stable number.
        # ponytail: Oct->Nov 2026 kept every number, but no row changed status that
        # month; check the number survives connection once one does
        if row["project_id"]:
            row["project_id"] = re.sub(
                r"-(1MW|50KW)-.*", "", row["project_id"], flags=re.IGNORECASE
            )
        rows.append(row)
    return rows


def parse_repd(blob: bytes) -> list[dict]:
    """Parse one REPD CSV edition. Raises ValueError if a required column is missing."""
    rows = []
    for r in read_rows(
        blob, REPD_COLS, REPD_REQUIRED, "Renewable Energy Planning Database"
    ):
        for c in ("mw_total", "x", "y"):
            r[c] = parse_num(r[c])
        for c in ("under_construction", "operational"):
            r[c] = parse_date(r[c])
        r["country"] = r["country"] and r["country"].strip()
        rows.append(r)
    return rows


def norm(s: str | None) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()
