#!/usr/bin/env python3
"""
Wingman MCP Server - Zero-Dependency Stdio MCP Server (v2.0)
Fixes: BUG-01 (task_claim no-op), BUG-03 (BOM), BUG-04 (cmd injection),
       CQ-02 (auto tier), CQ-03 (volatile circuit), CQ-04 (relative paths),
       CQ-06 (error id), CQ-07 (missing task_complete tool).
"""

import sys
import json
import os
import shlex
import subprocess
import urllib.request
import urllib.error
import time

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stdin.reconfigure(encoding="utf-8")
    except Exception:
        pass

# ---------------------------------------------------------------------------
# Resolve project root and import shared core
# ---------------------------------------------------------------------------
_SERVER_DIR = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.abspath(os.path.join(_SERVER_DIR, "..", ".."))
_LIB_PATH = os.path.join(_REPO_ROOT, "lib")
if _LIB_PATH not in sys.path:
    sys.path.insert(0, _LIB_PATH)

try:
    from wingman_core import (
        find_project_root,
        claim_task,
        complete_task,
        check_circuit,
        trip_circuit,
        read_task_board,
        read_circuit_state,
        count_tasks,
    )
    _CORE_AVAILABLE = True
except ImportError:
    _CORE_AVAILABLE = False

# Project root (resolved once at startup; override with env var)
PROJECT_ROOT = os.environ.get("WINGMAN_PROJECT_ROOT") or _REPO_ROOT

# ---------------------------------------------------------------------------
# Allowed RTK commands (security allowlist)  -- BUG-04 fix
# ---------------------------------------------------------------------------
_ALLOWED_PREFIXES = (
    "git", "npm", "npx", "python", "python3", "pytest",
    "cargo", "go", "node", "rtk", "cat", "ls", "dir",
)

_ALLOWED_COMMANDS = {
    "git status", "git diff", "git diff --stat", "git log",
    "npm test", "npm run", "npx", "rtk gain", "rtk --version",
}


def _is_safe_command(command: str) -> tuple:
    """Returns (is_safe: bool, reason: str)."""
    stripped = command.strip()
    if not stripped:
        return False, "Empty command"
    first_token = shlex.split(stripped)[0].lower().split(os.sep)[-1]
    if first_token not in _ALLOWED_PREFIXES:
        return False, "Command '{}' not in allowlist".format(first_token)
    # Reject shell metacharacters
    for meta in (";", "&&", "||", "|", "`", "$", ">", "<", "\n"):
        if meta in stripped:
            return False, "Shell metacharacter '{}' not permitted".format(meta)
    return True, "OK"


def run_rtk_command(command: str) -> dict:
    """Run command under RTK, safety-checked, no shell=True."""
    safe, reason = _is_safe_command(command)
    if not safe:
        return {"returncode": 1, "error": "Blocked: {}".format(reason)}

    try:
        rtk_args = ["rtk"] + shlex.split(command)
        res = subprocess.run(
            rtk_args,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
            shell=False,
        )
        return {
            "returncode": res.returncode,
            "stdout": res.stdout,
            "stderr": res.stderr,
        }
    except FileNotFoundError:
        # RTK unavailable -- run command directly (still no shell=True)
        try:
            args = shlex.split(command)
            res = subprocess.run(
                args,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=60,
                shell=False,
            )
            return {
                "returncode": res.returncode,
                "stdout": res.stdout,
                "stderr": res.stderr,
                "warning": "RTK not found; command ran uncompressed.",
            }
        except Exception as e2:
            return {"returncode": 1, "error": str(e2)}
    except Exception as e:
        return {"returncode": 1, "error": str(e)}


# ---------------------------------------------------------------------------
# Gemini API
# ---------------------------------------------------------------------------
_MODEL_MAP = {
    "flash": "gemini-2.5-flash",
    "pro": "gemini-2.5-pro",
    "auto": "gemini-2.5-flash",   # CQ-02 fix: auto -> flash (fast default)
}


