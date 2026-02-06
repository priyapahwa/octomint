from __future__ import annotations

import argparse
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Iterable

from dotenv import load_dotenv

from .config import load_config
from .filters import FilterOptions, FilterError, filter_items, parse_datetime
from .github import GitHubClient, GitHubError, fetch_project_items, serialize_items
from .render import RenderOptions, render_markdown

DEFAULT_STATUS_FIELD = "Status"


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="octomint",
        description="Generate meeting agenda notes from GitHub Projects v2.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    fetch = subparsers.add_parser("fetch", help="Fetch project items and create agenda file.")
    fetch.add_argument("--config", help="Path to config file.")
    fetch.add_argument(
        "--profile",
        default=os.environ.get("OCTOMINT_PROFILE", "default"),
        help="Config profile name (default: default).",
    )
    fetch.add_argument("--owner", help="Organization or user login.")
    fetch.add_argument(
        "--owner-type",
        choices=["org", "user"],
        help="Owner type: org or user.",
    )
    fetch.add_argument("--project", type=int, help="Project number.")
    fetch.add_argument("--token", help="GitHub token (or set GITHUB_TOKEN or OCTOMINT_TOKEN).")
    fetch.add_argument("--status", action="append", default=[], help="Status value to include.")
    fetch.add_argument("--assignee", action="append", default=[], help="Assignee login to include.")
    fetch.add_argument("--label", action="append", default=[], help="Label name to include.")
    fetch.add_argument(
        "--exclude-label", action="append", default=[], help="Label name to exclude."
    )
    fetch.add_argument(
        "--date-from", help="Start date (ISO). Example: 2026-02-01 or 2026-02-01T00:00:00Z"
    )
    fetch.add_argument(
        "--date-to", help="End date (ISO). Example: 2026-02-29 or 2026-02-29T23:59:59Z"
    )
    fetch.add_argument(
        "--date-source",
        choices=["created", "updated", "field"],
        help="Where to read date from.",
    )
    fetch.add_argument(
        "--date-field",
        help="Project date field name (required when --date-source field).",
    )
    fetch.add_argument(
        "--include-missing-date",
        action="store_true",
        default=None,
        help="Include items missing a date value.",
    )
    fetch.add_argument(
        "--status-field",
        help=f"Project status field name (default: {DEFAULT_STATUS_FIELD}).",
    )
    fetch.add_argument(
        "--group-by",
        choices=["status", "assignee", "label", "none"],
        help="Group output by field.",
    )
    body_group = fetch.add_mutually_exclusive_group()
    body_group.add_argument(
        "--include-body",
        action="store_true",
        default=None,
        help="Include issue/PR description.",
    )
    body_group.add_argument(
        "--no-body",
        action="store_false",
        dest="include_body",
        default=None,
        help="Exclude issue/PR description.",
    )
    fetch.add_argument(
        "--body-max-chars",
        type=int,
        help="Limit description length.",
    )
    fetch.add_argument(
        "--include-drafts", action="store_true", default=None, help="Include draft issues."
    )
    fetch.add_argument(
        "--include-prs", action="store_true", default=None, help="Include pull requests."
    )
    fetch.add_argument(
        "--include-labels", action="store_true", default=None, help="Include labels in output."
    )
    fetch.add_argument(
        "--include-assignees",
        action="store_true",
        default=None,
        help="Include assignees in output.",
    )
    fetch.add_argument(
        "--include-status", action="store_true", default=None, help="Include status in output."
    )
    fetch.add_argument("--output", required=True, help="Output Markdown file.")
    fetch.add_argument(
        "--json-output",
        help="Optional JSON output file for raw data.",
    )
    fetch.add_argument(
        "--sort-by",
        choices=["updated", "created", "title"],
        help="Sort order inside groups.",
    )

    return parser.parse_args()


def _sort_items(items: Iterable, sort_by: str) -> list:
    if sort_by == "title":
        return sorted(items, key=lambda item: item.title.lower())
    if sort_by == "created":
        return sorted(items, key=lambda item: item.created_at or "")
    return sorted(items, key=lambda item: item.updated_at or "")


