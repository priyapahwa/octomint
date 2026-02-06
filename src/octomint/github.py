from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any, Iterable

import requests

GITHUB_GRAPHQL_URL = "https://api.github.com/graphql"


class GitHubError(RuntimeError):
    pass


@dataclass(frozen=True)
class ProjectItem:
    item_id: str
    content_type: str
    title: str
    url: str | None
    body: str | None
    created_at: str | None
    updated_at: str | None
    assignees: list[str]
    labels: list[str]
    status: str | None
    date_fields: dict[str, str]
    text_fields: dict[str, str]


class GitHubClient:
    def __init__(self, token: str, api_url: str = GITHUB_GRAPHQL_URL, timeout: int = 20) -> None:
        self._token = token
        self._api_url = api_url
        self._timeout = timeout
        self._session = requests.Session()
        self._session.headers.update(
            {
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            }
        )

    def graphql(self, query: str, variables: dict[str, Any]) -> dict[str, Any]:
        payload = {"query": query, "variables": variables}
        for attempt in range(4):
            response = self._session.post(self._api_url, json=payload, timeout=self._timeout)
            if response.status_code in {502, 503, 504, 429}:
                time.sleep(1.5 * (attempt + 1))
                continue
            if response.status_code == 401:
                raise GitHubError("Unauthorized: verify your GitHub token.")
            if response.status_code == 403:
                remaining = response.headers.get("X-RateLimit-Remaining")
                if remaining == "0":
                    reset = response.headers.get("X-RateLimit-Reset")
                    raise GitHubError(
                        "Rate limit exceeded. Wait until reset and try again."
                        f" Reset at: {reset}"
                    )
            if response.status_code >= 400:
                raise GitHubError(
                    f"GitHub API error {response.status_code}: {response.text[:500]}"
                )
            payload = response.json()
            if "errors" in payload and payload["errors"]:
                messages = "; ".join(err.get("message", "Unknown error") for err in payload["errors"])
                raise GitHubError(f"GitHub GraphQL error: {messages}")
            return payload.get("data", {})
        raise GitHubError("GitHub API temporarily unavailable. Please retry.")


ORG_PROJECT_ITEMS_QUERY = """
query($owner: String!, $projectNumber: Int!, $after: String) {
  organization(login: $owner) {
    projectV2(number: $projectNumber) {
      items(first: 100, after: $after) {
        nodes {
          id
          type
          content {
            __typename
            ... on Issue {
              title
              url
              body
              createdAt
              updatedAt
              assignees(first: 25) { nodes { login } }
              labels(first: 50) { nodes { name } }
            }
            ... on PullRequest {
              title
              url
              body
              createdAt
              updatedAt
              assignees(first: 25) { nodes { login } }
              labels(first: 50) { nodes { name } }
            }
            ... on DraftIssue {
              title
              body
              createdAt
              updatedAt
            }
          }
          fieldValues(first: 50) {
            nodes {
              __typename
              ... on ProjectV2ItemFieldSingleSelectValue {
                name
                field { ... on ProjectV2FieldCommon { name } }
              }
              ... on ProjectV2ItemFieldDateValue {
                date
                field { ... on ProjectV2FieldCommon { name } }
              }
              ... on ProjectV2ItemFieldTextValue {
                text
                field { ... on ProjectV2FieldCommon { name } }
              }
            }
          }
        }
        pageInfo { hasNextPage endCursor }
      }
    }
  }
}
"""

USER_PROJECT_ITEMS_QUERY = """
query($owner: String!, $projectNumber: Int!, $after: String) {
  user(login: $owner) {
    projectV2(number: $projectNumber) {
      items(first: 100, after: $after) {
        nodes {
          id
          type
          content {
            __typename
            ... on Issue {
              title
              url
              body
              createdAt
              updatedAt
              assignees(first: 25) { nodes { login } }
              labels(first: 50) { nodes { name } }
            }
            ... on PullRequest {
              title
              url
              body
              createdAt
              updatedAt
              assignees(first: 25) { nodes { login } }
              labels(first: 50) { nodes { name } }
            }
            ... on DraftIssue {
              title
              body
              createdAt
              updatedAt
            }
          }
          fieldValues(first: 50) {
            nodes {
              __typename
              ... on ProjectV2ItemFieldSingleSelectValue {
                name
                field { ... on ProjectV2FieldCommon { name } }
              }
              ... on ProjectV2ItemFieldDateValue {
                date
                field { ... on ProjectV2FieldCommon { name } }
              }
              ... on ProjectV2ItemFieldTextValue {
                text
                field { ... on ProjectV2FieldCommon { name } }
              }
            }
          }
        }
        pageInfo { hasNextPage endCursor }
      }
    }
  }
}
"""


