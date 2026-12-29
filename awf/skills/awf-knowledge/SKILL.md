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

- Use `schema.id` and `schema.version` for grammar and top-level `version` for workflow revision. Preview migrations with `awf migrate`. Preserve the source until the draft validates.
- Use Go templates for values (`{{.inputs.name}}`, `{{.states.build.Output}}`, `{{.env.HOME}}`). State properties use PascalCase. Preserve user JSON key casing. Quote the entire YAML scalar when a command contains a colon followed by a space.
- Expressions differ from Go templates: `when: "states.build.ExitCode == 0"`. Ordered transitions use the first match and can override success/failure routing, including execution errors. Preserve the fallback.
- Agent prompts accept `prompt` or `prompt_file`; shell states accept `command` or `script_file`. Use one form per pair. Inline prompts are valid; preprocessing steps are needed only when the prompt actually requires preprocessing.
- Set `dir` for the step working directory. Check provider-specific options before copying examples. The pi provider requires `options.model`. For Codex, avoid combining `options.sandbox` with `dangerously_skip_permissions`. Built-in interception requires read-only sandboxing.
- Use `output_format: json` and `JSON` for validated output. Treat `Response` as heuristic. Keep provider session IDs separate from workflow and attempt IDs.
- Check `requires`, agent readiness and MCP policies before execution. Route child failures explicitly. An unqualified child inherits its caller's pack. Use `<pack>/<workflow>` to switch packs.
- Distinguish omitted, zero and positive deadlines. Child work cannot extend the parent deadline. Keep loop body routing and continuation explicit.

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
