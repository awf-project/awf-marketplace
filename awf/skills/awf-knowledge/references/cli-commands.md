# CLI Commands Reference

## Commands Overview

| Command | Description |
|---------|-------------|
| `awf init` | Initialize AWF in directory |
| `awf run <workflow>` | Execute a workflow |
| `awf run <pack>/<workflow>` | Execute workflow from installed pack |
| `awf run <workflow> --help` | Show workflow inputs |
| `awf resume [id]` | Resume interrupted workflow |
| `awf list` | List available workflows |
| `awf status <id>` | Show execution status |
| `awf validate <workflow>` | Validate syntax |
| `awf schema list` | List bundled workflow schema artifacts |
| `awf schema get <version>` | Show a workflow schema and plugin operation metadata |
| `awf schema catalog <version>` | Emit the core step catalog, optionally with plugin discovery |
| `awf migrate <workflow>` | Preview or save a workflow schema migration |
| `awf diagram <workflow>` | Generate workflow visualization |
| `awf history` | Show execution history |
| `awf config show` | Display project config |
| `awf providers list` | List registered agent providers (includes `mistral_vibe` and `pi`) |
| `awf plugin list` | List installed plugins |
| `awf plugin init <name>` | Scaffold a new operation plugin repository |
| `awf plugin install <owner/repo>` | Install plugin from GitHub Releases |
| `awf plugin update <name>` | Update installed plugin to latest release |
| `awf plugin remove <name>` | Remove installed plugin |
| `awf plugin search <query>` | Search GitHub for AWF plugins |
| `awf plugin verify [name]` | Verify plugin binary integrity (checksum) |
| `awf plugin enable <name>` | Enable a plugin |
| `awf plugin disable <name>` | Disable a plugin |
| `awf workflow install <owner/repo>` | Install workflow pack from GitHub Releases |
| `awf workflow list` | List installed workflow packs |
| `awf workflow info <name>` | Show pack manifest, plugin status, and README |
| `awf workflow update <name>` | Update installed workflow pack to latest release |
| `awf workflow search <query>` | Search GitHub for AWF workflow packs |
| `awf workflow remove <name>` | Remove installed workflow pack |
| `awf --version` | Show CLI version, commit, and build time |
| `awf completion <shell>` | Generate autocompletion |
| `awf upgrade [version]` | Self-update the AWF binary from GitHub Releases |
| `awf upgrade --check` | Check for a newer version without installing |
| `awf serve` | Start HTTP REST API server (`--host`, `--port 2511`) |
| `awf mcp serve` | Start stdio MCP server wrapping AWF plugins |
| `awf acp-serve` | Start stdio ACP server exposing workflows as JSON-RPC 2.0 slash commands |
| `awf tui` | Launch interactive full-screen terminal dashboard |

## Global Flags

| Flag | Description |
|------|-------------|
| `--verbose` | Verbose output; with `--output streaming`/`buffered` and agent steps, adds `[tool: Name(Arg)]` markers (no effect when `output_format: json`) |
| `--quiet, -q` | Suppress non-error output |
| `--no-color` | Disable colors |
| `--format, -f` | Output format: text, json, table, quiet |
| `--config` | Config file path |
| `--storage` | Storage directory path |
| `--log-level` | Log level: debug, info, warn, error |

## awf init

Initialize AWF in current directory.

```bash
awf init [--force] [--global]
```

| Flag | Description |
|------|-------------|
| `--force` | Overwrite existing files |
| `--global` | Create global prompts and scripts in `$XDG_CONFIG_HOME/awf/` |

Creates:
```
.awf.yaml
.awf/
├── workflows/example.yaml
├── templates/
├── prompts/           # Local prompts
└── scripts/           # Local scripts (example.sh included)
```

State storage uses XDG paths: `$XDG_STATE_HOME/awf/` (~/.local/state/awf/)

With `--global`:
```
$XDG_CONFIG_HOME/awf/
├── prompts/           # Global prompts (shared across projects)
└── scripts/           # Global scripts (shared across projects)
```

## awf run

Execute a workflow or a workflow from an installed pack.

```bash
awf run <workflow> [flags]
awf run <pack>/<workflow> [flags]    # Run workflow from installed pack
awf run path/to/workflow.yaml [flags] # Run an existing local workflow file
awf run <workflow> --help            # Show workflow inputs
```

If the argument resolves to an existing file, AWF treats it as a local workflow path even when it contains slashes. Use this for scaffolded plugin demos such as `awf run examples/demo.yaml`.

### Running Pack Workflows

Use `<pack>/<workflow>` syntax to execute workflows from installed packs without path juggling:

```bash
# Install pack first
awf workflow install myorg/speckit

# Run workflow from pack
awf run speckit/specify --input file=main.go
```

**Pack resolution order** (for `{{.awf.prompts_dir}}` and `{{.awf.scripts_dir}}` inside every pack workflow, including nested calls):
1. `.awf/prompts/<pack-name>/` or `.awf/scripts/<pack-name>/` — local user override (project-level)
2. The effective pack's embedded `prompts/` or `scripts/` directory — pack-provided default
3. `$XDG_CONFIG_HOME/awf/prompts/` or `$XDG_CONFIG_HOME/awf/scripts/` — global XDG fallback

AWF tracks the effective pack per execution. A nested call uses its target pack for unqualified workflow names and for `command`, `dir`, `script_file`, and `prompt_file` path resolution. The caller's pack is restored after the child returns, and parallel branches keep separate contexts. Resolution is per file, so a local override directory may contain only some files; missing files still fall back to the embedded pack before the global directory.

Place a file at `.awf/prompts/<pack>/override.md` to override any pack-embedded prompt without modifying the pack.

