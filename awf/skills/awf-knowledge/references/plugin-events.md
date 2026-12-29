# Plugin Events

AWF provides an inter-plugin event system that lets plugins react to workflow lifecycle events without polling. The `EventBus` delivers `DomainEvent` objects to subscribed plugins over gRPC — plugins declare which patterns they subscribe to and may optionally emit custom events that other plugins can receive.

## Overview

The `EventBus` runs in-process inside the AWF host. It:
- Matches event types against dot-segment glob patterns
- Delivers events to each subscribed plugin via a per-plugin buffered channel (256 events)
- Detects event loops via propagation depth tracking (stops delivery at depth 3)

Plugins that do not declare the `events` capability receive no events and require no code changes — `BasePlugin` provides a no-op `HandleEvent` default.

The host loads event-capable plugins for `awf run`, `awf resume`, and executions started through `awf serve`. Subscribers therefore receive the same workflow and step lifecycle sequence for CLI and HTTP executions, including failures and resumed attempts. Concurrent HTTP executions keep their event delivery scoped to the originating run; do not merge events by process or plugin alone—correlate them with `workflow_id` and the attempt metadata. `awf validate` starts plugins for validation and validator RPCs, but does not execute workflow steps or emit execution lifecycle events.

Configured subscribers are observers: a publisher or subscriber delivery error is logged and does not replace the workflow's result or HTTP response. A disabled subscriber receives no events. Keep `HandleEvent` fast and make consumers idempotent; delivery remains asynchronous and subject to the buffering and shutdown limits below.

## Delivery and Shutdown Semantics

Treat event delivery as asynchronous and best-effort, not as a transaction boundary for the workflow:

- Each subscriber has a 256-event buffer. If it fills, AWF drops the newest event and logs a warning. A slow `HandleEvent` can therefore lose events before shutdown.
- Delivery preserves the values from the publish context but ignores its cancellation. Events already published continue delivery after the workflow run ends or its context is canceled.
- Each gRPC delivery has its own 5-second handler timeout. A delivery error is logged with the plugin name, event type, and error; it does not fail the workflow.
- Unsubscribing first drains events still queued for the plugin. The drain waits at most 5 seconds. If the bound expires, AWF logs `events discarded at unsubscribe` with the number of remaining events.
- A plugin backlog can extend `awf run` or `awf resume` shutdown by up to the flush bound. Cancellation (including Ctrl-C) does not cancel already queued deliveries, subject to the per-event timeout and flush bound.

Do not promise that a subscriber receives every event. Account for buffer overflow, delivery errors, handler timeouts, and the unsubscribe flush limit. The current event protocol has no `event.dropped` notification for plugins.

