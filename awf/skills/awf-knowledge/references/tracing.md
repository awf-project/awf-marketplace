# Distributed Tracing

## Overview

AWF emits OpenTelemetry spans for workflow executions, exportable to any OTLP-compatible backend (Jaeger, Grafana Tempo, Honeycomb, Datadog). Tracing is completely opt-in: when no exporter is configured, there is zero overhead and no network connections are attempted. `awf run`, `awf resume`, `awf serve`, and `awf tui` can read standard OTEL environment variables when flags and project config do not provide values.

## Quick Start

```bash
# Start a local Jaeger instance (requires Docker)
docker compose up -d

# Run a workflow with tracing enabled
awf run my-workflow --otel-exporter=localhost:4317 --otel-service-name=my-service

# Open the Jaeger UI
open http://localhost:16686
```

## Configuration

### Project-level (`telemetry:` in `.awf/config.yaml`)

```yaml
# .awf/config.yaml
telemetry:
  exporter: "localhost:4317"   # OTLP gRPC endpoint
  service_name: "my-service"   # defaults to awf when omitted
  profile: "minimal"           # optional privacy-preserving export projection
```

| Key | Type | Required | Description |
|-----|------|----------|-------------|
| `exporter` | string | no | OTLP gRPC endpoint as `host:port`, `http://...`, or `https://...`. If absent, use the environment fallback below. |
| `service_name` | string | no | Service name in traces. Defaults to `awf` when no other value is set. |
| `profile` | string | no | Export profile. Empty uses the default profile; `minimal` exports only the reviewed privacy-safe projection. |

### CLI flags (per-run override)

```bash
awf run <workflow> \
  --otel-exporter localhost:4317 \
  --otel-service-name my-service \
  --otel-profile minimal
```

| Flag | Description |
|------|-------------|
| `--otel-exporter` | OTLP gRPC endpoint. Overrides config and endpoint environment fallbacks. |
| `--otel-service-name` | Service name for traces. Overrides config and `OTEL_SERVICE_NAME`. |
| `--otel-profile` | Export profile. Overrides `telemetry.profile`; accepted values are empty and `minimal`. |

Use the profile flag on `awf run` or `awf resume`. Invalid profile values are user input errors. A tracing exporter or provider initialization failure does not fail workflow execution; AWF uses no-op telemetry for that run.

### Environment fallback

When a CLI flag and the corresponding `telemetry:` value are both unset, AWF reads:

```yaml
# .awf/config.yaml: omit either value to use its environment fallback
telemetry: {}
```

```bash
export OTEL_EXPORTER_OTLP_TRACES_ENDPOINT="http://localhost:4318/v1/traces"
export OTEL_EXPORTER_OTLP_ENDPOINT="http://localhost:4318"
export OTEL_SERVICE_NAME="my-service"

awf run my-workflow
```

Use `OTEL_EXPORTER_OTLP_TRACES_ENDPOINT` first for the exporter endpoint; AWF falls back to `OTEL_EXPORTER_OTLP_ENDPOINT` when the trace-specific variable is unset. `OTEL_SERVICE_NAME` supplies the service name, which otherwise defaults to `awf`. The fallback applies to `awf run`, `awf resume`, `awf serve`, and `awf tui`.

### Endpoint resolution and transport

Resolve the endpoint before constructing the OTLP gRPC exporter. An endpoint selected by `--otel-exporter` or `telemetry.exporter` is authoritative, including its transport scheme; do not let an environment endpoint replace `http` with `https` or vice versa. Use a bare `host:port` when the collector uses the default plaintext transport, or specify the transport explicitly:

```yaml
# .awf/config.yaml
telemetry:
  exporter: "http://collector.internal:4317"
```

```yaml
# .awf/config.yaml for a trusted TLS collector
telemetry:
  exporter: "https://collector.internal:4317"
```

Normalize only a terminal root slash: `https://collector.internal:4317/` is equivalent to `https://collector.internal:4317`. Preserve meaningful endpoint paths and query strings. This normalization applies to explicitly selected endpoints and environment fallbacks alike.

### Priority order

Resolve each setting independently, in this order:

| Setting | Highest to lowest precedence |
|---------|------------------------------|
| Endpoint | `--otel-exporter` → `telemetry.exporter` → `OTEL_EXPORTER_OTLP_TRACES_ENDPOINT` → `OTEL_EXPORTER_OTLP_ENDPOINT` → disabled |
| Service name | `--otel-service-name` → `telemetry.service_name` → `OTEL_SERVICE_NAME` → `awf` |
| Profile | `--otel-profile` → `telemetry.profile` → default profile |

The profile setting is resolved independently from endpoint and service name. An explicit `--otel-profile` value wins even when the project config selects another profile. The profile is per invocation and is not persisted into workflow state or preview output.

## Minimal privacy profile

