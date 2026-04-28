"""MCP tool adapter — connects to MCP servers via JSON-RPC over stdio or WebSocket."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any
from urllib.parse import urlparse

from agent_contracts.contracts.artifact_record import ArtifactRecord, ArtifactType
from agent_contracts.manifests.tool_manifest import ToolManifest

logger = logging.getLogger(__name__)

_JSONRPC_VERSION = "2.0"


class MCPToolAdapter:
    """Adapter for invoking tools via the Model Context Protocol (MCP).

    Supports two transport modes:
    - ``stdio://`` — launches a local subprocess and communicates via stdin/stdout JSON-RPC
    - ``ws://`` / ``http://`` — records the connection URI for future WebSocket client

    Lifecycle: connect() → invoke() → disconnect()
    """

    def __init__(self, manifest: ToolManifest) -> None:
        self.manifest = manifest
        self.timeout = manifest.timeout or 30
        self.audit_logging = manifest.audit_logging
        self._connected = False
        self._server_uri: str = ""
        self._proc: asyncio.subprocess.Process | None = None
        self._request_counter: int = 0
        self._capabilities: dict[str, Any] = {}

    async def connect(self, server_uri: str) -> None:
        """Connect to an MCP server.

        For ``stdio://cmd arg1 arg2`` URIs: launches the command as a subprocess.
        For ``ws://`` / ``http://`` URIs: records the URI (WebSocket transport stub).
        """
        self._server_uri = server_uri
        scheme = urlparse(server_uri).scheme

        if scheme == "stdio":
            cmd_str = server_uri[len("stdio://"):]
            cmd_parts = cmd_str.split()
            try:
                self._proc = await asyncio.create_subprocess_exec(
                    *cmd_parts,
                    stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
                # MCP initialize handshake
                await self._send_request("initialize", {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "agent-tools", "version": "0.1.0"},
                })
                self._connected = True
                logger.debug("MCP stdio connected to: %s", cmd_parts[0])
            except FileNotFoundError:
                self._connected = False
                logger.warning("MCP stdio command not found: %s", cmd_parts[0])
        else:
            # ws:// or http:// — record URI, mark connected for future use
            self._connected = True
            logger.debug("MCP remote URI recorded: %s (transport not yet live)", server_uri)

    async def invoke(
        self,
        tool_name: str,
        arguments: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Invoke an MCP tool and return structured output."""
        if not self._connected:
            return {
                "tool_id": self.manifest.id,
                "tool_name": tool_name,
                "success": False,
                "error": "Not connected to MCP server",
            }

        if self._proc is not None:
            return await self._invoke_stdio(tool_name, arguments or {})

        # Remote transport is not implemented yet; fail explicitly rather than
        # reporting a false successful tool call.
        return {
            "tool_id": self.manifest.id,
            "tool_name": tool_name,
            "arguments": arguments or {},
            "success": False,
            "error": "Remote MCP transport is not implemented",
            "transport": "remote",
            "server_uri": self._server_uri,
        }

    async def _invoke_stdio(
        self, tool_name: str, arguments: dict[str, Any]
    ) -> dict[str, Any]:
        """Send a tools/call JSON-RPC request over stdio and read response."""
        try:
            response = await asyncio.wait_for(
                self._send_request("tools/call", {"name": tool_name, "arguments": arguments}),
                timeout=self.timeout,
            )
            result = response.get("result", {})
            return {
                "tool_id": self.manifest.id,
                "tool_name": tool_name,
                "success": "error" not in response,
                "result": result,
            }
        except asyncio.TimeoutError:
            return {
                "tool_id": self.manifest.id,
                "tool_name": tool_name,
                "success": False,
                "error": f"MCP invoke timed out after {self.timeout}s",
            }

    async def _send_request(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        """Send a JSON-RPC request to the MCP stdio process and read the response."""
        if self._proc is None or self._proc.stdin is None or self._proc.stdout is None:
            return {"error": "No stdio process"}

        self._request_counter += 1
        request = {
            "jsonrpc": _JSONRPC_VERSION,
            "id": self._request_counter,
            "method": method,
            "params": params,
        }
        payload = (json.dumps(request) + "\n").encode()
        self._proc.stdin.write(payload)
        await self._proc.stdin.drain()

        line = await self._proc.stdout.readline()
        if not line:
            return {"error": "Empty response from MCP server"}
        return dict(json.loads(line.decode().strip()))

    async def disconnect(self) -> None:
        """Disconnect from the MCP server."""
        if self._proc is not None:
            try:
                if self._proc.stdin is not None:
                    self._proc.stdin.close()
                await self._proc.wait()
            except Exception:
                pass
            self._proc = None
        self._connected = False

    def normalize_output(self, raw_output: dict[str, Any], artifact_id: str) -> ArtifactRecord:
        """Normalize MCP output into an ArtifactRecord."""
        return ArtifactRecord(
            artifact_id=artifact_id,
            type=ArtifactType.TOOL_OUTPUT,
            path=f"tool_outputs/{self.manifest.id}/{artifact_id}.json",
            metadata=raw_output,
        )
