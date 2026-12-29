# Testing

## Running Tests

```bash
make test            # All tests
make test-unit       # Unit tests (internal/, pkg/)
make test-integration # Integration tests (tests/integration/)
make test-race       # With race detector
make test-coverage   # With coverage report
```

## Test Structure

### Unit Tests

Located alongside code:

```
internal/domain/workflow/
├── workflow.go
└── workflow_test.go
```

### Integration Tests

Located in `tests/integration/`:

```
tests/
├── integration/
│   ├── cli/                      # CLI integration tests
│   │   ├── cli_test_helpers_test.go  # Shared CLI test helpers
│   │   ├── diagram_coverage_test.go  # Diagram command coverage
│   │   ├── doc_internal_test.go      # Documentation generation
│   │   ├── migration_test.go         # Migration workflows
│   │   ├── plugin_cmd_coverage_test.go  # Plugin enable/disable coverage
│   │   ├── signal_handler_test.go    # Signal handling
│   │   ├── status_coverage_test.go   # Status command coverage
│   │   └── validate_coverage_test.go # Validate command coverage
│   ├── cli_test.go
│   ├── workflow_test.go
│   ├── validation_providers_test.go  # Agent provider behavior validation
│   ├── features/
│   └── execution_order_determinism_test.go  # Deterministic step ordering across runs
├── graph_algorithm_refactoring_test.go  # Cycle detection and execution order
│   ├── cognitive_complexity_refactoring_test.go  # Executor helper refactoring
│   ├── execution_helpers_test.go  # Execution helper workflow validation
│   ├── execution_test.go         # Execution service integration
│   ├── loop_test.go              # Loop execution tests
│   ├── test_restructuring_functional_test.go  # Validates thematic test split
│   ├── testutil_integration_test.go  # testutil package integration
│   ├── testutil_loc_reduction_test.go  # Validates LOC reduction metrics
│   ├── parallel_test.go  # Parallel execution strategies
│   ├── hooks_test.go  # Hook lifecycle and variable injection
│   ├── secret_masking_test.go  # Secret masking in logs/errors
│   ├── input_validation_test.go  # Input validation patterns
│   ├── cli_exitcodes_test.go  # CLI exit code behavior
│   ├── infrastructure_test_split_functional_test.go  # CLI & diagram test split validation
│   ├── memory_leak_test.go  # Goroutine cleanup and signal handler lifecycle
│   ├── memory_management_functional_test.go  # Memory bounds under 10,000+ iterations
│   ├── test_helpers.go           # Shared test utilities including goroutine tracking
│   └── test_helpers_skipinci_test.go  # skipInCI helper tests
└── fixtures/workflows/
    ├── simple.yaml
    ├── parallel.yaml
    ├── hooks-lifecycle.yaml  # Hook execution order
    ├── hooks-failure.yaml  # Hook failure handling
    ├── hooks-variables.yaml  # Hook variable injection
    ├── secrets-masked.yaml  # Secret masking scenarios
    ├── secrets-in-errors.yaml  # Secrets in error messages
    ├── validation-enums.yaml  # Enum validation
    ├── validation-numeric.yaml  # Numeric validation
    ├── validation-patterns.yaml  # Pattern validation
    ├── exit-execution-error.yaml  # Execution error exit codes
    ├── exit-user-error.yaml  # User error exit codes
    ├── exit-workflow-error.yaml  # Workflow error exit codes
    ├── conversation-error.yaml  # Conversation error handling
    └── conversation-parallel.yaml  # Conversation parallel execution
```

### Interface-Layer Testing with facadetest

`facadetest.FakeFacade` in `internal/testutil/facadetest/` provides a scriptable implementation of `WorkflowFacade` for testing CLI, TUI, and HTTP handlers without running real application services.

```go
func TestRunCommand(t *testing.T) {
    fake := facadetest.New()
    fake.ScriptRun([]ports.FacadeEvent{
        &ports.StepStarted{Step: "build"},
        &ports.OutputLine{Step: "build", Line: "compiling..."},
        &ports.StepDone{Step: "build", Status: "success"},
        &ports.Terminal{Status: "success"},
    })
    // inject fake into command under test
    cmd := cli.NewRunCommand(fake)
    // assert output
}
```

