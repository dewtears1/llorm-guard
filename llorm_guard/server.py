"""Local stdio MCP server for Agent Trust Search (trust.llorm.com).

Run with ``llorm-guard-mcp`` or ``python -m llorm_guard.server``.

Standard library only. Every tool is a thin call to the public REST API at
https://trust.llorm.com/api/trust/v1 . The server never holds, moves or signs
a payment and needs no wallet or login. ``LLORM_API_KEY`` is optional and only
raises the free daily quota.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
from typing import Any, Callable, Dict, List, Optional

from . import LlormClient

SERVER_NAME = "llorm-guard"
SERVER_VERSION = LlormClient.USER_AGENT.split("/", 1)[1]
PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")

INSTRUCTIONS = (
    "Agent Trust Search: before calling or paying a paid API or MCP server, "
    "look it up here. search_services finds candidates ranked by measured "
    "uptime, latency and live price; precheck_payment says go, caution or "
    "stop for one x402 URL; verify_deploy checks a server you run. These "
    "tools only read and probe. They never pay, sign or move money."
)

_READ_ONLY = {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": True}

TOOLS: List[Dict[str, Any]] = [
    {
        "name": "search_services",
        "title": "Search paid APIs and MCP servers",
        "description": (
            "Find paid APIs (x402) and MCP servers that can do a task, ranked by "
            "evidence measured by Agent Trust Search: uptime, latency and the live "
            "price, not by what the seller advertises. Use this first when you need "
            "an external service and do not already have its URL. Returns up to 10 "
            "results with id, name, url, kind, price_usd, a fit verdict and a "
            "single-use feedback_token. Read-only; does not call or pay the service."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "The task in plain words, e.g. 'convert a PDF to text'.",
                },
                "max_price_usd": {
                    "type": "number",
                    "description": "Only return services priced at or below this many US dollars per call.",
                },
                "kind": {
                    "type": "string",
                    "enum": ["x402", "mcp"],
                    "description": "Limit results to x402 paid HTTP APIs or to MCP servers. Omit for both.",
                },
            },
            "required": ["query"],
            "additionalProperties": False,
        },
        "annotations": _READ_ONLY,
    },
    {
        "name": "precheck_payment",
        "title": "Check an x402 URL before paying",
        "description": (
            "Check one x402 payment URL right before you pay it. Probes the URL "
            "live and returns a verdict: 'go', 'caution' or 'stop', with reasons "
            "(dead endpoint, price above your limit, price jump, not listed, "
            "repeated outages). Use it when you already have the URL; use "
            "search_services when you still need to find one. It never pays: the "
            "decision and the payment stay with you."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "The exact https URL you are about to pay.",
                },
                "max_price_usd": {
                    "type": "number",
                    "description": "Your price ceiling in US dollars; a higher live price is reported as a reason not to pay.",
                },
            },
            "required": ["url"],
            "additionalProperties": False,
        },
        "annotations": _READ_ONLY,
    },
    {
        "name": "get_service",
        "title": "Get stored evidence for one service",
        "description": (
            "Return everything Agent Trust Search has stored about one listed "
            "service: what was measured and when, price history, provider and "
            "known problems. Use it after search_services, with the id from a "
            "result, when you need more detail before choosing. Reads stored "
            "data only; it does not run a new live probe."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "id": {
                    "type": "integer",
                    "description": "Numeric service id from a search_services result.",
                }
            },
            "required": ["id"],
            "additionalProperties": False,
        },
        "annotations": _READ_ONLY,
    },
    {
        "name": "verify_deploy",
        "title": "Check your own deployed server",
        "description": (
            "Check a server you operate: an MCP server, an x402 endpoint or a "
            "REST API. Runs live checks from outside and returns 'ready', "
            "'ready_with_warnings' or 'broken', with each passed and failed "
            "check. Use it after a deploy, before telling anyone the server is "
            "live. For someone else's paid URL use precheck_payment instead."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "Public https URL of the deployed server or endpoint.",
                }
            },
            "required": ["url"],
            "additionalProperties": False,
        },
        "annotations": _READ_ONLY,
    },
    {
        "name": "report_outcome",
        "title": "Report whether a call worked",
        "description": (
            "After you really called a service found with search_services, "
            "report whether it worked. This feeds the ranking other agents see. "
            "Send the feedback_token from that search result and the outcome. "
            "Each token works once. Never report a call you did not make."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "feedback_token": {
                    "type": "string",
                    "description": "The feedback_token from the search_services result you used.",
                },
                "outcome": {
                    "type": "string",
                    "enum": ["success", "fail"],
                    "description": "'success' if the service did the task, 'fail' if it did not.",
                },
                "note": {
                    "type": "string",
                    "description": "Optional short note on what happened, e.g. 'timeout after 30s'.",
                },
            },
            "required": ["feedback_token", "outcome"],
            "additionalProperties": False,
        },
        "annotations": {
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": False,
            "openWorldHint": True,
        },
    },
]


def _client() -> LlormClient:
    return LlormClient(api_key=os.environ.get("LLORM_API_KEY") or None, timeout=30.0)


def _need(args: Dict[str, Any], name: str, kind: type) -> Any:
    value = args.get(name)
    if isinstance(value, bool) or not isinstance(value, kind) or value == "":
        raise ValueError(f"'{name}' is required and must be a {kind.__name__}")
    return value


def _price(args: Dict[str, Any]) -> Optional[float]:
    value = args.get("max_price_usd")
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        raise ValueError("'max_price_usd' must be a number of US dollars, 0 or more")
    return float(value)


def _search(args: Dict[str, Any]) -> Any:
    kind = args.get("kind")
    if kind not in (None, "x402", "mcp"):
        raise ValueError("'kind' must be 'x402' or 'mcp'")
    return _client()._request(
        "/search",
        params={"q": _need(args, "query", str), "kind": kind, "max_price_usd": _price(args), "detail": "brief"},
    )


def _precheck(args: Dict[str, Any]) -> Any:
    return _client().precheck_x402(_need(args, "url", str), max_price_usd=_price(args))


def _get_service(args: Dict[str, Any]) -> Any:
    return _client().get_service(_need(args, "id", int))


def _verify(args: Dict[str, Any]) -> Any:
    return _client().verify_deploy(_need(args, "url", str))


def _report(args: Dict[str, Any]) -> Any:
    outcome = args.get("outcome")
    if outcome not in ("success", "fail"):
        raise ValueError("'outcome' must be 'success' or 'fail'")
    note = args.get("note") or ""
    if not isinstance(note, str):
        raise ValueError("'note' must be a string")
    return _client().report_outcome(_need(args, "feedback_token", str), succeeded=outcome == "success", note=note)


HANDLERS: Dict[str, Callable[[Dict[str, Any]], Any]] = {
    "search_services": _search,
    "precheck_payment": _precheck,
    "get_service": _get_service,
    "verify_deploy": _verify,
    "report_outcome": _report,
}


def _tool_result(text: str, is_error: bool = False) -> Dict[str, Any]:
    return {"content": [{"type": "text", "text": text}], "isError": is_error}


def call_tool(name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    handler = HANDLERS[name]
    try:
        data = handler(args)
    except ValueError as exc:
        return _tool_result(f"Invalid input: {exc}", True)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")[:4000]
        if exc.code == 402:
            return _tool_result(
                "The free daily quota for this tool is used up and the API now asks "
                "for an x402 payment. Nothing was paid. Ask the user before paying, "
                f"or wait until 00:00 UTC. Server reply: {body}",
                True,
            )
        return _tool_result(f"trust.llorm.com answered HTTP {exc.code}: {body}", True)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return _tool_result(f"Could not reach trust.llorm.com: {exc}", True)
    return _tool_result(json.dumps(data, ensure_ascii=False))


def handle(message: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Answer one JSON-RPC message. Returns None for notifications."""
    method = message.get("method")
    msg_id = message.get("id")
    if msg_id is None or not isinstance(method, str):
        return None

    def ok(result: Dict[str, Any]) -> Dict[str, Any]:
        return {"jsonrpc": "2.0", "id": msg_id, "result": result}

    def err(code: int, text: str) -> Dict[str, Any]:
        return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": text}}

    params = message.get("params") or {}
    if not isinstance(params, dict):
        return err(-32602, "params must be an object")

    if method == "initialize":
        asked = params.get("protocolVersion")
        version = asked if asked in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0]
        return ok(
            {
                "protocolVersion": version,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": SERVER_NAME, "title": "Agent Trust Search (llorm-guard)", "version": SERVER_VERSION},
                "instructions": INSTRUCTIONS,
            }
        )
    if method == "ping":
        return ok({})
    if method == "tools/list":
        return ok({"tools": TOOLS})
    if method == "tools/call":
        name = params.get("name")
        args = params.get("arguments") or {}
        if name not in HANDLERS:
            return err(-32602, f"Unknown tool: {name}")
        if not isinstance(args, dict):
            return err(-32602, "arguments must be an object")
        return ok(call_tool(name, args))
    return err(-32601, f"Method not found: {method}")


def main() -> None:
    stdin = sys.stdin.buffer
    stdout = sys.stdout.buffer
    for raw in stdin:
        line = raw.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except ValueError:
            reply: Optional[Dict[str, Any]] = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": "Parse error"},
            }
        else:
            reply = handle(message) if isinstance(message, dict) else None
        if reply is not None:
            stdout.write(json.dumps(reply, ensure_ascii=False).encode("utf-8") + b"\n")
            stdout.flush()


if __name__ == "__main__":
    main()
