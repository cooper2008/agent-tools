# agent-tools

**Tool adapters and language-specific tool packs for the shadow-gentcore framework.**

Agents in shadow-gentcore don't execute code directly — they emit **tool calls** that get routed through adapters registered in this repo. This package provides:

1. Three adapter classes (CLI, MCP, HTTP) that cover every integration pattern.
2. Declarative YAML **tool packs** for each language + infrastructure stack.
3. A `ToolResolver` that maps `toolpack://` and `tool://` URIs to concrete runnables.

Depends only on `agent-contracts` — has no knowledge of the SDK or any domain.

---

## Why tool packs?

Every agent declares the tools it can call:

```yaml
# my-backend/agents/FastAPICodeGenAgent/v1/agent_manifest.yaml
tools:
  - file_read
  - file_write
  - pytest_asyncio           # from toolpack://core/python_build
  - ruff_check               # from toolpack://core/python_build
  - alembic_migrate          # from toolpack://core/fastapi
```

Instead of each domain re-defining what `pytest_asyncio` means, we publish the mapping once in a YAML pack:

```yaml
# packs/core/python_build.yaml
id: toolpack://core/python_build
tools:
  - name: pytest_asyncio
    adapter: cli
    command: "pytest {path} -v --asyncio-mode=auto"
  - name: ruff_check
    adapter: cli
    command: "ruff check {path}"
```

`shadow-gentcore`'s `ManifestLoader.boot_engine` reads the agent manifest, resolves every declared tool through `ToolResolver`, and wires the right adapter into the `ToolExecutor`.

---

## Installation

```bash
pip install agent-tools
```

Editable (in the framework monorepo layout):

```bash
pip install -e ../agent-tools
```

---

## Package layout

```
src/agent_tools/
├── adapters/
│   ├── cli_adapter.py           # CLIToolAdapter — runs shell commands
│   ├── mcp_adapter.py           # MCPToolAdapter — talks to MCP servers
│   └── http_api_adapter.py      # HTTPAPIToolAdapter — httpx-based HTTP calls
├── packs/                       # All tool pack YAMLs live here
│   ├── core/                    #   Shared packs (fastapi, python_build, github_pr, …)
│   ├── cloud/                   #   AWS, GCP, Kubernetes
│   ├── services/                #   Jira, Slack, Confluence, Datadog
│   ├── frontend/                #   React, TypeScript
│   ├── observability/           #   Grafana, Prometheus, Sentry
│   └── pm/                      #   Product / project management
├── resolver.py                  # ToolResolver — maps toolpack://... to concrete packs
└── __init__.py
```

---

## The three adapter classes

Every tool ultimately delegates to one of these three adapters:

### `CLIToolAdapter`

Shell-based tools. Safe string interpolation, timeout handling, stdout/stderr capture.

```yaml
- name: pytest_asyncio
  adapter: cli
  command: "pytest {path} -v --asyncio-mode=auto"
```

### `MCPToolAdapter`

For MCP servers (e.g. Anthropic's `context7`, `Puppeteer`, `@modelcontextprotocol/*`). Auto-connects, calls tools by name, returns structured output.

```yaml
- name: search_docs
  adapter: mcp
  server: context7
  tool: query-docs
```

### `HTTPAPIToolAdapter`

Declarative HTTP calls via `httpx`. No shell, no injection risk.

```yaml
- name: jira_create_issue
  adapter: http_api
  method: POST
  url: "${JIRA_BASE_URL}/rest/api/3/issue"
  headers: {Authorization: "Bearer ${JIRA_TOKEN}"}
  body_from_args: true
```

---

## Built-in tool packs

**Core (always available):**
- `core/python_build.yaml` — pytest, ruff, mypy, pip
- `core/python_advanced.yaml` — poetry, tox, coverage
- `core/fastapi.yaml` — alembic, uvicorn, pydantic CLI
- `core/fastapi_advanced.yaml` — pytest fixtures, httpx testing
- `core/build_core.yaml` — git, make, docker
- `core/go_build.yaml` — go test, golangci-lint
- `core/java_build.yaml` — maven, gradle, checkstyle
- `core/browser.yaml` — Playwright browser automation
- `core/github_pr.yaml` — gh CLI (PRs, issues, releases)
- `core/react.yaml` + `core/typescript_advanced.yaml` — npm, eslint, tsc, jest
- `core/websearch.yaml` — generic web search

**Cloud + services:**
- `cloud/aws.yaml`, `cloud/gcp.yaml`, `cloud/kubernetes.yaml`
- `services/jira.yaml`, `services/slack.yaml`, `services/confluence.yaml`
- `observability/grafana.yaml`, `observability/prometheus.yaml`, `observability/sentry.yaml`

Run `./ai workspace` from shadow-gentcore to see what's registered in your setup.

---

## Writing a new tool pack

1. Pick a namespace. Packs live under `src/agent_tools/packs/<namespace>/<pack>.yaml`.

2. Define the pack manifest (validates against `agent_contracts.manifests.ToolPackManifest`):

```yaml
# packs/core/my_stack.yaml
id: toolpack://core/my_stack
version: "1.0.0"
description: "My custom stack — linter + deployer"
tools:
  - name: my_linter
    adapter: cli
    command: "my-lint {path}"
    description: "Run my custom linter"
    provides: [lint, style_check]           # B3 capability tagging

  - name: my_deployer
    adapter: http_api
    method: POST
    url: "https://deploy.example.com/v1/deploy"
    headers: {Authorization: "Bearer ${DEPLOY_TOKEN}"}
    provides: [deploy]
```

3. Reference it from an agent manifest:

```yaml
tools:
  - name: my_linter
    pack: "toolpack://core/my_stack"
```

4. `PackIndex` (Phase 2e G-TDI) auto-discovers packs on boot — no registration step needed.

---

## Security model

- **Tool allowlist per agent** — agents can only call tools declared in their manifest's `tools:` list.
- **`RuleEngine` check on every call** — six-layer permission merge enforced at the SDK layer (see shadow-gentcore).
- **No arbitrary shell** — `shell_exec` is a declared tool with its own gate; agents can't bypass via hidden CLI calls.
- **Targeted-files retry (G6)** — on retry, Builder only allowed to rewrite files the gate flagged. Prevents scope creep during self-healing.

---

## Testing

```bash
.venv/bin/pytest tests/ -q
```

---

## Related docs

- **How agents declare tools:** [`agent-contracts/README.md`](../agent-contracts/README.md)
- **How the runtime loads + routes tools:** [`shadow-gentcore/docs/SYSTEM_GUIDE.md`](../shadow-gentcore/docs/SYSTEM_GUIDE.md)
- **Full user journey:** [`shadow-gentcore/docs/USER_GUIDE_END_TO_END.md`](../shadow-gentcore/docs/USER_GUIDE_END_TO_END.md)
