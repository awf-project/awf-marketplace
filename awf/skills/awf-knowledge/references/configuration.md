# Project Configuration

## Overview

`.awf/config.yaml` pre-populates workflow inputs, reducing command-line arguments.

## Agent Aliases

Map a user-selected alias to a built-in agent provider and default options. Put aliases in any of these files:

```yaml
agents:
  reviewer:
    provider: claude
    options:
      model: opus
  drafter:
    provider: mistral_vibe
  pi_reviewer:
    provider: pi
    options:
      model: claude-sonnet-4-5
```

AWF checks alias sources in this order; the first definition for an alias wins:

1. User config: `config.yaml` in `$AWF_CONFIG_HOME`, or `$XDG_CONFIG_HOME/awf` when `AWF_CONFIG_HOME` is unset.
2. `.awf/config.local.yaml` in the project. Read only its `agents` key; keep this file out of version control for personal aliases.
3. `.awf/config.yaml` in the project.
4. A built-in provider name.

Use the alias in an agent step:

```yaml
states:
  review:
    type: agent
    provider: reviewer
    prompt: "Review {{.inputs.path}}"
    options:
      allowed_tools: "Read,Grep"
    on_success: done
```

AWF resolves the alias before execution and merges alias `options` under the step's `options`. Step options win on conflicts. An alias must name a built-in provider; aliases cannot point to other aliases. Defining an alias with the same name as a built-in provider silently overrides that provider for the applicable user/project. The resolved provider name and merged options are used by execution, tool proxying, and logs.

Aliases are loaded by `awf run`, including `run --step`, and `awf resume`. `awf serve` and `awf acp-serve` do not load aliases. A malformed user or local alias file fails the command with a configuration error.

## Format

```yaml
inputs:
  project: "my-project-id"
  env: "staging"
  max_tokens: 4000
  debug: false
```

## Project reference

Set an optional opaque reference at the top level of `.awf/config.yaml`:

```yaml
project_reference: "customer-acme-prod"
```

AWF copies the value into new execution state and propagates it through `awf run`, `awf resume`, nested workflows, isolated operations, interactive runs, `awf serve`, `awf acp-serve`, and `awf tui`. It is emitted only when configured, unchanged and without interpretation, in audit records, workflow/plugin event metadata, and OpenTelemetry spans. Resumes retain the reference persisted by the originating execution; changing or removing the config does not relabel that execution. The reference is attribution metadata only: it does not change workflow behavior, input handling, authorization, or plugin access.

Treat the value as opaque telemetry data. Do not put secrets or other sensitive values in it. Empty, whitespace, Unicode, and path-like strings are accepted as configured values; omit the key to keep the field absent. Malformed project configuration can still make an entry point fail according to that entry point's configuration handling.

## Supported Types

| Type | Example |
|------|---------|
| String | `name: "value"` |
| Integer | `count: 42` |
| Float | `ratio: 3.14` |
| Boolean | `enabled: true` |

## Telemetry Configuration

Configure OpenTelemetry distributed tracing under the `telemetry:` key:

```yaml
# .awf/config.yaml
telemetry:
  exporter: "localhost:4317"   # OTLP gRPC endpoint
  service_name: "my-service"   # defaults to awf
  profile: "minimal"           # optional privacy-preserving export projection
```

| Key | Type | Description |
|-----|------|-------------|
| `exporter` | string | OTLP gRPC endpoint (`host:port`, `http://...`, or `https://...`). If absent, AWF checks standard OTEL endpoint variables. |
| `service_name` | string | Service name reported in traces. Defaults to `awf` when no flag, config, or environment value is set. |
| `profile` | string | Telemetry export profile. Empty uses the default profile; `minimal` allowlists reviewed privacy-safe spans and attributes. |

