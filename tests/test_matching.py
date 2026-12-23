"""Linking regional rows to national projects."""

import csv
import hashlib
import json
from datetime import date

import pytest
from helpers import linked, ssen_ver, tec_ver, ver

from gridline import matching
from gridline.jev import jev_request, read_answers
from gridline.matching import decide, match, rank, score
from gridline.parse import ROW_SCHEMA, parse_ecr
from gridline.reference import REFERENCE

MATCH_ROWS = [
    tec_ver(
        "Achanalt Battery Storage",
        "Grudie Bridge GSP",
        49.9,
        "Scoping",
        plant_type="Energy Storage System",
        customer_name="ADTEK LIMITED",
    ),
    ssen_ver(
        "ACHANALT BATTERY ENERGY STORAGE SYSTEM",
        "GRUDIE BRIDGE",
        49.9,
        "accepted to connect",
        plant_type="STORED ENERGY",
        customer_name="ADTEK LTD",
    ),
    tec_ver(
        "Beinn an Tuirc 2", "Carradale 1 GSP", 43.7, "Built", plant_type="Wind Onshore"
    ),
    tec_ver(
        "Beinn an Tuirc 3", "Carradale 1 GSP", 50.0, "Built", plant_type="Wind Onshore"
    ),
    ssen_ver("BEINN AN TUIRC 2", "CARRADALE", 43.7, "connected", plant_type="WIND"),
    ssen_ver(
        "BEINN AN TUIRC 3 WINDFARM", "CARRADALE", 47.5, "connected", plant_type="WIND"
    ),
    # the TEC row is a new scheme at Scoping; the ECR row is the farm built years ago
    tec_ver(
        "Novar 2 Wind Farm", "Alness GSP", 43.2, "Scoping", plant_type="Wind Onshore"
    ),
    ssen_ver(
        "NOVAR 2 WIND FARM",
        "ALNESS",
        36.8,
        "connected",
        plant_type="WIND",
        customer_name="JOHN SMITH",
    ),
]


def saved_answers(monkeypatch, rows, p_same):
    """Jev's saved answers for every pair match() looks up, with P(same) from
    p_same(request state). Returns the distinct request bodies."""
    bodies, real = {}, jev_request

    def record(t, e):
        body = real(t, e)
        bodies[hashlib.sha256(body.encode()).hexdigest()] = body
        return body

    monkeypatch.setattr("gridline.matching.jev_request", record)
    match(rows)
    answers = {
        h: {"p_same": p_same(json.loads(b)["state"]), "tokens": 1000}
        for h, b in bodies.items()
    }
    monkeypatch.setattr("gridline.matching.read_answers", lambda: answers)
    return list(bodies.values())


def test_match_tec_to_ecr(tmp_path, monkeypatch):
    monkeypatch.setattr("gridline.jev.ANSWERS", tmp_path / "jev_answers.csv")
    monkeypatch.setattr("gridline.matching.OVERRIDES", tmp_path / "overrides.csv")
    # no saved answers: rule links stand, the rest are possible, and the build still runs
    edges, possible, _, counts = match(MATCH_ROWS)
    assert linked(edges) == [
        (
            "Achanalt Battery Storage|",
            "n:ACHANALT BATTERY ENERGY STORAGE SYSTEM",
            "rule",
        ),
        ("Beinn an Tuirc 2|", "n:BEINN AN TUIRC 2", "rule"),
        ("Beinn an Tuirc 3|", "n:BEINN AN TUIRC 3 WINDFARM", "rule"),
    ]
    assert counts["jev unanswered"] > 0 and not (tmp_path / "jev_answers.csv").exists()
    novar = [x for x in possible if x[0][1] == "Novar 2 Wind Farm|"]
    assert [(x[1][1], x[2]) for x in novar] == [("n:NOVAR 2 WIND FARM", None)]
    assert "rules only" in novar[0][3] and "TEC row not started" in novar[0][3]

    # with saved answers: Jev's P(same) counts
    sent = [
        json.loads(b)["state"]
        for b in saved_answers(monkeypatch, MATCH_ROWS, lambda s: 0.95)
    ]
    edges, possible, _, counts = match(MATCH_ROWS)
    assert counts["jev unanswered"] == 0
    # a person's name is never in a request; a company's is
    customers = [s["ecr"].get("customer") for s in sent]
    assert "ADTEK LTD" in customers and "JOHN SMITH" not in customers
    # even at P(same) 0.95 the built Novar is not linked to the new scheme
    assert [x[2] for x in possible if x[0][1] == "Novar 2 Wind Farm|"] == [0.95]
    assert "n:NOVAR 2 WIND FARM" not in {b[1] for _, b, *_ in edges}
    # a rebuild gives the same links
    assert linked(match(MATCH_ROWS)[0]) == linked(edges)

    # overrides beat rules and Jev; one that names no row stops the build
    (tmp_path / "overrides.csv").write_text(
        "action,a,b,why\n"
        "separate,tec:Achanalt Battery Storage|,ssen:n:ACHANALT BATTERY ENERGY STORAGE SYSTEM,test\n"
        "link,tec:Novar 2 Wind Farm|,ssen:n:NOVAR 2 WIND FARM,test\n"
        "link,tec:Beinn an Tuirc 3|,ssen:n:BEINN AN TUIRC 2,test\n"
    )
    edges, possible, apart, _ = match(MATCH_ROWS)
    # BEINN AN TUIRC 2 goes where the override says, not also to its rule match
    assert linked(edges) == [
        ("Beinn an Tuirc 3|", "n:BEINN AN TUIRC 2", "override"),
        ("Beinn an Tuirc 3|", "n:BEINN AN TUIRC 3 WINDFARM", "rule"),
        ("Novar 2 Wind Farm|", "n:NOVAR 2 WIND FARM", "override"),
    ]
    assert ("ssen", "n:ACHANALT BATTERY ENERGY STORAGE SYSTEM") in apart
    assert not any(x[1][1].startswith("n:ACHANALT") for x in possible)
    (tmp_path / "overrides.csv").write_text(
        "action,a,b,why\nlink,tec:Gone|,ssen:n:X,test\n"
    )
    with pytest.raises(SystemExit, match="no such row"):
        match(MATCH_ROWS)


