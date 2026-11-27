"""Decide which GitHub features will cost money."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from lupaxa.github_billing.constants import AUDIT_WORKERS, CODE_SECURITY_USD_PER_COMMITTER, ENTERPRISE_USD_PER_SEAT, SECRET_PROTECTION_USD_PER_COMMITTER, TEAM_USD_PER_SEAT
from lupaxa.github_billing.errors import GitHubError
from lupaxa.github_billing.github import GitHubReader
from lupaxa.github_billing.models import AuditResult, Finding, OrganisationPlan, View
from lupaxa.github_billing.names import plan_name, product_name, sku_name
from lupaxa.github_billing.pool import run_labeled

_NET_FLOOR = 0.005
_POTENTIAL_PRODUCTS = ("actions", "codespaces", "copilot", "git_lfs", "models", "packages", "sandbox", "spark")


@dataclass
class _Loaded:
    """GitHub responses for one organisation. None means that call failed."""

    secret: dict[str, Any] | None = None
    code: dict[str, Any] | None = None
    usage: list[dict[str, Any]] | None = None
    copilot: dict[str, Any] | None = None
    account: dict[str, Any] | None = None
    configs: list[dict[str, Any]] | None = None
    attached: dict[int, list[dict[str, Any]]] = field(default_factory=dict)
    repos: list[dict[str, Any]] | None = None
    details: dict[str, dict[str, Any]] = field(default_factory=dict)


def audit_organisations(
    organisations: list[str],
    github: GitHubReader,
    *,
    on_finished: Callable[[str], None] | None = None,
    workers: int = AUDIT_WORKERS,
    view: View | None = None,
) -> list[AuditResult]:
    """Audit every organisation concurrently and return results in config order."""
    if not organisations:
        return []
    chosen = view or View()

    def check(name: str) -> AuditResult:
        return audit_organisation(name, github, view=chosen)

    calls = {name: (lambda name=name: check(name)) for name in organisations}
    finished = run_labeled(calls, workers=workers, on_finished=on_finished)
    results: list[AuditResult] = []
    for name in organisations:
        value = finished[name]
        if isinstance(value, Exception):
            raise value
        results.append(value)
    return results


def list_plans(organisations: list[str], github: GitHubReader, *, on_finished: Callable[[str], None] | None = None, workers: int = AUDIT_WORKERS) -> tuple[list[OrganisationPlan], list[str]]:
    """Return each organisation's current plan, in config order."""
    if not organisations:
        return [], []

    def check(name: str) -> tuple[OrganisationPlan, str | None]:
        try:
            body = github.organisation(name)
        except GitHubError as exc:
            return OrganisationPlan(name, "Unknown", ""), f"{name}: subscription: {exc}"
        return _plan_row(name, body)

    calls = {name: (lambda name=name: check(name)) for name in organisations}
    finished = run_labeled(calls, workers=workers, on_finished=on_finished)
    rows: list[OrganisationPlan] = []
    warnings: list[str] = []
    for name in organisations:
        value = finished[name]
        if isinstance(value, Exception):
            raise value
        row, warning = value
        rows.append(row)
        if warning:
            warnings.append(warning)
    return rows, warnings


def _plan_row(organisation: str, body: dict[str, Any]) -> tuple[OrganisationPlan, str | None]:
    plan = body.get("plan")
    if not isinstance(plan, dict) or not str(plan.get("name") or "").strip():
        return OrganisationPlan(organisation, "Unknown", ""), f"{organisation}: subscription: plan was not returned"
    seats = plan.get("seats")
    seat_text = "" if seats is None else str(int(seats))
    return OrganisationPlan(organisation, plan_name(str(plan.get("name"))), seat_text), None


def audit_organisation(organisation: str, github: GitHubReader, *, view: View | None = None) -> AuditResult:
    """Collect cost rows for one organisation. A failed check becomes a warning."""
    loaded, warnings = _load(organisation, github)
    return AuditResult(tuple(_findings(organisation, loaded, view or View())), tuple(warnings))


