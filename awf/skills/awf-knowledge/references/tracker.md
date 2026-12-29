# Tracker Plugin

The standalone `tracker` plugin provides backend-neutral issue operations. It delegates through the AWF host to an installed, enabled adapter, such as `tracker-jira` or `tracker-linear`.

For provider setup and behavior, read [Jira adapter](tracker-jira.md) or [Linear adapter](tracker-linear.md). Adapters are independent plugins: install and configure the adapter you select, in addition to `tracker`.

## Install locally

From an AWF CLI checkout, build the plugin and copy its manifest into the project plugin directory. Install the adapter separately.

```bash
mkdir -p .awf/plugins/tracker
go build -o .awf/plugins/tracker/awf-plugin-tracker ./plugins/tracker
cp plugins/tracker/plugin.yaml .awf/plugins/tracker/plugin.yaml
awf plugin enable tracker
```

Use the short backend name in workflow inputs. For example, `backend: jira` selects the `tracker-jira` adapter. The Tracker manifest allow-lists the exact operations it may delegate to the Jira and Linear adapters; changing the backend selects a target but does not expand that allow-list.

## Configure the default backend

Set `config.backend` for `tracker` in `<storage>/plugins/plugins.json`. With `--storage /path/to/awf-state`, use `/path/to/awf-state/plugins/plugins.json`. For `awf serve`, use `$XDG_DATA_HOME/awf/plugins/plugins.json` (normally `~/.local/share/awf/plugins/plugins.json`). Merge this entry into an existing file.

```json
{
  "tracker": {
    "enabled": true,
    "config": {
      "backend": "jira"
    }
  }
}
```

An operation's `inputs.backend` overrides this default. The adapter must still be installed and enabled.

The Jira adapter also exposes `tracker-jira.jql_search` and `tracker-jira.link_issues`; the Linear adapter exposes `tracker-linear.create_project` and `tracker-linear.move_to_project`. These provider-specific operations require their adapter runtime directly.

## Operations

Every operation accepts an optional `backend` override. Operations targeting an existing issue require at least one non-empty identifier: `id` is the provider identifier and `key` is the human-readable issue key. Supply both when available.

| Operation | Required inputs | Optional inputs | Outputs |
|---|---|---|---|
| `tracker.create_issue` | `title` | `project`, `team`, `type`, `description`, `priority`, `assignee`, `labels` | `id`, `key`, `url` |
| `tracker.update_issue` | `id` or `key` | `title`, `description`, `priority`, `assignee`, `state`, `labels` | `id`, `key` |
| `tracker.transition` | `id` or `key`, `transition` | — | `id`, `key`, `status` |
| `tracker.add_comment` | `id` or `key`, `body` | — | `comment_id` |
| `tracker.get_issue` | `id` or `key` | — | `id`, `key`, `title`, `status`, `description`, `assignee`, `url` |
| `tracker.search` | `query` | `project`, `team`, `state`, `max_results` | `issues`, `total` |

`labels` is an array and `max_results` is an integer; the other listed inputs are strings. Use `query` and `transition` values supported by the selected adapter.

`tracker.get_issue` and every item in `tracker.search`'s `issues` array must contain `id`, `key`, `title`, `status`, `description`, `assignee`, and `url` as strings. Use an empty string for a missing description or assignee; omitted fields and `null` values are invalid. The plugin normalizes adapter results and reports unavailable adapters without exposing private error details.

## Workflow example

```yaml
name: create-tracker-issue
version: "1.0.0"
states:
  initial: create
  create:
    type: operation
    operation: tracker.create_issue
    inputs:
      backend: jira
      project: PLATFORM
      title: "Investigate missing export"
      description: "The export completed without creating a file."
    on_success: done
  done:
    type: terminal
    status: success
```

## Validation

Run `awf validate <workflow>` with Tracker installed and enabled so AWF can load its operation schemas. `--skip-plugins` does not load external schemas and reports `tracker.*` operations as unknown. Validation checks the workflow and canonical inputs without executing the adapter operation.
