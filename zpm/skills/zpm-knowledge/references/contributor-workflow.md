# Contributor Workflow

Read the upstream `CONTRIBUTING.md` for repository-specific issue, setup, testing and pull-request instructions. Treat it as the source of truth when local workflow details change.

## Verify changes

Run the aggregate quality target from the ZPM source checkout:

```sh
set -euo pipefail
git submodule update --init
make quality
```

Use the individual targets documented in the [build reference](build.md#make-targets) to diagnose a failing lint, unit-test or functional-test stage. Do not run these checks from a project that merely consumes the ZPM skill.

## Maintain documentation

Route product-guide and ADR changes through the shared AWF documentation portal. Do not create a second local copy of portal content in the skill. The [architecture reference](architecture.md) links the authoritative ADR index and pages.

When a documentation issue triggers the repository's project-documentation workflow, follow that workflow's accepted issue identifier format and let the workflow validate the identifier before making the handoff.

## Pull requests

Before opening or updating a pull request:

1. Read `CONTRIBUTING.md` and the relevant source and reference docs.
2. Initialize the Trealla submodule if the checkout is fresh.
3. Run `make quality`.
4. Update the skill reference only when the change affects ZPM behavior, interfaces, diagnostics or contributor workflow.
5. Link to the shared portal for product guides and ADRs instead of duplicating their full text.