Select `minimal` when exported telemetry must exclude user identity and execution content. The projection runs at the exporter boundary, so it removes disallowed data even when application spans contain it.

```yaml
# .awf/config.yaml
telemetry:
  exporter: "localhost:4317"
  profile: minimal
```

The profile exports only these span names:

`workflow.run`, `parallel`, `loop.for_each`, `loop.while`, `shell.execute`, `plugin.rpc`, and `agent.call`.

It allowlists these attributes; omitted values remain omitted and explicit zero values are retained:

| Type | Attributes |
|------|------------|
| String | `workflow_id`, `attempt_id`, `parent_attempt_id`, `project_reference`, `workflow.outcome`, `step_occurrence_id`, `error.code`, `error.category`, `step.name`, `provider`, `model` |
| Integer | `workflow_attempt`, `attempt_ordinal`, `exit_code`, `tokens_input`, `tokens_output`, `tokens_cached_input`, `tokens_total`, `tokens_used` |
| Boolean | `tokens_estimated` |

Minimal telemetry drops all other attributes, spans with other names, events, links, and instrumentation details. It replaces resource metadata with only `service.name: awf`, uses an `awf` instrumentation scope, and exports an empty status except for `workflow.outcome: failure` spans that retain error status. It never exports user identity, workflow inputs, commands, prompts, outputs, credentials, error text, host/resource metadata, or exporter/instrumentation metadata.

## Correlation

