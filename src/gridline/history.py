"""How did each register row change from one release to the next?"""

import difflib
import re
from collections import Counter, defaultdict
from collections.abc import Iterator
from datetime import date

import polars as pl

from gridline.parse import ROW_SCHEMA, norm
from gridline.reference import gsp

EVENT_SCHEMA = {
    "register": pl.String,
    "snapshot_id": pl.String,
    "prev_snapshot_id": pl.String,
    "published": pl.Date,
    "key": pl.String,
    "project_id": pl.String,
    "project_number": pl.String,
    "project_name": pl.String,
    "connection_site": pl.String,
    "event_type": pl.String,
    "field": pl.String,
    "old_value": pl.String,
    "new_value": pl.String,
    "days": pl.Int64,
    "low_confidence": pl.Boolean,
}
VERSION_SCHEMA = {
    "register": pl.String,
    "key": pl.String,
    **ROW_SCHEMA,
    "low_confidence": pl.Boolean,
    "snapshot_id": pl.String,
    "valid_from": pl.Date,
    "valid_to": pl.Date,
}


def name_key(r: dict) -> str:
    """Fallback key for a row without an ID. The site is its GSP ID, so a register that
    renames its GSPs (SSEN, Oct 2023) doesn't re-key every row."""
    parts = (
        norm(r["project_name"]),
        gsp(r["connection_site"]),
        norm(r["plant_type"]),
        norm(r["stage"]),
    )
    return "n:" + "|".join(parts)


def borrow_ids(snapshots: list[tuple[str, date, list[dict]]]) -> None:
    """Give a row without an ID the ID of the row with the same name key in another
    release, when exactly one ID has that key. The SSEN and NPg workbooks (history) have
    no ID column while their CSVs do, so without this every project would look removed and
    re-added the month the format changed. Borrowed IDs are low_confidence. Two rows can
    share a name key (one site, two connections): then the capacity must match too.
    ponytail: exact-key match only"""
    ids = defaultdict(set)
    for _, _, rows in snapshots:
        for r in rows:
            if r["project_id"]:
                ids[name_key(r)].add(r["project_id"])
                ids[name_key(r), r["mw_total"]].add(r["project_id"])
    for _, _, rows in snapshots:
        for r in rows:
            if r["project_id"]:
                continue
            found = ids.get(name_key(r), ())
            if len(found) > 1:
                found = ids.get((name_key(r), r["mw_total"]), ())
            if len(found) == 1:
                r["project_id"], r["borrowed_id"] = next(iter(found)), True


def index(rows: list[dict]) -> dict[str, dict]:
    """Key each row. Project ID is case-sensitive (per NESO), so it is not lower-cased.
    Rows without a Project ID, or whose key repeats inside one release, are low_confidence."""
    base = []
    for r in rows:
        if r["project_id"]:
            # Stage stays in the key: one Project ID carries several stages at once
            # (PRO-000366-1 and -2, 23 Nov 2026). A split is linked in build().
            # ponytail: a lone rename (blank -> "1") still shows as withdrawn + added
            base.append(f"{r['project_id']}|{r['stage'] or ''}")
        else:
            base.append(name_key(r))
    total, seen, out = Counter(base), Counter(), {}
    for k, r in zip(base, rows):
        seen[k] += 1
        # ponytail: repeated keys are paired across releases by file order;
        # Splink-style matching is a later phase
        key = k if seen[k] == 1 else f"{k}#{seen[k]}"
        out[key] = {
            **r,
            "key": key,
            "low_confidence": total[k] > 1
            or not r["project_id"]
            or r.get("borrowed_id", False),
        }
    return out


def changes(a: dict, b: dict) -> Iterator[tuple]:
    """Typed (event_type, field, old, new, days) changes between two versions of one row."""
    if a["mw_total"] != b["mw_total"]:
        yield "capacity_changed", "mw_total", a["mw_total"], b["mw_total"], None
    if (
        a["effective_from"]
        and b["effective_from"]
        and a["effective_from"] != b["effective_from"]
    ):
        days = (b["effective_from"] - a["effective_from"]).days
        yield (
            "date_slipped",
            "effective_from",
            a["effective_from"],
            b["effective_from"],
            days,
        )
    if a["status"] != b["status"]:
        yield "status_changed", "status", a["status"], b["status"], None
    if b["gate"] and a["gate"] != b["gate"]:
        yield "gate_assigned", "gate", a["gate"], b["gate"], None
    # first energisation only: status Built alone is not enough (live rows are Built
    # with 0 MW), and later rises are not new.
    # ponytail: a row that drops back to 0 MW and rises again emits a second
    # `connected`; track history if it happens
    if (a["mw_connected"] or 0) <= 0 < (b["mw_connected"] or 0):
        yield "connected", "mw_connected", a["mw_connected"], b["mw_connected"], None


