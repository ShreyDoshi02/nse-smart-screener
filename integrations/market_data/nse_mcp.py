"""Official NSE Market Data MCP client (https://www.nseindia.in/nse-mcp).

Connects to NSE's documented Streamable HTTP MCP servers:
1. Capital Market Live/Delayed Server: https://mcp.nseindia.in/cmmkt/mcp
   (Near-real-time quotes refreshed every ~1 minute; always labelled Delayed 1-3 min).
2. Bhavcopy Historical EOD Server: https://mcp.nseindia.in/bhavcopy/cm/mcp
   (Up to 5 years of daily EOD OHLCV and corporate actions).

Cost: Free / Zero API key required. Rate-throttled cleanly.
"""

from __future__ import annotations

import json
import string
import time
from dataclasses import dataclass
from typing import Any

import httpx

NSE_MCP_CM_URL = "https://mcp.nseindia.in/cmmkt/mcp"
NSE_MCP_BHAVCOPY_URL = "https://mcp.nseindia.in/bhavcopy/cm/mcp"


@dataclass
class MCPToolResult:
    """Decoded JSON payload from an official NSE MCP tool invocation."""

    tool_name: str
    endpoint_url: str
    data: dict[str, Any]
    is_error: bool = False


class NSEMCPClient:
    """Lightweight Streamable HTTP JSON-RPC 2.0 client for Official NSE MCP servers."""

    def __init__(
        self,
        *,
        timeout_seconds: float = 25.0,
        throttle_seconds: float = 0.15,
        max_retries: int = 2,
    ) -> None:
        self.timeout_seconds = timeout_seconds
        self.throttle_seconds = throttle_seconds
        self.max_retries = max_retries
        self._session_ids: dict[str, str] = {}

    @staticmethod
    def _headers(session_id: str | None = None) -> dict[str, str]:
        hdrs = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "User-Agent": "NSE-Smart-Screener/0.1 (Free Educational Research)",
        }
        if session_id:
            hdrs["mcp-session-id"] = session_id
        return hdrs

    @staticmethod
    def _decode_json_or_sse(raw_text: str) -> dict[str, Any]:
        text = raw_text.strip()
        for line in text.splitlines():
            if line.startswith("data:"):
                text = line[5:].strip()
                break
        return json.loads(text)

    def _ensure_session(self, client: httpx.Client, endpoint_url: str) -> str | None:
        if endpoint_url in self._session_ids:
            return self._session_ids[endpoint_url]
        init_payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "nse-smart-screener", "version": "0.1.0"},
            },
        }
        resp = client.post(endpoint_url, headers=self._headers(), json=init_payload)
        resp.raise_for_status()
        sid = resp.headers.get("mcp-session-id")
        if sid:
            self._session_ids[endpoint_url] = sid
        client.post(
            endpoint_url,
            headers=self._headers(sid),
            json={"jsonrpc": "2.0", "method": "notifications/initialized"},
        )
        return sid

    def call_tool(
        self, endpoint_url: str, tool_name: str, arguments: dict[str, Any] | None = None
    ) -> MCPToolResult:
        """Invoke a documented NSE MCP tool with polite throttling and retries."""
        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                with httpx.Client(timeout=self.timeout_seconds, follow_redirects=True) as client:
                    sid = self._ensure_session(client, endpoint_url)
                    payload = {
                        "jsonrpc": "2.0",
                        "id": 2,
                        "method": "tools/call",
                        "params": {"name": tool_name, "arguments": arguments or {}},
                    }
                    resp = client.post(endpoint_url, headers=self._headers(sid), json=payload)
                    if resp.status_code in {400, 404} and endpoint_url in self._session_ids:
                        # Reset expired MCP session and retry
                        self._session_ids.pop(endpoint_url, None)
                        sid = self._ensure_session(client, endpoint_url)
                        resp = client.post(endpoint_url, headers=self._headers(sid), json=payload)
                    resp.raise_for_status()
                    rpc = self._decode_json_or_sse(resp.text)
                    result = rpc.get("result", {})
                    is_err = bool(result.get("isError", False))
                    content = result.get("content", [])
                    parsed: dict[str, Any] = {}
                    if content and isinstance(content, list):
                        raw_inner = content[0].get("text", "{}")
                        try:
                            parsed = json.loads(raw_inner)
                        except json.JSONDecodeError:
                            parsed = {"raw_text": raw_inner}
                    if self.throttle_seconds > 0:
                        time.sleep(self.throttle_seconds)
                    return MCPToolResult(
                        tool_name=tool_name,
                        endpoint_url=endpoint_url,
                        data=parsed,
                        is_error=is_err,
                    )
            except Exception as exc:
                last_exc = exc
                if attempt < self.max_retries:
                    time.sleep(0.5 * (attempt + 1))
                    continue
        raise RuntimeError(f"NSE MCP call {tool_name} failed after retries: {last_exc}")

    def get_allstocks_status(self) -> dict[str, Any]:
        res = self.call_tool(NSE_MCP_CM_URL, "cm_get_allstocks_status", {})
        return res.data

    def get_equity_stocks(self, *, limit: int = 500, symbol_filter: str = "") -> dict[str, Any]:
        res = self.call_tool(
            NSE_MCP_CM_URL,
            "cm_get_equity_stocks",
            {"limit": min(500, max(1, limit)), "symbolFilter": symbol_filter},
        )
        return res.data

    def get_stock_quote(self, symbol: str) -> dict[str, Any]:
        res = self.call_tool(
            NSE_MCP_CM_URL, "cm_get_stock_quote", {"symbol": symbol.strip().upper()}
        )
        return res.data

    def fetch_bulk_equity_quotes(
        self,
        *,
        max_companies: int | None = None,
        prefixes: list[str] | None = None,
    ) -> tuple[list[dict[str, Any]], str]:
        """Fetch delayed NSE equity quotes across symbol prefixes cleanly within 500/call limits."""
        base_prefixes = prefixes or list(string.ascii_uppercase) + list("0123456789")
        collected: dict[str, dict[str, Any]] = {}
        updated_at = ""

        queue = list(base_prefixes)
        while queue:
            if max_companies is not None and len(collected) >= max_companies:
                break
            pref = queue.pop(0)
            payload = self.get_equity_stocks(limit=500, symbol_filter=pref)
            updated_at = str(payload.get("updatedAt") or updated_at)
            stocks = payload.get("stocks") or []
            for st_item in stocks:
                sym = str(st_item.get("symbol", "")).strip().upper()
                if sym and sym not in collected:
                    collected[sym] = st_item
                    if max_companies is not None and len(collected) >= max_companies:
                        break
            # If a single-character prefix hits the 500-item API cap, drill down 1 level
            if len(stocks) >= 500 and len(pref) == 1:
                for ch in string.ascii_uppercase + "0123456789":
                    queue.append(pref + ch)

        return list(collected.values()), updated_at

    def get_stock_history(
        self, symbol: str, *, months: int = 3, end_date: str = "today"
    ) -> dict[str, Any]:
        res = self.call_tool(
            NSE_MCP_BHAVCOPY_URL,
            "get_stock_history",
            {
                "symbol": symbol.strip().upper(),
                "months": min(3, max(1, months)),
                "endDate": end_date,
            },
        )
        return res.data

    def get_corporate_actions(
        self, symbol: str, *, from_date: str, to_date: str = "today"
    ) -> dict[str, Any]:
        res = self.call_tool(
            NSE_MCP_BHAVCOPY_URL,
            "get_corporate_actions",
            {
                "symbol": symbol.strip().upper(),
                "fromDate": from_date,
                "toDate": to_date,
            },
        )
        return res.data