def test_each_ecr_row_goes_to_its_best_match(monkeypatch):
    """Two batteries at one GSP: Jev is a little surer of the crossed pair, but the names decide."""

    def p_same(s):
        crossed = ("west" in s["tec"]["name"].lower()) != (
            "west" in s["ecr"]["name"].lower()
        )
        return 0.96 if crossed else 0.87

    site = "Braco West 275/33kV GSP Substation"
    rows = [
        tec_ver(
            "Braco Battery",
            site,
            49.9,
            "Consents Approved",
            plant_type="Energy Storage System",
        ),
        tec_ver(
            "Braco West BESS",
            site,
            49.9,
            "Consents Approved",
            plant_type="Energy Storage System",
        ),
        ssen_ver(
            "BRACO BATTERY",
            "BRACO WEST GRID",
            49.9,
            "accepted to connect",
            plant_type="STORED ENERGY",
        ),
        ssen_ver(
            "BRACO WEST BESS",
            "BRACO WEST GRID",
            49.9,
            "accepted to connect",
            plant_type="STORED ENERGY",
        ),
    ]
    saved_answers(monkeypatch, rows, p_same)
    assert [(a, b) for a, b, _ in linked(match(rows)[0])] == [
        ("Braco Battery|", "n:BRACO BATTERY"),
        ("Braco West BESS|", "n:BRACO WEST BESS"),
    ]


def test_rows_with_the_same_fields_share_one_answer(monkeypatch):
    """Two ECR rows alike in every field Jev saw make one request; both pairs get its answer."""
    tec = tec_ver(
        "Kincorth BESS",
        "Craigiebuckler GSP",
        49.9,
        "Scoping",
        plant_type="Energy Storage System",
    )
    one = ssen_ver(
        "KINCORTH",
        "CRAIGIEBUCKLER",
        45.0,
        "accepted to connect",
        plant_type="STORED ENERGY",
    )
    two = {**one, "key": "n:KINCORTH#2"}
    assert len(saved_answers(monkeypatch, [tec, one, two], lambda s: 0.6)) == 1
    edges, possible, _, _ = match([tec, one, two])
    probs = [x[3] for x in edges] + [x[2] for x in possible]
    assert probs == [0.6, 0.6]


def test_spen_rows_match_on_their_side_of_the_border():
    """SPEN's register covers south Scotland (SPT) and Manweb (NGET): a TEC row is only
    paired with SPEN rows on its own side, told apart by the register's licence area."""
    head = "Customer Site,Grid Supply Point,Connection Status,Already Connected Registered Capacity MW,Accepted to Connect Registered Capacity MW,Target Energisation Date,Energy Source 1,Energy Source 2,Energy Source 3,Licence Area"
    blob = (
        head + "\n"
        "Glenmuir Solar,Devol Moor,Accepted to Connect,0,30,2030-01-01,Solar,,,SP Distribution Ltd\n"
        "Glenmuir Solar,Connahs Quay,Accepted to Connect,0,30,2030-01-01,Solar,,,SP Manweb plc\n"
    ).encode()
    rows = parse_ecr(blob)
    assert [r["host_to"] for r in rows] == [None, "SP Manweb"]
    spen = [
        {**ver("spen", f"n:{i}", **{k: r[k] for k in r if k in ROW_SCHEMA})}
        for i, r in enumerate(rows)
    ]
    for host, want in (("SPT", "n:0"), ("NGET", "n:1")):
        tec = tec_ver(
            "Glenmuir Solar", "Devol Moor GSP", 30.0, "Scoping", plant_type="Solar"
        )
        tec["host_to"] = host
        pairs = {b[1] for _, b, *_ in match([tec, *spen])[0]}
        pairs |= {x[1][1] for x in match([tec, *spen])[1]}
        assert pairs == {want}, host


