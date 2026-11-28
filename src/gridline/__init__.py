"""Gridline: track GB grid-connection registers over time.

Flow: `fetch` downloads each source's current release (SOURCES), and `archive` stores its raw
bytes as archive/<source>/<sha256>.csv plus a row in archive/<source>/snapshots.csv (both
committed). `diff` replays every archived release in publication order and writes
data/project_version.parquet (each row with valid_from / valid_to) and data/event.parquet (typed
changes between releases), and groups the rows into projects: data/project.parquet, one row
per project with a Gridline ID (`GL-` + 8 characters) kept stable by the committed ledger
archive/project_ids.csv, and data/project_link.parquet, one row per register row. TEC rows are matched on Project ID + Stage, ECR rows on the DNO's
row ID. `low_confidence` marks rows that key cannot match one-to-one: no ID (name-based fallback
key) or a key repeated within one release. A row that leaves a release while another arrives
with the same export meter number (MPAN) or a near-identical name at the same GSP continues as one
row (`renamed` when its name changed), also low_confidence.
data/queue_size.parquet is the real queue size: MW waiting by month, technology, area and gate,
simply added up, with each staged TEC project counted once, and with regional rows that repeat
a national project taken off (low: certain links; high: possible matches too).
`site` turns data/*.parquet into web/data/*.json for the website.
"""

import re
import sys
from collections import defaultdict
from collections.abc import Iterator
from datetime import date, timedelta
from itertools import pairwise
from pathlib import Path

import polars as pl

from gridline.archive import DATA, SNAP_SCHEMA, backfill, check, fetch, manifest, raw
from gridline.history import EVENT_SCHEMA, VERSION_SCHEMA, build
from gridline.matching import POSSIBLE_SCHEMA, match, techs
from gridline.projects import LINK_SCHEMA, PROJECT_SCHEMA, projects
from gridline.reference import gsp, gsp_dno, site_gsp
from gridline.sources import SOURCES, TRANSMISSION

SITE = Path("web/data")  # the JSON the website is built from, gitignored


def save(name: str, rows: list | pl.DataFrame, schema: dict) -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    df = (
        rows
        if isinstance(rows, pl.DataFrame)
        else pl.DataFrame(rows, schema=schema, orient="row")
    )
    df.write_parquet(DATA / f"{name}.parquet")
    df.write_csv(DATA / f"{name}.csv")
    print(f"wrote {DATA / name}.parquet and .csv ({df.height} rows)")


# The real queue size, month by month. `month` is the first of the month; each register is
# read as it stood at the month's end (or at the newest release, for the current month).
QUEUE_SCHEMA = {
    "month": pl.Date,
    "technology": pl.String,
    "area": pl.String,
    "connection": pl.String,  # national grid or local network
    "gate": pl.String,  # 1, 2, blank (a national row with no gate yet) or regional (no gates)
    "rows": pl.Int64,  # register rows with MW waiting
    "naive_mw": pl.Float64,  # every row's MW waiting, simply added up
    "staged_mw": pl.Float64,  # each staged TEC project counted once, at its last stage
    # counted once: minus regional rows certainly linked to a national project (the larger
    # figure), and minus possible matches too (the smaller)
    "once_certain_mw": pl.Float64,
    "once_possible_mw": pl.Float64,
    "coverage": pl.String,  # the registers that fed this area this month
    "partial": pl.Boolean,  # some register this area needs is missing
}
DNO_REGISTERS = ("ssen", "npg", "ukpn", "spen", "enwl", "nged")
# area -> the registers that together list its whole queue. nged is not a source yet.
AREAS = {
    "North Scotland": ("tec", "embedded", "ssen"),
    "South Scotland": ("tec", "embedded", "spen"),
    "SSEN southern England": ("tec", "ssen"),
    "Northern Powergrid area": ("tec", "npg"),
    "UK Power Networks area": ("tec", "ukpn"),
    "Electricity North West area": ("tec", "enwl"),
    "SP Manweb area": ("tec", "spen"),
    "NGED area": ("tec", "nged"),
    "England and Wales, local network not known": ("tec", *DNO_REGISTERS),
    "England and Wales, transmission": ("tec",),
    "Offshore": ("tec",),
}
DNO_AREA = {
    "npg": "Northern Powergrid area",
    "ukpn": "UK Power Networks area",
    "enwl": "Electricity North West area",
    "nged": "NGED area",
}


