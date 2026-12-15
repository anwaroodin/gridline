"""tec-register-19-november-2026.csv: 10 verbatim lines of the real 19 Nov 2026 release.
tec-register-01-december-2026-EDITED.csv: the same rows with hand edits (only one release is retrievable):
PRO-001651 total 275 -> 300 MW; PRO-000368 date +91 days; PRO-000950 -> Built, 0 -> 35 MW connected;
PRO-003518 gate -> 2; PRO-000026 -> Under Construction; PRO-001624-1 connected 200 -> 250 MW (no event);
PRO-000398 -> Built with 0 MW (no `connected`) and MW Increase "TBC"; PRO-003578 removed;
PRO-002010 gets a second line with the same Project ID and blank Stage; one new PV row with no Project ID."""

from datetime import date

from helpers import FIX

from gridline.history import build
from gridline.parse import ROW_SCHEMA, parse_ecr, parse_tec
from gridline.reference import gsp
from gridline.sources import published_from_name


def test_events_between_fixtures():
    snaps = [
        (p.stem, published_from_name(p.name), parse_tec(p.read_bytes()))
        for p in sorted(
            FIX.glob("tec-register-*.csv"), key=lambda p: published_from_name(p.name)
        )
    ]
    events, versions = build(snaps)
    got = {
        (
            e["project_number"] or e["project_name"],
            e["event_type"],
            e["new_value"],
            e["days"],
            e["low_confidence"],
        )
        for e in events
    }
    assert got == {
        ("PRO-001651", "capacity_changed", "300.0", None, False),
        ("PRO-000368", "date_slipped", "2026-11-30", 91, False),
        ("PRO-000950", "status_changed", "Built", None, False),
        ("PRO-000950", "connected", "35.0", None, False),
        ("PRO-000398", "status_changed", "Built", None, False),
        ("PRO-003518", "gate_assigned", "2", None, False),
        (
            "PRO-000026",
            "status_changed",
            "Under Construction/Commissioning",
            None,
            False,
        ),
        ("PRO-003578", "withdrawn", None, None, False),
        (
            "PRO-002010",
            "added",
            None,
            None,
            True,
        ),  # repeated Project ID + Stage: can't match one-to-one
        (
            "Example New Solar",
            "added",
            None,
            None,
            True,
        ),  # no Project ID: normalised name key
    }
    assert len(events) == len(got)
    assert (
        next(r for r in snaps[1][2] if r["project_number"] == "PRO-000398")["mw_change"]
        is None
    )  # "TBC"
    # 9 rows kept from the first release + 2 added rows
    assert sum(v["valid_to"] is None for v in versions) == 11
    assert [v["valid_to"] for v in versions if v["project_number"] == "PRO-003578"] == [
        snaps[1][1]
    ]


def row(**kw):
    return {**dict.fromkeys(ROW_SCHEMA), "project_name": "P", **kw}


def kinds(snaps):
    return sorted((e["key"], e["event_type"]) for e in build(snaps)[0])


