from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Iterable

from .github import ProjectItem
import re

from .utils import compact_whitespace, truncate_text


@dataclass(frozen=True)
class RenderOptions:
    include_body: bool
    body_max_chars: int
    group_by: str
    include_assignees: bool
    include_labels: bool
    include_status: bool


def _group_key(item: ProjectItem, group_by: str) -> list[str]:
    if group_by == "status":
        return [item.status or "No Status"]
    if group_by == "assignee":
        return item.assignees or ["Unassigned"]
    if group_by == "label":
        return item.labels or ["No Labels"]
    return ["All Items"]


def _format_meta(item: ProjectItem, options: RenderOptions) -> str:
    parts: list[str] = []
    if options.include_status and item.status:
        parts.append(item.status)
    if options.include_assignees and item.assignees:
        parts.append("Assignees: " + ", ".join(item.assignees))
    if options.include_labels and item.labels:
        parts.append("Labels: " + ", ".join(item.labels))
    return " — ".join(parts)


def _normalize_body_lines(body: str, max_chars: int) -> list[str]:
    raw_lines = [line.strip() for line in body.splitlines()]
    lines = [line for line in raw_lines if line]
    if not lines:
        return []

    normalized: list[str] = []
    for line in lines:
        line = re.sub(r"^[-*]\s+", "", line)
        normalized.append(line)

    if max_chars > 0:
        joined = "\n".join(normalized)
        truncated = truncate_text(joined, max_chars)
        normalized = [part for part in truncated.splitlines() if part]

    return normalized


def _format_item(item: ProjectItem, options: RenderOptions) -> list[str]:
    title = compact_whitespace(item.title)
    if item.url:
        line = f"- [{title}]({item.url})"
    else:
        line = f"- {title}"

    meta = _format_meta(item, options)
    if meta:
        line = f"{line} ({meta})"

    lines = [line]
    if options.include_body and item.body:
        body_lines = _normalize_body_lines(item.body, options.body_max_chars)
        for body_line in body_lines:
            lines.append(f"  - {body_line}")
    return lines


def render_markdown(items: Iterable[ProjectItem], options: RenderOptions) -> str:
    grouped: dict[str, list[ProjectItem]] = defaultdict(list)
    for item in items:
        for key in _group_key(item, options.group_by):
            grouped[key].append(item)

    blocks: list[str] = []
    for group in sorted(grouped.keys()):
        if options.group_by != "none":
            blocks.append(f"## {group}")
        for item in grouped[group]:
            blocks.extend(_format_item(item, options))
        blocks.append("")

    return "\n".join(blocks).strip() + "\n"
