# Tower Plugin

Workspace MCP integration for Claude Code and Codex.

The [tower-knowledge skill](skills/tower-knowledge/SKILL.md) guides agents through:

- Indexed file search and directory listing.
- Search by intent and recall of prior project decisions.
- Version-guarded edits and concurrent-change handling.
- AST symbol navigation and editing, LSP reference-aware rename, and lint fixes.
- Live debugging, one-shot probes, and rr replay for last-write evidence.
- Workspace resolution and native sidecar development.

The skill routes each task to its relevant reference. AST, LSP, lint, and debug tools
are conditional on available sidecars and workspace configuration.

The [tower-optimize skill](skills/tower-optimize/SKILL.md) reviews a project's workflows,
Tower configuration, runtime tools, and compatible Tower sources to propose useful
improvements. It provides prioritized recommendations and concrete configuration changes,
with a read-only audit by default. During ordinary work, tower-knowledge can suggest a
relevant capability when the current task would benefit from it.

[.mcp.json](.mcp.json) declares the Tower MCP server. Runtime tool schemas determine
the installed contracts; the skill documents selection criteria and Tower-specific pitfalls.

## Installation

Install the Tower executable and Python 3 (`python3`) in `PATH`, then follow the
[marketplace installation instructions](../README.md#installation). The plugin
starts `tower mcp`; it does not install the binary or optional sidecars.
Verify the connection with `/mcp` in Claude Code or the MCP tools in a new Codex session.
In Codex, review the bundled hooks through `/hooks`.

## Navigation and memory hooks

`SessionStart` gives the agent a short guide to exact search, symbol navigation,
semantic retrieval and project memory. The agent chooses among the tools its
client exposes.

`UserPromptSubmit` asks the agent to save new project knowledge with
`tower_memory_remember` before answering. It distinguishes verified findings
(`observation`), agreed choices (`decision`), verified fixes (`bugfix`),
reusable review checks (`review_rule`), task progress (`task_note`), and
session handoffs (`session_summary`). A turn that fixes a defect and establishes
a new review check can produce both a `bugfix` and a `review_rule`, each with
its own idempotency key. The agent checks durability for each write and skips
routine exchanges. This requires a writable `agent_memory` sidecar.
On a later turn, `tower_memory_context_for_task` locates relevant handoffs
and `tower_memory_get` retrieves the selected records.

`PostToolUse` suggests an AST outline or symbol read after three file reads in
two minutes in the same session and working directory. It counts reads from
Read, Tower file reads and simple shell display commands regardless of filename
extension. Tower determines AST support for the file in the current workspace.
Exact searches are ignored. A Tower navigation call
or expiry starts a fresh count. The hint is advisory and uses the plugin data
directory to track call IDs. If that directory is unavailable, reads proceed normally.
