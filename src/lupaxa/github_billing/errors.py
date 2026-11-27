"""Errors raised while reading config or GitHub."""

from __future__ import annotations


class ConfigError(Exception):
    """The organisation config file is missing or not the expected shape."""


class GitHubError(Exception):
    """A GitHub request failed."""


class GitHubForbidden(GitHubError):
    """The token cannot read this endpoint."""


class GitHubNotFound(GitHubError):
    """The organisation or endpoint does not exist."""
