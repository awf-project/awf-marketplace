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

Wait for capability readiness after daemon startup, workspace reconciliation or
extension catch-up. Retry dependent calls after recovery. Discovery alone cannot
confirm readiness. Coordinate daemon restarts with all connected clients.

## Choose a lookup

| Question | First lookup |
|---|---|
| Where does this exact string or path occur? | Use `tower_search_text` for contents. Use `tower_find_file` for ranked filename/path lookup; queries containing `*` or `?` are globs. Add `limit` (1–1000) when you need bounded results. See [files and search](references/files-and-search.md). |
| Need search results from configured dependency roots? | Configure `[dependencies]`, then pass an explicit `scope` with `dependencies: true` to `tower_search_text` or `tower_find_file`. Treat dependency locators as read-only. See [dependency search](references/dependency-search.md). |
| Need read-only information from another configured workspace? | Use `tower_list_projects`, then `tower_query_project` with exactly one project selector and a classified read-only native tool. See [project queries](references/project-queries.md). |
| Need a bounded host command? | Use `tower_run_command` only when the workspace explicitly enables `[shell]`; select a named allowlisted command and a workspace-contained `cwd`. See [shell commands](references/shell-commands.md). |
| Configure shared defaults or ignore rules? | Check XDG defaults and workspace overrides in the configuration reference. |
| Refresh agent instructions? | Use `tower init --sync-instructions` for guidance only or `tower init` for scaffolding too. |
| Where is this symbol defined or referenced? | For languages supported by Tower in this workspace, search by name with `tower_ast_search_symbols` and read the declaration with `tower_ast_read_symbol`. With a known position, use the configured LSP for definitions and references. |
| Need to move a workspace file or directory? | Use `tower_rename_path` with `dry_run:true` first. Choose `semantic_policy:none`, `best_effort`, or `required`; pass file hashes for CAS protection. See [path rename](references/path-rename.md). |
| How are a type's parents or children related? | Use `tower_lsp_type_hierarchy` with a configured LSP. Set `direction` to `supertypes`, `subtypes`, or `both`; inspect `supported` and treat external locations as read-only. See [type hierarchy](references/type-hierarchy.md). |
| Where is this behavior implemented? | Use `tower_semantic_search` for intent or `tower_semantic_context_for_task` for bounded context. Inspect source and expand with `tower_semantic_related_files`. Fall back to text search when unavailable. |
| Diagnose LSP failures? | Check language routing, workspace root, session reuse and structured outcomes before retrying. |
| Resume event processing? | Replay the persistent workspace journal from the last acknowledged cursor. |
| What did we learn or decide on this task? | Use `tower_memory_context_for_task` with a focused query and relevant branch or path filters. Request a small page, then call `tower_memory_get` for the selected IDs. |
| Need to delete a declaration and account for references? | Use `tower_safe_delete_symbol` with `dry_run:true`; apply only a `previewed` complete plan. See [safe delete](references/safe-delete.md). |

## Operational constraints

- Configure positive operation budgets explicitly when needed. Shell commands have separate timeout and output limits.
- Inspect project memory permissions and workspace identity before diagnosing extension failure.
- Use `make install-extensions` for local sidecars. Install the server separately. Restart and reconnect after replacement unless using supported live reload.
- Use `tower extension watch` only for workspace-contained sources, artifacts and inputs. Check the workspace restart policy first.
- Check the daemon's startup directories and public tool catalog when a sidecar tool is missing. Passing `--extensions-dir` to a new client cannot change an existing daemon.

## Project memory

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

## Setup and development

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
