# Search configured dependency roots

Use dependency search for read-only visibility into trusted external source trees. Tower never
discovers roots automatically. Configure each root explicitly, then opt in per search request.

## Configure roots

Add this to the active workspace's `.tower/config.toml`:

```toml
[dependencies]
ignore = ["target/", "*.generated.rs"]
max_files = 10000
max_file_bytes = 1048576
max_total_bytes = 67108864

[[dependencies.roots]]
id = "library"
path = "../library-src"
```

Resolve `path` relative to the workspace. Use a unique stable `id`; it appears in results and
locators. The positive limits are aggregate bounds except `max_file_bytes`, which applies per
file. Omitted values use the defaults above. Apply ignore rules before file and byte accounting.

Tower confines roots to their configured canonical trees. Reject traversal, unsafe roots, and
symlink escapes. Invalid TOML, unknown fields, invalid ignore rules, duplicate IDs, and invalid
limits fail startup without exposing private paths or rejected input. Missing or unavailable roots
are non-fatal; report them in `dependency_report` while keeping workspace search available.
Restart the daemon after changing configuration.

## Opt in to dependency scope

Pass the exact `scope` object to either native search tool. Both flags are required when `scope`
is present:

```yaml
name: tower_search_text
arguments:
  pattern: ConnectionPool
  scope:
    workspace: true
    dependencies: true
```

Use the same scope with filename search:

```yaml
name: tower_find_file
arguments:
  query: "*.rs"
  limit: 20
  scope:
    workspace: true
    dependencies: true
```

When both origins are enabled, filename hits are ranked together before `limit` is applied;
the best results can come from either the workspace or a dependency root. Scoped filename
responses use `results` objects with `locator`, `path`, `origin`, and `match_kind`, plus
`root_id` for dependency hits, and report the pre-limit count in `total`.

Omit `scope` to preserve the legacy workspace-only response. Setting both flags to `false`
returns no hits but still returns the current dependency report.

## Interpret scoped results

Scoped search results include `locator`, `path`, and `origin`; dependency results also include
`root_id`. A dependency locator is canonical and read-only:

```yaml
locator: dependency://library/src/pool.rs
path: src/pool.rs
origin: dependency
root_id: library
```

Workspace results use `origin: workspace`. Do not pass a dependency locator to a mutating tool,
formatter, or formatter queue; Tower rejects it before writable storage access.

Scoped responses include `dependency_report` with `indexed_files`, `indexed_bytes`,
`skipped_files`, `truncated`, `limit_reasons` (`file_count`, `file_size`, or `total_bytes`), and
sanitized per-root `issues`. A report may contain issues while returning successful matches.

## Refresh and failure handling

Tower scans dependency roots during daemon preparation and explicit reindex. Roots are not watched
for live changes. After large external changes, refresh the complete snapshot:

```yaml
name: tower_reindex
arguments: {}
```

The completed dependency snapshot is published atomically. A concurrent search sees either the
previous complete snapshot or the new one; it never sees a partial scan. Inspect
`dependency_report` after search and reindex rather than treating a successful transport response
as proof that every root was readable or within budget.
