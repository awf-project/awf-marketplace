# Validation

## Execution Preflight

Workflow validation also selects the declared versioned workflow schema. An absent schema reference is inferred only when the document matches one schema unambiguously; ambiguous, malformed, unsupported future, and incompatible references remain validation errors. Validate historical files against their exact artifact rather than the newest schema. See [Workflow schemas and migration](schema.md).

`awf run` and `awf resume` apply a preflight gate after loading the workflow and before changing execution state. For `run`, prerequisite validation is also the gate for targeted-step and interactive setup: AWF must reject an unmet workflow requirement before expanding the targeted step, initializing interactive state, consuming input, or executing a step. Both commands resolve agent aliases and initialize enabled plugins before validating, so external operation and step-type providers are registered and event subscribers can observe a resumed execution. Keep preflight side-effect-free:

| Check | What AWF verifies | Side effect on rejection |
|-------|-------------------|--------------------------|
| Workflow | Effective saved inputs and CLI overrides satisfy workflow and input rules | No state mutation or execution |
| Operations | Every executable operation has a valid template and registered provider | No operation invocation |
| Agents | Agent templates and provider options are valid | No provider invocation |
| Provider readiness | Required CLI environment/configuration is available; unsupported non-interactive modes fail closed | No provider invocation or billable readiness probe |
| Conversation input | Required stdin is available without consuming it | No stdin consumption or execution |

```yaml
name: preflight-safe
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

For resume, validate the saved input snapshot after applying `--input` overrides before `--from` cleanup or execution. A rejected preflight leaves the persisted execution unchanged and does not create an audit start record. A successful preflight begins the audited attempt.

Resume shuts down initialized plugins on every exit path. If plugin initialization fails, resume fails before state cleanup or execution. Resume does not provide `--skip-plugins`.

### Workflow requirements

After structural validation, `awf validate`, `awf validate --dir`, and every `awf run` mode (full, `--step`, and `--interactive`) check the workflow's top-level [`requires`](workflow-syntax.md#requirements) block before loading prompt files, skills, or operations. In targeted-step mode, reject unmet requirements before template expansion or command execution. In interactive mode, reject them before interactive state initialization or stdin consumption. Each unmet AWF or agent-plugin requirement is reported separately. AWF-plugin requirements require an installed and enabled plugin; version constraints are checked when the plugin has a semantic version.

`--skip-plugins` skips both AWF- and agent-plugin requirement checks for every `run` mode, and prevents plugin startup. It does not disable structural, operation, input, or other non-prerequisite validation. Plugin operations and custom step types can therefore remain unknown or unavailable. Pack-manifest requirements are evaluated by pack commands only; they do not apply to every workflow in the pack. See [Workflow packs](cli-commands.md#awf-workflow) for status and warning behavior.

### Conversation seed validation

For an agent step, `conversation.session` and `conversation.continue_from` are mutually exclusive. `awf validate` accepts either alone, including empty values, and rejects both together with the step name. Runtime checks reject a `session` seed for providers that resume from turns alone. See [Conversation Mode - Seed a session](conversation-steps.md#seed-a-session).

### HTTP conversation input

The HTTP service installs a session-scoped input capability before validating a `mode: conversation` workflow. This lets the workflow pass conversation-input preflight without binding the server process to stdin. The capability is bound only while handling the matching execution's response route.

Do not treat an unbound HTTP input read as an empty response or a wait condition. AWF rejects it explicitly, so clients must send replies through `POST /api/executions/{id}/respond`. See [HTTP interactive conversations](api.md#interactive-conversations-over-http).

### Validation warning snapshots

When consuming validation warnings from a shared workflow service, treat `LastValidationWarnings()` as a snapshot of the latest completed validation. The service synchronizes concurrent access and returns a defensive copy; callers may modify their copy without changing service state. A later validation replaces the snapshot, including with an empty result.

## Plugin-aware workflow validation

`awf validate` initializes enabled plugins by default. It uses the same operation-provider composition as executable workflows: enabled built-in GitHub, HTTP, and legacy notification providers, followed by operation providers discovered from enabled external plugins. It also registers plugin step types and runs plugin validators. This keeps validation and execution consistent, including validation of MCP proxy configurations that reference known built-in or discovered external operations.

The standalone Notifier plugin supplies the `notifier.*` schemas and validator. With plugins enabled, validation reads the schema from the installed, enabled plugin; the plugin checks backend names before delegation, and AWF checks adapter availability and delegation permissions when handling the request. With `--skip-plugins`, `notifier.*` operations are unknown because AWF has no fallback schema. See [Notifier Reference](notifier.md).

The standalone Tracker plugin supplies the `tracker.*` schemas. Install and enable Tracker before validation so AWF can read those schemas; the selected Jira or Linear adapter must also be installed and enabled for execution. With `--skip-plugins`, `tracker.*` operations are unknown because external schemas are unavailable. Validation checks the workflow and inputs without executing an adapter operation. See [Tracker Reference](tracker.md).

Plugin initialization is scoped to `validate` and cleaned up on every exit path. Unrelated read commands do not start plugin processes. A plugin startup failure fails validation with `failed to initialize plugins`.

```yaml
name: plugin-operation
states:
  initial: say
  say:
    type: operation
    operation: echo.echo
    inputs:
      text: hello
    on_success: done
  done:
    type: terminal
    status: success