| Flag | Description |
|------|-------------|
| `--help` | Display workflow inputs and description |
| `--input, -i` | Input (key=value), repeatable |
| `--output, -o` | Output mode: silent, streaming, buffered (see below) |
| `--step, -s` | Execute single step |
| `--mock, -m` | Mock state values (key=value) |
| `--dry-run` | Preview without executing |
| `--interactive` | Step-by-step mode |
| `--breakpoint, -b` | Pause at specific steps |
| `--skip-plugins` | Skip loading and executing plugins |
| `--validator-timeout` | Timeout for validator plugins (e.g. `30s`) |

`--validator-timeout` applies only to validator plugins. Workflow execution deadlines are configured with each state's optional `timeout` field; omission does not impose a CLI default. See [Execution timeouts](timeouts.md).
| `--otel-exporter` | OTLP gRPC endpoint for distributed tracing (overrides `telemetry.exporter` in config and endpoint environment fallbacks) |
| `--otel-service-name` | Service name for traces (overrides `telemetry.service_name` in config and `OTEL_SERVICE_NAME`) |
| `--otel-profile` | Telemetry export profile; accepted values are empty and `minimal` (overrides `telemetry.profile`) |

### Error Behavior

When a workflow name, plugin name, or command is not found, AWF suggests the closest match using Levenshtein distance:

```
Error: workflow "deolpy" not found. Did you mean "deploy"?
```

This applies to `awf run`, `awf validate`, `awf diagram`, and plugin/command resolution.

### Execution Summary Ordering

When a workflow completes, the `--- Execution Details ---` summary lists steps in workflow-defined order: `Initial` state first, then following the default path (unconditional transitions, then `on_success`), stopping at terminal states. This order is deterministic and consistent across repeated runs.

```bash
awf run deploy --verbose
# --- Execution Details ---
# checkout   success   1.2s
# build      success   4.8s
# test       success   12.1s
# deploy     success   3.4s
```

### Output Mode (`--output`)

| Mode | Behavior |
|------|----------|
| `streaming` | Streams step output to terminal as it runs. For agent steps, display depends on `output_format` (see below). |
| `buffered` | Collects step output and writes it at completion. Same agent-step display filtering as `streaming`. |
| `silent` | Suppresses all terminal output. Post-processing still runs; template variables are still populated. |

External plugins may opt into the streaming RPC. The Docker plugin uses it for `docker.build`, `docker.run`, and `type: docker.run`; captured output and final step results remain available in every mode. Plugins without streaming support use the existing unary execution path.

**Agent step display filtering with `--output streaming` or `buffered`:**

The `output_format` field on an agent step controls what appears on the terminal:

| `output_format` | Terminal display |
|-----------------|------------------|
| `text` or omitted | NDJSON filtered to plain text |
| `json` | Raw NDJSON passed through |

`--output silent` suppresses agent output regardless of `output_format`. Template interpolation (e.g. `{{.states.step.Output}}`) is unaffected by the output mode — `state.Output` always contains the full agent response.

**`--verbose` with agent steps:** When combined with `--output streaming` or `buffered`, adds `[tool: Name(Arg)]` markers interleaved with filtered text output. Has no effect when `output_format: json` (NDJSON passes through unchanged). Tool arguments are truncated to 40 characters. Applies to all providers: Claude, Codex, Gemini, Mistral Vibe, OpenCode, pi, OpenAI-Compatible, GitHub Copilot.

