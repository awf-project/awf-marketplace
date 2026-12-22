# Notifier Reference

Use the standalone `notifier` plugin when a workflow should target an installed messaging adapter without coupling its YAML to that adapter. Its manifest runtime ID remains `notifier`, so workflows always use `notifier.*` even when the distribution is installed as `awf-plugin-notifier`. Install and enable the plugin before validation or execution. The legacy `notify.send` provider remains supported separately.

## Operations

| Operation | Required inputs | Outputs |
|-----------|-----------------|---------|
| `notifier.send` | `channel` unless configured, `text` | `message_id`, `channel` |
| `notifier.update` | `channel` unless configured, `message_id`, `text` | `message_id` |
| `notifier.react` | `channel` unless configured, `message_id`, `emoji` | `ok` |
| `notifier.upload` | `channel` unless configured, `filename`, `content` | `file_id`, optional `permalink` |

`upload` is valid only when the selected adapter exposes it. All operations accept `backend` and `channel` overrides. `send` also accepts `thread_id`; `send` and `update` accept `rich`; `upload` accepts `title`.

| Input | Type | Behavior |
|-------|------|----------|
| `backend` | string | Adapter runtime ID; defaults to `plugins.notifier.backend` |
| `channel` | string | Destination; defaults to `plugins.notifier.default_channel` |
| `rich` | object | Forward unchanged to the adapter |
| `thread_id` | string | Existing conversation thread for `send` |
| `title` | string | Optional upload title |

The facade validates inputs before delegation. Backend IDs must be non-empty, undotted, and different from `notifier`. Channels must be non-blank after defaults are applied. Runtime expressions are accepted when their values are unavailable during validation.

## Configuration

Install and enable the Notifier plugin, then configure its defaults under the plugin key in `.awf/config.yaml`:

```yaml
plugins:
  notifier:
    backend: slack
    default_channel: "#builds"
```

```bash
awf plugin install awf-project/awf-plugin-notifier
awf plugin enable notifier
```

An operation-level `backend` or `channel` overrides the plugin default. The Notifier plugin delegates `notifier.send` with `backend: slack` to `slack.send`, so the adapter must be installed, enabled, and expose that operation. `rich` is passed to the adapter unchanged; adapter-specific translation belongs in the adapter.

When building AWF and Notifier from source, build both from the same source revision. A mismatched host and plugin revision can produce incompatible contracts even when the manifest runtime ID is unchanged.

## Workflow examples

Send a rich message:

```yaml
notify_review:
  type: operation
  operation: notifier.send
  inputs:
    text: "Review complete for {{.inputs.pr_url}}"
    rich:
      color: "#2da44e"
      fields:
        - name: status
          value: complete
    thread_id: "{{.inputs.thread_id}}"
  on_success: done
```

Update, react, and upload with per-operation backend and channel overrides:

```yaml
update_review:
  type: operation
  operation: notifier.update
  inputs:
    backend: discord
    channel: reviews
    message_id: "{{.states.notify_review.Response.message_id}}"
    text: "Review updated"

react_review:
  type: operation
  operation: notifier.react
  inputs:
    channel: reviews
    message_id: "{{.states.notify_review.Response.message_id}}"
    emoji: white_check_mark

upload_report:
  type: operation
  operation: notifier.upload
  inputs:
    channel: reviews
    filename: report.txt
    content: "{{.states.summary.Output}}"
    title: "Review report"
```

## Adapter requirements

Use the adapter runtime ID as the backend name and expose short operation names. A `slack` adapter should provide `slack.send`, `slack.update`, and `slack.react`; `slack.upload` is optional. The Notifier plugin must have an explicit delegation permission for each adapter operation it may invoke; delegation is not wildcarded. If an adapter or operation is unavailable, AWF reports the requested qualified operation and discovered backend IDs. Adapter errors and caller cancellation propagate to the workflow.

## Compatibility

Keep existing `notify.send` workflows when they use the legacy desktop, ntfy, Slack webhook, or generic webhook provider. Its settings remain under `plugins.notify`; they do not configure the `notifier` facade.

The plugin is available to `run`, single-step execution, `resume`, `validate`, HTTP, ACP, and TUI when it is enabled. `validate --skip-plugins` reports `notifier.*` operations as unknown because AWF no longer includes a fallback schema or built-in registration. ACP returns a generic error for notifier failures, and the TUI hides notifier inputs while retaining input display for other operations.
