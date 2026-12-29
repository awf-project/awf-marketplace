---
name: tower-knowledge
description: Use Tower for exact or semantic code search, AST/LSP navigation, project memory, versioned edits, lint fixes and debugging. Configure workspaces and native sidecars.
---

# Tower

One shared daemon per workspace; persistent index; optional native sidecars.
The plugin supplies MCP configuration and guidance, not binaries or external dependencies.
Use installed MCP schemas; sidecar tools are optional and client prefixes may wrap `tower_*`.
Transport success can contain per-file failures or unsupported results.
LSP tools route by file extension to configured language servers; inspect `supported`/`outcome`
before assuming navigation, diagnostics, or rename succeeded.

Daemon startup is staged. It publishes a client connection promptly, then prepares the workspace,
reconciles persisted state, starts extensions, and catches up extensions that depend on historical
events before publishing their gated capabilities. Tools from registered extensions with no
catch-up dependency may be discoverable immediately; discovery still does not prove that a gated
capability is ready. Inspect readiness and wait or retry before calling dependent tools. A failed
preparation or catch-up keeps the affected capability unavailable and is retried through normal
startup/recovery.
When `tower mcp` spawns the daemon, it forwards `--extensions-dir`; an already-running daemon keeps
the extension directories from its own startup. See [extensions](references/extensions.md).

## Choose a lookup

