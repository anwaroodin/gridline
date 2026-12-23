"""Which regional rows are the same project as a national one?"""

import csv
import difflib
import hashlib
import re
import sys
from collections import defaultdict

import polars as pl

from gridline.history import lineages, name_numbers
from gridline.jev import jev_request, read_answers
from gridline.parse import norm
from gridline.reference import REFERENCE, gsp, site_gsp
from gridline.sources import TRANSMISSION

# Matching: a TEC row that connects through a DNO ("Embedded") and that DNO's ECR row for the
# same project. Rules score each pair; where TypeSafe's Jev model judged a pair before, its answer
# (committed in reference/jev_answers.csv, keyed by the request's hash) counts too. Jev is no
# longer asked, so a rebuild needs no key or network and gives the same links.
OVERRIDES = REFERENCE / "overrides.csv"
POSSIBLE_SCHEMA = {
    "project_id": pl.String,  # the TEC row's project
    "register": pl.String,  # the ECR row
    "key": pl.String,
    "other_project_id": pl.String,  # the ECR row's own project
    "probability": pl.Float64,  # Jev's P(same project); empty when Jev wasn't asked
    "evidence": pl.String,
}
# DNO registers by transmission area: SHET is north of Scotland, SPT south of Scotland, NGET
# England and Wales. ponytail: NGED joins NGET once it is a source
AREA = {
    "SHET": ("ssen",),
    "SPT": ("spen",),
    "NGET": ("ssen", "npg", "ukpn", "enwl", "spen"),
}
# words that say nothing about which project a name means
NAME_STOP = set(
    "ltd limited plc llp the and of at on land farm farms solar pv park parks bess battery "  # noqa: SIM905
    "batteries storage energy energies wind windfarm windfarms turbine turbines project "
    "scheme site substation power generation renewable renewables hybrid centre center hub "
    "grid system systems co uk development developments array estate cva export import "
    "generating station facility hydro gas chp plant".split()
)
# a customer name is sent to Jev only if it reads like an organisation: a private person's
# name (some ECR rows name one) never leaves the machine. Unsure means dropped.
COMPANY = re.compile(
    r"\b(ltd|limited|plc|llp|llc|lp|inc|cic|co|company|corporation|group|holdings?|energy|energies"
    r"|power|solar|wind|renewables?|green|farms?|estates?|council|trust|university|college|nhs"
    r"|partners|partnership|services|developments?|storage|bess|properties|investments?|capital"
    r"|association|society|water|utilities|networks?|distribution|generation|infrastructure|uk)\b"
)
STARTED = {"built", "under construction commissioning"}


def match_name(s: str | None) -> str:
    """A name with MW mentions and generic words removed; numbers stay ("Farm 2")."""
    s = re.sub(r"\b\d+(\s\d+)?\s?mw[a-z]*\b", " ", norm(s))
    return " ".join(w for w in s.split() if w not in NAME_STOP)


def techs(plant: str | None) -> set[str]:
    s, out = (plant or "").lower(), set()
    for tech, pattern in (
        ("solar", r"solar|photo|pv"),
        ("wind", r"wind"),
        ("bess", r"(?<!pump )(?<!pumped )storage|batter|stored"),
        ("pumped", r"pump"),  # pumped storage hydro: water pumped uphill, not a battery
        ("gas", r"gas|ccgt|ocgt|chp|reciprocat|diesel|oil|fossil|engine|thermal"),
        ("hydro", r"hydro(?!gen)"),
        ("bio", r"bio|waste|landfill|anaerob"),
        ("demand", r"demand"),
    ):
        if re.search(pattern, s):
            out.add(tech)
    if "pumped" in out:
        out.discard("hydro")  # "Pumped Storage Hydro" is one kind, not two
    return out or {"other"}


def company(name: str | None) -> str | None:
    return name if name and COMPANY.search(norm(name)) else None


def side(register: str, key: str, v: dict) -> dict:
    """The fields matching uses, from a row's newest version."""
    return {
        "register": register,
        "key": key,
        "name": v["project_name"],
        "site": v["connection_site"],
        "plant": v["plant_type"],
        "mw": v["mw_total"] or v["mw_connected"],
        "connected": v["mw_connected"],
        "status": v["status"],
        "gate": v["gate"],
        "date": v["effective_from"],
        "customer": company(v["customer_name"]),
        "host": v["host_to"],
    }


