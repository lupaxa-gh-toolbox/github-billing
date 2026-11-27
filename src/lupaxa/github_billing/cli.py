"""Command line for github-billing."""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

from lupaxa.github_billing.audit import audit_organisations, list_plans
from lupaxa.github_billing.config import default_config_path, load_organisations
from lupaxa.github_billing.constants import EXIT_FAILURE, EXIT_INTERRUPTED, EXIT_SUCCESS, EXIT_USAGE, PROGRAM_NAME, PROGRAM_VERSION
from lupaxa.github_billing.errors import ConfigError, GitHubError
from lupaxa.github_billing.github import GitHubClient, resolve_token
from lupaxa.github_billing.models import Finding, View
from lupaxa.github_billing.progress import auditing
from lupaxa.github_billing.report import render, render_plans


def main(argv: list[str] | None = None) -> int:
    """Audit each configured organisation and print a table."""
    try:
        return _run(argv)
    except KeyboardInterrupt:
        print("Interrupted.", file=sys.stderr)
        return EXIT_INTERRUPTED


def _run(argv: list[str] | None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if args.version:
        print(f"{PROGRAM_NAME} {PROGRAM_VERSION}")
        return EXIT_SUCCESS
    path = Path(args.config).expanduser() if args.config else default_config_path()
    try:
        organisations = load_organisations(path)
        github = GitHubClient(resolve_token())
    except (ConfigError, GitHubError) as exc:
        print(exc, file=sys.stderr)
        return EXIT_USAGE if isinstance(exc, ConfigError) else EXIT_FAILURE
    if args.plans and (args.detailed or args.show_all):
        parser.error("--plans cannot be combined with --detailed or --all")
    if args.plans:
        return _plans(organisations, github)
    findings: list[Finding] = []
    warnings: list[str] = []
    view = View(detailed=args.detailed, show_all=args.show_all)
    with auditing(len(organisations)) as finished:
        results = audit_organisations(organisations, github, on_finished=finished, view=view)
    for result in results:
        findings.extend(result.findings)
        warnings.extend(result.warnings)
    for warning in warnings:
        print(warning, file=sys.stderr)
    width = shutil.get_terminal_size((120, 24)).columns
    sys.stdout.write(render(findings, width=width, detailed=view.detailed))
    if warnings and not findings:
        return EXIT_FAILURE
    return EXIT_SUCCESS


def _plans(organisations: list[str], github: GitHubClient) -> int:
    with auditing(len(organisations)) as finished:
        plans, warnings = list_plans(organisations, github, on_finished=finished)
    for warning in warnings:
        print(warning, file=sys.stderr)
    width = shutil.get_terminal_size((120, 24)).columns
    sys.stdout.write(render_plans(plans, width=width))
    if warnings and not plans:
        return EXIT_FAILURE
    return EXIT_SUCCESS


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=PROGRAM_NAME, description="Report which configured GitHub organisations will cost money.")
    parser.add_argument("--config", help="Organisation YAML file. Defaults to ~/.config/github-billing/organisations.yml")
    parser.add_argument("--plans", action="store_true", help="List each organisation and its current plan")
    parser.add_argument("--detailed", action="store_true", help="Show gross, discount, and net, including a bill that included usage covers")
    parser.add_argument("--all", dest="show_all", action="store_true", help="Show every billable item, including items at $0.00")
    parser.add_argument("--version", action="store_true", help="Print the version and exit")
    return parser