Golden files in `tests/fixtures/facade/` enforce cross-interface output parity:
- `cli-stdout.golden` — expected CLI stdout for a canonical run
- `sse-frames.golden` — expected SSE event frames
- `tui-tea-msg.golden` — expected Bubble Tea messages from FacadeBridge
- `acp-session-update.golden` — expected ACP session-update events

Integration tests using the real facade adapter:
- `facade_conformance_test.go` — contract suite that any WorkflowFacade implementation must satisfy
- `facade_e2e_run_test.go` — end-to-end run via facade
- `facade_resume_test.go` — resume flow integration
- `agent_uniformity_test.go` — verifies CLI, TUI, HTTP all produce equivalent event sequences

### Conversation fixtures

Use terminal error states and reference named steps in parallel arrays.
Read output with `{{.states.step.Output}}`. Validate fixtures before running
conversation integration tests. Reuse shared event readers and skip helpers.

### Test selection

Prefer build tags for whole suites. Use runtime guards for environment-specific
constraints. The shared `skipInCI` helper checks both `CI` and `GITHUB_ACTIONS`.

**Build tags in use**:
- `//go:build integration` - Integration tests requiring external resources
- `//go:build !short` - Long-running tests excluded in short mode
- `//go:build external` - Tests requiring external CLI tools

**Makefile targets**:
```bash
make test-integration  # Run all integration tests (tests/integration/)
make test-external     # Run tests requiring external CLI dependencies
make test-unit         # Unit tests only (internal/, pkg/)
```

**Standardized Skip Helpers** (`tests/integration/test_helpers.go`):

| Helper | Purpose | Example Reason |
|--------|---------|----------------|
| `skipOnShortMode(t)` | Skip in `go test -short` | Long-running, resource-intensive |
| `skipInCI(t)` | Skip in CI environments | Requires local resources |
| `skipIfRootUser(t)` | Skip when running as root | Permission tests invalid as root |
| `skipOnPlatform(t, "windows")` | Skip on specific platforms | Platform-specific behavior |

```go
// Usage example
func TestSlowOperation(t *testing.T) {
    skipOnShortMode(t)  // Skip in -short mode
    // Long-running test...
}

func TestPermissionDenied(t *testing.T) {
    skipIfRootUser(t)   // Root bypasses permission checks
    // Permission test...
}
```

**Test validation**: `test_helpers_skip_test.go` (431 lines) validates all skip helpers.

**Audit Script** (`scripts/audit-skips.sh`):

Categorizes test skips into 9 patterns for analysis:

```bash
./scripts/audit-skips.sh
```

| Category | Pattern | Action |
|----------|---------|--------|
| `integration` | "skipping integration test" | Convert to `//go:build integration` |
| `cli_tool` | "CLI not installed" | Convert to `//go:build external` or use helper |
| `short_mode` | "short\|slow\|resource" | Keep or convert to `//go:build !short` |
| `root_user` | "root\|sudo\|permission" | Use `skipIfRootUser` helper |
| `platform` | "platform\|windows\|linux" | Use `skipOnPlatform` helper |
| `fixture` | "fixture\|directory not created" | Review individually |
| `pending` | "pending\|todo\|fixme" | Create tracking issue or complete |
| `stub` | "stub\|negative test" | Create tracking issue or complete |
| `not_implemented` | "not yet implemented" | Link to feature spec or delete |

### Choose regression coverage

- Domain and templates: test accepted and rejected inputs, state transitions and namespace casing.
- Application: use the service harness for dispatch, cancellation, retry, loop limits, rolling windows and output truncation.
- Persistence: round-trip workflow state and exercise invalid records and concurrent access.
- CLI: test flags, output, exit codes and error paths. Use integration fixtures for real command boundaries.
- Diagrams: check generated vertices, edges and labels against workflow execution order.

## Test Infrastructure

AWF provides a centralized `internal/testutil` package for test infrastructure:

```
internal/testutil/
├── builders.go         # Fluent builders for Workflow, Step, State entities
├── builders_registry_test.go  # Builder tests with interface-based registry
├── fixtures.go         # Reusable test fixtures and factory functions
├── mocks.go            # Thread-safe mock implementations (sync.RWMutex)
├── cli_fixtures.go     # CLI-specific test fixtures
└── doc.go              # Package documentation
```

Use testify assertions and inject `ports.AgentRegistry` through the builders.