def _load(organisation: str, github: GitHubReader) -> tuple[_Loaded, list[str]]:
    calls: dict[str, Callable[[], Any]] = {
        "secret": lambda: github.security_billing(organisation, "secret_protection"),
        "code": lambda: github.security_billing(organisation, "code_security"),
        "usage": lambda: github.usage_summary(organisation),
        "copilot": lambda: github.copilot_billing(organisation),
        "account": lambda: github.organisation(organisation),
        "configs": lambda: github.security_configurations(organisation),
        "repos": lambda: github.list_repositories(organisation),
    }
    raw = run_labeled(calls)
    loaded = _Loaded()
    warnings: list[str] = []
    loaded.secret = _take(raw, "secret", organisation, "secret protection", warnings)
    loaded.code = _take(raw, "code", organisation, "code security", warnings)
    loaded.usage = _take(raw, "usage", organisation, "usage", warnings)
    loaded.copilot = _take(raw, "copilot", organisation, "copilot", warnings)
    loaded.account = _take(raw, "account", organisation, "subscription", warnings)
    loaded.configs = _take(raw, "configs", organisation, "security configurations", warnings)
    loaded.repos = _take(raw, "repos", organisation, "repositories", warnings)
    _load_details(organisation, github, loaded, warnings)
    _load_attachments(organisation, github, loaded, warnings)
    return loaded, warnings


def _take(raw: dict[str, Any], key: str, organisation: str, label: str, warnings: list[str]) -> Any:  # noqa: ANN401
    value = raw[key]
    if isinstance(value, GitHubError):
        warnings.append(f"{organisation}: {label}: {value}")
        return None
    if isinstance(value, Exception):
        raise value
    return value


def _load_details(organisation: str, github: GitHubReader, loaded: _Loaded, warnings: list[str]) -> None:
    if loaded.repos is None:
        return
    names = [str(repo.get("name", "")) for repo in loaded.repos if repo.get("private") and repo.get("name")]
    calls = {name: (lambda name=name: github.repository(organisation, name)) for name in names}
    for name, value in run_labeled(calls).items():
        if isinstance(value, GitHubError):
            warnings.append(f"{organisation}: repository {name}: {value}")
            continue
        if isinstance(value, Exception):
            raise value
        loaded.details[name] = value


def _load_attachments(organisation: str, github: GitHubReader, loaded: _Loaded, warnings: list[str]) -> None:
    if loaded.configs is None:
        return
    wanted = [int(config.get("id") or 0) for config in loaded.configs if _paid_products(config) and int(config.get("id") or 0)]
    calls = {str(config_id): (lambda config_id=config_id: github.configuration_repositories(organisation, config_id)) for config_id in wanted}
    for key, value in run_labeled(calls).items():
        if isinstance(value, GitHubError):
            warnings.append(f"{organisation}: security configuration {key}: {value}")
            continue
        if isinstance(value, Exception):
            raise value
        loaded.attached[int(key)] = value


def _findings(organisation: str, loaded: _Loaded, view: View) -> list[Finding]:
    findings: list[Finding] = []
    if loaded.secret is not None:
        findings.extend(_metered_product(organisation, loaded.secret, "Secret Protection", SECRET_PROTECTION_USD_PER_COMMITTER))
    if loaded.code is not None:
        findings.extend(_metered_product(organisation, loaded.code, "Code Security", CODE_SECURITY_USD_PER_COMMITTER))
    findings.extend(_private_repositories(organisation, loaded))
    if loaded.usage is not None:
        findings.extend(_usage(organisation, loaded, view))
    if loaded.copilot is not None:
        findings.extend(_copilot(organisation, loaded.copilot))
    if loaded.account is not None:
        findings.extend(_subscription(organisation, loaded.account, view))
    if loaded.configs is not None:
        findings.extend(_configurations(organisation, loaded))
    return _with_unused(organisation, loaded, findings, view)


def _metered_product(organisation: str, body: dict[str, Any], label: str, price: int) -> list[Finding]:
    count = int(body.get("total_advanced_security_committers") or 0)
    if count <= 0:
        return []
    names = sorted(str(item.get("name", "")) for item in _dicts(body.get("repositories")) if item.get("name"))
    scope = f"{count} active committer" if count == 1 else f"{count} active committers"
    detail = ", ".join(names) if names else "organisation"
    return [Finding(organisation, label, scope, detail, f"${count * price:.2f}/month")]