| Question | First lookup |
|---|---|
| Where does this exact string or path occur? | Use `tower_search_text` for contents. Use `tower_find_file` for ranked filename/path lookup; queries containing `*` or `?` are globs. Add `limit` (1–1000) when you need bounded results. See [files and search](references/files-and-search.md). |
| Need search results from configured dependency roots? | Configure `[dependencies]`, then pass an explicit `scope` with `dependencies: true` to `tower_search_text` or `tower_find_file`. Treat dependency locators as read-only. See [dependency search](references/dependency-search.md). |
| Need read-only information from another configured workspace? | Use `tower_list_projects`, then `tower_query_project` with exactly one project selector and a classified read-only native tool. See [project queries](references/project-queries.md). |
| Need a bounded host command? | Use `tower_run_command` only when the workspace explicitly enables `[shell]`; select a named allowlisted command and a workspace-contained `cwd`. See [shell commands](references/shell-commands.md). |
| Need Rust formatting to match `cargo fmt`? | Use the seeded `rustfmt` formatter with `--edition`, `{rust_edition}`; Tower resolves the placeholder from Cargo metadata and falls back to edition 2015 outside a package. See [configuration and startup](references/configuration-and-startup.md). |
| Need machine-wide defaults for multiple workspaces? | Put defaults in `$XDG_CONFIG_HOME/tower/config.toml` (or `~/.config/tower/config.toml`); the workspace `.tower/config.toml` overrides them. See [configuration and startup](references/configuration-and-startup.md). |
| Need machine-wide ignore rules for every workspace? | Put patterns in `$XDG_CONFIG_HOME/tower/.towerignore`; Tower falls back to `~/.config/tower/.towerignore` when `XDG_CONFIG_HOME` is unset, empty, or relative. Workspace and nested `.towerignore` files override the user layer, including `!` negation. See [configuration and startup](references/configuration-and-startup.md). |
| Need to create or refresh Tower guidance in agent instructions? | Run `tower init` for scaffolding plus synchronization, or `tower init --sync-instructions` for guidance only. `tower init` preserves a regular existing `.towerignore`, creates a missing config, notes preserved files, and exits 0; a non-regular `.towerignore` is an initialization error. The command updates only Tower's marked block in root `AGENTS.md`/`CLAUDE.md`; see [instruction synchronization](references/instruction-synchronization.md). |
| Where is this symbol defined or referenced? | For languages supported by Tower in this workspace, search by name with `tower_ast_search_symbols` and read the declaration with `tower_ast_read_symbol`. With a known position, use the configured LSP for definitions and references. |
| Need to move a workspace file or directory? | Use `tower_rename_path` with `dry_run:true` first. Choose `semantic_policy:none`, `best_effort`, or `required`; pass file hashes for CAS protection. See [path rename](references/path-rename.md). |
| How are a type's parents or children related? | Use `tower_lsp_type_hierarchy` with a configured LSP. Set `direction` to `supertypes`, `subtypes`, or `both`; inspect `supported` and treat external locations as read-only. See [type hierarchy](references/type-hierarchy.md). |
| Need to author or test a native extension? | Depend on the public `extension_sdk` and canonical protocol re-exports; implement the plugin lifecycle, declare host capabilities, and use the in-memory host plus shared contract tests. Assert capability-denied errors and host-call behavior. See [extension SDK](references/extension-sdk.md). |
| Need a process-backed test fixture? | Have a child process write executable scripts, wait for that writer to exit, then spawn the script. Do not write a fixture in the test process and immediately execute it; a sibling test can leave the file open and cause `ETXTBSY`. See [extension SDK](references/extension-sdk.md). |
| Where does the code implement this behavior? | If semantic retrieval is configured, use `tower_semantic_search` with a short description and a result limit, or `tower_semantic_context_for_task` with a token budget. For long multi-step tasks, context retrieval splits the task into bounded sub-queries and promotes named symbols and paths. Follow ranked hits into source. Use `tower_semantic_related_files` to expand from a known file. If semantic retrieval is unavailable, search for domain terms with text tools. See [semantic retrieval](references/semantic-retrieval.md). |
| Need to configure operation budgets or interpret timeout faults? | Omit timeout fields for unlimited Tower-controlled execution; set a positive integer only where a budget is needed. Inspect structured timeout metadata (`operation`, `layer`, `budget_ms`) rather than treating an expected timeout as an MCP transport failure. See [configuration and startup](references/configuration-and-startup.md) and [extensions](references/extensions.md). |
| Do equivalent workspace paths need to share a daemon? | Resolve the workspace to its canonical root before choosing the socket; this applies to both the normal `.tower/daemon.sock` path and the long-path runtime fallback. See [configuration and startup](references/configuration-and-startup.md). |
| Need LSP navigation after an edit? | Call the LSP tool with a workspace-relative path. Tower preserves nested project roots and configured executable invocation names for server startup, while applying workspace and nested `.towerignore` policy to returned locations. Inspect `supported` and structured `outcome`, especially `workspace_policy_error`; unreadable exclusion rules are explicit failures, not silent omissions. See [semantic tools](references/semantic-tools.md). |
| Need LSP diagnostics after an edit? | Call `tower_lsp_diagnostics`; configure `[extensions].request_timeout_secs` only when a finite LSP budget is wanted. Inspect `supported` and structured `outcome`, especially `server_timeout`. Tower selects push or pull diagnostics from server capabilities and keeps timed-out sessions reusable. See [configuration and startup](references/configuration-and-startup.md) and [semantic tools](references/semantic-tools.md). |
| Need to diagnose an LSP startup failure? | Inspect the structured `outcome` from the failed operation: use `server_crashed`, `server_timeout`, or `server_transport_error` as reported. The handshake deadline also covers the final initialization write; do not reinterpret a deadline failure as a generic transport error. See [semantic tools](references/semantic-tools.md). |
| Do LSP calls share a server process? | Reuse is keyed by language and a verified project root. Cargo, Go, TypeScript, and JavaScript/package workspace membership must prove ownership; unrelated projects stay isolated. Sessions are leased for active work, evicted when dead or idle, and shut down with their descendant processes. See [LSP sessions](references/lsp-sessions.md). |
| Need to understand ignored directories or LSP watched-file notifications? | Treat the indexed workspace as the watcher boundary: ignored subtrees receive no native directory watches, and moves or ignore-rule changes reconcile watches and index membership. LSP watched-file registrations are matched against indexed create/change/delete events and forwarded to active sessions. See [watcher and LSP events](references/watcher-events.md). |
| Need subscribers to resume after a daemon restart? | Use the persistent workspace event journal: register a stable subscriber, replay by cursor, acknowledge only delivered events, and recover explicitly from typed history gaps. Configure bounded retention under `[workspace_events]`. See [workspace event replay](references/workspace-event-replay.md). |
| What did we learn or decide on this task? | Use `tower_memory_context_for_task` with a focused query and relevant branch or path filters. Request a small page, then call `tower_memory_get` for the selected IDs. |
| How do I persist or inspect project-scoped agent memory? | Use the `tower_memory_*` tools; the precedence-selected `agent_memory` manifest must declare `agent_memory_storage`, and a local same-name override keeps the project namespace. Search/context calls return compact hits, so retrieve selected records with `tower_memory_get`. See [agent memory](references/agent-memory.md). |
| Why is an agent-memory tool unavailable? | Inspect the application error: `-32008` reports `not_declared`, `not_permitted`, or `workspace_identity_unavailable`. The extension is not spawned for these storage failures, and the error does not count toward quarantine. See [agent memory](references/agent-memory.md). |
| Need to delete a declaration and account for references? | Use `tower_safe_delete_symbol` with `dry_run:true`; apply only a `previewed` complete plan. See [safe delete](references/safe-delete.md). |
| Need to install or configure sidecars? | Use `make install-extensions` for local installs, `GLOBAL=1` for the XDG global scope, or `EXT_DEST=<dir>` for an explicit destination. Then use canonical `[extensions]` tables; see [extensions](references/extensions.md) and [configuration and startup](references/configuration-and-startup.md). |
| Need to replace a running sidecar without restarting the daemon? | Declare `reload = "stateless"`, configure all `[extensions.reload]` bounds, then call `tower_extension_reload` with the manifest name. Inspect `outcome`, `reason`, and generation/build fields; failed preparation never displaces the active generation. See [extension reload](references/extension-reload.md). |
| Need to develop an extension outside the Tower checkout? | Run `tower extension new`, build, `tower extension check`, then `tower extension link ... --workspace-dir ...`; restart the workspace daemon after linking. See [external extension development](references/extension-development.md). |
| Why is a tool listed, renamed, or missing from MCP? | Treat `tools/list` and instruction guidance as one deterministic public projection: native tools win collisions, only eligible extension tools appear, internal fences are hidden, malformed schemas become `{}`, and output is sorted by public name. See [MCP public-tool catalog](references/mcp-public-tool-catalog.md). |

