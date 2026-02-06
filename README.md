# Octomint

Generate item notes from a GitHub Project (Projects v2) board and save them to a local Markdown file.

> This is currently under active development. Expect bugs. 🐞🐛

## Features
- Private board support via GitHub token
- Filter by status, assignee, labels, date range
- Supports issues, pull requests, and draft issues
- Group output by status/assignee/label
- Markdown output with bullet lists

## Quick start

1) Create a GitHub token with access to your private project and issues.

2) Install dependencies with uv or refer to `Makefile`:

```
uv venv
uv pip install -r requirements.txt
uv pip install -e .
```

3) Run from the repo root:

```
python -m octomint fetch \
  --owner johndoe \
  --owner-type user \
  --project 12 \
  --status "In Progress" \
  --date-from 2026-02-01 \
  --date-to 2026-02-29 \
  --date-source updated \
  --output agenda.md
```

You can also set GITHUB_TOKEN or OCTOMINT_TOKEN in your environment instead of passing --token. For example: export GITHUB_TOKEN=YOUR_TOKEN

## Config file

Create a .octomint.toml in your project root or ~/.config/octomint/config.toml.

```
[default]
owner = "johndoe"
owner_type = "user"
project = 12
status_field = "Status"
group_by = "status"
include_body = true

[profiles.abc]
owner = "org_name"
owner_type = "org"
project = 34
statuses = ["To Do", "In Progress"]
labels = ["bug", "good first issue"]
assignees = ["alice", "bob"]
include_body = true
inherit_default = false
```

Use it with:

`python -m octomint fetch --profile abc --output agenda.md`

## Common options

- `--status` (repeatable): filter by project status field values
- `--assignee` (repeatable): filter by assignee login
- `--label` / `--exclude-label` (repeatable; matches issue labels and project field values)
- `--date-from` / `--date-to`: ISO dates (YYYY-MM-DD) or full ISO datetimes
- `--date-source`: `created`, `updated`, or `field`
- `--date-field`: project field name used when `--date-source field`
- `--group-by`: `status`, `assignee`, `label`, or `none`
- `--no-body`: exclude the issue/PR/draft description
- `--config`: path to a config file
- `--profile`: config profile name
- `--body-max-chars`: limit long descriptions
- `--include-drafts`: include draft items
- `--include-prs`: include pull requests
- `--json-output`: also write raw JSON data for reuse

## Notes
- Works with GitHub Projects v2 (the current GitHub Projects).
- Requires access to the project and issues/PRs.
- GraphQL pagination is handled automatically.