## ServiceTestHarness

Application-layer tests use `ServiceTestHarness` for fluent test setup:

```
internal/application/
├── testutil_harness.go       # ServiceTestHarness fluent builder (249 lines)
├── testutil_harness_test.go  # Harness unit tests (490 lines)
├── testutil_harness_functional_test.go  # Core functional tests (649 lines)
└── testutil_harness_advanced_functional_test.go  # Advanced tests (388 lines)
```

### Fluent Builder API

```go
import "github.com/awf-project/cli/internal/application"

// Before (10-15 lines per test)
mockRepo := testutil.NewMockRepository()
mockStore := testutil.NewMockStateStore()
mockExecutor := testutil.NewMockExecutor()
mockExecutor.SetResult("echo hello", ports.Result{Output: "hello", ExitCode: 0})
service := application.NewExecutionService(mockRepo, mockStore, mockExecutor)

// After (3-line fluent chain)
service, mocks := application.NewServiceTestHarness().
    WithMockResult("echo hello", "hello", 0).
    Build()
```

### Harness Methods

| Method | Purpose |
|--------|---------|
| `WithWorkflow(wf)` | Configure workflow for test |
| `WithMockResult(cmd, output, exitCode)` | Set mock executor response |
| `WithState(name, state)` | Pre-populate execution state |
| `WithInput(key, value)` | Set input parameter |
| `Build()` | Returns `(service, mocks)` tuple |

### ADR Compliance

- **ADR-001**: Harness lives in `application` package (package-local pattern)
- **ADR-002**: Wraps `testutil` infrastructure (wrapper pattern, not duplication)
- **ADR-003**: `Build()` returns `(service, mocks)` tuple for assertion access

### Test Builders (Fluent API)

```go
import "github.com/awf-project/cli/internal/testutil"

// Build workflow with fluent API (2-3 lines instead of 30+)
wf := testutil.NewWorkflowBuilder("test").
    WithInput("name", "string", "default").
    WithStep("greet", "echo hello").
    Build()
```

### Thread-Safe Mocks

```go
// Thread-safe mock with sync.RWMutex for concurrent tests
mock := testutil.NewThreadSafeMock()
mock.SetResult("cmd", ports.Result{Output: "ok", ExitCode: 0})
```

### Environment Variables with t.Setenv

Use `t.Setenv("AWF_CONFIG", "/tmp/test")` for automatic cleanup.

## Parallel Execution Tests

Integration tests for parallel execution cover all strategies at CLI level (`tests/integration/parallel_test.go`):

| Strategy | Behavior | Test Scenarios |
|----------|----------|----------------|
| `all_succeed` | Fails if ANY branch fails | All pass, one fail, all fail |
| `any_succeed` | Succeeds if ANY branch succeeds | One pass, all pass, all fail |
| `best_effort` | All branches complete regardless | Mixed results, failure isolation |

### max_concurrent Testing

Tests validate concurrency limits with timing assertions:

```go
// Validates max_concurrent=2 with 3 branches serializes execution
// Uses 3x timing margin for CI variability (per ADR-004)
t.Run("max_concurrent limit enforced", func(t *testing.T) {
    // 3 branches with 100ms each, max_concurrent=2
    // Expected: ~200ms (2 rounds), not ~100ms (full parallel)
    // Assertion: duration > 150ms (1.5x single branch)
})
```

### Thread-Safe ExecutionContext

Verify RWMutex protection for concurrent map access:

```go
// internal/domain/workflow/context.go
type ExecutionContext struct {
    mu           sync.RWMutex // protects concurrent map access
    States       map[string]StepState
    // ...
}

// Thread-safe state access
func (c *ExecutionContext) GetAllStepStates() map[string]StepState {
    c.mu.RLock()
    defer c.mu.RUnlock()
    // Returns defensive copy
}
```

Tests use inline YAML fixtures for visibility and testutil builders for 93% setup reduction.

## Hooks and Secret Masking Tests

Integration tests for workflow hooks and secret masking (`tests/integration/`):

### Hook Tests

| Test File | Coverage | Lines |
|-----------|----------|-------|
| `hooks_test.go` | Hook lifecycle, failure handling, variable injection | 514 |

