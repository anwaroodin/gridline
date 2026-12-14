"""End to end: fetch a real release, run the build, and check what it writes."""

import json
import sys
from datetime import date
from pathlib import Path

import polars as pl
import pytest
from helpers import FIX, linked, ssen_ver, ver

from gridline import cli
from gridline.archive import fetch, manifest
from gridline.cli import diff, main
from gridline.matching import match
from gridline.parse import parse_date, parse_ecr, parse_tec
from gridline.sources import EMBEDDED_CKAN, NPG, SSEN_CKAN


def test_ssen_ecr(tmp_path, monkeypatch, offline):
    """ssen-ecr-1mw-*.csv: 10 rows each of SSEN's real Oct and Nov 2026 >=1 MW CSVs, with
    MPANs, customer name and address blanked. 7 sites are in both; 3 left, 3 arrived."""
    oct_ = (FIX / "ssen-ecr-1mw-12-october-2026.csv").read_bytes()
    nov = (FIX / "ssen-ecr-1mw-13-november-2026.csv").read_bytes()
    rows = {r["project_id"]: r for r in parse_ecr(nov)}
    assert len(rows) == 10
    r = rows["SSEN0703"]  # "SSEN0703-1MW-ACCEPTED TO CONNECT"
    assert (r["status"], r["mw_total"], r["effective_from"], r["connection_site"]) == (
        "accepted to connect",
        37.0,
        date(2026, 9, 30),
        "FETTERSSO GRID",
    )
    # connected: capacity from the other column; "DATA NOT AVAILABLE" date -> None
    r = rows["SSEN0001"]
    assert (r["status"], r["mw_total"], r["effective_from"]) == (
        "connected",
        4.275,
        None,
    )
    assert rows["SSEN0714"]["plant_type"].startswith("SOLAR;STORED ENERGY")
    assert parse_date("46336") == date(2026, 11, 10)
    assert parse_date("2024-03-07T00:00:00+00:00") == date(2024, 3, 7)
    assert parse_date("17/07/2026 00:00") == date(2026, 7, 17)

    # fetch: only the >=1 MW CSVs, oldest first, dated by last_modified
    url = "https://data-api.ssen.co.uk/dataset/x/resource/{}/download/{}".format
    res = [
        {
            "format": "XLSX",
            "url": url(1, "embedded-capacity-register-4.0_november_2026.xlsx"),
        },
        {
            "format": "CSV",
            "url": url(2, "ssen_ecr_part_1_1mw_november_2026_csv.csv"),
            "last_modified": "2026-11-13T10:33:35.355884",
        },
        {"format": "CSV", "url": url(3, "ssen_ecr_part_1_50kw_november_2026_csv.csv")},
        {
            "format": "CSV",
            "url": url(4, "ssen_ecr_part_1_1mw_october_2026_csv.csv"),
            "last_modified": "2026-10-12T16:05:19.020109",
        },
        {"format": "CSV", "url": url(5, "embedded-capacity-register-attributes.csv")},
    ]
    blobs = {
        SSEN_CKAN: json.dumps({"result": {"resources": res}}).encode(),
        res[1]["url"]: nov,
        res[3]["url"]: oct_,
    }
    offline(lambda u, h=None: blobs[u])
    monkeypatch.chdir(tmp_path)
    fetch(["ssen"])
    assert manifest("ssen")["published"].to_list() == [
        date(2026, 10, 12),
        date(2026, 11, 13),
    ]
    diff()
    ev = pl.read_parquet("data/event.parquet")
    assert set(ev["register"]) == {"ssen"}
    assert sorted(zip(ev["event_type"], ev["source_id"])) == [
        ("added", "SSEN1514"),
        ("added", "SSEN1515"),
        ("added", "SSEN1516"),
        ("removed_from_register", "SSEN0737"),
        ("removed_from_register", "SSEN0756"),
        ("removed_from_register", "SSEN1265"),
    ]
    assert not ev["low_confidence"].any()
    # every row is a project of its own, under an ID that a rebuild keeps
    links = pl.read_parquet("data/project_link.parquet")
    assert links.height == pl.read_parquet("data/project.parquet").height == 13
    assert set(ev["project_id"]) <= set(links["project_id"])
    # SSEN0703 was due 30 Sep 2026 and still waits on 13 Nov: overdue. SSEN0001 is connected
    project = pl.read_parquet("data/project.parquet")
    by = {p["source_ids"]: p for p in project.iter_rows(named=True)}
    p = by["ssen:SSEN0703"]
    assert (p["overdue"], p["technology"]) == (True, "onshore wind")
    assert p["area"] and p["developer"] is None  # customer names blanked in the fixture
    assert not by["ssen:SSEN0001"]["overdue"]
    ledger = Path("archive/project_ids.csv").read_text()
    diff()
    assert Path("archive/project_ids.csv").read_text() == ledger
    assert pl.read_parquet("data/project_link.parquet").equals(links)
    assert Path("data/event.csv").exists()

    # the website's JSON: every project in exactly one file, with its rows and events
    # nested, and in the search index once
    cli.site()
    site = {
        f.stem: json.loads(f.read_text(encoding="utf-8"))
        for f in Path("web/data").glob("*.json")
    }
    site["projects"] = []
    for f in Path("web/public/data/projects").glob("*.json"):
        shard = json.loads(f.read_text(encoding="utf-8"))
        assert {p["project_id"][3] for p in shard} == {f.stem}
        site["projects"] += shard
    assert len(site["projects"]) == len(links["project_id"].unique())
    assert {p["project_id"] for p in site["projects"]} == set(links["project_id"])
    index = json.loads(Path("web/public/data/search.json").read_text(encoding="utf-8"))
    assert sorted(r[0] for r in index["rows"]) == sorted(set(links["project_id"]))
    assert index["columns"][0] == "project_id" and "overdue" in index["columns"]
    assert sum(len(p["rows"]) for p in site["projects"]) == links.height
    assert sum(len(p["events"]) for p in site["projects"]) == ev.height
    gone = next(p for p in site["projects"] if "SSEN0737" in p["source_ids"])
    assert [e["event_type"] for e in gone["events"]] == ["removed_from_register"]
    queue = pl.read_parquet("data/queue_size.parquet")
    assert len(site["queue"]) == queue.height
    assert (
        sum(r["once_certain_mw"] for r in site["queue"])
        == queue["once_certain_mw"].sum()
    )
    assert [r["published"] for r in site["releases"]] == ["2026-10-12", "2026-11-13"]