```

```bash
awf validate plugin-operation.yaml
awf validate plugin-operation.yaml --skip-plugins  # external echo.echo is unknown
```

Use `--skip-plugins` only when plugin startup and validator execution are intentionally out of scope. It skips plugin processes and validators; it does not make plugin operations or step types valid.

The same boundary applies to MCP proxy operation discovery: a workflow that validates with enabled plugins can fail with `--skip-plugins` when it references an external operation, because that operation is not discovered.

```yaml
name: discovered-operation
states:
  initial: inspect
  inspect:
    type: agent
    provider: claude
    prompt: "Inspect the repository"
    mcp_proxy:
      enabled: true
      allowed_tools:
        - read
      plugin_bindings:
        - plugin: awf-plugin-inspector
          tools:
            - inspect_repository
    on_success: done
  done:
    type: terminal
    status: success
```

```bash
awf validate discovered-operation.yaml              # discovers enabled providers
awf validate discovered-operation.yaml --skip-plugins # external operation is unknown
```

`--dir` uses the configured validation service and prerequisite registries for each workflow, so directory validation reports the same AWF and agent-plugin requirement failures as single-workflow validation. It preserves each file's validation result and prerequisite diagnostics, continues validating neighboring files, and redacts secrets in diagnostics. The directory service still uses the project operation provider: it checks that each operation exists and that its inputs satisfy the operation schema, including built-in operations, but does not run plugin validators or use the project template analyzer, skill repository, or other project-level analyzers. `--pack` uses the full plugin-aware service.

```yaml
# workflows/check-operation.yaml
name: check-operation
states:
  initial: request
  request:
    type: operation
    operation: http.request
    inputs:
      # url and method are required by the operation schema
      url: https://example.com/health
      method: GET
    on_success: done
  done:
    type: terminal
    status: success
```

```bash
awf validate --dir ./workflows
```

If a directory workflow names an unavailable operation, omits a required operation input, or declares an unavailable prerequisite, the directory command reports that workflow as failed and exits unsuccessfully without discarding results for valid neighbors. Use `--skip-plugins` when plugin startup and prerequisite checks are intentionally out of scope; plugin operations then remain unknown, while other validation still runs.

Provider preflight must not expose secrets in diagnostics. Notification configuration errors should identify supported backends deterministically; preserve the underlying execution error when one exists.

### Codex readiness

For `provider: codex`, readiness runs `codex login status` without invoking a model. Match the exact status line across both stdout and stderr; tolerate unrelated warnings, but fail closed when the command fails, output is malformed, or streams report contradictory statuses. Treat API-key authentication as authenticated. See [Agent Steps - Codex](agent-steps.md#codex-openai) for the provider configuration example.

### OpenCode readiness

For `provider: opencode`, readiness runs `opencode auth list --format json` and checks for stored connections without invoking a model. If the CLI does not support `--format`, fall back to the legacy text output. Fail closed when the command fails, output is malformed, or no authenticated connection is reported. See [Agent Steps - OpenCode authentication](agent-steps.md#opencode-authentication).

### pi readiness

For `provider: pi`, readiness runs `pi auth check --json` without invoking a model. The step must set `options.model` because pi's readiness check requires a target; without it, readiness is `status_unsupported`. See [Agent Steps - pi](agent-steps.md#pi).

## Model Validation

AWF validates model identifiers for Gemini and Codex providers at workflow validation time, before execution.

### Gemini Model Rules

| Rule | Pattern | Examples |
|------|---------|---------|
| Required prefix | `gemini-` | `gemini-2.0-flash`, `gemini-pro`, `gemini-1.5-pro` |
| Rejected | anything else | `gpt-4`, `flash`, `claude-sonnet` |

```bash
$ awf validate workflow.yaml
validation error: invalid Gemini model "flash": must start with "gemini-"
```

### Codex Model Rules

| Pattern | Examples |
|---------|---------|
| `gpt-` prefix | `gpt-4o`, `gpt-4o-mini` |
| `codex-` prefix | `codex-mini` |
| o-series (`o` + digit) | `o3`, `o1`, `o1-mini` |

Legacy names (e.g., `code-davinci`) are rejected:

```bash
$ awf validate workflow.yaml
validation error: invalid Codex model "code-davinci": use gpt-*, codex-*, or o-series (e.g. o3, o1-mini)
```

> Claude model validation is handled by the Claude CLI. AWF does not validate Claude model names.

For provider configuration, see [Agent Steps - Model Validation](agent-steps.md#model-validation).

---

## Template Namespace Validation

`awf validate` recognizes the built-in `awf` namespace used for injected AWF directories. References such as `{{.awf.scripts_dir}}` and `{{.awf.prompts_dir}}` are valid in command, directory, script, and prompt templates.

Validation checks the namespace but does not resolve injected paths. Resolve these variables at runtime, where local, pack, and global directory precedence applies. A missing runtime directory or file can still fail execution. References using an unknown namespace remain validation errors.

```yaml
name: runtime-awf-path
states:
  initial: run_script
  run_script:
    type: step
    command: "{{.awf.scripts_dir}}/checks.sh"
    on_success: done
  done:
    type: terminal
    status: success
