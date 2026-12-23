# Agent Conversation Mode

Two approaches to multi-turn agent conversations: interactive user-driven loops and cross-step session tracking.

Conversation turns have no AWF-owned deadline unless `timeout` is explicitly set. Parent cancellation still ends an interactive conversation.

## Overview

### Interactive Conversation (mode: conversation)

`mode: conversation` starts a live, interactive session in the terminal:

1. AWF sends `prompt` as the first user message
2. Agent responds
3. AWF publishes and displays the response, then prints `> ` and reads user input from stdin
4. Repeat until user sends an empty line (or EOF)

AWF always displays the assistant response before the next input prompt. Interactive input remains available when conversation recording is absent or its event subscription closes.

```yaml
chat:
  type: agent
  provider: claude
  mode: conversation
  system_prompt: "You are a helpful assistant."
  prompt: "Hello! How can I help you today?"
  on_success: done
```

> **Terminal or HTTP session required.** Terminal runs read replies from stdin. HTTP-served runs use the execution's SSE stream and `/respond` route; they do not read server stdin. For the HTTP request sequence, see [HTTP interactive conversations](api.md#interactive-conversations-over-http). Use sequential agent steps with `continue_from` for automation that does not have an interactive client.

### Cross-Step Session Tracking

Any agent step can enable session tracking by adding `conversation: {}`. This records the session so a downstream step can resume it with `continue_from`.

```yaml
initial_review:
  type: agent
  provider: claude
  prompt: "Review this code: {{.inputs.code}}"
  conversation: {}         # enables session tracking
  on_success: deep_review

deep_review:
  type: agent
  provider: claude
  prompt: "Now focus on security issues."
  conversation:
    continue_from: initial_review   # resumes initial_review's session
  on_success: done
```

## Basic Syntax

### Interactive Mode

```yaml
name: interactive-chat
version: "1.0.0"

states:
  initial: chat

  chat:
    type: agent
    provider: claude
    mode: conversation
    system_prompt: |
      You are a code reviewer. Answer questions about the codebase.
    prompt: |
      I'm ready to review. What would you like to discuss?
    options:
      model: claude-sonnet-4-20250514
    on_success: done

  done:
    type: terminal
```

```bash
awf run interactive-chat
# Agent response appears before the input prompt
# > [user types message]
# Agent response appears before the next input prompt
# > [empty line exits]
```

### Session Tracking and Resume

```yaml
name: two-phase-review
version: "1.0.0"

inputs:
  - name: code
    type: string
    required: true

states:
  initial: initial_review

  initial_review:
    type: agent
    provider: claude
    system_prompt: "You are a code reviewer."
    prompt: "Review: {{.inputs.code}}"
    conversation: {}         # track session for downstream resume
    on_success: deep_review

  deep_review:
    type: agent
    provider: claude
    prompt: "Focus on security issues in depth."
    conversation:
      continue_from: initial_review
    on_success: done

  done:
    type: terminal
```

## Configuration

### Step-Level Options

