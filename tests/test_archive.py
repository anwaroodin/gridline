"""Storing releases: refusing bad downloads and key-gated sources."""

import hashlib
import json
import sys
from datetime import date
from pathlib import Path

import pytest
from helpers import FIX

from gridline.archive import archive, check, fetch, manifest, raw
from gridline.cli import main
from gridline.sources import UKPN, published_from_name, secret


def test_archive_refuses_truncated_release(tmp_path, monkeypatch):
    real = (FIX / "tec-register-19-november-2026.csv").read_bytes()
    monkeypatch.chdir(tmp_path)
    archive(real, "full", published_from_name("19-november-2026"))
    # 2 of 10 rows: a cut-off download, not 8 withdrawals
    short = b"".join(real.splitlines(keepends=True)[:3])
    with pytest.raises(SystemExit, match="under half"):
        archive(short, "short", published_from_name("1-december-2026"))
    assert manifest().height == 1
    archive(short, "short", published_from_name("1-december-2026"), force=True)
    assert manifest()["rows"].to_list() == [10, 2]
    monkeypatch.setattr(sys, "argv", ["gridline", "backfill"])
    with pytest.raises(SystemExit, match="usage"):
        main()
    # staleness: newest release is 1 Dec
    check(date(2026, 12, 15), ["tec"])
    with pytest.raises(SystemExit, match="stale"):
        check(date(2026, 12, 16), ["tec"])
    # Project ID column renamed: refuse rather than re-key every row by name
    no_ids = real.replace(b"Project ID", b"Official Project Ref")
    with pytest.raises(SystemExit, match="no Project IDs"):
        archive(no_ids, "renamed", published_from_name("2-december-2026"))


def test_release_hosted_snapshot_wrong_hash_is_refused(tmp_path, monkeypatch, offline):
    monkeypatch.chdir(tmp_path)
    blob = (FIX / "ssen-ecr-1mw-13-november-2026.xlsx").read_bytes()
    url = "https://github.com/o/r/releases/download/h/ssen-ecr-13-november-2026.xlsx"
    offline(lambda u, h=None: blob)
    good = {"raw_path": url, "sha256": hashlib.sha256(blob).hexdigest()}
    assert raw(good) == blob  # downloaded, verified, cached
    with pytest.raises(ValueError, match="sha256"):
        raw({"raw_path": url, "sha256": "0" * 64})
    assert sorted(p.name for p in (tmp_path / "data" / "cache").iterdir()) == [
        good["sha256"]
    ]


def test_key_gated_sources(tmp_path, monkeypatch, offline):
    monkeypatch.chdir(tmp_path)
    calls = []
    blob = (FIX / "npg-ecr-1mw-13-november-2026.csv").read_bytes()
    meta = {"metas": {"default": {"data_processed": "2026-11-13T11:07:15+00:00"}}}

    def http(url, headers=None):
        calls.append((url, headers))
        return json.dumps(meta).encode() if url == UKPN else blob

    offline(http)
    monkeypatch.delenv("UKPN_API_KEY", raising=False)
    fetch(["ukpn"])  # no key: skipped, not failed
    check(date(2026, 11, 24), ["ukpn"])
    assert calls == [] and manifest("ukpn") is None
    monkeypatch.setenv("UKPN_API_KEY", "secret-123")
    fetch(["ukpn"])
    assert {h["Authorization"] for _, h in calls} == {"Apikey secret-123"}
    assert "secret-123" not in manifest("ukpn")["source"][0]

    # a key in ./.env counts and beats the environment; a commented-out one doesn't
    calls.clear()
    Path(".env").write_text('# UKPN_API_KEY=old\nexport UKPN_API_KEY="from-file"\n')
    fetch(["ukpn"], force=True)
    assert {h["Authorization"] for _, h in calls} == {"Apikey from-file"}
    monkeypatch.delenv("UKPN_API_KEY")
    Path(".env").write_text("# UKPN_API_KEY=old\n")
    assert secret("UKPN_API_KEY") is None
