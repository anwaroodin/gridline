"""Reading a release: column names, guards and the XLSX path."""

import json
from datetime import date

import pytest
from helpers import FIX

from gridline.archive import archive, fetch, manifest
from gridline.parse import parse_ecr, parse_num, parse_tec
from gridline.sources import CKAN, published_from_name


def test_parsing_guards(tmp_path, monkeypatch, offline):
    real = (FIX / "tec-register-19-november-2026.csv").read_bytes()
    # renamed date column (Ofgem proposal) still maps to effective_from
    renamed = parse_tec(real.replace(b"MW Effective From", b"Planned Connection Date"))
    assert [r["effective_from"] for r in renamed] == [
        r["effective_from"] for r in parse_tec(real)
    ]
    # both date headers during the rename: the blank one must not wipe the filled one
    lines = real.split(b"\r\n")
    both = b"\r\n".join(
        [lines[0] + b",Planned Connection Date"] + [ln + b"," for ln in lines[1:] if ln]
    )
    assert [r["effective_from"] for r in parse_tec(both)] == [
        r["effective_from"] for r in parse_tec(real)
    ]
    # a required column missing is an error, not silent nulls
    with pytest.raises(ValueError, match="status"):
        parse_tec(real.replace(b"Project Status", b"Status Of Project"))
    assert published_from_name("ecr-19-sept-2026.csv") == date(2026, 9, 19)
    assert published_from_name("ecr-19-september-2026.csv") == date(2026, 9, 19)
    assert (
        parse_num("nan") is None
        and parse_num("inf") is None
        and parse_num("1,200.5") == 1200.5
    )

    # archive refuses non-TEC or empty blobs and writes nothing
    monkeypatch.chdir(tmp_path)
    for junk in [
        b"<!doctype html><title>503</title>",
        b"",
        real.splitlines(keepends=True)[0],
    ]:
        with pytest.raises(SystemExit):
            archive(junk, "junk", None)
    assert not (tmp_path / "archive").exists()

    # fetch: date comes from the URL file name, not the resource UUID; null last_modified is fine
    url = "https://x/dataset/1d2e/resource/9f8a/download/tec-register-19-november-2026.csv"
    ckan = {
        "result": {
            "resources": [
                {"format": None, "url": "https://x/readme"},
                {"format": "CSV", "url": url, "last_modified": None},
            ]
        }
    }
    offline(
        lambda u, h=None: json.dumps(ckan).encode() if u == CKAN else real,
    )
    fetch(["tec"])
    assert manifest()["published"].to_list() == [published_from_name(url)]
    # an unrelated CSV in the dataset is skipped, not fatal
    guide = "https://x/download/tec-guidance-notes.csv"
    ckan["result"]["resources"].insert(0, {"format": "CSV", "url": guide})
    fetch(["tec"])
    assert manifest().height == 1
    # no date anywhere -> clear exit instead of a crash
    ckan["result"]["resources"][-1]["url"] = "https://x/download/tec-register.csv"
    with pytest.raises(SystemExit, match="no date"):
        fetch(["tec"])


def test_ssen_xlsx_matches_csv():
    """ssen-ecr-1mw-13-november-2026.xlsx: the same 10 rows as the CSV fixture, taken from
    SSEN's real Nov 2026 workbook (sheet "Register Part 1 - >=1MW", title row above the
    header, typed cells), personal fields blanked. The workbook has no Unique ID column."""
    xlsx = parse_ecr((FIX / "ssen-ecr-1mw-13-november-2026.xlsx").read_bytes())
    csv_ = parse_ecr((FIX / "ssen-ecr-1mw-13-november-2026.csv").read_bytes())
    assert [{**r, "project_id": None} for r in csv_] == xlsx


def test_repd(tmp_path, monkeypatch, offline):
    """REPD's CSV is cp1252, dates dd/mm/yyyy; it is found as a GOV.UK attachment."""
    from gridline.parse import parse_repd
    from gridline.sources import REPD

    head = (
        "Old Ref ID,Ref ID,Operator (or Applicant),Site Name,Technology Type,"
        "Installed Capacity (MWelec),Development Status (short),Country,"
        "Under Construction,Operational,X-coordinate,Y-coordinate"
    )
    row = "N00053B,1,RWE,Ffestiniog – Upper,Pumped Storage,360,Operational,Wales ,,01/01/1963,267000,345000"
    blob = f"{head}\r\n{row}\r\n".encode("cp1252")
    (r,) = parse_repd(blob)
    assert (r["project_id"], r["project_name"], r["country"], r["mw_total"]) == (
        "1",
        "Ffestiniog – Upper",
        "Wales",
        360.0,
    )
    assert r["operational"] == date(1963, 1, 1) and r["under_construction"] is None
    assert (r["x"], r["y"]) == (267000.0, 345000.0)
    with pytest.raises(ValueError, match="operational"):
        parse_repd(blob.replace(b"Operational,X", b"Live,X"))
    page = {
        "public_updated_at": "2026-11-13T12:00:02+00:00",
        "details": {
            "attachments": [{"url": "https://x/r.xlsx"}, {"url": "https://x/r.csv"}]
        },
    }
    offline(
        lambda u, h=None: {REPD: json.dumps(page).encode(), "https://x/r.csv": blob}[u]
    )
    monkeypatch.chdir(tmp_path)
    fetch(["repd"])
    assert manifest("repd")["published"].to_list() == [date(2026, 11, 13)]