**Hook lifecycle tests**:
- Pre-execution hooks run before step execution
- Post-execution hooks run after step completion
- Error hooks run on step failure
- Hooks receive context variables (workflow name, step name, inputs)

### Secret Masking Tests

| Test File | Coverage | Lines |
|-----------|----------|-------|
| `secret_masking_test.go` | Log masking, error masking, nested secrets | 693 |

**Secret masking implementation** (`internal/infrastructure/logger/masker.go`):
- Masks secrets in log output
- Masks secrets in error messages
- Handles nested secret values
- Preserves masked placeholder format (`***`)

### Input Validation Tests

| Test File | Coverage | Lines |
|-----------|----------|-------|
| `input_validation_test.go` | Enum, numeric, pattern validation | 513 |

**Validation fixtures**:
- `validation-enums.yaml` - Enum type validation
- `validation-numeric.yaml` - Numeric range validation
- `validation-patterns.yaml` - Regex pattern validation

### CLI Exit Code Tests

| Test File | Coverage | Lines |
|-----------|----------|-------|
| `cli_exitcodes_test.go` | Exit code semantics for error types | 648 |

**Exit code fixtures**:
- `exit-execution-error.yaml` - Exit code 1 for execution errors
- `exit-user-error.yaml` - Exit code 2 for user input errors
- `exit-workflow-error.yaml` - Exit code 3 for workflow definition errors

## Architecture Compliance Tests

```
internal/application/
├── execution_service_architecture_test.go  # Layer boundary enforcement (761 lines)
└── execution_service_agentregistry_field_test.go  # Interface type validation
```

**Architecture test coverage**:
- **Import validation**: Verifies application layer has no infrastructure imports
- **Interface compliance**: Validates AgentRegistry field is interface type, not concrete
- **Setter behavior**: Tests SetAgentRegistry accepts any AgentRegistry implementation
- **Polymorphism**: Builder pattern tests with multiple mock registry implementations

**Key assertions**:
```go
// Validates interface type (not concrete)
field := reflect.TypeOf(service).Elem().Field(agentRegistryFieldIndex)
assert.True(t, field.Type.Kind() == reflect.Interface)

// Validates setter accepts interface
service.SetAgentRegistry(mockRegistry)  // any ports.AgentRegistry implementation
```

**DIP enforcement**: Tests prevent regression to concrete type dependency, ensuring application layer remains decoupled from infrastructure.

## CLI and plugin validation

Test valid and invalid arguments, missing files, malformed manifests and
schema violations. Assert diagnostics and exit codes through the CLI as
well as the underlying validators. Expect `Validate()` to return `nil` for
a valid manifest. Exercise URL and email constraints with boundary cases.

## CLI Provider Delegation Tests

CLI agent providers (Claude, Codex, Gemini, Mistral Vibe, OpenCode, pi, GitHub Copilot) share Execute/ExecuteConversation orchestration via `baseCLIProvider`. Tests are split between shared orchestration coverage and per-provider delegation validation.

```
internal/infrastructure/agents/
├── base_cli_provider.go                    # Shared orchestration
├── base_cli_provider_test.go               # 585-line suite: empty prompt, context cancellation, validation, session ID extraction, output guard
├── claude_provider_delegation_test.go      # Claude hooks wire correctly through base
├── codex_provider_delegation_test.go       # Codex hooks wire correctly through base
├── gemini_provider_migration_test.go       # Gemini delegation and session resume post-refactor
├── mistral_vibe_provider_unit_test.go      # Mistral Vibe args, MCP injection, config sanitization, option validation
├── pi_provider_unit_test.go                # pi args, session handling, output failures, usage aggregation, option validation
├── pi_provider_parse_display_events_test.go # pi JSON event parsing and display extraction
└── opencode_provider_delegation_test.go    # OpenCode delegation (nil validateOptions hook)
```

**Test convention**: `*_delegation_test.go` files validate that per-provider `cliProviderHooks` wire correctly through `baseCLIProvider`. They do not test orchestration logic (covered in `base_cli_provider_test.go`).

**base_cli_provider_test.go coverage**:
- Empty prompt guard — `" "` fallback normalized across all providers
- Context cancellation propagation through Execute and ExecuteConversation
- Validation hook — invoked before execution; nil hook skips validation
- Environment hook — `RunWithEnv` injects per-provider environment variables such as isolated `VIBE_HOME`
- Session ID extraction hook — tested with and without hook set
- `TokensEstimated` always `true` for all CLI Execute results