def _private_repositories(organisation: str, loaded: _Loaded) -> list[Finding]:
    if loaded.repos is None:
        return []
    billed_secret = _billed_repo_names(loaded.secret)
    billed_code = _billed_repo_names(loaded.code)
    findings: list[Finding] = []
    for name, body in loaded.details.items():
        analysis = body.get("security_and_analysis") or {}
        if _enabled(analysis, "secret_scanning", "secret_scanning_push_protection") and name not in billed_secret:
            findings.append(_forecast(organisation, "Secret Protection", name, SECRET_PROTECTION_USD_PER_COMMITTER))
        if _enabled(analysis, "code_security") and name not in billed_code:
            findings.append(_forecast(organisation, "Code Security", name, CODE_SECURITY_USD_PER_COMMITTER))
    return findings


def _forecast(organisation: str, source: str, repository: str, price: int) -> Finding:
    return Finding(organisation, source, "private repository", repository, f"${price:.2f} per active committer")


def _usage(organisation: str, loaded: _Loaded, view: View) -> list[Finding]:
    grouped: dict[tuple[str, str], list[float]] = {}
    for item in loaded.usage or []:
        net = _number(item.get("netAmount"))
        gross = _number(item.get("grossAmount"))
        included = _number(item.get("discountAmount"))
        if gross == 0 and included == 0:
            gross = net
        product = str(item.get("product") or "")
        sku = str(item.get("sku") or "")
        bucket = grouped.setdefault((product, sku), [0.0, 0.0, 0.0])
        bucket[0] += net
        bucket[1] += gross
        bucket[2] += included
    findings: list[Finding] = []
    for (product, sku), (net, gross, included) in sorted(grouped.items()):
        if not _show_usage(net, gross, included, view):
            continue
        detail = _usage_detail(product, sku, loaded, gross, included)
        findings.append(_money_finding(organisation, product_name(product), sku_name(sku), detail, gross, included, net, view))
    return findings


def _show_usage(net: float, gross: float, included: float, view: View) -> bool:
    """Return whether this usage row belongs in the report."""
    if view.show_all:
        return True
    if view.detailed and (gross >= _NET_FLOOR or included >= _NET_FLOOR or abs(net) >= _NET_FLOOR):
        return True
    return net >= _NET_FLOOR


def _money_finding(organisation: str, source: str, scope: str, detail: str, gross: float, discount: float, net: float, view: View) -> Finding:
    show_split = view.detailed or view.show_all
    return Finding(organisation, source, scope, detail, _money(net), _money(gross) if show_split else "", _money(discount) if show_split else "")


def _money(value: float) -> str:
    return f"${value:.2f}"


def _with_unused(organisation: str, loaded: _Loaded, findings: list[Finding], view: View) -> list[Finding]:
    """Add billable products that have no charge so --all can show what might start costing money."""
    if not view.show_all or loaded.usage is None:
        return findings
    seen = {item.source for item in findings}
    for code in _POTENTIAL_PRODUCTS:
        label = product_name(code)
        if label in seen:
            continue
        findings.append(_money_finding(organisation, label, "metered usage", "Not used", 0.0, 0.0, 0.0, view))
    if not _mentions(findings, "secret protection"):
        findings.append(_money_finding(organisation, "Secret Protection", "organisation", "Off", 0.0, 0.0, 0.0, view))
    if not _mentions(findings, "code security"):
        findings.append(_money_finding(organisation, "Code Security", "organisation", "Off", 0.0, 0.0, 0.0, view))
    return findings


def _mentions(findings: list[Finding], needle: str) -> bool:
    return any(needle in f"{item.source} {item.scope}".lower() for item in findings)


def _usage_detail(product: str, sku: str, loaded: _Loaded, gross: float, included: float) -> str:
    """Say whether a billed switch is still on. A metered row names the included offset."""
    key = _switch_key(product, sku)
    if key is not None:
        enabled = _switch_enabled(key, loaded)
        if enabled is None:
            return "recorded on the usage report"
        return "On" if enabled else "Off, outstanding bill"
    if included > 0:
        return f"Included ${included:.2f} of ${gross:.2f}"
    return "Metered"


def _switch_key(product: str, sku: str) -> str | None:
    label = f"{product} {sku}".lower().replace("_", " ")
    if "secret protection" in label:
        return "secret protection"
    if "code security" in label:
        return "code security"
    if "copilot" in label:
        return "copilot"
    return None


