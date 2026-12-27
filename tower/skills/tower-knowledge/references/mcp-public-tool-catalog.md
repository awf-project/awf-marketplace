# MCP public-tool catalog

Treat the MCP `tools/list` response and `tower init` guidance as views of one deterministic public
catalog. Use the public name from the catalog for dispatch; do not infer a tool name from a private
manifest declaration.

## Projection rules

Apply these rules in order:

1. Include native Tower tools first.
2. Convert eligible extension declarations to public names. Native controls such as
   `tower_extension_reload` are included before extension declarations. Use
   `tower_<extension>_<tool>` except
   for the shortened names owned by `semantic_context` (`tower_semantic_*`) and `agent_memory`
   (`tower_memory_*`).
3. Skip ineligible tools and the internal `_tower_catch_up_fence` declaration.
4. Keep the first owner of each public name. Native tools therefore beat extension collisions;
   shortened-name owners are prioritized before candidates that would collide with them.
5. Parse each extension schema. If parsing fails, publish an empty object schema `{}` rather than
   dropping the eligible tool.
6. Sort the final list by public tool name.

The same visible collision owner must receive dispatch. Never advertise one candidate and invoke a
different candidate under the same public name.

## Instruction guidance

Initialization builds its offline guidance catalog from native tools and trusted bundled manifests.
Include an extension tool only when its bundled manifest is trusted, the extension is available and
not disabled, and the tool is statically eligible. Do not copy prose or tools from arbitrary
installed manifests into `AGENTS.md` or `CLAUDE.md`.

The offline catalog is a guidance snapshot, not proof that a sidecar is ready. After connecting,
inspect the server's `tools/list` and readiness state before invoking extension tools. A tool can be
visible while its capability is still gated by startup or event catch-up.

`tower_extension_reload` is a native mutating control tool with this request shape:

```json
{"extension":"ast"}
```

It is listed independently of extension-contributed tools. Dispatch only after checking
extension readiness; the response reports activation or a stable rejection/abort reason.
See [extension reload](extension-reload.md).
