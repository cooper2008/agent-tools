from __future__ import annotations

import pytest

from agent_contracts.manifests.tool_manifest import AdapterClass, ToolManifest
from agent_tools.adapters.mcp_adapter import MCPToolAdapter


def _make_mcp_manifest() -> ToolManifest:
    return ToolManifest(
        id="tool://mcp_test",
        adapter_class=AdapterClass.MCP,
        timeout=10,
    )


@pytest.mark.asyncio
async def test_remote_transport_invoke_returns_explicit_unsupported_failure() -> None:
    adapter = MCPToolAdapter(_make_mcp_manifest())
    await adapter.connect("ws://localhost:9999")

    result = await adapter.invoke("some_tool", {"arg": "val"})

    assert result["tool_name"] == "some_tool"
    assert result["success"] is False
    assert result["transport"] == "remote"
    assert result["server_uri"] == "ws://localhost:9999"
    assert "not implemented" in result["error"]
