"""Utilities for consuming local MCP servers as tool sources."""

from __future__ import annotations

import json
from typing import Any

import httpx
from fastmcp import Client
from mcp.types import CallToolResult, Tool


def _extract_call_result(result: CallToolResult) -> Any:
    """Convert an MCP tool result into a JSON-serializable payload."""
    structured_content = getattr(result, "structured_content", None)
    if structured_content is not None:
        return structured_content

    texts: list[str] = []
    rich_content: list[dict[str, Any]] = []
    for item in result.content:
        dumped = item.model_dump(mode="json")
        rich_content.append(dumped)
        if dumped.get("type") == "text":
            texts.append(dumped.get("text", ""))

    is_error = bool(getattr(result, "is_error", False))

    if len(texts) == 1 and not is_error:
        try:
            return json.loads(texts[0])
        except json.JSONDecodeError:
            return {"text": texts[0]}

    if texts:
        return {"text": "\n".join(texts), "content": rich_content, "is_error": is_error}
    return {"content": rich_content, "is_error": is_error}


class MCPServerBridge:
    """Persistent client bridge to a local MCP server."""

    def __init__(
        self,
        server_label: str,
        base_url: str,
        mcp_url: str,
        timeout_seconds: float = 45.0,
    ) -> None:
        self.server_label = server_label
        self.base_url = base_url.rstrip("/")
        self.mcp_url = mcp_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.client = Client(self.mcp_url, timeout=timeout_seconds)
        self.http_client = httpx.AsyncClient(timeout=timeout_seconds)
        self._tool_index: dict[str, Tool] = {}
        self._prefixed_to_original: dict[str, str] = {}
        self._connected = False

    async def start(self) -> None:
        """Connect to the MCP server and cache its tools."""
        if self._connected:
            return
        await self.client.__aenter__()
        tools = await self.client.list_tools()
        self._tool_index = {tool.name: tool for tool in tools}
        self._prefixed_to_original = {
            self.prefixed_tool_name(tool.name): tool.name for tool in tools
        }
        self._connected = True

    async def aclose(self) -> None:
        """Close network resources."""
        try:
            if self._connected:
                await self.client.__aexit__(None, None, None)
        finally:
            self._connected = False
            await self.http_client.aclose()

    async def health(self) -> dict[str, Any]:
        """Call the custom health route exposed alongside the MCP endpoint."""
        response = await self.http_client.get(f"{self.base_url}/health")
        response.raise_for_status()
        return response.json()

    def prefixed_tool_name(self, tool_name: str) -> str:
        """Return the OpenAI-safe composite name for a server tool."""
        return f"{self.server_label}__{tool_name}"

    def openai_tool_schemas(self) -> list[dict[str, Any]]:
        """Expose discovered MCP tools as OpenAI function tools."""
        schemas: list[dict[str, Any]] = []
        for tool in self._tool_index.values():
            schemas.append(
                {
                    "type": "function",
                    "name": self.prefixed_tool_name(tool.name),
                    "description": f"[{self.server_label}] {tool.description or tool.name}",
                    "parameters": tool.inputSchema or {"type": "object", "properties": {}},
                }
            )
        return schemas

    def has_prefixed_tool(self, prefixed_name: str) -> bool:
        """Return True if the composite name belongs to this server."""
        return prefixed_name in self._prefixed_to_original

    async def call_prefixed_tool(
        self,
        prefixed_name: str,
        arguments: dict[str, Any] | None = None,
    ) -> Any:
        """Call a tool using its OpenAI-facing composite name."""
        if prefixed_name not in self._prefixed_to_original:
            raise KeyError(f"Unknown MCP tool: {prefixed_name}")
        original_name = self._prefixed_to_original[prefixed_name]
        result = await self.client.call_tool(
            original_name,
            arguments or {},
            raise_on_error=False,
        )
        payload = _extract_call_result(result)
        if getattr(result, "is_error", False):
            raise RuntimeError(f"MCP tool {prefixed_name} failed: {payload}")
        return payload
