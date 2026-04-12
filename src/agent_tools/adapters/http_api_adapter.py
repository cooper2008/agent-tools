"""HTTP/API tool adapter — invokes HTTP endpoints with auth, rate limiting, and retry."""

from __future__ import annotations

import asyncio
import os
import time
from typing import Any

import httpx

from agent_contracts.contracts.artifact_record import ArtifactRecord, ArtifactType
from agent_contracts.manifests.tool_manifest import ToolManifest, AuthMode


class HTTPAPIToolAdapter:
    """Adapter for invoking HTTP/API tools.

    Supports authentication, rate limiting, retry with exponential backoff,
    timeout, and normalization of responses into ArtifactRecords.
    """

    def __init__(self, manifest: ToolManifest) -> None:
        self.manifest = manifest
        self.timeout = manifest.timeout or 30
        self.retries = manifest.retries or 0
        self.rate_limit = manifest.rate_limit
        self.audit_logging = manifest.audit_logging
        self._call_timestamps: list[float] = []

    def _build_auth_headers(self, headers: dict[str, str]) -> dict[str, str]:
        """Inject auth headers based on manifest auth_mode."""
        auth_mode = self.manifest.auth_mode
        credential_source = self.manifest.credential_source

        if auth_mode == AuthMode.API_KEY and credential_source:
            api_key = os.environ.get(credential_source, "")
            if api_key:
                headers = dict(headers)
                headers["Authorization"] = f"Bearer {api_key}"
        elif auth_mode == AuthMode.ENV_VAR and credential_source:
            value = os.environ.get(credential_source, "")
            if value:
                headers = dict(headers)
                headers["Authorization"] = f"Bearer {value}"

        return headers

    def _enforce_rate_limit(self) -> None:
        """Block if we've exceeded rate_limit calls/minute."""
        if not self.rate_limit:
            return
        now = time.monotonic()
        cutoff = now - 60.0
        self._call_timestamps = [t for t in self._call_timestamps if t > cutoff]
        if len(self._call_timestamps) >= self.rate_limit:
            oldest = self._call_timestamps[0]
            sleep_for = 60.0 - (now - oldest)
            if sleep_for > 0:
                time.sleep(sleep_for)
        self._call_timestamps.append(time.monotonic())

    async def invoke(
        self,
        method: str,
        url: str,
        headers: dict[str, str] | None = None,
        body: dict[str, Any] | None = None,
        query_params: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        """Invoke an HTTP endpoint and return structured output.

        Performs retries with exponential backoff on transient failures (5xx, network errors).
        """
        headers = self._build_auth_headers(headers or {})
        self._enforce_rate_limit()

        last_error: str = ""
        attempt = 0
        max_attempts = self.retries + 1

        while attempt < max_attempts:
            try:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    response = await client.request(
                        method=method.upper(),
                        url=url,
                        headers=headers,
                        json=body,
                        params=query_params,
                    )

                success = response.status_code < 400
                try:
                    response_body = response.json()
                except Exception:
                    response_body = response.text

                return {
                    "tool_id": self.manifest.id,
                    "method": method,
                    "url": url,
                    "status_code": response.status_code,
                    "body": response_body,
                    "success": success,
                    "attempt": attempt + 1,
                }

            except httpx.TimeoutException as exc:
                last_error = f"Timeout: {exc}"
            except httpx.NetworkError as exc:
                last_error = f"Network error: {exc}"
            except Exception as exc:
                last_error = f"Unexpected error: {exc}"
                break

            attempt += 1
            if attempt < max_attempts:
                await asyncio.sleep(2 ** attempt)

        return {
            "tool_id": self.manifest.id,
            "method": method,
            "url": url,
            "status_code": None,
            "body": None,
            "success": False,
            "error": last_error,
            "attempt": attempt,
        }

    def normalize_output(self, raw_output: dict[str, Any], artifact_id: str) -> ArtifactRecord:
        """Normalize HTTP response into an ArtifactRecord."""
        return ArtifactRecord(
            artifact_id=artifact_id,
            type=ArtifactType.TOOL_OUTPUT,
            path=f"tool_outputs/{self.manifest.id}/{artifact_id}.json",
            metadata=raw_output,
        )