```

Validate the workflow before execution:

```bash
awf validate runtime-awf-path.yaml
```

For directory variables and runtime resolution precedence, see [Interpolation - AWF Directory Context](interpolation.md#awf-directory-context).

---

## Template Casing Validation

**Added in v0.5.12**

AWF validates that state property references use uppercase names. This catches a common mistake where lowercase properties (`.output`, `.exit_code`) would silently fail with Go templates.

### Valid Properties

| Property | Description |
|----------|-------------|
| `.Output` | Command stdout (or cleaned text if `output_format` is set) |
| `.Stderr` | Command stderr |
| `.ExitCode` | Exit code |
| `.Status` | State status |
| `.Response` | Parsed JSON response (automatic heuristic) |
| `.JSON` | Parsed JSON from `output_format: json` (explicit) |
| `.TokensUsed` | Token usage metadata |
| `.CostUSD` | Provider-reported cost in US dollars; zero when unavailable |

### Validation Example

```bash
$ awf validate my-workflow
```

```
validation error: invalid state property casing
  - line 15: "states.build.output" should be "states.build.Output"
  - line 22: "states.test.exit_code" should be "states.test.ExitCode"
  - line 30: "states.analyze.json" should be "states.analyze.JSON"
```

### Migration

Update all workflow files to use uppercase:

```yaml
# Before (invalid)
command: echo "{{.states.build.output}}"
when: "states.test.exit_code == 0"

# After (valid)
command: echo "{{.states.build.Output}}"
when: "states.test.ExitCode == 0"
```

## Expression Syntax Validation

**Added in v0.5.33**

AWF validates expression syntax at workflow load time. This catches malformed expressions before execution, providing immediate feedback during `awf validate` or workflow loading.

### Validated Expressions

| Location | Example |
|----------|---------|
| Transition `when` | `when: "states.build.ExitCode == 0"` |
| While loop `condition` | `condition: "loop.index < 10"` |

### Validation Example

```bash
$ awf validate my-workflow
```

```
validation error: invalid expression syntax
  - states.check.transitions[0].when: unexpected token "=="
```

### Architecture Note

Expression validation uses the `ExpressionValidator` port (v0.5.33), which isolates the expr-lang dependency to the infrastructure layer. This maintains domain purity - the domain layer defines only a function type for validation injection. See [Architecture](architecture.md) for details.

## Expression Context Normalization

**Added in v0.5.20**

Expression evaluator now normalizes context namespaces to PascalCase:

| Namespace | Example Properties |
|-----------|-------------------|
| `Context` | `Context.RetryCount`, `Context.WorkflowID` |
| `Error` | `Error.Message`, `Error.Code` |
| `Loop` | `Loop.Index`, `Loop.First`, `Loop.Item` |

Lowercase references are automatically converted for backward compatibility:

```yaml
# These are equivalent (lowercase auto-normalized)
when: "context.retryCount > 0"    # Normalized to Context.RetryCount
when: "Context.RetryCount > 0"    # Preferred PascalCase
```

## Loop Reachability

`awf validate` includes loop body references and the loop's post-completion target in workflow reachability analysis. A `for_each` or `while` loop therefore does not make declared body steps or its `on_complete` target appear unreachable.

```yaml
name: validate-loop-graph

