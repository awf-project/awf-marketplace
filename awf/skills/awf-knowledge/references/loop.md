# Loop Reference

Loop control flow in AWF workflows: while loops, for-each loops, and transitions within loop bodies.

## Table of Contents

- [Overview](#overview)
- [While Loops](#while-loops)
- [For-Each Loops](#for-each-loops)
- [Operations in Loop Bodies](#operations-in-loop-bodies)
- [Transitions Within Loop Bodies](#transitions-within-loop-bodies)
- [Handled Failure Transitions](#handled-failure-transitions)
- [Loop Context Variables](#loop-context-variables)
- [Nested Loops](#nested-loops)
- [Memory Management](#memory-management)
- [Error Handling](#error-handling)
- [Examples](#examples)

## Overview

AWF supports two loop types:

| Type | Description |
|------|-------------|
| `while` | Repeat until condition becomes false |
| `for_each` | Iterate over a list of items |

Loops support transitions within body steps:
- **Intra-body transitions** - Skip steps within current iteration
- **Early exit** - Break out of loop before completion
- **Handled failures** - Route failed steps to another step in the same body

For workflow graph analysis, loop body steps are ordinary reachable states. The graph expands a loop as the loop state followed by its body steps, then follows `on_complete`. Set `on_complete` when the loop has a post-loop target; it takes precedence over `on_success` for the loop's default continuation. `on_success` remains the fallback when `on_complete` is absent.

```yaml
states:
  initial: process_files

  process_files:
    type: for_each
    items: '["a.txt", "b.txt"]'
    body:
      - validate_file
      - process_file
    on_complete: summarize

  validate_file:
    type: step
    command: test -f "{{.loop.Item}}"

  process_file:
    type: step
    command: ./process.sh "{{.loop.Item}}"

  summarize:
    type: terminal
    status: success
```

This workflow's graph includes `process_files -> validate_file`, `process_files -> process_file`, and `process_files -> summarize`. Validation therefore treats both body states and `summarize` as reachable, and execution order lists the body immediately after `process_files` before the post-loop target.

## While Loops

Repeat execution until `break_when` is true or `max_iterations` reached.

### Syntax

```yaml
my_loop:
  type: while
  while: 'true'
  break_when: 'states.check.Output contains "DONE"'
  max_iterations: 10
  body:
    - step1
    - step2
  on_complete: next_state
  on_failure: error_handler
```

### Options

| Field | Type | Required | Default | Description |
|-------|------|----------|---------|-------------|
| `while` | string | No | `true` | Loop condition |
| `break_when` | string | Yes | - | Exit condition |
| `max_iterations` | int | No | unlimited | Maximum iterations |
| `body` | array | Yes | - | Step names to execute |
| `on_complete` | string | No | - | Next state after loop |
| `on_failure` | string | No | - | Next state on failure |

`on_complete` is the preferred default continuation for graph traversal and runtime control flow. Use `on_success` only as a fallback for workflows that omit `on_complete`.

### Execution Flow

1. Evaluate `while` - if false, skip loop
2. Each iteration:
   - Execute body steps in order
   - Evaluate transitions after each step
   - Check `break_when` after body completes
   - Exit if true or `max_iterations` reached
3. Transition to `on_complete`

The loop state is followed by each declared body state in graph execution order. After the body, continue to `on_complete`; if it is omitted, use `on_success` when present.

### Example: Retry Until Success

```yaml
retry_deploy:
  type: while
  while: 'true'
  break_when: 'states.check.Output contains "SUCCESS"'
  max_iterations: 5
  body:
    - deploy_app
    - check
  on_complete: notify

deploy_app:
  type: step
  command: ./deploy.sh
  on_success: retry_deploy

check:
  type: step
  command: curl -f https://app.example.com/health
  on_success: retry_deploy
```

## For-Each Loops

Iterate over a list, executing body once per item.

### Syntax

```yaml
process_files:
  type: for_each
  items: ["file1.txt", "file2.txt"]
  body:
    - validate
    - process
  on_complete: summarize
  on_failure: cleanup
```

### Options

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `items` | array | Yes | List to iterate |
| `body` | array | Yes | Steps per item |
| `on_complete` | string | No | Next state after all items |
| `on_failure` | string | No | Next state on failure |

### Item Access

Access current item with `{{.loop.Item}}`:

```yaml
process:
  type: step
  command: |
    echo "Processing {{.loop.Item}}"
    cat "{{.loop.Item}}" | process.sh
  on_success: process_files
```

### Example: Deploy to Environments

```yaml
deploy_all:
  type: for_each
  items: ["dev", "staging", "prod"]
  body:
    - validate_env
    - deploy_to_env
  on_complete: done

deploy_to_env:
  type: step
  command: ./deploy.sh --env={{.loop.Item}}
  on_success: deploy_all
```

## Operations in Loop Bodies

Loop body states use the same step dispatcher as top-level states. Declare an `operation` state in the workflow and reference it from either a `for_each` or `while` body. Loop context variables are available in operation inputs; `for_each` inputs can use `{{.loop.Item}}` for the current item.

```yaml
name: label-issues
version: "1.0.0"

inputs:
  - name: repository
    type: string
    required: true

states:
  initial: each_issue

  each_issue:
    type: for_each
    items: [101, 102]
    body:
      - add_label
    on_complete: done

  add_label:
    type: operation
    operation: github.add_labels
    inputs:
      repo: "{{.inputs.repository}}"
      number: "{{.loop.Item}}"
      labels: ["triaged"]

  done:
    type: terminal
    status: success
```

Operations also execute in a `while` body:

```yaml
name: mark-issue
version: "1.0.0"

inputs:
  - name: issue_number
    type: integer
    required: true

states:
  initial: mark_loop

  mark_loop:
    type: while
    break_when: 'states.add_label.ExitCode == 0'
    max_iterations: 1
    body:
      - add_label
    on_complete: done

  add_label:
    type: operation
    operation: github.add_labels
    inputs:
      number: "{{.inputs.issue_number}}"
      labels: ["triaged"]

  done:
    type: terminal
    status: success
```

Use the normal [Operation State](workflow-syntax.md#operation-state) contract for operation names, inputs, outputs, and failure routing. Plugin availability and operation validation still apply before execution.

## Transitions Within Loop Bodies

Body steps can define transitions to control execution flow.

### Transition Actions

| Action | Condition | Result |
|--------|-----------|--------|
| Intra-body jump | Target in body array | Skip to that step |
| Early exit | Successful step targets outside body | Break loop, goto target |
| Sequential | No match | Continue to next step |
| Invalid target | Target not found | Warning, continue |

### Target Resolution

1. Check if target exists in `body` array - jump forward or backward within iteration
2. Check if target exists in workflow states - exit loop when the source step succeeded
3. Target not found - log warning, continue sequentially

### Intra-Body Transitions (Skip Steps)

Jump to later steps, skipping intermediate ones. An explicit transition from a failed body step is also handled when its target is another step in the same loop body, even if `continue_on_error: false`. The source step retains its failed status and exit code while execution follows the configured target.

### Handled Failure Transitions

Use an explicit transition when a failed operation should route to a recovery or classification step within the loop. This handles exit code `1` without enabling `continue_on_error`:

```yaml
name: handled-loop-failure
version: "1.0.0"

states:
  initial: my_loop

  my_loop:
    type: for_each
    items: '["task"]'
    max_iterations: 1
    body: [assess, mark_blocked]
    on_complete: done

  assess:
    type: step
    continue_on_error: false
    command: 'echo "BLOCKED"; exit 1'
    transitions:
      - when: 'states.assess.ExitCode == 1'
        goto: mark_blocked

  mark_blocked:
    type: step
    command: echo "recorded block"
    on_success: my_loop

  done:
    type: terminal
    status: success
```

`assess` remains recorded as failed with its original exit code, but the matching `mark_blocked` transition is handled because `mark_blocked` belongs to the loop body. This applies to both `while` and `for_each` loops. If recovery succeeds, the loop and workflow can complete successfully.

A failed step targeting a state outside the loop body remains a fatal external escape when `continue_on_error` is `false`. Unmatched failures and cancellation retain their normal failure behavior. Backward intra-body transitions are bounded per iteration; use `max_iterations`. Loop failure diagnostics include the failed step's output when present, which helps diagnose a transition cycle.

```yaml
test_loop:
  type: while
  while: 'true'
  break_when: 'states.run_tests.Output contains "PASSED"'
  max_iterations: 3
  body:
    - run_tests
    - check_results
    - fix_code      # Skipped when tests pass
    - run_tests
  on_complete: deploy

check_results:
  type: step
  command: |
    if grep -q "PASSED" test-output.txt; then
      echo "PASSED"
    else
      echo "FAILED"
    fi
  transitions:
    - when: 'states.check_results.Output contains "PASSED"'
      goto: run_tests  # Skip fix_code
    - goto: fix_code

fix_code:
  type: step
  command: ./auto-fix.sh
  on_success: test_loop

run_tests:
  type: step
  command: make test > test-output.txt
  on_success: test_loop
```

### Early Exit from Loops

Target outside body causes immediate loop exit:

```yaml
green_loop:
  type: while
  while: 'true'
  break_when: 'states.verify.Output contains "COMPLETE"'
  max_iterations: 10
  body:
    - implement
    - test
    - verify
  on_complete: done

test:
  type: step
  command: ./run-tests.sh
  transitions:
    - when: 'states.test.ExitCode == 0'
      goto: cleanup  # Exit loop - target outside body
    - goto: implement

cleanup:
  type: step
  command: ./cleanup.sh
  on_success: done
```

### Sequential Execution Fallback

No match or invalid target - continue sequentially:

```yaml
# Invalid target logs warning but continues
buggy_step:
  type: step
  command: echo "Processing"
  transitions:
    - when: 'states.buggy_step.Output contains "ERROR"'
      goto: nonexistent_step  # Warning logged, continues
```

## Loop Context Variables

| Variable | Type | Availability | Description |
|----------|------|--------------|-------------|
| `{{.loop.Index}}` | int | All loops | 0-based iteration index |
| `{{.loop.Index1}}` | int | All loops | 1-based iteration index |
| `{{.loop.Item}}` | any | for_each | Current item value |
| `{{.loop.First}}` | bool | All loops | True on first iteration |
| `{{.loop.Last}}` | bool | All loops | True on last iteration |
| `{{.loop.Length}}` | int | for_each | Total item count |
| `{{.loop.Parent.*}}` | any | Nested | Parent loop context (recursive chain) |

### Exponential Backoff Example

```yaml
retry_with_backoff:
  type: while
  while: 'true'
  break_when: 'states.check.Output contains "SUCCESS"'
  max_iterations: 5
  body:
    - wait_backoff
    - attempt
    - check

wait_backoff:
  type: step
  command: |
    # Exponential backoff: 2^Index seconds
    sleep $((2 ** {{.loop.Index}}))
  on_success: retry_with_backoff
```

## Nested Loops

Loops can nest. Inner loop context isolated from outer.

### Parent Context Access

| Variable | Description |
|----------|-------------|
| `{{.loop.Parent.Index}}` | Parent iteration index |
| `{{.loop.Parent.Item}}` | Parent current item |
| `{{.loop.Parent.Parent.*}}` | Grandparent loop (recursive chain) |

### Example: Test Matrix

```yaml
env_loop:
  type: for_each
  items: ["dev", "staging", "prod"]
  body:
    - setup_env
    - browser_loop
    - teardown_env
  on_complete: done

browser_loop:
  type: for_each
  items: ["chrome", "firefox", "safari"]
  body:
    - run_browser_tests
  on_complete: env_loop

run_browser_tests:
  type: step
  command: |
    echo "Testing {{.loop.Parent.Item}} with {{.loop.Item}}"
    ./test.sh --env={{.loop.Parent.Item}} --browser={{.loop.Item}}
  transitions:
    - when: 'states.run_browser_tests.ExitCode != 0'
      goto: test_failed
  on_success: browser_loop

test_failed:
  type: terminal
  status: failure
```

Inner loop transitions only affect inner loop - cannot jump to parent body steps.

## Memory Management

### Rolling Window (v0.5.29)

Long-running loops can accumulate significant memory from iteration results. Configure a rolling window to keep only recent results:

```yaml
process_large_dataset:
  type: for_each
  items: "{{.inputs.records}}"  # Could be 10,000+ items
  memory:
    max_results: 100  # Keep only last 100 iteration results
  body:
    - process_record
  on_complete: summarize
```

### Memory Options

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `memory.max_results` | int | unlimited | Rolling window size for iteration results |

### How It Works

1. **Normal operation**: Each iteration's result is stored in memory for later reference
2. **With `max_results`**: Only the most recent N results are retained
3. **Pruning**: When iteration N+1 completes, iteration 1's result is automatically pruned
4. **Access pattern**: Accessing pruned results returns empty values

### When to Use

| Scenario | Recommendation |
|----------|----------------|
| < 100 iterations | No configuration needed |
| 100-1,000 iterations | Consider `max_results: 50-100` if not accessing old results |
| 1,000+ iterations | Strongly recommend `max_results` to prevent memory growth |
| Infinite loops | Always set `max_results` |

### Example: High-Volume Processing

```yaml
name: process-events
version: "1.0.0"

inputs:
  - name: event_count
    type: integer
    default: 10000

states:
  initial: generate_events

  generate_events:
    type: step
    command: seq 1 {{.inputs.event_count}}
    on_success: process_loop

  process_loop:
    type: for_each
    items: "{{.states.generate_events.Output | splitLines}}"
    memory:
      max_results: 10  # Only need recent results for progress tracking
    body:
      - process_event
      - log_progress
    on_complete: done

  process_event:
    type: step
    command: ./process.sh --event={{.loop.Item}}
    on_success: process_loop

  log_progress:
    type: step
    command: |
      echo "Processed {{.loop.Index1}}/{{.loop.Length}}"
    on_success: process_loop

  done:
    type: terminal
    status: success
```

### Memory Monitoring

AWF automatically monitors heap allocation during loop execution. In verbose mode (`--verbose`), warnings appear when memory thresholds are exceeded. No configuration required.

## Error Handling

### On-Failure Transitions

```yaml
resilient_loop:
  type: while
  while: 'true'
  break_when: 'states.process.Output contains "DONE"'
  max_iterations: 10
  body:
    - fetch_data
    - process
  on_complete: done
  on_failure: cleanup

fetch_data:
  type: step
  command: curl -f https://api.example.com/data
  on_success: resilient_loop
  on_failure: resilient_loop  # Retry same iteration
```

### Retry Pattern

`on_failure` pointing to loop state retries the iteration:

```yaml
flaky_operation:
  type: step
  command: ./flaky-script.sh
  retry:
    max_attempts: 3
    backoff: exponential
  on_success: my_loop
  on_failure: my_loop  # Retry entire iteration
```

## Examples

### TDD Loop with Skip Steps

Skip implementation when tests pass:

```yaml
name: tdd-workflow
version: "1.0.0"

states:
  initial: green_loop

  green_loop:
    type: while
    while: 'true'
    break_when: 'states.check.Output contains "PASSED"'
    max_iterations: 10
    body:
      - run_tests
      - check
      - prepare_prompt
      - implement
      - run_fmt
    on_complete: done

  run_tests:
    type: step
    command: make test > test-output.txt
    on_success: green_loop

  check:
    type: step
    command: |
      if grep -q "PASS" test-output.txt; then
        echo "PASSED"
      else
        echo "FAILED"
      fi
    transitions:
      - when: 'states.check.Output contains "PASSED"'
        goto: run_fmt  # Skip prepare_prompt and implement
      - goto: prepare_prompt

  prepare_prompt:
    type: step
    command: ./prepare-prompt.sh
    on_success: green_loop

  implement:
    type: agent
    provider: claude
    prompt: "Implement failing test..."
    on_success: green_loop

  run_fmt:
    type: step
    command: make fmt
    on_success: green_loop

  done:
    type: terminal
    status: success
```

### Early Exit on Critical Error

```yaml
name: validate-services
version: "1.0.0"

states:
  initial: validate_loop

  validate_loop:
    type: for_each
    items: ["auth", "api", "database", "cache"]
    body:
      - check_service
      - validate_config
    on_complete: all_healthy
    on_failure: cleanup

  check_service:
    type: step
    command: systemctl is-active "{{.loop.Item}}"
    transitions:
      - when: 'states.check_service.ExitCode != 0'
        goto: critical_error  # Exit loop immediately
    on_success: validate_loop

  validate_config:
    type: step
    command: validate-config --service={{.loop.Item}}
    on_success: validate_loop

  critical_error:
    type: terminal
    status: failure
    message: "Critical service validation failed"

  all_healthy:
    type: terminal
    status: success
```

## See Also

- [Workflow Syntax](workflow-syntax.md) - State types overview
- [Interpolation](interpolation.md) - Loop variable syntax
- [Validation](validation.md) - Loop validation rules
