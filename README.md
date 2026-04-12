# agent-tools

Shared tool adapters and language-specific tool packs for the multi-domain agent framework.

## Installation

```bash
pip install agent-tools
```

Or for development:

```bash
pip install -e ".[dev]"
```

## Package Structure

```
src/agent_tools/
├── adapters/           — CLIToolAdapter, MCPToolAdapter, HTTPAPIToolAdapter
├── packs/              — Language-specific and shared tool pack YAML definitions
├── resolver.py         — Resolve tool:// and toolpack:// URIs
└── __init__.py
```

## Design Principles

- **Depends only on `agent-contracts`** — no dependency on the SDK (`shadow-gentcore`)
- **Three adapter classes** — CLI, MCP, and HTTP/API cover all integration patterns
- **Language-agnostic** — tool packs define language-specific toolchains (Python, Java, Go, etc.)
- **Declarative** — tool packs are YAML manifests, not code

## Usage

```python
from agent_tools.adapters.cli_adapter import CLIToolAdapter
from agent_tools.adapters.mcp_adapter import MCPToolAdapter
from agent_tools.adapters.http_api_adapter import HTTPAPIToolAdapter
from agent_tools.resolver import ToolResolver
```

## Tool Packs

Language-specific:
- `python_build.yaml` — pytest, mypy, ruff, pip
- `java_build.yaml` — maven, gradle, checkstyle
- `go_build.yaml` — go test, golangci-lint

Shared:
- `build_core.yaml` — git, make, docker
- `github_pr.yaml` — GitHub CLI for PR/issue workflows
- `browser.yaml` — Playwright-based browser automation
