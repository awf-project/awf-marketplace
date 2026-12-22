---
name: zpm
description: Use ZPM to query Trealla Prolog, manage facts, rules, snapshots and memory segments, script CLI tools with jq, or build and configure the Zig MCP server.
---

# ZPM

- For shell scripts or CI, use the [CLI](references/cli.md). Check the installed version and command help before migrating scripts; `zpm version` emits exactly `zpm <version>` on stdout and nothing on stderr.
- For a fresh workstation or CI runner, install the platform-native release with the POSIX installer; it detects OS/architecture, verifies SHA256, and places `zpm` in `~/.local/bin`. See [binary installation](references/install.md).
- To update an existing release binary, use `zpm upgrade`; preview with `--dry-run` and choose `stable` or `dev` with `--channel`. See [self-upgrading](references/upgrading.md).
- For MCP, configure the client to spawn `zpm serve` over stdio. Discover the server with `server/discover`, then include protocol and client metadata on every `tools/list` or `tools/call` request. See [MCP tools](references/mcp-tools.md#lifecycle) and [MCP client configuration](references/mcp-client-configuration.md). Names below omit client-specific prefixes.

## Query or persist knowledge

1. When an initialized ZPM context is available but the target project's setup is unknown, run `check_kb_initialized`. Follow `greenfield_ready` or `brownfield_init_recommended` with `zpm init`; if it returns `kb_populated_no_action`, continue without initialization. For a completely uninitialized CLI working directory, run `zpm init` directly. The diagnostic reads artifact names and metadata only. See [initialization diagnostic](references/initialization-diagnostic.md).
2. Start agent bootstrapping or diagnosis with `get_kb_overview` when one read-only response should cover predicates, assumptions, snapshots, mounts and persistence health. It discovers user-defined predicates from static clauses in `knowledge.pl` and runtime assertions in `default`; use `sample_size: 0` for a compact inventory. See [knowledge-base overview](references/knowledge-base-overview.md).
3. Check `get_persistence_status` before relying on durability when you need its standalone status response. In `degraded` mode writes can succeed in memory without surviving restart.
4. Use `list_memories` to select the relevant mounted segment for the feature, architecture, feedback or other project scope. For writes, choose a writable segment, falling back to `default` if appropriate. Pass the selected `memory` explicitly. See [memory segments](references/memory-segments.md) for mounting and cross-segment reads.
5. Check selector support in [MCP tool discovery](references/mcp-tools.md#memory-parameter) or [CLI help](references/cli.md#argument-convention). Inspect predicates in the segment you plan to query or update using [schema discovery](references/schema-discovery.md), which includes static clauses from `knowledge.pl`, runtime assertions, and read-only mounts. Use `trace_dependency` for dependency chains and `explain_why` for derivations. Treat discovery failures as execution errors; do not interpret them as an empty knowledge base. When Tower memory is also available, keep narrative decisions and their rationale there unless the project also needs a queryable fact.

Before renaming or changing a predicate, run `find_predicate_references` with its `functor` and, when known, `arity`. Use `memory: "__all__"` to inspect every mounted segment and review `rules`, `direct_facts_count`, `facts_referenced_in_assumptions`, and `cross_memory_refs`. The shared inventory covers facts, rule heads and bodies, nested callable terms, qualified calls, and TMS assumptions. See [predicate reference search](references/mcp-tools.md#find_predicate_references).

For a functor rename, use `rename_predicate` after reviewing references. Preview with `dry_run: true`; it reports deterministic impact without mutation. Specify `arity` when the old functor has multiple arities. The operation rejects self-renames, collisions, protected ISO operators, and read-only target memories. Set `propagate_cross_memory_refs: true` to include qualified references in other writable segments. Renames across writable memories commit atomically; interrupted or failed commits recover on restart, and stale server processes refresh before serving subsequent tool calls. See [rename predicate](references/rename-predicate.md) and [the MCP contract](references/mcp-tools.md#rename_predicate).

Reuse the segment chosen by the user or coordinating agent. Share its name with
delegated agents and use task identifiers to distinguish phases and findings.
If the segment is unmounted, check `.zpm/kb/<segment>/` and mount it before use.
Create a project segment only when no existing segment fits. Respect read-only
mounts and report failed writes. Avoid switching segments silently or creating
ad hoc `.pl` files unless the user requests an export.

Operational distinctions:

- Omit the trailing period in CLI and MCP `fact`, `goal`, and `head`/`body` arguments; tools append it. This convention does not apply to raw Prolog source files or Engine API examples.
- `remember_fact` asserts; `upsert_fact` matches by functor and first argument. Choose the key deliberately to avoid replacing unrelated knowledge.
- Choose `forget_fact` for a single match. Use [scoped bulk retraction](references/memory-segments.md#clear-one-segment) for cleanup. `update_fact` fails without mutation when the old fact is absent.
- Inspect [active assumptions](references/mcp-tools.md#list_assumptions) before choosing [named retraction](references/mcp-tools.md#retract_assumption) or [glob retraction](references/mcp-tools.md#retract_assumptions).
- Verify the target memory and checkpoint before [restoring a snapshot](references/mcp-tools.md#restore_snapshot).
- Snapshot saves are staged and loaded in a fresh engine before publication. If validation fails, the prior snapshot and active WAL remain recoverable; use [snapshot recovery](references/snapshot-recovery.md) for snapshots created by affected older builds.

Read [MCP tools](references/mcp-tools.md) for exact schemas, error shapes, assumptions, proof explanations, consistency checks, and snapshots.

## Set up or diagnose the server

Pass `args: ["serve"]` in the [MCP client configuration](references/mcp-client-configuration.md). Check the client working directory. Run [`zpm init`](references/cli.md#init-subcommand) from the project root to set up the store or refresh project MCP guidance.

Use [`check_kb_initialized`](references/initialization-diagnostic.md) before `zpm init` when the project may already contain source or workflow artifacts. It distinguishes an empty greenfield directory from an empty brownfield project without reading file contents.

Check the [segment directory layout](references/memory-segments.md#directory-layout) before editing Prolog source. Preserve existing data when diagnosing format incompatibilities. Use [snapshot recovery](references/snapshot-recovery.md) for malformed snapshots and [WAL recovery](references/architecture.md#wal-locking-and-recovery) for startup warnings or suspected journal damage.

## Develop ZPM

- Build/link/submodule failures or contributor verification: [build](references/build.md). Use the upstream Zig toolchain, a C compiler, and make; initialize the Trealla git submodule before building. Run `make quality` before submitting changes; use `make release` for an optimized binary or `make install` to place it in `~/.local/bin`.
- Release builds publish separate Linux and macOS binaries for x86_64 and arm64. Keep platform detection, release asset names, and checksum verification aligned with [binary installation](references/install.md).
- Prolog operations or ownership: [Engine API](references/prolog-engine.md). Tool handlers use `Engine`; direct FFI calls belong inside the engine implementation.
- Persistence, project discovery, or layer changes: [architecture](references/architecture.md).
- CLI registration or parsing: [zig-cli architecture](references/architecture.md#zig-cli-command-registration).
- Contribution setup, pull requests, or documentation handoffs: [contributor workflow](references/contributor-workflow.md). Keep product guides and ADRs in the shared AWF documentation portal.

Run checks in the ZPM source checkout, not in a project that merely consumes the plugin: `make test` for Zig tests, `make functional-test-engine` for engine integration, and `make functional-test` for CLI/MCP integration. Reuse `tests/fixtures/family.pl` for existing family-engine scenarios. Keep C ABI errors mapped to Zig errors rather than unwinding across the boundary.