**Details**: [Agent Steps - Streaming Output Display](agent-steps.md#streaming-output-display)

### Interactive Input Collection

When required inputs are missing and stdin is connected to a terminal, AWF prompts for values:

```bash
awf run deploy
# env (string, required):
# > prod
#
# version (string, required):
# > 1.2.3
```

**Behavior (v0.6.18):**
- **Terminal**: Prompts interactively, with config file values pre-filling inputs
- **Non-terminal** (pipes, scripts, CI/CD): Returns error requiring `--input` flags
- **All inputs provided**: Executes immediately without prompts
- **Config integration**: `.awf/config.yaml` values reduce prompts in `--interactive` and `--dry-run` modes

**Enum inputs** display numbered options:

```bash
# env (string, required):
# Options:
#   1. dev
#   2. staging
#   3. prod
# Select (1-3): 2
```

**Optional inputs** can be skipped by pressing Enter:

```bash
# timeout (integer, optional, default: 300):
# >
# Using default: 300
```

**Details**: [Interactive Input Collection](interactive-inputs.md)

### Execution Preflight

Before `awf run` changes state or starts an audit attempt, it validates the effective workflow and executable operation/agent templates, resolves agent aliases, checks provider configuration and readiness, and verifies that required conversation input is available without consuming stdin. Workflow `requires` prerequisites are checked before this setup in full, targeted-step (`--step`), and interactive (`--interactive`) runs. A missing prerequisite therefore prevents prompt or skill loading, interactive state initialization and input consumption, targeted-step template expansion, provider invocation, command execution, and `workflow.started` output. When prerequisites are satisfied, these modes follow their normal execution paths. See [Configuration - Agent Aliases](configuration.md#agent-aliases) and [Validation - Workflow requirements](validation.md#workflow-requirements).

`--skip-plugins` applies consistently to full, targeted-step, and interactive runs: it skips AWF- and agent-plugin prerequisite checks and plugin startup, while other validation remains enabled. Use it only when plugin-dependent prerequisites and capabilities are intentionally out of scope; plugin operations and custom step types may then be unavailable.

```yaml
name: guarded-step
requires:
  plugins:
    release-tools: ">=1.0.0"
states:
  initial: publish
  publish:
    type: operation
    operation: release-tools.publish
    inputs:
      artifact: "{{.inputs.artifact}}"
    on_success: done
  done:
    type: terminal
    status: success
```

```bash
awf run guarded-step --step publish --input artifact=app.tar.gz
awf run guarded-step --interactive
awf run guarded-step --step publish --skip-plugins  # bypasses prerequisite checks
```

```bash
# Invalid provider configuration fails before execution
awf run review --input path=main.go
# Error: provider preflight failed: ...
```

Read [Validation - Execution Preflight](validation.md#execution-preflight) for the check boundary and side-effect guarantees.

### Workflow Help

```bash
awf run deploy --help
```

Displays:
- Workflow description
- Input parameters (name, type, required/optional, defaults)

**Examples:**

```bash
# Basic
awf run deploy

# Pack workflow
awf run speckit/specify --input file=main.go

# With inputs
awf run deploy -i env=prod -i version=1.2.3

# Streaming output
awf run deploy -o streaming

# Dry run
awf run deploy --dry-run

# Interactive
awf run deploy --interactive

# Breakpoints
awf run deploy --interactive -b build,deploy

# Single step with mock
awf run deploy -s deploy_step -m states.build.output="v1.2.3"
```

**Interactive Mode Actions:**

| Key | Action |
|-----|--------|
| `c` | Continue - execute step |
| `s` | Skip - skip step |
| `a` | Abort - stop workflow |
| `i` | Inspect - show details |
| `e` | Edit - modify parameters |
| `r` | Retry - retry last step |

## awf resume

Resume interrupted workflow.

```bash
awf resume [workflow-id] [flags]
```

| Flag | Description |
|------|-------------|
| `--list, -l` | List resumable workflows |
| `--input, -i` | Override input on resume |
| `--output, -o` | Output mode |
| `--from` | Step to resume from: `current` (default), `previous`, or a named step |

### `--from` flag

Controls which step re-execution begins from. States after the target step are automatically cleaned up before execution restarts.

| Value | Behavior |
|-------|----------|
| `current` | Default. Resume from the step that failed or was interrupted (backward compatible). |
| `previous` | Re-execute the last completed step and all subsequent steps. |
| `<step-name>` | Reset state to the named step and re-execute forward. The step name must exist in the execution history. |

**State cleanup**: when `--from previous` or `--from <step-name>` is used, all step states recorded after the target step are deleted atomically before execution resumes.

Resume preflight resolves agent aliases and validates the saved input snapshot after applying any `--input` overrides before state cleanup or execution. If validation, alias resolution, or provider/input readiness fails, AWF leaves the saved execution unchanged and does not start an audit attempt.

Each resume allocates and saves a new attempt with a cleared exit code. The predecessor keeps its original failure or cancellation code; audit and history record the resumed attempt's own result. See [History and attempt lineage](history-lineage.md#exit-code-isolation-between-attempts).

Resume starts the enabled plugin system before preflight and shuts it down on every exit path. Plugin-provided operations, custom step types, validators, and event subscriptions are therefore available during the resumed run. A plugin that fails to start fails the command with `failed to initialize plugins`; `resume` has no `--skip-plugins` flag.

Resume shares run execution setup and result handling: configure OTLP tracing with the same flags or project/environment settings, including `--otel-profile`, use the same output modes, resolve the same roles and tool policies, and retain structured step results. Resume-created audit records, transcripts, plugin events, and spans carry the new attempt's correlation tuple; cleanup runs on success, failure, cancellation, and setup errors. See [MCP proxy - Execution scoping](mcp-proxy.md#execution-scoping).

Resume preserves the saved timeout presence and cancellation semantics. An input override that changes a timeout is validated before execution and does not mutate the saved execution when preflight fails.

Pack-backed top-level runs are resumed from the pack that started them. AWF persists the pack name with the execution state, reloads the workflow through the pack loader, and restores pack-aware paths such as `{{.awf.scripts_dir}}` and `{{.awf.prompts_dir}}`. Do not repeat the pack/workflow argument when resuming:

```bash
awf run speckit/review
awf resume <workflow-id>
```

Local runs do not persist a pack name. State created before pack-aware resume support also resumes through the local workflow loader. A child run started by `call_workflow` does not independently record a pack name, so this behavior applies to top-level pack runs.

**Execution summary ordering**: after resume completes, the execution summary lists steps in workflow-defined order, identical to `awf run` (Initial → default path → terminal).

```bash
# List resumable
awf resume --list

# Resume specific (default: retry failed step)
awf resume abc123-def456

# Resume from the previous completed step
awf resume abc123 --from previous

# Resume from a specific named step
awf resume abc123 --from build

# Resume with input override
awf resume abc123 -i max_tokens=5000

# Combine: resume from named step with input override
awf resume abc123 --from deploy -i env=prod
```

## awf list

List available workflows — local and from installed packs.

```bash
awf list [-f json|table]
```

Output includes:
- Local workflows from `.awf/workflows/` (labeled `(local)`)
- Pack workflows listed as `pack/workflow` with `SOURCE=pack`

```bash
awf list
# NAME                   SOURCE
# hello                  (local)
# speckit/specify        pack
# speckit/review         pack
```

## awf status

Show execution status.

```bash
awf status <workflow-id> [-f json]
```

## awf validate

Validate workflow syntax.

```bash
awf validate <workflow> [--verbose] [--skip-plugins]
awf validate --dir <directory> [--verbose] [--skip-plugins]
```

| Flag | Description |
|------|-------------|
| `--skip-plugins` | Do not start plugin processes or run plugin validators; skip AWF- and agent-plugin prerequisite checks |

**Validates:**
- YAML syntax
- State references
- Transition graph (cycles, unreachable)
- Terminal states
- Template references
- Input definitions
- Parallel strategies
- Registered operations and custom step types from enabled plugins
- Validator plugins, unless `--skip-plugins` is set
- Operations from disabled plugins (emits actionable warnings, not errors)

By default, validation starts enabled plugin processes so it can resolve operation and step-type schemas and run validators. A plugin startup failure makes validation fail with `failed to initialize plugins`. With `--skip-plugins`, AWF uses built-in providers only: plugin validators are skipped, and references to external operations or step types fail as unknown.

`awf validate` does not resolve agent aliases or check provider readiness. An unknown provider or alias fails at the start of `awf run` or `awf resume` instead.

Single-workflow and `--pack` validation use the full plugin-aware service. `--dir` validates each workflow through the configured validation service and prerequisite registries, preserving per-file results and diagnostics across mixed-validity directories. It still uses the project operation provider to check operation existence and input schemas, including built-in operations, but does not run plugin validators or the other project-level analyzers. `--skip-plugins` skips both plugin prerequisite checks and plugin startup; it does not disable other validation. See [Validation - Plugin-aware workflow validation](validation.md#plugin-aware-workflow-validation) for the service boundaries and `--skip-plugins` behavior.

Invalid `--format` values remain user-facing errors: AWF preserves the diagnostic and returns the command's user-error exit status instead of reporting an internal failure.

## awf schema

Discover versioned workflow contracts without executing a workflow.

```bash
awf schema list [-f json|table]
awf schema get <version> [-f json|table]
awf schema catalog <version> [--installed|--environment] [-f json]
```

`schema list` reports each artifact's ID, version, digest, and associated CLI build. `schema get` returns the immutable core artifact, installed-plugin operation metadata, and diagnostics. The default catalog is offline. `--installed` reads static plugin manifests without starting plugin code; `--environment` may initialize enabled plugins and probe providers, so use it only in a trusted environment. Neither catalog mode runs workflows.

## awf migrate

Preview a workflow migration before writing it.

```bash
awf migrate <workflow> --to <version> --diagnostics-json -f json
awf migrate <workflow> --to <version> --write \
  --source-revision '<sha256-from-preview>'
```

Preview output includes the source and target schema, migration path, source revision, draft, diff, and diagnostics. `--diagnostics-json` emits structured source candidates and manual actions even when preview fails. `--write` requires `--source-revision`; AWF rejects a stale revision or a blocking manual-resolution diagnostic. The write is compare-and-save guarded and preserves raw YAML presentation and unknown fields. See [Workflow schemas and migration](schema.md).

## awf diagram

Generate DOT format workflow visualizations.

```bash
awf diagram <workflow> [flags]
```

| Flag | Description |
|------|-------------|
| `--output, -o` | Output file (default: stdout). Extension determines format |
| `--direction, -d` | Graph direction: TB, LR, BT, RL (default: TB) |
| `--highlight` | Comma-separated steps to highlight |

**Output formats:**
- `.dot` - Raw DOT format
- `.png` - PNG image (requires Graphviz)
- `.svg` - SVG image (requires Graphviz)
- `.pdf` - PDF document (requires Graphviz)

**Node shapes:**
- Ellipse: terminal states
- Box: step states
- Diamond: parallel states

**Edge styles:**
- Solid: success transitions
- Dashed: failure transitions

**Examples:**

```bash
# Print DOT to stdout
awf diagram deploy

# Export to PNG
awf diagram deploy -o workflow.png

# Left-to-right layout with highlighted steps
awf diagram deploy -d LR --highlight build,test

# Export to SVG
awf diagram deploy -o workflow.svg
```

**Graphviz requirement:**
Image export (PNG/SVG/PDF) requires the `dot` command from Graphviz:

```bash
# Debian/Ubuntu
sudo apt install graphviz

# macOS
brew install graphviz

# Verify installation
dot -V
```

## awf history

Show execution history.

```bash
awf history [flags]
```

| Flag | Description |
|------|-------------|
| `--workflow, -w` | Filter by workflow |
| `--workflow-id` | Filter by stable workflow ID |
| `--status, -s` | Filter: success, failed, interrupted |
| `--since` | Since date (YYYY-MM-DD) |
| `--limit, -n` | Max entries (default: 20) |
| `--stats` | Statistics only |

Execution IDs and stable workflow IDs are displayed in full (36-character UUIDs), and workflow names are never truncated. Each row also shows the attempt ordinal and predecessor run ID when the run was resumed. Columns auto-size to fit the content. Copy the stable workflow ID to inspect the latest attempt with `awf status` or to continue it with `awf resume`; copy a run ID when you need to identify a specific history row.

```bash
# Recent
awf history
# ID                                    WORKFLOW ID                           ATTEMPT  RESUMED FROM                          WORKFLOW  STATUS   DURATION  COMPLETED
# 550e8400-e29b-41d4-a716-446655440000  7b2c...                             1        -                                     deploy    success  4.2s      2025-12-01 10:05:04
# 3f9a1c2d-0e4b-47f8-b123-9d8e7c6b5a4f  7b2c...                             2        550e8400-e29b-41d4-a716-446655440000  deploy    failed   1.1s      2025-12-01 10:06:11

# Filter
awf history -w deploy -s failed --since 2025-12-01

# Filter all attempts belonging to one workflow lineage
awf history --workflow-id 7b2c0000-0000-0000-0000-000000000001 --limit 50

# Stats
awf history --stats

# Use a full ID from history output directly
awf status 550e8400-e29b-41d4-a716-446655440000
```

History JSON includes `workflow_id`, `attempt`, and `resumed_from_id` in addition to the run `id`. Repeated resumes create distinct rows; they do not overwrite the predecessor attempt.

## awf config

Manage project configuration.

```bash
awf config show [-f text|json|quiet]
```

Displays contents of `.awf/config.yaml` with current input defaults.

```bash
# Text output (default)
awf config show

# JSON for scripting
awf config show -f json
```

## awf plugin

Manage AWF plugins.

```bash
awf plugin list                          # List all plugins (built-in + external)
awf plugin list --operations             # List operations per plugin
awf plugin list --step-types             # Show STEP TYPES capability column
awf plugin list --validators             # Show VALIDATORS capability column
awf plugin init awf-plugin-example --kind operation # Scaffold operation plugin repo
awf plugin init awf-plugin-notifier --kind canonical-port # Scaffold portable operation contract
awf plugin install <owner/repo[@version]> # Install plugin from GitHub Releases
awf plugin update <name>                 # Update installed plugin to latest release
awf plugin remove <name>                 # Remove installed plugin
awf plugin search <query>                # Search GitHub for AWF plugins
awf plugin verify                        # Verify checksums for all installed plugins
awf plugin verify <name>                 # Verify checksum for a specific plugin
awf plugin verify <name> --update        # Recompute and store checksum
awf plugin enable <plugin-name>          # Enable a plugin
awf plugin disable <plugin-name>         # Disable a plugin
```

**Plugin locations:** `AWF_PLUGINS_PATH` (if set), `.awf/plugins/`, then `$XDG_DATA_HOME/awf/plugins/` (~/.local/share/awf/plugins/). Discovery uses this order; an earlier copy wins.

Built-in providers (`github`, `http`, `notify`) are listed with `TYPE=builtin`. External plugins, including the Notifier plugin, show `TYPE=external`. The `SOURCE` column shows the GitHub `owner/repo` for installed plugins. Disabling any plugin gates its operations at both `awf validate` and `awf run` time.

### awf plugin init

Scaffold a complete operation plugin repository. Use `canonical-port` when the portable operation contract should be defined and tested before a backend is selected; see [Canonical ports](canonical-ports.md).

```bash
awf plugin init awf-plugin-example
awf plugin init awf-plugin-example --kind operation
awf plugin init awf-plugin-notifier --kind canonical-port
awf plugin init awf-plugin-example --output ./plugins
awf plugin init awf-plugin-example --force
```

Generated distribution names must start with `awf-plugin-` and use lowercase ASCII letters, digits, and hyphens. The runtime plugin id is derived by removing the prefix:

| Distribution name | Runtime id | Workflow operation |
|-------------------|------------|--------------------|
| `awf-plugin-example` | `example` | `example.echo` |
| `awf-plugin-echo` | `echo` | `echo.echo` |

First-run sequence:

```bash
cd awf-plugin-example
make test
make install-local
awf plugin enable awf-plugin-example
awf plugin list --operations
awf run examples/demo.yaml
```

`awf plugin enable` accepts either the distribution name (`awf-plugin-example`) or runtime id (`example`) and resolves to the manifest id. Workflows always use runtime ids (`example.echo`).

See [Plugins](plugins.md#create-a-plugin) for generated files, demo workflow, and scaffold contract.

| Flag | Description |
|------|-------------|
| `--kind operation` | Generate the generic operation scaffold; this is the default |
| `--kind canonical-port` | Generate a backend-neutral operation contract with an adapter interface, offline mock, schemas, contract tests, README, and runnable demo |
| `--output <dir>` | Parent directory for the generated repository |
| `--force` | Overwrite conflicting generated files |

Common validation errors:

| Error | Cause | Fix |
|-------|-------|-----|
| `required-prefix` | Name does not start with `awf-plugin-` | Use `awf-plugin-<name>` |
| `invalid-name` | Name contains uppercase, underscore, or unsupported characters | Use lowercase ASCII letters, digits, hyphens |
| `unsupported-kind` | `--kind` is not `operation` or `canonical-port` | Use `--kind operation` or `--kind canonical-port` |
| repeated `--kind` | More than one `--kind` flag was supplied | Supply at most one kind; validation fails before files are created |
| conflict error | Target files already exist | Choose another output path or pass `--force` |

```bash
# List plugins
awf plugin list
# Output:
# NAME                        TYPE      VERSION  STATUS   ENABLED  CAPABILITIES  SOURCE
# github                      builtin   v0.4.0   builtin  yes      operations
# http                        builtin   v0.4.0   builtin  yes      operations
# notify                      builtin   v0.4.0   builtin  yes      operations
# awf-plugin-slack            external  1.0.0    running  yes      operations    myorg/awf-plugin-slack
# awf-plugin-database         external  1.0.0    running  yes      step_types    myorg/awf-plugin-database
# awf-plugin-security-valid   external  1.2.0    running  yes      validators    myorg/awf-plugin-security-validator

# List operations per plugin
awf plugin list --operations
# github: get_issue, get_pr, create_issue, create_pr, add_labels, add_comment, list_comments, batch
# notify: send
# awf-plugin-notifier: send, update, react, upload

# Show step-type and validator capability details
awf plugin list --step-types --validators
# NAME                      STEP TYPES   VALIDATORS
# awf-plugin-database       sql_query    -
# awf-plugin-security-val   -            secrets,commands

# Install from GitHub Releases
awf plugin install myorg/awf-plugin-slack
awf plugin install myorg/awf-plugin-slack@v1.2.0   # pin version
awf plugin install myorg/awf-plugin-slack --force   # reinstall
awf plugin install myorg/awf-plugin-slack --global  # install for all projects

# Update to latest release
awf plugin update awf-plugin-slack

# Remove plugin
awf plugin remove awf-plugin-slack
awf plugin remove awf-plugin-slack --keep-data   # preserve plugin state

# Search GitHub
awf plugin search slack

# Enable / disable
awf plugin enable awf-plugin-slack   # distribution name accepted
awf plugin disable slack             # runtime id accepted
awf plugin disable notify   # also works for built-ins
```

### awf plugin install flags

| Flag | Description |
|------|-------------|
| `@<version>` | Pin to a specific release tag (e.g. `owner/repo@v1.2.0`) |
| `--force` | Reinstall even if already installed |
| `--global` | Install in `$XDG_DATA_HOME/awf/plugins/`, regardless of local or environment-selected destinations |

Without `--global`, install into the first existing destination in this order: `AWF_PLUGINS_PATH` (when set), `.awf/plugins/`, then `$XDG_DATA_HOME/awf/plugins/`. `AWF_PLUGINS_PATH` is exclusive; it does not add fallback paths. Use `--global` to select the XDG directory explicitly. The selected destination is fixed for the whole operation; AWF does not fall back after creating or installing there.

Downloads the platform-matched binary from GitHub Releases, verifies SHA-256 against the release manifest, stages and validates the archive, then atomically commits the plugin and state. Installation uses a per-destination lock and recovery record: failed preparation, cancellation, or persistence does not replace a prior installation; cleanup failures preserve recovery evidence. Requires `gh` CLI or `GITHUB_TOKEN` for private repositories.

Version pinning uses inline exact SemVer only:

```bash
awf plugin install myorg/awf-plugin-slack@1.2.0
awf plugin install myorg/awf-plugin-slack@v1.2.0
```

Invalid forms: `owner/repo@>=1.0.0`, `owner/repo@1.2`, `owner/repo@latest`, and `--version v1.2.0`.

### awf plugin remove flags

| Flag | Description |
|------|-------------|
| `--keep-data` | Remove binary but preserve plugin state |

### awf plugin update

Fetches the latest release from the stored `SOURCE` repository and atomically replaces the selected discovered installation. Requires the plugin to have been installed via `awf plugin install`. If local and global copies exist, discovery precedence selects the local copy; use the relevant destination/discovery override when updating another copy.

### awf plugin verify

Verify SHA-256 checksum integrity of installed plugin binaries.

```bash
awf plugin verify                        # verify all installed plugins
awf plugin verify <name>                 # verify a specific plugin
awf plugin verify <name> --update        # recompute and persist checksum
awf plugin verify <name>... --update     # approve each selected installation
```

| Flag | Description |
|------|-------------|
| `--update` | Recompute and store the checksum for each selected installation |

Output shows a status table with one row per plugin:

```
NAME                 STATUS
awf-plugin-slack     PASS
awf-plugin-database  FAIL
awf-plugin-echo      MISSING
```

| Status | Meaning |
|--------|---------|
| `PASS` | Stored checksum matches current binary |
| `FAIL` | Binary has changed since install |
| `MISSING` | No stored checksum (plugin installed before integrity verification was added) |

Checksums are keyed by installed binary path, not only by plugin name. Local and global copies can therefore have different trusted digests. `verify` checks the first discovered installation for each name; `--update` approves that selected binary. Use an explicit discovery override when selecting a different copy. Legacy name-only checksum state remains readable.

Use `--update` after an intentional binary replacement (e.g. a manual local build) to record the new checksum without reinstalling. For a clean reinstall from the source repository, use `awf plugin install --force`.

## awf workflow

Manage workflow packs.

```bash
awf workflow install <owner/repo[@version]>  # Install workflow pack from GitHub Releases
awf workflow list                    # List installed packs
awf workflow info <name>             # Show pack details
awf workflow update <name>           # Update pack to latest release
awf workflow update --all            # Update all installed packs
awf workflow search <query>          # Search GitHub for AWF workflow packs
awf workflow remove <name>           # Remove installed workflow pack
```

**Pack location:** `$XDG_DATA_HOME/awf/workflow-packs/` (~/.local/share/awf/workflow-packs/)

A workflow pack is a GitHub Release tarball containing an `awf-pack.yaml` manifest and workflow YAML files. AWF downloads the tarball, verifies the SHA-256 checksum, validates the manifest, and atomically installs the pack.

### awf workflow install

```bash
awf workflow install <owner/repo>            # install latest release
awf workflow install <owner/repo>@v1.2.0     # pin to specific release tag
```

| Flag | Description |
|------|-------------|
| `@<version>` | Pin to a specific release tag (e.g. `owner/repo@v1.2.0`) |

Version pinning uses inline exact SemVer only. Accept bare and `v`-prefixed forms; reject ranges, partial versions, and `latest` before any network request.

```bash
awf workflow install myorg/my-workflows@1.2.0
awf workflow install myorg/my-workflows@v1.2.0
```

Invalid forms: `owner/repo@>=1.0.0`, `owner/repo@1.2`, `owner/repo@latest`, and `--version v1.2.0`.

**Behavior:**
- Downloads and verifies SHA-256 checksum against the release manifest
- Validates `awf-pack.yaml` including CLI version constraints
- Discovers actual AWF and agent-plugin state without changing plugin state
- Reports each dependency once with a status (`satisfied`, `absent`, `disabled`, `incompatible`, or `unverifiable`) and any requested AWF version constraint; workflow-specific requirements identify the workflow that needs them, and agent-plugin entries include their provider
- Gives installation advice only for missing plugins; disabled plugins get `awf plugin enable <name>` advice, and version conflicts recommend a compatible AWF release for built-ins or a compatible plugin version for external plugins
- Writes satisfied dependency statuses to stdout in normal text mode and warnings to stderr
- Dirty dev builds (e.g., `v0.8.1-3-gabcdef-dirty` from `git describe`) fall back to version `999.0.0` for constraint evaluation, satisfying all constraints
- Enforces 1MB size limit on manifest reads (OOM protection)

```bash
awf workflow install myorg/my-workflows
awf workflow install myorg/my-workflows@v2.0.0
```

### awf workflow list

```bash
awf workflow list
```

Lists all installed workflow packs with name, version, source URL, and included workflow names.

```bash
awf workflow list
# NAME          VERSION  SOURCE                     WORKFLOWS
# speckit       1.2.0    myorg/speckit              specify, review
# my-workflows  2.0.0    myorg/my-workflows         deploy, release
```

Also shows a `(local)` entry when `.awf/workflows/` contains workflow files.

### awf workflow info

```bash
awf workflow info <name>
```

Shows manifest details for an installed pack: name, version, source, CLI version constraints, every declared dependency with its actual status and requested AWF version constraint, included workflows, and the pack's embedded README. Dependencies declared by a workflow identify that workflow in the report. Pack commands do not install, enable, disable, or update plugins.

```bash
awf workflow info speckit
# Name:     speckit
# Version:  1.2.0
# Source:   myorg/speckit
# Requires: awf >= 0.6.0
# Plugins:
#   github             [satisfied]
#   db                 [absent] -> run: awf plugin install myorg/awf-plugin-db
#   claude/helper@market [satisfied] (workflow: review)
#   nexus                [absent] (workflow: review) -> run: awf plugin install ...
# Workflows:
#   specify, review
```

### awf workflow update

```bash
awf workflow update <name>     # Update named pack to latest release
awf workflow update --all      # Update all installed packs
```

Fetches the latest release from the stored source repository, verifies the checksum, and atomically replaces the pack. Updates `state.json` with the new version and `updated_at` timestamp, then reports only unmet or unverifiable dependency requirements. This report is emitted even when the pack is already at the latest version. With `--all`, warnings identify the affected pack. Pack updates do not change plugin state.

| Flag | Description |
|------|-------------|
| `--all` | Update every installed pack; mutually exclusive with `<name>` |

```bash
awf workflow update speckit
awf workflow update --all
```

### awf workflow search

```bash
awf workflow search [<query>]
```

Searches GitHub for repositories tagged `awf-workflow`. Optional keyword narrows results. Search queries are URL-encoded automatically.

```bash
awf workflow search              # list all awf-workflow repos
awf workflow search speckit      # filter by keyword
```

### awf workflow remove

```bash
awf workflow remove <name>
```

Removes the named workflow pack directory from `$XDG_DATA_HOME/awf/workflow-packs/`.

```bash
awf workflow remove my-workflows
```

### awf-pack.yaml manifest

Each workflow pack contains an `awf-pack.yaml` manifest:

```yaml
name: my-workflows
version: "1.0.0"
min_cli_version: "0.6.0"    # optional, semver constraint; "v0.6.0" also accepted
max_cli_version: "1.0.0"    # optional
plugins:                     # optional legacy dependency list
  - nexus
requires:                    # optional dependency requirements
  plugins:
    nexus: ">=0.1.0"
  agent_plugins:
    claude:
      - helper@market
      - review
workflows:
  - deploy.yaml
  - release.yaml
```

| Field | Required | Description |
|-------|----------|-------------|
| `name` | yes | Pack identifier used for install/remove |
| `version` | yes | Pack version |
| `min_cli_version` | no | Minimum AWF CLI version required; both `0.6.0` and `v0.6.0` are valid |
| `max_cli_version` | no | Maximum AWF CLI version supported; both bare and `v`-prefixed forms accepted |
| `plugins` | no | Legacy AWF plugin dependencies. A `requires.plugins` entry with the same name takes precedence. |
| `requires` | no | AWF and agent-plugin requirements. `requires.plugins` maps plugin IDs to AWF version constraints; `requires.agent_plugins` maps provider names to plugin names. Pack commands report actual status without changing plugin state. |
| `workflows` | yes | List of workflow YAML files included in the pack |

## awf tui

Launch interactive full-screen terminal dashboard.

```bash
awf tui
```

Requires an interactive terminal. Not usable in pipes or CI/CD environments.

### Tabs

| Tab | Key | Description |
|-----|-----|-------------|
| Workflows | `1` | Browse, filter, launch, and validate workflows |
| Monitoring | `2` | Live execution tree with step status and log viewport |
| History | `3` | Past executions filterable by name, status, or date |
| Agent Conversations | `4` | Agent turn-by-turn conversation view |
| External Logs | `5` | Live tail of Claude Code JSONL session files |

### Keyboard Shortcuts

**Global:**

| Key | Action |
|-----|--------|
| `1`–`5` | Switch tab |
| `q` / `ctrl+c` | Quit and restore terminal |
| `/` | Focus filter input |
| `esc` | Clear filter / cancel |
| `tab` | Move between panels |
| `↑` / `↓` | Navigate list |
| `k` / `j` | Navigate list (vi keys) |
| `pgup` / `pgdn` | Scroll viewport |

**Workflows tab:**

| Key | Action |
|-----|--------|
| `enter` | Launch selected workflow (collects missing inputs interactively) |
| `v` | Validate selected workflow |

**Monitoring tab:**

Switches automatically when a workflow is launched from the Workflows tab.

Step status icons displayed in the execution tree:

| Icon | Meaning |
|------|---------|
| `⏳` | pending |
| `▶` | running |
| `✓` | success |
| `✗` | failed |
| `⊘` | skipped |

Failed steps are auto-selected in the tree. Live log viewport auto-scrolls while a step runs.

**History tab:**

| Key | Action |
|-----|--------|
| `enter` | Open detail view showing full execution tree |
| `/` | Filter by name, status, or date |

### Common Workflows

```bash
# 1. Launch TUI
awf tui

# 2. On Workflows tab: navigate to workflow, press enter, fill inputs
# 3. TUI switches to Monitoring tab automatically
# 4. Press 3 to review history; press enter on any row for full detail
```

**Details**: [TUI Reference](tui.md)

## awf completion

Generate shell autocompletion.

```bash
# Bash
awf completion bash > /etc/bash_completion.d/awf

# Zsh
awf completion zsh > "${fpath[1]}/_awf"

# Fish
awf completion fish > ~/.config/fish/completions/awf.fish
```

## awf upgrade

Self-update the AWF binary from GitHub Releases.

```bash
awf upgrade [version] [flags]
```

| Flag | Description |
|------|-------------|
| `--check` | Check for a newer version without downloading |
| `--force` | Download and install even if already on the latest version |

```bash
# Upgrade to the latest release
awf upgrade

# Check for a newer version without installing
awf upgrade --check

# Install a specific version
awf upgrade v0.6.20

# Force reinstall (bypass package manager detection)
awf upgrade --force
```

The optional version argument must be exact SemVer (`1.2.3` or `v1.2.3`). Reject `latest`, partial versions, ranges, and `--version` before release lookup.

Set `GITHUB_TOKEN` to avoid GitHub API rate limits (shared with `awf plugin install` and `awf workflow install`).

**Details**: [Self-Update Reference](upgrade.md)

## awf serve

Start the HTTP REST API server.

```bash
awf serve [flags]
```

| Flag | Description |
|------|-------------|
| `--host` | Bind address (default: `localhost`) |
| `--port` | Port number (default: `2511`) |

```bash
# Start with defaults (localhost:2511)
awf serve

# Bind to all interfaces on custom port
awf serve --host 0.0.0.0 --port 8080
```

On SIGINT or SIGTERM, the server cancels active executions and waits up to 5 seconds for them to record terminal history. Executions that do not finish within the bound are persisted as failed with reason `server shut down before the execution finished`. See [HTTP REST API - Shutdown and history persistence](api.md#shutdown-and-history-persistence).

`awf serve` uses the shared execution setup: it loads agent aliases and roles and applies each workflow's MCP/tool policy to the individual HTTP execution. Use the same workflow configuration with `awf run`, `awf resume`, or `awf serve`.

Pack workflows started through the API retain their pack context during execution. Their `call_workflow` states can use bare same-pack names or explicit `<pack>/<workflow>` names, and pack-aware `{{.awf.prompts_dir}}` and `{{.awf.scripts_dir}}` resolution remains active. See [HTTP REST API - Pack context for API runs](api.md#pack-context-for-api-runs).

Swagger UI and auto-generated OpenAPI 3.1 spec available at `/docs`.

**Details**: [HTTP REST API Reference](api.md)

## awf mcp

MCP (Model Context Protocol) integration commands.

### awf mcp serve

Start a stdio JSON-RPC 2.0 MCP server that wraps AWF plugins. Any MCP-capable agent (Claude Code, Gemini, Mistral Vibe, Codex, Copilot, OpenAI-compatible) can connect to it and invoke AWF tools via the standard MCP protocol.

```bash
awf mcp serve [flags]
```

| Flag | Description |
|------|-------------|
| `--plugins` | Comma-separated plugin IDs to expose (default: all enabled plugins) |

```bash
# Start MCP server (reads from stdin, writes to stdout)
awf mcp serve

# Expose only specific plugins
awf mcp serve --plugins awf-plugin-database,awf-plugin-slack
```

**Builtin tools exposed:**

| Tool | Description |
|------|-------------|
| `bash` | Execute shell commands |
| `glob` | File pattern matching |
| `grep` | Content search |
| `read` | Read file contents |
| `write` | Write file contents |
| `edit` | Exact-string file edits |

**Claude Code MCP configuration example:**

```json
{
  "mcpServers": {
    "awf": {
      "command": "awf",
      "args": ["mcp", "serve"]
    }
  }
}
```

**Details**: [MCP Proxy Reference](mcp-proxy.md)

## awf acp-serve

Start a transparent ACP (Agent Communication Protocol) server over stdio. Exposes local workflows and installed workflow packs as JSON-RPC 2.0 slash commands to external ACP-capable agents (Claude Desktop, IDEs).

```bash
awf acp-serve [--config <path>]
```

| Flag | Description |
|------|-------------|
| `--config` | Path to ACP server config file |

It reads from stdin and writes to stdout. Terminate with SIGINT/SIGTERM or by closing stdin.

`awf acp-serve` does not load agent aliases.

```bash
# Smoke-test: session/new returns available workflows as slash commands
echo '{"jsonrpc":"2.0","id":1,"method":"session/new","params":{}}' | awf acp-serve

# Claude Desktop configuration
# Add to Claude Desktop settings:
# {
#   "acpServers": {
#     "awf": { "command": "awf", "args": ["acp-serve"] }
#   }
# }
```

**Slash command encoding:** Pack and workflow names use `__` as separator (replaces `/` and `.`). Example: `speckit/specify` → `/speckit__specify`.

**Details**: [ACP Server Reference](acp-server.md)

## Output Formats

| Format | Use |
|--------|-----|
| `text` | Interactive terminal (default) |
| `json` | Scripting, CI/CD |
| `table` | Reports |
| `quiet` | Pipelines (IDs only) |

```bash
# JSON for scripting
awf list -f json
awf status abc123 -f json

# Quiet for pipes
WORKFLOW_ID=$(awf run deploy -f quiet)
```
