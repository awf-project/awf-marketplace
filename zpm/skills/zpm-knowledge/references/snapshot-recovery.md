# Snapshot Recovery

Use this procedure when a memory created by an affected older build fails to
mount because a generated `:- dynamic(...)` declaration is malformed. The
failure can occur when a fact argument contains `:` or `:-`; new saves validate
in a fresh engine before replacing a checkpoint. See the [shared portal's
snapshot recovery guidance](https://docs.awf-project.ai/zpm/user-guide/knowledge-base-persistence/#recover-an-invalid-snapshot-safely)
for the upstream user documentation.

## Safe repair

Stop every ZPM process using the project. Back up the entire affected memory
directory before editing anything; preserve `knowledge.pl`, snapshots, the
active WAL, and journal archives.

```bash
memory_dir=.zpm/kb/feature_auth
backup_dir="/safe/recovery/location/feature_auth-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$backup_dir"
cp -a "$memory_dir/." "$backup_dir/"
diff -qr "$memory_dir" "$backup_dir"
```

Inspect the failing `<name>.pl` snapshot. Compare each generated declaration
with its fact heads. For example, this fact requires `adr/3`:

```prolog
adr(boundary, 'Domain', 'Keep std::fs outside domain').
:- dynamic(adr/3).
```

Repair only the generated declaration in a separate copy first. Leave fact
clauses, other snapshots, `knowledge.pl`, and WAL files unchanged. Start ZPM
against the copy, query each affected predicate, and verify expected facts
appear exactly once. Apply the same declaration-only repair to the original
only after the copy mounts successfully. Keep the byte-for-byte backup for
rollback.

Do not remove the memory directory or active WAL to work around a mount
failure. The WAL may contain mutations made after the snapshot and is part of
the recovery path.
