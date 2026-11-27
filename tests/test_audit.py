"""Tests for organisation cost classification."""

from __future__ import annotations

import time
from typing import Any

from lupaxa.github_billing.audit import audit_organisation, audit_organisations, list_plans
from lupaxa.github_billing.models import Finding, OrganisationPlan, View


class FakeGitHub:
    """Canned GitHub responses."""

    def __init__(self) -> None:
        """Start with an organisation that has nothing billable."""
        self.secret: dict[str, Any] = {"total_advanced_security_committers": 0, "repositories": []}
        self.code: dict[str, Any] = {"total_advanced_security_committers": 0, "repositories": []}
        self.repos: list[dict[str, Any]] = []
        self.details: dict[str, dict[str, Any]] = {}
        self.usage: list[dict[str, Any]] = []
        self.copilot: dict[str, Any] = {"seat_breakdown": {"total": 0}, "plan_type": "business"}
        self.account: dict[str, Any] = {"plan": {"name": "free", "seats": 0, "filled_seats": 0}}
        self.configs: list[dict[str, Any]] = []
        self.attached: dict[int, list[dict[str, Any]]] = {}

    def security_billing(self, organisation: str, product: str) -> dict[str, Any]:
        return self.secret if product == "secret_protection" else self.code

    def list_repositories(self, organisation: str) -> list[dict[str, Any]]:
        return self.repos

    def repository(self, organisation: str, name: str) -> dict[str, Any]:
        return self.details[name]

    def usage_items(self, organisation: str) -> list[dict[str, Any]]:
        return self.usage

    def usage_summary(self, organisation: str) -> list[dict[str, Any]]:
        return self.usage

    def copilot_billing(self, organisation: str) -> dict[str, Any]:
        return self.copilot

    def organisation(self, organisation: str) -> dict[str, Any]:
        return self.account

    def security_configurations(self, organisation: str) -> list[dict[str, Any]]:
        return self.configs

    def configuration_repositories(self, organisation: str, configuration_id: int) -> list[dict[str, Any]]:
        return self.attached.get(configuration_id, [])


def test_private_secret_scanning_is_a_cost() -> None:
    github = FakeGitHub()
    github.repos = [{"name": "site", "private": True}]
    github.details = {"site": {"security_and_analysis": {"secret_scanning": {"status": "enabled"}}}}
    result = audit_organisation("example", github)
    assert result.findings == (Finding("example", "Secret Protection", "private repository", "site", "$19.00 per active committer"),)


def test_public_secret_scanning_is_not_a_cost() -> None:
    github = FakeGitHub()
    github.repos = [{"name": "site", "private": False}]
    github.details = {"site": {"security_and_analysis": {"secret_scanning": {"status": "enabled"}}}}
    result = audit_organisation("example", github)
    assert result.findings == ()


def test_active_committer_uses_the_list_price() -> None:
    github = FakeGitHub()
    github.secret = {"total_advanced_security_committers": 1, "repositories": [{"name": "site"}]}
    result = audit_organisation("example", github)
    assert result.findings == (Finding("example", "Secret Protection", "1 active committer", "site", "$19.00/month"),)


def test_included_usage_that_covers_the_meter_is_not_a_charge() -> None:
    github = FakeGitHub()
    github.usage = [{"product": "Actions", "sku": "actions_linux", "grossAmount": 48.45, "discountAmount": 48.45, "netAmount": 0}]
    result = audit_organisation("example", github)
    assert result.findings == ()


def test_a_partial_included_offset_leaves_only_the_net() -> None:
    github = FakeGitHub()
    github.usage = [{"product": "Actions", "sku": "actions_linux", "grossAmount": 20.00, "discountAmount": 18.00, "netAmount": 2.00}]
    result = audit_organisation("example", github)
    assert result.findings == (Finding("example", "Actions", "Actions Linux", "Included $18.00 of $20.00", "$2.00"),)


def test_recorded_usage_with_a_net_charge_is_included() -> None:
    github = FakeGitHub()
    github.usage = [{"product": "actions", "sku": "Actions Linux", "netAmount": 0.23}]
    result = audit_organisation("example", github)
    assert result.findings == (Finding("example", "Actions", "Actions Linux", "Metered", "$0.23"),)


def test_secret_protection_bill_remains_after_it_is_turned_off() -> None:
    github = FakeGitHub()
    github.usage = [{"product": "ghas", "sku": "Secret Protection", "netAmount": 19.0}]
    result = audit_organisation("example", github)
    assert result.findings == (Finding("example", "GitHub Advanced Security", "Secret Protection", "Off, outstanding bill", "$19.00"),)


