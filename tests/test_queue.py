"""The real queue size and its technology labels."""

from datetime import date

import pytest
from helpers import ssen_ver, ver

from gridline.queue import check_queue, queue_size, technology


def test_technology_labels():
    """Real TEC plant types: pumped storage is not a battery and hydrogen is not hydro."""
    label = technology
    assert label("Pump Storage") == "pumped hydro"
    assert label("Energy Storage System") == "battery"
    assert label("Pump Storage;Wind Onshore") == "hybrid"
    assert label("Hydro") == label("HYDRO - OTHER") == "hydro"
    assert label("Hydrogen") == "hydrogen"
    assert label("Demand;Hydrogen") == "demand"
    assert label("Wind Offshore") == "offshore wind"


def test_queue_size():
    """Hornsea-style stages count once; a regional row inside a national project and a
    possible match come off; a register only feeds months its release is fresh for; a
    TEC row on a local network is counted apart from one wired to the national grid."""
    tec = {"host_to": "SHET", "agreement_type": "Direct Connection", "gate": "2"}
    rows = [
        # TEC repeats earlier stages: 2,250 MW then 3,000 MW is a 3,000 MW project
        ver(
            "tec",
            "H|1",
            project_id="H",
            stage="1",
            mw_total=2250.0,
            mw_connected=0.0,
            plant_type="Wind Offshore",
            **tec,
        ),
        ver(
            "tec",
            "H|2",
            project_id="H",
            stage="2",
            mw_total=3000.0,
            mw_connected=0.0,
            plant_type="Wind Offshore",
            **tec,
        ),
        ver(
            "tec",
            "B|",
            project_id="B",
            mw_total=50.0,
            mw_connected=0.0,
            plant_type="Energy Storage System",
            **{**tec, "gate": None, "agreement_type": "Embedded"},
        ),
        ver(
            "tec",
            "S|",
            project_id="S",
            mw_total=30.0,
            mw_connected=0.0,
            plant_type="PV Array (Photo Voltaic/solar)",
            **tec,
        ),
        # the battery again on SSEN's list (a certain link) and the solar farm (possible)
        ssen_ver(
            "BATTERY", "ABERNETHY", 50.0, "accepted to connect", plant_type="Battery"
        ),
        ssen_ver("SOLAR", "ABERNETHY", 30.0, "accepted to connect", plant_type="Solar"),
        ssen_ver("FARM", "BOTLEY WOOD", 10.0, "accepted to connect", plant_type="Wind"),
    ]
    # an older SSEN release, gone stale by the end of September
    old = ver(
        "ssen",
        "n:FARM",
        project_name="FARM",
        connection_site="BOTLEY WOOD",
        mw_total=8.0,
        status="accepted to connect",
        plant_type="Wind",
        valid_from=date(2026, 8, 14),
        valid_to=date(2026, 11, 13),
    )
    rows[-1]["valid_from"] = date(2026, 11, 13)
    rows[4]["valid_from"] = date(2026, 8, 14)  # the battery was on the August list too
    ids = {(r["register"], r["key"]): r["key"] for r in [*rows, old]}
    ids["ssen", "n:BATTERY"] = "B|"
    possible = [(("tec", "S|"), ("ssen", "n:SOLAR"), 0.6, "")]
    releases = {
        "tec": [date(2026, 11, 19)],
        "ssen": [date(2026, 8, 14), date(2026, 11, 13)],
    }
    q = queue_size([*rows, old], ids, possible, releases)
    assert sorted({r["month"] for r in q}) == [date(2026, 8, 1), date(2026, 11, 1)]
    # August: SSEN only (no TEC history yet), so nothing to count twice; September and
    # October are missing because the August release is over 45 days old by their ends
    aug = [r for r in q if r["month"] == date(2026, 8, 1)]
    assert [
        (r["area"], r["once_possible_mw"], r["coverage"], r["partial"]) for r in aug
    ] == [
        ("North Scotland", 50.0, "ssen", True),
        ("SSEN southern England", 8.0, "ssen", True),
    ]
    nov = [r for r in q if r["month"] == date(2026, 11, 1)]
    total = lambda c: sum(r[c] for r in nov)
    assert total("naive_mw") == 2250 + 3000 + 50 + 30 + 50 + 30 + 10
    assert total("staged_mw") == 3000 + 50 + 30 + 50 + 30 + 10
    assert total("once_certain_mw") == 3000 + 50 + 30 + 30 + 10
    assert total("once_possible_mw") == 3000 + 50 + 30 + 10
    north = {
        (r["technology"], r["connection"], r["gate"]): r
        for r in nov
        if r["area"] == "North Scotland"
    }
    wind = north["offshore wind", "national grid", "2"]
    assert wind["rows"] == 2
    # the embedded battery sits with its SSEN row on the local network, not the grid
    assert north["battery", "local network", "blank"]["staged_mw"] == 50
    assert north["battery", "local network", "regional"]["once_certain_mw"] == 0
    assert north["solar", "national grid", "2"]["staged_mw"] == 30
    battery = north["battery", "local network", "regional"]
    assert battery["coverage"] == "tec,ssen"
    assert battery["partial"]  # the Embedded Register is missing
    # TEC alone lists the national grid, so its rows are complete
    assert (wind["coverage"], wind["partial"]) == ("tec", False)

    # nonsense fails the build
    with pytest.raises(SystemExit, match="ssen has no rows in North Scotland"):
        queue_size([r for r in rows if r["key"] == "n:FARM"], ids, [], releases)
    bad = {**nov[0], "once_certain_mw": -1.0}
    with pytest.raises(SystemExit, match="out of order or negative"):
        check_queue([bad])
    bad = {**nov[0], "gate": "1", "once_certain_mw": 0.0, "once_possible_mw": 0.0}
    with pytest.raises(SystemExit, match="more than its regional lists hold"):
        check_queue([bad])
