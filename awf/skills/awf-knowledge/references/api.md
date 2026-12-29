# HTTP REST API Reference

AWF provides an HTTP REST API server for programmatic workflow execution, monitoring, and control. Start the server with `awf serve`.

## Starting the Server

```bash
awf serve                          # localhost:2511
awf serve --port 8080              # custom port
awf serve --host 0.0.0.0           # bind all interfaces
awf serve --host 0.0.0.0 --port 8080
```

The server shuts down gracefully on SIGINT or SIGTERM. It cancels active executions, then waits up to 5 seconds for each execution goroutine to record its terminal history outcome before closing the history store. Idle shutdown returns immediately.

## Shutdown and history persistence

When `awf serve` receives SIGINT or SIGTERM:

1. Cancel active executions through the Bridge.
2. Wait up to 5 seconds for the execution goroutines to record their outcomes.
3. Record any execution still running at the deadline as `failed` with the reason `server shut down before the execution finished`.
4. Close the history store and exit.

Executions that observe cancellation before the deadline keep their normal terminal outcome, commonly `cancelled` with `command execution: context canceled`. The fallback record uses the tracked workflow metadata and `attempt: 1`; the live attempt number is not available to the shutdown path. The 5-second bound is intentionally below Docker's default 10-second stop grace period.

This preserves a history row for every execution that was interrupted by server shutdown. Query it with the history endpoint after the server restarts:

Use a long-running workflow to exercise the shutdown path:

```yaml
name: shutdown-demo
states:
  initial: wait
  wait:
    type: step
    command: sleep 30
    on_success: done
  done:
    type: terminal
    status: success
```

```bash
# Save the YAML under .awf/workflows/shutdown-demo.yaml, start awf serve,
# and run it through POST /api/workflows/local/shutdown-demo/run.
curl http://localhost:2511/api/history
```

The HTTP server uses the shared execution setup and loads agent aliases and roles from AWF configuration. The server owns the facade and session registry; each HTTP execution receives its own provider, MCP/tool routing, transcript recorder, conversation session, and cleanup scope. Concurrent requests do not share tool policies, provider routing, or recorder state.

Each request's cancellation propagates into workflow execution. A disconnected client or cancelled request can stop active work and triggers executor cleanup; do not treat an API request as an unbounded background execution unless the caller deliberately keeps its context alive.

The standalone server uses bounded read, write, and idle timeouts. Set explicit `--host` and `--port` values when exposing it beyond localhost.

**Interactive API docs:** `http://localhost:2511/docs` — Swagger UI with auto-generated OpenAPI 3.1 spec.

## Health

Use the liveness endpoint for load balancers, orchestrators, and startup checks:

```
GET /api/health
```

It is registered before workflow-dependent handlers and does not access workflow services, plugin processes, history, or the execution bridge. A healthy HTTP server always returns `200 OK` with this JSON body:

```json
{"status":"ok"}
```

```bash
curl --fail http://localhost:2511/api/health
```

Do not use this route as a readiness or dependency check. It only proves that the HTTP server is listening and routing requests.

## URL Grammar — scope/name

All workflow-specific routes use a two-segment `{scope}/{name}` path. The `scope` identifies the workflow source:

| Scope | Meaning |
|-------|---------|
| `local` | Non-pack workflow (local `.awf/workflows/` or global `$XDG_CONFIG_HOME/awf/workflows/`) |
| `<vendor>` | Pack workflow — use the pack's vendor/scope name (e.g., `speckit`) |

The scope values `local`, `global`, and `env` are reserved. Pack names matching any of these are rejected at install time with `USER.INPUT.VALIDATION_FAILED`.

**Examples:**

```bash
# Local workflow named "deploy-prod"
curl -X POST http://localhost:2511/api/workflows/local/deploy-prod/run \
  -H "Content-Type: application/json" \
  -d '{"inputs": {"env": "prod"}}'

# Pack workflow "specify" from pack vendor "speckit"
curl -X POST http://localhost:2511/api/workflows/speckit/specify/run \
  -H "Content-Type: application/json" \
  -d '{"inputs": {"target": "my-api"}}'
```

## When to Use the API vs CLI

| Scenario | Use |
|----------|-----|
| Interactive terminal use | `awf run` / `awf tui` |
| CI/CD pipeline (sequential) | `awf run` |
| External system integration | API (`POST /api/workflows/{scope}/{name}/run`) |
| Long-running workflow monitoring | API (`GET /api/executions/{id}/events`) |
| Parallel execution from multiple clients | API |
| Cancelling a running workflow remotely | API (`DELETE /api/executions/{id}`) |
| Resuming a paused workflow remotely | API (`POST /api/executions/{id}/resume`) |

