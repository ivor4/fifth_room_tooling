"""Real Streamable HTTP integration tests for the embedded Fifth Room MCP server."""

import json
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import pytest

from fifth_room_tooling.config import DEFAULT_MCP_WEBSITE_URL
from fifth_room_tooling.mcp_server.backend import HeadlessMcpBackend
from fifth_room_tooling.mcp_server.runtime import (
    DEFAULT_MCP_PROTOCOL_VERSION,
    EmbeddedMcpServer,
)
from fifth_room_tooling.services.database_service import load_from_csv_dir
from tests.test_csharp_codegen import _scaffold_gob3aq_tree

_NO_PROXY_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class McpTestSession:
    """Minimal stateful Streamable HTTP MCP client enforcing initialize + Mcp-Session-Id."""

    def __init__(self, url: str) -> None:
        self.url = url
        self.session_id: str | None = None
        self.protocol_version: str = DEFAULT_MCP_PROTOCOL_VERSION
        self._next_id = 1

    def _headers(self, *, include_session: bool = True) -> dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if include_session and self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
            headers["MCP-Protocol-Version"] = self.protocol_version
        return headers

    def rpc(
        self,
        method: str,
        params: dict[str, Any] | None = None,
        *,
        include_session: bool = True,
    ) -> tuple[dict[str, Any], dict[str, str]]:
        req_id = self._next_id
        self._next_id += 1
        payload: dict[str, Any] = {"jsonrpc": "2.0", "id": req_id, "method": method}
        if params is not None:
            payload["params"] = params
        req = urllib.request.Request(
            self.url,
            data=json.dumps(payload).encode("utf-8"),
            headers=self._headers(include_session=include_session),
            method="POST",
        )
        with _NO_PROXY_OPENER.open(req, timeout=10) as resp:
            assert resp.status == 200
            raw = resp.read().decode("utf-8")
            resp_headers = {k.lower(): v for k, v in resp.headers.items()}
            return dict(json.loads(raw)), resp_headers

    def initialize(self) -> dict[str, Any]:
        init_resp, headers = self.rpc(
            "initialize",
            {
                "protocolVersion": DEFAULT_MCP_PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": "pytest", "version": "1.0"},
            },
            include_session=False,
        )
        assert "result" in init_resp
        session_id = headers.get("mcp-session-id")
        assert session_id, "Expected Mcp-Session-Id response header from initialize"
        self.session_id = session_id
        self.protocol_version = str(
            init_resp["result"].get("protocolVersion", DEFAULT_MCP_PROTOCOL_VERSION)
        )

        notif_req = urllib.request.Request(
            self.url,
            data=json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}).encode(
                "utf-8"
            ),
            headers=self._headers(include_session=True),
            method="POST",
        )
        with _NO_PROXY_OPENER.open(notif_req, timeout=10) as notif_resp:
            assert notif_resp.status in (200, 202)
        return dict(init_resp["result"])

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        resp, _headers = self.rpc(
            "tools/call",
            {"name": name, "arguments": arguments or {}},
        )
        assert "result" in resp, f"Unexpected JSON-RPC error: {resp}"
        result = resp["result"]
        assert not result.get("isError", False), f"Tool '{name}' failed: {result}"
        if "structuredContent" in result and result["structuredContent"] is not None:
            return dict(result["structuredContent"])
        text = result["content"][0]["text"]
        return dict(json.loads(text))

    def call_tool_expect_error(self, name: str, arguments: dict[str, Any] | None = None) -> str:
        resp, _headers = self.rpc(
            "tools/call",
            {"name": name, "arguments": arguments or {}},
        )
        result = resp["result"]
        assert result.get("isError", False) is True
        return str(result["content"][0]["text"])

    def close(self) -> int:
        assert self.session_id is not None
        del_req = urllib.request.Request(
            self.url,
            headers={
                "Mcp-Session-Id": self.session_id,
                "MCP-Protocol-Version": self.protocol_version,
            },
            method="DELETE",
        )
        with _NO_PROXY_OPENER.open(del_req, timeout=10) as resp:
            return int(resp.status)


