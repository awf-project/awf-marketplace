# Notifier Reference

Use the standalone `notifier` router when a workflow should target an installed messaging adapter without coupling its YAML to that adapter. Its manifest runtime ID is `notifier`, so workflows use `notifier.*`; install the router and the selected adapter separately. The legacy `notify.send` provider remains supported separately.

## Operations

| Operation | Required inputs | Outputs |
|-----------|-----------------|---------|
| `notifier.send` | `channel` unless configured, `text` | `message_id`, `channel` |
| `notifier.update` | `channel` unless configured, `message_id`, `text` | `message_id` |
| `notifier.react` | `channel` unless configured, `message_id`, `emoji` | `ok` |
| `notifier.upload` | `channel` unless configured, `filename`, `content` | `file_id`, `permalink` |

`upload` is valid only when the selected adapter exposes it. All operations accept `backend` and `channel` overrides. `send` also accepts `thread_id`; `send` and `update` accept `rich`; `upload` accepts `title`.

| Input | Type | Behavior |
|-------|------|----------|
| `backend` | string | Adapter runtime ID; defaults to the router's plugin-state config |
| `channel` | string | Destination; defaults to the router's plugin-state config |
| `rich` | object | Forward unchanged to the adapter |
| `thread_id` | string | Existing conversation thread for `send` |
| `title` | string | Optional upload title |

The router returns typed `Response` fields for workflow consumers. Successful adapter data is preserved, except portable Slack uploads expose only `file_id` and `permalink`. Backend IDs must be non-empty, undotted, and different from `notifier`. Channels must be non-blank after defaults are applied. Runtime expressions are accepted when their values are unavailable during validation.

## Configuration

Install and enable the router and adapter, then configure router defaults in the plugin state file. With default storage, edit `${XDG_DATA_HOME:-$HOME/.local/share}/awf/plugins/plugins.json`; with `--storage`, edit `<storage>/plugins/plugins.json`.

```json
{
  "notifier": {
    "enabled": true,
    "config": {
      "backend": "notifier-slack",
      "default_channel": "C01234567"
    }
  }
}
```

Build and install the router and adapter from the same source checkout, or install equivalent published distributions. For a source checkout:

```bash
router_dir="${AWF_PLUGINS_PATH:-$PWD/.awf/plugins}/notifier"
slack_dir="${AWF_PLUGINS_PATH:-$PWD/.awf/plugins}/notifier-slack"
mkdir -p "$router_dir" "$slack_dir"
go build -o "$router_dir/awf-plugin-notifier" ./plugins/notifier
cp plugins/notifier/plugin.yaml "$router_dir/plugin.yaml"
go build -o "$slack_dir/awf-plugin-notifier-slack" ./plugins/notifier-slack/cmd
cp plugins/notifier-slack/plugin.yaml "$slack_dir/plugin.yaml"
awf plugin enable notifier
awf plugin enable notifier-slack
```

Authorize every delegated operation in the installed router manifest. Use exact qualified names; delegation is not wildcarded:

```yaml
delegation:
  allow:
    - notifier-slack.send
    - notifier-slack.update
    - notifier-slack.react
    - notifier-slack.upload
```

An operation-level `backend` or `channel` overrides the router default. `rich` is passed to the adapter unchanged; adapter-specific translation belongs in the adapter. Build AWF, the router, and adapters from the same source revision when building from source.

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
    backend: notifier-discord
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

Use the adapter runtime ID as the backend name and expose short operation names. If an adapter or operation is unavailable, AWF reports the requested qualified operation and discovered backend IDs. Adapter errors and caller cancellation propagate to the workflow.

## Slack adapter

Install `notifier-slack` separately. Configure a Slack bot token and optionally a default channel:

```json
{
  "notifier-slack": {
    "enabled": true,
    "config": {
      "token": "REPLACE_WITH_BOT_OAUTH_TOKEN",
      "default_channel": "C01234567"
    }
  }
}
```

Portable operations use `notifier-slack.send`, `update`, `react`, and `upload`. Use Slack-specific operations directly when the workflow needs thread reads or native upload metadata:

```yaml
read_thread:
  type: operation
  operation: notifier-slack.thread_replies
  inputs:
    channel: "C01234567"
    thread_id: "1712345678.000100"

native_upload:
  type: operation
  operation: notifier-slack.upload
  inputs:
    channel: "C01234567"
    filename: report.txt
    content: "{{.states.summary.Output}}"
    title: "Build report"
```

`thread_replies` follows Slack cursors, requests up to 200 messages per page, and rejects incomplete results when pagination cannot continue. It returns `replies` without the parent; each reply includes `message_id`, `thread_id`, `text`, and `user`. Direct uploads can return Slack `name` and `title`; portable uploads retain only `file_id` and `permalink`.

## Discord adapter

Install `notifier-discord` separately. Configure a bot token for bot operations, a webhook URL for webhook-only delivery, or both:

```json
{
  "notifier-discord": {
    "enabled": true,
    "config": {
      "bot_token": "REPLACE_WITH_BOT_TOKEN",
      "webhook_url": "https://discord.com/api/webhooks/REPLACE"
    }
  }
}
```

Use `notifier-discord.webhook` for webhook delivery and `thread_create` for bot-created threads:

```yaml
webhook_notice:
  type: operation
  operation: notifier-discord.webhook
  inputs:
    text: "Build completed"

create_thread:
  type: operation
  operation: notifier-discord.thread_create
  inputs:
    channel: "123456789012345678"
    message_id: "123456789012345679"
    name: "Build investigation"
```

Quote Discord snowflake IDs as strings. `webhook` returns `message_id`; `thread_create` returns `thread_id`. Discord attachment uploads put `title` in the multipart attachment metadata.

## Retry and cancellation behavior

Slack and Discord retry rate-limited requests up to two times after the initial attempt. They honor provider delays, use bounded fallback delays when hints are missing or invalid, and stop waiting when the workflow context is canceled. Slack stops an upload before finalization when `ratelimited` carries an unrepresentable delay. Check the target before repeating a failed Slack upload because the file may already have been published.

## Compatibility

Keep existing `notify.send` workflows when they use the legacy desktop, ntfy, Slack webhook, or generic webhook provider. Its settings remain under `plugins.notify`; they do not configure the `notifier` facade.

The plugin is available to `run`, single-step execution, `resume`, `validate`, HTTP, ACP, and TUI when it is enabled. `validate --skip-plugins` reports `notifier.*` operations as unknown because AWF no longer includes a fallback schema or built-in registration. ACP returns a generic error for notifier failures, and the TUI hides notifier inputs while retaining input display for other operations.
