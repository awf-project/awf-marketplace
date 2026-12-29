# Workflow Syntax Reference

## Basic Structure

```yaml
name: my-workflow
version: "1.0.0"
schema:
  id: awf.workflow
  version: "1.2.0"
description: Workflow description

inputs:
  - name: file_path
    type: string
    required: true

states:
  initial: step1

  step1:
    type: step
    command: echo "Hello"
    on_success: done
    on_failure: error

  done:
    type: terminal
    status: success

  error:
    type: terminal
    status: failure
```

`schema.id` and `schema.version` select the workflow grammar. The top-level `version` is the author's workflow revision. See [Workflow schemas and migration](schema.md) before editing a historical or unsupported document.

## Requirements

Declare external dependencies at the workflow level. AWF checks requirements during single-workflow validation, `awf validate --dir`, and `awf run`, immediately after structural validation and before resolving prompt files, skills, or operations.

```yaml
name: release-check
version: "1.0.0"
requires:
  plugins:
    nexus: ">=0.1.0"
  agent_plugins:
    claude:
      - egm@egm
      - security-scanner
states:
  initial: ask
  ask:
    type: operation
    operation: nexus.ask
    inputs:
      question: "Is the release ready?"
    on_success: done
  done:
    type: terminal
    status: success
```

| Field | Type | Meaning |
|-------|------|---------|
| `requires.plugins` | map of plugin ID to constraint | AWF plugins that must be installed and enabled. Use a semantic-version constraint such as `>=0.1.0`. |
| `requires.agent_plugins` | map of provider to list of names | Agent-provider plugins required by the workflow. Claude names may be `name@marketplace` or `name`. |

Requirement failures produce one validation error per unmet requirement. An AWF plugin must be both installed and enabled. AWF checks its version when the plugin reports a semantic version; built-ins reporting `dev` pass constraints because they cannot be compared. Agent-plugin versions are not checked.

Use `--skip-plugins` to skip both AWF- and agent-plugin requirement checks while retaining structural and other non-prerequisite validation. If the validation facade has no plugin or agent-plugin lookup, requirements are not checked; this applies to read-only facades and tests.

For Claude agent plugins, AWF reads `plugins/installed_plugins.json` under `CLAUDE_CONFIG_DIR`, or under `~/.claude` when that variable is unset. It counts user installations and project or local installations whose recorded path contains the current directory. A missing registry or an empty plugin map means no plugins are installed. A registry with a missing or null `plugins` object is invalid, so its dependencies are unverifiable rather than absent; do not recommend installation for an unverifiable registry. AWF reports agent plugins from unsupported providers as unchecked rather than treating them as installed.

