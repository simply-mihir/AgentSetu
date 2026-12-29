"""
MCP (Model Context Protocol) routes.

  - POST /mcp               → standard MCP endpoint (JSON-RPC 2.0, Streamable HTTP)
  - GET  /mcp/tools         → plain REST: list tools
  - POST /mcp/tools/call    → plain REST: call a tool

Connect an MCP client to POST /v1/mcp with an `Authorization: Bearer <agent key>`
header. Buyers make keys in Settings; a normal access token works too. Catalog tools
also work without one.

SECURITY: identity is ALWAYS from that header, never from tool arguments.
"""
import json
import logging
from typing import Any

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlmodel import Session

from auth.dependencies import get_agent_caller
from config import VERSION
from database import get_session
from errors import APIError
from mcp.handler import handle_tool_call
from mcp.tools import TOOLS, TOOLS_BY_NAME
from models.agent_key import AgentKey
from models.user import User
from utils.rate_limit import limiter

logger = logging.getLogger("agentsetu.mcp")

router = APIRouter()

# Newest first. The features used here are the same in all of them.
PROTOCOL_VERSIONS = ["2025-06-18", "2025-03-26", "2024-11-05"]
INSTRUCTIONS = (
    "Buy from Indian merchants on behalf of a signed-in buyer. Typical order: process_purchase_intent, "
    "select_product, create_payment_link. For several products of one store, use create_order instead. If a tool returns needs_approval, show the buyer the product and "
    "amount and call approve_transaction only after they say yes. "
    "If that returns BUYER_APPROVAL_REQUIRED, they must approve the order in AgentSetu themselves. The buyer pays on the returned link; "
    "then call verify_payment. Use cancel_order before payment and request_refund after it."
)


class ToolCallRequest(BaseModel):
    """MCP tool call request body."""
    name: str = Field(..., description="Tool name")
    arguments: dict[str, Any] = Field(default_factory=dict, description="Tool arguments")


class ToolCallResponse(BaseModel):
    """MCP tool call response."""
    content: list[dict[str, Any]] = Field(..., description="Tool result content blocks")
    isError: bool = Field(default=False, description="Whether this is an error response")


def _content(value: Any) -> list[dict[str, Any]]:
    return [{"type": "text", "text": json.dumps(value, default=str, ensure_ascii=False)}]


@router.get("/tools", summary="List available MCP tools")
def list_tools():
    """Each tool has: name, description, inputSchema."""
    return {"tools": TOOLS}


@router.post("/tools/call", summary="Execute an MCP tool call", response_model=ToolCallResponse)
@limiter.limit("60/minute")
def call_tool(
    request: Request,
    body: ToolCallRequest,
    session: Session = Depends(get_session),
    caller: tuple[User | None, AgentKey | None] = Depends(get_agent_caller),
):
    """REST shortcut for clients that don't speak JSON-RPC. Failures use HTTP status codes."""
    return ToolCallResponse(content=_content(handle_tool_call(body.name, body.arguments, session, *caller)))


async def _json_body(request: Request) -> Any:
    try:
        return json.loads(await request.body())
    except (ValueError, RecursionError):
        return ValueError


@router.post("", summary="MCP endpoint (JSON-RPC 2.0)")
@limiter.limit("120/minute")
def json_rpc(
    request: Request,
    message: Any = Depends(_json_body),
    session: Session = Depends(get_session),
    caller: tuple[User | None, AgentKey | None] = Depends(get_agent_caller),
):
    """`initialize`, `ping`, `tools/list` and `tools/call`."""
    if message is ValueError:
        return _rpc_error(None, -32700, "Parse error", 400)
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or not isinstance(message.get("method"), str):
        return _rpc_error(None, -32600, "Invalid request", 400)
    if "id" not in message:
        return Response(status_code=202)  # a notification, which never gets a reply

    params = message.get("params") or {}
    if not isinstance(params, dict):
        return _rpc_error(message["id"], -32602, "params must be an object")
    method = message["method"]
    if method == "initialize":
        requested = params.get("protocolVersion")
        result: dict[str, Any] = {
            "protocolVersion": requested if requested in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0],
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "agentsetu", "version": VERSION},
            "instructions": INSTRUCTIONS,
        }
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        name, arguments = params.get("name"), params.get("arguments") or {}
        if not isinstance(name, str) or name not in TOOLS_BY_NAME or not isinstance(arguments, dict):
            return _rpc_error(message["id"], -32602, f"Unknown tool or invalid arguments: {name}")
        try:
            result = {"content": _content(handle_tool_call(name, arguments, session, *caller)), "isError": False}
        except APIError as e:
            # Tool failures are results, so the model can read them and react.
            result = {"content": _content({"code": e.code, "message": e.message, **e.details}),
                      "isError": True}
        except Exception:
            logger.exception("Unexpected MCP error: %s", name)
            return _rpc_error(message["id"], -32603, "Internal error")
    else:
        return _rpc_error(message["id"], -32601, f"Method not found: {method}")
    return {"jsonrpc": "2.0", "id": message["id"], "result": result}


def _rpc_error(message_id: Any, code: int, text: str, status: int = 200) -> JSONResponse:
    return JSONResponse(
        {"jsonrpc": "2.0", "id": message_id, "error": {"code": code, "message": text}}, status,
    )
