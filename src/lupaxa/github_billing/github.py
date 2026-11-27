"""Read-only GitHub calls used by the cost audit."""

from __future__ import annotations

import os
import shutil
import subprocess
import threading
from datetime import UTC, datetime
from typing import Any, Protocol

import requests

from lupaxa.github_billing.constants import API_BASE_URL, API_VERSION, DEFAULT_TIMEOUT, USER_AGENT
from lupaxa.github_billing.errors import GitHubError, GitHubForbidden, GitHubNotFound


class GitHubReader(Protocol):
    """The slice of GitHub the audit needs."""

    def security_billing(self, organisation: str, product: str) -> dict[str, Any]:
        """Return the advanced-security billing payload for one product."""
        raise NotImplementedError

    def organisation(self, organisation: str) -> dict[str, Any]:
        """Return the organisation, including its plan."""
        raise NotImplementedError

    def list_repositories(self, organisation: str) -> list[dict[str, Any]]:
        """Return repositories, including private ones."""
        raise NotImplementedError

    def repository(self, organisation: str, name: str) -> dict[str, Any]:
        """Return one repository, including security_and_analysis."""
        raise NotImplementedError

    def usage_items(self, organisation: str) -> list[dict[str, Any]]:
        """Return metered usage items for the organisation."""
        raise NotImplementedError

    def usage_summary(self, organisation: str) -> list[dict[str, Any]]:
        """Return this month's usage summary, including included-usage discounts."""
        raise NotImplementedError

    def copilot_billing(self, organisation: str) -> dict[str, Any]:
        """Return the Copilot seat summary."""
        raise NotImplementedError

    def security_configurations(self, organisation: str) -> list[dict[str, Any]]:
        """Return code-security configurations."""
        raise NotImplementedError

    def configuration_repositories(self, organisation: str, configuration_id: int) -> list[dict[str, Any]]:
        """Return repositories attached to a security configuration."""
        raise NotImplementedError


def resolve_token() -> str:
    """Use GITHUB_TOKEN, then GH_TOKEN, then the gh CLI."""
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        return token
    gh = shutil.which("gh")
    if gh is None:
        message = "Set GITHUB_TOKEN or install the gh CLI"
        raise GitHubError(message)
    completed = subprocess.run([gh, "auth", "token"], check=False, capture_output=True, text=True)  # noqa: S603
    token = completed.stdout.strip()
    if completed.returncode != 0 or not token:
        message = "gh auth token did not return a token"
        raise GitHubError(message)
    return token


class GitHubClient:
    """HTTP client for the billing endpoints."""

    def __init__(self, token: str, session: requests.Session | None = None) -> None:
        """Store the token and an optional session. Each worker thread gets its own session."""
        self._headers = {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "User-Agent": USER_AGENT,
            "X-GitHub-Api-Version": API_VERSION,
        }
        self._owner = threading.get_ident()
        self._local = threading.local()
        self._session = session or self._new_session()
        self._session.headers.update(self._headers)

    def security_billing(self, organisation: str, product: str) -> dict[str, Any]:
        """Return secret-protection or code-security committers."""
        body = self._get(
            f"/orgs/{organisation}/settings/billing/advanced-security",
            {"advanced_security_product": product},
        )
        return _as_dict(body)

    def organisation(self, organisation: str) -> dict[str, Any]:
        """Return the organisation, including its plan."""
        return _as_dict(self._get(f"/orgs/{organisation}", None))

    def list_repositories(self, organisation: str) -> list[dict[str, Any]]:
        """Return every repository in the organisation."""
        return self._get_pages(f"/orgs/{organisation}/repos", {"per_page": "100", "type": "all"})

    def repository(self, organisation: str, name: str) -> dict[str, Any]:
        """Return one repository."""
        return _as_dict(self._get(f"/repos/{organisation}/{name}", None))

    def usage_items(self, organisation: str) -> list[dict[str, Any]]:
        """Return usage items, following pagination."""
        items: list[dict[str, Any]] = []
        path: str | None = f"/orgs/{organisation}/settings/billing/usage"
        params: dict[str, str] | None = {"per_page": "100"}
        while path is not None:
            response = self._request(path, params)
            body = response.json()
            if isinstance(body, dict):
                items.extend(_dict_list(body.get("usageItems")))
            elif isinstance(body, list):
                items.extend(_dict_list(body))
            path = _next_link(response.headers.get("Link"))
            params = None
        return items

    def usage_summary(self, organisation: str) -> list[dict[str, Any]]:
        """Return this month's summary. netAmount is gross minus included usage."""
        today = datetime.now(UTC)
        body = self._get(f"/orgs/{organisation}/settings/billing/usage/summary", {"year": str(today.year), "month": str(today.month)})
        if isinstance(body, dict):
            return _dict_list(body.get("usageItems"))
        return _dict_list(body)

    def copilot_billing(self, organisation: str) -> dict[str, Any]:
        """Return Copilot billing."""
        return _as_dict(self._get(f"/orgs/{organisation}/copilot/billing", None))

    def security_configurations(self, organisation: str) -> list[dict[str, Any]]:
        """Return security configurations."""
        body = self._get(f"/orgs/{organisation}/code-security/configurations", None)
        return _dict_list(body)

    def configuration_repositories(self, organisation: str, configuration_id: int) -> list[dict[str, Any]]:
        """Return repositories attached to a configuration."""
        path = f"/orgs/{organisation}/code-security/configurations/{configuration_id}/repositories"
        return _dict_list(self._get(path, None))

    def _get(self, path: str, params: dict[str, str] | None) -> object:
        body: object = self._request(path, params).json()
        return body

    def _get_pages(self, path: str, params: dict[str, str]) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        next_path: str | None = path
        next_params: dict[str, str] | None = params
        while next_path is not None:
            response = self._request(next_path, next_params)
            items.extend(_dict_list(response.json()))
            next_path = _next_link(response.headers.get("Link"))
            next_params = None
        return items

    def _request(self, path: str, params: dict[str, str] | None) -> requests.Response:
        url = path if path.startswith("https://") else f"{API_BASE_URL}{path}"
        response = self._http().get(url, params=params, timeout=DEFAULT_TIMEOUT)
        if response.status_code == 404:
            message = f"Not found: {path}"
            raise GitHubNotFound(message)
        if response.status_code == 403:
            message = f"Forbidden: {path}"
            raise GitHubForbidden(message)
        if response.status_code >= 400:
            message = f"GitHub returned {response.status_code} for {path}"
            raise GitHubError(message)
        return response

    def _new_session(self) -> requests.Session:
        created = requests.Session()
        created.headers.update(self._headers)
        return created

    def _http(self) -> requests.Session:
        if threading.get_ident() == self._owner:
            return self._session
        cached: requests.Session | None = getattr(self._local, "session", None)
        if cached is None:
            cached = self._new_session()
            self._local.session = cached
        return cached


def _as_dict(body: object) -> dict[str, Any]:
    if isinstance(body, dict):
        return body
    message = "GitHub returned a response that was not an object"
    raise GitHubError(message)


def _dict_list(body: object) -> list[dict[str, Any]]:
    if not isinstance(body, list):
        message = "GitHub returned a response that was not a list"
        raise GitHubError(message)
    return [item for item in body if isinstance(item, dict)]


def _next_link(header: str | None) -> str | None:
    if not header:
        return None
    for part in header.split(","):
        if 'rel="next"' not in part:
            continue
        start = part.find("<")
        end = part.find(">")
        if start != -1 and end != -1:
            return part[start + 1 : end]
    return None