def technology(plant: str | None) -> str:
    """One label per row; a site with two or more kinds is a hybrid."""
    s, t = (plant or "").lower(), techs(plant)
    if len(t) > 1:
        t -= {"demand"}  # a generator's own demand doesn't make it a hybrid
    if t == {"other"}:
        for name, pattern in (
            ("nuclear", r"nuclear"),
            ("marine", r"tidal|wave|marine"),
            ("hydrogen", r"hydrogen"),
        ):
            if re.search(pattern, s):
                return name
    if len(t) > 1:
        return "hybrid"
    (t,) = t
    if t == "wind":
        return "offshore wind" if "offshore" in s else "onshore wind"
    return {"bess": "battery", "bio": "bio and waste", "pumped": "pumped hydro"}.get(
        t, t
    )


def dno_area(dno: str | None, gsp_id: str, host: str | None = None) -> str:
    """`host` is a SPEN row's licence area (parse_ecr): its GSP names don't tell."""
    if dno == "ssen":
        return "North Scotland" if gsp_id.endswith("_P") else "SSEN southern England"
    if dno == "spen":
        return "SP Manweb area" if host == "SP Manweb" else "South Scotland"
    return DNO_AREA.get(dno, "England and Wales, local network not known")


def area(r: dict) -> str:
    if r["register"] not in TRANSMISSION:
        return dno_area(r["register"], gsp(r["connection_site"]), r["host_to"])
    host = r["host_to"]
    if host in ("SHET", "SPT"):
        return "North Scotland" if host == "SHET" else "South Scotland"
    if host == "OFTO":
        return "Offshore"
    if r["agreement_type"] == "Embedded":
        g = site_gsp(r["connection_site"])
        a = dno_area(gsp_dno().get(g), g)
        return "SP Manweb area" if a == "South Scotland" else a  # host is NGET here
    return "England and Wales, transmission"


def connection(r: dict) -> str:
    """National grid for TEC rows wired straight to transmission; every row on a local
    network (a TEC Embedded agreement, the Embedded Register, a DNO list) is local."""
    if r["register"] == "tec" and r["agreement_type"] != "Embedded":
        return "national grid"
    return "local network"


def waiting(r: dict) -> float:
    """MW with an agreement but not yet connected."""
    if r["register"] in TRANSMISSION:
        return max((r["mw_total"] or 0) - (r["mw_connected"] or 0), 0)
    return (r["mw_total"] or 0) if r["status"] == "accepted to connect" else 0


def month_ends(first: date, last: date) -> Iterator[tuple[date, date]]:
    """(first day, the day the month is read at) from `first`'s month to `last`'s."""
    m = first.replace(day=1)
    while m <= last:
        nxt = (m + timedelta(days=32)).replace(day=1)
        yield m, min(nxt - timedelta(days=1), last)
        m = nxt


def queue_month(
    rows: list[dict], ids: dict, maybe: dict[tuple, set], fed: set[str]
) -> list[dict]:
    """One month's table from the rows in force then. `maybe`: ECR row -> the projects it
    possibly matches."""
    staged = {(r["register"], r["key"]): waiting(r) for r in rows}
    # TEC's MW is cumulative across a project's stage rows (Hornsea 3: 2,250 then 3,000)
    stages = defaultdict(list)
    for r in rows:
        if r["register"] in TRANSMISSION and r["project_id"]:
            stages[r["register"], r["project_id"]].append(r)
    for group in stages.values():
        if len(group) > 1:
            top = max(group, key=lambda r: r["mw_total"] or 0)
            conn = max(r["mw_connected"] or 0 for r in group)
            for r in group:
                staged[r["register"], r["key"]] = 0.0
            staged[top["register"], top["key"]] = max((top["mw_total"] or 0) - conn, 0)
    national = {
        ids[r["register"], r["key"]] for r in rows if r["register"] in TRANSMISSION
    }
    out = defaultdict(lambda: [0, 0.0, 0.0, 0.0, 0.0])
    for r in rows:
        k = (r["register"], r["key"])
        naive = waiting(r)
        if not naive:
            continue
        regional = r["register"] not in TRANSMISSION
        # a regional row inside a national project: keep the national figure
        certain = regional and ids[k] in national
        possible = regional and bool(maybe.get(k, set()) & national)
        gate = "regional" if regional else r["gate"] or "blank"
        o = out[technology(r["plant_type"]), area(r), connection(r), gate]
        o[0] += 1
        o[1] += naive
        o[2] += staged[k]
        o[3] += 0 if certain else staged[k]
        o[4] += 0 if certain or possible else staged[k]
    table = []
    for (tech, where, level, gate), (
        n,
        naive,
        staged_mw,
        once_certain,
        once_possible,
    ) in sorted(out.items()):
        # a national grid row is only ever on TEC, so only TEC can leave it short
        need = AREAS[where] if level == "local network" else ("tec",)
        table.append(
            {
                "technology": tech,
                "area": where,
                "connection": level,
                "gate": gate,
                "rows": n,
                "naive_mw": round(naive, 3),
                "staged_mw": round(staged_mw, 3),
                "once_certain_mw": round(once_certain, 3),
                "once_possible_mw": round(once_possible, 3),
                "coverage": ",".join(r for r in need if r in fed),
                "partial": not fed.issuperset(need),
            }
        )
    return table