def test_stage_split_stays_one_project():
    """tec-stage-split-*.csv: the real PRO-000366 rows. On 19 Nov it is one row with no
    Stage; on 23 Nov the same Project ID has Stage 1 (1,365 MW, Built) and Stage 2
    (1,400 MW, Scoping)."""
    snaps = [
        (p.stem, published_from_name(p.name), parse_tec(p.read_bytes()))
        for p in sorted(FIX.glob("tec-stage-split-*.csv"))
    ]
    events, _ = build(snaps)
    pid = "a0l4L0000005itwQAA"
    assert [(e["event_type"], e["old_value"], e["new_value"]) for e in events] == [
        ("stage_split", f"{pid}|", f"{pid}|1;{pid}|2")
    ]
    # the 1 Dec 2026 release wrote stages as "1.00": the same rows, so no events
    later = FIX.joinpath("tec-stage-split-23-november-2026.csv").read_bytes()
    padded = later.replace(b",1,1365,", b",1.00,1365,").replace(b",2,0,", b",2.00,0,")
    assert padded != later
    d3 = date(2026, 12, 1)
    assert build(snaps + [("s3", d3, parse_tec(padded))])[0] == events
    # a lone rename (blank -> "1") is not a split: still withdrawn + added
    d1, d2 = date(2026, 11, 19), date(2026, 12, 1)
    a = [row(project_id="X", stage=None)]
    b = [row(project_id="X", stage="1")]
    assert kinds([("s1", d1, a), ("s2", d2, b)]) == [
        ("X|", "withdrawn"),
        ("X|1", "added"),
    ]
    # ECR rows (no Stage) repeated under one ID are not a split
    c = [row(project_id="S"), row(project_id="S")]
    assert kinds([("s1", d1, [row(project_id="S")]), ("s2", d2, c)]) == [
        ("S|#2", "added")
    ]


def test_build_paths_across_three_releases():
    d = [date(2026, 11, 19), date(2026, 11, 22), date(2026, 11, 26)]
    snaps = [
        ("s1", d[0], [row(project_id="A", gate="2"), row(project_id="B")]),
        # A: gate removed, date set from blank (neither emits today); B gone
        ("s2", d[1], [row(project_id="A", effective_from=d[2])]),
        # B back again; A's date cleared (emits nothing)
        ("s3", d[2], [row(project_id="A"), row(project_id="B")]),
    ]
    events, versions = build(snaps)
    assert [(e["snapshot_id"], e["key"], e["event_type"]) for e in events] == [
        ("s2", "B|", "withdrawn"),
        ("s3", "B|", "added"),
    ]
    # B has two closed-off intervals, not one spanning its absence
    b = [(v["valid_from"], v["valid_to"]) for v in versions if v["key"] == "B|"]
    assert sorted(b, key=str) == [(d[0], d[1]), (d[2], None)]
    # A changed twice (gate, date), so three versions
    assert len([v for v in versions if v["key"] == "A|"]) == 3


def test_rows_that_leave_are_written_in_key_order():
    """Versions closed because their row left come out sorted, so the file is the same on
    every run (set order changes with Python's hash seed)."""
    d1, d2 = date(2026, 11, 19), date(2026, 11, 22)
    keys = [f"P{i:02}" for i in range(40)]
    _, versions = build(
        [("s1", d1, [row(project_id=k) for k in reversed(keys)]), ("s2", d2, [])]
    )
    assert [v["key"] for v in versions] == [f"{k}|" for k in keys]


def test_history_without_ids_borrows_them():
    # workbook month (no IDs) then CSV month (IDs): one project, not removed + added
    d1, d2 = date(2026, 9, 14), date(2026, 10, 12)
    site = {"project_name": "Three Lochs Hydro", "connection_site": "GRUDIE BRIDGE"}
    old = [row(**site, mw_total=2.0), row(project_name="Gone", mw_total=1.0)]
    new = [row(**site, mw_total=2.5, project_id="SSEN0711")]
    events, _ = build([("x", d1, old), ("c", d2, new)])
    assert [(e["key"], e["event_type"], e["low_confidence"]) for e in events] == [
        ("n:gone|||", "withdrawn", True),
        ("SSEN0711|", "capacity_changed", True),
    ]


def test_gsp_renamed_by_the_register_keeps_the_key():
    # SSEN switched from GSP codes to names in Oct 2023
    assert gsp("MELK") == gsp("MELKSHAM GSP") == "MELK_1"
    assert gsp("BERB2") == gsp("BERRYBURN GRID")  # not in NESO's list
    # SSEN's old BRAC is Braco, a different GSP from Braco West
    assert gsp("BRAC") != gsp("BRACO WEST GRID")
    assert gsp("Somewhere New GSP") == "somewhere new"  # unknown: its name
    d1, d2 = date(2023, 9, 15), date(2023, 10, 15)
    site = {"project_name": "Rosebank Farm", "plant_type": "SOLAR", "mw_total": 5.0}
    old = [row(**site, connection_site="MELK")]
    new = [row(**site, connection_site="MELKSHAM GSP")]
    assert kinds([("s1", d1, old), ("s2", d2, new)]) == []