def _dedupe_items(items: Iterable) -> list:
    seen: set[str] = set()
    deduped = []
    for item in items:
        key = item.item_id or item.url or item.title
        if key in seen:
            continue
        seen.add(key)
        deduped.append(item)
    return deduped


def _parse_optional_date(value: str | None, *, end_of_day: bool = False) -> datetime | None:
    if not value:
        return None
    has_time = "T" in value or " " in value
    parsed = parse_datetime(value)
    if end_of_day and not has_time:
        return parsed.replace(hour=23, minute=59, second=59, microsecond=999999)
    return parsed


def _resolve_token(cli_token: str | None) -> str:
    load_dotenv(override=False)
    token = cli_token or os.environ.get("OCTOMINT_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not token:
        raise GitHubError("Missing token. Use --token or set GITHUB_TOKEN/OCTOMINT_TOKEN.")
    return token


def _write_file(path: str, content: str) -> None:
    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(content, encoding="utf-8")


def _pick_value(cli_value, config_value, default_value):
    if cli_value is not None:
        return cli_value
    if config_value is not None:
        return config_value
    return default_value


def _pick_list(cli_list: list[str], config_list: list[str] | None) -> list[str]:
    return cli_list if cli_list else (config_list or [])


def main() -> int:
    args = _parse_args()

    if args.command == "fetch":
        try:
            token = _resolve_token(args.token)
            config = load_config(args.config, args.profile)

            owner = _pick_value(args.owner, config.owner, None)
            owner_type = _pick_value(args.owner_type, config.owner_type, "org")
            project = _pick_value(args.project, config.project, None)
            status_field = _pick_value(args.status_field, config.status_field, DEFAULT_STATUS_FIELD)
            date_source = _pick_value(args.date_source, config.date_source, "updated")
            date_field = _pick_value(args.date_field, config.date_field, None)
            date_from = _pick_value(args.date_from, config.date_from, None)
            date_to = _pick_value(args.date_to, config.date_to, None)
            include_missing_date = _pick_value(
                args.include_missing_date, config.include_missing_date, False
            )
            include_drafts = _pick_value(args.include_drafts, config.include_drafts, False)
            include_prs = _pick_value(args.include_prs, config.include_prs, False)
            include_body = _pick_value(args.include_body, config.include_body, True)
            include_labels = _pick_value(args.include_labels, config.include_labels, False)
            include_assignees = _pick_value(
                args.include_assignees, config.include_assignees, True
            )
            include_status = _pick_value(args.include_status, config.include_status, False)
            group_by = _pick_value(args.group_by, config.group_by, "status")
            sort_by = _pick_value(args.sort_by, config.sort_by, "updated")
            body_max_chars = _pick_value(args.body_max_chars, config.body_max_chars, 600)

            if not owner or project is None:
                raise GitHubError(
                    "Missing required project info. Provide --owner/--project or set them in config."
                )

            client = GitHubClient(token)
            items = fetch_project_items(
                client=client,
                owner=owner,
                owner_type=owner_type,
                project_number=project,
                status_field_name=status_field,
                include_drafts=include_drafts,
                include_prs=include_prs,
            )
            items = _dedupe_items(items)

            filter_options = FilterOptions(
                statuses=_pick_list(args.status, config.statuses),
                assignees=_pick_list(args.assignee, config.assignees),
                include_labels=_pick_list(args.label, config.labels),
                exclude_labels=_pick_list(args.exclude_label, config.exclude_labels),
                date_from=_parse_optional_date(date_from),
                date_to=_parse_optional_date(date_to, end_of_day=True),
                date_source=date_source,
                date_field=date_field,
                include_missing_date=include_missing_date,
            )
            filtered = filter_items(items, filter_options)
            filtered = _sort_items(filtered, sort_by)

            render_options = RenderOptions(
                include_body=include_body,
                body_max_chars=body_max_chars,
                group_by=group_by,
                include_assignees=include_assignees,
                include_labels=include_labels,
                include_status=include_status,
            )
            markdown = render_markdown(filtered, render_options)
            _write_file(args.output, markdown)

            if args.json_output:
                _write_file(args.json_output, json.dumps(serialize_items(filtered), indent=2))

            return 0
        except (GitHubError, FilterError) as exc:
            print(f"Error: {exc}")
            return 1

    return 1