Keep the manifest declaration shown in [Manifest Declaration](#manifest-declaration); delivery semantics do not require a new capability or setting.

Use the host logs to diagnose delivery failures; plugin code should make `HandleEvent` fast or hand work to a bounded, independently managed queue.

## Manifest Declaration

Declare event subscriptions and emissions in `plugin.yaml`:

```yaml
name: awf-plugin-event-logger
version: 1.0.0
awf_version: ">=0.4.0"
capabilities:
  - events
events:
  subscribe:
    - "workflow.*"
    - "step.*"
  emit:
    - "my-plugin.custom_event"
```

| Field | Description |
|-------|-------------|
| `capabilities` | Must include `events` to activate the event system for this plugin |
| `events.subscribe` | Glob patterns of event types this plugin receives |
| `events.emit` | Event types this plugin may publish (informational, not enforced at runtime) |

## Lifecycle Events

`ExecutionService` emits these events around every workflow and step execution:

| Event | When emitted |
|-------|-------------|
| `workflow.started` | Workflow execution begins |
| `workflow.completed` | Workflow reaches a terminal state; inspect `workflow.outcome` to classify it |
| `workflow.failed` | Workflow has a genuine failure outcome |
| `step.started` | Step execution begins |
| `step.completed` | Step completes successfully |
| `step.failed` | Step fails |
| `step.retrying` | Step retry attempt begins |

Each event carries a `Payload` map with context for that event type (workflow name, step name, exit code, etc.) and a `Metadata` map for string annotations. Terminal workflow events include the validated `workflow.outcome` value (`success`, `failure`, or `cancellation`) so consumers can distinguish cancellation from genuine failure. Workflow and step lifecycle events include the attempt correlation tuple (`workflow_id`, `attempt_id`, `workflow_attempt`, and optional `parent_attempt_id`) after durable attempt allocation. Nested workflow events retain the child tuple.

Classify terminal events from the outcome rather than from a generic non-zero exit code:

```yaml
event: workflow.completed
metadata:
  workflow.outcome: cancellation
  workflow_id: 7b2c0000-0000-0000-0000-000000000001
  workflow_attempt: "1"
payload:
  exit_code: 3
```

## Retry correlation

For command steps, correlate retry events with the matching `shell.execute` spans using the opaque `step_occurrence_id`. AWF creates the ID once per step occurrence and preserves it across all command attempts; it does not encode workflow inputs, resolved command text, prompt, stdout, or stderr.

`step.retrying` metadata includes:

| Key | Meaning |
|-----|---------|
| `workflow_id` | Stable workflow-lineage ID |
| `attempt_id` | Current workflow execution-attempt ID |
| `workflow_attempt` | 1-based workflow-attempt ordinal |
| `step_name` | Retried step name |
| `step_occurrence_id` | Opaque ID shared by the command's initial attempt and retries |
| `retry_ordinal` | 1-based retry ordinal; the first retry is `1` |

Example metadata for a first retry:

```yaml
event: step.retrying
metadata:
  workflow_id: 7b2c0000-0000-0000-0000-000000000001
  attempt_id: 550e8400-e29b-41d4-a716-446655440000
  workflow_attempt: "1"
  step_name: probe
  step_occurrence_id: 2f9f7d8e-6b4a-4f4a-9b4d-6d3b2a1c0e99
  retry_ordinal: "1"
```

AWF emits `step.retrying` only after the configured backoff completes successfully. If cancellation interrupts the backoff, no retry announcement is emitted. Retry ordinals are ordered within the step occurrence; use `attempt_ordinal` on `shell.execute` spans to include the initial command attempt.

## Project reference

When the project defines an opaque `project_reference`, AWF includes it in lifecycle event metadata and preserves the originating value for nested, resumed, isolated, interactive, HTTP, ACP, and TUI executions:

```yaml
# .awf/config.yaml
project_reference: "customer-acme-prod"
```

Subscribers should read the metadata value for attribution. It is omitted when unset, including for legacy execution state. The value does not affect event routing, workflow execution, plugin permissions, or authorization.

## Glob Pattern Matching

AWF uses dot-segment glob matching:

| Pattern | Matches |
|---------|---------|
| `workflow.*` | `workflow.started`, `workflow.completed`, `workflow.failed` |
| `step.*` | `step.started`, `step.completed`, `step.failed`, `step.retrying` |
| `step.started` | `step.started` only (exact match) |
| `my-plugin.*` | Any custom event emitted by `my-plugin` |

A subscription list may mix exact and wildcard patterns. A plugin receives the event if any pattern matches.

## SDK Implementation

Implement `EventSubscriber` in your plugin struct and register the capability in the manifest. `sdk.Serve()` automatically registers the `EventService` gRPC server when `HandleEvent` is present on the plugin.

```go
package main

import (
    "context"
    "log"

    "github.com/awf-project/cli/pkg/plugin/sdk"
)

type EventLoggerPlugin struct{ sdk.BasePlugin }

func (p *EventLoggerPlugin) Name() string    { return "awf-plugin-event-logger" }
func (p *EventLoggerPlugin) Version() string { return "1.0.0" }

func (p *EventLoggerPlugin) HandleEvent(ctx context.Context, event sdk.Event) error {
    log.Printf("[event] %s from %s (depth=%d)", event.Type, event.Source, event.PropagationDepth)
    return nil
}

func main() { sdk.Serve(&EventLoggerPlugin{}) }
```

### EventSubscriber Interface

```go
type EventSubscriber interface {
    HandleEvent(ctx context.Context, event Event) error
}
```

### Event Fields

```go
type Event struct {
    ID               string            // UUID assigned at emission
    Type             string            // e.g. "workflow.started"
    Source           string            // component that emitted the event
    Payload          map[string]any    // event-specific context
    Metadata         map[string]string // string annotations
    PropagationDepth int               // incremented on each re-delivery hop
}
```

## Emitting Events from Plugins

Plugins have two ways to emit events back to the host:

### 1. Return from HandleEvent

Return an `sdk.Event` slice as an additional return value from `HandleEvent`. The host delivers each returned event to the `EventBus` after `HandleEvent` completes.

```go
func (p *MyPlugin) HandleEvent(ctx context.Context, event sdk.Event) error {
    // React to an incoming event and emit a custom one synchronously
    out := sdk.Event{
        Type:    "my-plugin.processed",
        Source:  "my-plugin",
        Payload: map[string]any{"original": event.Type},
    }
    return p.EmitEvent(out) // BasePlugin helper — queues for return
}
```

### 2. HostClient.Emit() — runtime emission

`HostClient.Emit()` sends an event to the host at any point during plugin execution, not only inside `HandleEvent`. Use this from operation handlers, step type handlers, or background goroutines.

```go
type MyPlugin struct {
    sdk.BasePlugin
    host *sdk.HostClient
}

// Wire the host client during plugin initialization
func (p *MyPlugin) SetHostClient(client *sdk.HostClient) {
    p.host = client
}

func (p *MyPlugin) ExecuteOperation(ctx context.Context, op string, inputs map[string]any) (map[string]any, error) {
    result, err := doWork(inputs)
    if err != nil {
        _ = p.host.Emit(sdk.Event{
            Type:    "my-plugin.operation_failed",
            Source:  "my-plugin",
            Payload: map[string]any{"operation": op, "error": err.Error()},
        })
        return nil, err
    }
    _ = p.host.Emit(sdk.Event{
        Type:    "my-plugin.operation_completed",
        Source:  "my-plugin",
        Payload: map[string]any{"operation": op},
    })
    return result, nil
}

func main() { sdk.Serve(&MyPlugin{}) }
```

`SetHostClient` is called by `sdk.Serve()` automatically when the plugin implements it. No additional wiring is required in `main()`.

### HostEventServiceID Constant

The SDK exports `HostEventServiceID` — the service identifier used when registering the reverse channel. SDK consumers that need to reference the service name directly (for custom gRPC interceptors or testing) should use this constant instead of a string literal:

```go
import "github.com/awf-project/cli/pkg/plugin/sdk"

// Use in custom interceptors or test doubles
fmt.Println(sdk.HostEventServiceID) // "awf.plugin.v1.HostEventService"
```

## Streaming Delivery

The host delivers events to plugins using a persistent `StreamEvents` gRPC stream (one stream per plugin, kept alive for the duration of the run). This replaces the earlier per-event unary RPC approach and reduces connection overhead on high-frequency event workloads.

This is entirely host-managed and transparent to plugin developers — no SDK changes are required to benefit from streaming delivery.

**Fallback behavior**: If a plugin's gRPC endpoint does not support the `StreamEvents` RPC (e.g., an older plugin binary), the host falls back to unary RPC delivery automatically. The plugin receives events identically in both modes.

## Cycle Detection

To prevent infinite loops between plugins that both subscribe and emit:

- Every event carries a `PropagationDepth` counter, incremented on each delivery hop.
- When `PropagationDepth` reaches 3, the `EventBus` stops delivery and logs a warning.
- This is not a hard error — the workflow continues unaffected.

## Backward Compatibility

Plugins that do not implement `HandleEvent` are unaffected. `BasePlugin` provides a no-op default:

```go
func (b *BasePlugin) HandleEvent(ctx context.Context, event Event) error { return nil }
```

Existing plugins compiled without the `events` capability continue to work without any changes. The `EventService` gRPC endpoint is only registered by `sdk.Serve()` when the concrete plugin type satisfies `EventSubscriber`.

## awf plugin list Output

Plugins with the `events` capability show `events` in the CAPABILITIES column:

```
NAME                       TYPE      VERSION  STATUS   ENABLED  CAPABILITIES  SOURCE
github                     builtin   v0.4.0   builtin  yes      operations
awf-plugin-event-logger    external  1.0.0    running  yes      events        myorg/awf-plugin-event-logger
```

## Example Plugin

See `examples/plugins/awf-plugin-event-logger/` for a complete working plugin that subscribes to all lifecycle events and writes structured log entries.
