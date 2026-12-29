# Jira Tracker Adapter

Use `tracker-jira` with the standalone [Tracker plugin](tracker.md). Install and enable both plugins in the same AWF storage. Build from the CLI repository root:

```sh
mkdir -p .awf/plugins/tracker-jira
go build -o .awf/plugins/tracker-jira/awf-plugin-tracker-jira ./plugins/tracker-jira
cp plugins/tracker-jira/plugin.yaml .awf/plugins/tracker-jira/
awf plugin enable tracker-jira
```

Configure the adapter in `<storage>/plugins/plugins.json`. Keep credentials out of workflows and source control.

```json
{
  "tracker-jira": {
    "enabled": true,
    "config": {
      "base_url": "https://example.atlassian.net",
      "email": "bot@example.com",
      "api_token": "replace-with-token",
      "default_project": "ENG"
    }
  }
}
```

- `base_url` is the Jira instance URL. Use HTTPS for credentials; HTTP is accepted only for numeric loopback addresses.
- Basic authentication uses `email` and `api_token`.
- For a Server/Data Center native PAT, set `auth_mode: bearer` and put the raw PAT in `api_token`; `email` is only required for Basic authentication.
- `default_project` is optional. `tracker.create_issue` requires either `project` or this default.

The adapter discovers the Jira deployment before selecting the appropriate Cloud or Server/Data Center REST behavior. It converts plain descriptions to Atlassian Document Format on Cloud and returns descriptions as plain text. Search paginates JQL results until `max_results` is reached.

## Common operations

Set `backend: jira` on `tracker.create_issue`, `tracker.get_issue`, `tracker.update_issue`, `tracker.transition`, `tracker.add_comment`, or `tracker.search`. Identify an existing issue with `id` or a key such as `ENG-123`. Common search accepts a text `query`, optional `project` and `state`, and positive `max_results` (default 50); `team` is not supported. `total` counts returned issues.

- Priorities map as `low` → Low, `medium` → Medium, `high` → High, and `urgent` → Highest.
- `assignee` is a Jira account ID on Cloud and a username on Server/Data Center.
- The default issue type is `Task`.
- A `state` update first matches a target status, then a transition name. `tracker.transition` prefers the supplied transition name.
- If an update combines a state change with field edits, the adapter checks the transition screen before writing. If Jira omits any requested field or reports no screen, reject the whole operation before any write. Tracker exposes a generic adapter failure; it does not split the update into separate writes.

## Provider-specific operations

Use these as individual workflow states. `tracker-jira.jql_search` forwards native JQL and returns `issues` and `total`. `tracker-jira.link_issues` creates a relationship and returns boolean `linked`.

```yaml
find:
  type: operation
  operation: tracker-jira.jql_search
  inputs:
    jql: 'project = ENG AND status = "Open"'
    max_results: 10
  on_success: link

link:
  type: operation
  operation: tracker-jira.link_issues
  inputs:
    inward_key: ENG-123
    outward_key: ENG-124
    link_type: Blocks
  on_success: done

done:
  type: terminal
  status: success
```

`jql` is required. `link_issues` requires `inward_key`, `outward_key`, and `link_type`.