## Endpoints

### List Available Workflows

```
GET /api/workflows
```

Returns all discoverable workflows (local, global, and from installed packs). Each entry includes `scope` and `workflow` fields to identify the source.

```bash
curl http://localhost:2511/api/workflows
```

**Response — 200 OK:**

```json
[
  {
    "name": "local/deploy-prod",
    "scope": "local",
    "workflow": "deploy-prod"
  },
  {
    "name": "speckit/specify",
    "scope": "speckit",
    "workflow": "specify"
  }
]
```

`scope` values: `env`, `local`, `global`, or the pack vendor name.

### Get Workflow Details

```
GET /api/workflows/{scope}/{name}
```

Returns metadata for a single workflow.

```bash
# Local workflow
curl http://localhost:2511/api/workflows/local/deploy-prod

# Pack workflow
curl http://localhost:2511/api/workflows/speckit/specify
```

**Response — 200 OK:**

```json
{
  "name": "deploy-prod",
  "version": "1.0.0",
  "scope": "local"
}
```

### Validate a Workflow

```
POST /api/workflows/{scope}/{name}/validate
```

Runs `awf validate` logic against the workflow and returns any errors or warnings.

```bash
# Local workflow
curl -X POST http://localhost:2511/api/workflows/local/deploy-prod/validate

# Pack workflow
curl -X POST http://localhost:2511/api/workflows/speckit/specify/validate
```

**Response — 200 OK** when valid; structured error body when validation fails.

### Run a Workflow

```
POST /api/workflows/{scope}/{name}/run
```

Starts a workflow asynchronously. Returns immediately with an execution ID.

**Request:**

```bash
# Local workflow
curl -X POST http://localhost:2511/api/workflows/local/deploy-prod/run \
  -H "Content-Type: application/json" \
  -d '{"inputs": {"env": "prod", "version": "1.2.3"}}'

# Pack workflow
curl -X POST http://localhost:2511/api/workflows/speckit/specify/run \
  -H "Content-Type: application/json" \
  -d '{"inputs": {"target": "my-api"}}'
```

**Response — 202 Accepted:**

```json
{
  "execution_id": "550e8400-e29b-41d4-a716-446655440000"
}
```

Use the returned `execution_id` to monitor progress via SSE or poll for status.

### Pack context for API runs

When `POST /api/workflows/{pack}/{workflow}/run` starts a pack workflow, the execution keeps that pack as its effective context. `call_workflow` can therefore use either a bare helper name from the same pack or an explicit `<pack>/<workflow>` name. Nested calls and `{{.awf.prompts_dir}}` / `{{.awf.scripts_dir}}` resolve using the executing workflow's pack, including project-local overrides.

Example pack layout:

```text
workflows/
  parent.yaml
  helper.yaml
```

`workflows/parent.yaml` can call the sibling workflow without a namespace:

```yaml
name: parent
version: "1.0.0"
states:
  initial: call_helper
  call_helper:
    type: call_workflow
    workflow: helper
    on_success: done
  done:
    type: terminal
    status: success
```

It can also call a workflow through an explicit pack namespace:

```yaml
name: parent
version: "1.0.0"
states:
  initial: call_helper
  call_helper:
    type: call_workflow
    workflow: speckit/helper
    on_success: done
  done:
    type: terminal
    status: success
```

Start either form with the pack-scoped API route:

```bash
curl -X POST http://localhost:2511/api/workflows/speckit/parent/run \
  -H "Content-Type: application/json" \
  -d '{"inputs": {}}'
```

