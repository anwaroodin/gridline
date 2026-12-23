"""Where does each register come from, and how is it downloaded?"""

import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import date, datetime
from pathlib import Path

from gridline.parse import parse_ecr, parse_repd, parse_tec

CKAN = "https://api.neso.energy/api/3/action/package_show?id=transmission-entry-capacity-tec-register"
# embedded projects in Scotland with a transmission agreement, in the TEC format; none are in TEC
EMBEDDED_CKAN = "https://api.neso.energy/api/3/action/package_show?id=embedded-register"
SSEN_CKAN = "https://data-api.ssen.co.uk/api/3/action/package_show?id=embedded_capacity_register"
NPG = "https://northernpowergrid.opendatasoft.com/api/explore/v2.1/catalog/datasets/embedded-capacity-register"
# 1 MW+ registers behind a free portal account; the key goes in a header, never the URL
# (the URL lands in the committed manifest)
UKPN = "https://ukpowernetworks.opendatasoft.com/api/explore/v2.1/catalog/datasets/ukpn-embedded-capacity-register"
SPEN = "https://spenergynetworks.opendatasoft.com/api/explore/v2.1/catalog/datasets/embedded-capacity-register"
ENWL = "https://electricitynorthwest.opendatasoft.com/api/explore/v2.1/catalog/datasets/enwl-embedded-capacity-register-2-1mw-and-above"
REPD = "https://www.gov.uk/api/content/government/publications/renewable-energy-planning-database-quarterly-extract"
# transmission-side registers: a project's name and status come from these first
TRANSMISSION = ("tec", "embedded")


def http(url: str, headers: dict | None = None) -> bytes:
    req = urllib.request.Request(
        url, headers={"User-Agent": "gridline/0.1", **(headers or {})}
    )
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def published_from_name(name: str) -> date | None:
    """'tec-register-19-november-2026.csv' -> 2026-11-19."""
    name = re.sub(r"sept(?!ember)", "sep", name.lower())  # strptime has no "sept"
    m = re.search(r"(\d{1,2})[-_ ]+([a-z]+)[-_ ]+(\d{4})", name)
    if not m:
        return None
    for fmt in ("%d %B %Y", "%d %b %Y"):
        try:
            return datetime.strptime(" ".join(m.groups()), fmt).date()
        except ValueError:
            pass
    return None


def ckan(api: str, pattern: str) -> list[tuple[str, date]]:
    """(url, published) of each CSV resource whose file name contains `pattern`, oldest
    first. Other files in the dataset are skipped, so a new guidance CSV can't stop the
    archiver; a matching file that fails the checks still does."""
    found, skipped = [], 0
    for res in json.loads(http(api))["result"]["resources"]:
        url = res["url"]
        name = Path(urllib.parse.urlparse(url).path).name
        is_csv = (res.get("format") or "").upper() == "CSV"
        if not is_csv or pattern not in name.lower():
            skipped += 1
            continue
        published = published_from_name(name)
        if not published and res.get("last_modified"):
            # ponytail: an old resource re-uploaded later would be dated by the upload;
            # order by the month in its name if that ever happens
            published = date.fromisoformat(res["last_modified"][:10])
        if not published:
            sys.exit(
                f"{url}: no date in the file name and no last_modified, cannot order this release"
            )
        found.append((url, published))
    print(f"{len(found)} files match {pattern!r}, {skipped} other resources skipped")
    return sorted(found, key=lambda f: f[1])


def apikey(env: str | None) -> dict:
    """Opendatasoft auth header from ./.env or an env var (a repository secret in the Action)."""
    key = env and secret(env)
    return {"Authorization": f"Apikey {key}"} if key else {}


def opendatasoft(dataset: str, key: str | None = None) -> list[tuple[str, date]]:
    """The dataset's whole-table CSV export, dated by its last data change. A portal that
    wants a login answers with the header only, which archive() refuses as 0 rows.
    With `key` (an env var name) unset, the source is skipped with a notice."""
    if key and not secret(key):
        print(f"skip {dataset}: set {key} to fetch it")
        return []
    meta = json.loads(http(dataset, apikey(key)))["metas"]["default"]
    return [
        (
            f"{dataset}/exports/csv?delimiter=%2C",
            date.fromisoformat(meta["data_processed"][:10]),
        )
    ]


def govuk_csv(api: str) -> list[tuple[str, date]]:
    """The CSV attached to a GOV.UK publication, dated by the page's last update. GOV.UK
    replaces the file each quarter, so only the current edition can be fetched."""
    page = json.loads(http(api))
    csvs = [
        a["url"] for a in page["details"]["attachments"] if a["url"].endswith(".csv")
    ]
    if len(csvs) != 1:
        sys.exit(f"{api}: expected one CSV attachment, found {len(csvs)}")
    return [(csvs[0], date.fromisoformat(page["public_updated_at"][:10]))]


# name -> how to find its releases (oldest first), parse them, and when it is stale
SOURCES = {
    "tec": {
        "find": lambda: ckan(CKAN, "tec-register"),
        "parse": parse_tec,
        "stale_days": 14,  # NESO publishes about twice a week
        "gone": "withdrawn",
    },
    "embedded": {
        "find": lambda: ckan(EMBEDDED_CKAN, "embedded-register"),
        "parse": parse_tec,
        # ponytail: NESO doesn't state how often; the Nov 2026 file was 23 Nov, one day
        # before its upload. Tighten once a few releases show the rhythm
        "stale_days": 31,
        "gone": "withdrawn",
    },
    "ssen": {
        "find": lambda: ckan(SSEN_CKAN, "_1mw_"),  # ssen_ecr_part_1_1mw_<month>_csv.csv
        "parse": parse_ecr,
        "stale_days": 45,  # monthly, mid-month
        # gone from a DNO register: often a reform move to Gate 1, not a cancellation
        "gone": "removed_from_register",
    },
    "npg": {
        "find": lambda: opendatasoft(NPG),  # the 1 MW and over register
        "parse": parse_ecr,
        "stale_days": 45,  # monthly, by the 10th working day
        "gone": "removed_from_register",
    },
    "ukpn": {
        "find": lambda: opendatasoft(UKPN, "UKPN_API_KEY"),
        "key": "UKPN_API_KEY",
        "parse": parse_ecr,
        "stale_days": 45,
        "gone": "removed_from_register",
    },
    "spen": {
        "find": lambda: opendatasoft(SPEN, "SPEN_API_KEY"),  # rows carry `unique_id`
        "key": "SPEN_API_KEY",
        "parse": parse_ecr,
        "stale_days": 45,
        "gone": "removed_from_register",
    },
    # not a connection list: archived like one, then matched to projects (operational dates,
    # locations) instead of counted in the queue
    "repd": {
        "find": lambda: govuk_csv(REPD),
        "parse": parse_repd,
        "stale_days": 120,  # quarterly
        "reference": True,
    },
    "enwl": {  # SP Electricity North West
        "find": lambda: opendatasoft(ENWL, "ENWL_API_KEY"),
        "key": "ENWL_API_KEY",
        "parse": parse_ecr,
        "stale_days": 45,
        "gone": "removed_from_register",
    },
}


def secret(name: str) -> str | None:
    """An API key from ./.env, else the environment. Never printed or logged."""
    env = Path(".env")
    if env.exists():
        for line in env.read_text(encoding="utf-8-sig").splitlines():
            key, sep, value = line.strip().removeprefix("export ").partition("=")
            if sep and key.strip() == name and value.strip().strip("'\""):
                return value.strip().strip("'\"")
    return os.environ.get(name) or None
