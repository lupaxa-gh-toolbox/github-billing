"""The report is a table."""

from __future__ import annotations

from lupaxa.github_billing.models import Finding, OrganisationPlan
from lupaxa.github_billing.report import render, render_plans


def test_render_includes_the_organisation() -> None:
    text = render([Finding("example-org", "Secret Protection", "private repository", "site", "$19.00 per active committer")], width=160)
    assert "example-org" in text
    assert "Secret Protection" in text
    assert "Organisation" in text
    assert "Grand Total" in text


def test_grand_total_spans_the_first_columns_and_sums_plain_amounts() -> None:
    text = render(
        [
            Finding("example-org", "Actions", "Actions Linux", "Metered", "$1.25"),
            Finding("example-org", "GitHub Advanced Security", "Secret Protection", "Off, outstanding bill", "$2.75"),
            Finding("example-org", "Secret Protection", "private repository", "site", "$19.00 per active committer"),
        ],
        width=160,
    )
    total_line = next(line for line in text.splitlines() if "Grand Total" in line)
    assert total_line.count("│") == 3
    assert "$4.00" in total_line
    _assert_amount_has_space_either_side(text, "$4.00")
    assert text.splitlines()[-1].count("┴") == 1


def test_amount_column_widens_so_the_grand_total_keeps_its_spaces() -> None:
    text = render([Finding("example-org", "Actions", "Actions Linux", "Metered", "$50.00") for _ in range(20)], width=160)
    _assert_amount_has_space_either_side(text, "$1000.00")


def _assert_amount_has_space_either_side(text: str, total: str) -> None:
    total_line = next(line for line in text.splitlines() if "Grand Total" in line)
    cell = total_line[total_line.rfind("│", 0, len(total_line) - 1) :]
    assert cell == f"│ {total} │" or cell.startswith("│ ") and cell.endswith(" │") and total in cell
    footer = text.splitlines()[-1]
    assert footer.split("┴")[-1].count("─") >= len(total) + 2


def test_detailed_columns_sum_gross_discount_and_net() -> None:
    text = render(
        [
            Finding("example-org", "Actions", "Actions Linux", "Included $48.45 of $48.45", "$0.00", "$48.45", "$48.45"),
            Finding("example-org", "GitHub Team", "1 seat", "Subscription", "$4.00", "$4.00", "$0.00"),
        ],
        width=160,
        detailed=True,
    )
    assert "Gross" in text
    assert "Discount" in text
    assert "Net" in text
    total_line = next(line for line in text.splitlines() if "Grand Total" in line)
    assert total_line.count("│") == 5
    assert " $52.45 " in total_line
    assert " $48.45 " in total_line
    assert " $4.00 " in total_line
    assert text.splitlines()[-1].count("┴") == 3


def test_render_plans_lists_the_organisation_and_plan() -> None:
    text = render_plans([OrganisationPlan("example-org", "GitHub Team", "1"), OrganisationPlan("another-org", "GitHub Free", "0")], width=80)
    assert "GitHub plans" in text
    assert "example-org" in text
    assert "GitHub Team" in text
    assert "Grand Total" not in text


def test_render_empty() -> None:
    assert render([]) == "No upcoming costs.\n"