def test_npg_ecr(tmp_path, monkeypatch, offline):
    """npg-ecr-1mw-13-november-2026.csv: 5 connected + 5 accepted rows of NPg's real
    Nov 2026 export (1 MW and over), with MPANs, customer name and address blanked."""
    blob = (FIX / "npg-ecr-1mw-13-november-2026.csv").read_bytes()
    rows = {r["project_id"]: r for r in parse_ecr(blob)}
    assert len(rows) == 10
    r = rows["NPg15-000863"]
    assert (r["project_name"], r["status"], r["mw_total"], r["connection_site"]) == (
        "Maiden Hill Farm BESS",
        "accepted to connect",
        99.4,
        "Stella South",
    )
    assert rows["NPg23-001124"]["mw_total"] == 18.07
    # NPg never fills Target Energisation Date ("Data Not Available")
    assert all(r["effective_from"] is None for r in rows.values())

    meta = {"metas": {"default": {"data_processed": "2026-11-13T16:54:55+00:00"}}}
    export = f"{NPG}/exports/csv?delimiter=%2C"
    blobs = {NPG: json.dumps(meta).encode(), export: blob.splitlines()[0]}
    offline(lambda u, h=None: blobs[u])
    monkeypatch.chdir(tmp_path)
    # a login-gated portal answers HTTP 200 with the header only
    with pytest.raises(SystemExit, match="0 data rows"):
        fetch(["npg"])
    blobs[export] = blob
    fetch(["npg"])
    # a real shrink (e.g. projects moved to Gate 1) is refused, then forced through
    blobs[export] = b"\r\n".join(blob.splitlines()[:4])
    blobs[NPG] = json.dumps(meta).replace("11-13", "12-11").encode()
    with pytest.raises(SystemExit, match="under half"):
        fetch(["npg"])
    monkeypatch.setattr(sys, "argv", ["gridline", "fetch", "--force", "npg"])
    main()
    assert manifest("npg")["rows"].to_list() == [10, 3]
    # a crash inside one source is reported, not raised past the others
    blobs[NPG] = b"[]"  # TypeError, not caught before
    with pytest.raises(SystemExit, match="npg: list indices"):
        fetch(["npg"])


