"""Tests for the organisation config file."""

from __future__ import annotations

from pathlib import Path

import pytest

from lupaxa.github_billing.config import load_organisations
from lupaxa.github_billing.errors import ConfigError


def test_load_string_and_mapping_entries(tmp_path: Path) -> None:
    path = tmp_path / "organisations.yml"
    path.write_text("organisations:\n  - example-org\n  - name: another-org\n", encoding="utf-8")
    assert load_organisations(path) == ["example-org", "another-org"]


def test_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises(ConfigError):
        load_organisations(tmp_path / "missing.yml")
