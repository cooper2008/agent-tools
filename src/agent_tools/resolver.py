"""Tool resolver — resolves tool:// and toolpack:// URIs to concrete tool manifests."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from agent_contracts.manifests.tool_manifest import ToolManifest
from agent_contracts.manifests.tool_pack_manifest import ToolPackManifest


class ToolResolver:
    """Resolves tool:// and toolpack:// URIs to loaded tool manifests.

    Searches configured pack directories for YAML definitions,
    validates availability, credentials, and permissions before
    returning resolved manifests.
    """

    def __init__(self, pack_dirs: list[str | Path] | None = None) -> None:
        self._pack_dirs: list[Path] = [Path(d) for d in (pack_dirs or [])]
        self._tool_cache: dict[str, ToolManifest] = {}
        self._pack_cache: dict[str, ToolPackManifest] = {}
        self.diagnostics: list[dict[str, str]] = []

    def add_pack_dir(self, path: str | Path) -> None:
        """Add a directory to search for tool pack YAML files."""
        self._pack_dirs.append(Path(path))

    def resolve_tool(self, uri: str) -> ToolManifest | None:
        """Resolve a tool:// URI to a ToolManifest.

        Searches all pack YAML files for a ``tools`` section containing an entry
        whose ``id`` matches the URI. Also accepts tool manifests stored as
        individual ``<tool_id>.yaml`` files.
        """
        if uri in self._tool_cache:
            return self._tool_cache[uri]

        tool_id = uri.replace("tool://", "")

        for pack_dir in self._pack_dirs:
            # 1. Check for a standalone tool YAML file: <tool_id>.yaml
            standalone = pack_dir / f"{tool_id}.yaml"
            if standalone.exists():
                try:
                    data = yaml.safe_load(standalone.read_text(encoding="utf-8")) or {}
                    manifest = ToolManifest(**data)
                    self._tool_cache[uri] = manifest
                    return manifest
                except Exception as exc:
                    self._record_diagnostic(uri, standalone, exc)

            # 2. Scan all pack YAMLs (including subdirs) for an inline tools list
            for yaml_path in pack_dir.rglob("*.yaml"):
                try:
                    data = yaml.safe_load(yaml_path.read_text(encoding="utf-8")) or {}
                    inline_tools = data.get("tools_inline", [])
                    for tool_data in inline_tools:
                        if tool_data.get("id") == uri:
                            manifest = ToolManifest(**tool_data)
                            self._tool_cache[uri] = manifest
                            return manifest
                except Exception as exc:
                    self._record_diagnostic(uri, yaml_path, exc)

        return None

    def resolve_pack(self, uri: str) -> ToolPackManifest | None:
        """Resolve a toolpack:// URI to a ToolPackManifest."""
        if uri in self._pack_cache:
            return self._pack_cache[uri]

        pack_id = uri.replace("toolpack://", "")
        for pack_dir in self._pack_dirs:
            yaml_path = pack_dir / f"{pack_id}.yaml"
            if yaml_path.exists():
                try:
                    data = yaml.safe_load(yaml_path.read_text(encoding="utf-8")) or {}
                    # Normalise inline tool dicts → list of URI strings
                    tools_raw = data.get("tools", [])
                    if tools_raw and isinstance(tools_raw[0], dict):
                        data = {**data, "tools": [t.get("id", "") for t in tools_raw]}
                    pack = ToolPackManifest(**data)
                    self._pack_cache[uri] = pack
                    return pack
                except Exception as exc:
                    self._record_diagnostic(uri, yaml_path, exc)

        return None

    def resolve_all(self, uris: list[str]) -> dict[str, ToolManifest | ToolPackManifest | None]:
        """Resolve a list of tool:// and toolpack:// URIs."""
        results: dict[str, Any] = {}
        for uri in uris:
            if uri.startswith("toolpack://"):
                results[uri] = self.resolve_pack(uri)
            elif uri.startswith("tool://"):
                results[uri] = self.resolve_tool(uri)
            else:
                results[uri] = None
        return results

    def validate_availability(self, uris: list[str]) -> list[str]:
        """Return list of URIs that could not be resolved."""
        resolved = self.resolve_all(uris)
        return [uri for uri, manifest in resolved.items() if manifest is None]

    def _record_diagnostic(self, uri: str, path: Path, error: Exception) -> None:
        self.diagnostics.append({
            "uri": uri,
            "path": str(path),
            "error": str(error),
        })
