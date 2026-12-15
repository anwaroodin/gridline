"""Which rows form one project, and what is its lasting Gridline ID?"""

import base64
import csv
import hashlib
from collections import defaultdict
from datetime import date

import polars as pl

from gridline.archive import ARCHIVE
from gridline.history import lineages
from gridline.queue import area, technology, waiting
from gridline.reference import gsp, site_gsp
from gridline.sources import TRANSMISSION

# The ledger: one row per register row (`register`, `key`) ever seen. `project_id` is the ID it
# was first given and never changes; `merged_into` is the ID it carries now, when that differs.
# `method` and `confidence` say how it joined a project other than its own; links are kept
# (sticky) in later builds. `minted` is the date the row was first published.
LEDGER = ARCHIVE / "project_ids.csv"
LEDGER_COLS = (
    "project_id",
    "register",
    "key",
    "minted",
    "merged_into",
    "method",
    "confidence",
)
PROJECT_SCHEMA = {
    "project_id": pl.String,
    "name": pl.String,
    "plant_type": pl.String,
    "technology": pl.String,  # one clean label, as the queue table uses
    "developer": pl.String,  # the customer named on the register
    "area": pl.String,  # the queue table's area
    "mw_total": pl.Float64,
    "status": pl.String,
    "gate": pl.String,
    "effective_from": pl.Date,
    "gsp_id": pl.String,
    "registers": pl.String,
    "source_ids": pl.String,
    "members": pl.Int64,
    "first_seen": pl.Date,
    "live": pl.Boolean,  # some row of it is in its register's newest release
    # still waiting, and its date to connect is before its register's newest release
    "overdue": pl.Boolean,
}
LINK_SCHEMA = {
    "project_id": pl.String,
    "register": pl.String,
    "key": pl.String,
    "source_id": pl.String,
    "method": pl.String,
    "confidence": pl.Float64,
    "evidence": pl.String,
}


def mint(seed: str, taken: set) -> str:
    """A new Gridline ID from a seed (the project's first row), so a build with no ledger
    gives the same IDs too; the ledger keeps them once minted."""
    for n in range(1000):
        h = hashlib.sha256(f"{seed}#{n}".encode()).digest()
        pid = "GL-" + base64.b32encode(h).decode()[:8]
        if pid not in taken:
            return pid
    raise RuntimeError("no free project ID")  # 32^8 IDs: never in practice


def assign_ids(
    minted: dict[tuple, date],
    edges: list[tuple],
    ledger: list[dict],
    apart: set = frozenset(),
) -> tuple[dict, dict, list[dict]]:
    """Group register rows into projects and give each project an ID.

    minted: {(register, key): first published}. edges: (row a, row b, method, confidence,
    evidence), b joining a's project. ledger: rows of archive/project_ids.csv; rows that
    share an ID there stay together (links are sticky), except rows in `apart` (an override
    said separate) and rows a matched edge links now: that edge replaces the old link, so
    a row the matcher moves to another project never merges the two. Returns ({row: ID},
    {row: (method, confidence, evidence)}, new ledger).

    A project keeps the oldest ID among its rows: two projects that merge keep the older ID,
    and the other's rows record it as `merged_into`. When a project splits, the part holding
    the row that had the ID first keeps it; the rest take back their own first ID or a new one."""
    old = {(r["register"], r["key"]): r for r in ledger}
    now = lambda r: r["merged_into"] or r["project_id"]
    # ID -> the date it was minted. An ID minted when a project split is no row's first ID,
    # only the `merged_into` of the rows that took it, so count both.
    born = {}
    for r in old.values():
        for pid in (r["project_id"], now(r)):
            born[pid] = min(born.get(pid, r["minted"]), r["minted"])
    parent = {k: k for k in minted}

    def root(k):
        while parent[k] != k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k

    relinked = {b for _, b, method, *_ in edges if method != "id"}
    how, sticky = {}, defaultdict(list)
    for k in minted.keys() & old.keys() - apart - relinked:
        sticky[now(old[k])].append(k)
    for ks in sticky.values():
        ks.sort(key=lambda k: (old[k]["minted"], k))
        for k in ks[1:]:
            if old[k]["method"]:
                c = old[k]["confidence"]
                how[k] = (
                    old[k]["method"],
                    float(c) if c else None,
                    "kept from an earlier build",
                )
            parent[root(k)] = root(ks[0])
    for a, b, method, confidence, evidence in edges:
        if method != "id":
            how[b] = (method, confidence, evidence)
        parent[root(b)] = root(a)
    groups = defaultdict(list)
    for k in sorted(minted):
        groups[root(k)].append(k)
    # each group claims the IDs its rows carry now, then the IDs they were first given;
    # oldest ID first, then the group whose row had it first
    claims = []
    for g, ks in groups.items():
        known = [k for k in ks if k in old]
        for pass_, ids in (
            (0, {now(old[k]) for k in known}),
            (1, {old[k]["project_id"] for k in known}),
        ):
            for pid in ids:
                first = min(
                    old[k]["minted"]
                    for k in known
                    if pid in (now(old[k]), old[k]["project_id"])
                )
                claims.append((pass_, born[pid], first, pid, g))
    ids = {}
    for *_, pid, g in sorted(claims):
        if g not in ids and pid not in ids.values():
            ids[g] = pid
    taken = set(born)
    for g, ks in groups.items():
        if g not in ids:
            ids[g] = mint(f"{ks[0][0]}:{ks[0][1]}", taken)
            taken.add(ids[g])
    out = {k: ids[g] for g, ks in groups.items() for k in ks}
    rows = []
    for k in sorted(old.keys() | out.keys()):
        r = old.get(k) or {
            "project_id": out[k],
            "register": k[0],
            "key": k[1],
            "minted": minted[k],
        }
        if k in out:
            method, confidence, _ = how.get(k, ("", None, None))
            r = {
                **r,
                "merged_into": "" if out[k] == r["project_id"] else out[k],
                "method": method,
                "confidence": "" if confidence is None else confidence,
            }
        rows.append(r)
    return out, how, rows