Run delegation tests independently:

```bash
go test ./internal/infrastructure/agents/... -v -run Delegation
```

## Table-Driven Tests

```go
func TestWorkflowValidation(t *testing.T) {
    tests := []struct {
        name    string
        workflow *workflow.Workflow
        wantErr bool
        errMsg  string
    }{
        {
            name: "valid workflow",
            workflow: &workflow.Workflow{...},
            wantErr: false,
        },
        {
            name: "missing initial state",
            workflow: &workflow.Workflow{...},
            wantErr: true,
            errMsg: "initial state not found",
        },
    }

    for _, tt := range tests {
        t.Run(tt.name, func(t *testing.T) {
            err := tt.workflow.Validate()
            if tt.wantErr {
                require.Error(t, err)
                assert.Contains(t, err.Error(), tt.errMsg)
            } else {
                require.NoError(t, err)
            }
        })
    }
}
```

## Mocking

Use interfaces for easy mocking. Prefer the testutil package for thread-safe mocks:

```go
import "github.com/awf-project/cli/internal/testutil"

func TestExecution(t *testing.T) {
    mock := testutil.NewMockExecutor()
    mock.SetResult("echo hello", ports.Result{Output: "hello\n", ExitCode: 0})
    service := application.NewExecutionService(repo, store, mock)
    // ... test
}
```

## Execution Order Determinism Tests

Integration tests verify that step display order in execution summaries is always workflow-defined, not Go map order:

```
tests/integration/features/
└── execution_order_determinism_test.go  # //go:build integration
```

**Coverage**:
- Repeated runs of the same workflow produce identical step ordering
- Branching workflows (conditional transitions) follow the default path
- Parallel step blocks appear in workflow-defined position within the summary

**Unit tests** (`internal/domain/workflow/graph_test.go`):
- `NextDefaultStep`: nil step, unconditional-transition precedence over `on_success`, `on_success` fallback, conditional-only steps (no default)
- `ExecutionOrder`: linear chains, cycle prevention, terminal stops, parallel steps, value-copy safety

**CLI display tests** (`internal/interfaces/cli/run_internal_test.go`):
- `showExecutionDetails`, `showStepOutputs`, `showEmptyStepFeedback`, `buildStepInfos` all accept `*workflow.Workflow` and use `ExecutionOrder()` — tests include ordering assertions

## Domain Algorithm Tests

Graph algorithms in `internal/domain/workflow/graph.go` use extracted helpers for testability:

```go
func TestVisitState_Enum(t *testing.T) {
    assert.Equal(t, VisitState(0), Unvisited)
    assert.Equal(t, VisitState(1), Visiting)
    assert.Equal(t, VisitState(2), Visited)
}

func TestProcessTransition_CycleDetection(t *testing.T) {
    visited := map[string]VisitState{"a": Visiting}
    err := ProcessTransition("a", visited, ...)
    require.Error(t, err)
    assert.Contains(t, err.Error(), "cycle detected")
}

func TestEnqueueIfNotVisited(t *testing.T) {
    queue := []string{}
    visited := map[string]bool{}

    EnqueueIfNotVisited("a", &queue, visited)
    assert.Equal(t, []string{"a"}, queue)
    assert.True(t, visited["a"])

    // Already visited - no duplicate
    EnqueueIfNotVisited("a", &queue, visited)
    assert.Len(t, queue, 1)
}
```

## CLI Helper Tests

UI helpers in `internal/interfaces/cli/` and `internal/interfaces/cli/ui/` use table-driven tests:

- `list_helpers_test.go` - `buildPromptInfo`, `shouldProcessEntry`
- `ui/field_formatters_test.go` - `FormatIntFieldIfPositive`
- `ui/row_builders_test.go` - `BuildValidationRow`

## Application Helper Tests

Executor helpers in `internal/application/` use table-driven tests:

- `interactive_executor_handlers_test.go` - Step success/failure handling
- `parallel_executor_coordination_test.go` - Branch coordination, strategy validation
- `template_service_helpers_test.go` - Template expansion, parameter substitution
- `conversation_manager_helpers_test.go` - Turn management, stop conditions

## Loop Pattern Helper Tests