def call_gemini_api(prompt: str, model_tier: str = "flash") -> dict:
    # CQ-03 fix: read persistent circuit state
    if _CORE_AVAILABLE:
        tripped, _ = check_circuit(PROJECT_ROOT)
    else:
        tripped = False

    if tripped:
        return {
            "status": "CIRCUIT_OPEN",
            "fallback": "LOCAL_EXECUTION",
            "message": "Circuit breaker active. Fall back to local Claude reasoning.",
        }

    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    model_name = _MODEL_MAP.get(model_tier, "gemini-2.5-flash")

    if not api_key:
        # CQ-05 fix: return honest no-key message instead of fake gcloud response
        return {
            "status": "NO_API_KEY",
            "fallback": "LOCAL_EXECUTION",
            "message": (
                "GEMINI_API_KEY not set. "
                "Export GEMINI_API_KEY=<your-key> or rely on local Claude reasoning."
            ),
        }

    # SEC-02 fix: key in Authorization header, not URL query string
    url = "https://generativelanguage.googleapis.com/v1beta/models/{}:generateContent".format(model_name)
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.2, "maxOutputTokens": 4096},
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,   # key in header, not URL
        },
    )

    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            res_data = json.loads(response.read().decode("utf-8"))
            text = (
                res_data.get("candidates", [{}])[0]
                .get("content", {})
                .get("parts", [{}])[0]
                .get("text", "")
            )
            return {"status": "SUCCESS", "model": model_name, "response": text}
    except urllib.error.HTTPError as e:
        if e.code in (429, 503):
            if _CORE_AVAILABLE:
                trip_circuit("HTTP {}".format(e.code), PROJECT_ROOT)
            return {
                "status": "RATE_LIMITED",
                "code": e.code,
                "fallback": "LOCAL_EXECUTION",
                "message": "Gemini API rate limit (HTTP {}). Circuit breaker tripped for 60s.".format(e.code),
            }
        return {"status": "ERROR", "code": e.code, "message": str(e)}
    except Exception as e:
        return {"status": "ERROR", "message": str(e)}


# ---------------------------------------------------------------------------
# Tool definitions
# ---------------------------------------------------------------------------
TOOLS = [
    {
        "name": "wingman_ask_gemini",
        "description": "Consult Google Gemini via Wingman with Caveman token compression and Circuit Breaker failover.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompt": {"type": "string", "description": "The technical prompt or query to send."},
                "model_tier": {
                    "type": "string",
                    "enum": ["flash", "pro", "auto"],
                    "default": "flash",
                    "description": "flash=fast, pro=deep, auto=flash alias.",
                },
            },
            "required": ["prompt"],
        },
    },
    {
        "name": "wingman_rtk_exec",
        "description": "Run a shell/test/git command compressed with RTK. Commands are allowlisted; shell metacharacters are rejected.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "Command string (e.g. 'git diff --stat', 'npm test')."},
            },
            "required": ["command"],
        },
    },
    {
        "name": "wingman_mesh_status",
        "description": "Get current Wingman mesh status: active tasks from TASK_BOARD.md, STATE.json, and circuit breaker state.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "wingman_task_claim",
        "description": "Claim a [READY] task on the shared TASK_BOARD.md (atomic, file-locked).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "task_id": {"type": "string", "description": "Task ID (e.g. W-03)."},
                "agent_name": {"type": "string", "description": "Agent identifier (e.g. Claude)."},
                "notes": {"type": "string", "description": "Short note on what is being done."},
            },
            "required": ["task_id", "agent_name"],
        },
    },
    {
        "name": "wingman_task_complete",
        "description": "Mark a task [DONE] on TASK_BOARD.md (atomic, file-locked). Also appends to ACTIVITY_LOG.md.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "task_id": {"type": "string", "description": "Task ID (e.g. W-03)."},
                "summary": {"type": "string", "description": "Short summary of what was accomplished."},
            },
            "required": ["task_id"],
        },
    },
]


