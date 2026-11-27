"""Load the organisation list from ~/.config/github-billing/organisations.yml."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml

from lupaxa.github_billing.constants import CONFIG_ENV
from lupaxa.github_billing.errors import ConfigError


def default_config_path() -> Path:
    """Return the config path, honouring GITHUB_BILLING_CONFIG when it is set."""
    override = os.environ.get(CONFIG_ENV)
    if override:
        return Path(override).expanduser()
    return Path.home() / ".config" / "github-billing" / "organisations.yml"


def load_organisations(path: Path) -> list[str]:
    """Read organisation logins. Each entry is a login, or a mapping with a name key."""
    if not path.is_file():
        message = f"Config file not found: {path}"
        raise ConfigError(message)
    loaded: Any = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(loaded, dict) or "organisations" not in loaded:
        message = f"{path} must contain an organisations list"
        raise ConfigError(message)
    entries = loaded["organisations"]
    if not isinstance(entries, list) or not entries:
        message = f"{path} organisations list is empty"
        raise ConfigError(message)
    return [_organisation_name(path, item) for item in entries]


def _organisation_name(path: Path, item: object) -> str:
    if isinstance(item, str) and item.strip():
        return item.strip()
    if isinstance(item, dict):
        name = item.get("name")
        if isinstance(name, str) and name.strip():
            return name.strip()
    message = f"{path} has an organisation entry that is not a name"
    raise ConfigError(message)