Loop pattern detection helpers in `internal/application/` use table-driven tests:

```go
// internal/application/loop_pattern_helpers_test.go
func TestDetectLoopPattern(t *testing.T) {
    tests := []struct {
        name     string
        state    State
        expected LoopPattern
    }{
        {
            name:     "for_each loop",
            state:    State{Type: "for_each", Items: []string{"a", "b"}},
            expected: LoopPattern{Type: ForEach, Items: []string{"a", "b"}},
        },
        {
            name:     "while loop",
            state:    State{Type: "while", Condition: "inputs.count > 0"},
            expected: LoopPattern{Type: While, Condition: "inputs.count > 0"},
        },
        {
            name:     "non-loop state",
            state:    State{Type: "step"},
            expected: LoopPattern{Type: NoLoop},
        },
    }
    for _, tt := range tests {
        t.Run(tt.name, func(t *testing.T) {
            svc := NewExecutionService(mockRepo, mockStore, mockExecutor)
            assert.Equal(t, tt.expected, svc.detectLoopPattern(tt.state))
        })
    }
}

func TestShouldTerminateLoop(t *testing.T) {
    tests := []struct {
        name      string
        pattern   LoopPattern
        iteration int
        expected  bool
    }{
        {
            name:      "for_each completes all items",
            pattern:   LoopPattern{Type: ForEach, Items: []string{"a", "b"}},
            iteration: 2,
            expected:  true,
        },
        {
            name:      "while condition becomes false",
            pattern:   LoopPattern{Type: While, ConditionResult: false},
            iteration: 1,
            expected:  true,
        },
    }
    for _, tt := range tests {
        t.Run(tt.name, func(t *testing.T) {
            svc := NewExecutionService(mockRepo, mockStore, mockExecutor)
            assert.Equal(t, tt.expected, svc.shouldTerminateLoop(tt.pattern, tt.iteration))
        })
    }
}
```

## Expression Context Normalization Tests

Expression evaluator tests in `pkg/expression/` validate PascalCase normalization:

```go
// pkg/expression/evaluator_test.go
func TestContextNormalization(t *testing.T) {
    tests := []struct {
        name     string
        ctx      map[string]interface{}
        expected map[string]interface{}
    }{
        {
            name: "lowercase context normalized",
            ctx:  map[string]interface{}{"context": map[string]interface{}{"retryCount": 3}},
            expected: map[string]interface{}{"Context": map[string]interface{}{"RetryCount": 3}},
        },
        {
            name: "mixed case error normalized",
            ctx:  map[string]interface{}{"error": map[string]interface{}{"message": "timeout"}},
            expected: map[string]interface{}{"Error": map[string]interface{}{"Message": "timeout"}},
        },
        {
            name:     "PascalCase preserved",
            ctx:      map[string]interface{}{"Context": map[string]interface{}{"WorkflowID": "abc"}},
            expected: map[string]interface{}{"Context": map[string]interface{}{"WorkflowID": "abc"}},
        },
    }
    for _, tt := range tests {
        t.Run(tt.name, func(t *testing.T) {
            eval := NewEvaluator()
            normalized := eval.normalizeContext(tt.ctx)
            assert.Equal(t, tt.expected, normalized)
        })
    }
}
```

Integration tests in `tests/integration/expression_context_test.go` validate end-to-end normalization with workflow fixtures.

## Coverage Goals

| Layer | Target | Notes |
|-------|--------|-------|
| Domain | >90% | |
| Application | >80% | |
| Infrastructure | >70% | |
| CLI | >80% | Check CLI coverage |

## Assertions (testify)

AWF uses [testify](https://github.com/stretchr/testify) for assertions:
- `require.*` - Stops test on failure (use for preconditions)
- `assert.*` - Continues on failure (use for verifications)

## Test Naming

```go
// Unit: Test<Function>_<Scenario>
func TestValidate_MissingInitialState(t *testing.T)

// Integration: Test<Component>_<Action>_Integration
func TestCLI_Run_FailingCommand_Integration(t *testing.T)

// Benchmark: Benchmark<Function>
func BenchmarkInterpolate(b *testing.B)
```

## CI Integration

```yaml
# .github/workflows/ci.yaml
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-go@v5
        with:
          go-version: '1.21'
      - run: make test
      - run: make test-race
```