See [Workflow syntax - Pack Workflow Resolution](workflow-syntax.md#pack-workflow-resolution) for resolution order, nested context, and parallel-branch behavior.

### List Active Executions

```
GET /api/executions
```

Returns all currently running or paused executions.

```bash
curl http://localhost:2511/api/executions
```

**Response — 200 OK:**

```json
[
  {
    "id": "550e8400-e29b-41d4-a716-446655440000",
    "workflow": "deploy",
    "status": "running",
    "started_at": "2026-05-17T10:00:00Z"
  }
]
```

### Get Execution Details

```
GET /api/executions/{id}
```

```bash
curl http://localhost:2511/api/executions/550e8400-e29b-41d4-a716-446655440000
```

**Response — 200 OK:**

```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "workflow": "deploy",
  "status": "running",
  "current_step": "build",
  "started_at": "2026-05-17T10:00:00Z"
}
```

When the requested identifier is a stable workflow ID and no live session matches it, the facade-backed status lookup returns the latest persisted attempt in that workflow lineage. A live session always takes precedence. Resumed attempts remain distinct in history even though status follows the stable workflow ID.

### Cancel an Execution

```
DELETE /api/executions/{id}
```

Sends a cancellation signal. The execution stops at the next safe checkpoint.

Cancellation is persisted as a terminal execution outcome and does not create a local timeout. Configure workflow deadlines with the `timeout` field; see [Execution timeouts](timeouts.md).

```bash
curl -X DELETE http://localhost:2511/api/executions/550e8400-e29b-41d4-a716-446655440000
```

**Response — 200 OK** on success; **404** if execution not found.

### Resume a Paused Execution

```
POST /api/executions/{id}/resume
```

Resumes a workflow paused at an interactive breakpoint or after a failure with `continue_on_error`.

```bash
curl -X POST http://localhost:2511/api/executions/550e8400-e29b-41d4-a716-446655440000/resume
```

**Response — 200 OK** on success; **404** if execution not found.

### Stream Execution Events (SSE)

```
GET /api/executions/{id}/events
```

Returns a Server-Sent Events stream for real-time execution progress. The connection stays open until the workflow completes or fails.

```bash
curl -N http://localhost:2511/api/executions/550e8400-e29b-41d4-a716-446655440000/events
```

**Event stream format:**

```
data: {"type":"step.started","step":"build","timestamp":"2026-05-17T10:00:01Z"}

data: {"type":"output.line","step":"build","line":"Compiling...","timestamp":"2026-05-17T10:00:02Z"}

data: {"type":"step.done","step":"build","status":"success","cost_usd":0.0034287,"timestamp":"2026-05-17T10:00:05Z"}

data: {"type":"terminal","status":"success","timestamp":"2026-05-17T10:00:12Z"}
```

#### SSE Event Types

| Type | Emitted when |
|------|-------------|
| `step.started` | A step begins executing |
| `step.done` | A step completes successfully (facade event) |
| `step.failed` | A terminal step failure (facade event; includes retained partial cost when available) |
| `step.completed` | A step finishes (check `exit_code` for outcome) |
| `output.line` | A streaming output line from a running step |
| `workflow.completed` | Workflow reaches a terminal success state |
| `workflow.failed` | Workflow reaches a terminal failure state |
| `input.required` | Workflow is paused waiting for user input |

The facade event types (`step.done`, `step.failed`, `output.line`, `terminal`) are canonical. Legacy `step.completed` events remain for backward compatibility; use the event type or `status` to classify the outcome rather than assuming every terminal step is successful.

Each event is a JSON object with at minimum `type` and `timestamp` fields. Step events include `step` (state name). Completion and failure step frames preserve cost presence: explicit provider-reported zero is `"cost_usd": 0`, while unavailable pricing omits the key. Failed frames can retain partial provider cost. Step frames do not include the provider-reported `Model`; read it from persisted workflow state instead. `step.completed` includes `exit_code`. `input.required` includes `prompt` with the text shown to the user.

**`input.required` example:**

```
data: {"type":"input.required","prompt":"Enter the deployment target:","timestamp":"2026-05-17T10:00:08Z"}
```

Clients receiving `input.required` should display the `prompt` to the user and submit the response via `POST /api/executions/{id}/respond` with a `response.value` body. The response route is session-scoped and returns `204 No Content` when accepted.

## Interactive conversations over HTTP

Use the execution ID as the conversation boundary. Start a workflow whose agent step has `mode: conversation`, subscribe to that execution's SSE stream, and send replies to the same execution ID.

```yaml
name: http-chat
version: "1.0.0"
states:
  initial: chat
  chat:
    type: agent
    provider: opencode
    mode: conversation
    prompt: "Start the conversation."
    conversation: {}
    on_success: done
  done:
    type: terminal
    status: success
```

1. Start the workflow and retain `execution_id`:

   ```bash
   curl -X POST http://localhost:2511/api/workflows/local/http-chat/run \
     -H "Content-Type: application/json" \
     -d '{"inputs": {}}'
   ```

2. Subscribe to `GET /api/executions/{id}/events`. The stream emits `input.required` while the conversation waits for a reply and `workflow.completed` when an empty reply ends the conversation.

3. Send the reply to the same execution:

   ```bash
   curl -X POST http://localhost:2511/api/executions/550e8400-e29b-41d4-a716-446655440000/respond \
     -H "Content-Type: application/json" \
     -d '{"response":{"prompt_id":"","value":"Continue with the deployment."}}'
   ```

   A successful response is `204 No Content`. Send `value: ""` to exit interactive conversation mode.

4. Use `GET /api/executions/{id}` to inspect the execution status. Never reuse a response across execution IDs; each HTTP session has its own input capability and provider session.

The HTTP adapter supplies a non-blocking, unbound preflight capability so session-backed conversation workflows pass validation. It does not bind stdin. If code attempts an HTTP input read without an execution-scoped response, AWF returns an explicit error instead of blocking or returning empty input. Responses are valid only for the execution ID that issued `input.required`.

### Respond to input or get the terminal result

```
POST /api/executions/{id}/respond
```

With no request body, blocks until the execution reaches a terminal state, then returns the final `terminal` event as a JSON response. Use this form for clients that cannot consume SSE. For an interactive conversation, send a JSON `response` body as described above; the server delivers it to the matching session and returns `204 No Content`.

```bash
curl -X POST http://localhost:2511/api/executions/550e8400-e29b-41d4-a716-446655440000/respond
```

**Response — 200 OK** (workflow succeeded):

```json
{"type":"terminal","status":"success","timestamp":"2026-05-17T10:00:12Z"}
```

**Response — 200 OK** (workflow failed — check `status` field):

```json
{"type":"terminal","status":"failed","timestamp":"2026-05-17T10:00:12Z"}
```

**Response — 404** if execution not found.

### List Execution History

```
GET /api/history
```

Lists past (completed) executions. Supports filtering.

| Query parameter | Description |
|----------------|-------------|
| `workflow` | Filter by workflow name |
| `status` | Filter by status (`success`, `failed`, `interrupted`) |
| `since` | Start date filter (ISO 8601, e.g. `2026-05-01T00:00:00Z`) |
| `until` | End date filter (ISO 8601) |

```bash
# All history
curl http://localhost:2511/api/history

# Filter by workflow and status
curl "http://localhost:2511/api/history?workflow=deploy&status=failed"

# Date range
curl "http://localhost:2511/api/history?since=2026-05-01T00:00:00Z&until=2026-05-17T23:59:59Z"
```

**Response — 200 OK:**

```json
[
  {
    "id": "550e8400-e29b-41d4-a716-446655440000",
    "workflow": "deploy",
    "status": "success",
    "started_at": "2026-05-17T10:00:00Z",
    "completed_at": "2026-05-17T10:00:12Z",
    "duration_ms": 12000
  }
]
```

### Execution Statistics

```
GET /api/history/stats
```

Returns aggregate execution statistics.

```bash
curl http://localhost:2511/api/history/stats
```

**Response — 200 OK:**

```json
{
  "total": 42,
  "success": 38,
  "failed": 3,
  "interrupted": 1
}
```

## Error Responses

Errors follow RFC 7807 (Problem Details). All error responses include `status`, `title`, and `detail` fields.

```json
{
  "status": 404,
  "title": "Not Found",
  "detail": "execution 550e8400 not found"
}
```

## Common Patterns

### Fire and Monitor

Start a workflow and stream its events until completion:

```bash
# Start a local workflow
EXEC_ID=$(curl -s -X POST http://localhost:2511/api/workflows/local/deploy/run \
  -H "Content-Type: application/json" \
  -d '{"inputs": {"env": "prod"}}' | jq -r .execution_id)

# Stream events
curl -N "http://localhost:2511/api/executions/$EXEC_ID/events"
```

### Poll for Completion

For clients without SSE support, poll execution status:

```bash
EXEC_ID="550e8400-e29b-41d4-a716-446655440000"

while true; do
  STATUS=$(curl -s "http://localhost:2511/api/executions/$EXEC_ID" | jq -r .status)
  echo "Status: $STATUS"
  [ "$STATUS" = "success" ] || [ "$STATUS" = "failed" ] && break
  sleep 2
done
```

## Architecture Notes

The API adapter lives at `internal/interfaces/api/` and imports nothing from `internal/infrastructure/`. All four interface entry points (CLI, TUI, HTTP, ACP) call `WorkflowFacade` methods (`Run`, `Validate`, `List`, `History`) instead of calling application services directly. The SSE handler and `respond` handler consume the `WorkflowFacade.Run` event channel and emit typed facade events, replacing the previous polling model. Built with Huma v2 (OpenAPI 3.1 generation) and chi v5 (routing). The default port 2511 is fixed; use `--port` to override.

**Details**: [CLI Commands - awf serve](cli-commands.md#awf-serve) | [Architecture](architecture.md)