For installed workflow packs, see [the pack manifest](cli-commands.md#awf-packyaml-manifest). Pack commands inspect the manifest requirements and actual plugin state but do not change plugin state. A pack's `requires` block does not make every workflow in the pack fail validation; declare dependencies on the workflow that uses them.

## State Types

| Type | Description |
|------|-------------|
| `step` | Execute a command |
| `agent` | Invoke AI agent (Claude, Codex, Gemini, Mistral Vibe, OpenCode, pi, OpenAI-Compatible, GitHub Copilot) |
| `terminal` | End with success/failure |
| `parallel` | Run steps concurrently |
| `for_each` | Iterate over list |
| `while` | Repeat until false |
| `operation` | Invoke plugin operation |
| `call_workflow` | Execute sub-workflow |

## Step State

```yaml
my_step:
  type: step
  command: |
    echo "Processing {{.inputs.file}}"
  dir: /tmp/workdir
  timeout: 30
  on_success: next_step
  on_failure: error
  continue_on_error: false
  retry:
    max_attempts: 3
    backoff: exponential
```

| Option | Type | Default | Description |
|--------|------|---------|-------------|
| `command` | string | - | Shell command (mutually exclusive with `script_file`). `{{.awf.scripts_dir}}` and `{{.awf.prompts_dir}}` use local-before-global resolution. |
| `script_file` | string | - | Path to external script file (mutually exclusive with `command`). Supports shebang dispatch. |
| `dir` | string | cwd | Working directory. `{{.awf.scripts_dir}}` and `{{.awf.prompts_dir}}` use local-before-global resolution. |
| `timeout` | int/string | omitted | Optional local deadline: seconds (`30`) or Go duration string (`"1m30s"`, `"500ms"`). `0` explicitly disables the local deadline; parent cancellation still applies. See [Execution timeouts](timeouts.md). |
| `on_success` | string | - | Next state on success |
| `on_failure` | string or object | - | Next state on failure — string (named terminal ref) or inline object (see [Inline Error Shorthand](#inline-error-shorthand)) |
| `continue_on_error` | bool | false | Always follow on_success |

### External Script Files

Instead of inlining commands in YAML, load from external script files:

```yaml
deploy:
  type: step
  script_file: scripts/deploy.sh
  timeout: 60
  on_success: verify
  on_failure: error
```

**File:** `scripts/deploy.sh`
```bash
#!/bin/sh
echo "Deploying version {{.inputs.version}} to {{.inputs.env}}"
kubectl apply -f manifests/
kubectl rollout status deployment/app
```

**Mutual Exclusivity:** `command` and `script_file` cannot both be set on the same step.

**Path Resolution:**
1. **Absolute paths** — used as-is
2. **Home directory expansion** — `~/scripts/build.sh`
3. **Relative to workflow directory** — `scripts/test.sh` resolves to `<workflow_dir>/scripts/test.sh`
4. **XDG scripts directory with local override** — `"{{.awf.scripts_dir}}/checks/lint.sh"` checks `<workflow_dir>/scripts/checks/lint.sh` first, then falls back to `~/.config/awf/scripts/checks/lint.sh`

**Template Interpolation:** Both the path and loaded script contents undergo full template interpolation with workflow context (`{{.inputs.*}}`, `{{.states.*}}`, `{{.env.*}}`, `{{.awf.*}}`).

**Shebang Support:** Scripts with a shebang line are executed directly via the kernel, letting any interpreter run (Python, Ruby, Perl, etc.). Scripts without a shebang fall back to `$SHELL -c`.

```yaml
# Python script with shebang — executed via python3
analyze:
  type: step
  script_file: scripts/analyze.py
  on_success: report

# Legacy shell script without shebang — falls back to $SHELL -c
deploy:
  type: step
  script_file: scripts/deploy.sh
  on_success: verify
```

**File:** `scripts/analyze.py`
```python
#!/usr/bin/env python3
import json
data = {"status": "ok", "env": "{{.inputs.env}}"}
print(json.dumps(data))
```

**Limits:** 1MB file size limit. Errors include the resolved file path for debugging.

**Dry run:** `--dry-run` displays the resolved script path and interpolated content.

## Parallel State

```yaml
parallel_build:
  type: parallel
  strategy: all_succeed
  max_concurrent: 3
  steps:
    - name: lint
      command: golangci-lint run
    - name: test
      command: go test ./...
  on_success: deploy
  on_failure: error
```

**Strategies:**
- `all_succeed` - All must succeed, cancel on first failure
- `any_succeed` - Succeed if at least one succeeds
- `best_effort` - Collect all results, never cancel

## For-Each Loop

```yaml
process_files:
  type: for_each
  items: '["a.txt", "b.txt", "c.txt"]'
  max_iterations: 100
  break_when: "states.process.ExitCode != 0"
  body:
    - process
  on_complete: aggregate
```

**Loop Context Variables (PascalCase):**

| Variable | Description |
|----------|-------------|
| `{{.loop.Item}}` | Current item |
| `{{.loop.Index}}` | 0-based index |
| `{{.loop.Index1}}` | 1-based index |
| `{{.loop.First}}` | True on first |
| `{{.loop.Last}}` | True on last |
| `{{.loop.Length}}` | Total count |
| `{{.loop.Parent}}` | Parent loop (nested) |

**Advanced patterns**: [Loop Reference](loop.md) - transitions within body, early exit, nested loops.

## While Loop

```yaml
poll_status:
  type: while
  while: "states.check.Output != 'ready'"
  max_iterations: 60
  body:
    - check
    - wait
  on_complete: proceed
```

**Loop body transitions**: Body steps can define `transitions` to skip steps or exit early. See [Loop Reference](loop.md).

### Dynamic Loop Bounds

Loop bounds support variable interpolation and arithmetic:

```yaml
process_pages:
  type: for_each
  items: "{{.inputs.files}}"
  max_iterations: "{{.inputs.pages * .inputs.retries_per_page}}"
  body:
    - process
  on_complete: done
```

**Operators:** `+`, `-`, `*`, `/`, `%`

```yaml
# Environment variable
max_iterations: "{{.env.MAX_RETRIES}}"

# Arithmetic expression
max_iterations: "{{.inputs.count + 10}}"
```

## Operation State

Execute a declarative plugin operation. Operations provide structured access to external services (e.g., GitHub) without shell scripting. Inputs are validated against the operation schema and outputs are accessible via `{{.states.step_name.Response.field}}`.

### Basic Operation Step

```yaml
get_issue:
  type: operation
  operation: github.get_issue
  inputs:
    number: "{{.inputs.issue_number}}"
  on_success: process
  on_failure: error
```

### Operation Options

| Option | Type | Required | Description |
|--------|------|----------|-------------|
| `operation` | string | Yes | Operation name (e.g., `github.get_issue`) |
| `inputs` | map | Varies | Input parameters (validated against operation schema) |
| `on_success` | string | No | Next state on success |
| `on_failure` | string or object | No | Next state on failure — string (named terminal ref) or inline object (see [Inline Error Shorthand](#inline-error-shorthand)) |
| `retry` | object | No | Retry configuration (same as step retry) |

### Operation Output

Operation results are captured as structured data:

| Field | Type | Description |
|-------|------|-------------|
| `{{.states.step_name.Output}}` | string | Raw JSON response |
| `{{.states.step_name.Response.field}}` | any | Parsed field from structured output |

### Output Interpolation

Chain operations by referencing previous step outputs:

```yaml
states:
  initial: get_issue

  get_issue:
    type: operation
    operation: github.get_issue
    inputs:
      number: "{{.inputs.issue_number}}"
    on_success: show_title
    on_failure: error

  show_title:
    type: step
    command: echo "Issue: {{.states.get_issue.Response.title}}"
    on_success: done
    on_failure: error

  done:
    type: terminal
    status: success

  error:
    type: terminal
    status: failure
```

### GitHub Operations

AWF includes a built-in GitHub plugin with 8 declarative operations. Authentication is handled automatically via `gh` CLI or `GITHUB_TOKEN` environment variable. The repository is auto-detected from git remote when the `repo` input is omitted.

#### Issue & PR Operations

| Operation | Description | Required Inputs | Outputs |
|-----------|-------------|-----------------|---------|
| `github.get_issue` | Retrieve issue data | `number` | `number`, `title`, `body`, `state`, `labels` |
| `github.get_pr` | Retrieve pull request data | `number` | `number`, `title`, `body`, `state`, `headRefName`, `baseRefName`, `mergeable`, `mergedAt`, `labels` |
| `github.create_issue` | Create a new issue | `title` | `number`, `url` |
| `github.create_pr` | Create a new pull request | `title`, `head`, `base` | `number`, `url`, `already_exists` |
| `github.add_labels` | Add labels to issue or PR | `number`, `labels` | `labels` |
| `github.add_comment` | Add a comment | `number`, `body` | `comment_id`, `url` |
| `github.list_comments` | List comments | `number` | `comments`, `total` |

#### Common Optional Inputs

All GitHub operations accept these optional inputs:

| Input | Type | Description |
|-------|------|-------------|
| `repo` | string | Repository in `owner/repo` format (auto-detected from git remote if omitted) |
| `fields` | array | Fields to include in output (limits data returned, supported by get operations) |

#### Examples

**Create a pull request:**

```yaml
create_pr:
  type: operation
  operation: github.create_pr
  inputs:
    title: "feat: add login page"
    head: feature/login
    base: main
    body: "Implements the login UI"
    draft: true
  on_success: next
  on_failure: error
```

**Add labels to an issue:**

```yaml
label_issue:
  type: operation
  operation: github.add_labels
  inputs:
    number: "{{.inputs.issue_number}}"
    labels: ["bug", "priority-high"]
  on_success: done
  on_failure: error
```

### Batch Operations

Execute multiple GitHub operations concurrently using `github.batch`.

```yaml
label_multiple:
  type: operation
  operation: github.batch
  inputs:
    strategy: best_effort
    concurrency: 3
    operations:
      - name: github.add_labels
        number: 1
        labels: ["reviewed"]
      - name: github.add_labels
        number: 2
        labels: ["reviewed"]
  on_success: done
  on_failure: error
```

#### Batch Inputs

| Input | Type | Default | Description |
|-------|------|---------|-------------|
| `operations` | array | - | Array of operation definitions (each with `name` and operation-specific inputs) |
| `strategy` | string | `best_effort` | Execution strategy |
| `concurrency` | int | 3 | Maximum concurrent operations |

#### Batch Strategies

| Strategy | Description |
|----------|-------------|
| `all_succeed` | All operations must succeed; cancels remaining on first failure |
| `any_succeed` | Succeed if at least one operation succeeds |
| `best_effort` | Complete all operations, collect all results regardless of failures |

#### Batch Outputs

| Output | Type | Description |
|--------|------|-------------|
| `total` | int | Total operations attempted |
| `succeeded` | int | Successfully completed count |
| `failed` | int | Failed operation count |
| `results` | array | Individual operation results |

### Notification Operations

AWF supports the legacy `notify.send` provider and the standalone `notifier.*` plugin. Use the plugin when an installed adapter should be selected by plugin configuration or per operation; enable the plugin before validating or running the workflow.

```yaml
notify_complete:
  type: operation
  operation: notify.send
  inputs:
    backend: desktop
    title: "awf commit"
    message: "{{.states.summary.Output}}"
  timeout: 10s
  on_success: done
  on_failure: done
  continue_on_error: true
```

#### Notification Inputs

| Input | Type | Required | Description |
|-------|------|----------|-------------|
| `backend` | string | Yes | `desktop`, `ntfy`, `slack`, `webhook` |
| `message` | string | Yes | Notification body |
| `title` | string | No | Title (defaults to "AWF Workflow") |
| `priority` | string | No | `low`, `default`, `high` |
| `topic` | string | No | ntfy topic (required for `ntfy`) |
| `webhook_url` | string | No | URL (required for `webhook`) |
| `channel` | string | No | Slack channel override |

#### Notification Outputs

| Output | Type | Description |
|--------|------|-------------|
| `backend` | string | Which backend handled the notification |
| `status` | string | HTTP status or confirmation |
| `response` | string | Response body |

For `notifier.send`, `notifier.update`, `notifier.react`, and `notifier.upload`, see the [Notifier Reference](notifier.md). It documents defaults, rich payload forwarding, adapter delegation, and compatibility behavior. The facade uses `text` rather than the legacy `message` input.

### Tracker Operations

Use the standalone `tracker` plugin for backend-neutral issue operations. Configure a default backend or set `inputs.backend` per step; the operation-level value wins. Install and enable both Tracker and the selected adapter before validation or execution.

```yaml
create_issue:
  type: operation
  operation: tracker.create_issue
  inputs:
    backend: jira
    project: PLATFORM
    title: "Investigate missing export"
    description: "The export completed without creating a file."
  on_success: done
  on_failure: error
```

The six operations are `tracker.create_issue`, `tracker.update_issue`, `tracker.transition`, `tracker.add_comment`, `tracker.get_issue`, and `tracker.search`. See the [Tracker Reference](tracker.md) for required inputs, normalized outputs, adapter rules, and local installation. For provider-specific operations, see the [Jira adapter](tracker-jira.md) and [Linear adapter](tracker-linear.md) references.

## Call Workflow State

Execute sub-workflows with input/output mapping:

Put `workflow`, `inputs`, `outputs`, and `timeout` directly under the state. Do not nest these options under a `call_workflow:` key; that form fails validation.

```yaml
run_tests:
  type: call_workflow
  workflow: test-suite
  inputs:
    project: "{{.inputs.project}}"
    coverage: true
  outputs:
    test_results: result
    coverage_pct: coverage
  on_success: deploy
  on_failure: error
```

| Option | Type | Description |
|--------|------|-------------|
| `workflow` | string | Sub-workflow name |
| `inputs` | map | Input mapping (parent → child) |
| `outputs` | map | Output mapping (child → parent) |
| `on_success` | string | Next state on success |
| `on_failure` | string or object | Next state on failure — string (named terminal ref) or inline object (see [Inline Error Shorthand](#inline-error-shorthand)) |

**Safety:** Circular call detection prevents infinite recursion.

### Child prerequisites and failure handling

Before starting a child workflow, AWF checks the child's top-level `requires` block. No child hook or step runs when a prerequisite is missing. Route the failure through the parent `call_workflow` state's `on_failure`, the same route used for ordinary child execution errors.

```yaml
# parent.yaml
name: parent
states:
  initial: run_child
  run_child:
    type: call_workflow
    workflow: child
    on_success: done
    on_failure: recovered
  recovered:
    type: step
    command: echo "Child unavailable; continuing"
    on_success: done
  done:
    type: terminal
    status: success
```

```yaml
# child.yaml
name: child
requires:
  plugins:
    absent-plugin: ">=0.1.0"
states:
  initial: work
  work:
    type: step
    command: echo "This does not run until the prerequisite is available"
    on_success: done
  done:
    type: terminal
    status: success
```

If the parent does not define `on_failure`, AWF does not enter the child: it reports the missing plugin by name and exits with code `3`.

### Pack Workflow Resolution

When a workflow runs inside a pack (via `awf run <pack>/<workflow>` or a call from another pack workflow), `call_workflow` resolves names against the effective pack on that execution:

| Reference form | Resolution |
|----------------|------------|
| `workflow: helper` | Pack's own `workflows/helper.yaml` (intra-pack) |
| `workflow: speckit/helper` | Installed pack `speckit`, workflow `helper.yaml` (cross-pack) |
| `workflow: my-local-wf` (no slash, not in pack) | Local `.awf/workflows/my-local-wf.yaml` |

Unnamespaced references (`helper`) resolve to the current workflow's pack first, enabling intra-pack composition at every nesting level. A child loaded from another pack gets that target pack as its effective context, so a further unqualified call resolves inside the child pack rather than the original caller's pack. An explicit `<pack>/<workflow>` reference always selects that pack. Local workflow fallback remains available when no matching pack workflow exists.

Pack context is scoped to the execution branch. After a child returns, the caller's context is restored; parallel branches do not share or overwrite one another's pack context. Use the same rule for `command`, `dir`, `script_file`, and `prompt_file` values containing `{{.awf.scripts_dir}}` or `{{.awf.prompts_dir}}`: resolve them using the workflow executing that state, including project-local overrides before the embedded pack file.

```yaml
# Inside a pack workflow: calls pack's own helper.yaml
run_helper:
  type: call_workflow
  workflow: helper
  inputs:
    data: "{{.inputs.data}}"
  on_success: done

# Cross-pack: explicitly namespace the target pack
run_external:
  type: call_workflow
  workflow: other-pack/utility
  inputs:
    data: "{{.inputs.data}}"
  on_success: done
```

For example, if `source/parent` calls `utils/helper`, and `helper` calls `leaf` without a prefix, the last call resolves to `utils/leaf`. It must not fall back to `source/leaf` merely because `source/parent` was the top-level entry point.

```yaml
# source/parent.yaml
name: parent
version: "1.0.0"
states:
  initial: call_utils
  call_utils:
    type: call_workflow
    workflow: utils/helper
    on_success: done
  done:
    type: terminal
    status: success
```

```yaml
# utils/helper.yaml
name: helper
version: "1.0.0"
states:
  initial: call_leaf
  call_leaf:
    type: call_workflow
    workflow: leaf       # resolves to utils/leaf, not source/leaf
    on_success: done
  done:
    type: terminal
    status: success
```

### Using Call Workflow in Loops

Combine `for_each` with `call_workflow` to process multiple items. Loop items (especially complex objects) are automatically serialized to JSON:

```yaml
prepare_items:
  type: step
  command: |
    echo '[
      {"file":"main.go","language":"Go"},
      {"file":"app.py","language":"Python"},
      {"file":"index.js","language":"JavaScript"}
    ]'
  capture:
    stdout: items_json
  on_success: process_files

process_files:
  type: for_each
  items: "{{.states.prepare_items.Output}}"
  body:
    - analyze_file

analyze_file:
  type: call_workflow
  workflow: analyze-source-file
  inputs:
    # {{.loop.Item}} is automatically JSON-serialized for complex types
    file_info: "{{.loop.Item}}"
  outputs:
    analysis: file_analysis
  on_success: next

next:
  type: terminal
```

Child workflow receives properly formatted JSON input:

```yaml
name: analyze-source-file

inputs:
  - name: file_info
    type: string  # Receives JSON string

states:
  initial: parse
  parse:
    type: step
    command: |
      # Parse JSON input safely
      echo '{{.inputs.file_info}}' | jq -r '.file'
    on_success: done
  done:
    type: terminal

outputs:
  - name: file_analysis
    from: states.parse.output
```

## Agent State

Invoke AI agents (Claude, Codex, Gemini, Mistral Vibe, OpenCode, pi, OpenAI-Compatible, GitHub Copilot) with prompt templates.

### Basic Agent Step

```yaml
analyze:
  type: agent
  provider: claude
  prompt: |
    Analyze this code for issues:
    {{.inputs.code}}
  options:
    model: claude-sonnet-4-20250514
  timeout: 120
  on_success: review
  on_failure: error
```

### Agent Working Directory

Set `dir` to run the provider CLI in a step-specific directory. The value is interpolated like `command`, including `{{.env.*}}` and `{{.awf.*}}` variables, and must resolve to an existing directory.

```yaml
review:
  type: agent
  provider: opencode
  dir: "{{.states.fetch.Output}}/work"
  prompt_file: prompts/review.md
  on_success: done
```

`dir` applies to single-turn and conversation agent steps. For provider-specific behavior and precedence, see [Agent Steps - Working directory](agent-steps.md#working-directory).

### Conversation Mode

Interactive user-driven session (`mode: conversation`):

```yaml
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
```

> **Note**: `prompt` is sent as the first user message. AWF then prompts with `> ` for subsequent input. Empty line exits.

Cross-step session tracking with `continue_from`:

```yaml
step1:
  type: agent
  provider: claude
  prompt: "Analyze: {{.inputs.code}}"
  conversation: {}        # enables session tracking
  on_success: step2

step2:
  type: agent
  provider: claude
  prompt: "Focus on security issues."
  conversation:
    continue_from: step1  # resumes step1's session
  on_success: done
```

### Agent Options

| Option | Type | Required | Description |
|--------|------|----------|-------------|
| `provider` | string | Yes | `claude`, `codex`, `gemini`, `mistral_vibe`, `opencode`, `pi`, `openai_compatible`, `github_copilot` |
| `mode` | string | No | `single` (default) or `conversation` for multi-turn |
| `dir` | string | No | Provider working directory. Interpolated like `command`; the resolved directory must exist. Applies to single-turn and conversation steps. |
| `prompt` | string | Yes* | Prompt template (supports `{{.inputs.*}}` and `{{.states.*}}` interpolation) |
| `prompt_file` | string | No* | Path to external prompt template file (mutually exclusive with `prompt`) |
| `role` | string | No | Role name or path — loads `AGENTS.md` as system prompt (see [Agent Roles Reference](agent-roles.md)) |
| `skills` | list | No | Skill names or paths injected as `<skill_content>` XML before the prompt (see [Skills Reference](skills.md)) |
| `system_prompt` | string | No | System message; prepended by role content when `role:` is also set |
| `output_format` | string | No | Post-processing format: `json` (strip fences + validate JSON) or `text` (strip fences only) |
| `conversation` | object | No | Conversation configuration (required if mode=conversation) |
| `options` | map | No | Provider options; string values support the full interpolation context recursively through nested maps and lists (see [Agent Steps - Option Template Interpolation](agent-steps.md#option-template-interpolation)). OpenCode also supports `fork: true` to branch a resumed session. |
| `timeout` | int/string | No | Optional local deadline in seconds (`120`) or as a Go duration (`"2m"`, `"1m30s"`). Omission, `0`, and positive values have distinct semantics; see [Execution timeouts](timeouts.md). |
| `on_success` | string | No | Next state on success |
| `on_failure` | string or object | No | Next state on failure — string (named terminal ref) or inline object (see [Inline Error Shorthand](#inline-error-shorthand)) |

### Conversation Configuration

| Option | Type | Default | Description |
|--------|------|---------|-------------|
| `continue_from` | string | - | Step name to resume session from (validated at `awf validate`) |
| `session` | string | - | Provider session ID to seed; supports input/state interpolation and cannot be combined with `continue_from` |

Use `session` for an externally obtained session ID. Empty values start a new session; provider-specific resume behavior and validation rules are documented in [Conversation Mode - Seed a session](conversation-steps.md#seed-a-session).

> **Breaking change**: `max_turns`, `max_context_tokens`, `strategy`, `stop_condition`, and `inject_context` were removed. YAML parsing rejects them with actionable errors. See [Conversation Mode](conversation-steps.md#breaking-changes-from-automated-loop-model) for migration guidance.

### Agent Output

| Field | Type | Description |
|-------|------|-------------|
| `{{.states.step.Output}}` | string | Raw response text (or cleaned text if `output_format` is set) |
| `{{.states.step.Response}}` | object | Parsed JSON response (automatic heuristic) |
| `{{.states.step.JSON}}` | object | Parsed JSON from `output_format: json` (explicit) |
| `{{.states.step.Tokens}}` | object | Token usage metadata |
| `{{.states.step.CostUSD}}` | float | Provider-reported cost in US dollars; zero when unavailable |
| `{{.states.step.SessionID}}` | string | Provider session ID; empty when the step has no conversation |
| `{{.states.step.conversation}}` | object | Conversation state (if mode=conversation) |

### OpenAI-Compatible Provider

```yaml
my_ai:
  type: agent
  provider: openai_compatible
  prompt: "Analyze: {{.inputs.data}}"
  options:
    base_url: "http://localhost:11434/v1"
    model: "llama3"
  on_success: next
```

> **Breaking Change (v0.6.6)**: `provider: custom` and the `command` field have been removed. Use `provider: openai_compatible` instead. See [Agent Steps - OpenAI-Compatible Provider](agent-steps.md#openai-compatible-provider) for full options.

\* Use `prompt` or `prompt_file` (mutually exclusive). `prompt` serves as the first user message in conversation mode. See [Agent Steps - External Prompt Files](agent-steps.md#external-prompt-files) for `prompt_file` details.

**Details:** [Agent Steps Reference](agent-steps.md) | [Conversation Mode](conversation-steps.md)

## Retry Configuration

```yaml
retry:
  max_attempts: 5                    # >= 1, validated at awf validate time
  initial_delay: 1s                  # Go duration string ("500ms", "2s", "1m")
  max_delay: 30s                     # Omitting does NOT cap delays (fixed: was silently zeroing)
  backoff: exponential               # constant, linear, exponential
  multiplier: 2                      # Default: 2.0 when omitted (fixed: was defaulting to 0)
  jitter: 0.1                        # Range: [0.0, 1.0]
  retryable_exit_codes: [1, 22]      # Only retry on specific exit codes
```

**Backoff Strategies:**
- `constant` - Always initial_delay
- `linear` - initial_delay * attempt
- `exponential` - initial_delay * multiplier^(attempt-1)

**Validation:** `RetryConfig.Validate()` checks `max_attempts >= 1`, valid backoff strategy, `jitter` in `[0.0, 1.0]`, `multiplier >= 0`, and valid duration strings. Errors surfaced at `awf validate` time.

## Conditional Transitions

```yaml
process:
  type: step
  command: analyze.sh
  transitions:
    - when: "states.process.ExitCode == 0 and inputs.mode == 'full'"
      goto: full_report
    - when: "states.process.ExitCode == 0"
      goto: summary_report
    - goto: error  # default
```

### Exit Code Routing Examples

Route based on command exit codes:

```yaml
test_runner:
  type: step
  command: pytest
  transitions:
    - when: "states.test_runner.ExitCode == 0"
      goto: deploy
    - when: "states.test_runner.ExitCode > 1"
      goto: critical_failure
    - when: "states.test_runner.ExitCode != 0"  # Catch exit code 1
      goto: report_warnings
    - goto: unknown_error
```

### Output-Based Routing Examples

Route based on command output:

```yaml
check_config:
  type: step
  command: validate-config.sh
  transitions:
    - when: "states.check_config.Output contains 'READY'"
      goto: deploy
    - when: "states.check_config.Output contains 'WARNING'"
      goto: review_config
    - goto: abort
```

### Combined Routing

Mix exit code and output conditions:

```yaml
build:
  type: step
  command: make build
  transitions:
    - when: "states.build.ExitCode == 0 and states.build.Output contains 'OPTIMIZED'"
      goto: fast_deploy
    - when: "states.build.ExitCode == 0"
      goto: standard_deploy
    - goto: fix_errors
```

### Supported Operators

| Type | Operators |
|------|-----------|
| Comparison | `==`, `!=`, `<`, `>`, `<=`, `>=` (numeric for ExitCode, string for Output) |
| Logical | `and`, `or`, `not` |
| String | `contains`, `startsWith`, `endsWith` |
| Grouping | `(expr)` |

### Available Variables

| Variable | Description |
|----------|-------------|
| `inputs.name` | Input values |
| `states.step_name.ExitCode` | Step exit code (integer, POSIX 0-255) |
| `states.step_name.Output` | Step output (string) |
| `env.VAR_NAME` | Environment variables |

### Transition Evaluation

- Transitions are evaluated **on both success and failure paths** (non-zero exit codes, execution errors, and timeouts included)
- Transitions are evaluated **in order**; first matching condition wins
- When a transition matches, it **takes priority** over `on_success`, `on_failure`, and `continue_on_error` (including in `handleExecutionError` paths)
- A transition without `when` acts as **default fallback**
- If no transition matches and no default fallback exists, falls back to legacy `on_success`/`on_failure` behavior

**Namespaces (PascalCase):** `states.X.Output`, `inputs.X`, `Context.RetryCount`, `Error.Message`, `Loop.Index`

> **v0.5.20**: Expression context uses PascalCase. Lowercase auto-converts for backward compatibility.

## Inline Error Shorthand

Instead of defining separate terminal states for every error path, use inline `on_failure` objects:

```yaml
states:
  initial: deploy

  deploy:
    type: step
    command: ./deploy.sh
    on_success: done
    on_failure: {message: "Deploy failed: {{.states.deploy.Output}}", status: 2}

  done:
    type: terminal
    status: success
```

The inline object is synthesized into an anonymous terminal step at parse time. No changes to the execution engine.

### Inline Object Fields

| Field | Type | Required | Default | Description |
|-------|------|----------|---------|-------------|
| `message` | string | Yes | - | Error message template (supports full interpolation) |
| `status` | int | No | 1 | Process exit code (POSIX 0-255) |

### Rules

- `message` must be non-empty — `awf validate` reports clear errors otherwise
- `message` supports `{{.inputs.*}}`, `{{.states.*}}`, `{{.env.*}}` interpolation at runtime
- `status` defaults to exit code `1` when omitted
- Works on all step types: `step`, `agent`, `operation`, `parallel`, `call_workflow`
- Works in parallel step branches
- String form `on_failure: step_name` remains unchanged and takes precedence when both forms could apply

### Examples

Agent step with inline error:

```yaml
analyze:
  type: agent
  provider: claude
  prompt: "Review: {{.inputs.code}}"
  timeout: 120
  on_success: done
  on_failure: {message: "Agent analysis failed", status: 3}
```

Minimal form (status defaults to 1):

```yaml
build:
  type: step
  command: make build
  on_success: deploy
  on_failure: {message: "Build failed"}
```

Message with interpolation:

```yaml
test:
  type: step
  command: pytest
  on_success: deploy
  on_failure: {message: "Tests failed with exit code {{.states.test.ExitCode}}: {{.states.test.Output}}", status: 2}
```

## Input Definitions

```yaml
inputs:
  - name: file_path
    type: string
    required: true
    validation:
      file_exists: true
      file_extension: [".go", ".py"]

  - name: count
    type: integer
    default: 10
    validation:
      min: 1
      max: 100

  - name: env
    type: string
    validation:
      enum: [dev, staging, prod]

  - name: debug
    type: boolean
    default: false
```

**Validation Rules:**
- `pattern` - Regex match
- `enum` - Allowed values (interactive mode shows numbered selection for <=9 options)
- `min`/`max` - Integer bounds
- `file_exists` - Must exist
- `file_extension` - Allowed extensions

**Interactive Input Collection:**

When required inputs are missing in terminal, AWF prompts automatically. Enum inputs show numbered options:

```bash
$ awf run deploy
env (string, required)
Options:
  1. dev
  2. staging
  3. prod
Select (1-3): 2
```

See [Interactive Inputs](interactive-inputs.md) for details.

## Variable Interpolation

State property names must be uppercase (Go template convention):

```yaml
# Inputs
command: echo "{{.inputs.variable_name}}"

# Previous outputs (uppercase required)
command: echo "{{.states.step_name.Output}}"
command: echo "Exit: {{.states.step_name.ExitCode}}"
command: echo "Error: {{.states.step_name.Stderr}}"

# Workflow metadata
command: echo "ID: {{.workflow.id}}"

# Environment
command: echo "{{.env.HOME}}"

# Loop context (PascalCase)
command: echo "{{.loop.Item}} ({{.loop.Index1}}/{{.loop.Length}})"
```

> **Breaking Change (v0.5.12)**: Lowercase state properties (`.output`, `.exit_code`) were never functional. Use `awf validate` to detect casing issues.

## Hooks

```yaml
my_step:
  type: step
  command: main-command
  pre_hook:
    command: echo "Before"
  post_hook:
    command: echo "After"
```