def test_match_quality():
    """reference/labels.csv: TEC/ECR pairs labelled by hand with the evidence. Rebuilds each
    decision from the stored fields and Jev's committed answers, and fails below the bar.
    Pairs labelled unsure are left out."""
    fields = ("name", "site", "plant", "mw", "connected", "status", "gate", "date")
    fields += ("customer", "host", "register", "key")

    def side(r, prefix):
        x = {f: r[f"{prefix}_{f}"] or None for f in fields}
        for f in ("mw", "connected"):
            x[f] = x[f] and float(x[f])
        x["date"] = x["date"] and date.fromisoformat(x["date"])
        return x

    answers = read_answers()
    pairs = []
    with (REFERENCE / "labels.csv").open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["unsure"]:
                continue
            t, e = side(r, "tec"), side(r, "ecr")
            body = jev_request(t, e)
            a = answers.get(hashlib.sha256(body.encode()).hexdigest())
            p = a and float(a["p_same"])
            blocked = matching.blocked(t, e)
            pairs.append(
                {
                    "label": r["label"],
                    "stratum": r["stratum"],
                    "blocked": blocked,
                    "out": decide(t, e, p)[0] if blocked else None,
                    "ecr": e["key"],
                    "rank": rank(p, score(t, e)[0]),
                }
            )
    # as in match(): an ECR row keeps only its best link (here, among the labelled pairs)
    best = {}
    for x in pairs:
        if x["out"] == "link":
            best[x["ecr"]] = max(best.get(x["ecr"], x["rank"]), x["rank"])
    for x in pairs:
        if x["out"] == "link" and x["rank"] < best[x["ecr"]]:
            x["out"] = None
    links = [x["label"] for x in pairs if x["out"] == "link"]
    same = [x for x in pairs if x["label"] == "same"]
    hunted = [x["blocked"] for x in same if x["stratum"] == "hunted"]
    precision = links.count("same") / len(links)  # automatic links that are right
    review = sum(x["out"] is not None for x in same) / len(same)  # linked or possible
    blocking = sum(hunted) / len(hunted)  # pairs found by hand that blocking scores
    print(f"precision {precision:.1%} of {len(links)}")
    print(f"review recall {review:.1%} of {len(same)}")
    print(f"blocking recall {blocking:.1%} of {len(hunted)}")
    assert precision >= 0.97
    assert review >= 0.90
    assert blocking >= 0.85


def test_repd_links_by_name_size_and_country():
    from gridline.matching import REPD_COMMON, match_repd

    def proj(pid, name, mw, area="SSEN southern England", plant="Solar"):
        p = {"project_id": pid, "plant_type": plant, "mw_total": mw, "area": area}
        return p, ver("ssen", pid, project_name=name)

    def rec(ref, name, mw, country="England", plant="Solar Photovoltaics"):
        return {
            "project_id": ref,
            "project_name": name,
            "plant_type": plant,
            "mw_total": mw,
            "country": country,
        } | dict.fromkeys(("status", "under_construction", "operational", "x", "y"))

    projects = [
        proj("A", "HATHERDEN FARM - PV", 40.0),
        proj("B", "Ysgellog", 4.6),  # REPD has "Ysgellog 2": another phase
        proj(
            "C", "Kildrummy Wind Farm", 18.4, "North Scotland", "Wind"
        ),  # wrong country
        proj("D", "Pilsworth Landfill Site", 3.0),  # shares only a common word
        proj("E", "Spriggs Farm", 20.0),  # REPD's is 50 MW: too far apart
    ]
    repd = [
        rec("1", "Hatherden Farm", 36.0),
        rec("2", "Ysgellog 2 Wind Farm", 4.6),
        rec("3", "Kildrummy Windfarm", 18.4, "England", "Wind Onshore"),
        rec("4", "Kibblesworth Landfill Site", 3.0),
        rec("5", "Spriggs Farm", 50.0),
    ]
    # "landfill" in more than REPD_COMMON names stops it being distinctive
    repd += [rec(str(10 + i), f"Site {i} Landfill", 1.0) for i in range(REPD_COMMON)]
    ids = {("ssen", p["project_id"]): p["project_id"] for p, _ in projects}
    links = match_repd([p for p, _ in projects], [v for _, v in projects], ids, repd)
    assert [(r["project_id"], r["ref_id"]) for r in links] == [("A", "1")]