def queue_size(
    versions: list[dict],
    ids: dict,
    possible: list[tuple],
    releases: dict[str, list[date]],
) -> list[dict]:
    """The queue table for every month we hold a release of some register. A register feeds
    a month only while its release then is fresh (within its stale_days), so a gap in the
    history leaves the month partial instead of repeating an old release."""
    maybe = defaultdict(set)
    for a, b, *_ in possible:
        maybe[b].add(ids[a])
    days = [d for ds in releases.values() for d in ds]
    table = []
    for month, at in month_ends(min(days), max(days)):
        fed = {
            reg
            for reg, ds in releases.items()
            if any(0 <= (at - d).days <= SOURCES[reg]["stale_days"] for d in ds)
        }
        rows = [
            v
            for v in versions
            if v["register"] in fed
            and v["valid_from"] <= at
            and (v["valid_to"] is None or v["valid_to"] > at)
        ]
        found = {(area(r), r["register"]) for r in rows}
        for where, need in AREAS.items():
            for reg in fed & set(need) - {"tec"}:
                # every register lists something in its own area: no rows means a parsing
                # or area mistake, not an empty queue
                if "not known" not in where and (where, reg) not in found:
                    sys.exit(f"queue {month:%Y-%m}: {reg} has no rows in {where}")
        table += [{"month": month, **r} for r in queue_month(rows, ids, maybe, fed)]
    check_queue(table)
    return table


def check_queue(table: list[dict]) -> None:
    """Fail the build on numbers that can't be right."""
    regional, removed = defaultdict(float), defaultdict(float)
    for r in table:
        mw = [
            r[c]
            for c in ("naive_mw", "staged_mw", "once_certain_mw", "once_possible_mw")
        ]
        if min(mw) < 0 or any(a < b - 1e-6 for a, b in pairwise(mw)):
            sys.exit(f"queue: totals out of order or negative in {r}")
        k = r["month"], r["area"]
        removed[k] += r["staged_mw"] - r["once_possible_mw"]
        if r["gate"] == "regional":
            regional[k] += r["staged_mw"]
    for (month, where), cut in removed.items():
        if cut > regional[month, where] + 1e-6:
            sys.exit(
                f"queue {month:%Y-%m} {where}: removed {cut:.0f} MW, "
                "more than its regional lists hold"
            )


