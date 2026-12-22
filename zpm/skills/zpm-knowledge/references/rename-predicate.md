# Rename Predicates Safely

Use `rename_predicate` to atomically rename a Prolog functor across one or more writable memory segments. It updates matching facts, rule heads and bodies, nested callable terms, qualified calls, and TMS justifications while preserving assumption names. Use `dry_run` to inspect impact before mutation.

## Workflow

1. Run `find_predicate_references` with `memory: "__all__"` and the known `arity`. This uses the same deterministic predicate inventory as rename planning.
2. Confirm the target memory is writable and the new functor/arity does not already exist.
3. Run a dry run and inspect counts, affected rules, cross-memory impact, warnings, and read-only skips. A dry run performs no transaction or persistence mutation.
4. Apply the same request with `dry_run: false` or omit the field.
5. Query the new functor in every affected memory and verify the old functor is gone from writable memories. If a server was already running during the rename, its next tool call refreshes stale engine state from durable storage.

## Basic rename

```bash
zpm remember-fact --fact 'task_status(f024,in_progress)'
zpm define-rule 'active_work(X)' --body 'task_status(X,in_progress)'

zpm rename-predicate \
  --old_functor task_status \
  --new_functor feature_status \
  --arity 2 \
  --dry_run true

zpm rename-predicate \
  --old_functor task_status \
  --new_functor feature_status \
  --arity 2

zpm query-logic --goal 'feature_status(X,Y)'
zpm query-logic --goal 'task_status(X,Y)'
```

For MCP, the equivalent request is:

```yaml
method: tools/call
params:
  name: rename_predicate
  arguments:
    old_functor: task_status
    new_functor: feature_status
    arity: 2
    memory: default
    dry_run: true
    propagate_cross_memory_refs: false
```

## Parameters and result

Required parameters:

- `old_functor`: valid current Prolog atom.
- `new_functor`: valid new Prolog atom.

Optional parameters:

- `arity`: exact arity. Omit only when the old functor has one arity; omission with multiple arities is an error.
- `memory`: target mounted segment; defaults to `default` and must be writable for a real rename.
- `dry_run`: return the impact report without changing the knowledge base; defaults to `false`.
- `propagate_cross_memory_refs`: rewrite qualified references in other writable mounted segments; defaults to `false`.

Successful results contain:

```json
{
  "renamed_facts": 2,
  "rewritten_rule_bodies": 1,
  "affected_rule_ids": ["active_work(X)"],
  "cross_memory_impact": {
    "rewritten": [],
    "warnings": [],
    "skipped_readonly": []
  },
  "is_error": false
}
```

`dry_run: true` has the same response shape and guarantees no mutation. `affected_rule_ids` lists affected rule heads; textual rule diffs are not returned, so re-query those rules when needed. Reports are deterministic for the same durable state.

## Arity and TMS handling

Rename one arity without touching another:

```bash
zpm remember-fact --fact 'task_status(pending)'
zpm remember-fact --fact 'task_status(f024,done)'
zpm rename-predicate --old_functor task_status --new_functor feature_status --arity 2
```

`task_status/1` remains unchanged. If `arity` is omitted while `task_status/1` and `task_status/2` both exist, the call fails with the detected arities.

Assumption identifiers remain unchanged. A justification such as `task_status(f024,done)` is rewritten to `feature_status(f024,done)`.

## Cross-memory propagation

Cross-memory impact is always reported. With propagation disabled, writable segments containing qualified references appear in `cross_memory_impact.warnings` and remain unchanged:

```json
{"memory":"audit","refs":1,"reason":"propagate_cross_memory_refs=false"}
```

Enable propagation to rewrite qualified calls such as `default:task_status(X,done)` in every writable mounted segment:

```bash
zpm rename-predicate \
  --old_functor task_status \
  --new_functor feature_status \
  --arity 2 \
  --propagate_cross_memory_refs true
```

The equivalent MCP request is:

```yaml
method: tools/call
params:
  name: rename_predicate
  arguments:
    old_functor: task_status
    new_functor: feature_status
    arity: 2
    memory: default
    dry_run: false
    propagate_cross_memory_refs: true
```

Each changed segment appears in `cross_memory_impact.rewritten` with `memory` and `rules_updated`. Read-only segments are never modified; they appear in `skipped_readonly` with `memory`, `refs`, and reason `read-only`. The target memory itself cannot be read-only. Propagation is one coordinated transaction across all selected writable memories: either every planned rewrite is durable or every affected memory is restored to its prior state.

## Guardrails and errors

- Reject `old_functor == new_functor`.
- Reject a target functor/arity that already exists; this operation never merges predicates.
- Reject protected ISO operators such as `=/2`, `,/2`, `;/2`, and `is/2`.
- Reject invalid or missing required arguments with `InvalidArguments`.
- Reject an unmounted memory or a read-only target before mutation.
- Treat an old functor with no matching facts or rule references as a successful zero-count no-op.

All mutations are atomic. A failed write or WAL flush must leave affected memories unchanged. The coordinator records durable transaction state and compensating information under the project persistence area, so a process crash during commit is resolved during the next server bootstrap. Do not manually edit or delete transaction/WAL files while recovery is pending; restart the server and inspect the persistence status and affected predicates. Long-running servers refresh mounted engines when their observed durable generation is stale, so concurrent rename clients converge before later reads or writes.
