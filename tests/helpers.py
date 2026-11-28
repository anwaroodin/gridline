"""Row builders and paths shared by the test files."""

from datetime import date
from pathlib import Path

from gridline.history import VERSION_SCHEMA

FIX = Path(__file__).parent / "fixtures"


def ver(register, key, **kw):
    """A register row's only version, as diff() hands it to match()."""
    v = {**dict.fromkeys(VERSION_SCHEMA), "register": register, "key": key}
    return {**v, "valid_from": date(2026, 11, 19), **kw}


def tec_ver(name, site, mw, status, **kw):
    return ver(
        "tec",
        f"{name}|",
        project_name=name,
        connection_site=site,
        mw_total=mw,
        status=status,
        agreement_type="Embedded",
        host_to="SHET",
        **kw,
    )


def ssen_ver(name, site, mw, status, **kw):
    connected = mw if status == "connected" else 0
    return ver(
        "ssen",
        f"n:{name}",
        project_name=name,
        connection_site=site,
        mw_total=mw,
        mw_connected=connected,
        status=status,
        **kw,
    )


def linked(edges):
    return sorted((a[1], b[1], method) for a, b, method, *_ in edges)
