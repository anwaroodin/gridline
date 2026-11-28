"""What did Jev say about a pair of rows? Its saved answers, found by request."""

import csv
import json

from gridline.reference import REFERENCE

# Each saved answer is keyed by the sha256 of the exact request body, so the wording below
# and jev_request() must not change, or no answer will be found.
JEV_MODEL = "jev-1.14.0"
ANSWERS = REFERENCE / "jev_answers.csv"
LEVELS = [
    (
        "They are two different projects: different places, different developers, or different "
        "schemes that just share a word in their names or connect at the same substation."
    ),
    (
        "They are closely related but may not be the same project: another phase or stage of the "
        "same scheme (for example 'Farm 2' and 'Farm 3'), an extension of an existing site, a "
        "sibling site nearby, or one part of a hybrid site (the wind part and the battery part)."
    ),
    "They are one and the same project, described by two different registers.",
]
CONTEXT = (
    "Record `tec` comes from the national transmission register (TEC), which lists projects "
    "that need a transmission agreement, including large projects that connect to a local "
    "distribution network ('Embedded'). Record `ecr` comes from a distribution network "
    "operator's Embedded Capacity Register. The same project is often named differently in the "
    "two registers: a developer's scheme name in one and a site address or company name in the "
    "other, upper or lower case, with or without 'Ltd', 'Solar Farm', 'BESS'. The connection "
    "site is a substation (a grid supply point, GSP); many projects share one. Rules: a "
    "different phase or stage number ('2' vs '3', 'Phase 1' vs 'Phase 2') means a different "
    "project; an 'Extension' is a separate project from the original site; a hybrid site's "
    "wind, solar and battery parts may be listed as separate rows; 49.9 MW is a very common "
    "size, so equal capacity on its own is weak evidence. Capacities and dates can drift between "
    "registers by a few percent or a few months for the same project."
)
DNO_NAME = {
    "ssen": "SSEN (Scottish and Southern Electricity Networks)",
    "npg": "Northern Powergrid",
}


def jev_request(t: dict, e: dict) -> str:
    """The request body for one pair: no IDs, no keys, no person's name."""

    def clean(d):
        return {k: v for k, v in d.items() if v not in (None, "", [])}

    state = {
        "tec": clean(
            {
                "name": t["name"],
                "connection_site": t["site"],
                "technology": t["plant"],
                "mw": t["mw"],
                "status": t["status"],
                "gate": t["gate"],
                "connection_date": t["date"] and str(t["date"]),
                "customer": t["customer"],
                "transmission_owner_area": t["host"],
            }
        ),
        "ecr": clean(
            {
                "name": e["name"],
                "grid_supply_point": e["site"],
                "technology": e["plant"],
                "mw": e["mw"],
                "status": e["status"],
                "connection_date": e["date"] and str(e["date"]),
                "customer": e["customer"],
                "network_operator": DNO_NAME.get(e["register"], e["register"]),
            }
        ),
    }
    question = {
        "type": "score",
        "instructions": "How do the project described in `tec` and the project described in "
        "`ecr` relate? " + CONTEXT,
        "criteria": LEVELS,
    }
    return json.dumps(
        {"model": JEV_MODEL, "state": state, "questions": {"link_state": question}},
        sort_keys=True,
        default=str,
    )


def read_answers() -> dict[str, dict]:
    """reference/jev_answers.csv by request hash."""
    if not ANSWERS.exists():
        return {}
    with ANSWERS.open(encoding="utf-8", newline="") as f:
        return {r["request"]: r for r in csv.DictReader(f)}
