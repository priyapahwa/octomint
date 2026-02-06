from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterable

from .github import ProjectItem


class FilterError(ValueError):
    pass


@dataclass(frozen=True)
class FilterOptions:
    statuses: list[str]
    assignees: list[str]
    include_labels: list[str]
    exclude_labels: list[str]
    date_from: datetime | None
    date_to: datetime | None
    date_source: str
    date_field: str | None
    include_missing_date: bool


def parse_datetime(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise FilterError(f"Invalid ISO date or datetime: {value}") from exc
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed


def _date_for_item(item: ProjectItem, options: FilterOptions) -> datetime | None:
    if options.date_source == "created":
        return parse_datetime(item.created_at) if item.created_at else None
    if options.date_source == "updated":
        return parse_datetime(item.updated_at) if item.updated_at else None
    if options.date_source == "field":
        if not options.date_field:
            raise FilterError("--date-field is required when --date-source field")
        raw = item.date_fields.get(options.date_field)
        return parse_datetime(raw) if raw else None
    raise FilterError(f"Unknown date source: {options.date_source}")


def _matches_labels(item: ProjectItem, include_labels: list[str], exclude_labels: list[str]) -> bool:
    labels = {label.lower() for label in item.labels}
    labels.update(value.lower() for value in item.text_fields.values())
    if include_labels and not any(lbl.lower() in labels for lbl in include_labels):
        return False
    if exclude_labels and any(lbl.lower() in labels for lbl in exclude_labels):
        return False
    return True


def _matches_assignees(item: ProjectItem, assignees: list[str]) -> bool:
    if not assignees:
        return True
    item_assignees = {assignee.lower() for assignee in item.assignees}
    return any(assignee.lower() in item_assignees for assignee in assignees)


def _matches_status(item: ProjectItem, statuses: list[str]) -> bool:
    if not statuses:
        return True
    return item.status is not None and item.status.lower() in {s.lower() for s in statuses}


def filter_items(items: Iterable[ProjectItem], options: FilterOptions) -> list[ProjectItem]:
    filtered: list[ProjectItem] = []
    for item in items:
        if not _matches_status(item, options.statuses):
            continue
        if not _matches_assignees(item, options.assignees):
            continue
        if not _matches_labels(item, options.include_labels, options.exclude_labels):
            continue

        if options.date_from or options.date_to:
            date_value = _date_for_item(item, options)
            if date_value is None:
                if options.include_missing_date:
                    filtered.append(item)
                continue
            if options.date_from and date_value < options.date_from:
                continue
            if options.date_to and date_value > options.date_to:
                continue

        filtered.append(item)
    return filtered
