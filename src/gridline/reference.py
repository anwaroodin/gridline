"""What do the hand-kept lookup tables in reference/ say about a site?"""

import csv
import re
from functools import cache
from pathlib import Path

from gridline.parse import norm

# hand-kept lookup tables, committed; found from the package so tests can chdir
# ponytail: assumes a source checkout (src/gridline); ship them as package data if installed
REFERENCE = Path(__file__).resolve().parents[2] / "reference"


def site_key(s: str | None) -> str:
    """norm() without a trailing "GSP" or "Grid": "MELKSHAM GSP" -> "melksham"."""
    words = norm(s).split()
    while len(words) > 1 and words[-1] in ("gsp", "grid"):
        words.pop()
    return " ".join(words)


@cache
def gsp_rows() -> tuple[dict, ...]:
    """reference/gsp.csv (name, gsp_id, dno): NESO's GSP lookup plus aliases for other
    spellings, such as the codes SSEN used until Sept 2023 ("MELK" -> MELK_1)."""
    path = REFERENCE / "gsp.csv"
    if not path.exists():
        return ()
    with path.open(encoding="utf-8") as f:
        return tuple(csv.DictReader(f))


@cache
def gsp_ids() -> dict[str, str]:
    """site_key(name) -> GSP ID."""
    return {site_key(r["name"]): r["gsp_id"] for r in gsp_rows()}


def gsp(site: str | None) -> str:
    """The GSP ID of a connection site, or its site_key() if the lookup doesn't know it."""
    k = site_key(site)
    return gsp_ids().get(k, k)


SITE_STOP = {
    "gsp",
    "grid",
    "supply",
    "point",
    "substation",
    "sub",
    "bsp",
    "primary",
    "connection",
    "node",
    "new",
    "ss",
}


def site_gsp(site: str | None) -> str:
    """GSP ID of a TEC connection site ("Melksham B 132kV Substation" -> MELK_1): the longest
    leading run of words the GSP lookup knows, else the cleaned name."""
    s = re.sub(r"\d+(\s?/\s?\d+)*\s?kv\b", " ", (site or "").lower())
    words = [w for w in norm(s).split() if w not in SITE_STOP and not w.isdigit()]
    for n in range(len(words), 0, -1):
        if " ".join(words[:n]) in gsp_ids():
            return gsp_ids()[" ".join(words[:n])]
    return " ".join(words)


@cache
def gsp_dno() -> dict[str, str]:
    """GSP ID -> the network company it feeds."""
    return {r["gsp_id"]: r["dno"] for r in gsp_rows()}
