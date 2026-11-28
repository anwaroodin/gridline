"""The `gridline` command: each subcommand, and the build that writes data/."""

import sys
from collections import defaultdict
from pathlib import Path

import polars as pl

from gridline.archive import DATA, SNAP_SCHEMA, backfill, check, fetch, manifest, raw
from gridline.history import EVENT_SCHEMA, VERSION_SCHEMA, build
from gridline.matching import POSSIBLE_SCHEMA, match
from gridline.projects import LINK_SCHEMA, PROJECT_SCHEMA, projects
from gridline.queue import QUEUE_SCHEMA, queue_size
from gridline.sources import SOURCES

SITE = Path("web/data")  # the JSON the website is built from, gitignored


def save(name: str, rows: list | pl.DataFrame, schema: dict) -> None:
    """data/<name>.parquet and .csv. `rows` are dicts, or tuples in the schema's order."""
    DATA.mkdir(parents=True, exist_ok=True)
    if isinstance(rows, pl.DataFrame):
        df = rows
    else:
        rows = [[r[c] for c in schema] if isinstance(r, dict) else r for r in rows]
        df = pl.DataFrame(rows, schema=schema, orient="row")
    df.write_parquet(DATA / f"{name}.parquet")
    df.write_csv(DATA / f"{name}.csv")
    print(f"wrote {DATA / name}.parquet and .csv ({df.height} rows)")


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
    save("project", project, PROJECT_SCHEMA)
    save("project_link", links, LINK_SCHEMA)
    releases = defaultdict(list)
    for s in pl.concat(all_snaps).iter_rows(named=True):
        releases[s["register"]].append(s["published"])
    queue = queue_size(versions, ids, possible, releases)
    save("queue_size", queue, QUEUE_SCHEMA)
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
