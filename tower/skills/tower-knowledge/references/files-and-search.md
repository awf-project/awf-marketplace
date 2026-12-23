# Native files and search

Paths are workspace-relative. Optional arguments marked `?`.

| Tool (`tower_` prefix) | Arguments | Behavior |
|---|---|---|
| `find_file` | `query`, `scope?` | Matching `paths`; explicit scope can include dependency roots |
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

## Validate `find_file` scaling

When changing indexed file search, keep correctness and performance assertions separate:

- Assert the expected paths directly.
- Measure a small and 10x larger file set in the same run; require the larger search to stay
  well below 40x the baseline. A quadratic regression approaches 100x and remains visible without
  making debug-build wall-clock time a flaky contract.
- Keep the absolute 100 ms AC4 bound as an ignored release test. Run it explicitly with:

```sh
cargo test --release -p core_engine --lib -- --ignored ac4_
```

Do not use a debug-build wall-clock assertion as the only performance guard: loaded machines can
exceed it even when search complexity is unchanged.
