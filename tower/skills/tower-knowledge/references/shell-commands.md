# Run configured commands

Use `tower_run_command` only for a workspace that explicitly enables the shell policy. The tool
is host-owned, absent by default, unavailable to sidecar extensions, and never routable through
external-project queries.

## Configure the allowlist

Add this to `<workspace>/.tower/config.toml`:

```toml
[shell]
enabled = true
timeout_secs = 30
stdout_max_bytes = 65536
stderr_max_bytes = 65536

[[shell.commands]]
name = "check"
argv = ["cargo", "check", "--workspace"]
```

Use one `[[shell.commands]]` entry per command. Names must be unique and contain only ASCII
letters, digits, `_`, or `-` (first character must be alphanumeric; maximum 64 bytes). `argv[0]`
is the executable; fixed arguments remain configured and request arguments are appended. Tower
executes direct argv and never interprets shell syntax, pipelines, redirection, or background
jobs. The enabled policy requires at least one command.

`timeout_secs` must be 1–86,400. `stdout_max_bytes` and `stderr_max_bytes` must each be
1–16,777,216. Defaults are 30 seconds and 65,536 bytes per stream. Unknown fields and invalid
values fail startup. Restart the workspace daemon after changing configuration.

## Call the tool

The strict MCP request schema requires `command`; `args` defaults to an empty string array and
`cwd` defaults to the workspace root:

```json
{
  "name": "tower_run_command",
  "arguments": {
    "command": "check",
    "args": ["--all-targets"],
    "cwd": "crates/core_engine"
  }
}
```

Equivalent YAML request shape:

```yaml
name: tower_run_command
arguments:
  command: check
  args: [--all-targets]
  cwd: crates/core_engine
```

Pass an existing workspace-relative directory for `cwd`. Absolute paths, `..` traversal, missing
paths, files, and symlink escapes outside the workspace are rejected before spawning.

## Interpret results

Successful execution returns a structured result:

```json
{
  "status": { "kind": "exited", "code": 0 },
  "stdout": {
    "kind": "text",
    "text": "Finished\n",
    "byte_count": 9,
    "truncated": false
  },
  "stderr": {
    "kind": "text",
    "text": "",
    "byte_count": 0,
    "truncated": false
  },
  "timed_out": false
}
```

Each stream drains concurrently and is capped independently. Retain only the configured prefix;
`byte_count` reports the captured byte count and `truncated` reports discarded output. UTF-8 is
returned as `kind: "text"`; invalid UTF-8 is returned as `kind: "bytes"` with base64 data.

A normal nonzero exit is still a structured result with its numeric exit code. A timeout
terminates and reaps the complete process tree, then returns `timed_out: true`. Caller
cancellation performs the same cleanup and returns the standard cancellation error.

Invalid arguments, unknown/disallowed commands, and invalid working directories are invalid-args
errors. Spawn and other process failures are sanitized execution errors; do not expect command
arguments, output, executable paths, or raw OS diagnostics in public errors or default logs.

For the complete wire schema, see the installed MCP tool descriptor and the
[`tower_run_command` contract](https://docs.awf-project.ai/tower/reference/mcp-tool-reference/#tower_run_command).
