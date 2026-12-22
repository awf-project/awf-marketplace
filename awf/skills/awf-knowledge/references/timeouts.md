# Execution Timeouts

AWF deadlines are opt-in. An omitted timeout does not create an AWF-owned local deadline. A caller's cancellation or deadline still applies, and child work never outlives its parent.

## Timeout values

Use an integer number of seconds or a Go duration string. Preserve the distinction between omission, explicit zero, and a positive value:

| YAML value | Meaning |
|------------|---------|
| omitted | No local deadline at this scope; inherit the caller context. |
| `0` or `"0s"` | Explicitly disable the local deadline at this scope. It does not remove a parent deadline or cancellation. |
| positive value | Apply a local deadline, bounded by any earlier parent deadline. |

```yaml
states:
  initial: default_deadline
  default_deadline:
    type: step
    command: make test
    on_success: zero_deadline
  zero_deadline:
    type: step
    command: make integration-test
    timeout: 0
    on_success: bounded_deadline
  bounded_deadline:
    type: step
    command: make package
    timeout: "2m30s"
    on_success: done
  done:
    type: terminal
    status: success
```

Reject negative values and invalid duration strings during validation. Do not use a large timeout as a substitute for omission.

## Where deadlines apply

Set `timeout` on the relevant state or operation. The same optional-deadline contract applies to workflow steps, shell commands, agent steps, interactive conversation turns, plugin operations, custom plugin step types, HTTP-backed operations, and `call_workflow` subworkflows.

```yaml
states:
  initial: review
  review:
    type: agent
    provider: claude
    prompt: "Review {{.inputs.path}}"
    timeout: "5m"
    on_success: notify
  notify:
    type: operation
    operation: notify.send
    timeout: 15
    inputs:
      backend: webhook
      webhook_url: "{{.inputs.webhook_url}}"
      message: "Review complete"
    on_success: child
  child:
    type: call_workflow
    workflow: package
    timeout: 0
    on_success: done
  done:
    type: terminal
```

Plugin and HTTP implementations must use the execution context supplied by AWF. Do not add an adapter-owned default deadline. An explicitly configured HTTP operation timeout may bound that operation, but it must not replace caller cancellation.

Report an HTTP operation's timeout duration only when that operation created the deadline. Do not label an inherited parent deadline as the HTTP operation's timeout or report the operation's configured duration when it did not apply.

## Inheritance and templates

Parent cancellation and deadlines always propagate to child work. A child positive timeout can shorten the available time; it cannot extend an earlier parent deadline. An omitted child timeout inherits the parent context without adding a deadline. An explicit zero disables only the child-local deadline.

Templates preserve timeout presence through expansion. Use a missing template parameter when callers should inherit omission; use `0` when callers must explicitly disable a template timeout.

```yaml
# .awf/templates/check.yaml
name: check
parameters:
  - name: command
    required: true
  - name: timeout
    required: false
states:
  check:
    type: step
    command: "{{parameters.command}}"
    timeout: "{{parameters.timeout}}"
```

```yaml
fast_check:
  use_template: check
  parameters:
    command: make lint
    timeout: 30

unbounded_check:
  use_template: check
  parameters:
    command: make test
    timeout: 0
```

When a template defines a positive default, callers can override it with `timeout: 0`. Do not rely on an empty string to mean omission; use the template's optional parameter behavior and validate the expanded workflow.

## Cancellation and errors

Cancellation is distinct from a local deadline expiry:

- preserve the caller's cancellation and parent deadline cause;
- classify a deadline created by the current execution scope as a local timeout;
- clean up shell processes, plugin RPCs, streams, interactive sessions, and confidential MCP proxy data when cancellation occurs;
- persist one terminal outcome for every started attempt, including cancellation and timeout;
- keep cancellation in execution history as `cancelled`; audit completion uses `cancellation` with a non-zero exit code;
- classify only genuine workflow failures as failures in audit, domain events, and telemetry.

Do not treat every `context deadline exceeded` as a local timeout: an inherited parent deadline is not owned by the current step. Route timeout and cancellation through normal failure transitions unless the workflow explicitly handles the resulting state.

## Dry runs and resume

Dry-run plans retain whether `timeout` was omitted, explicitly zero, or positive. Use dry run to inspect the effective timeout without executing the step:

```bash
awf run deploy --dry-run
```

Resumed executions preserve the saved timeout semantics. CLI input overrides are applied during resume preflight; invalid timeout values leave the saved execution unchanged and do not start a new audit attempt.

## Confidentiality

Mask every workflow input before writing audit data, not only keys with conventional secret names. Redact execution, HTTP, registry, plugin, webhook, and provider errors before exposing them through audit records, logs, telemetry, or external responses. Preserve useful operation context without copying confidential values.

See [Audit trail](audit-trail.md) for the audit schema and [Workflow syntax](workflow-syntax.md) for state-specific fields.
