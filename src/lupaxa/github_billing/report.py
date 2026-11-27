"""Render cost rows as a table."""

from __future__ import annotations

import io
import re

from rich.console import Console
from rich.table import Table

from lupaxa.github_billing.models import Finding, OrganisationPlan

_MONEY = re.compile(r"^\$(\d+(?:\.\d+)?)$")


def render_plans(plans: list[OrganisationPlan], *, width: int = 120) -> str:
    """Return the current plan for each organisation."""
    if not plans:
        return "No organisations.\n"
    table = Table(title="GitHub plans")
    table.add_column("Organisation", overflow="fold")
    table.add_column("Plan", overflow="fold")
    table.add_column("Seats", justify="right", overflow="fold")
    for plan in plans:
        table.add_row(plan.organisation, plan.plan, plan.seats)
    buffer = io.StringIO()
    Console(file=buffer, width=width, height=1000).print(table)
    return buffer.getvalue() if buffer.getvalue().endswith("\n") else f"{buffer.getvalue()}\n"


def render(findings: list[Finding], *, width: int = 120, detailed: bool = False) -> str:
    """Return a table, or a single line when nothing will cost money."""
    if not findings:
        return "No upcoming costs.\n"
    totals = _totals(findings, detailed)
    headers = ("Gross", "Discount", "Net") if detailed else ("Amount",)
    table = Table(title="GitHub costs")
    table.add_column("Organisation", overflow="fold")
    table.add_column("Source", overflow="fold")
    table.add_column("Scope", overflow="fold")
    table.add_column("Detail", overflow="fold")
    for header, total in zip(headers, totals, strict=True):
        table.add_column(header, justify="right", overflow="fold", min_width=max(len(header), len(total) + 2))
    for finding in findings:
        money = (finding.gross, finding.discount, finding.amount) if detailed else (finding.amount,)
        table.add_row(finding.organisation, finding.source, finding.scope, finding.detail, *money)
    buffer = io.StringIO()
    Console(file=buffer, width=width, height=1000).print(table)
    return _with_grand_total(buffer.getvalue(), totals)


def _totals(findings: list[Finding], detailed: bool) -> list[str]:
    """Sum plain dollar amounts. Rates such as per-committer figures stay out of the total."""
    if detailed:
        return [_sum(findings, "gross"), _sum(findings, "discount"), _sum(findings, "amount")]
    return [_sum(findings, "amount")]


def _sum(findings: list[Finding], field: str) -> str:
    total = 0.0
    for finding in findings:
        match = _MONEY.fullmatch(getattr(finding, field))
        if match:
            total += float(match.group(1))
    return f"${total:.2f}"


def _with_grand_total(table_text: str, totals: list[str]) -> str:
    """Replace the bottom border with one cell across the first four columns and each total under its money column."""
    lines = table_text.splitlines()
    if not lines or "┴" not in lines[-1]:
        return table_text if table_text.endswith("\n") else f"{table_text}\n"
    parts = lines[-1].split("┴")
    if len(parts) <= len(totals):
        return table_text if table_text.endswith("\n") else f"{table_text}\n"
    merged = "┴".join(parts[: -len(totals)])
    money = [part[:-1] if index == len(totals) - 1 else part for index, part in enumerate(parts[-len(totals) :])]
    separator = f"├{merged[1:]}┼{'┼'.join(money)}┤"
    splits = [index for index, character in enumerate(separator) if character == "┼"]
    label_width = splits[0] - 1
    widths: list[int] = []
    previous = splits[0]
    for edge in [*splits[1:], len(separator) - 1]:
        widths.append(edge - previous - 1)
        previous = edge
    label = f" {'Grand Total'.ljust(max(label_width - 1, 0))}"
    cells = [f" {total.rjust(max(width - 2, len(total)))} " for width, total in zip(widths, totals, strict=True)]
    row = f"│{label}│{'│'.join(cells)}│"
    closing = f"└{'─' * label_width}┴{'┴'.join('─' * width for width in widths)}┘"
    lines[-1] = separator
    lines.extend([row, closing])
    return "\n".join(lines) + "\n"
