# Linear Tracker Adapter

Use `tracker-linear` with the standalone [Tracker plugin](tracker.md). Install and enable both plugins in the same AWF storage. Build from the CLI repository root:

```sh
mkdir -p .awf/plugins/tracker-linear
go build -o .awf/plugins/tracker-linear/awf-plugin-tracker-linear ./plugins/tracker-linear
cp plugins/tracker-linear/plugin.yaml .awf/plugins/tracker-linear/
awf plugin enable tracker-linear
```

Configure the adapter in `<storage>/plugins/plugins.json`. Keep credentials out of workflows and source control.

```json
{
  "tracker-linear": {
    "enabled": true,
    "config": {
      "api_key": "replace-with-linear-personal-api-key",
      "default_team": "ENG"
    }
  }
}
```

- `api_key` is a Linear personal API key. The adapter uses Linear GraphQL.
- `default_team` is optional. An explicit `team` takes precedence; issue and project creation require a team from either source.

Descriptions remain Markdown. Search follows GraphQL cursors until `max_results` or the last page; each request page contains at most 250 results.

## Common operations

Set `backend: linear` on `tracker.create_issue`, `tracker.get_issue`, `tracker.update_issue`, `tracker.transition`, `tracker.add_comment`, or `tracker.search`. Identify an existing issue with `id` or a key such as `ENG-123`. Common search accepts a text `query`, optional `project`, `team`, and `state`, and positive `max_results` (default 50); `total` counts returned issues.

- Priorities map as `low` → 4, `medium` → 3, `high` → 2, and `urgent` → 1.
- `team` is a team key; `assignee` is a user UUID; `labels` contains label UUIDs; `project` is a project UUID when creating an issue.
- Linear does not accept an issue `type`.
- A `state` update resolves the state name within the issue's team.

## Provider-specific operations

Use these as individual workflow states. `tracker-linear.create_project` returns `id` and `name`. `tracker-linear.move_to_project` requires an issue `id` or `key` plus a project UUID and returns the issue `id` and `key`.

```yaml
create_project:
  type: operation
  operation: tracker-linear.create_project
  inputs:
    name: Export reliability
    team: ENG
  on_success: move_issue

move_issue:
  type: operation
  operation: tracker-linear.move_to_project
  inputs:
    key: ENG-123
    project_id: "replace-with-project-id"
  on_success: done

done:
  type: terminal
  status: success
```

`create_project` requires `name` and a team from `team` or `default_team`. `move_to_project` requires `project_id` and `id` or `key`.