# ---------------------------------------------------------------------------
# JSON-RPC dispatch
# ---------------------------------------------------------------------------
def _mesh_status_payload() -> dict:
    if _CORE_AVAILABLE:
        board = read_task_board(PROJECT_ROOT)
        counts = count_tasks(board)
        _, circuit = check_circuit(PROJECT_ROOT)
    else:
        board_path = os.path.join(PROJECT_ROOT, ".agents", "mesh", "TASK_BOARD.md")
        board = open(board_path, encoding="utf-8-sig").read() if os.path.exists(board_path) else ""
        counts = {}
        circuit = {}

    state_path = os.path.join(PROJECT_ROOT, ".agents", "mesh", "STATE.json")
    state_data = {}
    if os.path.exists(state_path):
        try:
            state_data = json.load(open(state_path, encoding="utf-8-sig"))
        except Exception:
            pass

    return {
        "circuit_breaker": circuit,
        "task_counts": counts,
        "state": state_data,
        "task_board": board,
    }


def handle_jsonrpc(req: dict) -> dict | None:
    method = req.get("method")
    msg_id = req.get("id")
    params = req.get("params", {})

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "wingman-mcp", "version": "2.0.0"},
            },
        }
    if method == "notifications/initialized":
        return None
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": TOOLS}}
    if method == "ping":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {}}

    if method == "tools/call":
        tool_name = params.get("name")
        args = params.get("arguments", {})

        if tool_name == "wingman_ask_gemini":
            res = call_gemini_api(args.get("prompt", ""), args.get("model_tier", "flash"))
            return {"jsonrpc": "2.0", "id": msg_id,
                    "result": {"content": [{"type": "text", "text": json.dumps(res, indent=2)}]}}

        if tool_name == "wingman_rtk_exec":
            res = run_rtk_command(args.get("command", ""))
            return {"jsonrpc": "2.0", "id": msg_id,
                    "result": {"content": [{"type": "text", "text": json.dumps(res, indent=2)}]}}

        if tool_name == "wingman_mesh_status":
            payload = _mesh_status_payload()
            return {"jsonrpc": "2.0", "id": msg_id,
                    "result": {"content": [{"type": "text", "text": json.dumps(payload, indent=2)}]}}

        if tool_name == "wingman_task_claim":
            if not _CORE_AVAILABLE:
                return {"jsonrpc": "2.0", "id": msg_id,
                        "error": {"code": -32603, "message": "wingman_core not available"}}
            result = claim_task(
                args.get("task_id", ""),
                args.get("agent_name", "Claude"),
                args.get("notes", ""),
                PROJECT_ROOT,
            )
            status = "OK" if result["ok"] else "ERROR"
            return {"jsonrpc": "2.0", "id": msg_id,
                    "result": {"content": [{"type": "text",
                                            "text": "[{}] {}".format(status, result["message"])}]}}

        if tool_name == "wingman_task_complete":
            if not _CORE_AVAILABLE:
                return {"jsonrpc": "2.0", "id": msg_id,
                        "error": {"code": -32603, "message": "wingman_core not available"}}
            result = complete_task(
                args.get("task_id", ""),
                args.get("summary", ""),
                PROJECT_ROOT,
            )
            status = "OK" if result["ok"] else "ERROR"
            return {"jsonrpc": "2.0", "id": msg_id,
                    "result": {"content": [{"type": "text",
                                            "text": "[{}] {}".format(status, result["message"])}]}}

        return {"jsonrpc": "2.0", "id": msg_id,
                "error": {"code": -32601, "message": "Tool not found: {}".format(tool_name)}}

    return {"jsonrpc": "2.0", "id": msg_id,
            "error": {"code": -32601, "message": "Method not found: {}".format(method)}}


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
            res = handle_jsonrpc(req)
            if res is not None:
                sys.stdout.write(json.dumps(res) + "\n")
                sys.stdout.flush()
        except json.JSONDecodeError as e:
            # CQ-06 fix: id must be null on parse error
            err = {"jsonrpc": "2.0", "id": None,
                   "error": {"code": -32700, "message": "Parse error: {}".format(str(e))}}
            sys.stdout.write(json.dumps(err) + "\n")
            sys.stdout.flush()
        except Exception as e:
            err = {"jsonrpc": "2.0", "id": None,
                   "error": {"code": -32603, "message": "Internal error: {}".format(str(e))}}
            sys.stdout.write(json.dumps(err) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()