def _get_project(data: dict[str, Any], owner_type: str) -> dict[str, Any] | None:
  if owner_type == "org":
    return (data.get("organization") or {}).get("projectV2")
  return (data.get("user") or {}).get("projectV2")


def _iter_items(data: dict[str, Any], owner_type: str) -> Iterable[dict[str, Any]]:
    project = _get_project(data, owner_type)
    if not project:
        return []
    return project["items"]["nodes"]


def _page_info(data: dict[str, Any], owner_type: str) -> dict[str, Any]:
    project = _get_project(data, owner_type)
    if not project:
        return {"hasNextPage": False, "endCursor": None}
    return project["items"]["pageInfo"]


def fetch_project_items(
    client: GitHubClient,
    owner: str,
    owner_type: str,
    project_number: int,
    status_field_name: str,
    include_drafts: bool,
    include_prs: bool,
) -> list[ProjectItem]:
    items: list[ProjectItem] = []
    cursor = None

    while True:
        query = ORG_PROJECT_ITEMS_QUERY if owner_type == "org" else USER_PROJECT_ITEMS_QUERY
        data = client.graphql(
          query,
          {"owner": owner, "projectNumber": project_number, "after": cursor},
        )
        if cursor is None and _get_project(data, owner_type) is None:
            raise GitHubError(
                "Project not found. Check owner, owner type, and project number."
            )

        for node in _iter_items(data, owner_type):
          raw_content = node.get("content")
          restricted = not raw_content
          content = raw_content or {}
          typename = content.get("__typename") or ""

          if typename == "DraftIssue" and not include_drafts:
            continue
          if typename == "PullRequest" and not include_prs:
            continue

          assignees = []
          labels = []
          if typename in {"Issue", "PullRequest"}:
            assignees = [n["login"] for n in (content.get("assignees") or {}).get("nodes", [])]
            labels = [n["name"] for n in (content.get("labels") or {}).get("nodes", [])]

          fields = node.get("fieldValues", {}).get("nodes", [])
          status = None
          date_fields: dict[str, str] = {}
          text_fields: dict[str, str] = {}

          for field in fields:
            field_name = (field.get("field") or {}).get("name")
            if not field_name:
              continue
            if field.get("__typename") == "ProjectV2ItemFieldSingleSelectValue":
              if field_name == status_field_name:
                status = field.get("name")
              elif field.get("name"):
                text_fields[field_name] = field["name"]
            elif field.get("__typename") == "ProjectV2ItemFieldDateValue":
              if field.get("date"):
                date_fields[field_name] = field["date"]
            elif field.get("__typename") == "ProjectV2ItemFieldTextValue":
              if field.get("text"):
                text_fields[field_name] = field["text"]

          title = content.get("title") or ("(restricted item)" if restricted else "(no title)")

          items.append(
            ProjectItem(
              item_id=node.get("id") or "",
              content_type=typename,
                title=title,
                url=content.get("url"),
                body=content.get("body"),
                created_at=content.get("createdAt"),
                updated_at=content.get("updatedAt"),
                assignees=assignees,
                labels=labels,
                status=status,
                date_fields=date_fields,
                    text_fields=text_fields,
                )
            )

        page_info = _page_info(data, owner_type)
        if not page_info.get("hasNextPage"):
            break
        cursor = page_info.get("endCursor")

    return items


def serialize_items(items: Iterable[ProjectItem]) -> list[dict[str, Any]]:
    return [json.loads(json.dumps(item.__dict__)) for item in items]