def test_npg_workbook_site_id_and_repeated_names():
    # NPg workbooks since May 2026 carry the CSV's ID as "Unique Site Identifier"
    blob = (FIX / "npg-ecr-1mw-13-november-2026.csv").read_bytes()
    blob = blob.replace(b"ecrid,", b"Unique Site Identifier,", 1)
    assert parse_ecr(blob)[0]["project_id"].startswith("NPg")
    # two rows, one name: the ID is borrowed by capacity, not by file order
    d1, d2 = date(2026, 4, 14), date(2026, 5, 14)
    a, b = (
        row(project_name="Pillswood Farm", mw_total=49.9),
        row(project_name="Pillswood Farm", mw_total=20.0),
    )
    old = [a, b]
    new = [{**b, "project_id": "N2"}, {**a, "project_id": "N1"}]
    assert kinds([("s1", d1, old), ("s2", d2, new)]) == []


def test_renamed_rows_continue_as_one():
    d = [date(2024, 6, 15), date(2024, 7, 10), date(2024, 8, 8)]
    site = {"connection_site": "Knaresborough", "plant_type": "Waste", "mw_total": 2.0}
    a = row(project_name="Alne Material Recycling Facility", **site)
    b = row(project_name="Alne Materials Recycling Facility", **site)
    # a respelt name continues the row, and the next release keeps its key
    events, versions = build([("s1", d[0], [a]), ("s2", d[1], [b]), ("s3", d[2], [b])])
    assert [(e["event_type"], e["new_value"], e["low_confidence"]) for e in events] == [
        ("renamed", "Alne Materials Recycling Facility", True)
    ]
    assert len({v["key"] for v in versions}) == 1
    # the same export meter links two unrelated-looking names
    old = [row(project_name="Kingspan", mpan="2380000303419", **site)]
    new = [row(project_name="Hurricane Park", mpan="2380000303419", **site)]
    assert [
        e["event_type"] for e in build([("s1", d[0], old), ("s2", d[1], new)])[0]
    ] == ["renamed"]
    # a placeholder name replaced by the site name: same GSP, technology, MW, date, status
    old = [row(project_name="49.9MW BATTERY", effective_from=d[2], **site)]
    new = [row(project_name="Drum Farm BESS", effective_from=d[2], **site)]
    assert [
        e["event_type"] for e in build([("s1", d[0], old), ("s2", d[1], new)])[0]
    ] == ["renamed"]


def test_different_projects_are_not_relinked():
    d1, d2 = date(2024, 6, 15), date(2024, 7, 10)
    site = {"connection_site": "CARRADALE", "plant_type": "WIND", "mw_total": 47.5}
    # another phase number is another project, even when everything else matches
    old = [row(project_name="Beinn an Tuirc 2", **site)]
    new = [row(project_name="Beinn an Tuirc 3", **site)]
    assert kinds([("s1", d1, old), ("s2", d2, new)]) == [
        ("n:beinn an tuirc 2|CAAD_P|wind|", "withdrawn"),
        ("n:beinn an tuirc 3|CAAD_P|wind|", "added"),
    ]
    # two rows with their own IDs: the IDs decide, however alike the rest is
    old = [row(project_name="Glen Farm", project_id="SSEN0001", **site)]
    new = [row(project_name="Glen Farm", project_id="SSEN0002", **site)]
    assert kinds([("s1", d1, old), ("s2", d2, new)]) == [
        ("SSEN0001|", "withdrawn"),
        ("SSEN0002|", "added"),
    ]
