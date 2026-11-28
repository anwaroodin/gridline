"""Which releases are held? Store each raw release once and read it back."""

import hashlib
import sys
from datetime import UTC, date, datetime
from pathlib import Path

import polars as pl

from gridline.sources import SOURCES, apikey, http, published_from_name, secret

DATA = Path("data")  # derived Parquet, gitignored
# archive/<source>/<sha256>.csv + snapshots.csv, committed: the registers keep no history
ARCHIVE = Path("archive")
SNAP_SCHEMA = {
    "snapshot_id": pl.String,
    "source": pl.String,
    "fetched_at": pl.Datetime("us"),  # naive UTC: Windows lacks tzdata
    "published": pl.Date,
    "sha256": pl.String,
    "raw_path": pl.String,
    "rows": pl.Int64,
}


def raw(snap: dict) -> bytes:
    """A snapshot's bytes: from archive/, or for Release-hosted history downloaded once and
    cached in data/cache/ (gitignored). Refuses bytes whose sha256 isn't the manifest's."""
    path, cached = snap["raw_path"], DATA / "cache" / snap["sha256"]
    if not path.startswith("http"):
        blob = Path(path).read_bytes()
    elif cached.exists():
        blob = cached.read_bytes()
    else:
        blob = http(path)
    if hashlib.sha256(blob).hexdigest() != snap["sha256"]:
        raise ValueError(
            f"{path}: sha256 differs from the manifest, refusing to parse it"
        )
    if path.startswith("http") and not cached.exists():
        cached.parent.mkdir(parents=True, exist_ok=True)
        cached.write_bytes(blob)
    return blob


def manifest(source: str = "tec") -> pl.DataFrame | None:
    path = ARCHIVE / source / "snapshots.csv"
    return pl.read_csv(path, schema=SNAP_SCHEMA) if path.exists() else None


def archive(
    blob: bytes,
    url: str,
    published: date | None,
    source: str = "tec",
    force: bool = False,
    hosted: str | None = None,
) -> None:
    """Store a release of `source` unless its hash is known. With `hosted` (a GitHub
    Release asset URL) only the manifest row is written and raw_path points there.

    Refuses anything its parser rejects or that has 0 rows, and (unless `force`) a release
    with under half the rows of the release before it: a truncated download would
    otherwise be committed forever and replayed as mass `withdrawn` events, or one that
    lost the Project IDs the release before it had."""
    parse = SOURCES[source]["parse"]
    sha = hashlib.sha256(blob).hexdigest()
    snaps = manifest(source)
    if snaps is not None and sha in snaps["sha256"].to_list():
        print(f"skip {url}: already archived as {sha[:12]}")
        return
    try:
        rows = parse(blob)
    except ValueError as e:
        sys.exit(f"refusing {url}: {e}")
    if not rows:
        sys.exit(f"refusing {url}: 0 data rows")
    # compare with the release just before this one, so backfilling old releases works
    before = None if snaps is None else snaps.filter(pl.col("published") <= published)
    if before is not None and before.height and not force:
        last = before.sort("published", "fetched_at").row(-1, named=True)
        if len(rows) < last["rows"] / 2:
            sys.exit(
                f"refusing {url}: {len(rows)} rows, under half of the release before it"
                f" ({last['rows']}); rerun with --force if it is real"
            )
        # a renamed or dropped Project ID column would re-key every row by name:
        # every project `withdrawn` and `added` again
        had_ids = any(r["project_id"] for r in parse(raw(last)))
        if had_ids and not any(r["project_id"] for r in rows):
            sys.exit(
                f"refusing {url}: no Project IDs, but the release before it had them;"
                " rerun with --force if it is real"
            )
    folder = ARCHIVE / source
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{sha}.csv"
    if not hosted:
        path.write_bytes(blob)
    row = {
        "snapshot_id": sha[:12],
        "source": url,
        "fetched_at": datetime.now(UTC).replace(tzinfo=None),
        "published": published,
        "sha256": sha,
        "raw_path": hosted or path.as_posix(),
        "rows": len(rows),
    }
    new = pl.DataFrame([row], schema=SNAP_SCHEMA)
    (new if snaps is None else pl.concat([snaps, new])).write_csv(
        folder / "snapshots.csv"
    )
    print(
        f"archived {url} -> {row['raw_path']} ({len(rows)} rows, published {published})"
    )


def fetch(sources: list[str] | None = None, force: bool = False) -> None:
    """Archive new releases of each source. One failing source doesn't stop the others;
    the run exits non-zero at the end, after the rest are archived."""
    failed = []
    for name in sources or SOURCES:
        try:
            for url, published in SOURCES[name]["find"]():
                blob = http(url, apikey(SOURCES[name].get("key")))
                archive(blob, url, published, name, force)
        # anything one source throws (refusal, HTTP error, odd JSON) must not skip the
        # next source: a missed release is lost for good
        except (Exception, SystemExit) as e:  # noqa: BLE001
            print(f"FAILED {name}: {e}", file=sys.stderr)
            failed.append(f"{name}: {e}")
    if failed:
        sys.exit("\n".join(failed))


def backfill(
    files: list[str],
    force: bool = False,
    source: str = "tec",
    release: str | None = None,
) -> None:
    """Archive past releases from local files or URLs; the release date must be in the file
    name. With `release` (a GitHub Release download URL ending in /) the files are meant to
    be uploaded there: only their manifest rows are committed, pointing at release + name."""
    for src in files:
        published = published_from_name(Path(src).name)
        if not published:
            sys.exit(
                f"{src}: no date in file name, rename it like tec-register-28-february-2025.csv"
            )
        archive(
            http(src) if src.startswith("http") else Path(src).read_bytes(),
            src,
            published,
            source,
            force,
            release and release + Path(src).name,
        )


def check(today: date | None = None, sources: list[str] | None = None) -> None:
    """Exit non-zero when a source's newest release is older than its stale_days."""
    stale = []
    for name in sources or SOURCES:
        key = SOURCES[name].get("key")
        if key and not secret(key):
            print(f"{name}: not checked, {key} is not set")
            continue
        snaps = manifest(name)
        newest = None if snaps is None else snaps["published"].max()
        age = None if newest is None else ((today or date.today()) - newest).days
        msg = f"{name}: newest release {newest} ({age} days old)"
        print(msg)
        if age is None or age > SOURCES[name]["stale_days"]:
            stale.append(msg)
    if stale:
        sys.exit("stale: " + "; ".join(stale))
