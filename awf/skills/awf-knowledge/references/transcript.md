# Agent Exchange Transcript

## Overview

AWF records a canonical, append-only JSONL transcript of every agent step execution when transcript storage is available. Each run produces a single file containing all user messages, assistant responses, tool calls, and tool results in chronological order. Transcript setup is best effort: if a recorder cannot be initialized, continue the workflow without persisted transcript events.

- Automatic — no configuration required; enabled for `awf run` and `awf resume` executions
- Provider-agnostic — normalises Claude, Gemini, Codex, Copilot, and OpenAI-compatible output into a unified schema
- Replayable — one file per run ID; reader replays events in order
- Linked — `call_workflow` sub-executions have their own transcript file and run ID; the parent records the child call outcome and links it by run ID

### Conversation turns and tool calls

Conversation and resumable agent calls pass the same execution recorder through every turn. Tool calls are therefore retained in chronological order with their matching results; a later turn does not replace or detach the earlier turn's records.

```yaml
chat:
  type: agent
  provider: openai_compatible
  mode: conversation
  prompt: "Start the review."
  conversation: {}
  mcp_proxy:
    enabled: true
    allowed_tools: [read, grep]
  on_success: done
```

Inspect all turns, including tool calls made after an HTTP `/respond` request:

```bash
jq 'select(.role == "assistant" or .role == "tool") | {role, content}' \
  storage/transcripts/<run-id>.jsonl
```

The recorder belongs to the execution, not the shared HTTP server. Each child execution receives and closes its own recorder; concurrent server runs never share recorder state. Cancellation closes the recorder and tool proxy during execution cleanup; the run status preserves cancellation rather than being replaced by a generic cleanup error.

## Linked child workflow transcripts

`call_workflow` writes the child exchange to the child run's transcript and emits a child-call completion event in the parent transcript. The parent event includes the child run ID and final outcome, including the error for a failed call. Emit the failed completion even when the child fails structurally before its first step, such as during workflow loading or setup. Use the parent transcript to see the call from the caller's perspective and the child transcript for its detailed exchange.

```yaml
# parent.yaml
name: parent
states:
  initial: call_child
  call_child:
    type: call_workflow
    workflow: child
    on_success: done
    on_failure: recovered
  recovered:
    type: terminal
    status: success
  done:
    type: terminal
    status: success
```

```yaml
# child.yaml
name: child
states:
  initial: fail
  fail:
    type: terminal
    status: failure
```

After running `parent.yaml`, inspect both `storage/transcripts/<parent-run-id>.jsonl` and `storage/transcripts/<child-run-id>.jsonl`. Join the parent call-completion event to the child file through the recorded child run ID; do not expect child events to be appended to the parent file.

## File Location

```
storage/transcripts/<run-id>.jsonl
```

- `<run-id>` is a unique identifier generated per run or resume attempt
- Path is relative to the working directory where AWF was invoked
- Each line is a self-contained JSON object (an `Event`)

## JSONL Schema

### Event envelope

Each line in the file is an `Event`:

```json
{
  "role": "assistant",
  "content": [...],
  "run_id": "abc123",
  "metadata": {
    "step": "analyze",
    "provider": "claude"
  }
}
```

| Field | Type | Description |
|-------|------|-------------|
| `role` | string | `user`, `assistant`, or `tool` |
| `content` | array | Ordered list of `ContentBlock` objects |
| `run_id` | string | Unique run identifier; same value across all events in one file |
| `metadata` | object | Step name, provider, and other execution context |

Agent-step metadata uses resolved option values for fields it records. The provider-reported `Model` field is persisted in workflow step state, but is not included in transcript payloads yet.

### ContentBlock types

Each element of `content` is one of:

| `type` | Role | Fields | Description |
|---------|------|--------|-------------|
| `text` | any | `text` string | Plain text output |
| `tool_use` | assistant | `tool_use_id`, `name`, `input` object | Tool invocation by the agent |
| `tool_result` | tool | `tool_use_id`, `content` string | Result returned by the tool |
| `thinking` | assistant | `thinking` string | Extended thinking block (Claude) |
| `error` | any | `message` string | Execution error captured in-band |