def _switch_enabled(key: str, loaded: _Loaded) -> bool | None:
    if key == "copilot":
        if loaded.copilot is None:
            return None
        return _copilot_seat_count(loaded.copilot) > 0
    if key == "secret protection":
        return _security_enabled(loaded.secret, loaded, ("secret_scanning", "secret_scanning_push_protection"))
    return _security_enabled(loaded.code, loaded, ("code_security",))


def _security_enabled(body: dict[str, Any] | None, loaded: _Loaded, keys: tuple[str, ...]) -> bool | None:
    if body is None and loaded.repos is None:
        return None
    if body is not None and int(body.get("total_advanced_security_committers") or 0) > 0:
        return True
    if loaded.repos is None:
        return None
    for detail in loaded.details.values():
        if _enabled(detail.get("security_and_analysis") or {}, *keys):
            return True
    if body is None:
        return None
    return False


def _copilot_seat_count(body: dict[str, Any]) -> int:
    breakdown = body.get("seat_breakdown")
    if not isinstance(breakdown, dict):
        return 0
    return int(breakdown.get("total") or 0)


def _subscription(organisation: str, body: dict[str, Any], view: View) -> list[Finding]:
    plan = body.get("plan")
    if not isinstance(plan, dict):
        return []
    name = str(plan.get("name") or "").lower()
    prices = {"team": (TEAM_USD_PER_SEAT, "GitHub Team"), "enterprise": (ENTERPRISE_USD_PER_SEAT, "GitHub Enterprise")}
    chosen = prices.get(name)
    if chosen is None:
        if view.show_all:
            return [_money_finding(organisation, "GitHub Free", "free plan", "Subscription", 0.0, 0.0, 0.0, view)]
        return []
    price, label = chosen
    seats = int(plan.get("seats") or 0)
    if seats <= 0:
        seats = int(plan.get("filled_seats") or 0)
    if seats <= 0:
        return []
    return [_money_finding(organisation, label, _seat_scope(seats), "Subscription", float(seats * price), 0.0, float(seats * price), view)]


def _seat_scope(seats: int) -> str:
    if seats <= 0:
        return "free plan"
    return "1 seat" if seats == 1 else f"{seats} seats"


def _copilot(organisation: str, body: dict[str, Any]) -> list[Finding]:
    total = _copilot_seat_count(body)
    if total <= 0:
        return []
    plan = str(body.get("plan_type") or "copilot")
    scope = "1 seat" if total == 1 else f"{total} seats"
    return [Finding(organisation, "GitHub Copilot", scope, plan, "billed per seat")]


def _configurations(organisation: str, loaded: _Loaded) -> list[Finding]:
    findings: list[Finding] = []
    for config in loaded.configs or []:
        products = _paid_products(config)
        if not products:
            continue
        config_id = int(config.get("id") or 0)
        attached = loaded.attached.get(config_id, [])
        if config_id and config_id not in loaded.attached:
            continue
        if config.get("enforcement") != "enforced" and not attached:
            continue
        name = str(config.get("name") or "security configuration")
        scope = "enforced" if config.get("enforcement") == "enforced" else f"{len(attached)} repositories"
        findings.append(Finding(organisation, ", ".join(products), scope, name, "applies a paid security product"))
    return findings


def _paid_products(config: dict[str, Any]) -> list[str]:
    products: list[str] = []
    if config.get("secret_scanning") == "enabled" or config.get("advanced_security") == "enabled":
        products.append("Secret Protection")
    if config.get("code_scanning_default_setup") == "enabled" or config.get("code_security") == "enabled":
        products.append("Code Security")
    return products


def _billed_repo_names(body: dict[str, Any] | None) -> set[str]:
    if body is None:
        return set()
    return {str(item.get("name")) for item in _dicts(body.get("repositories")) if item.get("name")}


def _enabled(analysis: object, *keys: str) -> bool:
    if not isinstance(analysis, dict):
        return False
    return any(isinstance(analysis.get(key), dict) and analysis[key].get("status") == "enabled" for key in keys)


def _dicts(value: object) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def _number(value: object) -> float:
    if isinstance(value, int | float):
        return float(value)
    return 0.0
