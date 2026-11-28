"""Fixtures shared by the test files."""

import pytest


@pytest.fixture
def offline(monkeypatch):
    """Serve every download from the function it is given instead of the network."""

    def serve(http):
        monkeypatch.setattr("gridline.archive.http", http)
        monkeypatch.setattr("gridline.sources.http", http)

    return serve
