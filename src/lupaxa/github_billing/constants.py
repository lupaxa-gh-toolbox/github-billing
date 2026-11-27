"""Stable names, version, and list prices."""

from __future__ import annotations

from typing import Final

__all__ = [
    "AUDIT_WORKERS",
    "API_BASE_URL",
    "API_VERSION",
    "CODE_SECURITY_USD_PER_COMMITTER",
    "CONFIG_ENV",
    "DEFAULT_TIMEOUT",
    "ENTERPRISE_USD_PER_SEAT",
    "EXIT_FAILURE",
    "EXIT_INTERRUPTED",
    "EXIT_SUCCESS",
    "EXIT_USAGE",
    "PROGRAM_NAME",
    "PROGRAM_VERSION",
    "SECRET_PROTECTION_USD_PER_COMMITTER",
    "TEAM_USD_PER_SEAT",
    "USER_AGENT",
]

PROGRAM_NAME: Final[str] = "github-billing"
PROGRAM_VERSION: Final[str] = "0.1.0-rc1"

API_BASE_URL: Final[str] = "https://api.github.com"
API_VERSION: Final[str] = "2022-11-28"
USER_AGENT: Final[str] = "lupaxa-github-billing"
DEFAULT_TIMEOUT: Final[int] = 30
AUDIT_WORKERS: Final[int] = 8
CONFIG_ENV: Final[str] = "GITHUB_BILLING_CONFIG"

# GitHub list prices for the metered Advanced Security products.
SECRET_PROTECTION_USD_PER_COMMITTER: Final[int] = 19
CODE_SECURITY_USD_PER_COMMITTER: Final[int] = 30
TEAM_USD_PER_SEAT: Final[int] = 4
ENTERPRISE_USD_PER_SEAT: Final[int] = 21

EXIT_SUCCESS: Final[int] = 0
EXIT_FAILURE: Final[int] = 1
EXIT_USAGE: Final[int] = 2
EXIT_INTERRUPTED: Final[int] = 130