For local extension development, use `tower extension watch` only when the source,
artifact, and watch inputs are inside the workspace. It validates a staged artifact
before activation and requires the workspace policy for automatic daemon restart; see
[extension watch](references/extension-watch.md).

After installing or replacing an extension, restart the shared daemon and reconnect the
client before expecting a new binary or manifest to load. For a running reload, use the
explicit MCP control only for a reloadable extension; it preserves the active generation
until the replacement is ready. `make install-extensions` updates extensions only; update
the Tower server separately. Coordinate `tower shutdown` because it stops the daemon for
every connected client. See [extension reload](references/extension-reload.md).

Treat workspace reconciliation and extension catch-up as readiness barriers: wait for the
daemon/capability readiness state before issuing dependent requests, and retry after a startup
failure. Repaired and buffered files are recorded and delivered in order to eager event subscribers
during catch-up; use the persistent journal for restart recovery. Lazy event subscribers still
cannot subscribe. See [configuration and startup](references/configuration-and-startup.md) and
[workspace event replay](references/workspace-event-replay.md)
for phases, socket-path fallback, failure handling, and diagnostics.

Operation budgets are opt-in. An absent budget means no finite Tower deadline for sidecar calls,
events, formatter jobs, lint commands, LSP work, or debug/rr operations. A configured timeout is
validated as a positive representable value, applied to the owning operation, and reported with
structured fault metadata. MCP cancellation is propagated into active extension calls; cancelled
children are reaped and can be restarted without adding a quarantine strike. See [extensions](references/extensions.md)
and the operation-timeout migration in [configuration and startup](references/configuration-and-startup.md).

Shell execution is a separate opt-in policy: its timeout and output limits are bounded defaults,
the tool is absent unless the policy and allowlist are valid, and cancellation or timeout cleans
up the complete process tree. See [shell commands](references/shell-commands.md).

Before the final reply of a substantive turn, use `tower_memory_remember` when
writes are available and permitted. Choose the type that fits the outcome.

