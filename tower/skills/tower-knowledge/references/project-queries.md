# Query another configured project

Use Tower's cross-project tools to read a second workspace without changing the active
workspace or discovering untrusted directories.

## Configure an external project

Add an explicit entry to the active workspace's `.tower/config.toml`:

```toml
[projects]
external_availability_timeout_secs = 10

[[projects.queryable]]
id = "shared-lib"
name = "Shared library"
path = "../shared-lib"
```

The `id` is the stable machine-facing selector. `name` is the human-facing selector, and
`path` is the configured workspace path. Every entry must have a unique ID, name, and
workspace identity. Tower does not scan for other projects. The timeout bounds locating,
spawning, and initializing the target daemon; it must be a positive integer and defaults to
10 seconds.

Restart the active daemon after changing configuration. List configured targets:

```json
{
  "name": "tower_list_projects",
  "arguments": {}
}
```

Response:

```json
{
  "projects": [
    { "id": "shared-lib", "name": "Shared library", "path": "../shared-lib" }
  ]
}
```

## Run a read-only query

Select one project and forward one of `tower_find_file`, `tower_list_dir`, `tower_search_text`,
or `tower_read_file`:

```json
{
  "name": "tower_query_project",
  "arguments": {
    "project": { "id": "shared-lib" },
    "tool": "tower_search_text",
    "arguments": { "pattern": "ConnectionPool" }
  }
}
```

Successful results identify the source project and preserve paths relative to that project's
workspace:

```json
{
  "project": { "id": "shared-lib", "name": "Shared library" },
  "result": {
    "matches": [
      {
        "path": "src/pool.rs",
        "line_number": 12,
        "line_content": "struct ConnectionPool;"
      }
    ]
  }
}
```

Use exactly one selector field: `id`, `name`, or `path`. A valid query with no matches returns
an empty result with the same project identity. The active workspace remains the caller's
context; result paths are not rewritten to absolute paths.

## Safety and failures

Only explicitly classified read-only native tools can be routed. File creation, editing,
deletion, formatting, lint fixes, debugging, shell execution, extension tools, unknown tools,
and ambiguous operations are rejected before target connection or dispatch. In particular,
`tower_run_command` is never forwarded to an external project, even when the target enables its
own shell policy. Path validation rejects invalid or active-workspace identities. A temporarily
unavailable configured target produces a bounded, project-attributed error; local tools remain
usable. After target initialization, the routed operation keeps its own configured budget and
caller cancellation.

The routed MCP session correlates every response with its request ID. When a call times out, keep
any partly read line intact and discard a later response only when its ID belongs to a call already
abandoned by timeout. Do not consume or reinterpret a response for the active call. An unexpected
ID that does not belong to an abandoned call remains an error; never advance a later call with a
stale response.

```yaml
routed_session_timeout:
  timed_out_request: 144
  late_reply:
    id: 144
    action: discard
  active_request:
    id: 145
    reply_id: 145
    action: accept
  unrelated_reply:
    id: 999
    action: error
```

For application errors, branch on the numeric JSON-RPC code and `data.code`, not the message:

| JSON-RPC code | `data.code` | Meaning |
|---:|---|---|
| `-32060` | `external_read_only_boundary` | The requested tool is mutating, unknown, extension-provided, or ambiguous. |
| `-32061` | `external_project_unavailable` | Target acquisition or initialization exceeded the availability budget. |
| `-32062` | `external_target_failure` | Target handshake, initialization, or invocation failed. |
| `-32063` | `external_target_response_invalid` | Target returned an invalid response. |
| `-32064` | `external_query_cancelled` | Caller cancellation reached the external query. |

Failure data includes the resolved `{ "id", "name" }` project identity and the operation name.
Invalid or ambiguous selectors and malformed arguments are ordinary invalid-parameter errors.
