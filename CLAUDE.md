# agent-tools — Tool Adapters & Packs for Agent Framework

## Role in the 4-Repo Architecture

```
agent-contracts
  ↑
agent-tools     (THIS REPO)   — Adapters + packs, depends on contracts
  ↑
shadow-gentcore               — SDK registers these tools via register_builtins()
```

Provides the tool execution layer. Agents declare tools in manifests; this repo provides the adapters that execute them.

## What It Contains

### Adapters (`src/agent_tools/adapters/`)
| Adapter | Protocol | Use Case |
|---------|----------|----------|
| CLIToolAdapter | subprocess | Shell commands (pytest, ruff, gh, git) |
| MCPToolAdapter | JSON-RPC stdio/ws | MCP servers (Context7, Puppeteer) |
| HTTPAPIToolAdapter | HTTP + auth | REST APIs (Jira, Confluence, Slack) |

### Tool Packs (`src/agent_tools/packs/`) — 42 packs
| Category | Packs |
|----------|-------|
| `core/` | filesystem, shell, search |
| `services/` | github, jira, confluence, slack |
| `cloud/` | aws, terraform, kubectl |
| `frontend/` | vite, storybook, playwright |
| `docs/` | sphinx, typedoc, mkdocs, swagger |
| `observability/` | pagerduty, datadog, cloudwatch |
| `pm/` | linear, notion, shortcut |
| `analysis/` | sonarqube, codecov, snyk |

### Tool Resolver (`src/agent_tools/resolver.py`)
Resolves `tool://` and `toolpack://` URIs from YAML pack files.

## Adding a New Tool Pack

1. Create `src/agent_tools/packs/your_pack.yaml`
2. Add adapter in `shadow-gentcore/harness/tools/builtin.py`
3. Reference in agent manifests: `pack: "toolpack://your_pack"`

## Testing

```bash
pip install -e ".[dev]" && pytest tests/ -q   # 34 tests
```

## Full Framework Docs

See **[shadow-gentcore/docs/SYSTEM_GUIDE.md](../shadow-gentcore/docs/SYSTEM_GUIDE.md)** for full framework documentation.
