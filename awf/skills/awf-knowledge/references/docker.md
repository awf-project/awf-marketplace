# Docker Plugin Reference

Use the external `docker` plugin when a workflow must build, publish, run, inspect, or clean up Docker resources. It also controls Docker Compose projects.

## Requirements and installation

Require a reachable Docker daemon. Compose operations additionally require the Docker CLI with the Compose plugin on `PATH`. The plugin does not start Docker.

Build from an AWF CLI checkout into the project-local plugin directory:

```sh
project_dir=/absolute/path/to/your/awf-project
plugin_dir="$project_dir/.awf/plugins/docker"
mkdir -p "$plugin_dir"
go build -o "$plugin_dir/awf-plugin-docker" ./plugins/docker
cp plugins/docker/plugin.yaml "$plugin_dir/plugin.yaml"
(cd "$project_dir" && awf plugin enable docker)
```

If `AWF_PLUGINS_PATH` is set, install into its `docker` subdirectory instead. A packaged plugin can be installed with `awf plugin install OWNER/REPOSITORY`.

## Configuration

Merge the plugin entry into `<storage>/plugins/plugins.json`; do not replace existing plugin state. With default XDG storage, the path is `${XDG_DATA_HOME:-$HOME/.local/share}/awf/plugins/plugins.json`.

```json
{
  "docker": {
    "enabled": true,
    "config": {
      "docker_host": "unix:///var/run/docker.sock",
      "default_registry": "ghcr.io",
      "timeout": 300,
      "allowed_bind_roots": "[\"/absolute/path/to/shared-data\"]"
    }
  }
}
```

| Key | Behavior |
|---|---|
| `docker_host` | Docker endpoint for Engine and Compose. Supports `unix`, `tcp`, and `npipe`. If omitted, Engine defaults to `unix:///var/run/docker.sock` and Compose uses the Docker CLI endpoint configuration. |
| `default_registry` | Registry prefix for unqualified tags passed to `docker.push`; defaults to Docker Hub. |
| `timeout` | Default `docker.run` timeout in seconds. `default_timeout` is an accepted fallback alias. An operation or custom step can override it. Zero disables the plugin timeout, but AWF cancellation still applies. |
| `allowed_bind_roots` | String containing a JSON array of existing absolute paths. Do not provide an array directly. |

The plugin's startup directory is its root. For operations, set `working_dir` to an existing absolute directory within that root; `working_dir: "{{context.WorkingDir}}"` uses the workflow working directory. The build context, Compose file, and relative bind sources stay within this directory. The custom step receives `config` as-is, so give it a concrete absolute `working_dir`.

Relative bind sources must begin with `./` or `../`. Absolute sources must be inside the workflow root or an `allowed_bind_roots` entry. Container destinations must be absolute and use `SOURCE:DESTINATION[:ro|rw]`. Privileged containers, host networking, and other `network` settings are unsupported.

## Operations

Use these names under `type: operation`:

| Operation | Required inputs | Optional inputs | Response fields |
|---|---|---|---|
| `docker.build` | `context`, `tag` | `dockerfile`, `target`, `build_args`, `working_dir` | `image_id`, `tag`, `size` |
| `docker.push` | tagged `tag` | `registry` | `digest`, canonical `tag` |
| `docker.run` | `image` | `command` or `argv`, `env`, `volumes`, `ports`, `timeout`, `working_dir` | `exit_code`, `stdout`, `stderr` |
| `docker.stop` | `container_id` | stop grace-period `timeout` | `ok` |
| `docker.compose_up` | none | `file` (default `compose.yaml`), `services`, `detach`, `working_dir` | `services` |
| `docker.compose_down` | none | `file`, `volumes`, `working_dir` | `ok` |
| `docker.inspect` | `target` | none | `info` |

Use YAML arrays for `argv`, `volumes`, `ports`, and `services`; use mappings for `env` and `build_args`. `command` is whitespace-delimited and has no shell expansion. Use `argv` when spaces or exact argument boundaries matter. Supply only one of `command` and `argv`. Ports use `HOST:CONTAINER[/tcp|udp]`.