| Option | Type | Required | Default | Description |
|--------|------|----------|---------|-------------|
| `type` | string | Yes | - | Must be `agent` |
| `mode` | string | No | `single` | Set to `conversation` for interactive terminal session |
| `provider` | string | Yes | - | Agent provider: `claude`, `codex`, `gemini`, `mistral_vibe`, `opencode`, `pi`, `openai_compatible`, `github_copilot` |
| `dir` | string | No | - | Working directory for the provider CLI. Supports the same interpolation as `command`; the resolved directory must exist. See [Agent Steps - Working directory](agent-steps.md#working-directory). |
| `system_prompt` | string | No | - | System message preserved across turns |
| `prompt` | string | Yes | - | First user message sent to agent |
| `options` | map | No | - | Provider-specific options |
| `timeout` | int/string | No | omitted | Optional timeout per turn — seconds (`120`) or Go duration (`"2m"`). `0` disables only the turn-local deadline. See [Execution timeouts](timeouts.md). |
| `on_success` | string | Yes | - | Next state on conversation exit |
| `on_failure` | string | No | - | Next state on error |

Resolve every string in `options`, including nested maps and lists, with the same interpolation context as single-turn agent steps. This applies to OpenCode options such as `files` and nested `permissions` rules.

### Conversation Configuration

```yaml
conversation:
  continue_from: previous_step     # Resume session from another step (optional)
```

| Option | Type | Description |
|--------|------|-------------|
| `continue_from` | string | Step name to resume session from. Validated at `awf validate` time. |
| `session` | string | Seed the step with a provider session ID. Interpolated at runtime; use only when `continue_from` is empty. |

#### continue_from

Resume the session (SessionID or Turns) from a previously executed agent step. The target step must exist in the same workflow and must have completed with a non-empty session.

```yaml
conversation:
  continue_from: initial_review
```

- Static step-name validation at `awf validate` time
- CLI providers resume via SessionID; `openai_compatible` resumes via Turns list
- Missing step, nil state, or empty session produces a clear error
- Any agent step is a valid resume source when it has `conversation: {}` or `mode: conversation`

#### Seed a session

Use `session` to start a conversation on a session ID obtained outside the current workflow run, including from another machine:

```yaml
name: continue-external-session
inputs:
  - name: session_id
    type: string
    required: true

states:
  initial: follow_up

  follow_up:
    type: agent
    provider: claude
    prompt: "Continue the discussion with the requested follow-up."
    conversation:
      session: "{{.inputs.session_id}}"
    on_success: done

  done:
    type: terminal
    status: success
```

- Resolve the value with the same template interpreter as `prompt`; both `{{.inputs.session_id}}` and `{{inputs.session_id}}` work.
- If the value is empty or resolves to empty, start a new session.
- The seeded state has the `SessionID` and no turns or token counts. The provider decides whether an unknown or expired ID fails or creates an empty session.
- Do not set `session` with `continue_from`; `awf validate` rejects both and names the step because they select different starting states.
- Providers that resume from turns alone cannot use a seed. `openai_compatible` rejects it with the step name because it ignores `SessionID` and resumes only from `Turns`.

Use a template without the leading dot when that matches an existing prompt convention:

```yaml
conversation:
  session: "{{inputs.session_id}}"
```

#### Fork an OpenCode session on resume

Set `options.fork: true` on the resumed step to compare or retry a turn without appending to the source session:

```yaml
name: opencode-review-fork
version: "1.0.0"

states:
  initial: initial_review
  initial_review:
    type: agent
    provider: opencode
    prompt: "Review the implementation."
    conversation: {}
    on_success: retry_review

  retry_review:
    type: agent
    provider: opencode
    prompt: "Retry the review with a stricter focus on error handling."
    options:
      fork: true
    conversation:
      continue_from: initial_review
    on_success: done

  done:
    type: terminal
    status: success
```

The option is provider-specific. `fork: false` or an omitted option continues in the existing OpenCode session.

## How It Works

### Interactive Mode

```
+--------------------------------------------------+
|          Interactive Conversation Loop            |
+--------------------------------------------------+
|                                                  |
|  AWF sends `prompt` as first user message        |
|  Agent responds                                  |
|                                                  |
|  Loop:                                           |
|    AWF prints "> " and reads stdin               |
|    Empty line or EOF -> exit (StopReasonUserExit)|
|    AWF sends user input to agent                 |
|    Agent responds                                |
|    Repeat                                        |
|                                                  |
+--------------------------------------------------+
```

**Key points:**
- `prompt` is the first user message, not repeated each turn
- Subsequent turns are driven by user input
- Empty line exits cleanly with `StopReasonUserExit`

### Session Resume

CLI providers persist sessions across turns. `SessionID` is extracted from provider NDJSON output and passed back via native resume flags:

- **Claude**: `-r <session_id>` flag; session ID from NDJSON stream
- **Codex**: `resume <thread_id>` subcommand; `thread_id` from `type: "thread.started"` NDJSON event
- **Gemini**: `--resume <session_id>` flag; `session_id` from `type: "init"` NDJSON event
- **Mistral Vibe**: native resume handling through the `vibe` CLI provider; session ID is extracted from provider output when emitted
- **OpenCode**: `-s <sessionID>` flag; `sessionID` from `type: "step_start"` NDJSON event; falls back to `-c` when extraction fails but prior turns exist. With `options.fork: true`, AWF adds `--fork` before `-s` so the resumed turn starts a new branch. No fork flag is added when there is no session to resume.
- **openai_compatible**: Resumes via Turns list (HTTP-level multi-turn history)
- **github_copilot**: `--resume=<session-id>` flag; session ID from JSONL stream
- **pi**: `--session <id>` flag; session ID from the leading `session` record. If extraction fails, pi starts a new session; AWF does not use `--continue`.

## Accessing Conversation State

After execution, conversation state is available in step state:

```yaml
show_result:
  type: step
  command: |
    echo "Final response: {{.states.review.Output}}"
  on_success: done
```

Use `{{.states.review.SessionID}}` to expose the provider session ID to a later
step. The value is empty when the source step has no conversation.

```yaml
record_session:
  type: step
  command: echo "session={{.states.review.SessionID}}" >> run.log
  on_success: done
```

### State Structure

```yaml
states:
  review:
    Output: "Final response text..."
    SessionID: "sess_abc123"
    Status: completed
    Conversation:
      SessionID: "sess_abc123"
      Turns:
        - Role: system
          Content: "You are a code reviewer..."
          Tokens: 50
        - Role: user
          Content: "Review this code..."
          Tokens: 500
        - Role: assistant
          Content: "Here are my findings..."
          Tokens: 800
    TokensUsed: 1350
    Model: claude-sonnet-4-20250514
    CostUSD: 0.0034287
```

`Model` is the provider-reported model for the current conversation invocation. It is empty when the provider does not report one and is omitted from serialized JSON state in that case. AWF persists it for interactive and resumable conversation steps as well as ordinary agent steps, but does not expose it through workflow template interpolation.

`CostUSD` for a conversation step is the aggregate cost of turns executed during the current invocation. A resumed conversation does not inherit cost from historical turns. If the provider reports no price, the template value is `0`; serialized state and events omit `cost_usd`. If the provider explicitly reports zero, serialized state and events include `cost_usd: 0`.

Conversation and resumable agent invocations also project presence-aware detailed token usage onto their `agent.call` span. AWF merges known fields across tool-call turns, preserves explicit zero counts, and marks tokenizer-derived counts as estimated. The detailed record remains telemetry-only; use the compatible state fields above for workflow interpolation. See [Tracing - Agent-call telemetry](tracing.md#agent-call-telemetry).

## Examples

### Interactive Code Review

```yaml
name: code-review-session
version: "1.0.0"

inputs:
  - name: code
    type: string
    required: true

states:
  initial: review

  review:
    type: agent
    provider: claude
    mode: conversation
    system_prompt: |
      You are a code reviewer. Answer questions about the code.
      Be concise and point to specific line numbers.
    prompt: |
      Here is the code to review:
      {{.inputs.code}}

      What issues do you see?
    options:
      model: claude-sonnet-4-20250514
    on_success: done

  done:
    type: terminal
```

### Automated Two-Phase Analysis

```yaml
name: two-phase-analysis
version: "1.0.0"

inputs:
  - name: code
    type: string
    required: true

states:
  initial: initial_review

  initial_review:
    type: agent
    provider: claude
    system_prompt: "You are a code reviewer."
    prompt: "Review: {{.inputs.code}}"
    conversation: {}
    on_success: security_review

  security_review:
    type: agent
    provider: claude
    prompt: "Based on the previous review, identify all security vulnerabilities."
    conversation:
      continue_from: initial_review
    on_success: done

  done:
    type: terminal
```

## Breaking Changes from Automated Loop Model

The following fields were removed. YAML parsing rejects them with actionable errors:

| Removed Field | Replacement |
|---------------|-------------|
| `max_turns` | Remove — interactive mode exits on empty line |
| `max_context_tokens` | Remove — context window management is gone |
| `strategy` | Remove — `sliding_window` no longer exists |
| `stop_condition` | Remove — user drives exit interactively |
| `inject_context` | Remove — interactive mode takes user input each turn |

Also removed: `initial_prompt` on agent steps. Use `prompt` for the first user message.

**Migration for automated pipelines**: Replace automated-loop workflows with sequential agent steps using `conversation: {}` on the first step and `continue_from` on subsequent steps.

## Troubleshooting

### "unknown field" errors for removed fields

**Problem**: YAML parsing fails with errors about `max_turns`, `strategy`, `stop_condition`, etc.

**Fix**: Remove those fields. See [Breaking Changes](#breaking-changes-from-automated-loop-model) for the full list.

### Session not found with continue_from

**Problem**: `continue_from` fails with "missing step" or "empty session"

**Check**:
1. Source step name matches exactly — validated at `awf validate`
2. Source step has `conversation: {}` or `mode: conversation`
3. Source step completed successfully before the resume step ran

### Interactive mode hangs in CI

**Problem**: Workflow blocks waiting for user input

**Cause**: A terminal conversation reads from stdin, while an HTTP conversation requires a response posted to the matching execution ID. An unbound HTTP input read is rejected rather than waiting.

**Fix**: For HTTP clients, consume `input.required` from the execution's SSE stream and POST the reply to `/api/executions/{id}/respond`. For non-interactive pipelines, use sequential agent steps with `continue_from`.

## See Also

- [Agent Steps Guide](agent-steps.md) - Single-turn and multi-step agent execution
- [Workflow Syntax Reference](workflow-syntax.md#agent-state) - Complete agent options
- [Interpolation Reference](interpolation.md) - Variable interpolation
