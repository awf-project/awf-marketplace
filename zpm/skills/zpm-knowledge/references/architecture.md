# Architecture

ZPM pairs a Zig MCP server with a Trealla Prolog logic engine linked in-process through a C FFI git submodule. See these upstream ADRs in the shared documentation portal:

- [ADR 0001: MCP server with STDIO transport](https://docs.awf-project.ai/zpm/adr/0001-mcp-server-with-stdio-transport-via-mcp.zig/)
- [ADR 0002: Scryer-Prolog via Rust FFI](https://docs.awf-project.ai/zpm/adr/0002-scryer-prolog-integration-via-rust-ffi-static-library/) (superseded by ADR 0004)
- [ADR 0003: Knowledge-base persistence via WAL and snapshots](https://docs.awf-project.ai/zpm/adr/0003-knowledge-base-persistence-via-write-ahead-journal-and-snapshots/)
- [ADR 0004: Trealla Prolog via C FFI](https://docs.awf-project.ai/zpm/adr/0004-trealla-prolog-via-c-ffi-replacing-scryer-prolog/)
- [ADR 0005: Zig CLI reclaim](https://docs.awf-project.ai/zpm/adr/0005-reclaim-zig-cli-for-all-argv-parsing/)
- [ADR 0006: Per-segment engines](https://docs.awf-project.ai/zpm/adr/0006-per-segment-prolog-engines-for-memory-isolation/)

The [ADR index](https://docs.awf-project.ai/zpm/adr/) and linked portal pages are the authoritative upstream text; this page summarizes the load-bearing conclusions for skill consumers.

## ADR 0001: MCP server with STDIO transport

**Decision.** ZPM speaks MCP over STDIO, not HTTP/SSE or a socket.

**Consequences for skill users:**

- The server is spawned by the MCP client; there is no long-running daemon to register.
- Process lifetime equals client session lifetime. Engine state (asserted facts) does not survive a restart unless the client re-loads it.
- Multi-tenant usage requires one server process per client. Do not add shared in-process state.
- Logs must go to `stderr` only. Anything on `stdout` is MCP protocol framing and will corrupt the channel.
- The client discovers capabilities with `server/discover`; attach the selected protocol version and client metadata to every subsequent request. No initialization notification is required.

## ADR 0004: Trealla Prolog via C FFI (supersedes ADR 0002)

**Decision.** The Prolog engine is Trealla Prolog, embedded through a C FFI git submodule compiled alongside the Zig binary. ADR 0002 (Scryer via Rust staticlib) is superseded. Rejected alternatives include keeping Scryer (Rust toolchain overhead), spawning a subprocess, and SWI-Prolog.

**Consequences for skill users:**

- No Rust toolchain required. A pure Zig + C build is sufficient. See `build.md`.
- There is one process, one address space; no IPC overhead per query.
- Trealla's capabilities are the engine's capabilities. Features absent from Trealla are absent from ZPM unless worked around at the Zig layer.
- The FFI surface is intentionally narrow (init/deinit, query, assert, retract, loadFile, loadString). Expanding it is an explicit FFI design change, not an incidental addition.
- Query results are captured via stdout redirection and parsed as JSON (`src/prolog/capture.zig`). This is an implementation detail; it does not change the MCP tool interface.

## ADR 0003: Knowledge base persistence via WAL and snapshots

**Decision.** The knowledge base is made durable through a write-ahead log (WAL) plus named snapshots, scoped to a per-project `.zpm/` directory. Every mutation is appended to the WAL as an opaque Prolog term before the engine returns to the client; recovery replays the WAL on top of the latest snapshot. Snapshot creation and restoration are exposed as MCP tools, so AI agents drive checkpointing explicitly.

Rejected alternatives include serialising the full knowledge base on every write (too costly), relying solely on snapshots (data loss between snapshots), embedding an external KV store (extra dependency, second source of truth), and a global per-user knowledge base (forces isolation bugs and blocks team-shared knowledge).

**Consequences for skill users:**

- Persistence is per segment. Project-scoped memories belong to one `.zpm/` directory. Global memories can be mounted in multiple projects.
- `PersistenceManager.init` takes a WAL directory and a snapshot directory. Named segments pass the segment directory for both. See the [directory layout](memory-segments.md#directory-layout).
- Facts and rules survive process restart without client re-loading. ADR 0001's "engine state does not survive a restart" is now scoped to the in-memory case only; the durable path is the default.
- If `PersistenceManager` cannot initialize persistence, the engine can accept in-memory writes in **degraded mode**.
- **Persistence formats** — the WAL uses JSON Lines and snapshots use Prolog source. Each write is fsynced to disk. There are no size limits per clause or per journal file.
- Keep manual edits out of the active WAL. Use `save_snapshot` for normal WAL rollover.
- Serialize `:- dynamic(F/A).` directives before clauses in `src/persistence/snapshot.zig`. Enumerate declared predicates with `Engine.iterateDeclaredDynamic` and preserve the directives when inspecting or editing snapshot source.
- Publish snapshots transactionally: write a unique staging file, load that closed file in a fresh `Engine`, then rename it into place. On serialization or validation failure, remove only the candidate; preserve the previous checkpoint, active `journal.wal`, and archived journals so startup recovery remains available.
- Explicit restore calls `PersistenceManager.restoreSnapshot` to clear the selected engine with `resetUserKnowledge` and load the replacement through [`Engine.loadFile`](prolog-engine.md#loadfilepath). Startup recovery calls `PersistenceManager.restore` to load the replay base and apply subsequent WAL entries.
- Snapshots created by affected older builds may contain malformed dynamic declarations when fact arguments contain `:` or `:-`. Do not delete the memory directory; follow [snapshot recovery](snapshot-recovery.md) and repair only the generated declaration after making a byte-for-byte backup.
- **Breaking persistence format**: if upgrading from a version that used the previous text-based WAL/snapshot format, delete `.zpm/data/` before starting the server. Old data is not compatible with the JSON Lines format.
- Clause mutations journal through the target memory's persistence manager. `clear_context` journals its `retractall` entry after the engine call.

### WAL locking and recovery

- In `src/persistence/wal.zig`, take `flock(LOCK_EX)` on the stable `journal.lock` before opening `journal.wal` by path for append, replay, or rotation. Append with `O_APPEND`. Keep the lock file in place across rotations so overlapping processes coordinate on the same lock.
- For assumption retractions, collect the WAL entries and call `PersistenceManager.journalMutations` before changing the engine. `WriteAheadLog.appendBatch` serializes the entries together and issues one `writeAll` and one sync. This avoids separate commits for each retraction step. Return the journal error before mutating the engine.
- Replay in mutation order. If the WAL ends with an unterminated or otherwise recoverable record, truncate to the last good byte offset, journal the tail repair, and return success. Only the valid prefix is replayed; preserve valid journal contents and surface unrecoverable open/write failures as degraded persistence rather than pretending the store is healthy.
- Rotate to nanosecond-stamped `journal-*.wal` archives. In `src/persistence/manager.zig`, reap only matching archives during snapshot cleanup. Preserve `journal.wal` and `journal.lock`.
- Keep the active file handle valid during rotation. Rename the journal before closing its handle and replace the handle only after the new journal opens.
- In `src/cli/bootstrap.zig`, warn and continue if default `PersistenceManager.restore()` fails. Propagate out-of-memory errors. Check startup logs and query expected facts when investigating incomplete recovery.
- Verify concurrent appends, torn-tail truncation, rotation isolation, and archive cleanup with `make test`. For WAL open failure tests in the remember, update, and forget handlers, replace the fixture's journal path with a directory so the next append fails when reopening it.

### Coordinated multi-memory transactions

Predicate renames can update several writable engines when qualified cross-memory propagation is enabled. `src/persistence/transaction.zig` coordinates these updates under a durable, lock-protected transaction record:

- Plan all occurrences before mutation with the shared predicate inventory. Include facts, rule heads and bodies, nested callable terms, qualified calls, and TMS assumptions.
- Stage engine changes and journal intent for every affected memory before publishing the new state. Track a transaction generation so another server can detect that its mounted engine is stale.
- Complete or compensate the whole transaction. A failed journal write, WAL flush, engine installation, or process crash must not expose a partial rename.
- Bootstrap initializes the coordinator, recovers pending transactions, and cleans up completed coordination state before serving MCP requests. A server with an older observed generation refreshes all mounted engines from durable state through an all-or-nothing staged registry refresh.

Do not delete transaction coordination files or repair a partially applied rename by hand. Restart the server to run recovery, then verify `get_persistence_status`, `find_predicate_references`, and the renamed predicate in every affected memory.

## Project discovery (`src/project.zig`)

`zpm serve` resolves its project root before touching the engine:

- `discover(allocator, cwd)` walks up from `cwd`, stopping at a directory that contains `.zpm/`. The walk is bounded to the starting filesystem device; it will not cross mount points into a sibling project.
- Missing `.zpm/` → `ProjectError.NotFound` → the server exits 1 with a hint to run `zpm init`.
- `initProject(cwd)` creates `.zpm/`, `.zpm/kb/default/`, `.zpm/data/`, `.zpm/mounts.json` (initial contents: `[{"name":"default","scope":"project","mode":"rw"}]`), and `.zpm/.gitignore` (contents: `data/`). The CLI treats `ProjectError.AlreadyInitialized` as nonfatal and still [synchronizes project MCP guidance](cli.md#synchronize-project-mcp-guidance).
- `loadKnowledgeBase` loads default knowledge during bootstrap. The registry loads each named segment's `knowledge.pl` as part of its mount.

**Ordering at startup** — discover project → initialize the default engine → load default knowledge and recover persistence → read or discover the mount manifest → register `default` with `mountShared` and open each named memory with `mount` → dispatch tools.

## ADR 0006 Per-segment engines

Trealla can route module-qualified retractions to `user`, so isolation relies on separate interpreters. `MemoryRegistry.mount` creates an engine, loads the segment's base file, and recovers its persistence. `MemoryEntry.owns_engine` controls teardown. `mountShared` registers `default` against the bootstrap-owned engine without taking ownership.

- Resolve reads with `context.getEngineForMemory`. Use `context.resolveWritableMemory` for clause mutations and use the returned `mem.engine` and `mem.pm` together. The resolver rejects unmounted and read-only named memories before mutation. Keep clause strings unqualified and use `wal.nowSeconds()` for journal timestamps.
- Resolve a snapshot's engine and persistence manager using the same memory name, with `getEngineForMemory` and `resolvePersistenceManager`. Both helpers use the bootstrap context for `default`.
- Route top-level queries at the tool boundary with `context.routeGoalByModule`. For `find_predicate_references` with `memory: __all__` and for cross-memory rename propagation, visit each selected engine explicitly. See [query routing and rule constraints](memory-segments.md#cross-memory-queries).
- Verify isolation with the same predicate in `default` and a named segment. Use the existing `clear_context` regression in `tests/functional_mcp_server_test.sh` and the engine tests in `src/prolog/engine.zig`.

## zig-cli command registration

- Define CLI tool arguments once in the tool's `ParamSpec` entries in `src/cli/registry.zig`. `ToolCommand(def)` generates typed options and declared positional arguments, maps parsed values to MCP field names, and invokes the shared handler.
- Register built-in commands in `src/cli/app.zig`. Define upgrade options as typed slots in `src/cli/upgrade.zig`. The app runner handles argv parsing and help.
- Declare a memory-aware tool’s optional string `memory` in both its allocator-backed MCP schema and CLI `ParamSpec`. Check schema parity in `src/cli/registry.zig` and routing in the CLI and MCP functional suites.
- Verify argument validation, help, version output and tool dispatch with `tests/functional_cli_test.sh` via `make functional-test`. See the [CLI reference](cli.md) for the public contract.

## Layer responsibilities

Use `mcp.tools.textResult` for text responses in snapshot and persistence handlers. Constructing content blocks manually caused invalid union tags and crashes when rendering results.

```
src/main.zig                 entry point delegating to CLI commands
src/version.zig              shared version constant
src/cli/init.zig             project initialization and registry-derived MCP guidance sync
src/cli/serve.zig            MCP server lifecycle and STDIO transport
src/cli/registry.zig         tool definitions shared by help and dispatch
src/cli/app.zig              CLI application and command registration
src/cli/tool_command.zig     tool options, argument mapping and dispatch
src/cli/output.zig           text/JSON rendering and result exit status
src/cli/bootstrap.zig        discovers project, starts Engine, loads mounted
                             segments and initializes per-segment persistence
src/cli/memory.zig           `memory create|mount|unmount|list` subcommand group
src/project.zig              .zpm/ discovery, init, kb dir resolution, default base load
src/memory/registry.zig      mount table and named-engine lifecycle
src/mounts/manifest.zig      .zpm/mounts.json serialisation; survives process exit
src/tools/context.zig        default engine, registry and tool routing
src/tools/*.zig              MCP tool handlers; read optional `memory` arg, route
                             writes via Engine + per-segment persistence manager
src/tools/{create,mount,    memory-management tool handlers
  unmount,list}_memory.zig
src/persistence/manager.zig  WAL and snapshot lifecycle, degraded-mode detection
src/persistence/wal.zig      append-only journal (JSON Lines, fsync per write);
                             replay from a sequence number
src/persistence/snapshot.zig Prolog snapshot serialization and discovery
src/tools/term_utils.zig     shared Prolog term parsing for tools + persistence
src/prolog/engine.zig        public Zig API for a single Trealla interpreter
src/prolog/ffi.zig           extern "C" declarations matching Trealla exports
src/prolog/capture.zig       stdout redirection and JSON output parsing for queries
  -> trealla-prolog submodule  actual Prolog machine (C library)
```

Keep Prolog-specific concerns inside `engine.zig` and below. MCP handlers should not know which Prolog implementation backs the engine. The persistence layer treats Prolog terms as opaque payloads — it never inspects them.

## Versioning and evolution

- Changes to `extern "C"` signatures in `src/prolog/ffi.zig` are ABI changes. Both the Zig declarations and the Trealla submodule bindings must be updated and the binary rebuilt; there is no dynamic loading.
- New Prolog operations should be added as new `Engine` methods rather than by exposing `ffi.zig` calls to MCP handlers.
- Trealla upgrades flow through the git submodule reference. Run `git submodule update --init` after pulling to synchronize.

## Further reading

- `prolog-engine.md` for the public Engine API
- `build.md` for toolchain, targets, and CI
- [Upstream ADRs](https://docs.awf-project.ai/zpm/adr/) for full rationale and rejected alternatives
