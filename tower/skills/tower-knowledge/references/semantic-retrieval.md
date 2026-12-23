# Semantic retrieval

Use the eager `semantic_context` sidecar to search code by meaning, find related files, or assemble
task context within a token budget. It indexes eligible workspace source separately from Tower's
VFS and AST indexes. Configure it only when an OpenAI-compatible embedding service is available.

## Enable a local provider

Install the `semantic_context` extension and add this to `.tower/config.toml`:

```bash
make install-extensions EXTENSIONS=semantic_context
```

```toml
[semantic_context]
enabled = true

[semantic_context.embedding]
provider = "openai_compatible"
base_url = "http://127.0.0.1:11434/v1"
model = "nomic-embed-text"
batch_size = 32
```

Restart the workspace daemon after changing configuration. Tower does not start the embedding
service or download its model. Loopback HTTP is the safe default. For a remote service, set
`allow_remote = true` and use explicit HTTPS; this authorizes sending workspace snippets off-host.
Set `api_key_env` to an environment-variable name when authentication is required; never put the
token in TOML. See [configuration and startup](configuration-and-startup.md) for optional timeouts,
chunking, dimensions, and store settings.

If the section is absent or disabled, tools remain discoverable but return:

```yaml
status: unsupported
reason: provider_not_configured
```

## Build or refresh

Rebuild after changing the embedding model, vector dimensions, or chunking settings, or when a
tool returns `status: reindex_required`:

```yaml
name: tower_semantic_reindex
arguments: {}
```

An `ok` result reports `indexed_files`, `indexed_chunks`, and `generation`. Explicit
`tower_semantic_reindex` recomputes every eligible chunk; use it after an embedding-space change
or when a full rebuild is intentional.

Normal startup catch-up applies indexed, changed, and deleted file events incrementally. For each
path, reuse an existing vector only when all of these match the current configuration and content:

```yaml
reuse_if:
  content_hash: same
  chunking_fingerprint: same
  embedding_model: same
  dimensions: same
  normalized_provider_endpoint: same
```

Only paths that fail this identity check reach the provider. Pack their chunks across files into
requests of at most `[semantic_context.embedding] batch_size` inputs. Event delivery sends complete
batches; the catch-up fence sends the final remainder. This avoids re-embedding unchanged files
and prevents vectors from another server or an index written before this reuse protocol from being
published. Vector widths are reconciled before publication, and the index rejects vectors from a
different embedding space, so model or width changes cannot publish mixed vectors.

The semantic store is SQLite at `.tower/semantic_context/index.sqlite3`; it is separate from
`.tower/db/`.

## Search by meaning

```yaml
name: tower_semantic_search
arguments:
  query: "where are deleted files removed from the index?"
  limit: 5
  languages: [rust]
  lexical_rerank: true
```

Required fields are `query` and integer `limit`; `limit` is 0–1,000. Optional `languages` and
workspace-relative `path_prefixes` narrow the candidates. `lexical_rerank` defaults to `false`.
Hits include `path`, UTF-8 `start_byte`/`end_byte`, `score`, `language`, `snippet`, and `reason`.

## Find related files

```yaml
name: tower_semantic_related_files
arguments:
  path: crates/core_engine/src/adapters/daemon/lifecycle.rs
  limit: 5
  path_prefixes: [crates/]
```

`path` must be workspace-relative. Results are deduplicated `files` entries with `path`, `score`,
and `reason`; `languages` and `path_prefixes` are optional filters.

## Assemble bounded task context

```yaml
name: tower_semantic_context_for_task
arguments:
  task: "explain how the watcher updates the index"
  token_budget: 1200
  limit: 8
  path_prefixes: [crates/]
```

`token_budget` is 0–1,000,000 and `limit` is 0–1,000. The result contains diversified `chunks`,
`estimated_tokens`, `truncated`, and `eligible_unfitted`. The estimate is deterministic and
conservative (UTF-8 bytes plus separator cost), not tokenizer-specific; the tool stops before a
chunk would exceed the budget. A zero budget returns no chunks and reports eligible context that
could not fit.

For tasks longer than 240 characters, Tower derives at most 8 short sub-queries from the title,
lines, and sentences, embeds them in one provider batch, and scores each candidate by its best
sub-query match. It then applies the existing lexical blend (`0.8` semantic, `0.2` lexical) using
named identifiers and workspace paths from the task. Identifier extraction is bounded to the first
32 symbols and paths. This preserves named files in long multi-step tasks without growing peak
memory with the number of sub-queries.

Tasks of 240 characters or fewer use the original single-query path and return a byte-identical
response. The request contract is unchanged:

```yaml
name: tower_semantic_context_for_task
arguments:
  task: >-
    Update Space, RepositoryManager, PushTracker, and RefsPushedHandler across the push workflow;
    preserve existing tests and document the event flow.
  token_budget: 1200
  limit: 6
```

## Handle failures

Treat structured tool payloads as operation results, not MCP transport failures:

- `status: reindex_required`: run `tower_semantic_reindex`.
- `status: error`, `code: provider_unavailable|provider_timeout|provider_invalid_response`: fix or
  verify the embedding service and retry.
- `status: error`, `code: provider_dimension_mismatch|storage_error`: verify configuration or
  rebuild the semantic index.
- `status: error`, `code: operation_timeout`: inspect `timeout.operation`, `timeout.layer`, and
  `timeout.budget_ms`; increase the relevant configured budget only when appropriate.

Invalid arguments, unknown fields, invalid paths, and out-of-range values are request errors.
Check semantic-context readiness after daemon startup; tool discovery alone does not prove the
sidecar has completed catch-up.
