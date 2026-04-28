"""Tests for tool adapters: CLIToolAdapter, MCPToolAdapter, HTTPAPIToolAdapter."""

from __future__ import annotations

import os
import sys
import tempfile
from typing import Any

import httpx
import pytest
import respx

from agent_contracts.manifests.tool_manifest import ToolManifest, AdapterClass, AuthMode
from agent_contracts.contracts.artifact_record import ArtifactRecord, ArtifactType

from agent_tools.adapters.cli_adapter import CLIToolAdapter
from agent_tools.adapters.mcp_adapter import MCPToolAdapter
from agent_tools.adapters.http_api_adapter import HTTPAPIToolAdapter


def _make_cli_manifest(**overrides: Any) -> ToolManifest:
    defaults: dict[str, Any] = {
        "id": "tool://echo",
        "adapter_class": AdapterClass.CLI,
        "timeout": 10,
    }
    defaults.update(overrides)
    return ToolManifest(**defaults)


def _make_mcp_manifest(**overrides: Any) -> ToolManifest:
    defaults: dict[str, Any] = {
        "id": "tool://mcp_test",
        "adapter_class": AdapterClass.MCP,
        "timeout": 10,
    }
    defaults.update(overrides)
    return ToolManifest(**defaults)


def _make_http_manifest(**overrides: Any) -> ToolManifest:
    defaults: dict[str, Any] = {
        "id": "tool://http_test",
        "adapter_class": AdapterClass.HTTP_API,
        "timeout": 10,
    }
    defaults.update(overrides)
    return ToolManifest(**defaults)


# ─── CLIToolAdapter ──────────────────────────────────────────────────────────


class TestCLIToolAdapter:
    @pytest.mark.asyncio
    async def test_invoke_echo(self) -> None:
        adapter = CLIToolAdapter(_make_cli_manifest())
        result = await adapter.invoke("echo", ["hello"])
        assert result["success"] is True
        assert result["exit_code"] == 0
        assert "hello" in result["stdout"]

    @pytest.mark.asyncio
    async def test_invoke_timeout(self) -> None:
        manifest = _make_cli_manifest(timeout=1)
        adapter = CLIToolAdapter(manifest)
        result = await adapter.invoke("sleep", ["10"])
        assert result["success"] is False
        assert "timed out" in result["stderr"]

    @pytest.mark.asyncio
    async def test_invoke_failure(self) -> None:
        adapter = CLIToolAdapter(_make_cli_manifest())
        result = await adapter.invoke("false")
        assert result["success"] is False
        assert result["exit_code"] != 0

    def test_normalize_output(self) -> None:
        adapter = CLIToolAdapter(_make_cli_manifest())
        raw = {"exit_code": 0, "stdout": "ok", "stderr": "", "success": True}
        artifact = adapter.normalize_output(raw, "art-1")
        assert isinstance(artifact, ArtifactRecord)
        assert artifact.type == ArtifactType.TOOL_OUTPUT
        assert artifact.artifact_id == "art-1"

    def test_manifest_attributes(self) -> None:
        manifest = _make_cli_manifest(sandbox=True, audit_logging=False)
        adapter = CLIToolAdapter(manifest)
        assert adapter.sandbox is True
        assert adapter.audit_logging is False


# ─── MCPToolAdapter ──────────────────────────────────────────────────────────


class TestMCPToolAdapter:
    @pytest.mark.asyncio
    async def test_invoke_without_connect(self) -> None:
        adapter = MCPToolAdapter(_make_mcp_manifest())
        result = await adapter.invoke("some_tool")
        assert result["success"] is False
        assert "Not connected" in result["error"]

    @pytest.mark.asyncio
    async def test_connect_remote_uri_marks_connected(self) -> None:
        adapter = MCPToolAdapter(_make_mcp_manifest())
        await adapter.connect("ws://localhost:9999")
        assert adapter._connected is True

    @pytest.mark.asyncio
    async def test_invoke_remote_returns_structured_result(self) -> None:
        adapter = MCPToolAdapter(_make_mcp_manifest())
        await adapter.connect("ws://localhost:9999")
        result = await adapter.invoke("some_tool", {"arg": "val"})
        assert result["tool_name"] == "some_tool"
        assert result["success"] is False
        assert result["transport"] == "remote"
        assert "not implemented" in result["error"]

    @pytest.mark.asyncio
    async def test_disconnect_clears_state(self) -> None:
        adapter = MCPToolAdapter(_make_mcp_manifest())
        await adapter.connect("ws://localhost:9999")
        await adapter.disconnect()
        assert adapter._connected is False
        assert adapter._proc is None

    @pytest.mark.asyncio
    async def test_stdio_connect_missing_command(self) -> None:
        adapter = MCPToolAdapter(_make_mcp_manifest())
        await adapter.connect("stdio://nonexistent_mcp_command_xyz")
        assert adapter._connected is False

    @pytest.mark.asyncio
    async def test_stdio_connect_and_invoke(self) -> None:
        """Test stdio transport with a Python echo MCP stub."""
        echo_script = (
            "import sys, json\n"
            "for line in sys.stdin:\n"
            "    req = json.loads(line)\n"
            "    resp = {'jsonrpc': '2.0', 'id': req.get('id'), 'result': {'content': [{'type': 'text', 'text': 'hello'}]}}\n"
            "    sys.stdout.write(json.dumps(resp) + '\\n')\n"
            "    sys.stdout.flush()\n"
        )
        with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False) as f:
            f.write(echo_script)
            script_path = f.name
        try:
            adapter = MCPToolAdapter(_make_mcp_manifest())
            await adapter.connect(f"stdio://{sys.executable} {script_path}")
            assert adapter._connected is True
            result = await adapter.invoke("echo", {"msg": "test"})
            assert result["tool_name"] == "echo"
            await adapter.disconnect()
        finally:
            os.unlink(script_path)

    def test_normalize_output(self) -> None:
        adapter = MCPToolAdapter(_make_mcp_manifest())
        raw = {"tool_name": "t", "success": True}
        artifact = adapter.normalize_output(raw, "art-2")
        assert isinstance(artifact, ArtifactRecord)
        assert artifact.artifact_id == "art-2"