| `record.record_type` | What to keep |
|---|---|
| `observation` | A verified finding and the evidence that established it. |
| `decision` | An agreed choice and the reason for it. |
| `bugfix` | The defect, what fixed it and how the fix was verified. |
| `review_rule` | A repeatable project-specific check and when a reviewer should apply it. |
| `task_note` | Current progress, a blocker or the next concrete step on a task. |
| `session_summary` | A session wrap-up covering outcomes and outstanding work for the next session. |

Save one concise record per applicable type when outcomes are distinct. Include
known paths or branch in `record.provenance`. Use the hook's key for each type
when supplied. Retry the identical record with the same key and check `durable`
for each write. Skip routine exchanges and outcomes already captured.
When ZPM is also available, use it for facts and relationships that need logical queries.

When a concrete task would benefit from an unavailable or unconfigured Tower capability,
briefly explain the benefit and prerequisite. For project setup reviews or a broader
capability assessment, use [tower-optimize](../tower-optimize/SKILL.md). Keep suggestions
relevant to the task; do not repeat suggestions already explained or declined in the
conversation unless new evidence changes them. Continue useful work with available tools.

When adding or removing a native `tower_*` MCP tool, update the README quick-start examples,
the shared Tower [Getting Started guide](https://docs.awf-project.ai/tower/getting-started/installation/),
and the shared [MCP Tool Reference](https://docs.awf-project.ai/tower/reference/mcp-tool-reference/).
The repository no longer contains a local documentation checkout; treat the shared portal as the
authoritative product documentation.

Read only the reference needed:

- Source installation, Codex setup, connection, workspace resolution, missing indexed files: [setup](references/setup.md).
- Canonical configuration, initialization, reconciliation, and watcher catch-up: [configuration and startup](references/configuration-and-startup.md).
- Root `AGENTS.md`/`CLAUDE.md` guidance synchronization, marker safety, and recovery: [instruction synchronization](references/instruction-synchronization.md).
- Directory watch filtering, live scope changes, and LSP watched-file forwarding: [watcher and LSP events](references/watcher-events.md).
- Persistent workspace event recording, cursor replay, acknowledgement, history gaps, and retention: [workspace event replay](references/workspace-event-replay.md).
- Configured dependency roots, scoped search, confinement, limits, and locators: [dependency search](references/dependency-search.md).
- Trusted external-project discovery and read-only query routing: [project queries](references/project-queries.md).
- Optional allowlisted command execution, workspace containment, output limits, and result errors: [shell commands](references/shell-commands.md).
- Native file/search tools: [files and search](references/files-and-search.md).
- Opt-in embedding-backed search, related files, task context, full reindexing, and incremental catch-up with safe embedding reuse/batching: [semantic retrieval](references/semantic-retrieval.md).
- Version guards, byte ranges, partial writes: [safe edits](references/safe-edits.md).
- AST, LSP diagnostics, symbol rename, and lint: [semantic tools](references/semantic-tools.md).
- Verified LSP workspace discovery, session reuse, leases, eviction, and process-tree cleanup: [LSP sessions](references/lsp-sessions.md).
- Reference-aware declaration deletion: [safe delete](references/safe-delete.md).
- Workspace file/directory rename, CAS, and semantic path planning: [path rename](references/path-rename.md).
- Type hierarchy queries and external result locations: [type hierarchy](references/type-hierarchy.md).
- Live sessions or one-shot probes: [debugging](references/debugging.md).
- rr replay or last-write evidence: [reverse debugging](references/reverse-debugging.md).
- Sidecar installation, XDG scopes, destination precedence, and update responsibilities: [extensions](references/extensions.md).
- External extension scaffolding, package validation, linking, and startup discovery: [external extension development](references/extension-development.md).
- Bundled-extension SDK boundaries and release-archive validation: [extensions](references/extensions.md).
- Shared MCP public-tool naming, eligibility, collision precedence, and stable ordering: [MCP public-tool catalog](references/mcp-public-tool-catalog.md).
- Rust sidecar authoring with the native SDK: [extension SDK](references/extension-sdk.md).
- Project-scoped memory workflows, privacy, durability, and tool contracts: [agent memory](references/agent-memory.md).
- Local rebuild, staged activation, and daemon safety: [extension watch](references/extension-watch.md).
- Zero-downtime replacement of a running sidecar: [extension reload](references/extension-reload.md).