Every run and resume span carries the attempt correlation tuple from [Audit Trail - Attempt correlation](audit-trail.md#attempt-correlation): `workflow_id`, `attempt_id`, and `parent_attempt_id` when the attempt is resumed. Execution spans also expose `workflow_attempt`, the ordinal of the workflow attempt. The application adds these attributes after durable attempt allocation, so a failed preflight does not create a misleading attempt identity. Child workflow spans use the child's independently allocated tuple.

Use the same fields when joining OTLP data to audit or plugin-event data:

```yaml
# Example attributes visible on the workflow.run span
workflow_id: 7b2c0000-0000-0000-0000-000000000001
attempt_id: 550e8400-e29b-41d4-a716-446655440000
workflow_attempt: 2
parent_attempt_id: 550e8400-e29b-41d4-a716-446655440000
```

## Workflow outcomes

The root `workflow.run` span records the validated terminal outcome as `workflow.outcome`:

```yaml
workflow.outcome: success       # success, failure, or cancellation
workflow_id: 7b2c0000-0000-0000-0000-000000000001
workflow_attempt: 1
```

Use the same outcome values when correlating the span with the terminal audit record and workflow domain-event metadata. A cancellation is not a workflow failure: AWF marks only `workflow.outcome: failure` with OpenTelemetry error status. Failure status descriptions are intentionally empty; do not copy workflow or provider error text into the OTLP status description. Success and cancellation retain non-error span status.

### Command retry correlation

AWF creates one opaque `step_occurrence_id` for each command-step occurrence and reuses it for every execution attempt of that occurrence. It does not contain the workflow input, resolved command, stdout, stderr, or prompt. Use it with the workflow tuple to join retry spans to plugin events.

Each command attempt creates a `shell.execute` span with these attributes:

| Attribute | Meaning |
|-----------|---------|
| `workflow_id` | Stable workflow-lineage ID |
| `attempt_id` | ID of the current workflow execution attempt |
| `workflow_attempt` | 1-based workflow-attempt ordinal |
| `step_occurrence_id` | Opaque UUID shared by all retries of this command-step occurrence |
| `attempt_ordinal` | 1-based command-attempt ordinal; `1` is the initial execution |

For example, a command configured for two retries produces three `shell.execute` spans with the same occurrence ID and ordinals `1`, `2`, and `3`:

```yaml
# Workflow configuration that can produce the correlation sequence above
states:
  initial: probe
  probe:
    type: step
    command: test -f ready.flag
    retry:
      max_attempts: 3
      initial_delay: 100ms
      max_delay: 100ms
      backoff: constant
      retryable_exit_codes: [1]
    on_success: done
  done:
    type: terminal
    status: success
```

Tracing remains optional. If the exporter is unavailable, command execution and plugin-event correlation continue; AWF does not require successful span export.

## Project reference

Configure an opaque project attribution value alongside tracing configuration:

```yaml
# .awf/config.yaml
project_reference: "customer-acme-prod"
telemetry:
  exporter: "localhost:4317"
```

When configured, AWF adds `project_reference` to workflow and related execution spans, preserving the originating value across run, resume, nested, isolated, interactive, HTTP, ACP, and TUI entry points. The attribute is omitted for unconfigured and legacy executions. It is telemetry metadata only and does not affect execution or authorization; do not use secrets as the value.

## Span Hierarchy

Every workflow run produces a root `workflow.run` span. Child spans are created for each execution phase:

```
workflow.run
  step.<name>
    agent.call   (attributes: step.name, provider, model, token usage)
  parallel.<id>
    step.<name>
  loop.<id>
    step.<name>  (one span per iteration)
```

### Span names and attributes

| Span | Attributes |
|------|------------|
| `workflow.run` | workflow name, `workflow_id`, `attempt`, `workflow.outcome`, optional `parent_attempt_id`, and optional `project_reference` |
| `step.<name>` | step name |
| `agent.call` | `step.name`, effective `provider` and `model`, plus the token attributes below |
| `parallel.<id>` | parallel block identifier |
| `loop.<id>` | loop block identifier |

## Agent-call telemetry

Use the `agent.call` span to attribute one agent-step invocation without exporting prompt, completion, credentials, or provider error text. AWF projects the resolved provider and effective model returned by the provider, not only the configured request values. Conversation and resumable calls use the same span and project the usage returned for that invocation.

| Attribute | Meaning | Presence |
|-----------|---------|----------|
| `step.name` | Workflow step identity | Always |
| `provider` | Resolved provider name, after alias resolution | When resolved |
| `model` | Effective provider-reported model | When reported |
| `tokens_input` | Input token count | When known |
| `tokens_output` | Output token count | When known |
| `tokens_cached_input` | Cached portion of input tokens | When known |
| `tokens_total` | Known aggregate token count | When known |
| `tokens_used` | Legacy alias of `tokens_total` | With `tokens_total` |
| `tokens_estimated` | `true` for tokenizer-derived counts, `false` for measured counts | When any count is known |

Treat omitted attributes as unavailable. Do not convert an omitted value to zero: an explicit `0` is a real reported count and remains `0`. If only a subset of counts is known, export only that subset. Multi-turn usage merges only fields present in the contributing turns; a missing field does not erase a known field from another turn.

CLI providers mark tokenizer-derived counts as estimated and synchronize the estimate after extracting the final assistant text. If tokenization fails, omit the unreliable detailed usage rather than fabricating counts. OpenAI-compatible providers map optional API usage fields, including cached input, and use the response model when present.

Detailed usage is telemetry-only. Workflow interpolation exposes the compatible `TokensInput`, `TokensOutput`, `TokensEstimated`, and `TokensUsed` state fields, but not `tokens_cached_input` or a detailed usage object. See [Agent steps](agent-steps.md#response-handling) and [Interpolation](interpolation.md#agent-state-outputs).

Configure tracing and keep workflow logic on the compatible state projection:

```yaml
# .awf/config.yaml
telemetry:
  exporter: "localhost:4317"
```

```yaml
name: trace-agent-usage
version: "1.0.0"
states:
  initial: analyze
  analyze:
    type: agent
    provider: openai_compatible
    prompt: "Summarize the repository in one sentence."
    options:
      base_url: "http://localhost:11434/v1"
      model: llama3
    on_success: report
  report:
    type: step
    command: >-
      echo "tokens={{.states.analyze.TokensUsed}} estimated={{.states.analyze.TokensEstimated}}"
    on_success: done
  done:
    type: terminal
    status: success
```

The resulting `agent.call` span may additionally contain `tokens_input`, `tokens_output`, `tokens_cached_input`, and `tokens_total`; a workflow cannot read those detailed attributes.

## Backend Examples

### Jaeger (local development)

A `compose.yaml` is included in the AWF CLI repository for local development:

```yaml
# compose.yaml (from AWF CLI repo root)
services:
  jaeger:
    image: jaegertracing/all-in-one:latest
    ports:
      - "4317:4317"    # OTLP gRPC
      - "16686:16686"  # Jaeger UI
```

```bash
docker compose up -d
awf run my-workflow --otel-exporter=localhost:4317
# UI: http://localhost:16686
```

### Grafana Tempo

```yaml
# .awf/config.yaml
telemetry:
  exporter: "tempo.example.com:4317"
  service_name: "awf-workflows"
```

### Honeycomb

```yaml
# .awf/config.yaml
telemetry:
  exporter: "api.honeycomb.io:443"
  service_name: "awf-workflows"
```

Set `HONEYCOMB_API_KEY` as required by Honeycomb's OTLP endpoint.

### Datadog

```yaml
# .awf/config.yaml
telemetry:
  exporter: "localhost:4317"   # Datadog Agent OTLP receiver
  service_name: "awf-workflows"
```

Requires the Datadog Agent with `otlp_config.receiver.protocols.grpc` enabled.

## Architecture Note

The `Tracer` port is defined in `internal/domain/ports/tracer.go` and wired through the application layer following hexagonal architecture. The `NoopTracer` default implements the port with zero overhead. The OTLP gRPC exporter is an infrastructure adapter in `internal/infrastructure/otel/`. Providers (agent implementations) remain decoupled from the tracing SDK.

**Details**: [Architecture](architecture.md) | [Configuration](configuration.md) | [CLI Commands](cli-commands.md)
