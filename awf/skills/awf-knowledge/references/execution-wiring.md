# CLI Execution Wiring

AWF assembles execution dependencies through one shared setup path for `run`, `resume`, and `serve`. Treat these modes as equivalent execution surfaces for capabilities and lifecycle behavior.

## Shared capabilities

The shared setup retains, in order:

1. Root-injected execution options.
2. Role and agent resolution.
3. MCP tool-proxy bindings.
4. Local or installed-pack workflow resolution.
5. Plugin operations, custom steps, validators, and event subscribers.
6. Event publishing and per-attempt transcript recording.

Use the same workflow definition through the CLI or HTTP API; do not add mode-specific wiring to make roles, tools, plugins, events, or transcripts available.

```yaml
name: shared-execution-surface
inputs:
  - name: target
    type: string
    default: "src"
states:
  initial: inspect
  inspect:
    type: agent
    provider: claude
    prompt: "Inspect {{.inputs.target}} and summarize one finding."
    mcp_proxy:
      enabled: true
      allowed_tools: [read, glob, grep]
    on_success: done
  done:
    type: terminal
    status: success
```

Run the workflow directly or start it through `awf serve`; both paths use the same execution dependencies:

```bash
awf run shared-execution-surface --input target=src
awf serve --port 2511
curl -X POST http://localhost:2511/api/workflows/local/shared-execution-surface/run \
  -H 'Content-Type: application/json' \
  -d '{"inputs":{"target":"src"}}'
```

## Resource ownership and cleanup

- Keep command-specific resources owned by their command or request. `resume` retains persisted pack authority and resume-specific state; `serve` owns the server and request/session registry.
- Make setup cleanup idempotent. Cleanup must run after successful execution, execution failure, setup failure, cancellation, and partial initialization.
- Shut down resources in dependency order: stop accepting new work, cancel active executions, drain terminal results/events as required, then close stores and plugin resources.
- Do not reuse mutable execution state between HTTP requests.

## Pack child workflows

For a pack-backed parent, resolve an unqualified `call_workflow` child in the parent's effective pack. An explicit `<pack>/<workflow>` selects another pack. Scope the child's pack context to that child and restore the caller's context after return, including parallel branches.

```yaml
name: parent
states:
  initial: call_child
  call_child:
    type: call_workflow
    workflow: helper
    on_success: done
  done:
    type: terminal
    status: success
```

The same rule applies when the parent starts through `awf serve`; child workflow state, pack-aware paths, events, and the active attempt transcript remain associated with the correct execution. See [Workflow syntax - pack workflow resolution](workflow-syntax.md#pack-workflow-resolution) and [HTTP REST API - pack context](api.md#pack-context-for-api-runs).

## Concurrent served runs

Each served execution gets isolated conversation input, workflow state, response data, and transcript output. Concurrent requests must not share a recorder, session, mutable pack context, or response buffer.

Transcript files remain keyed by execution run ID:

```bash
jq -r '.run_id' storage/transcripts/*.jsonl | sort -u
```

Use the returned execution ID and its history/transcript correlation to inspect one request; never infer that adjacent files or events belong to the same served run. See [Agent exchange transcript](transcript.md#concurrent-served-runs).

## Failure and secret safety

If setup fails partway through, report the setup error once and still release every initialized dependency. Cleanup failures must not cause a second teardown attempt to corrupt the original result.

Keep injected options and credentials out of user-facing diagnostics, event metadata, and transcript content unless the workflow explicitly emits them. Use environment-backed secrets and the existing masking rules; do not place secrets in `project_reference`.
