---
name: zpm
description: Use ZPM to query Trealla Prolog, manage facts, rules, snapshots and memory segments, script CLI tools with jq, or build and configure the Zig MCP server.
---

# ZPM

Choose one interface per project at a time.

- For shell scripts or CI, use the [CLI](references/cli.md). Check the installed version and tool help before migrating scripts.
- For MCP, use the installed tool names and schemas. Names below omit client-specific prefixes.

## Query or persist knowledge

1. Check `get_persistence_status` before relying on durability. In `degraded` mode writes can succeed in memory without surviving restart.
2. Use `list_memories` to select the relevant mounted segment for the feature, architecture, feedback or other project scope. For writes, choose a writable segment, falling back to `default` if appropriate. Pass the selected `memory` explicitly. See [memory segments](references/memory-segments.md) for mounting and cross-segment reads.
3. Inspect `get_knowledge_schema` in that segment and query existing predicates before adding a fact or rule. Use `trace_dependency` for dependency chains and `explain_why` for derivations. When Tower memory is also available, keep narrative decisions and their rationale there unless the project also needs a queryable fact.

Reuse the segment chosen by the user or coordinating agent. Share its name with
delegated agents and use task identifiers to distinguish phases and findings.
If the segment is unmounted, check `.zpm/kb/<segment>/` and mount it before use.
Create a project segment only when no existing segment fits. Respect read-only
mounts and report failed writes. Avoid switching segments silently or creating
ad hoc `.pl` files unless the user requests an export.

Operational distinctions:

- Omit the trailing period in CLI and MCP `fact`, `goal`, and `head`/`body` arguments; tools append it. This convention does not apply to raw Prolog source files or Engine API examples.
- `remember_fact` asserts; `upsert_fact` matches by functor and first argument. Choose the key deliberately to avoid replacing unrelated knowledge.
- `forget_fact` retracts one match; `clear_context` retracts all matches. `update_fact` fails without mutation when the old fact is absent.
- `restore_snapshot` wipes the current knowledge base before reload and journal replay. Inspect the intended snapshot and scope before restoration.

Read [MCP tools](references/mcp-tools.md) for exact schemas, error shapes, assumptions, proof explanations, consistency checks, and snapshots.

## Set up or diagnose the server

Pass `args: ["serve"]` in the [MCP client configuration](references/cli.md#mcp-client-configuration). Check the client working directory before running `zpm init`. Initialize only when the project needs a new store.

Prolog source belongs in `.zpm/kb/<segment>/*.pl`; WAL files live in `.zpm/data/`; `.zpm/mounts.json` tracks mounts. The old flat `.zpm/kb/*.pl` layout needs migration into segment directories. Preserve existing data when diagnosing format incompatibilities; inspect [architecture](references/architecture.md) before planning recovery.

## Develop ZPM

- Build/link/submodule failures: [build](references/build.md). Requires Zig, a C compiler, and make; initialize the Trealla git submodule before building.
- Prolog operations or ownership: [Engine API](references/prolog-engine.md). Tool handlers use `Engine`; direct FFI calls belong inside the engine implementation.
- Persistence, project discovery, or layer changes: [architecture](references/architecture.md).
- CLI registration or parsing: [zig-cli architecture](references/architecture.md#zig-cli-command-registration).

Run checks in the ZPM source checkout, not in a project that merely consumes the plugin: `make test` for Zig tests, `make functional-test-engine` for engine integration, and `make functional-test` for CLI/MCP integration. Reuse `tests/fixtures/family.pl` for existing family-engine scenarios. Keep C ABI errors mapped to Zig errors rather than unwinding across the boundary.
