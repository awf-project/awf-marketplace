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

## Choose a lookup

| Question | First lookup |
|---|---|
| Where does this exact string or path occur? | Use `tower_search_text` or `tower_find_file` in the indexed workspace. Check the search scope when completeness matters. |
| Where is this symbol defined or referenced? | Search by name with `tower_ast_search_symbols` and read the matching declaration with `tower_ast_read_symbol` for Rust, Go or PHP. With a known position, use the configured LSP for definitions and references, including Zig when configured. |
| Where does the code implement this behavior? | Use `tower_semantic_search` with a short description and a result limit, or `tower_semantic_context_for_task` with a token budget. Follow ranked hits into source. If semantic retrieval is unavailable, search for domain terms with text tools. |
| What did we learn or decide on this task? | Use `tower_memory_context_for_task` with a focused query and relevant branch or path filters. Request a small page, then call `tower_memory_get` for the selected IDs. |

Before the final reply of a substantive turn, save a concise handoff with
`tower_memory_remember` when writes are available and permitted. Use `decision`
for an agreed choice and its rationale, `bugfix` for a verified fix or `task_note`
for progress. Include the outcome, relevant checks and remaining work, with
known paths or branch in `record.provenance`. Use the turn hook's idempotency key
when supplied. Retry the identical record with the same key. Check `durable`
before reporting persistence. Skip routine exchanges and outcomes already captured.
When ZPM is also available, use it for facts and relationships that need logical queries.

When a concrete task would benefit from an unavailable or unconfigured Tower capability,
briefly explain the benefit and prerequisite. For project setup reviews or a broader
capability assessment, use [tower-optimize](../tower-optimize/SKILL.md). Keep suggestions
relevant to the task; do not repeat suggestions already explained or declined in the
conversation unless new evidence changes them. Continue useful work with available tools.

Read only the reference needed:

- Connection, workspace resolution, missing indexed files: [setup](references/setup.md).
- Native file/search tools: [files and search](references/files-and-search.md).
- Version guards, byte ranges, partial writes: [safe edits](references/safe-edits.md).
- AST, LSP, rename, lint: [semantic tools](references/semantic-tools.md).
- Live sessions or one-shot probes: [debugging](references/debugging.md).
- rr replay or last-write evidence: [reverse debugging](references/reverse-debugging.md).
- Sidecar installation or development: [extensions](references/extensions.md).