```yaml
name: local-docker-image
version: "1.0"
states:
  initial: build
  build:
    type: operation
    operation: docker.build
    inputs:
      context: .
      dockerfile: Dockerfile
      working_dir: "{{context.WorkingDir}}"
      tag: awf-local-example:latest
    on_success: run
    on_failure: failed
  run:
    type: operation
    operation: docker.run
    inputs:
      image: awf-local-example:latest
      argv: ["/bin/sh", "-c", "printf 'hello from Docker\\n'"]
      working_dir: "{{context.WorkingDir}}"
      timeout: 60
    on_success: done
    on_failure: failed
  done:
    type: terminal
    status: success
  failed:
    type: terminal
    status: failure
```

Run output is bounded independently to 1 MiB for stdout and stderr. Longer output ends with `[output truncated]`; do not depend on data after that marker. The plugin removes a run container after capturing output, including on cancellation or timeout. If Docker reports a wait error, fail the step and clean up the container even when the wait response contains exit code zero.

## Custom `docker.run` step

Use `type: docker.run` for the concise custom step. The legacy `docker.docker_run` alias remains available. Put operation inputs under `config`; workflow inputs provide defaults only for fields absent from `config`. An explicit `command` or `argv` in `config` replaces the inherited form.

```yaml
name: custom-docker-run
version: "1.0"
states:
  initial: run
  run:
    type: docker.run
    config:
      image: awf-local-example:latest
      argv: ["/bin/sh", "-c", "printf 'hello from Docker\\n'"]
      working_dir: /absolute/path/to/project
      timeout: 60
    on_success: done
    on_failure: failed
  done:
    type: terminal
    status: success
  failed:
    type: terminal
    status: failure
```

The step exposes `exit_code`, `stdout`, and `stderr` in its structured result. A non-zero container exit follows `on_failure`.

## Compose

Before `docker compose up`, the plugin resolves and checks the service configuration. It rejects privileged mode, host networking, bind mounts outside allowed roots, and Compose volume driver options. Keep Compose files and environment stable during execution.

```yaml
name: compose-example
version: "1.0"
states:
  initial: up
  up:
    type: operation
    operation: docker.compose_up
    inputs:
      working_dir: "{{context.WorkingDir}}"
      file: compose.yaml
      services: [web, worker]
      detach: true
    on_success: down
  down:
    type: operation
    operation: docker.compose_down
    inputs:
      working_dir: "{{context.WorkingDir}}"
      file: compose.yaml
      volumes: false
    on_success: done
  done:
    type: terminal
    status: success
```

`compose_up` runs `docker compose up`, then inventories with `docker compose ps --all --format json`; stopped services are included. Service names may contain letters, digits, underscores, dots, and hyphens. Attached Compose invocations on Unix stop their services when AWF cancels the step.

## Registry credentials and push routing

Authenticate outside the workflow using Docker's standard `${DOCKER_CONFIG:-$HOME/.docker}/config.json` and credential helpers. Keep credentials out of YAML.

```sh
printf '%s' '<TOKEN>' | docker login ghcr.io \
  --username '<USERNAME>' --password-stdin
```

Push an explicitly qualified tag, or provide `registry` for an unqualified local tag:

```yaml
publish:
  type: operation
  operation: docker.push
  inputs:
    tag: awf-local-example:latest
    registry: ghcr.io/OWNER
  on_success: done
```

The plugin resolves credentials by registry host, including namespaced targets such as `ghcr.io/OWNER/IMAGE:TAG`, and emits Moby-compatible authentication headers. An explicit registry must identify its host with a qualified domain, a port, or `localhost`. Credential helpers configured through `credHelpers` or `credsStore` are supported.

## Live output and compatibility

Use `--output streaming` to display complete Docker build and container output lines while the operation is running. `--output buffered` writes the captured output when the step completes; `--output silent` suppresses terminal display. Captured output, exit status, and downstream template fields remain unchanged by the display mode.

```sh
awf run docker-workflow.yaml --output streaming
awf run docker-workflow.yaml --output buffered
```

Live output applies to `docker.build`, `docker.run`, and `type: docker.run` when both host and plugin support the streaming RPC. Older plugins continue through unary execution and return captured output in the final result.
