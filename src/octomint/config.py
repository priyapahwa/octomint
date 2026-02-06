from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .filters import FilterError

try:  # pragma: no cover - handled by runtime
    import tomllib as _toml
except ModuleNotFoundError:  # pragma: no cover
    import tomli as _toml  # type: ignore


@dataclass(frozen=True)
class ProjectConfig:
    owner: str | None = None
    owner_type: str | None = None
    project: int | None = None
    status_field: str | None = None
    statuses: list[str] | None = None
    assignees: list[str] | None = None
    labels: list[str] | None = None
    exclude_labels: list[str] | None = None
    date_source: str | None = None
    date_field: str | None = None
    date_from: str | None = None
    date_to: str | None = None
    include_missing_date: bool | None = None
    include_drafts: bool | None = None
    include_prs: bool | None = None
    include_body: bool | None = None
    include_labels: bool | None = None
    include_assignees: bool | None = None
    include_status: bool | None = None
    group_by: str | None = None
    sort_by: str | None = None
    body_max_chars: int | None = None


DEFAULT_CONFIG_LOCATIONS = [
    Path(".octomint.toml"),
    Path.home() / ".config" / "octomint" / "config.toml",
]


def _load_toml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        return _toml.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise FilterError(f"Unable to read config file: {path}") from exc
    except Exception as exc:  # noqa: BLE001
        raise FilterError(f"Invalid TOML in config file: {path}") from exc


def _get_value(data: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in data:
            return data.get(key)
    return None


def _coerce_config(data: dict[str, Any]) -> ProjectConfig:
    labels = _get_value(data, "labels", "label")
    if labels is None and data.get("label"):
        labels = [data["label"]]

    exclude_labels = _get_value(data, "exclude_labels", "exclude_label")
    if exclude_labels is None and data.get("exclude_label"):
        exclude_labels = [data["exclude_label"]]

    date_source = _get_value(data, "date_source", "date-source", "data_source", "data-source")
    date_from = _get_value(data, "date_from", "date-from")
    date_to = _get_value(data, "date_to", "date-to")

    return ProjectConfig(
        owner=_get_value(data, "owner"),
        owner_type=_get_value(data, "owner_type", "owner-type"),
        project=_get_value(data, "project"),
        status_field=_get_value(data, "status_field", "status-field"),
        statuses=_get_value(data, "statuses", "status"),
        assignees=_get_value(data, "assignees", "assignee"),
        labels=labels,
        exclude_labels=exclude_labels,
        date_source=date_source,
        date_field=_get_value(data, "date_field", "date-field"),
        date_from=date_from,
        date_to=date_to,
        include_missing_date=_get_value(data, "include_missing_date", "include-missing-date"),
        include_drafts=_get_value(data, "include_drafts", "include-drafts"),
        include_prs=_get_value(data, "include_prs", "include-prs"),
        include_body=_get_value(data, "include_body", "include-body"),
        include_labels=_get_value(data, "include_labels", "include-labels"),
        include_assignees=_get_value(data, "include_assignees", "include-assignees"),
        include_status=_get_value(data, "include_status", "include-status"),
        group_by=_get_value(data, "group_by", "group-by"),
        sort_by=_get_value(data, "sort_by", "sort-by"),
        body_max_chars=_get_value(data, "body_max_chars", "body-max-chars"),
    )


def load_config(config_path: str | None, profile: str | None) -> ProjectConfig:
    if config_path:
        path = Path(config_path)
        data = _load_toml(path)
        return _select_profile(data, profile)

    for candidate in DEFAULT_CONFIG_LOCATIONS:
        if candidate.exists():
            data = _load_toml(candidate)
            return _select_profile(data, profile)

    return ProjectConfig()


def _select_profile(data: dict[str, Any], profile: str | None) -> ProjectConfig:
    profile_name = profile or "default"
    defaults = data.get("default", {})
    profiles = data.get("profiles", {})
    selected = profiles.get(profile_name, {}) if isinstance(profiles, dict) else {}

    if profile_name != "default":
        inherit_default = bool(selected.get("inherit_default"))
        merged = {**defaults, **selected} if inherit_default else dict(selected)
    else:
        merged = {**defaults, **selected}

    return _coerce_config(merged)
