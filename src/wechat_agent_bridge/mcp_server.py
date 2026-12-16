"""Minimal MCP (Model Context Protocol) stdio server, no dependencies.

Exposes wechat_health / wechat_send_text / wechat_send_file /
wechat_send_image / wechat_send_voice tools so MCP-capable agents (Claude Code, Codex,
OpenCode, ...) can drive your own WeChat account through the local hook.

Optional safety guard:
  WECHAT_MCP_ALLOW_TARGETS   comma-separated allowed target names/aliases/wxids
                             to prevent prompt-injection exfiltration to arbitrary contacts.

Run:  python -m wechat_agent_bridge.mcp_server
"""
from __future__ import annotations

import json
import os
import sys

from .cli import _client_and_book, send_image
from .voice import synthesized_voice

TOOLS = [
    {
        "name": "wechat_health",
        "description": "Check the local WeChat hook: login state and send capabilities.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "wechat_send_text",
        "description": "Send a text message from the user's own WeChat account to a contact (name, alias or pinyin initials).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target": {"type": "string"},
                "text": {"type": "string"},
            },
            "required": ["target", "text"],
        },
    },
    {
        "name": "wechat_send_file",
        "description": "Send a local file (within allowed directories) from the user's own WeChat account to a contact.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target": {"type": "string"},
                "path": {"type": "string"},
            },
            "required": ["target", "path"],
        },
    },
    {
        "name": "wechat_send_image",
        "description": "Send a local image (rendered as an image via the sticker channel) from the user's own WeChat account to a contact.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target": {"type": "string"},
                "path": {"type": "string"},
            },
            "required": ["target", "path"],
        },
    },
    {
        "name": "wechat_send_voice",
        "description": "Synthesize speech and send it as a native WeChat voice message to a contact.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target": {"type": "string"},
                "text": {"type": "string"},
            },
            "required": ["target", "text"],
        },
    },
]


def _check_mcp_target_policy(target: str, contact: dict) -> None:
    raw = os.environ.get("WECHAT_MCP_ALLOW_TARGETS", "").strip()
    if not raw:
        return
    allowed = {item.strip() for item in raw.split(",") if item.strip()}
    candidates = {
        target.strip(),
        contact.get("username", ""),
        contact.get("displayName", ""),
        contact.get("initials", ""),
    }
    if not (candidates & allowed):
        raise PermissionError(
            f"Target {target!r} ({contact.get('displayName')}) is not in "
            "WECHAT_MCP_ALLOW_TARGETS."
        )


def call_tool(name, args):
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object")
    client, book = _client_and_book()
    if name == "wechat_health":
        return client.health()

    target = args.get("target")
    contact = book.resolve(target)
    _check_mcp_target_policy(target, contact)
    wxid = contact["username"]

    if name == "wechat_send_text":
        return client.send_text(wxid, args["text"])
    if name == "wechat_send_file":
        return client.send_file(wxid, args["path"])
    if name == "wechat_send_image":
        return send_image(client, wxid, args["path"])
    if name == "wechat_send_voice":
        tts = json.loads(os.environ.get("TTS_COMMAND", "[]"))
        if not tts:
            raise RuntimeError("TTS_COMMAND is not configured")
        with synthesized_voice(args["text"], tts) as (silk, duration):
            return client.send_voice_silk(wxid, silk, duration)
    raise RuntimeError(f"Unknown tool {name}")


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError as exc:
            err = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Parse error: {exc}"},
            }
            sys.stdout.write(json.dumps(err) + "\n")
            sys.stdout.flush()
            continue

        method, mid = msg.get("method"), msg.get("id")
        if mid is None:  # notification
            continue
        try:
            if method == "initialize":
                result = {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {
                        "name": "wechat-agent-bridge-TVIF",
                        "version": "0.1.0",
                    },
                }
            elif method == "tools/list":
                result = {"tools": TOOLS}
            elif method == "tools/call":
                params = msg.get("params") or {}
                out = call_tool(params.get("name"), params.get("arguments") or {})
                result = {
                    "content": [
                        {"type": "text", "text": json.dumps(out, ensure_ascii=False)}
                    ]
                }
            else:
                result = {}
            reply = {"jsonrpc": "2.0", "id": mid, "result": result}
        except Exception as exc:
            reply = {
                "jsonrpc": "2.0",
                "id": mid,
                "error": {"code": -32000, "message": str(exc)},
            }
        sys.stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