states:
  initial: check_files

  check_files:
    type: for_each
    items: '["config.yaml", "workflow.yaml"]'
    body:
      - inspect_file
      - record_result
    on_complete: done

  inspect_file:
    type: step
    command: test -f "{{.loop.Item}}"

  record_result:
    type: step
    command: echo "checked {{.loop.Item}}"

  done:
    type: terminal
    status: success
```

Validate the file explicitly:

```bash
awf validate validate-loop-graph.yaml
```

The graph also preserves declared body order for `for_each` and `while` loops. For loop continuation semantics and a `while` example, see [Loop Reference](loop.md#while-loops).

---

## Skill Reference Validation

`awf validate` checks all `skills:` entries on agent steps before runtime.

| Error code | Condition |
|------------|-----------|
| `skill_not_found` | Named skill not found in any discovery directory |
| `skill_missing_skillmd` | Skill directory found but contains no `SKILL.md` |
| `skill_empty_content` | `SKILL.md` exists but is empty after frontmatter stripping |

```bash
$ awf validate my-workflow
validation error: skill_not_found
  step "analyze": skill "code-review" not found in any skills directory
  searched: .awf/skills/, .agents/skills/, .claude/skills/, ...
```

For skill directory layout and discovery order, see [Skills Reference](skills.md).

---

# Input Validation

## Input Definition

```yaml
inputs:
  - name: email
    type: string
    required: true
    validation:
      pattern: "^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\\.[a-zA-Z]{2,}$"
```

## Supported Types

| Type | Example |
|------|---------|
| `string` | `"hello"` |
| `integer` | `42` |
| `boolean` | `true` |

## Validation Rules

### URL (v0.5.38)

```yaml
validation:
  url: true
```

Validates that the input is a properly formatted URL.

### Email (v0.5.38)

```yaml
validation:
  email: true
```

Validates that the input is a properly formatted email address.

### Pattern (regex)

```yaml
validation:
  pattern: "^v[0-9]+\\.[0-9]+\\.[0-9]+$"
```

### Enum (allowed values)

```yaml
validation:
  enum: [dev, staging, prod]
```

### Min/Max (numeric range)

```yaml
validation:
  min: 1
  max: 100
```

### File Exists

```yaml
validation:
  file_exists: true
```

### File Extension

```yaml
validation:
  file_extension: [".yaml", ".yml", ".json"]
```

## Combining Rules

```yaml
inputs:
  - name: config
    type: string
    required: true
    validation:
      file_exists: true
      file_extension: [".yaml", ".yml"]
```

## Error Handling

Validation errors are collected (non-fail-fast):

```bash
awf run deploy --input email=invalid --input count=999
```

```
input validation failed: 2 errors:
  - inputs.email: does not match pattern
  - inputs.count: value 999 exceeds maximum 100
```

Returns exit code 1 (User Error).

## JSON Error Output

```bash
awf run deploy --input email=invalid -f json
```

```json
{
  "success": false,
  "error": {
    "code": 1,
    "type": "validation_error",
    "details": {
      "errors": [
        {"input": "email", "rule": "pattern", "message": "does not match pattern"}
      ]
    }
  }
}
```

## Complete Example

```yaml
name: deploy
version: "1.0.0"

inputs:
  - name: env
    type: string
    required: true
    validation:
      enum: [dev, staging, prod]
  - name: version
    type: string
    required: true
    validation:
      pattern: "^v[0-9]+\\.[0-9]+\\.[0-9]+$"
  - name: config_file
    type: string
    required: true
    validation:
      file_exists: true
      file_extension: [".yaml", ".yml"]
  - name: replicas
    type: integer
    default: 2
    validation:
      min: 1
      max: 10
  - name: dry_run
    type: boolean
    default: false
```

## Best Practices

1. **Validate file inputs** - Use `file_exists`
2. **Use enums for fixed choices** - Prevents typos
3. **Set sensible defaults** - Reduce required inputs
4. **Combine rules** - Comprehensive validation
