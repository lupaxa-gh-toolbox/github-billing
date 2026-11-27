"""Cost rows returned by an organisation audit."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class View:
    """Which rows and money columns the report includes."""

    detailed: bool = False
    show_all: bool = False


@dataclass(frozen=True)
class Finding:
    """One thing that is costing money or will cost money on the next push."""

    organisation: str
    source: str
    scope: str
    detail: str
    amount: str
    gross: str = ""
    discount: str = ""


@dataclass(frozen=True)
class OrganisationPlan:
    """The plan GitHub currently reports for one organisation."""

    organisation: str
    plan: str
    seats: str


@dataclass(frozen=True)
class AuditResult:
    """Findings for one organisation, plus checks that could not be read."""

    findings: tuple[Finding, ...]
    warnings: tuple[str, ...]
