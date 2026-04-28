"""Tests for ToolResolver — resolving tool:// and toolpack:// URIs."""

from __future__ import annotations

from pathlib import Path

from agent_tools.resolver import ToolResolver


class TestToolResolver:
    def test_add_pack_dir(self) -> None:
        resolver = ToolResolver()
        resolver.add_pack_dir("/some/path")
        assert len(resolver._pack_dirs) == 1

    def test_resolve_tool_unknown(self) -> None:
        resolver = ToolResolver()
        assert resolver.resolve_tool("tool://unknown") is None

    def test_resolve_pack_unknown(self) -> None:
        resolver = ToolResolver()
        assert resolver.resolve_pack("toolpack://nonexistent") is None

    def test_validate_availability_all_missing(self) -> None:
        resolver = ToolResolver()
        missing = resolver.validate_availability(["tool://a", "toolpack://b"])
        assert "tool://a" in missing
        assert "toolpack://b" in missing

    def test_resolve_all_mixed_uris(self) -> None:
        resolver = ToolResolver()
        results = resolver.resolve_all([
            "tool://a",
            "toolpack://b",
            "unknown://c",
        ])
        assert results["tool://a"] is None
        assert results["toolpack://b"] is None
        assert results["unknown://c"] is None

    def test_resolve_pack_from_yaml(self, tmp_path: Path) -> None:
        """Resolve a pack from a YAML file in pack dirs."""
        pack_content = (
            'id: "toolpack://test_pack"\n'
            'version: "1.0.0"\n'
            "tools:\n"
            '  - "tool://pytest"\n'
            '  - "tool://mypy"\n'
        )
        (tmp_path / "test_pack.yaml").write_text(pack_content, encoding="utf-8")
        resolver = ToolResolver(pack_dirs=[tmp_path])
        pack = resolver.resolve_pack("toolpack://test_pack")
        assert pack is not None
        assert pack.id == "toolpack://test_pack"
        assert "tool://pytest" in pack.tools

    def test_resolve_pack_cached(self, tmp_path: Path) -> None:
        """Second resolve returns cached pack."""
        pack_content = (
            'id: "toolpack://cached"\n'
            'version: "1.0.0"\n'
            "tools: []\n"
        )
        (tmp_path / "cached.yaml").write_text(pack_content, encoding="utf-8")
        resolver = ToolResolver(pack_dirs=[tmp_path])
        p1 = resolver.resolve_pack("toolpack://cached")
        p2 = resolver.resolve_pack("toolpack://cached")
        assert p1 is p2

    def test_validate_availability_partial(self, tmp_path: Path) -> None:
        pack_content = (
            'id: "toolpack://found"\n'
            'version: "1.0.0"\n'
            "tools: []\n"
        )
        (tmp_path / "found.yaml").write_text(pack_content, encoding="utf-8")
        resolver = ToolResolver(pack_dirs=[tmp_path])
        missing = resolver.validate_availability([
            "toolpack://found",
            "toolpack://not_found",
        ])
        assert "toolpack://not_found" in missing
        assert "toolpack://found" not in missing

    def test_resolve_tool_from_standalone_yaml(self, tmp_path: Path) -> None:
        """Resolve a tool:// URI from a standalone <tool_id>.yaml file."""
        tool_yaml = (
            'id: "tool://my_tool"\n'
            'adapter_class: cli\n'
            'timeout: 30\n'
        )
        (tmp_path / "my_tool.yaml").write_text(tool_yaml, encoding="utf-8")
        resolver = ToolResolver(pack_dirs=[tmp_path])
        tool = resolver.resolve_tool("tool://my_tool")
        assert tool is not None
        assert tool.id == "tool://my_tool"

    def test_resolve_tool_from_tools_inline(self, tmp_path: Path) -> None:
        """Resolve a tool:// URI from tools_inline list inside a pack YAML."""
        pack_yaml = (
            'id: "toolpack://my_pack"\n'
            'version: "1.0.0"\n'
            'tools: []\n'
            'tools_inline:\n'
            '  - id: "tool://inline_tool"\n'
            '    adapter_class: cli\n'
            '    timeout: 15\n'
        )
        (tmp_path / "my_pack.yaml").write_text(pack_yaml, encoding="utf-8")
        resolver = ToolResolver(pack_dirs=[tmp_path])
        tool = resolver.resolve_tool("tool://inline_tool")
        assert tool is not None
        assert tool.id == "tool://inline_tool"
        assert tool.timeout == 15

    def test_resolve_tool_cached(self, tmp_path: Path) -> None:
        """Second resolve_tool call returns cached manifest."""
        tool_yaml = 'id: "tool://cached_tool"\nadapter_class: cli\n'
        (tmp_path / "cached_tool.yaml").write_text(tool_yaml, encoding="utf-8")
        resolver = ToolResolver(pack_dirs=[tmp_path])
        t1 = resolver.resolve_tool("tool://cached_tool")
        t2 = resolver.resolve_tool("tool://cached_tool")
        assert t1 is t2

    def test_validate_availability_tool_found(self, tmp_path: Path) -> None:
        """validate_availability excludes URIs that resolve successfully."""
        tool_yaml = 'id: "tool://present"\nadapter_class: cli\n'
        (tmp_path / "present.yaml").write_text(tool_yaml, encoding="utf-8")
        resolver = ToolResolver(pack_dirs=[tmp_path])
        missing = resolver.validate_availability(["tool://present", "tool://absent"])
        assert "tool://absent" in missing
        assert "tool://present" not in missing

    def test_resolve_tool_missing_returns_none(self, tmp_path: Path) -> None:
        resolver = ToolResolver(pack_dirs=[tmp_path])
        assert resolver.resolve_tool("tool://no_such_thing") is None

    def test_resolve_tool_records_diagnostic_for_malformed_standalone_yaml(self, tmp_path: Path) -> None:
        (tmp_path / "broken.yaml").write_text("id: 123\nadapter_class: missing\n", encoding="utf-8")
        resolver = ToolResolver(pack_dirs=[tmp_path])

        assert resolver.resolve_tool("tool://broken") is None

        assert resolver.diagnostics
        diagnostic = resolver.diagnostics[0]
        assert diagnostic["uri"] == "tool://broken"
        assert diagnostic["path"].endswith("broken.yaml")
        assert "missing" in diagnostic["error"]
