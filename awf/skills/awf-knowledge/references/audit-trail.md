# Audit Trail

## Overview

AWF records a structured JSONL audit trail with paired `workflow.started` / `workflow.completed` entries per started execution attempt. The audit log enables compliance logging and execution history without requiring a database. Persisted execution history separately retains workflow attempt lineage; see [History and attempt lineage](history-lineage.md).

- Paired events per attempt (start + end), joined by `execution_id`
- Correlation fields identify the workflow lineage, attempt ordinal, and resume parent across audit records, domain events, and spans
- All workflow input values sanitized at the application layer before reaching the writer
- Serialized concurrent appends; each JSONL record is bounded to 4 KB
- Audit failures never block workflow execution

## Execution Boundary

Run and resume perform preflight before changing persisted state, consuming interactive input, invoking an agent provider, or writing `workflow.started`. Preflight validates the effective workflow, executable operation and agent templates, provider configuration/readiness, and required conversation input.

If this workflow has invalid provider configuration, an unavailable provider, or requires terminal input when stdin is not a terminal, AWF rejects it without an audit start record. Resume preflight validates saved inputs merged with `--input` overrides before any resume cleanup or execution.

Once an attempt starts, AWF writes exactly one terminal `workflow.completed` event. This invariant covers normal failure, cancellation, signal interruption, timeout, and recovered panic.

## Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `AWF_AUDIT_LOG` | `$XDG_DATA_HOME/awf/audit.jsonl` | Custom audit file path |
| `AWF_AUDIT_LOG=off` | (disabled) | Disable audit trail entirely (case-insensitive) |

```bash
# Custom path
export AWF_AUDIT_LOG=/var/log/awf/audit.jsonl

# Disable
export AWF_AUDIT_LOG=off

# Default (no env var needed)
# Writes to ~/.local/share/awf/audit.jsonl
```

## JSONL Schema (v1)

Each line is a self-contained JSON object. Two event types exist:

### workflow.started

```json
{
  "event": "workflow.started",
  "execution_id": "550e8400-e29b-41d4-a716-446655440000",
  "workflow_id": "7b2c0000-0000-0000-0000-000000000001",
  "attempt": 1,
  "timestamp": "2026-02-22T14:30:00.123Z",
  "user": "pocky",
  "workflow_name": "deploy",
  "project_reference": "customer-acme-prod",
  "schema_version": 1,
  "inputs": {"env": "prod", "api_key": "***"},
  "inputs_truncated": false
}
```

### workflow.completed

```json
{
  "event": "workflow.completed",
  "execution_id": "550e8400-e29b-41d4-a716-446655440000",
  "workflow_id": "7b2c0000-0000-0000-0000-000000000001",
  "attempt": 1,
  "timestamp": "2026-02-22T14:30:45.789Z",
  "user": "pocky",
  "workflow_name": "deploy",
  "schema_version": 1,
  "status": "success",
  "exit_code": 0,
  "duration_ms": 45666,
  "error": ""
}
```

## Attempt correlation

Use the immutable correlation tuple to join one attempt across audit records, workflow domain events, plugin events, and OpenTelemetry spans:

| Field | Type | Meaning |
|-------|------|---------|
| `workflow_id` | string | Stable workflow-lineage ID shared by the initial run and its resumes |
| `attempt` | int | Ordinal allocated for this execution attempt |
| `parent_attempt_id` | string | Predecessor attempt ID for a resume; omitted or empty for a fresh attempt |

AWF attaches this tuple only after it durably allocates the attempt. Do not correlate preflight work or use a provisional ID. A resumed attempt receives a new `attempt` and `execution_id`, retains the same `workflow_id`, and points `parent_attempt_id` to the prior attempt. A nested `call_workflow` receives its own workflow lineage and attempt allocation; do not replace the child tuple with the caller's tuple.

The history field `resumed_from_id` is the persisted-history name for the same predecessor relationship as `parent_attempt_id`. Use `workflow_id` plus `attempt` to join records for one attempt, and use `parent_attempt_id` or `resumed_from_id` to walk resume ancestry.

## Project reference

When `.awf/config.yaml` defines `project_reference`, both `workflow.started` and `workflow.completed` records include the exact value:

```yaml
# .awf/config.yaml
project_reference: "customer-acme-prod"
```

The JSON field is omitted for unconfigured and legacy executions. AWF preserves the originating value across resumes, nested workflows, isolated operations, and concurrent executions, so consumers can attribute records without using workflow inputs or execution IDs as project identifiers. The value is opaque metadata and does not grant authorization or alter execution. Keep secrets out of it.

## Completion Outcomes and Exit Codes

New `workflow.completed` records use one validated outcome and an unambiguous status/code pair:

- `status: "success"` represents a successful workflow and always has `exit_code: 0`.
- `status: "failure"` represents a genuine workflow failure and always has a non-zero `exit_code`.
- `status: "cancellation"` represents caller cancellation, signal interruption, or a propagated cancellation and always has a non-zero `exit_code`.
- Preserve an explicit non-zero code from a failed command, provider, plugin, custom step, or terminal state.
- Use exit code `3` (`Execution Error`) for an uncategorized failure or cancellation without a more precise code.
- Keep cancellation as `cancelled` in execution history. Do not relabel it as an audit failure.