def test_embedded_mcp_server_streamable_http_end_to_end(
    sample_csv_dir: Path,
    tmp_path: Path,
) -> None:
    db = load_from_csv_dir(sample_csv_dir).database
    csv_dir, gob_root = _scaffold_gob3aq_tree(tmp_path, db.varmap_modules)
    backend = HeadlessMcpBackend(db, csv_dir=csv_dir)
    discovery_path = tmp_path / "discovery.json"

    server = EmbeddedMcpServer(
        backend,
        host="127.0.0.1",
        port=0,
        write_discovery_file=True,
        discovery_file=discovery_path,
    )
    url = server.start()
    try:
        assert server.is_running
        assert server.is_initialized
        assert server.protocol_version
        assert server.port > 0
        assert discovery_path.exists()
        discovery_data = json.loads(discovery_path.read_text(encoding="utf-8"))
        assert discovery_data["url"] == url
        assert discovery_data["website_url"] == DEFAULT_MCP_WEBSITE_URL
        assert discovery_data["protocol_version"] == server.protocol_version

        session = McpTestSession(url)

        # 0. Calling tools/list without initialize / session ID must be rejected (400)
        with pytest.raises(urllib.error.HTTPError) as exc_info:
            session.rpc("tools/list", {}, include_session=False)
        assert exc_info.value.code == 400

        # 1. Full MCP initialize -> notifications/initialized handshake + serverInfo metadata
        init_result = session.initialize()
        server_info = init_result["serverInfo"]
        assert server_info["name"] == "fifth-room-tooling"
        assert server_info["title"] == "Fifth Room Tooling"
        assert server_info["websiteUrl"] == DEFAULT_MCP_WEBSITE_URL
        assert len(server_info.get("icons", [])) >= 1
        assert "get_app_status" in init_result.get("instructions", "")

        tools_resp, _headers = session.rpc("tools/list", {})
        tools = tools_resp["result"]["tools"]
        tool_names = {t["name"] for t in tools}
        expected_tools = {
            "get_app_status",
            "list_tables",
            "select_table",
            "get_table_schema",
            "get_column_allowed_values",
            "list_rows",
            "get_row",
            "add_row",
            "update_row",
            "delete_rows",
            "validate_database",
            "find_references",
            "quick_create_action",
            "export_csvs",
            "update_autogenerated_files",
        }
        assert tool_names == expected_tools
        for tool in tools:
            assert len(tool["description"].strip()) >= 40, f"Short description on {tool['name']}"

        # 2. Inspect status, tables, schema, allowed values, select_table
        status = session.call_tool("get_app_status")
        assert status["database_loaded"] is True
        assert status["autogenerate_ready"] is True
        assert status["mcp_url"] == url
        assert status["website_url"] == DEFAULT_MCP_WEBSITE_URL

        tables = session.call_tool("list_tables")
        assert tables["table_count"] == 30

        selected = session.call_tool("select_table", {"table": "ITEMS", "row_id": "ITEM_BOX"})
        assert selected["selected_table"] == "ITEMS"
        assert selected["selected_row_id"] == "ITEM_BOX"

        schema = session.call_tool("get_table_schema", {"table": "ITEMS"})
        assert any(col["name"] == "DefaultSprite" for col in schema["columns"])

        allowed = session.call_tool(
            "get_column_allowed_values",
            {"table": "ITEMS", "column": "DefaultSprite", "query": "closed"},
        )
        assert allowed["values"] == ["SPRITE_BOX_CLOSED"]

        # 3. Query & get_row
        rows = session.call_tool("list_rows", {"table": "ITEMS", "search": "BOX"})
        assert rows["matched_rows"] == 1
        row = session.call_tool("get_row", {"table": "ITEMS", "row_id": "ITEM_BOX"})
        assert row["values"]["PICKABLE"] == "TRUE"

        # 4. Add, update, quick_create_action, find_references, validate
        added = session.call_tool(
            "add_row",
            {
                "table": "ITEMS",
                "values": {
                    "ITEM_ID": "ITEM_MCP_KEY",
                    "Name": "NAME_BOX",
                    "Sprites": ["SPRITE_BOX_CLOSED"],
                    "DefaultSprite": "SPRITE_BOX_CLOSED",
                    "PICKABLE": True,
                },
            },
        )
        assert added["inserted_row"]["row_id"] == "ITEM_MCP_KEY"
        assert db.items[-1].item_id == "ITEM_LAST"
        assert db.items[-2].item_id == "ITEM_MCP_KEY"

        updated = session.call_tool(
            "update_row",
            {
                "table": "ITEMS",
                "row_id": "ITEM_MCP_KEY",
                "values": {"DefaultSprite": "SPRITE_BOX_OPEN", "IDEA": True},
            },
        )
        assert updated["after"]["values"]["DefaultSprite"] == "SPRITE_BOX_OPEN"
        assert updated["after"]["values"]["IDEA"] == "TRUE"

        quick = session.call_tool(
            "quick_create_action",
            {"kind": "item_spawn", "target_id": "ITEM_MCP_KEY"},
        )
        assert quick["created_action"]["row_id"] == "ACTION_MCP_KEY_SPAWN"

        refs = session.call_tool(
            "find_references",
            {"table": "ITEMS", "entity_id": "ITEM_MCP_KEY"},
        )
        assert refs["usage_count"] == 1
        assert refs["usages"][0]["source_table"] == "ACTIONS"

        # 5. Deletion safety: blocks sentinel and referenced item unless force=True
        err_sentinel = session.call_tool_expect_error(
            "delete_rows", {"table": "ITEMS", "row_ids": ["ITEM_LAST"]}
        )
        assert "sentinel" in err_sentinel.lower()

        err_ref = session.call_tool_expect_error(
            "delete_rows", {"table": "ITEMS", "row_ids": ["ITEM_MCP_KEY"]}
        )
        assert "reference" in err_ref.lower()

        # Delete action first, then delete unreferenced item cleanly
        del_act = session.call_tool(
            "delete_rows", {"table": "ACTIONS", "row_ids": ["ACTION_MCP_KEY_SPAWN"]}
        )
        assert del_act["deleted_count"] == 1

        del_item = session.call_tool("delete_rows", {"table": "ITEMS", "row_ids": ["ITEM_MCP_KEY"]})
        assert del_item["deleted_count"] == 1

        val = session.call_tool("validate_database")
        assert val["is_valid"] is True
        assert val["error_count"] == 0

        # 6. Export CSVs & update autogenerated C# files
        exp = session.call_tool("export_csvs")
        assert exp["files_written"] == 30
        assert (csv_dir / "ITEMS.csv").exists()

        autogen = session.call_tool("update_autogenerated_files")
        assert autogen["files_updated_count"] == 27 + len(db.varmap_modules)
        assert (gob_root / "Scripts" / "VARMAP" / "VARMAP_enum.cs").exists()

        # 7. Graceful session termination via DELETE /mcp -> subsequent call returns 404
        assert session.close() in (200, 204)
        with pytest.raises(urllib.error.HTTPError) as closed_exc:
            session.rpc("tools/list", {})
        assert closed_exc.value.code == 404
    finally:
        server.stop()

    assert not server.is_running
    assert not server.is_initialized
    assert not discovery_path.exists()