def stage_splits(prev: dict, cur: dict) -> dict[str, list[str]]:
    """{old key: new keys} for a Project ID that had one Stage and now has several: the
    project split into stages and stays one project, so build() links the new stage keys
    to the old key with one `stage_split` instead of `withdrawn` + `added`."""
    stages, keys = defaultdict(lambda: ({}, {})), {}
    for side, rows in enumerate((prev, cur)):
        for k, r in rows.items():
            if r["project_id"]:
                stages[r["project_id"]][side].setdefault(r["stage"], []).append(k)
    for old, new in stages.values():
        if len(old) == 1 and len(new) > 1:
            (old_keys,) = old.values()
            added = sorted(k for ks in new.values() for k in ks if k not in prev)
            if len(old_keys) == 1 and added:
                keys[old_keys[0]] = added
    return keys


def name_numbers(name: str | None) -> set[str]:
    """The numbers in a name: "Beinn an Tuirc 2" and "Beinn an Tuirc 3" are two projects."""
    return set(re.findall(r"\d+", norm(name)))


def relink(prev: dict, cur: dict, gone: set, new: set) -> dict[str, str]:
    """{new key: old key} for rows that left (`gone`) and arrived (`new`) in one release but
    are one row under another name or GSP spelling: the same export meter number (MPAN or
    MSID, at least 4 digits) where it is unique on both sides, even if the GSP changed or was
    filled in; else the same GSP and a name at least 85% alike with the same numbers in it,
    one-to-one, best name first and closest capacity breaking ties (rows with no name: the
    same technology and capacity); else the one row on each side with the same GSP, technology,
    capacity, date and status. Two rows that both carry their own ID are never relinked: the IDs
    decide."""
    own_id = lambda r: r["project_id"] and not r.get("borrowed_id")
    pairs = {}
    mpans = [defaultdict(list), defaultdict(list)]
    for side, rows, keys in ((0, prev, gone), (1, cur, new)):
        for k in keys:
            m = rows[k].get("mpan") or ""
            if len(re.sub(r"\D", "", m)) >= 4:  # not "0" or "BP_BESS"
                mpans[side][m].append(k)
    for m, olds in mpans[0].items():
        o = olds[0]
        if (
            len(olds) == 1
            and len(mpans[1].get(m, ())) == 1
            and not (own_id(prev[o]) and own_id(cur[mpans[1][m][0]]))
        ):
            pairs[mpans[1][m][0]] = o
    by_gsp = defaultdict(list)
    for n in new - pairs.keys():
        by_gsp[gsp(cur[n]["connection_site"])].append(n)
    found = []
    # ponytail: all pairs within one GSP; fine at a few hundred rows per release
    for o in gone - set(pairs.values()):
        a = prev[o]
        for n in by_gsp.get(gsp(a["connection_site"]), ()):
            b = cur[n]
            if own_id(a) and own_id(b):
                continue
            if not (a["project_name"] and b["project_name"]):
                # a row with no site name (redacted): same technology and exact capacity
                same = not (a["project_name"] or b["project_name"]) and (
                    norm(a["plant_type"]) == norm(b["plant_type"])
                    and a["mw_total"] is not None
                    and a["mw_total"] == b["mw_total"]
                )
                ratio = 1.0 if same else 0.0
            elif name_numbers(a["project_name"]) != name_numbers(b["project_name"]):
                continue
            else:
                ratio = difflib.SequenceMatcher(
                    None, norm(a["project_name"]), norm(b["project_name"])
                ).ratio()
            if ratio >= 0.85:
                mw = abs((a["mw_total"] or 0) - (b["mw_total"] or 0))
                found.append((-ratio, mw, o, n))
    used = set(pairs.values())
    for _, _, o, n in sorted(found):
        if o not in used and n not in pairs:
            pairs[n] = o
            used.add(o)
    # last: one row each side with the same GSP, technology, capacity, date and status (SSEN
    # replaced names like "49.9MW BATTERY" with site names in Dec 2025)
    # ponytail: two different projects alike in all five, one leaving as the other arrives,
    # would be joined; add the location (eastings) to the key if that shows up
    prints = [defaultdict(list), defaultdict(list)]
    for side, rows, keys in ((0, prev, gone - used), (1, cur, new - pairs.keys())):
        for k in keys:
            r = rows[k]
            if r["mw_total"] is not None and not own_id(r):
                f = (gsp(r["connection_site"]), norm(r["plant_type"]), r["mw_total"])
                prints[side][*f, r["effective_from"], r["status"]].append(k)
    for f, olds in prints[0].items():
        if len(olds) == 1 and len(prints[1].get(f, ())) == 1:
            o, n = olds[0], prints[1][f][0]
            a, b = (name_numbers(r["project_name"]) for r in (prev[o], cur[n]))
            if not (a and b and a != b):  # "Farm 2" is not "Farm 3"
                pairs[n] = o
    return pairs