def test_embedded_register(tmp_path, monkeypatch, offline):
    """embedded-register-23-november-2026.csv: the first 5 rows of NESO's Embedded Register
    (embedded projects in Scotland with a transmission agreement), verbatim."""
    blob = (FIX / "embedded-register-23-november-2026.csv").read_bytes()
    rows = parse_tec(blob)
    assert len(rows) == 5
    r = rows[0]
    assert (r["project_name"], r["project_number"], r["host_to"], r["gate"]) == (
        "180/181 Clynelish Muir BESS",
        "PRO-003597",
        "SHET",
        "1",
    )
    assert r["mw_total"] == 50 and r["effective_from"] == date(2030, 10, 31)
    url = "https://api.neso.energy/dataset/x/resource/y/download/embedded-register-23-november-2026.csv"
    res = [{"format": "CSV", "url": url}, {"format": "PDF", "url": "guidance.pdf"}]
    blobs = {
        EMBEDDED_CKAN: json.dumps({"result": {"resources": res}}).encode(),
        url: blob,
    }
    offline(lambda u, h=None: blobs[u])
    monkeypatch.chdir(tmp_path)
    fetch(["embedded"])
    assert manifest("embedded")["published"].to_list() == [date(2026, 11, 23)]
    # its rows are matched to ECR rows like TEC rows: Clynelish Muir is in SSEN's north
    monkeypatch.setattr("gridline.jev.ANSWERS", tmp_path / "jev_answers.csv")
    clynelish = ver("embedded", f"{r['project_id']}|", **r)
    ssen = ssen_ver(
        "CLYNELISH MUIR BESS",
        "BRORA",
        50.0,
        "accepted to connect",
        plant_type="STORED ENERGY",
    )
    assert linked(match([clynelish, ssen])[0]) == [
        (clynelish["key"], "n:CLYNELISH MUIR BESS", "rule")
    ]


def test_site_lists_possible_matches_both_ways(tmp_path, monkeypatch):
    from gridline.archive import SNAP_SCHEMA
    from gridline.history import EVENT_SCHEMA, VERSION_SCHEMA
    from gridline.matching import POSSIBLE_SCHEMA, REPD_SCHEMA
    from gridline.projects import LINK_SCHEMA, PROJECT_SCHEMA
    from gridline.queue import QUEUE_SCHEMA

    monkeypatch.chdir(tmp_path)
    Path("data").mkdir()
    snap = {**SNAP_SCHEMA, "register": pl.String}
    for name, schema, rows in (
        ("project", PROJECT_SCHEMA, None),
        ("project_link", LINK_SCHEMA, []),
        ("project_version", VERSION_SCHEMA, []),
        ("event", EVENT_SCHEMA, []),
        ("source_snapshot", snap, []),
        ("queue_size", QUEUE_SCHEMA, []),
        ("repd_link", REPD_SCHEMA, []),
        (
            "possible_match",
            POSSIBLE_SCHEMA,
            [{"project_id": "GL-B", "other_project_id": "GL-A", "probability": 0.7}],
        ),
    ):
        if rows is None:  # three projects
            rows = [{"project_id": f"GL-{x}", "name": x} for x in "ABC"]
        pl.DataFrame(rows, schema=schema).write_parquet(f"data/{name}.parquet")
    cli.site()
    site = [
        p
        for f in Path("web/public/data/projects").glob("*.json")
        for p in json.loads(f.read_text(encoding="utf-8"))
    ]
    possible = {p["project_id"]: p["possible"] for p in site}
    assert possible == {
        "GL-A": [{"other": "GL-B", "probability": 0.7, "other_name": "B"}],
        "GL-B": [{"other": "GL-A", "probability": 0.7, "other_name": "A"}],
        "GL-C": [],
    }
