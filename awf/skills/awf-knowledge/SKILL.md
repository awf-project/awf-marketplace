---
name: awf-knowledge
description: |
  AWF (AI Workflow CLI) - Go CLI for orchestrating AI agents via YAML workflows.
  Use when: (1) Creating workflows, (2) Understanding AWF syntax,
  (3) Debugging workflow issues, (4) Using AWF CLI commands,
  (5) Developing features for AWF project.
---

# AWF CLI

Use AWF to orchestrate agents, shell commands, and plugin operations as YAML state machines. Read the reference matching the task; the tables below route to details rather than prescribing a full setup sequence.

## Choose the task

| Task | References / action |
|------|---------------------|
| Create or edit a workflow | [Workflow syntax](references/workflow-syntax.md), then the relevant state type below |
| Inspect workflow contracts or build an editor | [Schema and migration](references/schema.md), [step catalog](references/step-catalog.md) |
| Migrate a workflow schema | Preview with `awf migrate`; [schema and migration](references/schema.md) |
| Audit outdated configuration or prepare an upgrade | [awf-modernize](../awf-modernize/SKILL.md) |
| Diagnose validation or execution failures | `awf validate <file>`; [validation](references/validation.md), [exit codes](references/exit-codes.md) |
| Run, resume, install, or inspect workflows | [CLI commands](references/cli-commands.md), [interactive inputs](references/interactive-inputs.md), [upgrade](references/upgrade.md) |
| Configure project defaults | [Configuration](references/configuration.md) |
| Set execution deadlines or diagnose cancellation | [Execution timeouts](references/timeouts.md) |
| Find current CLI guides | [Documentation](references/installation.md#documentation) |
| Develop AWF itself | [Architecture](references/architecture.md), [code quality](references/code-quality.md), [testing](references/testing.md) |

For current CLI guides, use the [shared AWF documentation portal](https://docs.awf-project.ai/cli/). For version-sensitive syntax, inspect `awf --version` and the available command's `--help`; if bundled references conflict, resolve against the portal and the target release's source/tests at https://github.com/awf-project/cli. Marketplace versions and workflow `version:` fields are independent of the CLI version.

## Minimal workflow

```yaml
name: hello
version: "1.0.0"
inputs:
  - name: name
    type: string
    default: World
states:
  initial: greet
  greet:
    type: step
    command: echo "Hello, {{.inputs.name}}!"
    on_success: done
  done:
    type: terminal
    status: success
```

Store project workflows in `.awf/workflows/`. Initialize with `awf init` only when project scaffolding is needed. Validate the explicit file path before running; validation does not execute workflow steps. Actual execution may invoke shell commands, agents, or external operations.

## Syntax that affects correctness

- Declare the workflow grammar under `schema.id` and `schema.version`; keep the top-level `version` for the author's workflow revision. Validate historical documents against their declared or inferred schema—never apply the newest catalog implicitly. See [Schema and migration](references/schema.md).
- Templates: `{{.inputs.name}}`, `{{.states.build.Output}}`, `{{.states.review.SessionID}}`, `{{.env.HOME}}`, and `{{.awf.scripts_dir}}`. State properties use PascalCase; user JSON keys under `Response` or `JSON` retain their original casing. Validation recognizes the built-in `awf` namespace and defers injected directory resolution to runtime; unknown namespaces remain errors. See [Interpolation](references/interpolation.md) and [Validation](references/validation.md).
- Expressions differ from Go templates: `when: "states.build.ExitCode == 0"`. Ordered transitions use the first match and can override success/failure routing, including execution errors. Preserve the fallback.
- Agent prompts accept `prompt` or `prompt_file`; shell states accept `command` or `script_file`. Use one form per pair. Inline prompts are valid; preprocessing steps are needed only when the prompt actually requires preprocessing.
- The `pi` agent provider requires `options.model`; it resumes tracked sessions with pi's session ID and rejects `mcp_proxy`. See [Agent steps](references/agent-steps.md#pi).
- Codex defaults to a read-only sandbox. Set `options.sandbox` to `read-only`, `workspace-write`, or `danger-full-access` to pass `--sandbox` to `codex exec`; do not combine it with `dangerously_skip_permissions`, and use only `read-only` when `mcp_proxy.intercept_builtins` is enabled. See [Codex options](references/agent-steps.md#codex-openai).
- OpenCode supports `options.agent`, up to 100 `options.files`, `options.archived`, `options.fork` for branching a resumed session, and ordered `options.permissions`; permissions require `agent` and use last-match-wins rules. See [OpenCode options](references/agent-steps.md#opencode).
- `dir` sets the working directory for both shell and agent steps, including `mode: conversation`; it supports the same interpolation as `command` and must resolve to an existing directory. See [Agent steps - Working directory](references/agent-steps.md#working-directory).
- Agent option strings use the same interpolation context as prompts, recursively through nested maps and lists. See [Agent steps](references/agent-steps.md#option-template-interpolation).
- `Response` is heuristic JSON parsing; `output_format: json` with `JSON` access adds explicit validation and can fail the state.
- Named workflow resolution differs from paths: an existing local file can be passed directly; `<pack>/<workflow>` identifies an installed pack. Use explicit paths when validating edits. A top-level pack run records its pack in persisted execution state, so `awf resume` reloads the workflow from that pack and restores pack-aware `{{.awf.*}}` paths; local runs and older state without a pack name keep the existing behavior. See [CLI commands](references/cli-commands.md#awf-resume) and [Interpolation](references/interpolation.md#3-tier-resolution-inside-pack-workflows).
- `call_workflow` executes targets loaded from installed packs as well as local workflows, including when a pack workflow is started through `awf serve`. Resolve each call against the effective pack of the currently executing workflow: an unnamespaced child stays in that pack, while `<pack>/<workflow>` selects an explicit pack. The child receives its own pack context for nested unqualified calls and for `{{.awf.*}}` paths; the caller's context is restored after return, including across parallel branches. See [Workflow syntax](references/workflow-syntax.md#pack-workflow-resolution), [HTTP REST API](references/api.md#pack-context-for-api-runs), and [Interpolation](references/interpolation.md#3-tier-resolution-inside-pack-workflows).
- A `call_workflow` checks the child workflow's plugin prerequisites before running any child hook or step. A missing prerequisite follows the parent call state's `on_failure` route just like an ordinary child execution error; without a failure route, AWF preserves the missing-plugin diagnostic and exits with code `3`. See [Call Workflow State](references/workflow-syntax.md#call-workflow-state).
- Run, resume, and serve use the same execution setup: validate the effective workflow, resolve roles and agent aliases, configure MCP/tool policies, check provider readiness, and verify required conversation input before execution. `run` and `resume` preserve their preflight side-effect boundary; `serve` applies the same role and tool defaults to each HTTP execution. See [Agent aliases](references/configuration.md#agent-aliases), [Agent roles](references/agent-roles.md), and [MCP proxy](references/mcp-proxy.md#execution-scoping).
- Set the optional top-level `project_reference` in `.awf/config.yaml` to attach an opaque attribution value to telemetry. AWF preserves it through run, resume, nested, isolated, interactive, HTTP, ACP, and TUI executions, including persisted execution state, audit records, plugin event metadata, and tracing spans. It does not affect workflow behavior or authorization; unset or legacy executions omit the field. See [Project reference](references/configuration.md#project-reference), [Audit trail](references/audit-trail.md#project-reference), [Plugin events](references/plugin-events.md#project-reference), and [Tracing](references/tracing.md#project-reference).
- Workflows can declare required AWF and agent plugins with top-level `requires`; `awf validate`, `awf validate --dir`, and every `awf run` mode (full, `--step`, and `--interactive`) check these requirements before prompts, skills, operations, steps, interactive state initialization, or targeted-step template expansion. AWF plugins must be installed and enabled and may use a semantic-version constraint; `--skip-plugins` skips both AWF- and agent-plugin requirement checks in every run mode without disabling other validation. See [Requirements](references/workflow-syntax.md#requirements) and [Validation](references/validation.md).
- Workflow-pack commands discover actual plugin state before reporting dependencies: `workflow info` and `workflow install` show each dependency once with status and requested constraints, while `workflow update` reports only unmet or unverifiable requirements. Missing plugins get install advice, disabled plugins get an enable command, and version conflicts get a compatible AWF-release or plugin-version recommendation. Pack commands do not change plugin state. See [Workflow packs](references/cli-commands.md#awf-workflow).
- Install a plugin locally by default, or use `awf plugin install <owner/repo> --global` for the shared XDG plugin directory. `AWF_PLUGINS_PATH` is an exclusive discovery/install override; local and global copies may coexist, with local discovery taking precedence. Installation commits and checksum state are transactional and scoped to each installed copy. See [CLI commands](references/cli-commands.md#awf-plugin-install-flags) and [Plugins](references/plugins.md#installation-scope-and-integrity).
- Scaffold a portable operation contract with `awf plugin init <name> --kind canonical-port`; use the generated adapter interface, offline mock, schemas, contract tests, and demo before selecting a backend. The default `--kind operation` scaffold remains the generic echo plugin. See [Canonical ports](references/canonical-ports.md) and [CLI commands](references/cli-commands.md#awf-plugin-init).
- `awf validate` uses the same enabled operation registry as execution: built-in GitHub, HTTP, and legacy notification providers plus discovered external plugin operations. It checks operation names and inputs, plugin step types, MCP proxy bindings, and plugin validators. It does not resolve agent aliases or check provider readiness; an unknown provider or alias fails during `run` or `resume` preflight. Use `--skip-plugins` to avoid starting plugin processes; external operations and step types then remain unknown and fail validation. `validate --dir` also checks each file's workflow prerequisites, operation names, and inputs, while retaining per-file results and continuing across mixed-validity directories; it does not run plugin validators or the other project-level analyzers. `--pack` uses the full plugin-aware service. See [Validation](references/validation.md) and [MCP proxy](references/mcp-proxy.md).
- Loop `body` references participate in execution order, default continuation, and reachability; use `on_complete` for the post-loop target. Failed body steps can route to an explicit target in the same body even with `continue_on_error: false`; external failure escapes remain fatal. See [Loops](references/loop.md) and [Validation](references/validation.md).
- Loop bodies use the shared step dispatcher, so `operation` steps execute normally in both `for_each` and `while` loops; `for_each` operation inputs can interpolate `{{.loop.Item}}`. See [Loops](references/loop.md#operations-in-loop-bodies).
- Finalize every started attempt as exactly one validated workflow outcome: `success`, `failure`, or `cancellation`. Success uses exit code `0`; failures and cancellations use a non-zero code, preserving explicit codes and defaulting uncategorized outcomes to `3`. Project the same outcome into audit records, terminal domain-event metadata, and the root span's `workflow.outcome` attribute. Execution history preserves its existing `cancelled` status for cancellations, while audit records use `status: cancellation`; only `failure` receives OTLP error status. See [Audit trail](references/audit-trail.md) and [Tracing](references/tracing.md). Audit records, domain events, and OTLP spans share the allocated attempt correlation tuple (`workflow_id`, `attempt`, optional `parent_attempt_id`); nested workflows keep independent lineage.
- Execution deadlines are opt-in. Preserve omitted, explicit-zero, and positive timeout values through YAML, templates, dry runs, and resumes; child work inherits caller cancellation and cannot extend a parent deadline. See [Execution timeouts](references/timeouts.md).
- Resumes preserve workflow lineage: each attempt has its own run ID, a stable `workflow_id`, an ordinal `attempt`, and optional `resumed_from_id`. A resumed attempt starts with a fresh exit code, so audit and history report its result without changing the predecessor attempt. History persistence is idempotent, and status resolves a stable workflow ID to its latest attempt. See [History and attempt lineage](references/history-lineage.md).
- `awf serve` cancels active executions on SIGINT/SIGTERM, waits up to 5 seconds for their terminal history records, and records executions that still do not finish as `failed` instead of dropping them. See [HTTP REST API](references/api.md#shutdown-and-history-persistence).
- Probe `GET /api/health` for server liveness. It returns `200` with `{"status":"ok"}` without requiring workflow, facade, history, or plugin services. See [HTTP REST API](references/api.md#health).
- MCP/HTTP tool routing and transcript recording are execution-local: concurrent `run`, `resume`, and `serve` executions cannot share tool policies, provider routing, or recorder state. Tool calls remain recorded across conversation turns; `call_workflow` uses linked child transcripts and records failed child-call outcomes in the parent transcript, including failures before child execution starts. A transcript recorder initialization failure must not fail the workflow. See [MCP proxy](references/mcp-proxy.md#execution-scoping) and [transcript](references/transcript.md#linked-child-workflow-transcripts).
- `awf serve` supports `mode: conversation` workflows through session-scoped HTTP input: start the run, consume `input.required` over SSE, and send each reply to that execution's `/respond` route. Unbound HTTP input reads fail explicitly. See [HTTP interactive conversations](references/api.md#interactive-conversations-over-http).
- Plugin event delivery continues after run-context cancellation and drains queued events during unsubscribe for up to the host flush bound; slow or failed delivery can therefore delay exit and emits diagnostics. See [Plugin events](references/plugin-events.md#delivery-and-shutdown-semantics).
- Plugins can explicitly delegate operations to other live plugins through the host. Delegation is opt-in, exact-allow-listed, scope-bound, cycle-checked, cancellation-aware, and returns stable redacted errors; legacy plugins remain compatible. See [Plugin operation delegation](references/plugin-operation-delegation.md).
- The standalone Tracker plugin provides `tracker.create_issue`, `tracker.update_issue`, `tracker.transition`, `tracker.add_comment`, `tracker.get_issue`, and `tracker.search`. Install and enable it plus a Jira or Linear adapter; configure `plugins.json` or override the backend with `inputs.backend`. Jira and Linear also provide direct operations; see [Tracker](references/tracker.md), [Jira adapter](references/tracker-jira.md), and [Linear adapter](references/tracker-linear.md).
- The optional Eval plugin provides eight `eval.*` operations for local checks, composite scoring, and model-based judgment. Install and enable it before validation or execution; model operations require explicit `agent_evaluation.allowed_plugins` authorization and a tool-free Claude or OpenAI-compatible provider. See [Eval plugin](references/eval.md).
- `notifier.send`, `notifier.update`, `notifier.react`, and `notifier.upload` come from the optional Notifier router. Install the router and `notifier-slack` or `notifier-discord` separately, authorize exact adapter operations in the router manifest, and configure defaults in plugin state; `--skip-plugins` reports these operations as unknown. See [Notifier](references/notifier.md).
- Interactive conversation mode displays each assistant response before prompting for the next user message and keeps accepting input if conversation recording is unavailable. See [Conversations](references/conversation-steps.md#interactive-conversation-mode-conversation).
- Conversation steps can seed a provider session with `conversation.session`; it is interpolated like a prompt, cannot be combined with `continue_from`, and is unsupported by turn-only providers. See [Conversations](references/conversation-steps.md#seed-a-session).
- Agent steps persist provider-reported `Model` and billing as `CostUSD` in step state. `Model` is execution metadata, not an interpolation variable; transcript payloads and SSE step frames do not carry it. A provider that reports no model leaves `Model` empty, so the JSON field is omitted. Cost output distinguishes unavailable pricing (omit `cost_usd`) from an explicitly reported zero (serialize `cost_usd: 0`). Agent-call spans also project the effective provider/model and presence-aware input, output, cached-input, total, compatibility, and estimated token attributes; absent counts are omitted and explicit zero is retained. Failed Claude executions can retain partial output and the reported model while discarding malformed or unreliable usage. See [Agent steps](references/agent-steps.md#response-handling), [Tracing](references/tracing.md#agent-call-telemetry), [transcript](references/transcript.md#step-completion-payload), and [API](references/api.md#stream-execution-events-sse).
- Distributed tracing resolves endpoint and service name from CLI flags, project `telemetry:` config, then OTEL environment variables. Explicit OTLP endpoints keep their `http` or `https` scheme even when exporter environment variables are set. AWF removes only a trailing root slash. `awf run` and `awf resume` also accept `--otel-profile=minimal`; config supplies the default and the explicit flag wins. Minimal telemetry exports only reviewed correlation, outcome, execution, failure classification, provider/model, and token-usage fields; invalid profiles are user errors and tracer initialization failures fall back to no-op telemetry. See [Tracing](references/tracing.md) and [Plugin events](references/plugin-events.md#retry-correlation).
- Schema discovery is read-only: `awf schema list`, `awf schema get <version>`, and `awf schema catalog <version>` expose core contracts and plugin metadata without running workflows. `--installed` reads static plugin manifests; `--environment` may start trusted enabled plugins. See [Step catalog](references/step-catalog.md) and [Plugin authoring](references/plugin-authoring.md).
- Migrations are preview-first. `awf migrate <workflow> --to <version>` returns a draft, diff, path, source revision, and diagnostics; `--write` requires the matching `--source-revision` and preserves raw YAML formatting and unknown fields. See [Schema and migration](references/schema.md).

## Read by feature

| Feature | Reference |
|---------|-----------|
| Agent providers, aliases, roles, options, output formatting | [Agent steps](references/agent-steps.md), [configuration](references/configuration.md#agent-aliases), [Agent roles](references/agent-roles.md) |
| Roles / reusable knowledge | [Agent roles](references/agent-roles.md), [skills](references/skills.md) |
| Session continuity / conversation mode | [Conversations](references/conversation-steps.md) |
| Variables, path overrides, template helpers | [Interpolation](references/interpolation.md) |
| Iteration and intra-body transitions | [Loops](references/loop.md) |
| Reusable state definitions | [Templates](references/templates.md) |
| Operations, custom state types, plugin scaffolding | [Plugins](references/plugins.md), [Canonical ports](references/canonical-ports.md), [plugin events](references/plugin-events.md), [plugin operation delegation](references/plugin-operation-delegation.md) |
| Built-in and external operations | [Plugins](references/plugins.md), [Notifier](references/notifier.md), [Tracker](references/tracker.md), [Jira adapter](references/tracker-jira.md), [Linear adapter](references/tracker-linear.md) |
| Workflow output evaluation | [Eval plugin](references/eval.md) |
| Docker images, containers, registries, or Compose | [Docker plugin](references/docker.md), [Plugins](references/plugins.md) |
| History, status, and repeated resumes | [History and attempt lineage](references/history-lineage.md), [CLI commands](references/cli-commands.md) |
| Per-step MCP tool access | [MCP proxy](references/mcp-proxy.md) |
| HTTP API, health checks, or interactive conversations | [API](references/api.md#health), [ACP server](references/acp-server.md), [TUI](references/tui.md) |
| Execution evidence / agent exchange | [Audit trail](references/audit-trail.md), [transcript](references/transcript.md) |
| Distributed tracing | [Tracing](references/tracing.md) |
| Deadlines, cancellation, timeout errors, and confidentiality | [Execution timeouts](references/timeouts.md) |
| Installation / complete examples | [Installation](references/installation.md), [examples](references/examples.md) |
| Schema lifecycle, migration, or raw YAML preservation | [Schema and migration](references/schema.md) |
| Workflow-builder catalogs | [Step catalog](references/step-catalog.md), [plugin authoring](references/plugin-authoring.md) |
