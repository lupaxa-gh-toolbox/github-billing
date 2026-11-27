"""Billing product codes and the names shown in the table."""

from __future__ import annotations

_PRODUCT_NAMES = {
    "actions": "Actions",
    "advanced security": "GitHub Advanced Security",
    "codespaces": "Codespaces",
    "copilot": "GitHub Copilot",
    "ghas": "GitHub Advanced Security",
    "ghec": "GitHub Enterprise Cloud",
    "git lfs": "Git Large File Storage",
    "models": "Models",
    "packages": "Packages",
    "sandbox": "Sandboxes",
    "shared storage": "Shared Storage",
    "spark": "Spark",
    "storage": "Storage",
}


def plan_name(code: str) -> str:
    """Return the display name for a GitHub organisation plan. An empty code is not treated as Free."""
    names = {"free": "GitHub Free", "team": "GitHub Team", "enterprise": "GitHub Enterprise"}
    key = code.strip().lower()
    if key in names:
        return names[key]
    if not key:
        return "Unknown"
    return key.title()


def product_name(code: str) -> str:
    """Return the full product name for a GitHub billing product code."""
    key = code.strip().lower().replace("_", " ")
    if key in _PRODUCT_NAMES:
        return _PRODUCT_NAMES[key]
    if not key:
        return "Usage"
    return key.title()


def sku_name(code: str) -> str:
    """Return a readable name for a billing SKU."""
    key = code.strip().lower()
    names = {
        "actions_linux": "Actions Linux",
        "actions_linux_arm": "Actions Linux ARM",
        "actions_linux_slim": "Actions Linux Slim",
        "actions_macos": "Actions macOS",
        "actions_storage": "Actions Storage",
        "actions_windows": "Actions Windows",
        "actions_windows_arm": "Actions Windows ARM",
        "ghas_code_security_licenses": "Code Security",
        "ghas_secret_protection_licenses": "Secret Protection",
    }
    if key in names:
        return names[key]
    if not key:
        return "metered usage"
    return key.replace("_", " ").title()