def diff() -> None:
    """Rebuild data/*.parquet from every source's archive; `register` names the source."""
    all_snaps, events, versions = [], [], []
    for name, src in SOURCES.items():
        snaps = manifest(name)
        if snaps is None:
            continue
        snaps = snaps.sort("published", "fetched_at")
        all_snaps.append(snaps.with_columns(register=pl.lit(name)))
        snapshots = [
            (
                s["snapshot_id"],
                s["published"],
                src["parse"](raw(s)),
            )
            for s in snaps.iter_rows(named=True)
        ]
        e, v = build(snapshots, src["gone"])
        events += [{**x, "register": name} for x in e]
        versions += [{**x, "register": name} for x in v]
    if not all_snaps:
        sys.exit("no snapshots yet, run `gridline fetch` first")
    edges, possible, apart, counts = match(versions)
    project, links, ids = projects(versions, edges, apart)
    print("matching:", ", ".join(f"{v} {k}" for k, v in counts.items()))
    # a link kept from an earlier build can put both rows in one project already
    rows = [
        (ids[a], *b, ids[b], p, why) for a, b, p, why in possible if ids[a] != ids[b]
    ]
    print(f"matching: {len(edges)} links, {len(rows)} possible matches")
    save("source_snapshot", pl.concat(all_snaps), SNAP_SCHEMA)
    save("possible_match", rows, POSSIBLE_SCHEMA)
    save("project", [[p[c] for c in PROJECT_SCHEMA] for p in project], PROJECT_SCHEMA)
    save("project_link", [[x[c] for c in LINK_SCHEMA] for x in links], LINK_SCHEMA)
    releases = defaultdict(list)
    for s in pl.concat(all_snaps).iter_rows(named=True):
        releases[s["register"]].append(s["published"])
    queue = queue_size(versions, ids, possible, releases)
    save("queue_size", [[r[c] for c in QUEUE_SCHEMA] for r in queue], QUEUE_SCHEMA)
    now = [r for r in queue if r["month"] == queue[-1]["month"]]
    gw = lambda c: f"{sum(r[c] for r in now) / 1000:.1f}"
    print(
        f"queue {now[0]['month']:%Y-%m}: {gw('naive_mw')} GW added up, {gw('staged_mw')} GW "
        f"after the stage fix, {gw('once_possible_mw')} to {gw('once_certain_mw')} GW counted once"
    )
    # `project_id` is now the Gridline ID; the register's own ID becomes `source_id`
    for name, rows, schema in (
        ("event", events, EVENT_SCHEMA),
        ("project_version", versions, VERSION_SCHEMA),
    ):
        df = pl.DataFrame(
            [[r[c] for c in schema] for r in rows], schema=schema, orient="row"
        )
        gl = pl.Series([ids[r["register"], r["key"]] for r in rows], dtype=pl.String)
        df = df.rename({"project_id": "source_id"}).with_columns(project_id=gl)
        save(name, df.select("project_id", pl.exclude("project_id")), schema)


def site() -> None:
    """data/*.parquet -> the JSON the website is built from: the queue table, each
    project with its register rows, versions and events, and every register release, so
    a figure on the site can name the release it came from."""

    def load(name: str) -> pl.DataFrame:
        path = DATA / f"{name}.parquet"
        if not path.exists():
            sys.exit(f"no {path}, run `gridline diff` first")
        return pl.read_parquet(path)

    projects = load("project")
    for name, field, order in (
        ("project_link", "rows", ["register", "key"]),
        ("project_version", "versions", ["valid_from", "register", "key"]),
        ("event", "events", ["published", "register", "key"]),
    ):
        nested = (
            load(name)
            .sort(order)
            .group_by("project_id", maintain_order=True)
            .agg(pl.struct(pl.exclude("project_id")).alias(field))
        )
        projects = projects.join(nested, on="project_id", how="left")
        empty = pl.lit([], dtype=projects.schema[field])
        projects = projects.with_columns(pl.col(field).fill_null(empty))
    releases = load("source_snapshot").select("register", "snapshot_id", "published")
    SITE.mkdir(parents=True, exist_ok=True)
    for name, df in (
        ("queue", load("queue_size")),
        ("projects", projects.sort("project_id")),
        ("releases", releases.sort("register", "published")),
    ):
        df.write_json(SITE / f"{name}.json")
        print(f"wrote {SITE / name}.json ({df.height} rows)")


def main() -> None:
    cmd, *args = sys.argv[1:] or ["help"]
    force, args = "--force" in args, [a for a in args if a != "--force"]
    release = None
    if "--release" in args:
        i = args.index("--release")
        release, args = args[i + 1], args[:i] + args[i + 2 :]
    if cmd == "fetch":
        fetch(args, force)
    elif cmd == "backfill" and args:
        source = args.pop(0) if args[0] in SOURCES else "tec"
        backfill(args, force, source, release)
    elif cmd == "diff":
        diff()
    elif cmd == "check":
        check(sources=args)
    elif cmd == "site":
        site()
    else:
        sys.exit(
            "usage: gridline fetch [--force] [SOURCE ...] | gridline backfill [--force] [--release URL/] [SOURCE] FILE_OR_URL ... | gridline diff | gridline check [SOURCE ...] | gridline site"
        )