def company_alike(a: str | None, b: str | None) -> bool:
    """ADTEK LIMITED and ADTEK LTD."""
    return bool(
        a and b and difflib.SequenceMatcher(None, norm(a), norm(b)).ratio() >= 0.8
    )


def similar(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    ta, tb = set(a.split()), set(b.split())
    return max(len(ta & tb) / len(ta | tb), difflib.SequenceMatcher(None, a, b).ratio())


def mw_within(a: float | None, b: float | None, share: float) -> bool:
    return bool(a and b and abs(a - b) <= share * max(a, b))


def same_tech(t: dict, e: dict) -> bool:
    """A shared technology; a row whose technology is "other" or blank could be anything."""
    a, b = techs(t["plant"]), techs(e["plant"])
    return bool(a & b) or "other" in a | b


def blocked(t: dict, e: dict) -> bool:
    """Worth scoring: the ECR's DNO serves the TEC row's area, a shared technology, and the
    same GSP or a shared distinctive name word (a "Connection Node" site names no GSP)."""
    if e["register"] not in AREA.get(t["host"], ()) or not same_tech(t, e):
        return False
    g = gsp(e["site"])
    # SSEN serves both: north of Scotland GSP IDs end _P, southern England _1 or _6
    if e["register"] == "ssen" and g.endswith(
        ("_1", "_6") if t["host"] == "SHET" else "_P"
    ):
        return False
    # so does SPEN: south of Scotland, and Manweb in England and Wales
    if e["register"] == "spen" and (e["host"] == "SP Manweb") != (t["host"] == "NGET"):
        return False
    if site_gsp(t["site"]) == g:
        return True
    words = {w for w in match_name(t["name"]).split() if len(w) >= 4}
    return bool(words & set(match_name(e["name"]).split()))


def score(t: dict, e: dict) -> tuple[float, bool, str]:
    """(points, phase numbers clash, evidence). Name likeness 0-1 counts 4, the same GSP 1.5,
    MW within 10% 1.5 (25%: 0.7), the same company 1; phase numbers that differ cost 3."""
    sim = similar(match_name(t["name"]), match_name(e["name"]))
    a, b = name_numbers(match_name(t["name"])), name_numbers(match_name(e["name"]))
    clash = bool(a and b and not a & b)
    pts, why = 4 * sim, [f"name {sim:.2f}"]
    if site_gsp(t["site"]) == gsp(e["site"]):
        pts += 1.5
        why.append("same GSP")
    if mw_within(t["mw"], e["mw"], 0.1):
        pts += 1.5
        why.append("MW within 10%")
    elif mw_within(t["mw"], e["mw"], 0.25):
        pts += 0.7
        why.append("MW within 25%")
    if company_alike(t["customer"], e["customer"]):
        pts += 1
        why.append("same company")
    if clash:
        pts -= 3
        why.append("phase numbers differ")
    if t["date"] and t["date"] == e["date"]:
        why.append("same date")
    return round(pts, 2), clash, "; ".join(why)


def rule(pts: float, clash: bool) -> str:
    if clash:
        return "maybe" if pts >= 4 else "no"
    return "link" if pts >= 6 else "maybe" if pts >= 4 else "no"


def decide(t: dict, e: dict, p_same: float | None) -> tuple[str | None, str, str]:
    """(outcome: "link", "possible" or None, method, evidence) for one scored pair.

    Rules first. With Jev's P(same): a rule link stands at 0.5 or more; a rule "maybe" becomes
    a link at 0.9 or more and is dropped under 0.3; a rule "no" is possible only at 0.9 or
    more. Without an answer, rule links stand and "maybe" is possible. Never a link: a built
    ECR row with a TEC row that hasn't started (Novar 2 is a new farm beside the built one)."""
    pts, clash, why = score(t, e)
    r = rule(pts, clash)
    why = f"rules {pts} ({why})"
    if p_same is None:
        out, method = {"link": "link", "maybe": "possible"}.get(r), "rule"
        why += "; rules only, no saved Jev answer"
    else:
        why += f"; Jev P(same) {p_same:.2f}"
        out = {
            "link": "link" if p_same >= 0.5 else "possible",
            "maybe": "link" if p_same >= 0.9 else None if p_same < 0.3 else "possible",
            "no": "possible" if p_same >= 0.9 else None,
        }[r]
        method = "rule" if r == "link" else "jev"
    built = e["status"] == "connected" or (e["connected"] or 0) > 0
    started = norm(t["status"]) in STARTED or (t["connected"] or 0) > 0
    if out == "link" and built and not started:
        out, why = "possible", why + "; ECR row built, TEC row not started"
    return out, method, why


def asked(t: dict, e: dict) -> bool:
    """Pairs worth a Jev question: every rule link and maybe, near-miss rule "no"s, and ECR
    rows at the same GSP named only by size and technology ("67.2MW WIND & 36.3MW BATTERY")."""
    pts, clash, _ = score(t, e)
    placeholder = not match_name(e["name"]) and site_gsp(t["site"]) == gsp(e["site"])
    return rule(pts, clash) != "no" or pts >= 3 or placeholder


def read_overrides(lineage: dict) -> list[tuple]:
    """reference/overrides.csv rows (action, row a, row b, why); rows are named
    `register:key` or `register:source ID`. A name that matches no row stops the build."""
    if not OVERRIDES.exists():
        return []
    ref = {f"{k[0]}:{k[1]}": k for k in lineage}
    for k, vs in lineage.items():
        if vs[-1]["project_id"]:
            ref.setdefault(f"{k[0]}:{vs[-1]['project_id']}", k)
    out = []
    with OVERRIDES.open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            missing = [x for x in (r["a"], r["b"]) if x not in ref]
            if missing or r["action"] not in ("link", "separate"):
                sys.exit(
                    f"reference/overrides.csv: no such row {missing} or action {r['action']!r}"
                )
            out.append((r["action"], ref[r["a"]], ref[r["b"]], r["why"]))
    return out


def rank(p: float | None, pts: float) -> float:
    """Which link an ECR row keeps, best first: Jev's probability plus the rule points out
    of 8, so the better name wins a near tie (Braco Battery and Braco West BESS at one GSP)."""
    return (p or 0) + pts / 8


def match(versions: list[dict]) -> tuple[list[tuple], list[tuple], set, dict]:
    """(edges for projects(), possible pairs (tec row, ecr row, P(same), evidence), rows an
    override set apart, counts). Each ECR row links to at most one TEC row, its best; a TEC
    row may link to several ECR rows (a hybrid's wind and battery rows)."""
    lineage = lineages(versions)
    # a Directly Connected project never appears in an ECR
    tec = [
        side(*k, vs[-1])
        for k, vs in lineage.items()
        if k[0] in TRANSMISSION
        and vs[-1]["host_to"] in AREA
        and vs[-1]["agreement_type"] in ("Embedded", None)
    ]
    ecr = [side(*k, vs[-1]) for k, vs in lineage.items() if k[0] not in TRANSMISSION]
    by_reg = defaultdict(list)
    for e in ecr:
        by_reg[e["register"]].append(e)
    pairs = [
        (t, e)
        for t in tec
        for reg in AREA[t["host"]]
        for e in by_reg[reg]
        if blocked(t, e)
    ]
    answers = read_answers()
    ref = lambda r: f"{r['register']}:{r['key']}"
    # two rows with the same fields make the same request: one saved answer serves both
    hashes = {
        (ref(t), ref(e)): hashlib.sha256(jev_request(t, e).encode()).hexdigest()
        for t, e in pairs
        if asked(t, e)
    }
    questions = set(hashes.values())
    # Jev is no longer asked: a pair without a saved answer is decided by the rules
    new = len(questions - answers.keys())
    if new:
        print(f"notice: {new} pairs have no saved Jev answer, so the rules decide them")
    found = []
    for t, e in pairs:
        a = answers.get(hashes.get((ref(t), ref(e))))
        p = None if a is None else float(a["p_same"])
        out, method, why = decide(t, e, p)
        if out:
            found.append((out, p, score(t, e)[0], t, e, method, why))
    overrides = read_overrides(lineage)
    apart = {frozenset((a, b)) for act, a, b, _ in overrides if act == "separate"}
    # an override link replaces whatever the matcher found for that ECR row
    forced = {
        b: (a, b, "override", 1.0, why) for act, a, b, why in overrides if act == "link"
    }
    edges, possible, taken = list(forced.values()), [], set(forced)
    for out, p, pts, t, e, method, why in sorted(
        found, key=lambda f: (f[0] != "link", -rank(f[1], f[2]))
    ):
        a, b = (t["register"], t["key"]), (e["register"], e["key"])
        if frozenset((a, b)) in apart:
            continue
        if out == "link" and b not in taken:
            taken.add(b)
            edges.append((a, b, method, p, why))
        else:
            possible.append((a, b, p, why))
    linked = {b for _, b, *_ in edges}
    possible = [x for x in possible if x[1] not in linked]
    counts = {
        "tec rows": len(tec),
        "pairs scored": len(pairs),
        "jev questions": len(questions),
        "jev unanswered": new,
        "jev tokens": sum(
            int(answers[h]["tokens"]) for h in questions & answers.keys()
        ),
    }
    return edges, possible, {b for x in apart for b in x}, counts


# REPD (the government's planning database) to projects: the operational date and location
REPD_SCHEMA = {
    "project_id": pl.String,
    "ref_id": pl.String,  # REPD's Ref ID
    "name": pl.String,
    "status": pl.String,  # REPD's development status
    "under_construction": pl.Date,
    "operational": pl.Date,
    "x": pl.Float64,  # British National Grid metres
    "y": pl.Float64,
    "similarity": pl.Float64,  # name likeness, 0-1
    "evidence": pl.String,
}
SCOTLAND = {"North Scotland", "South Scotland"}
# a name word in more REPD names than this says little about which site is meant ("Grange
# Farm", "Landfill Site"): a link needs a rarer word in common
REPD_COMMON = 20


def match_repd(project: list[dict], versions: list[dict], ids: dict, repd: list[dict]):
    """REPD records linked to projects, one to one: the same technology and country; a name
    at least 85% alike (against any of the project's names on any list), with the same
    phase numbers and a word in common that at most REPD_COMMON REPD names use; and MW
    within 50% (REPD gives installed capacity, the lists give capacity to export). The best
    pair is taken first; a project with two candidates within 0.05 of each other is left
    unlinked.
    ponytail: name, size and country only; add distance once the lists' coordinates are
    parsed (the ECRs carry them)."""
    names = defaultdict(set)
    for v in versions:
        if v["project_name"]:
            names[ids[v["register"], v["key"]]].add(match_name(v["project_name"]))
    by_word = defaultdict(list)
    for i, r in enumerate(repd):
        for w in set(match_name(r["project_name"]).split()):
            by_word[w].append(i)
    words = lambda n: {
        w for w in n.split() if len(w) >= 4 and len(by_word.get(w, ())) <= REPD_COMMON
    }
    pairs = []
    for p in project:
        country = {"Scotland"} if p["area"] in SCOTLAND else {"England", "Wales"}
        if p["area"] == "Offshore":
            country |= {"Scotland"}
        seen = {i for n in names[p["project_id"]] for w in words(n) for i in by_word[w]}
        found = []
        for i in seen:
            r = repd[i]
            if r["country"] not in country or not techs(p["plant_type"]) & techs(
                r["plant_type"]
            ):
                continue
            if not mw_within(p["mw_total"], r["mw_total"], 0.5):
                continue
            theirs = match_name(r["project_name"])
            sim = max(
                (
                    similar(n, theirs)
                    for n in names[p["project_id"]]
                    if name_numbers(n) == name_numbers(theirs)
                ),
                default=0.0,
            )
            if sim >= 0.85:
                found.append((sim, i))
        found.sort(reverse=True)
        if found and (len(found) == 1 or found[0][0] - found[1][0] >= 0.05):
            pairs.append((*found[0], p["project_id"]))
    out, taken = [], set()
    for sim, i, pid in sorted(pairs, reverse=True):
        if i in taken:
            continue
        taken.add(i)
        r = repd[i]
        out.append(
            {
                "project_id": pid,
                "ref_id": r["project_id"],
                "name": r["project_name"],
                "status": r["status"],
                "under_construction": r["under_construction"],
                "operational": r["operational"],
                "x": r["x"],
                "y": r["y"],
                "similarity": round(sim, 2),
                "evidence": f"name {sim:.2f}; same technology and country; MW within 50%",
            }
        )
    return sorted(out, key=lambda r: r["project_id"])
