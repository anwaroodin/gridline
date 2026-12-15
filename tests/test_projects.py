"""Gridline IDs stay the same from one build to the next."""

from datetime import date

from helpers import ver

from gridline.projects import assign_ids, projects


def test_project_ids_are_stable():
    d1, d2, d3 = date(2023, 8, 1), date(2024, 1, 1), date(2025, 1, 1)
    minted = {("tec", "A|"): d2, ("ssen", "S1|"): d1, ("ssen", "S2|"): d3}
    ids, _, ledger = assign_ids(minted, [], [])
    assert len(set(ids.values())) == 3
    # a second build reads the ledger and changes nothing; so does a build with no ledger
    assert assign_ids(minted, [], ledger)[0] == ids
    assert assign_ids(minted, [], [])[0] == ids
    # TEC row A links to both SSEN rows: the merged project keeps the oldest ID (S1's)
    edges = [
        (("tec", "A|"), ("ssen", s), "rule", 0.9, "same name") for s in ("S1|", "S2|")
    ]
    merged, how, ledger2 = assign_ids(minted, edges, ledger)
    assert set(merged.values()) == {ids["ssen", "S1|"]}
    assert how["ssen", "S2|"] == ("rule", 0.9, "same name")
    old = {r["key"]: r for r in ledger2}
    assert (
        old["A|"]["project_id"] == ids["tec", "A|"]
    )  # the first ID is never forgotten
    assert old["A|"]["merged_into"] == ids["ssen", "S1|"]
    # the link is sticky: a later build without the edge keeps it
    assert assign_ids(minted, [], ledger2)[0] == merged
    # unless an override separates a row: it takes back its own first ID
    apart, *_ = assign_ids(minted, [], ledger2, {("ssen", "S2|")})
    assert apart["ssen", "S2|"] == ids["ssen", "S2|"]
    assert apart["tec", "A|"] == merged["tec", "A|"]
    # a row the matcher now links to another project moves: the two projects never merge
    minted[("tec", "B|")] = d3
    moved, *_ = assign_ids(
        minted, [(("tec", "B|"), ("ssen", "S2|"), "rule", 0.9, "")], ledger2
    )
    assert moved["ssen", "S2|"] == moved["tec", "B|"] != moved["tec", "A|"]


def test_id_minted_in_a_split_survives_the_next_build():
    # two rows first given the same ID split apart: the newer one gets a fresh ID that only
    # its merged_into records, and the next build must still know that ID
    a, b = ("ssen", "S|"), ("embedded", "E|")
    minted = {a: date(2024, 1, 1), b: date(2026, 11, 26)}
    ledger = [
        {"project_id": "GL-OLD", "register": r, "key": k, "minted": minted[r, k]}
        | {"merged_into": "", "method": "", "confidence": ""}
        for r, k in minted
    ]
    split, _, ledger2 = assign_ids(minted, [], ledger, {b})
    assert split[a] == "GL-OLD" != split[b]
    assert assign_ids(minted, [], ledger2, {b})[0] == split
    assert assign_ids(minted, [], ledger2)[0] == split


def test_overdue_counts_every_stage(tmp_path, monkeypatch):
    # Bilbo Farm: stage 1 due Jun 2024 and still being built, stage 2 due 2033
    monkeypatch.chdir(tmp_path)
    stage = lambda n, due, connected: ver(
        "tec",
        f"X|{n}",
        project_id="X",
        stage=str(n),
        mw_total=25.0 * n,
        mw_connected=connected,
        effective_from=due,
    )
    newest = {"tec": date(2026, 12, 7)}
    late = [stage(1, date(2024, 6, 1), 0.0), stage(2, date(2033, 10, 31), 0.0)]
    (p,), _, _ = projects(late, newest=newest)
    assert p["overdue"] and p["members"] == 2
    built = [stage(1, date(2024, 6, 1), 25.0), stage(2, date(2033, 10, 31), 0.0)]
    assert not projects(built, newest=newest)[0][0]["overdue"]