Normalize the outcome independently for each attempt before writing audit, history, domain-event, or telemetry projections. When resuming, clear the newly allocated attempt's copied exit code before saving it; retain the predecessor's terminal code. The audit event and execution-history record receive the resumed attempt's same exit code when both writes succeed. Finalize each initial or resumed execution attempt once, so it produces exactly one completion event. History finalization is idempotent, so retrying terminal persistence must not create a second record for the same attempt. Completion hooks receive interpolation data after normalization and therefore see the final status and exit code. See [History and attempt lineage](history-lineage.md#exit-code-isolation-between-attempts) for the resume example.

Explicit terminal failures retain their code:

```yaml
states:
  initial: finish
  finish:
    type: terminal
    status: 7
```

This records a failed completion with `exit_code: 7` in both audit and history. Existing audit records are not migrated.

### Field Reference

| Field | Type | Description |
|-------|------|-------------|
| `event` | string | `workflow.started` or `workflow.completed` |
| `execution_id` | string | UUID v4, shared between paired events |
| `workflow_id` | string | Stable workflow-lineage ID |
| `attempt` | int | Attempt ordinal within the lineage |
| `parent_attempt_id` | string | (resumed only) Predecessor attempt ID |
| `timestamp` | string | ISO 8601 with millisecond precision |
| `user` | string | Resolved from `$USER`, `$LOGNAME`, or `os/user` |
| `workflow_name` | string | Name of the executed workflow |
| `project_reference` | string | (optional) Opaque project attribution value from project configuration |
| `schema_version` | int | Always `1` (current) |
| `inputs` | object | (started only) Workflow inputs with secrets masked |
| `inputs_truncated` | bool | (started only) `true` if inputs were truncated for 4 KB limit |
| `status` | string | (completed only) `success`, `failure`, or `cancellation` |
| `exit_code` | int | (completed only) Workflow exit code |
| `duration_ms` | int | (completed only) Execution duration in milliseconds |
| `error` | string | (completed only) Error message if failed, empty otherwise |

## Input Sanitization

Every workflow input value is masked before it is written to the audit log. Key-based patterns remain useful for identifying likely secrets, but they are not the complete confidentiality boundary. Execution, plugin, HTTP, registry, and provider errors are also redacted before audit emission.

Conventional secret keys include:

- `SECRET_*`
- `API_KEY*`
- `PASSWORD*`
- `TOKEN*`

Masking happens in the application layer (`ExecutionService`) before the `AuditEvent` is constructed. The `AuditTrailWriter` port receives pre-sanitized data and must not be used as a place to recover raw values. See [Execution timeouts](timeouts.md) for cancellation and error-redaction rules.

## Querying with jq

```bash
# All events for a workflow
jq 'select(.workflow_name == "deploy")' ~/.local/share/awf/audit.jsonl

# Failed executions (cancellations are not failures)
jq 'select(.event == "workflow.completed" and .status == "failure")' ~/.local/share/awf/audit.jsonl

# Cancellations
jq 'select(.event == "workflow.completed" and .status == "cancellation")' ~/.local/share/awf/audit.jsonl

# Execution duration stats
jq 'select(.event == "workflow.completed") | .duration_ms' ~/.local/share/awf/audit.jsonl

# Find incomplete executions (started but not completed)
jq -s '
  group_by(.execution_id) |
  map(select(length == 1 and .[0].event == "workflow.started")) |
  .[][0]
' ~/.local/share/awf/audit.jsonl

# Live tail
tail -f ~/.local/share/awf/audit.jsonl | jq .
```

## Size Constraints

- Each JSONL entry is bounded to 4 KB.
- Concurrent writers serialize complete records so JSONL lines do not interleave.
- When started-event inputs exceed the limit, values are progressively truncated (longest first); `inputs_truncated` is set to `true`.
- Completion errors are truncated safely to remain within the record bound.
- The audit file is created with owner-only permissions (`0600`) where supported.

For tests, redirect `AWF_AUDIT_LOG` to a test-owned temporary path or set it to `off`; do not share the default user audit file across tests.

## Architecture

The audit trail follows hexagonal architecture:

- **Domain**: `AuditEvent` model with constructors (`NewStartedEvent`, `NewCompletedEvent`)
- **Port**: `AuditTrailWriter` interface (`Write`, `Close`)
- **Infrastructure**: `FileAuditTrailWriter` with POSIX atomic append, mutex for in-process safety, 0o600 file permissions
- **Wiring**: CLI layer (`run.go`, `resume.go`) constructs the writer and injects via `SetAuditTrailWriter()`

Design decisions documented in:
- ADR-0010: Paired JSONL audit trail with atomic append
- ADR-0011: Application-layer secret masking for audit events

## See Also

- [Transcript Reference](transcript.md) — full agent exchange transcript (step-level messages, tool calls, and results per run)
