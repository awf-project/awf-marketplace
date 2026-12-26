# Native files and search

Paths are workspace-relative. Optional arguments marked `?`.

| Tool (`tower_` prefix) | Arguments | Behavior |
|---|---|---|
| `find_file` | `query`, `limit?`, `scope?` | Ranked matching `paths`; `limit` is 1–1000; explicit scope can include dependency roots |
| `list_dir` | `path`, `recursive?`, `max_depth?` | Sorted indexed `entries`; root = `""` or `"."` |
| `search_text` | `pattern`, `scope?` | Matches: path, line number, content; explicit scope can include dependency roots |
| `read_file` | `path`, `with_version?` | Content; version only with `with_version:true` |
| `create_file` | `path`, `content`, `expected_version?` | Creates **or overwrites** |
| `create_directory` | `path` | Recursive creation |
| `delete_file` | `path` | Deletes file/index entry; no version guard |
| `edit_range` | `path`, `start_byte`, `end_byte`, `replacement`, `expected_version?` | Byte edit; per-file errors |
| `global_replace` | `target`, `replacement`, `expected_versions?` | Literal replacement in all indexed files |
| `reindex` | none | Rebuild files/search; returns `files_indexed` |

`list_dir` excludes ignored paths and empty directories. `max_depth` must be positive
with `recursive:true`. Unknown directory prefix → empty listing; tracked file → invalid argument.
When `scope` is present, supply both boolean fields: `workspace` and `dependencies`. Omitting
`scope` preserves the legacy workspace-only response. Scoped results include origin/locator
metadata and a dependency report; dependency locators are read-only. See [dependency search](dependency-search.md)
for configuration, confinement, limits, and examples.

Index visibility: [setup](setup.md). Write contracts: [safe edits](safe-edits.md).

Payloads may be JSON inside a text content block.
Errors: unknown tool `-32001`, missing resource `-32002`, invalid arguments `-32602`,
execution failure `-32603`.

## `tower_find_file`

Choose plain text for ranked discovery and glob syntax for exact path filtering.

### Plain-text ranking

Rank hits in this order:

1. `exact_name` — filename equals the query, case-sensitive.
2. `exact_name_ignore_case` — filename equals the query, ignoring case.
3. `path_suffix` — a query containing `/` matches the path suffix at a component boundary.
4. `name_prefix` — filename starts with the query.
5. `substring` — path contains the query.
6. `fuzzy` — path shares one or more whole query words.

Matching is case-insensitive after the two exact-name tiers. Within a tier, rank paths
sharing more whole query words first, then sort paths lexicographically. Query words are
not split into three-character prefixes.

```yaml
name: tower_find_file
arguments:
  query: RefsPushedHandler.php
```

The response preserves the existing `paths` array and aligns `match_kinds` with it; `total`
is the hit count before any limit:

```yaml
paths:
  - src/MessageHandler/RefsPushedHandler.php
match_kinds:
  - exact_name
total: 1
```

### Glob queries

Treat any query containing `*` or `?` as a glob. Return only matching paths, with every
`match_kinds` entry set to `glob`. Match globs case-sensitively on Unicode characters:

- `*` matches zero or more characters except `/`.
- `?` matches exactly one character, including a non-ASCII character.
- `**` crosses directory separators when the pattern contains `/`.
- Expand brace alternatives before matching. For example, `src/{**,gen}/lib.rs` also matches
  `src/lib.rs`.
- A pattern without `/` matches filenames anywhere; a pattern with `/` matches the whole
  workspace-relative path.

```yaml
name: tower_find_file
arguments:
  query: "**/{RefsPushedHandler,IssueClosedHandler}.php"
```

Tower rejects malformed or oversized glob patterns as invalid arguments. Do not retry an
invalid glob as fuzzy text; remove the malformed syntax or use a literal query without `*`
or `?`.

### Result limits

Set `limit` to an integer from 1 through 1000 to return only the best hits. `total` remains
the number of matches before truncation. Omit `limit` to return all hits.

```yaml
name: tower_find_file
arguments:
  query: "*.php"
  limit: 20
```

With dependency scope enabled, rank workspace and dependency hits together before applying
`limit`; the best result can come from either origin. Scoped responses use `results` objects
with `locator`, `path`, `origin`, and `match_kind` (plus `root_id` for dependencies), and
retain `dependency_report`:

```yaml
name: tower_find_file
arguments:
  query: Client.rs
  limit: 1
  scope:
    workspace: true
    dependencies: true
```

```yaml
results:
  - locator: dependency://library/src/Client.rs
    path: src/Client.rs
    origin: dependency
    root_id: library
    match_kind: exact_name
total: 2
```
