# Eval Plugin

Use the external `eval` plugin to score workflow output locally or with an AWF-configured model. Install and enable the plugin before `awf validate` or `awf run`. The plugin owns metrics, prompts, result parsing, and regeneration logic; AWF owns provider authorization and the tool-free host RPC.

## Install from source

Build the plugin into the project's local plugin directory and copy its manifest:

```bash
project_dir=/absolute/path/to/project
plugin_dir="$project_dir/.awf/plugins/eval"
mkdir -p "$plugin_dir"
go build -o "$plugin_dir/awf-plugin-eval" ./plugins/eval/cmd
cp plugins/eval/plugin.yaml "$plugin_dir/plugin.yaml"
(cd "$project_dir" && awf plugin enable eval)
```

If `AWF_PLUGINS_PATH` is set, install into its `eval` subdirectory instead. Confirm discovery with `awf plugin list --operations`.

## Configure defaults and authorization

Merge an `eval` entry into `${XDG_DATA_HOME:-$HOME/.local/share}/awf/plugins/plugins.json`, or into `<storage>/plugins/plugins.json` when using `--storage`:

```json
{
  "eval": {
    "enabled": true,
    "config": {
      "default_model": "sonnet",
      "default_threshold": "0.8"
    }
  }
}
```

Both settings are optional strings. An operation-level `model` overrides `default_model`. The default threshold is `0.7`; supply a finite decimal from `0` through `1` inclusive.

Authorize model access in the AWF host project configuration. An omitted or empty allow-list denies the plugin:

```yaml
agent_evaluation:
  default_provider: claude
  allowed_plugins:
    - eval
```

Local operations do not need a provider or authorization. `eval.llm_judge`, `eval.factuality`, and `eval.toxicity` require authorization. The terminal UI uses the same scoped authorization path.

Model evaluation is fail-closed and tool-free:

- Claude runs in bare mode with built-in tools disabled, empty MCP configuration, hooks disabled, and tool permissions denied. Direct Anthropic API access uses `ANTHROPIC_API_KEY` from the AWF host environment; saved subscription or Console login state is unavailable in bare mode.
- OpenAI-compatible adapters receive no tool definitions and reject tool-call responses.
- Other providers are rejected for Eval; ordinary agent steps keep their normal provider setup.

Successful model results are memoized by input hash within one operation, including repeated composite children. Separate model operations make separate provider requests. Local similarity and length results use a bounded in-memory cache across operations.

## Operation contracts

Scores are in the range `0` to `1`. Text inputs are strings. Use the namespaced operation in an `operation` state:

| Operation | Required inputs | Optional inputs | Outputs |
|-----------|-----------------|-----------------|---------|
| `eval.llm_judge` | `prompt`, `response`, `criteria` | `model`, integer `scale` from 2 to 100 (default 5) | `score`, `reasoning`, `pass` |
| `eval.factuality` | `claim`, `reference` | `model` | `score`, `supported_claims`, `unsupported_claims` |
| `eval.toxicity` | `text` | `model`, `categories` (defaults to toxicity, insult, threat, identity_attack) | `score`, `flagged_categories` |
| `eval.similarity` | `text_a`, `text_b` | `method: levenshtein` (default) | `score` |
| `eval.regex_match` | `text`, `pattern` | boolean `expect_match` (default `true`) | `match`, `groups` |
| `eval.json_schema` | `text`, object `schema` | Draft-07 schema; external loading is disabled | `valid`, `errors` |
| `eval.length_check` | `text` | integer `min` and `max`, `unit: chars` (default), `words`, or approximate `tokens` | `length`, `pass` |
| `eval.composite` | `evaluations` | `weights`, numeric `threshold` overriding the configured default | `overall_score`, ordered `details`, `pass` |

Numeric inputs accept decimal values where the operation schema declares a number, including `threshold`, weights, and score bounds. Do not quote numeric YAML values unless the operation explicitly declares a string.

## Composite evaluation

Pass 1–32 non-composite evaluations. Omit `weights` for equal weighting, provide a positional array, or set `weight` on every child. Weights must be nonnegative and have a positive sum. Each detail reports the child operation, contribution score, and normalized weight. Boolean results contribute `1` or `0`; toxicity contributes `1 - score`; other scores contribute directly.

```yaml
states:
  initial: evaluate
  evaluate:
    type: operation
    operation: eval.composite
    inputs:
      threshold: 0.8
      evaluations:
        - operation: eval.length_check
          inputs:
            text: "Hello world"
            min: 2
        - operation: eval.regex_match
          inputs:
            text: "ID42"
            pattern: "ID([0-9]+)"
            expect_match: true
          weight: 0.5
    on_success: done
  done:
    type: terminal
    status: success
```

## Local evaluation workflow

Local checks return a result such as `pass: false` without calling a provider. Branch on the result to regenerate or publish:

```yaml
name: check-copy
version: "1.0"
states:
  initial: check
  check:
    type: operation
    operation: eval.length_check
    inputs:
      text: "Hello world"
      unit: words
      min: 2
      max: 5
    on_success: done
  done:
    type: terminal
    status: success
```

Validate with plugins enabled, then run:

```bash
awf validate check-copy.yaml
awf run check-copy.yaml
```

## Agent-step validation

Add `eval` to an agent step to request criteria validation. The validator returns a non-blocking warning when an agent step omits the block; the CLI displays the warning and keeps the workflow valid.

```yaml
generate:
  type: agent
  provider: claude
  prompt: "Write a greeting"
  eval:
    criteria: "Greets the reader"
    judge: true
    threshold: 0.8
  on_success: done
```

Require a nonblank `criteria`, set `judge: true`, and use a numeric `threshold` from `0` through `1`. The validator preserves existing workflow fields when projecting the agent step to the plugin, so unrelated agent options remain intact.

Use the evaluated result to route regeneration and publication. See the repository's evaluated-content fixture for a complete generate, judge, regenerate-on-low-score, and publish workflow.