def add_event(
    events: list[dict],
    where: dict,
    r: dict,
    kind: str,
    field: str | None = None,
    old: object = None,
    new: object = None,
    days: int | None = None,
    low_confidence: bool = False,
) -> None:
    """Append one event row; `where` holds snapshot_id, prev_snapshot_id, published."""
    events.append(
        {
            **where,
            "key": r["key"],
            "project_id": r["project_id"],
            "project_number": r["project_number"],
            "project_name": r["project_name"],
            "connection_site": r["connection_site"],
            "event_type": kind,
            "field": field,
            "old_value": None if old is None else str(old),
            "new_value": None if new is None else str(new),
            "days": days,
            "low_confidence": low_confidence or r["low_confidence"],
        }
    )


def build(
    snapshots: list[tuple[str, date, list[dict]]], gone: str = "withdrawn"
) -> tuple[list[dict], list[dict]]:
    """snapshots: (snapshot_id, published, rows) in publication order -> (events, versions).
    `gone` names the event for a row that disappears."""
    borrow_ids(snapshots)
    events, versions, open_versions = [], [], {}
    prev, prev_id = None, None
    moved = {}  # key in a release -> the older key its row continues
    for sid, published, rows in snapshots:
        cur = index(rows)
        for k in [k for k in cur if k in moved]:
            # ponytail: if the old key itself comes back, it keeps its key and this row
            # stays under its own
            if moved[k] not in cur:
                cur[moved[k]] = {**cur.pop(k), "key": moved[k], "low_confidence": True}
        where = {
            "snapshot_id": sid,
            "prev_snapshot_id": prev_id,
            "published": published,
        }
        if prev is not None:
            splits = stage_splits(prev, cur)
            linked = {k for ks in splits.values() for k in ks}
            left = prev.keys() - cur.keys() - splits.keys()
            arrived = cur.keys() - prev.keys() - linked
            for n, o in sorted(relink(prev, cur, left, arrived).items()):
                cur[o] = {**cur.pop(n), "key": o, "low_confidence": True}
                moved[n] = o
                a, b = prev[o]["project_name"], cur[o]["project_name"]
                if norm(a) != norm(b):
                    add_event(events, where, cur[o], "renamed", "project_name", a, b)
            for old, new in sorted(splits.items()):
                add_event(
                    events, where, prev[old], "stage_split", "key", old, ";".join(new)
                )
            for k in sorted(cur.keys() - prev.keys() - linked):
                add_event(events, where, cur[k], "added")
            for k in sorted(prev.keys() - cur.keys() - splits.keys()):
                add_event(events, where, prev[k], gone)
            for k in sorted(cur.keys() & prev.keys()):
                for c in changes(prev[k], cur[k]):
                    lc = prev[k]["low_confidence"]
                    add_event(events, where, cur[k], *c, low_confidence=lc)
        for k, r in cur.items():
            v = open_versions.get(k)
            unchanged = (
                v
                and all(v[c] == r[c] for c in ROW_SCHEMA)
                and v["low_confidence"] == r["low_confidence"]
            )
            if unchanged:
                continue
            if v:
                versions.append({**v, "valid_to": published})
            open_versions[k] = {
                **r,
                "snapshot_id": sid,
                "valid_from": published,
                "valid_to": None,
            }
        for k in sorted(
            open_versions.keys() - cur.keys()
        ):  # a set: sort for a stable file
            versions.append({**open_versions.pop(k), "valid_to": published})
        prev, prev_id = cur, sid
    versions += open_versions.values()
    return events, versions


def lineages(versions: list[dict]) -> dict[tuple, list[dict]]:
    """{(register, key): that row's versions, oldest first}."""
    out = defaultdict(list)
    for v in versions:
        out[v["register"], v["key"]].append(v)
    for vs in out.values():
        vs.sort(key=lambda v: v["valid_from"])
    return out