# ─── HTTPAPIToolAdapter ──────────────────────────────────────────────────────


class TestHTTPAPIToolAdapter:
    @pytest.mark.asyncio
    @respx.mock
    async def test_invoke_get_success(self) -> None:
        respx.get("https://example.com/api").mock(
            return_value=httpx.Response(200, json={"result": "ok"})
        )
        adapter = HTTPAPIToolAdapter(_make_http_manifest())
        result = await adapter.invoke("GET", "https://example.com/api")
        assert result["success"] is True
        assert result["status_code"] == 200
        assert result["body"] == {"result": "ok"}

    @pytest.mark.asyncio
    @respx.mock
    async def test_invoke_404_not_success(self) -> None:
        respx.get("https://example.com/missing").mock(
            return_value=httpx.Response(404, text="Not Found")
        )
        adapter = HTTPAPIToolAdapter(_make_http_manifest())
        result = await adapter.invoke("GET", "https://example.com/missing")
        assert result["success"] is False
        assert result["status_code"] == 404

    @pytest.mark.asyncio
    @respx.mock
    async def test_invoke_post_with_body(self) -> None:
        respx.post("https://api.example.com/items").mock(
            return_value=httpx.Response(201, json={"id": 1})
        )
        adapter = HTTPAPIToolAdapter(_make_http_manifest())
        result = await adapter.invoke(
            "POST", "https://api.example.com/items", body={"name": "test"}
        )
        assert result["success"] is True
        assert result["status_code"] == 201

    @pytest.mark.asyncio
    @respx.mock
    async def test_invoke_network_error_no_retry(self) -> None:
        respx.get("https://example.com/fail").mock(side_effect=httpx.NetworkError("down"))
        adapter = HTTPAPIToolAdapter(_make_http_manifest(retries=0))
        result = await adapter.invoke("GET", "https://example.com/fail")
        assert result["success"] is False
        assert "Network error" in result["error"]

    @pytest.mark.asyncio
    @respx.mock
    async def test_invoke_retries_on_network_error(self) -> None:
        call_count = 0

        def side_effect(req: httpx.Request) -> httpx.Response:
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise httpx.NetworkError("transient")
            return httpx.Response(200, json={"ok": True})

        respx.get("https://example.com/retry").mock(side_effect=side_effect)
        adapter = HTTPAPIToolAdapter(_make_http_manifest(retries=3))
        result = await adapter.invoke("GET", "https://example.com/retry")
        assert result["success"] is True
        assert call_count == 3

    def test_auth_header_injected(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("MY_API_KEY", "secret-token")
        manifest = _make_http_manifest(
            auth_mode=AuthMode.API_KEY,
            credential_source="MY_API_KEY",
        )
        adapter = HTTPAPIToolAdapter(manifest)
        headers = adapter._build_auth_headers({})
        assert headers["Authorization"] == "Bearer secret-token"

    def test_auth_header_not_injected_when_missing(self) -> None:
        manifest = _make_http_manifest(
            auth_mode=AuthMode.API_KEY,
            credential_source="NONEXISTENT_KEY_12345",
        )
        adapter = HTTPAPIToolAdapter(manifest)
        headers = adapter._build_auth_headers({})
        assert "Authorization" not in headers

    def test_normalize_output(self) -> None:
        adapter = HTTPAPIToolAdapter(_make_http_manifest())
        raw = {"status_code": 200, "body": "ok"}
        artifact = adapter.normalize_output(raw, "art-3")
        assert isinstance(artifact, ArtifactRecord)
        assert artifact.type == ArtifactType.TOOL_OUTPUT

    def test_manifest_attributes(self) -> None:
        manifest = _make_http_manifest(retries=3, rate_limit=60)
        adapter = HTTPAPIToolAdapter(manifest)
        assert adapter.retries == 3
        assert adapter.rate_limit == 60
