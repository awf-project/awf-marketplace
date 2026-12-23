# Agent Steps Reference

Invoke AI agents (Claude, Codex, Gemini, Mistral Vibe, OpenCode, pi, OpenAI-Compatible, GitHub Copilot) in workflows with structured prompts and response parsing.

Run and resume preflight validates agent templates and provider readiness before execution. Readiness checks do not invoke a billable model request. Provider failures must be explicit, fail closed, and redact credentials from diagnostics.

Agent execution deadlines are opt-in. Omit `timeout` to inherit the caller context, use `timeout: 0` to disable only the agent-local deadline, or set a positive seconds/duration value. Parent cancellation and deadlines always win; see [Execution timeouts](timeouts.md).

## Overview

Agent steps integrate AI tools into AWF workflows. Define prompts as templates that get interpolated with workflow context and executed through provider-specific CLIs or direct HTTP APIs.

**Features:**
- Non-interactive execution for CI/CD automation
- **Output formatting** — strip markdown code fences and validate JSON with `output_format`
- **External prompt files** — load prompts from `.md` files with template interpolation
- **Conversation mode** for interactive user-driven sessions and cross-step session tracking
- Multi-turn conversations via state passing (legacy)
- Automatic JSON response parsing
- Token usage tracking
- Provider-reported step cost tracking

## Basic Usage

```yaml
states:
  initial: analyze

  analyze:
    type: agent
    provider: claude
    prompt: "Analyze this code: {{.inputs.code}}"
    on_success: done

  done:
    type: terminal
```

```bash
awf run workflow --input code="$(cat main.py)"
```

## Working Directory

Set `dir` when a provider must resolve a project from a specific checkout or workspace. AWF resolves the value with the same interpolation as `command`, including environment variables, state outputs, and AWF path variables. CLI providers start in that directory.

```yaml
review:
  type: agent
  provider: opencode
  dir: "{{.states.fetch.Output}}/work"
  prompt_file: prompts/review.md
  on_success: done
```

Rules:

- Apply `dir` to single-turn and `mode: conversation` agent steps.
- Resolve `dir` before the provider starts. A missing directory fails the step at startup, like a shell step.
- Treat `dir` as authoritative. It overrides the internal `options.working_dir` channel; do not use that option to override a step's `dir`.
- For OpenCode with `mcp_proxy`, write the workspace configuration in this same directory so the provider sees the step's project context and local agent instructions.

CLI providers use this directory to discover project files such as `AGENTS.md` and provider-specific skills.

## Providers

### Claude (Anthropic)

```yaml
analyze:
  type: agent
  provider: claude
  prompt: "Code review: {{.inputs.file_content}}"
  options:
    model: sonnet                          # sonnet, opus, haiku, or full model ID
    allowed_tools: "Read,Grep,Glob,Edit"   # Claude CLI tools to enable
    dangerously_skip_permissions: true     # Skip permission prompts (for automation)
  timeout: 120
  on_success: next
```

**Claude Options:**
| Option | Type | Description |
|--------|------|-------------|
| `model` | string | Model alias (sonnet, opus, haiku) or full ID |
| `allowed_tools` | string | Comma-separated Claude CLI tools to enable |
| `dangerously_skip_permissions` | bool | Skip interactive permission prompts |

> **Breaking Change**: All provider option keys use snake_case. camelCase keys (e.g., `allowedTools`, `dangerouslySkipPermissions`) are silently ignored — they will not produce an error but will have no effect.

> `temperature` and `max_tokens` are **not forwarded** to the Claude CLI.

> AWF always passes `--output-format stream-json --verbose` to the Claude CLI. Text extraction from the NDJSON stream is unconditional: regardless of `output_format`, clean text is always extracted before any downstream processing. When `output_format: json` is set, `result.Response` is additionally populated with the parsed result event. This means `output_format: json` works correctly even when lifecycle hooks (e.g. claude-mem, superpowers, zpm SessionStart events) inject extra NDJSON events ahead of the result. Malformed or absent NDJSON gracefully results in a nil `Response` (no error returned).

### Codex (OpenAI)

```yaml
generate:
  type: agent
  provider: codex
  prompt: "Generate function: {{.inputs.requirement}}"
  options:
    model: codex-mini                      # Model flag (--model)
    sandbox: workspace-write                # Maps to --sandbox workspace-write
  timeout: 60
  on_success: next
```

Use the legacy unrestricted mode only when you intentionally want to disable Codex's sandbox and approvals:

```yaml
options:
  dangerously_skip_permissions: true     # Maps to --yolo; do not combine with sandbox
```

**Codex Options:**
| Option | Type | Description |
|--------|------|-------------|
| `model` | string | Model to use (passed as `--model` flag) |
| `sandbox` | string | Sandbox mode: `read-only`, `workspace-write`, or `danger-full-access` (passed as `--sandbox` to `codex exec`) |
| `dangerously_skip_permissions` | bool | Skip permission prompts (maps to `--yolo`) |

`sandbox` defaults to Codex's read-only sandbox when omitted. Use `workspace-write` for automated steps that need to edit the working directory while retaining Codex's sandbox restrictions; use `danger-full-access` only when unrestricted access is required. AWF rejects unknown values, rejects `sandbox` together with `dangerously_skip_permissions`, and rejects any `sandbox` value other than `read-only` when `mcp_proxy.intercept_builtins` is enabled. The option is placed immediately after `exec`, before any Codex subcommand or prompt.

