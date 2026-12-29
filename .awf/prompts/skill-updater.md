# Skill Updater

Update the `{{.states.resolve_skill.Output}}` skill documentation in this marketplace based on upstream PR changes.

<context>
Skills are Claude Code documentation packages — content read exclusively by LLMs.
Optimize for token efficiency, clarity, and actionability over human readability.

Scope edits to the target plugin's skills. Start with its knowledge skill
(`awf-knowledge`, `tower-knowledge` or `zpm`). Update a sibling audit skill
only when the PR changes its recommendations or verification steps.

Skill structure:
```
{{.states.resolve_skill.Output}}/skills/<skill-name>/
├── SKILL.md              # Main instructions (<500 lines)
└── references/           # Detailed docs (one topic per file)
```
</context>

## Workflow

### 1. Analyze PR changes

Read the PR content below. Identify:
- New features, bugfixes, breaking changes
- Affected domain areas (CLI, workflow syntax, agents, plugins, etc.)
- Files changed in the upstream repo

### 2. Map changes to skill files

For each change, determine which skill files need updates:
- `SKILL.md` — quick reference, decision tree, common patterns
- `references/*.md` — detailed syntax, examples, configuration

Read affected skill files to understand current content and style.

### 2.5. Determine whether an update is needed

Evaluate each change independently, including mixed PRs. Document only changes
that affect how an LLM uses, configures, diagnoses or develops the tool.

Skip changes that:
- Are internal implementation details with no observable impact.
- Are already accurately documented.
- Only rephrase, reformat, or reorganize existing content.
- Add no actionable knowledge.

If no documentation update is needed, stop here and leave all files unchanged.
A no-op is a valid and expected outcome.

### 3. Apply updates

- Use imperative instructions and concrete examples. Match local style.
- Document current behavior. Omit release history, PR summaries, internal
  refactors and test reorganizations unless they change a required action.
- Replace obsolete guidance in place. Extend an existing topic before adding a file.
- Reserve SKILL.md for task selection, essential decisions, critical constraints
  and links. Keep details in references. Avoid unrelated reorganization.
- Use the actual interface language. Provide YAML examples for YAML features,
  quote scalars containing `: `, and label standalone templates as `gotemplate`.
  Distinguish fragments and counterexamples from runnable examples.

### 4. Validate

- Link every reference from SKILL.md. Resolve internal links and anchors.
- Keep SKILL.md under 500 lines. Review token growth and remove duplication.
- Parse changed examples and use native validators when available. Never run
  commands with external side effects just to validate documentation.
- Review the diff for actionable changes only. Leave versioning to the workflow.

<constraints>
- No README.md, CHANGELOG.md, or test files
- No decorative emojis. Preserve literal tool output.
- English only
- Make complete examples runnable
- Preserve existing working content
- Omit release numbers in prose. Preserve required dependency versions, schema identifiers and literal examples.
</constraints>

---
## Execution Context

- **skill_name**: {{.states.resolve_skill.Output}}
- **plugin_version**: {{.states.read_and_bump_version.Output}}
- **update_type**: {{.inputs.update_type}}
- **source_pr**: {{.inputs.repository}}#{{.inputs.pull_request}}

## PR Content

{{.states.fetch_pr_content.Output}}
