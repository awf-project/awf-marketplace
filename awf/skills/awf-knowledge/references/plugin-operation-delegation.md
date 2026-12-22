# Plugin Operation Delegation

Operation delegation lets one live plugin call an operation owned by another plugin through the AWF host. The host owns authorization, routing, lifecycle, scope, cycle detection, cancellation, and error translation. Delegation is for plugin-to-plugin calls; workflows still invoke operations with normal `runtime-id.operation` names.

## Enable delegation

Add the `delegation` capability and list every permitted target as an exact qualified operation. The qualified name is `<plugin-runtime-id>.<operation>`. Operation names may contain dots; wildcard rules are not supported.

```yaml
name: awf-plugin-adapter
version: 1.0.0
awf_version: ">=0.4.0"
capabilities:
  - operations
  - delegation
delegation:
  allow:
    - provider.lookup
    - provider.records.list
```

Validate manifests before starting the plugin. An `allow` block without the `delegation` capability is invalid, and malformed qualified names are rejected. An omitted or empty allow-list denies every delegation.

The target plugin must be installed, enabled, live, and expose the requested operation. The target does not need the `delegation` capability to receive a call. A target that delegates onward must declare its own capability and allow-list.

## Call a delegated operation

Implement `SetHostClient` and retain the client. Pass the operation context unchanged so the SDK can use the host-issued scope and cancellation.

```go
import (
    "context"
    "fmt"

    "github.com/awf-project/cli/pkg/plugin/sdk"
)

type AdapterPlugin struct {
    sdk.BasePlugin
    host *sdk.HostClient
}

func (p *AdapterPlugin) SetHostClient(client *sdk.HostClient) {
    p.host = client
}

func (p *AdapterPlugin) HandleOperation(ctx context.Context, name string, inputs map[string]any) (*sdk.OperationResult, error) {
    if name != "adapt" {
        return nil, fmt.Errorf("unknown operation: %s", name)
    }
    if p.host == nil {
        return nil, fmt.Errorf("host client unavailable")
    }

    result, err := p.host.DelegateOperation(ctx, "provider.lookup", map[string]any{
        "key": inputs["key"],
    })
    if err != nil {
        return nil, err
    }
    return sdk.NewSuccessResult(result.Output, result.Data), nil
}
```

`DelegateOperation` accepts a qualified operation and JSON-serializable input values, then returns an `OperationResult`. The host injects the delegation scope into the operation context; the plugin must treat that scope as opaque. A missing host client is a target-unavailable failure, so preserve normal initialization and legacy compatibility behavior.

## Authorization and safety rules

- Require the caller's `delegation` capability and an exact `delegation.allow` match. Authorization is deny-by-default.
- Route only to an available live plugin operation. Disabled, missing, or undiscovered targets fail before execution.
- Propagate the caller's context. Cancellation and deadlines stop the delegated call and the target operation.
- Reject a delegation chain that would visit the same plugin twice. This prevents recursive plugin cycles while allowing a chain of distinct plugins.
- Keep scope IDs opaque and do not store them as configuration, expose them in output, or use them to authorize calls outside the current request.
- Return the delegated result through the host. Do not open a direct plugin-to-plugin gRPC connection or bypass the host policy.

Each concurrent root operation receives isolated delegation state. Cleanup occurs when the root operation ends, including failure and cancellation.

## Stable errors

The SDK maps host and transport failures to `sdk.DelegationError` with a stable `Code`. Messages are safe for callers and must not expose plugin paths, transport details, manifest contents, inputs, or secrets.

| Code | Meaning |
|------|---------|
| `EXECUTION.PLUGIN.DELEGATION_INVALID_REQUEST` | Qualified operation or encoded request is invalid |
| `EXECUTION.PLUGIN.DELEGATION_SCOPE_INVALID` | The host-issued scope is missing or invalid |
| `EXECUTION.PLUGIN.DELEGATION_TARGET_MISSING` | The target plugin is not present |
| `EXECUTION.PLUGIN.DISABLED` | The target plugin is disabled |
| `EXECUTION.PLUGIN.DELEGATION_OPERATION_UNKNOWN` | The target does not expose the operation |
| `EXECUTION.PLUGIN.DELEGATION_DENIED` | Capability or exact allow-list authorization failed |
| `EXECUTION.PLUGIN.DELEGATION_CYCLE` | The target would repeat a plugin in the chain |
| `EXECUTION.PLUGIN.DELEGATION_CANCELED` | The caller canceled the delegated call |
| `EXECUTION.PLUGIN.DELEGATION_DEADLINE_EXCEEDED` | The delegated call exceeded its deadline |
| `EXECUTION.PLUGIN.DELEGATION_TARGET_UNAVAILABLE` | The target or host service could not serve the request |

Inspect the typed error instead of matching message text:

```go
var delegationErr *sdk.DelegationError
if errors.As(err, &delegationErr) {
    switch delegationErr.Code {
    case sdk.DelegationErrorCodeDenied:
        // Report a configuration or authorization problem.
    case sdk.DelegationErrorCodeCanceled, sdk.DelegationErrorCodeDeadlineExceeded:
        // Preserve cancellation/deadline behavior.
    }
}
```

## Compatibility and validation

Plugins that do not declare `delegation` or do not implement `SetHostClient` continue to work unchanged. The SDK registers host delegation support when the broker is available; `DelegateOperation` rejects calls without a valid scope rather than guessing authorization.

Test both sides of the contract: an authorized exact match succeeds, missing capability and non-matching entries return `DELEGATION_DENIED`, unavailable operations return stable lookup errors, cycles are rejected, and cancellation reaches the target. Include a legacy plugin in integration coverage.