**Authentication and readiness:**
- The `codex` CLI must be installed and authenticated before execution.
- AWF checks `codex login status` during run/resume preflight. It accepts the exact authenticated status line from either stdout or stderr and tolerates accompanying warnings on either stream.
- API-key authentication is valid. AWF rejects a failed status command, malformed status output, or contradictory authenticated and unauthenticated statuses.
- Readiness failures occur before provider execution and do not consume conversation input or create an audit start event. See [Validation - Execution Preflight](validation.md#execution-preflight).

> `temperature` and `max_tokens` are **not forwarded** to the Codex CLI.

> **Breaking Change**: AWF now invokes Codex using the `exec --json <prompt>` subcommand (previously `--prompt <prompt> --quiet`). The `quiet` option has been removed from the Codex provider. Conversation resume uses `codex resume <id> --json` (previously `--prompt`). These are CLI-level implementation details — workflow YAML is unchanged.

> **F103 Output Parity**: AWF extracts assistant text from the Codex NDJSON stream unconditionally. `state.Output` contains the extracted assistant text — not raw JSON envelopes. This matches Claude, Gemini, and OpenCode behavior. `state.Response` is populated heuristically if the extracted text is valid JSON.

### Gemini (Google)

```yaml
summarize:
  type: agent
  provider: gemini
  prompt: "Summarize: {{.inputs.text}}"
  options:
    model: gemini-pro
    dangerously_skip_permissions: true     # Maps to --approval-mode=yolo
  timeout: 60
  on_success: next
```

**Gemini Options:**
| Option | Type | Description |
|--------|------|-------------|
| `model` | string | Model identifier |
| `dangerously_skip_permissions` | bool | Skip permission prompts (maps to `--approval-mode=yolo`) |

> `temperature` and `max_tokens` are **not forwarded** to the Gemini CLI.

> When `output_format: json` is set, AWF passes `--output-format stream-json` to the Gemini CLI to enable streaming JSON output capture. Text extraction from the NDJSON stream is unconditional: clean text is always extracted regardless of `output_format`, so `output_format: json` works correctly even when lifecycle hooks inject extra NDJSON events (e.g. SessionStart) ahead of the result.

### OpenCode

```yaml
refactor:
  type: agent
  provider: opencode
  prompt: "Refactor: {{.inputs.code}}"
  options:
    model: anthropic/claude-sonnet-4-5    # Optional: model identifier
    agent: plan                            # Optional: OpenCode agent
    files:
      - "{{.inputs.workdir}}/review.diff" # Attach up to 100 files
    archived: true                         # Keep scripted sessions out of the session list
  timeout: 120
  on_success: next
```

**OpenCode Options:**
| Option | Type | Description |
|--------|------|-------------|
| `model` | string | Model identifier (passed as `--model` flag) |
| `agent` | string | OpenCode agent (passed as `--agent`); required when `permissions` is set |
| `files` | list of strings | Files attached with `--file=<path>`; maximum 100 entries |
| `archived` | bool | Pass `--archived` so the scripted session is omitted from OpenCode's session list |
| `fork` | bool | On session resume, pass `--fork` before `-s <sessionID>` to branch instead of appending to the existing session; ignored when no session is available |
| `permissions` | `deny`/`allow` string or ordered list | OpenCode permission rules; see below |

Use `permissions` to restrict tools for this step. A single action (`permissions: deny`) applies to every tool. For ordered rules, use a list of one-key mappings: OpenCode applies the last matching rule, and YAML mappings do not preserve the order needed for this behavior. The rules are applied globally and to the selected `agent`, so `agent` is required. AWF runs `opencode run --standalone` when permissions are configured so the step's `OPENCODE_CONFIG_CONTENT` is read instead of using a shared background server.

```yaml
review:
  type: agent
  provider: opencode
  prompt: "Review the attached diff."
  options:
    agent: plan
    files: ["{{.inputs.workdir}}/review.diff"]
    archived: true
    permissions:
      - "*": deny
      - read: allow
      - grep: allow
      - bash:
          - "*": deny
          - "git status": allow
  on_success: done
```

The prompt is passed after `--`, so a prompt beginning with `-` is treated as text. `system_prompt` and a resolved `role` are inlined into the first OpenCode message, including single-turn steps. Conversation steps resolve their agent options with the same interpolation as single-turn steps. Do not expect Claude Code options such as `framework`, `verbose`, or `output_dir` to become OpenCode CLI flags; AWF leaves them out of the provider command. `verbose` must be a boolean and `output_dir` a string when supplied, but neither changes OpenCode invocation.

Set `fork: true` when a resumed OpenCode step should start a new branch so the prior attempt remains independently comparable or retryable. AWF adds `--fork` only when it also has a session ID to resume; `fork: false` and an omitted option append to the existing session as usual.

> OpenCode format mapping: `output_format: text` or `default` maps to `--format default`; all other values (including when `output_format` is omitted) map to `--format json`. `temperature` and `max_tokens` are not forwarded. Text extraction from the NDJSON stream is unconditional: clean text is always extracted regardless of `output_format`, so `output_format: json` works correctly even when lifecycle hooks inject extra NDJSON events (e.g. SessionStart) ahead of the result.

#### OpenCode authentication

Before running an OpenCode agent, AWF checks authentication without starting a model:

1. Run `opencode auth list --format json` and accept the provider as ready when the JSON contains one or more stored connections.
2. If the CLI rejects `--format`, fall back to parsing the legacy text output and its credential count.
3. Treat malformed output, an unauthenticated result, or a failed command as not ready.

Readiness failures stop `awf run` or `awf resume` before provider execution, stdin consumption, state mutation, or an audit start event. Authenticate OpenCode first, then run a workflow such as:

```yaml
name: opencode-review
version: "1.0.0"
inputs:
  - name: path
    type: string
    required: true
states:
  initial: review
  review:
    type: agent
    provider: opencode
    prompt: "Review {{.inputs.path}}"
    on_success: done
  done:
    type: terminal
    status: success
```

See [Validation - Execution Preflight](validation.md#execution-preflight) for the preflight boundary.

### GitHub Copilot

```yaml
analyze:
  type: agent
  provider: github_copilot
  prompt: "Code review: {{.inputs.file_content}}"
  options:
    model: claude-sonnet-4-5        # Optional: model to use
    mode: autopilot                  # interactive | plan | autopilot
    effort: high                     # low | medium | high
    allowed_tools:
      - read_file
      - run_command
    denied_tools: []                 # Optional: tools to deny
    allow_all: false                 # Optional: allow all tools (maps to --allow-all)
  timeout: 120
  on_success: next
```

**GitHub Copilot Options:**
| Option | Type | Description |
|--------|------|-------------|
| `model` | string | Model to use |
| `mode` | string | Execution mode: `interactive`, `plan`, or `autopilot` — enum-validated at `awf validate` time |
| `effort` | string | Effort level: `low`, `medium`, or `high` — enum-validated at `awf validate` time |
| `allowed_tools` | list of strings | Tools to allow |
| `denied_tools` | list of strings | Tools to deny |
| `allow_all` | bool | Allow all tools (maps to `--allow-all`); takes precedence over `dangerously_skip_permissions` |
| `dangerously_skip_permissions` | bool | Alias for `allow_all` — cross-provider portability for Claude-style workflows; maps to `--allow-all` |

> When both `allow_all` and `dangerously_skip_permissions` are set, `allow_all` takes precedence and `--allow-all` appears exactly once.

**Authentication and requirements:**
- The `copilot` CLI binary must be installed and authenticated with a GitHub Copilot subscription
- Non-interactive preflight is unsupported for GitHub Copilot; AWF rejects it before provider execution rather than attempting an interactive launch.
- System prompt is inlined for the first turn — the Copilot CLI provides no `--system-prompt` flag
- Multi-turn session resume uses `--resume=<session-id>`
- Output is JSONL streaming; AWF parses `assistant.message` (complete message) and `tool.execution_start` events for display — `assistant.message_delta` (streaming chunks) is silently ignored to prevent duplicated output

**Multi-turn example:**

```yaml
initial_review:
  type: agent
  provider: github_copilot
  prompt: "Review: {{.inputs.code}}"
  options:
    mode: autopilot
    effort: medium
  conversation: {}
  on_success: deep_review

deep_review:
  type: agent
  provider: github_copilot
  prompt: "Focus on security issues from the previous review."
  conversation:
    continue_from: initial_review
  on_success: done
```

> `temperature` and `max_tokens` are **not forwarded** to the Copilot CLI.

### Mistral Vibe

Use Mistral's `vibe` CLI as an AWF agent provider:

```yaml
analyze:
  type: agent
  provider: mistral_vibe
  prompt: "Code review: {{.inputs.file_content}}"
  options:
    model: mistral-large
  timeout: 120
  on_success: next
```

**Mistral Vibe Options:**
| Option | Type | Description |
|--------|------|-------------|
| `model` | string | Model to pass to the `vibe` CLI |

**Authentication and requirements:**
- The `vibe` CLI binary must be installed, on `PATH`, and authenticated.
- Non-interactive preflight is unsupported for Mistral Vibe; AWF rejects it before provider execution rather than attempting an interactive launch.
- `mcp_proxy` is supported. Use unprefixed AWF tool names in YAML; see [MCP Proxy Reference](mcp-proxy.md#example-mistral-vibe-tool-names) for Vibe config isolation and tool-name prefixing.

**MCP example:**

```yaml
inspect:
  type: agent
  provider: mistral_vibe
  prompt: "Inspect {{.inputs.path}} and report risky shell scripts."
  mcp_proxy:
    enabled: true
    allowed_tools:
      - read
      - glob
      - grep
  on_success: done
```

**Conversation tracking example:**

```yaml
initial_review:
  type: agent
  provider: mistral_vibe
  prompt: "Review: {{.inputs.code}}"
  conversation: {}
  on_success: follow_up

follow_up:
  type: agent
  provider: mistral_vibe
  prompt: "Focus on reliability issues from the first review."
  conversation:
    continue_from: initial_review
  on_success: done
```

> `temperature` and `max_tokens` are **not forwarded** to the Vibe CLI.

### pi

Use the pi coding agent CLI as an AWF provider:

```yaml
review:
  type: agent
  provider: pi
  prompt: "Review {{.inputs.path}} for correctness and security issues."
  options:
    model: claude-sonnet-4-5
    provider: anthropic
    thinking: medium
    allowed_tools:
      - read
      - grep
    denied_tools:
      - bash
  on_success: done
```

**pi options:**

| Option | Type | Required | Description |
|--------|------|----------|-------------|
| `model` | string | Yes | pi model target; required for readiness and provider selection |
| `provider` | string | No | pi provider name |
| `thinking` | string | No | pi thinking level |
| `allowed_tools` | list of strings | No | pi tools to allow |
| `denied_tools` | list of strings | No | pi tools to deny |

AWF invokes pi as `pi --mode json [flags] -- <prompt>` and stores the last assistant reply, according to pi's final-answer rule, in `Output`. A prompt beginning with `@` is prefixed with a space so pi does not interpret it as a file attachment. `system_prompt` is inlined into the first message; it is not passed as a file path.

Tool options map as follows:

- An `allowed_tools` list without an `mcp__` entry adds `--no-mcp`.
- An empty `allowed_tools` list adds `--no-tools`.
- `mcp_proxy` is not supported with pi and fails option validation; AWF does not inject or silently ignore it.

pi may exit successfully even when its response fails. AWF fails the step when the final reply ends with `error`, `aborted`, or `length`, or when pi reports an aborted `agent_settled` event. Token usage and cost sum all assistant messages in the run.

For session tracking, AWF reads the session ID from pi's leading `session` record and resumes with `--session <id>`. If no ID is available, the next turn starts a new session. AWF does not use `--continue`, which could select an unrelated latest session in the working directory. pi readiness runs `pi auth check --json`; set `model` so the check has its required target.

### OpenAI-Compatible Provider

For any backend that speaks the Chat Completions API (OpenAI, Ollama, vLLM, Groq, LM Studio):

```yaml
my_ai:
  type: agent
  provider: openai_compatible
  prompt: "Analyze: {{.inputs.data}}"
  options:
    base_url: "http://localhost:11434/v1"   # Required: API endpoint
    model: "llama3"                          # Required: model name
    api_key: "sk-..."                        # Optional: falls back to OPENAI_API_KEY env var
    max_completion_tokens: 2048              # max_tokens accepted as legacy fallback
    temperature: 0.7
  timeout: 60
  on_success: next
```

**OpenAI-Compatible Options:**
| Option | Type | Required | Description |
|--------|------|----------|-------------|
| `base_url` | string | Yes | Chat Completions API endpoint URL |
| `model` | string | Yes | Model identifier |
| `api_key` | string | No | API key (falls back to `OPENAI_API_KEY` env var) |
| `max_completion_tokens` | int | No | Maximum response tokens (`max_tokens` accepted as legacy fallback) |
| `temperature` | float | No | Sampling temperature |

**Features:**
- Native multi-turn conversation support via `mode: conversation`
- Accurate token tracking from API `usage` response fields
- Structured HTTP error mapping: 401 (auth), 429 (rate limit), 5xx (server), timeout (deadline)
- Response body limited to 10MB
- API keys never logged or exposed in error messages
- Preflight resolves `base_url`, `model`, and API-key configuration consistently and rejects invalid option values before execution.

```yaml
name: provider-preflight
version: "1.0.0"
inputs:
  - name: path
    type: string
    required: true
states:
  initial: review
  review:
    type: agent
    provider: openai_compatible
    prompt: "Review {{.inputs.path}}"
    options:
      base_url: "http://localhost:11434/v1"
      model: llama3
    on_success: done
  done:
    type: terminal
    status: success
```

> **Breaking Change (v0.6.6)**: `provider: custom` has been removed. Workflows using `provider: custom` will fail validation with migration guidance to use `provider: openai_compatible` instead. The `command` field on agent steps has also been removed.

## Model Validation

AWF validates model names at workflow validation time for Gemini and Codex providers.

### Gemini

Model must start with `gemini-`:

```yaml
# Valid
options:
  model: gemini-2.0-flash
  model: gemini-pro
  model: gemini-1.5-pro

# Invalid — rejected at validation
options:
  model: gpt-4       # error: invalid Gemini model "gpt-4": must start with "gemini-"
  model: flash       # error: invalid Gemini model "flash": must start with "gemini-"
```

### Codex

Accepted patterns: `gpt-` prefix, `codex-` prefix, or o-series (`o` followed by a digit). Legacy names like `code-davinci` are rejected:

```yaml
# Valid
options:
  model: gpt-4o
  model: codex-mini
  model: o3
  model: o1-mini

# Invalid — rejected at validation
options:
  model: code-davinci  # error: invalid Codex model "code-davinci": use gpt-*, codex-*, or o-series (e.g. o3, o1-mini)
  model: gpt-4         # error: invalid Codex model "gpt-4": use gpt-*, codex-*, or o-series (e.g. o3, o1-mini)
```

> **Note**: Claude model validation is handled by the Claude CLI, not AWF. Passing an unknown alias or full model ID to the Claude provider is not validated at `awf validate` time.

Run `awf validate <workflow>` to catch model name errors before execution. See [Validation Reference](validation.md#model-validation) for full details.

## Provider aliases and dynamic selection

The `provider` field can be an alias from [configuration](configuration.md#agent-aliases) or a template expression resolved from workflow inputs. AWF resolves templates, checks configured aliases, then looks up the resulting built-in provider. After resolution, execution uses the real provider name and merged options.

Use an alias when each user or project should select the provider without changing the workflow:

```yaml
# .awf/config.yaml
agents:
  reviewer:
    provider: claude
    options:
      model: opus
```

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

For input-driven selection, use a template expression:

```yaml
name: flexible-analysis
version: "1.0.0"

inputs:
  - name: agent
    type: string
    required: true

states:
  initial: analyze

  analyze:
    type: agent
    provider: "{{.inputs.agent}}"
    prompt: "Analyze: {{.inputs.code}}"
    on_success: done

  done:
    type: terminal
```

```bash
awf run flexible-analysis --input agent=claude --input code="$(cat main.go)"
awf run flexible-analysis --input agent=gemini --input code="$(cat main.go)"
```

**Behavior:**
- The expression is resolved before alias and provider lookup
- Configured aliases are checked before exact built-in provider names; see [Agent aliases](configuration.md#agent-aliases)
- An unresolvable template expression fails with a resolution error that includes the step name
- An alias provider that is not a built-in provider, or a resolved value not found in the registry, fails with a "provider not found" error that includes the step name and resolved value
- Literal provider names (e.g., `provider: claude`) continue to work unchanged

## Prompt Templates

Access workflow context in prompts:

```yaml
review:
  type: agent
  provider: claude
  prompt: |
    Review this code file:
    Path: {{.inputs.file_path}}
    Language: {{.inputs.language}}

    Content:
    {{.inputs.file_content}}

    Focus on:
    - Performance issues
    - Security vulnerabilities
  on_success: report
```

**Available Variables:**
- `{{.inputs.*}}` - Workflow inputs
- `{{.states.step_name.Output}}` - Previous step raw output (or cleaned text if `output_format` is set)
- `{{.states.step_name.Response}}` - Previous step parsed JSON (automatic heuristic)
- `{{.states.step_name.JSON}}` - Parsed JSON from `output_format: json` (explicit)
- `{{.env.VAR_NAME}}` - Environment variables
- `{{.workflow.id}}` - Execution ID

## Option Template Interpolation

Interpolate every string value in an agent step's `options` with the same context as the prompt. AWF resolves strings recursively inside nested maps and lists before passing options to the provider. Use this for environment-dependent endpoints, input-selected models, headers, and provider-specific nested values.

```yaml
name: configured-agent
version: "1.0.0"

inputs:
  - name: model
    type: string
    required: true
  - name: request_id
    type: string
    required: true

states:
  initial: analyze
  analyze:
    type: agent
    provider: openai_compatible
    prompt: "Analyze the supplied request."
    options:
      base_url: "{{.env.OPENAI_BASE_URL}}"
      model: "{{.inputs.model}}"
      headers:
        X-Request-ID: "{{.inputs.request_id}}"
      metadata:
        tags:
          - "workflow={{.workflow.name}}"
          - "request={{.inputs.request_id}}"
    on_success: done
  done:
    type: terminal
    status: success
```

The provider receives resolved values, not the template expressions. Transcript metadata also uses the resolved model value.

## External Prompt Files

Instead of inlining prompts in YAML, load prompts from external Markdown files using `prompt_file`:

```yaml
analyze:
  type: agent
  provider: claude
  prompt_file: prompts/code_review.md
  timeout: 120
  on_success: done
```

**File:** `prompts/code_review.md`
```markdown
# Code Review Instructions

Analyze the following file for:
- Performance issues
- Security vulnerabilities

## File Path
{{.inputs.file_path}}

## File Content
{{.inputs.file_content}}
```

### Features

- **Full Template Interpolation** — Same variable access as inline prompts (`{{.inputs.*}}`, `{{.states.*}}`, `{{.env.*}}`)
- **Helper Functions** — `split`, `join`, `readFile`, `trimSpace` available in templates
- **Path Resolution** — Relative paths resolve to workflow directory
- **XDG Directory Support** — Access system directories via `{{.awf.*}}`

### Mutual Exclusivity

`prompt` and `prompt_file` cannot both be set on the same agent step:

```yaml
# Invalid: both prompt and prompt_file
step:
  type: agent
  provider: claude
  prompt: "Do this"
  prompt_file: "prompts/template.md"  # ERROR: only one allowed

# Valid: prompt_file only
step:
  type: agent
  provider: claude
  prompt_file: "prompts/template.md"
```

### Path Resolution

1. **Relative to workflow directory:**
   ```yaml
   prompt_file: prompts/analyze.md           # <workflow_dir>/prompts/analyze.md
   ```

2. **Absolute paths:**
   ```yaml
   prompt_file: /home/user/my-prompts/template.md
   ```

3. **Home directory expansion:**
   ```yaml
   prompt_file: ~/my-prompts/template.md
   ```

4. **XDG prompts directory with local override** — via template interpolation with local-before-global resolution:
   ```yaml
   prompt_file: "{{.awf.prompts_dir}}/analyze.md"
   # Checks in order:
   # 1. <workflow_dir>/prompts/analyze.md (local override)
   # 2. ~/.config/awf/prompts/analyze.md (global fallback)
   ```

### Template Helper Functions

Four helper functions are available in prompt templates:

#### `split`

Split a string into an array:

```markdown
## Selected Agents

{{range split .states.select_agents.Output ","}}
- {{trimSpace .}}
{{end}}
```

#### `join`

Join an array into a string:

```markdown
Skills to use: {{join .states.available_skills.Output ", "}}
```

#### `readFile`

Inline file contents (1MB size limit):

```markdown
## Specification

{{readFile .states.get_spec.Output}}
```

#### `trimSpace`

Remove leading/trailing whitespace:

```markdown
Result: {{trimSpace .states.process.Output}}
```

### Example: Multi-File Workflow

**Workflow:** `code-review.yaml`
```yaml
name: code-review
version: "1.0.0"

inputs:
  - name: file_path
    type: string
    required: true
    validation:
      file_exists: true
  - name: focus_areas
    type: string

states:
  initial: read_file

  read_file:
    type: step
    command: cat "{{.inputs.file_path}}"
    on_success: analyze

  analyze:
    type: agent
    provider: claude
    prompt_file: prompts/code_review.md
    timeout: 120
    on_success: done

  done:
    type: terminal
```

**Template:** `prompts/code_review.md`
```markdown
# Code Review

File: `{{.inputs.file_path}}`

Focus on:
{{.inputs.focus_areas}}

## Code to Review

{{.states.read_file.Output}}

Provide:
1. Issues found
2. Suggested fixes
3. Overall assessment
```

```bash
awf run code-review --input file_path=main.py --input focus_areas="Performance and security"
```

## Skills

Inject reusable knowledge documents into an agent step by adding a `skills:` list. Each entry is either a skill name (resolved from discovery directories) or an explicit path to a directory containing `SKILL.md`:

```yaml
analyze:
  type: agent
  provider: claude
  skills:
    - code-review          # resolved by name
    - security-hardening   # resolved by name
    - /shared/skills/api-conventions  # resolved by explicit path
  prompt: "Review: {{.inputs.code}}"
  on_success: done
```

**Injection:** AWF strips SKILL.md frontmatter and prepends each skill's body as a `<skill_content>` XML block before the user prompt. Multiple skills are injected in declaration order.

**Validation:** `awf validate` reports `skill_not_found`, `skill_missing_skillmd`, and `skill_empty_content` errors before runtime.

**Details:** [Skills Reference](skills.md)

## Roles

Inject a reusable agent persona into an agent step by declaring `role:`. AWF loads `AGENTS.md` from a named directory and injects its body as the agent's system prompt. Roles define *who* the agent is; skills define *what* it knows — orthogonal injection channels.

```yaml
analyze:
  type: agent
  provider: claude
  role: go-senior            # loads AGENTS.md from discovery path
  skills:
    - code-review            # knowledge injection (orthogonal)
  prompt: "Review: {{.inputs.code}}"
  on_success: done
```

**Discovery:** AWF searches `.awf/roles/` → `.agents/roles/` → `$XDG_CONFIG_HOME/awf/roles/` → `~/.agents/roles/` (compatible with Cursor/Cline global `~/.agents/`). Set `AWF_ROLES_PATH` for exclusive override (CI/sandbox isolation).

**Composition:** When both `role:` and `system_prompt:` are set, role content prepends `system_prompt:` separated by a blank line. AWF logs a warning.

**Validation:** `awf validate` reports hard errors for missing role directories and missing `AGENTS.md`; non-blocking warnings for empty content, files > 500KB, and composed prompts > 10KB.

**Error code:** `USER.INPUT.MISSING_ROLE` (exit code 1).

**Details:** [Agent Roles Reference](agent-roles.md)

## MCP Proxy

Add `mcp_proxy:` to control which tools the agent can invoke during a step. AWF spawns a stdio MCP proxy subprocess that intercepts all tool calls and enforces the allowlist before forwarding to the target tool or plugin.

```yaml
audit:
  type: agent
  provider: claude
  prompt: "Audit files in {{.inputs.dir}}"
  options:
    dangerously_skip_permissions: true
  mcp_proxy:
    enabled: true
    allowed_tools:
      - read
      - glob
      - grep
  on_success: done
```

### `mcp_proxy` Fields

| Field | Type | Description |
|-------|------|-------------|
| `enabled` | bool | Activate MCP proxy for this step |
| `intercept_builtins` | bool | Route builtin tool calls through the proxy; with Codex, this forces the provider's sandbox to `read-only` |
| `allowed_tools` | list of strings | Tool names the agent may invoke |
| `plugin_bindings` | list | Plugin-provided tools to expose |
| `plugin_bindings[].plugin` | string | Plugin ID (must be installed and enabled) |
| `plugin_bindings[].tools` | list of strings | Tool names from that plugin |

### Builtin Tools

`bash`, `glob`, `grep`, `read`, `write`, `edit`

### Plugin Tool Exposure

```yaml
query_step:
  type: agent
  provider: claude
  prompt: "Query the database and summarize"
  mcp_proxy:
    enabled: true
    allowed_tools:
      - read
    plugin_bindings:
      - plugin: awf-plugin-database
        tools:
          - sql_query
  on_success: done
```

### Provider Notes

| Provider | Behavior |
|----------|----------|
| `claude` | Passes `--mcp-config` with proxy server address |
| `gemini` | MCP config injected via config file |
| `github_copilot` | MCP config injected |
| `mistral_vibe` | Temporary `VIBE_HOME/config.toml`; tool names exposed as `awf-proxy_<tool>` |
| `opencode` | Workspace config includes MCP server entry |
| `openai_compatible` | Tool schemas injected at API level (no CLI subprocess) |
| `codex` | Warning emitted; stdio MCP is not supported by Codex CLI |

**Details**: [MCP Proxy Reference](mcp-proxy.md)

## Response Handling

Agent responses are captured in state:

| Field | Type | Description |
|-------|------|-------------|
| `Output` | string | Extracted assistant text for all CLI providers (Claude, Codex, Gemini, Mistral Vibe, OpenCode, pi, GitHub Copilot); API response text for `openai_compatible`. Cleaned further if `output_format` is set. |
| `Response` | object | Parsed JSON response — populated heuristically for ALL providers when `Output` is valid JSON. No `output_format: json` required. |
| `JSON` | object | Parsed JSON from `output_format: json` (explicit, see [Output Formatting](#output-formatting)) |
| `TokensInput` | int | Input tokens (real count from provider, or fallback estimate) |
| `TokensOutput` | int | Output tokens (real count from provider, or fallback estimate) |
| `TokensEstimated` | bool | `true` when provider did not emit token data (`len/4` fallback used) |
| `TokensUsed` | int | Aggregate token count (legacy; prefer `TokensInput`/`TokensOutput`) |
| `Model` | string | Model identifier reported by the provider; empty when unavailable. Persisted state omits the JSON field when empty. Not available through template interpolation. |
| `CostUSD` | float | Provider-reported cost in US dollars; the template value is `0` when billing is unavailable. Serialized state preserves whether the provider explicitly reported that zero. |
| `ExitCode` | int | 0 for success |

**Per-provider token sources:**

| Provider | Token data source |
|----------|------------------|
| `claude` | `result` event `usage` (includes cache tokens and `total_cost_usd`) |
| `gemini` | `result` event `stats` |
| `codex` | `turn.completed` event `usage` |
| `github_copilot` | `assistant.message` event `outputTokens` |
| `mistral_vibe` | Provider event usage when emitted; otherwise fallback estimate |
| `opencode` | `step_finish` event `part.tokens` and `part.cost` |
| `pi` | Sum of usage and cost from every assistant message |
| `openai_compatible` | API `usage` response fields |
| Any (no data emitted) | Fallback: `len(output)/4`; sets `TokensEstimated: true` |

The detailed usage record used by telemetry is presence-aware and is not exposed as a workflow state object. It can contain `input`, `output`, `cached input`, and `total` independently; an explicitly reported zero is present, while an unavailable field is absent. `TokensInput`, `TokensOutput`, `TokensEstimated`, and `TokensUsed` remain the interpolation-compatible projection. Cached-input detail is telemetry-only. See [Tracing - Agent-call telemetry](tracing.md#agent-call-telemetry).

Providers may report the model used for the step. AWF copies that identifier into `Model` and persists it for ordinary, resumable, and interactive agent steps. Claude extracts the model from its `init` event independently of the `result` event's usage, so a missing or malformed usage object does not erase a valid reported model. Providers that do not report a model leave `Model` empty, and JSON state omits the field. `Model` is persisted execution metadata only: do not use it in workflow templates. It is not included in transcript payloads or SSE step frames.

Provider billing is copied from the provider usage record into `CostUSD`. A provider that explicitly reports zero is different from one that reports no price: persisted workflow state, transcript payloads, facade events, and SSE include `cost_usd: 0` only for the former and omit the field for the latter. Do not infer price from token counts.

### Partial results on provider failure

If a CLI provider emits usable output, usage, or cost before exiting with an error, AWF keeps that partial result and fails the step. Claude is stricter when its usage is missing or malformed: AWF keeps the partial `Output` and independently reported `Model`, but discards unreliable usage and cost metadata. Do not infer token counts or cost from a failed Claude step when usage was discarded. Handle the step's failure route while using retained output for diagnostics or reporting.

```yaml
states:
  review:
    type: agent
    provider: claude
    prompt: "Review {{.inputs.path}}"
    on_failure: report_partial
    # If Claude reports an init model but malformed usage, persisted state keeps
    # the model and partial output; unreliable token and cost metadata is dropped.

  report_partial:
    type: step
    command: |
      echo "retained output: {{.states.review.Output}}"
      echo "retained cost: {{.states.review.CostUSD}}"
    on_success: failed

  failed:
    type: terminal
    status: failure
```

**Example: use token and cost fields in a downstream step:**

```yaml
analyze:
  type: agent
  provider: claude
  prompt: "Review: {{.inputs.code}}"
  on_success: report

report:
  type: step
  command: |
    echo "Input tokens: {{.states.analyze.TokensInput}}"
    echo "Output tokens: {{.states.analyze.TokensOutput}}"
    echo "Estimated: {{.states.analyze.TokensEstimated}}"
    echo "Cost USD: {{.states.analyze.CostUSD}}"
  on_success: done
```

### Raw Output

```yaml
report:
  type: step
  command: echo "Agent said: {{.states.analyze.Output}}"
  on_success: done
```

### JSON Parsing (Automatic Heuristic)

If the extracted assistant text is valid JSON, `Response` is populated automatically for ALL providers — no `output_format: json` required:

```yaml
# Agent returns: {"issues": ["bug1"], "severity": "high"}

process:
  type: step
  command: echo "Found {{.states.analyze.Response.issues}} issues"
  on_success: done
```

This works for Claude, Codex, Gemini, Mistral Vibe, OpenCode, pi, GitHub Copilot, and `openai_compatible`. Use `{{.states.step.Response.field}}` to access parsed fields directly. For guaranteed JSON validation and fence-stripping, use `output_format: json` and access via `{{.states.step.JSON.field}}`.

## Output Formatting

When an agent wraps its output in markdown code fences (common with many LLMs), use `output_format` to automatically strip the fences and optionally validate the content:

```yaml
analyze:
  type: agent
  provider: claude
  prompt: "Return JSON analysis"
  output_format: json
  on_success: process
```

### Available Formats

#### `json` Format

Strips markdown code fences and validates the output as valid JSON. Parsed JSON is accessible via `{{.states.step_name.JSON}}`:

```yaml
analyze:
  type: agent
  provider: claude
  prompt: |
    Analyze the code and return results as JSON:
    {
      "issues": [<list of issues>],
      "severity": "high|medium|low"
    }
  output_format: json
  on_success: process_results

process_results:
  type: step
  command: echo "Severity: {{.states.analyze.JSON.severity}}"
  on_success: done
```

**Behavior:**
- Strips outermost markdown code fences (e.g., `` ```json ... ``` ``)
- Validates stripped content as valid JSON
- Stores parsed JSON in `{{.states.step_name.JSON}}`
- If validation fails, step fails with a descriptive error
- Works with both objects and arrays

**Example agent output:**
```
```json
{"issues": ["buffer overflow", "memory leak"], "severity": "high"}
```
```

**After processing:**
- `{{.states.analyze.Output}}` = `{"issues": ["buffer overflow", "memory leak"], "severity": "high"}`
- `{{.states.analyze.JSON.issues}}` = `["buffer overflow", "memory leak"]`
- `{{.states.analyze.JSON.severity}}` = `"high"`

#### `text` Format

Strips markdown code fences without JSON validation. Useful for code or plain text output:

```yaml
generate_code:
  type: agent
  provider: claude
  prompt: "Generate a Python function to..."
  output_format: text
  on_success: save_code

save_code:
  type: step
  command: echo "{{.states.generate_code.Output}}" > generated.py
  on_success: done
```

**Behavior:**
- Strips outermost markdown code fences (e.g., `` ```python ... ``` ``)
- Returns clean text in `{{.states.step_name.Output}}`
- Does not populate `{{.states.step_name.JSON}}`

#### No Format (Default)

Omit `output_format` for backward compatibility. For all CLI providers (Claude, Codex, Gemini, Mistral Vibe, OpenCode, pi, GitHub Copilot), extracted assistant text is stored in `{{.states.step_name.Output}}` — never raw NDJSON. For the `openai_compatible` provider, the API response text is returned directly. If the extracted text is valid JSON, `{{.states.step_name.Response}}` is populated automatically regardless of `output_format`.

### Error Handling

When `output_format: json` is specified but the output is invalid JSON:

```yaml
analyze:
  type: agent
  provider: claude
  prompt: "Return valid JSON"
  output_format: json
  timeout: 60
  on_failure: handle_json_error

handle_json_error:
  type: step
  command: echo "JSON parsing failed"
  on_success: done
```

**Error message includes:**
- Clear indication of JSON validation failure
- First 200 characters of the malformed output (for debugging)

### Lifecycle Hook Compatibility

All CLI providers (Claude, Codex, Gemini, Mistral Vibe, OpenCode, pi, GitHub Copilot) extract clean text from the NDJSON stream unconditionally before passing output to `applyOutputFormat`. This means `output_format: json` works correctly even when tools that inject lifecycle events into the NDJSON stream (e.g. claude-mem, superpowers, zpm SessionStart hooks) are active. Previously, these extra events caused an `invalid JSON: invalid character '{' after top-level value` error because the raw multi-document stream was passed directly to JSON validation.

If you see this error on an older AWF binary, upgrade AWF. No workflow YAML changes are required.

## Streaming Output Display

When running with `--output streaming` or `--output buffered`, AWF filters agent NDJSON responses to human-readable text instead of displaying raw wire format. The `output_format` field controls both post-processing behavior and terminal display routing.

### Per-Line Buffer Cap

AWF's stream filter buffers each output line up to **10 MB** before processing. When a single line exceeds 10 MB:

- The line is dumped raw to output without filtering
- A structured warning is emitted via the logger
- Stream processing continues normally (no abort or step failure)

This cap applies per concurrent agent step. In a `parallel` state with N agent steps, peak memory from the stream filter is N × 10 MB.

### Display Matrix

| `output_format` | `--output streaming` / `buffered` | `--output streaming --verbose` | `--output silent` |
|-----------------|-----------------------------------|---------------------------------|-------------------|
| `text` or omitted | Filters NDJSON to plain text | Plain text + `[tool: Name(Arg)]` markers | No terminal output |
| `json` | Passes raw NDJSON through | Passes raw NDJSON through (verbose ignored) | No terminal output |

### Tool-Use Markers (Verbose Mode)

Add `--verbose` to surface tool-use activity interleaved with agent text output:

```bash
awf run workflow --output streaming --verbose
```

When `--verbose` is active and `output_format` is `text` or omitted, each tool invocation emits a marker:

```
[tool: Name(Arg)]
```

- Tool arguments are truncated to 40 characters.
- All providers (Claude, Codex, Gemini, Mistral Vibe, OpenCode, pi, OpenAI-Compatible, GitHub Copilot) emit markers through the same pipeline.
- `output_format: json` bypasses event parsing entirely — raw NDJSON passes through unchanged and `--verbose` has no effect.

### Behavior Details

- **`text` or omitted** — AWF extracts readable text from the NDJSON stream and writes it to the terminal as the agent responds. `cloneAndInjectOutputFormat` normalizes `output_format` omitted → `text` internally so the display pipeline always receives an explicit format.
- **`text` or omitted + `--verbose`** — Same as above, with `[tool: Name(Arg)]` markers inserted for each tool invocation.
- **`json`** — Raw NDJSON is forwarded directly to the terminal. Use this when you need to inspect the wire format or pipe agent output to another tool.
- **`silent` mode** — No terminal display regardless of `output_format`. Post-processing still runs, and `{{.states.step.Output}}` is still populated.

### Template Interpolation Is Unchanged

`DisplayOutput` is an internal field populated in `AgentResult` for terminal display. It is **not accessible as a template variable**:

```yaml
# WRONG — does not resolve
command: echo "{{.states.analyze.DisplayOutput}}"

# CORRECT — use Output for template interpolation (extracted assistant text)
command: echo "{{.states.analyze.Output}}"
```

`state.Output` always contains the extracted assistant text for use in subsequent step templates, independent of what was displayed on the terminal. For all CLI providers (Claude, Codex, Gemini, Mistral Vibe, OpenCode, pi, GitHub Copilot) this is clean text extracted from the NDJSON stream — never raw wire format.

### Example: Streaming a JSON Agent Response

```yaml
analyze:
  type: agent
  provider: claude
  prompt: "Return JSON analysis with 'issues' and 'severity' fields"
  output_format: json   # raw NDJSON shown on terminal; JSON parsed for templates
  on_success: report

report:
  type: step
  command: echo "Severity: {{.states.analyze.JSON.severity}}"
  on_success: done
```

```bash
# Shows raw NDJSON stream on terminal
awf run workflow --output streaming

# Shows filtered plain text on terminal
awf run workflow --output streaming   # with output_format: text or omitted

# Shows filtered plain text + [tool: Name(Arg)] markers
awf run workflow --output streaming --verbose   # with output_format: text or omitted

# No terminal output, post-processing still runs
awf run workflow --output silent
```

## Multi-Turn Conversations

### Conversation Mode

Three approaches to multi-turn agent work:

**1. Interactive session** (`mode: conversation`) — live user input via terminal:

```yaml
review:
  type: agent
  provider: claude
  mode: conversation
  system_prompt: "You are a code reviewer."
  prompt: "What would you like to review?"
  on_success: done
```

User types messages at the `> ` prompt. Empty line exits.

**2. Session tracking** — track session for downstream resume:

```yaml
step1:
  type: agent
  provider: claude
  prompt: "Initial analysis: {{.inputs.code}}"
  conversation: {}        # enables session tracking
  on_success: step2

step2:
  type: agent
  provider: claude
  prompt: "Elaborate on the security concerns."
  conversation:
    continue_from: step1  # resumes step1's session
  on_success: done
```

Seed a session obtained outside the workflow with `conversation.session`; see [Conversation Mode - Seed a session](conversation-steps.md#seed-a-session) for interpolation and provider constraints.

**3. State passing** — chain agent steps via template interpolation (no session continuity):

**Details:** [Conversation Mode Reference](conversation-steps.md)

### State Passing

Chain agent steps with state passing:

```yaml
states:
  initial: initial_review

  initial_review:
    type: agent
    provider: claude
    prompt: "Review this code: {{.inputs.code}}"
    on_success: ask_details

  ask_details:
    type: agent
    provider: claude
    prompt: |
      Based on your analysis:
      {{.states.initial_review.Output}}

      Elaborate on performance concerns.
    on_success: suggest

  suggest:
    type: agent
    provider: claude
    prompt: "Suggest 3 improvements to: {{.inputs.code}}"
    on_success: done

  done:
    type: terminal
```

## Error Handling

```yaml
analyze:
  type: agent
  provider: claude
  prompt: "Review: {{.inputs.code}}"
  timeout: 120
  on_success: success
  on_failure: error
  retry:
    max_attempts: 3
    backoff: exponential
    initial_delay: 2s
```

| Error | Cause | Solution |
|-------|-------|----------|
| Provider not found | CLI not installed | Install required CLI |
| Timeout | Response too slow | Increase timeout |
| Invalid provider | Unsupported | Use valid provider name |
| Command failed | CLI error | Check provider logs |
| Mistral Vibe MCP tools missing | Pre-existing Vibe MCP config or stale credentials | Let AWF inject MCP through isolated `VIBE_HOME`; allow tools by unprefixed name in YAML |

## Parallel Execution

Run multiple agents concurrently:

```yaml
parallel_analysis:
  type: parallel
  strategy: all_succeed
  steps:
    - name: security
      type: agent
      provider: claude
      prompt: "Security analysis: {{.inputs.code}}"
    - name: performance
      type: agent
      provider: codex
      prompt: "Performance optimization: {{.inputs.code}}"
  on_success: aggregate

aggregate:
  type: step
  command: |
    echo "Security: {{.states.security.Output}}"
    echo "Performance: {{.states.performance.Output}}"
  on_success: done
```

**Memory model:** Each concurrent agent step holds up to 10 MB in its stream filter line buffer. A parallel state with N agent steps uses up to N × 10 MB of peak memory from stream filtering alone.

## Debugging

Preview prompts without execution:

```bash
awf run workflow --dry-run --input file=/path/to/file
# Shows: [DRY RUN] Agent: claude
# Prompt: <resolved prompt text>
```

## Best Practices

### 1. Keep Prompts Focused

Break complex tasks into multiple steps:

```yaml
# Better: focused steps
security_review:
  type: agent
  provider: claude
  prompt: "Security review: {{.inputs.code}}"
  on_success: performance_review

performance_review:
  type: agent
  provider: claude
  prompt: |
    After security review:
    {{.states.security_review.Output}}

    Now analyze performance.
  on_success: done
```

### 2. Request Structured Output

Use `output_format: json` to strip markdown fences and validate JSON:

```yaml
analyze:
  type: agent
  provider: claude
  prompt: |
    Respond in JSON format:
    {"issues": [...], "severity": "high|medium|low"}

    Code: {{.inputs.code}}
  output_format: json
  on_success: process

process:
  type: step
  command: echo "Severity: {{.states.analyze.JSON.severity}}"
  on_success: done
```

### 3. Set Timeouts

```yaml
analyze:
  type: agent
  provider: claude
  prompt: "Review: {{.inputs.code}}"
  timeout: 120
  on_success: next
```

### 4. Handle Missing Providers

```yaml
check_claude:
  type: step
  command: which claude
  on_success: analyze
  on_failure: missing_provider

analyze:
  type: agent
  provider: claude
  prompt: "Review: {{.inputs.code}}"
  on_success: done

missing_provider:
  type: terminal
  status: failure
```

### 5. Inline Error Shorthand

Use inline `on_failure` objects to avoid defining separate terminal states:

```yaml
analyze:
  type: agent
  provider: claude
  prompt: "Review: {{.inputs.code}}"
  timeout: 120
  on_success: done
  on_failure: {message: "Agent analysis failed", status: 3}

done:
  type: terminal
```

See [Workflow Syntax - Inline Error Shorthand](workflow-syntax.md#inline-error-shorthand) for full details.

## Common Mistakes & Verification

### 1. Use `prompt_file` for External Prompts

Agent steps can load prompts from external files directly using `prompt_file` (no preparation step needed):

```yaml
# ❌ WRONG: Shell not executed in prompt field
analyze:
  type: agent
  provider: claude
  prompt: "$(cat prompt.md)"

# ✅ CORRECT: Use prompt_file to load external prompts
analyze:
  type: agent
  provider: claude
  prompt_file: prompts/analyze.md  # Full template interpolation supported
  on_success: next

# ✅ ALSO CORRECT: Prepare prompt in shell step (legacy approach)
prepare_prompt:
  type: step
  command: |
    export CONTEXT="some data"
    envsubst < prompts/analyze.md
  capture:
    stdout: analysis_prompt
  on_success: analyze

analyze:
  type: agent
  provider: claude
  prompt: "{{.states.prepare_prompt.Output}}"
  on_success: next
```

### 2. Preserve Prompt Preparation Dependencies

When an agent prompt consumes a preparation state's output, incoming routes must execute that preparation first. Agents with self-contained `prompt` or `prompt_file` values can be targeted directly. Do not introduce preparation steps solely to satisfy a routing convention.

### 3. Check Loop Body Routing

Inspect body membership and intra-body transitions when adding agent steps to a loop. See [Loop transitions](loop.md#intra-body-transitions-skip-steps); do not assume loop execution is equivalent to top-level routing.

### 4. Template Syntax: Use Uppercase for State Properties

State property names must use **uppercase** (Go template convention):

```yaml
# ❌ WRONG: Lowercase state properties
prompt: "{{.states.step.output}}"
when: "states.step.exit_code == 0"

# ✅ CORRECT: Uppercase state properties
prompt: "{{.states.step.Output}}"
when: "states.step.ExitCode == 0"
```

**Persisted state properties (uppercase):** `.Output`, `.Stderr`, `.ExitCode`, `.Status`, `.Response`, `.JSON`, `.TokensInput`, `.TokensOutput`, `.TokensEstimated`, `.TokensUsed`, `.Model`, `.CostUSD`. `Model` is persisted metadata and is not available through template interpolation.

**Loop context (PascalCase):** `.Item`, `.Index`, `.Index1`, `.First`, `.Last`, `.Length`, `.Parent`

> Use `awf validate` to detect casing issues.

### 5. JSON in Shell Commands: Use Heredocs

When passing JSON (like loop items) to shell commands, use **quoted heredocs**:

```yaml
# ❌ WRONG: Breaks if JSON contains quotes
command: |
  export DATA='{{.loop.Item}}'

# ✅ CORRECT: Heredoc with quoted delimiter
command: |
  DATA=$(cat << 'DATAEOF'
  {{.loop.Item}}
  DATAEOF
  )
```

### 6. Match Tool Access to the Execution Environment

Check the provider's effective tool permissions when a step needs file writes. `allowed_tools` selects tools; it does not by itself establish every permission required by the host. `dangerously_skip_permissions` bypasses prompts and should be configured only when that behavior is intended. File modification alone is not a reason to add it or grant unrestricted Bash access.

## Verification

Validate the edited workflow with `awf validate <file>`. Check prompt-field exclusivity, referenced resources, routing through required preparation, and downstream output contracts. Inline `prompt` is supported. For runtime permission failures, inspect the provider's effective configuration rather than automatically bypassing permissions.
