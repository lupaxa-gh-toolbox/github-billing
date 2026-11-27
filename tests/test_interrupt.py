"""Ctrl+C stops the command without a traceback."""

from __future__ import annotations

from pathlib import Path

import pytest

from lupaxa.github_billing.cli import main
from lupaxa.github_billing.constants import EXIT_INTERRUPTED
from lupaxa.github_billing.pool import run_labeled


def test_ctrl_c_exits_without_a_traceback(tmp_path: Path, monkeypatch, capsys) -> None:
    config = tmp_path / "organisations.yml"
    config.write_text("organisations:\n  - example-org\n", encoding="utf-8")
    monkeypatch.setenv("GITHUB_TOKEN", "test-token")

    def stop(*_args, **_kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr("lupaxa.github_billing.cli.audit_organisations", stop)
    assert main(["--config", str(config)]) == EXIT_INTERRUPTED
    captured = capsys.readouterr()
    assert "Interrupted." in captured.err
    assert "Traceback" not in captured.err
    assert "Traceback" not in captured.err
    assert captured.out == ""


def test_pool_lets_ctrl_c_reach_the_caller() -> None:
    def stop() -> None:
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        run_labeled({"stop": stop})