def read_ledger() -> list[dict]:
    if not LEDGER.exists():
        return []
    with LEDGER.open(encoding="utf-8", newline="") as f:
        return [
            {**r, "minted": date.fromisoformat(r["minted"])} for r in csv.DictReader(f)
        ]


def write_ledger(rows: list[dict]) -> None:
    LEDGER.parent.mkdir(parents=True, exist_ok=True)
    with LEDGER.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, LEDGER_COLS, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def projects(
    versions: list[dict],
    edges: list[tuple] = (),
    apart: set = frozenset(),
    newest: dict[str, date] | None = None,
) -> tuple[list, list, dict]:
    """(project rows, project_link rows, {(register, key): project ID}) for every register
    row in `versions`. Rows of one register with the same official ID (a TEC Project ID with
    several stages) are one project; `edges` link rows across registers. `newest`: each
    register's newest release, which a project's date to connect is overdue against.
    Reads and rewrites the ledger."""
    newest = newest or {}
    lineage = lineages(versions)
    minted = {k: vs[0]["valid_from"] for k, vs in lineage.items()}
    by_id = defaultdict(list)
    for k, vs in sorted(lineage.items()):
        if vs[-1]["project_id"]:
            by_id[k[0], vs[-1]["project_id"]].append(k)
    same = [(ks[0], k, "id", None, None) for ks in by_id.values() for k in ks[1:]]
    ids, how, ledger = assign_ids(minted, same + list(edges), read_ledger(), apart)
    write_ledger(ledger)
    links, members = [], defaultdict(list)
    for k, vs in sorted(lineage.items()):
        method, confidence, evidence = how.get(k, ("id", None, None))
        links.append(
            {
                "project_id": ids[k],
                "register": k[0],
                "key": k[1],
                "source_id": vs[-1]["project_id"],
                "method": method,
                "confidence": confidence,
                "evidence": evidence,
            }
        )
        members[ids[k]].append(k)
    out = []
    for pid, ks in sorted(members.items()):
        last = {k: lineage[k][-1] for k in ks}
        # the transmission row first, else the row still live, seen most recently
        order = sorted(
            ks,
            key=lambda k: (
                k[0] in TRANSMISSION,
                last[k]["valid_to"] is None,
                last[k]["valid_from"],
                k,
            ),
            reverse=True,
        )
        best = order[0]
        b = last[best]
        out.append(
            {
                "project_id": pid,
                "name": b["project_name"],
                "plant_type": b["plant_type"],
                "technology": technology(b["plant_type"]),
                "developer": next(
                    (
                        last[k]["customer_name"]
                        for k in order
                        if last[k]["customer_name"]
                    ),
                    None,
                ),
                "area": area(b),
                "mw_total": b["mw_total"],
                "status": b["status"],
                "gate": b["gate"],
                "effective_from": b["effective_from"],
                "gsp_id": (site_gsp if best[0] in TRANSMISSION else gsp)(
                    b["connection_site"]
                )
                or None,
                "registers": ";".join(sorted({k[0] for k in ks})),
                "source_ids": ";".join(
                    sorted(
                        {
                            f"{k[0]}:{last[k]['project_id']}"
                            for k in ks
                            if last[k]["project_id"]
                        }
                    )
                )
                or None,
                "members": len(ks),
                "first_seen": min(minted[k] for k in ks),
                "live": any(v["valid_to"] is None for v in last.values()),
                # any stage of it on that list: a built-out stage 2 must not hide a
                # stage 1 that is years late
                "overdue": any(
                    k[0] == best[0]
                    and last[k]["valid_to"] is None
                    and waiting(last[k]) > 0
                    and last[k]["effective_from"] is not None
                    and k[0] in newest
                    and last[k]["effective_from"] < newest[k[0]]
                    for k in ks
                ),
            }
        )
    return out, links, ids