Per-run overrides are available via `--otel-exporter`, `--otel-service-name`, and `--otel-profile` on `awf run` and `awf resume`. Explicit CLI flags take precedence over config values. Accepted profile values are empty and `minimal`; any other value is a user input error. If endpoint or service name flags and config values are unset, AWF uses `OTEL_EXPORTER_OTLP_TRACES_ENDPOINT`, then `OTEL_EXPORTER_OTLP_ENDPOINT`, for the endpoint and `OTEL_SERVICE_NAME` for the service name. The endpoint and service-name fallback also applies to `awf serve` and `awf tui`.

An explicit `http://` or `https://` endpoint keeps its transport even when exporter environment variables specify a different scheme. AWF removes only a trailing root slash and preserves paths and queries. See [Endpoint resolution and transport](tracing.md#endpoint-resolution-and-transport).

**Details**: [Distributed Tracing Reference](tracing.md)

## Plugin Configuration

Configure built-in and external plugins under the `plugins:` key:

### Legacy Notification Plugin

```yaml
plugins:
  notify:
    ntfy_url: "https://ntfy.sh"
    slack_webhook_url: "https://hooks.slack.com/services/..."
    default_backend: "desktop"
```

| Key | Description |
|-----|-------------|
| `ntfy_url` | Base URL for ntfy server (required for `ntfy` backend) |
| `slack_webhook_url` | Slack incoming webhook URL (required for `slack` backend) |
| `default_backend` | Backend used when `backend` input is omitted from `notify.send` |

When both a config `default_backend` and an explicit `backend` input are set, the explicit input takes precedence.

### Notifier Plugin

Configure defaults for the standalone `notifier.*` router in the plugin state file. These settings are separate from the legacy `plugins.notify` provider. With default storage, use `${XDG_DATA_HOME:-$HOME/.local/share}/awf/plugins/plugins.json`; with `--storage`, use `<storage>/plugins/plugins.json`:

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

| Key | Description |
|-----|-------------|
| `backend` | Adapter runtime ID used when an operation omits `backend` |
| `default_channel` | Channel used when an operation omits `channel` |

The router reads these defaults during initialization. Per-operation `backend` and `channel` inputs override them. Install and enable the router and selected adapter before `awf validate` or execution. Authorize each delegated adapter operation in the router manifest. See [Notifier Reference](notifier.md) for operation schemas, adapter setup, and delegation.

### Tracker Plugin

Configure the standalone `tracker` plugin in the persisted plugin settings file. The default backend applies when a Tracker operation omits `inputs.backend`; an operation-level value takes precedence.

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

Use `<storage>/plugins/plugins.json`, or `/path/to/awf-state/plugins/plugins.json` when AWF runs with `--storage /path/to/awf-state`. For `awf serve`, use the XDG data directory's `awf/plugins/plugins.json`. Install and enable the selected adapter separately. See [Tracker Reference](tracker.md).

## Priority Order

```
Config File < CLI Flags
```

CLI `--input` flags override config values across all execution modes.

### Input Pre-population (v0.6.18)

Configuration values now pre-populate inputs in `--interactive` and `--dry-run` modes:

- **Normal mode**: Config values applied, missing inputs cause errors
- **Interactive mode**: Config values pre-fill prompts, only missing inputs are prompted
- **Dry-run mode**: Config values shown in execution plan preview

## Examples

### Standard Execution

```yaml
# .awf/config.yaml
inputs:
  env: "staging"
  project: "my-app"
```

```bash
awf run deploy --input env=production
# env=production (CLI wins), project=my-app (from config)
```

### Interactive Mode with Config

```bash
# With config file above
awf run deploy --interactive

# Only prompts for missing inputs:
# version (string, required):
# > 1.2.3

# Uses: env=staging (from config), project=my-app (from config), version=1.2.3 (prompted)
```

### Dry-run Mode with Config

```bash
# With config file above
awf run deploy --dry-run --input version=1.2.3

# Preview shows:
# Inputs: env=staging (config), project=my-app (config), version=1.2.3 (flag)
```

## Commands

```bash
awf init              # Create config file
awf config show       # Display config
awf config show -f json  # JSON output
```

## Environment Variables (v0.5.28)

AWF supports environment variables for configuration:

| Variable | Description |
|----------|-------------|
| `AWF_PROMPT_PATH` | Custom path for prompt file resolution |
| `AWF_AUDIT_LOG` | Audit trail file path, or `off` to disable (v0.6.7) |
| `AWF_PLUGINS_PATH` | One plugin search/install directory; overrides local and global plugin paths |
| `AWF_SKILLS_PATH` | Single directory searched first for named skill resolution (overrides all discovery directories) |
| `AWF_ROLES_PATH` | Single directory for named role resolution; replaces the entire discovery chain when set |

### Prompt Path Resolution

When resolving prompt files (e.g., `prompt_file: "@prompts/review.md"`), AWF searches in this order:

1. **Environment variable** - `$AWF_PROMPT_PATH` (if set)
2. **Local directory** - `.awf/prompts/` in current project
3. **Global directory** - `$XDG_CONFIG_HOME/awf/prompts/` (typically `~/.config/awf/prompts/`)

```bash
# Set custom prompt path
export AWF_PROMPT_PATH="/path/to/shared/prompts"
awf run review  # Uses prompts from $AWF_PROMPT_PATH first
```

## Output Configuration (v0.5.29)

Control step output size and streaming behavior:

```yaml
# In workflow definition
states:
  process_large_file:
    type: step
    command: ./generate-report.sh
    output:
      max_size: 1048576  # 1MB limit
      stream_to_file: true  # Stream large outputs to temp file
    on_success: done
```

### Output Options

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `max_size` | int | unlimited | Maximum output bytes before truncation |
| `stream_to_file` | bool | false | Stream large outputs to temp file instead of memory |

### Behavior

- **Truncation**: When `max_size` is set, outputs exceeding the limit are truncated with a warning
- **Streaming**: When `stream_to_file: true`, large outputs stream to `$XDG_STATE_HOME/awf/outputs/` instead of being held in memory
- **Backward compatible**: Default (unlimited, no streaming) preserves existing behavior

## Loop Memory Management (v0.5.29)

Control memory usage in long-running loops:

```yaml
states:
  process_items:
    type: for_each
    items: "{{.inputs.large_list}}"
    memory:
      max_results: 100  # Keep only last 100 iteration results
    body:
      - process_item
    on_complete: done
```

### Memory Options

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `max_results` | int | unlimited | Rolling window size for iteration results |

### Behavior

- **Rolling window**: When `max_results` is set, only the most recent N iteration results are kept in memory
- **Early results pruned**: Oldest results are automatically pruned as new iterations complete
- **Access pattern**: Use `{{.loop.Index}}` to track current position; accessing pruned results returns empty values
- **Backward compatible**: Default (unlimited) preserves existing behavior for loops with reasonable iteration counts

## Memory Monitoring

AWF monitors heap allocation and logs warnings when memory thresholds are exceeded. This is particularly useful for:

- Long-running loops with many iterations
- Steps producing large outputs
- Parallel execution with many concurrent branches

No configuration required - monitoring is automatic. Warnings appear in verbose mode (`--verbose`).

## Audit Trail (v0.6.7)

AWF automatically records paired `workflow.started` / `workflow.completed` JSONL entries per execution.

```bash
# Default location
~/.local/share/awf/audit.jsonl

# Custom path
export AWF_AUDIT_LOG=/var/log/awf/audit.jsonl

# Disable
export AWF_AUDIT_LOG=off
```

Secret inputs (keys matching `SECRET_*`, `API_KEY*`, `PASSWORD*`, `TOKEN*`) are masked to `***` before being written.

**Details**: [Audit Trail Reference](audit-trail.md)

## Best Practices

1. **No secrets** - Use environment variables instead
2. **Version control** - Commit `.awf/config.yaml` for team sharing
3. **Comments** - Document settings with YAML comments
4. **Loop memory** - Set `max_results` for loops with 1000+ iterations
5. **Large outputs** - Use `stream_to_file: true` for steps producing MB+ outputs
6. **Tracing** - Set `telemetry.exporter` in config for persistent trace collection, or use standard OTEL environment variables; use `--otel-exporter` for one-off debugging sessions
