# Instruction synchronization

Run initialization from the workspace root:

```bash
tower init
tower init --sync-instructions
```

`tower init` creates missing `.towerignore` and `.tower/config.toml`, then synchronizes concise
Tower MCP guidance. Existing regular scaffold files are preserved and reported as notes; this
includes a hand-written `.towerignore`, so a missing config is still created and initialization
continues. A fully initialized workspace can be initialized again successfully. A non-regular
`.towerignore` is an error because Tower cannot read it as ignore rules. `--sync-instructions` is
recovery/refresh-only: it updates agent guidance but does not create or modify either Tower
scaffold file.

## Target selection

Select exactly one root instruction file using this precedence:

1. Existing `AGENTS.md`.
2. Existing `CLAUDE.md` when `AGENTS.md` is absent.
3. New root `AGENTS.md` when neither exists.

Preserve the unselected instruction file. Do not manually copy generated tool tables between
files; rerun synchronization after the connected public tool catalog changes.

## Managed block

Tower replaces only the block between these exact markers:

```markdown
<!-- tower:mcp:start -->
## Tower MCP Usage

...
<!-- tower:mcp:end -->
```

If no markers exist, append a new block. Preserve all surrounding content and the document's LF
or CRLF newline style. The generated table contains the shared public MCP tool names and purposes;
see [MCP public-tool catalog](mcp-public-tool-catalog.md).

Malformed marker layouts are rejected rather than partially edited: missing pairs, reversed
markers, nested markers, or repeated markers require manual correction. Synchronization also
validates target ownership and publishes updates atomically, so symlinks, concurrent edits, and
interrupted writes cannot silently replace an unrelated instruction file.

## Recovery

If synchronization fails after scaffolding, treat the scaffold as complete. Correct or replace the
instruction target, then rerun `tower init` or `tower init --sync-instructions`. A synchronization
failure is recoverable and must not roll back successfully created Tower configuration files.
