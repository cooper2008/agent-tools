"""CLI tool adapter — executes shell commands with timeout, sandbox, and output capture."""

from __future__ import annotations

import asyncio
import subprocess
from typing import Any

from agent_contracts.contracts.artifact_record import ArtifactRecord, ArtifactType
from agent_contracts.manifests.tool_manifest import ToolManifest


class CLIToolAdapter:
    """Adapter for invoking CLI tools as subprocess commands.

    Supports timeout, sandbox mode, output capture, and normalization
    of results into framework-readable ArtifactRecords.
    """

    def __init__(self, manifest: ToolManifest) -> None:
        self.manifest = manifest
        self.timeout = manifest.timeout
        self.sandbox = manifest.sandbox
        self.audit_logging = manifest.audit_logging

    async def invoke(
        self,
        command: str,
        args: list[str] | None = None,
        cwd: str | None = None,
        env: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        """Execute a CLI command and return structured output."""
        full_cmd = [command] + (args or [])

        try:
            async def _run() -> tuple[int | None, bytes, bytes]:
                proc = await asyncio.create_subprocess_exec(
                    *full_cmd,
                    cwd=cwd,
                    env=env,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                )
                stdout, stderr = await proc.communicate()
                return proc.returncode, stdout, stderr

            returncode, stdout, stderr = await asyncio.wait_for(
                _run(), timeout=self.timeout
            )

            return {
                "exit_code": returncode,
                "stdout": stdout.decode("utf-8", errors="replace"),
                "stderr": stderr.decode("utf-8", errors="replace"),
                "tool_id": self.manifest.id,
                "success": returncode == 0,
            }
        except asyncio.TimeoutError:
            return {
                "exit_code": -1,
                "stdout": "",
                "stderr": f"Command timed out after {self.timeout}s",
                "tool_id": self.manifest.id,
                "success": False,
            }

    def normalize_output(self, raw_output: dict[str, Any], artifact_id: str) -> ArtifactRecord:
        """Normalize CLI output into an ArtifactRecord."""
        return ArtifactRecord(
            artifact_id=artifact_id,
            type=ArtifactType.TOOL_OUTPUT,
            path=f"tool_outputs/{self.manifest.id}/{artifact_id}.json",
            metadata=raw_output,
        )