#### text block

```json
{"type": "text", "text": "The analysis is complete."}
```

#### tool_use block

```json
{
  "type": "tool_use",
  "tool_use_id": "toolu_01",
  "name": "bash",
  "input": {"command": "make test"}
}
```

#### tool_result block

```json
{
  "type": "tool_result",
  "tool_use_id": "toolu_01",
  "content": "All 42 tests passed."
}
```

#### thinking block

```json
{"type": "thinking", "thinking": "I need to check the dependencies first..."}
```

#### error block

```json
{"type": "error", "message": "provider timeout after 120s"}
```

## Step completion payload

`step.completed` and `step.failed` transcript events preserve provider-reported cost presence:

```json
{
  "event": "step.completed",
  "step": "review",
  "payload": {
    "kind": "agent",
    "cost_usd": 0.0034287
  }
}
```

Use `cost_usd` for the step's provider charge in USD. An explicit provider-reported zero serializes as `"cost_usd": 0`; unavailable pricing omits the key. Failed steps can include a cost when the provider emitted partial usage before failing. Do not infer a price from token counts.

For a conversation step, the cost is the sum of newly executed turns in that invocation. Do not carry historical session cost into a later resumed invocation.

## Querying with jq

```bash
# All assistant text blocks from a run
jq 'select(.role == "assistant") | .content[] | select(.type == "text") | .text' \
  storage/transcripts/<run-id>.jsonl

# All tool calls
jq 'select(.role == "assistant") | .content[] | select(.type == "tool_use") | {name, input}' \
  storage/transcripts/<run-id>.jsonl

# Tool results
jq 'select(.role == "tool") | .content[] | select(.type == "tool_result") | .content' \
  storage/transcripts/<run-id>.jsonl

# Errors in a run
jq 'select(.content[].type == "error") | .content[] | select(.type == "error") | .message' \
  storage/transcripts/<run-id>.jsonl

# Step-by-step summary
jq '{role, step: .metadata.step, provider: .metadata.provider}' \
  storage/transcripts/<run-id>.jsonl
```

## Architecture

The transcript system follows hexagonal architecture:

- **Domain**: `ContentBlock` union type (`internal/domain/transcript/content.go`); `Event` envelope (`internal/domain/transcript/event.go`)
- **Port**: `Recorder` interface (`Emit` / `Close`); `AgentOutputNormalizer` for provider translation
- **Infrastructure**: `JSONLRecorder` writes atomic-append JSONL per run; `FanoutRecorder` multiplexes to N backends; `Reader` replays events
- **Wiring**: CLI constructs one recorder per execution via `BuildTranscriptRecorder`; inject it into `ExecutionService`, the tool proxy, and sub-workflow executor. Child recorders are closed with their child execution, while the parent recorder receives the child-call completion event.

Provider normalisers translate raw CLI output (Claude, Gemini, Codex, Copilot, OpenAI-compatible JSONL envelopes) into `ContentBlock` slices before writing.

## Relation to Audit Trail

The transcript and audit trail serve different purposes:

| | Audit Trail | Transcript |
|-|-------------|------------|
| Location | `$XDG_DATA_HOME/awf/audit.jsonl` | `storage/transcripts/<run-id>.jsonl` |
| Granularity | Workflow-level (started/completed) | Step-level (every message and tool call) |
| Content | Timing, exit code, masked inputs | Full agent exchange content |
| Configurable | Yes (`AWF_AUDIT_LOG`) | No (enabled by default; unavailable storage does not fail execution) |

See [Audit Trail Reference](audit-trail.md) for workflow-level execution history.

Resumed attempts use the same transcript setup as new runs and write their own attempt file keyed by the new run ID. Join the transcript's run ID to history, then use the audit/event/span correlation tuple to relate the attempt to its workflow lineage and resume parent. Nested workflows write separate child files and expose the child run ID and failed outcome in the parent transcript; this lineage remains isolated across concurrent server executions.