def test_secret_protection_bill_says_on_while_a_private_repository_has_it_enabled() -> None:
    github = FakeGitHub()
    github.usage = [{"product": "ghas", "sku": "Secret Protection", "netAmount": 19.0}]
    github.repos = [{"name": "site", "private": True}]
    github.details = {"site": {"security_and_analysis": {"secret_scanning": {"status": "enabled"}}}}
    result = audit_organisation("example", github)
    assert Finding("example", "GitHub Advanced Security", "Secret Protection", "On", "$19.00") in result.findings


def test_zero_net_usage_is_ignored() -> None:
    github = FakeGitHub()
    github.usage = [{"product": "actions", "sku": "Actions Linux", "netAmount": 0}]
    result = audit_organisation("example", github)
    assert result.findings == ()


def test_unused_security_configuration_is_ignored() -> None:
    github = FakeGitHub()
    github.configs = [{"id": 17, "name": "GitHub recommended", "enforcement": "unenforced", "secret_scanning": "enabled", "target_type": "global"}]
    result = audit_organisation("example", github)
    assert result.findings == ()


def test_detailed_keeps_a_bill_that_the_discount_covers() -> None:
    github = FakeGitHub()
    github.usage = [{"product": "Actions", "sku": "actions_linux", "grossAmount": 48.45, "discountAmount": 48.45, "netAmount": 0}]
    result = audit_organisation("example", github, view=View(detailed=True))
    assert result.findings == (Finding("example", "Actions", "Actions Linux", "Included $48.45 of $48.45", "$0.00", "$48.45", "$48.45"),)


def test_all_lists_a_zero_meter_and_products_that_are_not_in_use() -> None:
    github = FakeGitHub()
    github.usage = [{"product": "actions", "sku": "actions_storage", "grossAmount": 0, "discountAmount": 0, "netAmount": 0}]
    result = audit_organisation("example", github, view=View(show_all=True))
    rows = {(item.source, item.scope, item.detail, item.amount) for item in result.findings}
    assert ("Actions", "Actions Storage", "Metered", "$0.00") in rows
    assert ("Packages", "metered usage", "Not used", "$0.00") in rows
    assert ("GitHub Free", "free plan", "Subscription", "$0.00") in rows
    assert ("Secret Protection", "organisation", "Off", "$0.00") in rows


def test_plans_lists_the_current_plan_and_does_not_treat_a_missing_plan_as_free() -> None:
    team = FakeGitHub()
    team.account = {"plan": {"name": "team", "seats": 1, "filled_seats": 1}}
    missing = FakeGitHub()
    missing.account = {}
    plans, warnings = list_plans(["team-org", "blank-org"], _Plans({"team-org": team, "blank-org": missing}))
    assert plans == [OrganisationPlan("team-org", "GitHub Team", "1"), OrganisationPlan("blank-org", "Unknown", "")]
    assert warnings == ["blank-org: subscription: plan was not returned"]


class _Plans:
    """Route each organisation to its own fake client."""

    def __init__(self, clients: dict[str, FakeGitHub]) -> None:
        self._clients = clients

    def organisation(self, organisation: str) -> dict[str, Any]:
        return self._clients[organisation].organisation(organisation)


def test_a_free_plan_is_not_a_subscription() -> None:
    result = audit_organisation("example", FakeGitHub())
    assert result.findings == ()


def test_a_team_subscription_is_charged_per_seat() -> None:
    github = FakeGitHub()
    github.account = {"plan": {"name": "team", "seats": 1, "filled_seats": 1}}
    result = audit_organisation("example", github)
    assert result.findings == (Finding("example", "GitHub Team", "1 seat", "Subscription", "$4.00"),)


def test_results_stay_in_config_order_while_progress_follows_completion() -> None:
    class SlowFirst(FakeGitHub):
        def usage_summary(self, organisation: str) -> list[dict[str, Any]]:
            if organisation == "first":
                time.sleep(0.05)
            amount = 1.0 if organisation == "first" else 2.0
            return [{"product": "actions", "sku": "Actions Linux", "netAmount": amount}]

    finished: list[str] = []
    results = audit_organisations(["first", "second"], SlowFirst(), on_finished=finished.append, workers=2)
    assert [item.findings[0].amount for item in results] == ["$1.00", "$2.00"]
    assert finished == ["second", "first"]
