"""Gridline: track GB grid-connection registers over time.

Flow: `fetch` downloads each source's current release (SOURCES), and `archive` stores its raw
bytes as archive/<source>/<sha256>.csv plus a row in archive/<source>/snapshots.csv (both
committed). `diff` replays every archived release in publication order and writes
data/project_version.parquet (each row with valid_from / valid_to) and data/event.parquet (typed
changes between releases), and groups the rows into projects: data/project.parquet, one row
per project with a Gridline ID (`GL-` + 8 characters) kept stable by the committed ledger
archive/project_ids.csv, and data/project_link.parquet, one row per register row. TEC rows are
matched on Project ID + Stage, ECR rows on the DNO's row ID. `low_confidence` marks rows that key
cannot match one-to-one: no ID (name-based fallback key) or a key repeated within one release. A
row that leaves a release while another arrives with the same export meter number (MPAN) or a
near-identical name at the same GSP continues as one row (`renamed` when its name changed), also
low_confidence.
data/queue_size.parquet is the real queue size: MW waiting by month, technology, area and gate,
simply added up, with each staged TEC project counted once, and with regional rows that repeat
a national project taken off (once_certain_mw: certain links; once_possible_mw: possible matches
too). `site` turns data/*.parquet into the JSON the website is built from (web/data/)
and fetches (web/public/data/: a search index, and each project's detail in 32 files).

Modules, each importing only from the ones above it:
  parse      one release's bytes -> rows
  reference  the lookup tables in reference/ (GSPs)
  sources    where each register is downloaded from
  archive    the releases held, stored once each
  history    how each row changed between releases
  jev        Jev's saved answers
  matching   which regional rows are a national project
  queue      the real queue size by month
  projects   rows grouped into projects with lasting IDs
  cli        the `gridline` command and the build
"""

from gridline.cli import main

__all__ = ["main"]
